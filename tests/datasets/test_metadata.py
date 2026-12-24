import csv
from pathlib import Path

import pytest

from training.datasets.metadata import parse_esc, parse_western, pilot_metadata

ROOT = Path(__file__).resolve().parents[2]


def test_pinned_local_metadata_matches_publisher_and_reproduces_anomalies():
    data = pilot_metadata(ROOT / "work", ROOT / "FieldPack")
    western, esc = data["western"], data["esc"]
    assert western.audit["recordings"] == 1115
    assert western.audit["site_codes"] == 45
    assert western.audit["zero_duration"] == 761
    assert western.audit["unmapped_rows"] == 22
    assert len(western.audit["repeated_sequences"]) == 6
    assert len(western.audit["missing_from_partial_index"]) == 22
    assert esc.audit["cross_fold_sources"] == {
        "131943": [2, 3], "134049": [2, 3], "209698": [4, 5], "234879": [4, 5],
    }
    assert data["exclusions"]["western_sites"] == ["001", "002", "003", "005", "006"]
    assert data["exclusions"]["esc_sources"] == ["17367", "21189", "26222", "29561", "50060"]


def test_zero_duration_and_unknown_remain_in_audit_without_positive_truth(tmp_path):
    annotations = tmp_path / "annotation.csv"
    a = "WGH_0001_001_20191201_010000.flac"
    b = "WGH_0001_002_20191201_010000.flac"
    with annotations.open("w", newline="") as stream:
        w = csv.writer(stream)
        w.writerows([
            ["Filename", "Start Time (s)", "End Time (s)", "Low Freq (Hz)", "High Freq (Hz)", "Species eBird Code"],
            [a, 0, 0, 500, 600, "bird"], [a, 0, 1, 500, 600, "????"], [b, 0, 1, 500, 600, "bird"],
        ])
    species = tmp_path / "species.csv"
    species.write_text("Species eBird Code,Scientific Name,Common Name\nbird,Bird species,A bird\n")
    dataset = parse_western(annotations, species)
    assert dataset.audit["repeated_recording_ids"] == {"0001": [a, b]}
    assert dataset.recordings[a].labels == ("bird",)
    assert not [event for event in dataset.recordings[a].events if event.usable]
    assert dataset.audit["zero_duration"] == dataset.audit["unmapped_rows"] == 1
    assert dataset.recordings[b].capture_time == "2019-12-01T01:00:00+05:30"


def test_required_metadata_missing_is_actionable(tmp_path):
    broken = tmp_path / "esc.csv"
    broken.write_text("filename,category\nmissing.wav,dog\n")
    with pytest.raises(ValueError, match="missing columns"):
        parse_esc(broken)

