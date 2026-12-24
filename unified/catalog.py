"""Rebuild the offline model vocabulary with python -m unified.catalog."""
import csv
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def catalog():
    models = HERE.parent / "models"
    groups = Counter()
    labels = {}
    with (models / "labels.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            name, group = row["common_name"], row["taxon_group"]
            groups[group] += 1
            labels[name] = group if labels.get(name, group) == group else "Multiple groups"
    camera = [s.split(";") for s in (models / "species.txt").read_text(encoding="utf8").splitlines()]
    return {"labels": labels, "coverage": dict(groups),
            "camera_labels": [r[-1].title() for r in camera],
            "camera_taxa": {r[-1].title(): r[1].title() for r in camera if len(r) > 1}}


if __name__ == "__main__":
    output = HERE / "static" / "taxa.json"
    output.write_text(json.dumps(catalog(), ensure_ascii=False, separators=(",", ":")), encoding="utf8")
