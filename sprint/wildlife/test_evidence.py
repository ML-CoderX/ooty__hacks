import json
from pathlib import Path

import pytest

from sprint.wildlife.evidence import build_evidence


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def archive(tmp_path):
    models = tmp_path / "models"
    models.mkdir()
    (models / "labels.csv").write_text(
        "birdnet_id,scientific_name,common_name,taxon_group,ebird_code\n"
        "BN1,Example bird,Marsh Bird,Aves,shared\n"
        "BN2,Example mammal,Marsh Rat,Mammalia,shared\n"
        "BN3,Example frog,Shared Name,Amphibia,frog\n"
        "BN4,Example insect,Shared Name,Insecta,bug\n",
        encoding="utf-8",
    )
    (models / "species.txt").write_text(
        "cam1;mammalia;rodentia;muridae;example;mammal;marsh rat\n"
        "cam2;aves;passeriformes;family;example;bird;little marsh bird\n",
        encoding="utf-8",
    )

    def row(identifier, kind="audio", *, label="Marsh Bird", code="", **fields):
        return {
            "id": identifier, "kind": kind, "name": f"{identifier}.wav", "score": 0.8,
            "site": "station-A", "time": "2026-01-01T10:00:00+05:30",
            "start": 0, "status": "known",
            "predictions": [{"name": label, "score": 0.8, "code": code}],
            **fields,
        }

    def save(run, rows):
        path = tmp_path / ".shola" / run / "result.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"rows": rows}), encoding="utf-8")

    field = [
        row("audio", name="WGH_0186_example.flac", start=93),
        row("image", "image", name="5949ceb1-example.jpg", label="Marsh Rat"),
    ]
    drill = [
        row("call", habitat="forest"),
        row("frame", "image", habitat="forest", label="Little Marsh Bird", time="2026-01-01T04:30:30Z"),
    ]
    save("fieldpack-v4", field)
    save("pairing-drill", drill)
    return tmp_path, row, save, field, drill


def test_matching_coyote_predictions_do_not_corroborate():
    case = build_evidence(ROOT)["case"]
    audio, image = case["audio"], case["image"]

    assert audio["name"].casefold() == image["name"].casefold() == "coyote"
    assert (audio["score"], image["score"]) == (0.7426, 0.93872)
    assert audio["taxon"] == image["taxon"] == "Mammals"
    assert audio["media"] == "/media/fieldpack-v4/105afef1beba9c8b-93"
    assert audio["plot"] == "/plot/fieldpack-v4/105afef1beba9c8b-93"
    assert image["media"] == "/media/fieldpack-v4/bf24bd02b4db22ad-0"
    assert "Western Ghats, India" in audio["site"]
    assert "California, US" in image["site"]
    assert not case["linked"]
    reasons = " ".join(case["reasons"]).casefold()
    assert all(term in reasons for term in ("timezone", "2011", "2018", "annotation"))


def test_drill_recomputes_metadata_links_without_changing_predictions():
    base = build_evidence(ROOT)["drill"]
    shifted = build_evidence(ROOT, shift=120)["drill"]
    hidden = build_evidence(ROOT, hide=True)["drill"]

    assert base["linked"] and base["simulated"] and base["delta_seconds"] == 4
    assert base["audio"]["name"] == "Black Hawk-Eagle"
    assert base["audio"]["taxon"] == "Birds"
    assert base["image"]["name"] == "Northern Raccoon"
    assert base["image"]["taxon"] == "Mammals"
    assert base["interpretation"] == "context only"
    assert not shifted["linked"] and shifted["delta_seconds"] == 124
    assert shifted["image"]["score"] == base["image"]["score"]
    assert shifted["image"]["time"] == "2026-01-01T05:02:04+00:00"
    assert not hidden["linked"] and hidden["delta_seconds"] is None and hidden["image"] is None
    assert shifted["audio"] == hidden["audio"] == base["audio"]


def test_coverage_includes_each_real_audio_window():
    coverage = build_evidence(ROOT)["coverage"]
    assert sum(item["windows"] for item in coverage) == 830
    assert {item["taxon"] for item in coverage} >= {"Birds", "Mammals", "Insects"}


def test_coverage_resolves_codes_and_names_without_guessing(archive):
    root, row, save, field, _ = archive
    save("fieldpack-v4", field + [
        row("disambiguated-code", label="Marsh Rat", code="shared"),
        row("unrecognized-code", label="marsh-bird", code="unrecognized"),
        row("code-only", label="", code="frog"),
        row("ambiguous-name", label="Shared Name"),
        row("ambiguous-code", label="", code="shared"),
        row("conflict", label="Marsh Bird", code="bug"),
        row("unmatched", label="Unknown Species"),
        row("missing", predictions=[]),
    ])
    coverage = {item["taxon"]: item["windows"] for item in build_evidence(root)["coverage"]}
    assert coverage == {"Birds": 2, "Mammals": 1, "Amphibians": 1, "Unknown": 5}


def test_archive_provenance_is_local_and_drill_metadata_is_staged():
    evidence = build_evidence(ROOT)
    case = evidence["case"]
    drill = evidence["drill"]
    assert case["audio"]["provenance"]["archive_file_verified"]
    assert case["image"]["provenance"]["archive_file_verified"]
    assert case["image"]["provenance"]["collection"] == "Caltech Camera Traps"
    assert not case["image"]["provenance"]["staged_metadata"]
    assert drill["audio"]["provenance"]["archive_file"] == "FieldPack/replay/0184.wav"
    assert drill["image"]["provenance"]["archive_file_verified"]
    assert drill["image"]["provenance"]["staged_metadata"]


@pytest.mark.parametrize(
    ("change", "linked", "delta", "interpretation"),
    [
        ({}, True, 30, "matching suggestions"),
        ({"time": "2026-01-01T04:30:31Z"}, False, 31, "unpaired"),
        ({"time": "2026-01-01T04:30:30"}, False, None, "unpaired"),
        ({"habitat": "wetland"}, True, 30, "habitat mismatch"),
        ({"site": "station-B"}, False, 30, "unpaired"),
        ({"site": "stationA"}, False, 30, "unpaired"),
        ({"predictions": [{"name": "Never catalogued", "score": 0.99}]}, True, 30, "context only"),
    ],
)
def test_metadata_and_canonical_identity_are_separate_evidence(
    archive, change, linked, delta, interpretation,
):
    root, _, save, _, drill = archive
    drill[1].update(change)
    save("pairing-drill", drill)
    result = build_evidence(root)["drill"]
    assert (result["linked"], result["delta_seconds"], result["interpretation"]) == (
        linked, delta, interpretation,
    )
    assert result["corroborates"] is False
