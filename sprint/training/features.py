"""Session 04A adapter for verified fitting caches."""

import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
from zipfile import ZipFile

from .heads import DIMENSIONS, WIDTHS, fit_evaluate


def _read(path, instruction):
    try:
        return path.read_bytes()
    except OSError as error:
        raise ValueError(f"{instruction}: {path}") from error


def _frozen_codes(path, expected_sha):
    raw = _read(path, "Supply the verified full Session 03 results ZIP")
    if sha256(raw).hexdigest() != expected_sha:
        raise ValueError("Full Session 03 results ZIP SHA-256 mismatch")
    with ZipFile(BytesIO(raw)) as frozen:
        regular = json.loads(frozen.read("pilot_species.json"))
        summary = json.loads(frozen.read("session03_summary.json"))
        manifests = json.loads(frozen.read("manifest_hashes.json"))
        evidence = {name: sha256(frozen.read(name)).hexdigest() for name in (
            "positive_intervals.jsonl", "species_mapping.json", "unknown_species.json",
            "dataset_inventory.json", "split_policy.json", "annotation_audit.json",
        )}
    return {
        "western_ghats": regular["codes"],
        "esc50": summary["esc_admitted_categories"],
    }, manifests, evidence


def _regional_indices(path, classes, expected_sha):
    raw = _read(path, "Supply the original 04A BirdNET vocabulary CSV")
    if sha256(raw).hexdigest() != expected_sha:
        raise ValueError("BirdNET vocabulary CSV SHA-256 mismatch")
    wanted = set(classes)
    matches = {code: [] for code in classes}
    for row in csv.DictReader(StringIO(raw.decode("utf-8-sig"), newline="")):
        code = row["ebird_code"]
        if code in wanted:
            matches[code].append(int(row["ix"]))
    if any(len(indices) != 1 for indices in matches.values()):
        raise ValueError("Every Western Ghats class must map to exactly one BirdNET column")
    return [matches[code][0] for code in classes]


def train_from_cache(root, dataset, session03, labels=None):
    """Fit and validate against the full, checksummed Session 04A fit cache."""
    if dataset not in WIDTHS:
        raise ValueError(f"Use one of the admitted datasets: {', '.join(WIDTHS)}")
    root = Path(root)
    config_path = root / "feature_config.json"
    config_bytes = _read(config_path, "Complete the Session 04A full fit extraction (missing feature_config.json)")
    config = json.loads(config_bytes)
    if config.get("kind") != "fit" or config.get("schema") != "session04-features-v1":
        raise ValueError("Use a completed Session 04A fit cache with train and validation")
    if not isinstance(config.get("version"), str) or not config["version"]:
        raise ValueError("Session 04A cache version is missing")

    from training.features.audio import LABELS_SHA, MODEL_SHA, PREPROCESSING
    from training.features.manifests import SESSION03_SHA
    from training.features.storage import load_training

    expected = {
        "session03_sha256": SESSION03_SHA,
        "encoder_sha256": MODEL_SHA,
        "vocabulary_sha256": LABELS_SHA,
        "preprocessing": PREPROCESSING,
        "embedding_dimensions": DIMENSIONS,
        "embedding_dtype": "float32",
        "embedding_normalization": "l2",
    }
    if any(config.get(key) != value for key, value in expected.items()):
        raise ValueError("Session 04A feature configuration provenance does not match the pinned source and encoder")
    ordered, manifests, evidence = _frozen_codes(Path(session03), SESSION03_SHA)
    if (config.get("classes") != ordered
            or any(len(ordered[key]) != width for key, width in WIDTHS.items())):
        raise ValueError("Session 04A class columns disagree with the frozen Western Ghats 13 and ESC-50 48 order")
    if config.get("manifest_hashes") != manifests or config.get("evidence_hashes") != evidence:
        raise ValueError("Session 04A manifest or annotation fingerprints disagree with the frozen Session 03 release")

    vocabulary = Path(labels) if labels is not None else root / "birdnet_vocabulary.csv"
    regional = _regional_indices(vocabulary, ordered["western_ghats"], LABELS_SHA)
    if config.get("regional_indices") != regional:
        raise ValueError("Session 04A bird_scores column order disagrees with the verified BirdNET label map")
    manifests = {
        split: root / split / "feature_manifest.json" for split in ("train", "validation")
    }
    snapshots = {
        split: _read(path, f"Finish Session 04A {split} extraction")
        for split, path in manifests.items()
    }

    def verified(split):
        for arrays, rows in load_training(root, dataset, split):
            for row in rows:
                if any(row.get(key) != expected[key] for key in (
                    "encoder_sha256", "preprocessing", "embedding_normalization",
                )):
                    raise ValueError(f"Session 04A row encoder provenance mismatch: {split}")
            yield arrays, rows

    head, report = fit_evaluate(dataset, ordered[dataset], verified("train"), verified("validation"))
    if (config_path.read_bytes() != config_bytes
            or any(path.read_bytes() != snapshots[split] for split, path in manifests.items())):
        raise ValueError("Session 04A input metadata changed during training. Use a completed cache.")
    provenance = expected | {
        "kind": "session04a",
        "feature_version": config["version"],
        "feature_config_sha256": sha256(config_bytes).hexdigest(),
        "fit_split_manifest_sha256": {split: sha256(raw).hexdigest() for split, raw in snapshots.items()},
        "source_manifest_hashes": config["manifest_hashes"],
        "source_evidence_hashes": evidence,
        "regional_birdnet_indices": regional if dataset == "western_ghats" else None,
    }
    return head, report, provenance
