"""Small offline smoke test shipped in the Colab support bundle."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from training.evaluation.splits import FitRecord, ManifestRow, SplitPolicy, validate_manifest

from .acquisition import extract_zip
from .metadata import ESC_COLUMNS, parse_esc


def run_smoke():
    with TemporaryDirectory() as temp:
        root = Path(temp)
        with (root / "esc.csv").open("w", newline="") as out:
            csv.writer(out).writerows([ESC_COLUMNS, ("2-100-A-0.wav", 2, 0, "dog", "True", 100, "A")])
        with ZipFile(root / "data.zip", "w") as archive:
            archive.write(root / "esc.csv", "esc.csv")
        table = parse_esc(extract_zip(root / "data.zip", root / "unpacked") / "esc.csv")
        if table.audit["recordings"] != 1:
            raise ValueError("Smoke test failed to read the packaged metadata shape.")
    row = ManifestRow("v", "validation", "smoke", "v1", "v", "a" * 64, "audio", "test",
                      "reviewed", recording_id="v", labels=("known", "alias"))
    issues = validate_manifest([row], policy=SplitPolicy(strict_unknowns=True), aliases={"alias": "reserved"},
                               final_unknown=("reserved",), fits=[FitRecord("calibration", ("v",))])
    if {issue.code for issue in issues} != {"final_unknown_in_validation", "fit_taxon"}:
        raise ValueError("Smoke test failed to detect alias leakage.")
    return "Smoke tests passed"

