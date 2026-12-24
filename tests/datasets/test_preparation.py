from dataclasses import replace
from pathlib import Path
import wave

from training.datasets.manifests import read_manifest, write_manifest, validate_prepared
from training.datasets.metadata import ESC, WESTERN, Event, Metadata, Recording, pilot_metadata
from training.datasets.quality import audit_media
from training.datasets.splitting import prepare_splits

ROOT = Path(__file__).resolve().parents[2]


def test_stream_media_audit_detects_missing_corrupt_and_recovers_checkpoint(tmp_path):
    media = tmp_path / ESC
    media.mkdir()
    good = "2-100-A-0.wav"
    bad = "3-101-A-0.wav"
    missing = "4-102-A-0.wav"
    with wave.open(str(media / good), "wb") as wav:
        wav.setparams((1, 2, 44100, 0, "NONE", "not compressed"))
        wav.writeframes(b"\0\0" * 44100 * 5)
    (media / bad).write_bytes(b"invalid")
    names = {name: esc_record(name) for name in (good, bad, missing)}
    checkpoint = tmp_path / "checkpoint.json"
    a = audit_media(Metadata(ESC, names, {}, {}), media, tmp_path, checkpoint)
    assert a[good]["duration"] == 5 and a[good]["sample_rate"] == 44100
    assert len(a[good]["sha256"]) == 64
    assert a[bad]["issues"] == ["decode_error"] and a[missing]["issues"] == ["missing_media"]
    assert audit_media(Metadata(ESC, names, {}, {}), media, tmp_path, checkpoint) == a
    (media / good).write_bytes(b"changed")
    b = audit_media(Metadata(ESC, names, {}, {}), media, tmp_path, checkpoint)
    assert a[good]["sha256"] != b[good]["sha256"] and b[good]["issues"] == ["decode_error"]


def esc_record(name):
    fold, source, *_ = name.split("-")
    return Recording(name, name, source, ("esc:dog",), official={"fold": int(fold), "esc10": False})


def test_real_metadata_splits_are_deterministic_grouped_and_provisional(tmp_path):
    data = pilot_metadata(ROOT / "work", ROOT / "FieldPack")
    first = prepare_splits(data)
    second = prepare_splits(data)
    assert first == second
    rows = first["closed"]
    esc = {r.filename: r for r in rows if r.manifest.dataset == ESC}
    assert {r.manifest.split for r in esc.values() if r.manifest.source_id == "131943"} == {"train"}
    assert {r.manifest.split for r in esc.values() if r.manifest.source_id == "209698"} == {"quarantine"}
    assert esc["1-17367-A-10.wav"].manifest.split == "development"
    assert all(r.manifest.split in {"development", "quarantine"} for r in rows if
               r.manifest.dataset == WESTERN and r.manifest.site in data["exclusions"]["western_sites"])
    assert not validate_prepared(first, provisional=True)["issues"]
    assert not validate_prepared(first, provisional=False)["passed"]
    file = tmp_path / "manifest.jsonl"
    write_manifest(file, rows)
    assert read_manifest(file) == rows
    west = next(r for r in rows if r.manifest.split == "train" and r.manifest.dataset == WESTERN)
    crossing = replace(west, manifest=replace(west.manifest, id="other", split="test"))
    issues = validate_prepared(first | {"closed": rows + [crossing]}, provisional=True)["issues"]
    assert any(i["code"] == "shared_site" for i in issues)


def test_open_candidate_occurrences_are_outside_closed_training_and_validation():
    recordings = {}
    for site in range(20):
        for i in range(2):
            name = f"file{site}-{i}"
            code = f"reserved-{site}"
            events = [Event(1, 0, 1, 300, 500, label, (), ()) for label in ("common", code)]
            recordings[name] = Recording(name, name, name, ("common", code), site=str(site), events=events)
    data = {"western": Metadata(WESTERN, recordings, {}, {}),
            "esc": Metadata(ESC, {}, {}, {}), "exclusions": {}}
    prepared = prepare_splits(data)
    unknown = set(prepared["unknown"]["validation"] + prepared["unknown"]["test"])
    assert unknown
    assert all(not unknown.intersection(r.manifest.labels) for r in prepared["closed"]
               if r.manifest.split in {"train", "validation", "reference"})
    assert not validate_prepared(prepared, provisional=True)["issues"]

