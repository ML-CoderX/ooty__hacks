from pathlib import Path

import pytest

from training.datasets.metadata import SOURCES, parse_esc
from training.datasets.releases import esc_blobs, verify_zenodo

ROOT = Path(__file__).resolve().parents[2]


def test_bundled_publisher_inventory_verifies_every_metadata_filename():
    blobs = esc_blobs()
    esc = parse_esc(ROOT / "work/esc.csv")
    assert set(blobs) == set(esc.recordings)
    assert len(blobs) == 2000
    assert sum(size for size, _ in blobs.values()) == 882088000
    assert blobs["1-100032-A-0.wav"][1] == "827f934e88bf940925546573d1386028efe019fe"


def test_zenodo_reconciliation_rejects_changed_archive_provenance():
    config = SOURCES["western"]
    record = {"id": 16881041, "metadata": {"version": "1"}, "files": [
        {"key": name, "size": size, "checksum": checksum} for name, (size, checksum) in config["files"].items()
    ]}
    verify_zenodo(record)
    next(info for info in record["files"] if info["key"] == "soundscape_data.zip")["size"] -= 1
    with pytest.raises(ValueError, match="checksums or sizes differ"):
        verify_zenodo(record)

