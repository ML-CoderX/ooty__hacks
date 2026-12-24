import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zlib
from zipfile import ZipFile

import pytest

from training.datasets.packaging import build_bundle, verify_bundle
from training.datasets.metadata import ESC, WESTERN, parse_esc, parse_western
from training.datasets.pipeline import audit_releases, prepare_full, run_pilot, save_results

ROOT = Path(__file__).resolve().parents[2]


def test_pilot_exports_are_reproducible_and_cannot_claim_full_readiness(tmp_path):
    pilot = run_pilot(ROOT / "work", ROOT / "FieldPack")
    first = save_results(pilot, tmp_path / "first")
    second = save_results(pilot, tmp_path / "second")
    assert first["summary"]["pilot_pass"]
    assert not first["summary"]["manifest_validation_pass"]
    assert not first["summary"]["ready_for_session04"]
    assert first["archive"].read_bytes() == second["archive"].read_bytes()
    with ZipFile(first["archive"]) as archive:
        assert {"annotation_audit.json", "quarantine_manifest.csv", "open_set_manifest.jsonl",
                "data_quality_report.json", "species_support.csv", "manifest_hashes.json",
                "esc50_attribution.txt"} <= set(archive.namelist())
        assert not any(name.endswith((".wav", ".flac")) for name in archive.namelist())


def test_bundle_is_deterministic_verifies_and_imports_in_isolated_process(tmp_path):
    a, b = (build_bundle(ROOT, tmp_path / name) for name in ("a.zip", "b.zip"))
    checksum = hashlib.sha256(a.read_bytes()).hexdigest()
    assert a.read_bytes() == b.read_bytes()
    dest = verify_bundle(a, tmp_path / "support", checksum)
    assert not (dest / "app.py").exists()
    assert not list(dest.rglob("*.onnx"))
    code = "import sys; sys.path.insert(0, sys.argv[1]); from training.datasets.smoke import run_smoke; run_smoke()"
    subprocess.run([sys.executable, "-I", "-S", "-c", code, str(dest)], cwd=tmp_path, check=True)
    with pytest.raises(ValueError, match="SHA-256"):
        verify_bundle(a, tmp_path / "bad", "0" * 64)


@pytest.mark.parametrize("steps", [(1, 2, 3, 4, 10, 11), tuple(range(1, 12))])
def test_notebook_locally_runs_supported_pilot_cells(tmp_path, steps):
    path = ROOT / "training" / "notebooks" / "01_prepare_data.ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    assert len({cell["id"] for cell in notebook["cells"]}) == len(notebook["cells"])
    code_cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert [cell["id"] for cell in code_cells] == [f"step-{i:02d}" for i in range(1, 12)]
    namespace = {"__name__": "__main__", "LOCAL_RUNTIME": tmp_path,
                 "LOCAL_BUNDLE": ROOT / "training" / "colab" / "shola_session03_bundle.zip"}
    for step in steps:
        cell = code_cells[step - 1]
        exec(compile("".join(cell["source"]), cell["id"], "exec"), namespace)
    assert namespace["pilot"]["split"]["provisional"]
    assert namespace["exported"]["summary"]["pilot_pass"]
    assert not namespace["exported"]["summary"]["ready_for_session04"]
    assert not (tmp_path / "archives").exists()


def test_full_audit_to_export_with_two_original_fieldpack_assets(tmp_path):
    fieldpack = ROOT / "FieldPack"
    western = parse_western(fieldpack / "annotation.csv", fieldpack / "species.csv")
    west_name = "WGH_0001_001_20181128_065000.flac"
    western.recordings = {west_name: western.recordings[west_name]}
    esc = parse_esc(fieldpack / "noise.csv")
    esc_name = "1-17367-A-10.wav"
    release_root = tmp_path / "media"
    releases = {}
    for dataset, name, source, relative in (
        (WESTERN, west_name, fieldpack / west_name, west_name),
        (ESC, esc_name, fieldpack / "noise" / esc_name, f"pinned/audio/{esc_name}"),
    ):
        directory = release_root / dataset
        target = directory / relative
        target.parent.mkdir(parents=True)
        shutil.copyfile(source, target)
        content = target.read_bytes()
        releases[dataset] = {"media_root": release_root, "media_dir": directory,
                             "archive_members": {relative: (len(content), zlib.crc32(content))}}
    pinned = releases[ESC]["media_dir"] / "pinned"
    (pinned / "meta").mkdir()
    shutil.copyfile(fieldpack / "noise.csv", pinned / "meta/esc50.csv")
    shutil.copyfile(fieldpack / "ESC-license.txt", pinned / "LICENSE")
    pilot = {"data": {"western": western, "esc": esc, "exclusions": {"western_sites": ["001"]}}}
    audited = audit_releases(pilot, releases, tmp_path / "checkpoints")
    full = prepare_full(pilot, audited, releases)
    exported = save_results(full, tmp_path / "results")
    assert audited[WESTERN][west_name]["sample_rate"] == 32000
    assert audited[ESC][esc_name]["sha256"] == hashlib.sha256((fieldpack / "noise" / esc_name).read_bytes()).hexdigest()
    assert exported["summary"]["manifest_validation_pass"]
    assert not exported["summary"]["ready_for_session04"]
    assert not exported["summary"]["full_data_audit_pass"]

