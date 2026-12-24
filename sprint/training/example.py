"""Run both paths with deliberately synthetic unit vectors and verify export parity."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .artifacts import export_head, load_head
from .heads import DIMENSIONS, fit_evaluate


def _fixture(dataset, classes, split):
    targets = np.eye(len(classes), dtype=bool)
    embeddings = np.eye(len(classes), DIMENSIONS, dtype=np.float32)
    rows = []
    for i, code in enumerate(classes):
        identity = f"example-{dataset}-{split}-{i}"
        rows.append({
            "dataset": dataset, "split": split, "observation_id": f"{identity}@0",
            "recording_observation_id": identity, "parent_recording_id": identity,
            "independence_group": identity, "media_sha256": sha256(identity.encode()).hexdigest(),
            "valid_duration": 3, "positive_labels": [code], "audio_quality": {"usable": True},
        })
    return {"embeddings": embeddings, "targets": targets, "target_mask": targets.copy(),
            "bird_scores": targets.astype(np.float32)}, rows


def run(output):
    examples = {"western_ghats": ("example-bird-a", "example-bird-b"),
                "esc50": ("esc:frog", "esc:crickets")}
    for dataset, codes in examples.items():
        train = _fixture(dataset, codes, "train")
        validation = _fixture(dataset, codes, "validation")
        head, report = fit_evaluate(dataset, codes, [train], [validation])
        artifact = export_head(Path(output) / dataset, head, report, {"kind": "synthetic_example"})
        loaded, _ = load_head(artifact)
        embeddings = validation[0]["embeddings"]
        np.testing.assert_array_equal(loaded.score(embeddings), head.score(embeddings))
        print(f"{dataset}: synthetic fit, validation and score parity passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Retain the two synthetic exports here.")
    args = parser.parse_args()
    if args.output is None:
        with TemporaryDirectory(prefix="shola-head-example-") as scratch:
            run(scratch)
    else:
        run(args.output)


if __name__ == "__main__":
    main()
