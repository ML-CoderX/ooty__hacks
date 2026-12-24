"""Verified, resumable feature shards and the split-restricted training reader."""

from collections import Counter
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

import numpy as np
import soundfile as sf

from training.datasets.acquisition import file_hash
from training.datasets.manifests import json_line

from .audio import DIMS, MODEL_SHA, PREPROCESSING, RATE, SCORES, audio_windows, diagnostics, window_count
from .manifests import NORMAL_SPLITS, media_file, window_truth


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


@contextmanager
def atomic_file(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", suffix=".part", delete=False) as fp:
        stage = Path(fp.name)
    try:
        yield stage
        with stage.open("r+b") as fp:
            os.fsync(fp.fileno())
        stage.replace(path)
    finally:
        stage.unlink(missing_ok=True)


def write_json(path, data):
    with atomic_file(path) as stage:
        stage.write_text(json_line(data) + "\n", encoding="utf-8", newline="\n")


def _id(record, start):
    return f"{record.id}@{start:010d}"


def _fingerprint(values):
    return hashlib.sha256(json_line(values).encode()).hexdigest()


def _validate_shard(arrays, rows, header, expected_ids=None):
    count = len(rows)
    embeddings = arrays.get("embeddings")
    if embeddings is None or embeddings.dtype != np.float32 or embeddings.shape != (count, DIMS):
        raise ValueError("Incorrect embedding dimensions or data type")
    ids = [row["observation_id"] for row in rows]
    if len(set(ids)) != count or len(ids) != header["windows"] or (expected_ids is not None and ids != expected_ids):
        raise ValueError("Duplicate, missing, or unordered feature observation IDs")
    if header["row_ids_sha256"] != _fingerprint(ids):
        raise ValueError("Feature row alignment fingerprint mismatch")
    if any((row["split"], row["dataset"]) != (header["split"], header["dataset"]) for row in rows):
        raise ValueError("Feature rows contain a different dataset or split")
    norms = np.linalg.norm(embeddings, axis=1)
    if not np.isfinite(embeddings).all() or np.any((norms != 0) & (np.abs(norms - 1) > 2e-5)):
        raise ValueError("Non-finite or incorrectly normalized embeddings")
    widths = {"bird_scores": header["regional_width"], "top_indices": 5, "top_scores": 5,
              "taxon_indices": header["taxon_width"], "taxon_scores": header["taxon_width"],
              "environment_scores": header["environment_width"]}
    if header["split"] != "test":
        widths.update(targets=header["target_width"], target_mask=header["target_width"])
    if set(arrays) != {"embeddings", *widths}:
        raise ValueError("Missing or unexpected aligned feature arrays")
    for name, width in widths.items():
        values = arrays[name]
        if values.shape != (count, width):
            raise ValueError(f"Incorrect aligned array dimensions: {name}")
        if name.endswith("_indices"):
            if values.dtype != np.int32 or np.any((values < 0) | (values >= SCORES)):
                raise ValueError(f"Invalid vocabulary indices: {name}")
        elif name.endswith("_scores"):
            if values.dtype != np.float32 or not np.isfinite(values).all() or np.any((values < 0) | (values > 1)):
                raise ValueError(f"Invalid model scores: {name}")
        elif values.dtype != np.bool_:
            raise ValueError(f"Invalid truth mask type: {name}")
    if "targets" in arrays and np.any(arrays["targets"] & ~arrays["target_mask"]):
        raise ValueError("Positive evidence falls outside the evaluation mask")
    return norms


def write_shard(path, arrays, rows, header, expected_ids):
    _validate_shard(arrays, rows, header, expected_ids)
    numeric = io.BytesIO()
    np.savez(numeric, **arrays)
    with atomic_file(path) as stage, ZipFile(stage, "w") as bundle:
        bundle.writestr("arrays.npz", numeric.getbuffer())
        bundle.writestr("rows.jsonl", "".join(json_line(row) + "\n" for row in rows), ZIP_DEFLATED)
        bundle.writestr("shard.json", json_line(header))


def _read_shard(path, digest, expected_header=None, expected_ids=None):
    if not path.is_file() or file_hash(path) != digest:
        raise ValueError(f"Missing shard or SHA-256 fingerprint mismatch: {path.name}")
    try:
        with ZipFile(path) as bundle:
            if sorted(bundle.namelist()) != ["arrays.npz", "rows.jsonl", "shard.json"]:
                raise ValueError(f"Unexpected feature shard contents: {path.name}")
            header = json.loads(bundle.read("shard.json"))
            rows = [json.loads(line) for line in bundle.read("rows.jsonl").splitlines()]
            with np.load(io.BytesIO(bundle.read("arrays.npz")), allow_pickle=False) as data:
                arrays = {name: data[name] for name in data.files}
    except (BadZipFile, EOFError, KeyError) as error:
        raise ValueError(f"Malformed feature shard: {path.name}") from error
    if expected_header is not None and header != expected_header:
        raise ValueError("Shard belongs to a different plan, dataset, split or version")
    norms = _validate_shard(arrays, rows, header, expected_ids)
    return arrays, rows, header, norms


def _plan(records, split, hop, shard_windows):
    if len({r.id for r in records}) != len(records):
        raise ValueError("Duplicate recording observation IDs")
    if not records or any(r.split != split for r in records):
        raise ValueError("Empty or mismatched extraction split")
    batches = []
    active, size, dataset = [], 0, None
    for r in sorted(records, key=lambda r: (r.dataset, r.id)):
        count = window_count(r.frames, r.rate, hop)
        if count <= 0:
            raise ValueError(f"No verified audio frames: {r.id}")
        if active and (r.dataset != dataset or size + count > shard_windows):
            batches.append(active)
            active, size = [], 0
        active.append(r)
        size += count
        dataset = r.dataset
    return batches + [active]


def _extract(records, media, encoder, classes, intervals, hop, batch_size, regional):
    pieces, rows, pending = [], [], []

    def flush():
        scores, embeddings = encoder.infer(np.stack(pending))
        pieces.append(encoder.compact_scores(scores, regional) | {"embeddings": embeddings})
        pending.clear()

    truth, masks = [], []
    for record in records:
        path = media_file(media, record)
        info = sf.info(path)
        if (info.frames, info.samplerate, info.channels) != (record.frames, record.rate, record.channels):
            raise ValueError(f"Media header differs from audit: {record.id}")
        for wave in audio_windows(path, hop):
            start = wave.start / RATE
            end = start + wave.duration
            quality = diagnostics(wave)
            row = {"observation_id": _id(record, wave.start), "recording_observation_id": record.id,
                   "parent_recording_id": record.parent, "dataset": record.dataset, "split": record.split,
                   "independence_group": record.group, "site": record.site, "source_group": record.source,
                   "official_split": record.official_split, "start_sample": wave.start,
                   "start_seconds": start, "end_seconds": end, "valid_duration": wave.duration,
                   "audio_quality": quality, "source_flags": list(record.flags), "media_sha256": record.sha256,
                   "encoder_sha256": MODEL_SHA, "preprocessing": PREPROCESSING,
                   "embedding_normalization": "l2"}
            if record.split != "test":
                if record.dataset == "western_ghats":
                    annotations = intervals.get(record.id, ())
                    positive, mask = window_truth(classes, annotations, start, end)
                    row["positive_labels"] = sorted({label for a, b, label in annotations
                                                     if min(b, end) > max(a, start)})
                    row["label_scope"] = "positive-interval" if row["positive_labels"] else "unannotated"
                else:
                    positive = [code == record.clip_label for code in classes]
                    mask = positive.copy()
                    row["positive_labels"] = [record.clip_label] if record.clip_label else []
                    row["label_scope"] = "weak-source-clip" if record.clip_label else "unannotated"
                truth.append(positive)
                masks.append(mask)
            rows.append(row)
            pending.append(wave.samples)
            if len(pending) == batch_size:
                flush()
    if pending:
        flush()
    arrays = {key: np.concatenate([part[key] for part in pieces]) for key in pieces[0]}
    if rows[0]["split"] != "test":
        arrays.update(targets=np.asarray(truth, dtype=bool), target_mask=np.asarray(masks, dtype=bool))
    return arrays, rows


def run_partition(root, scratch, split, records, media, encoder, classes, intervals, config,
                  *, batch_size, shard_windows=1024):
    root, scratch = Path(root), Path(scratch)
    allowed = {"fit": NORMAL_SPLITS, "development": ("development",), "sealed-test": ("test",)}
    if split not in allowed.get(config["kind"], ()):
        raise ValueError("Extraction split and storage policy disagree")
    plan = _plan(records, split, config["hop"], shard_windows)
    identity = root / "feature_config.json"
    layout = encoder.prediction_layout()
    regional = encoder.class_indices(classes["western_ghats"])
    contract = config | {"classes": classes, "regional_indices": regional, "prediction_layout": layout,
                         "embedding_dimensions": DIMS, "embedding_dtype": "float32",
                         "embedding_normalization": "l2", "score_semantics": "uncalibrated sigmoid"}
    if identity.exists() and read_json(identity) != contract:
        raise ValueError("Feature directory already belongs to a different configuration")
    if not identity.exists():
        write_json(identity, contract)
    root_report = root / split / "feature_manifest.json"
    expected_datasets = {records[0].dataset for records in plan}
    windows = reused = zero = 0
    norm_min, norm_max = float("inf"), 0.0
    sources, flags, taxon_rows, top_taxa = Counter(), Counter(), Counter(), Counter()
    support, shards = {}, []
    groups_by_label, parents_by_label = {}, {}
    by_dataset = Counter()
    for number, group in enumerate(plan):
        dataset = group[0].dataset
        expected = [_id(r, j * config["hop"]) for r in group
                    for j in range(window_count(r.frames, r.rate, config["hop"]))]
        header = {"version": config["version"], "config_sha256": _fingerprint(contract),
                  "dataset": dataset, "split": split, "windows": len(expected), "row_ids_sha256": _fingerprint(expected),
                  "regional_width": len(regional), "taxon_width": sum(b - a for a, b in layout["taxon_slices"].values()),
                  "environment_width": len(layout["environment_indices"]), "target_width": len(classes[dataset])}
        relative = Path(split) / dataset / f"shard-{number:04d}.zip"
        output, staged = root / relative, scratch / relative
        commit = output.with_suffix(".sha256.json")
        try:
            recorded = read_json(commit)
            if recorded["header"] != header:
                raise ValueError("Shard checkpoint belongs to a different extraction plan")
            digest = recorded["sha256"]
            arrays, rows, _, norms = _read_shard(output, digest, header, expected)
            reused += 1
        except (OSError, ValueError, KeyError, TypeError):
            arrays, rows = _extract(group, media, encoder, classes[dataset], intervals, config["hop"], batch_size,
                                    regional)
            write_shard(staged, arrays, rows, header, expected)
            digest = file_hash(staged)
            arrays, rows, _, norms = _read_shard(staged, digest, header, expected)
            with atomic_file(output) as transfer:
                shutil.copyfile(staged, transfer)
                if file_hash(transfer) != digest:
                    raise ValueError("Destination shard copy did not verify")
            write_json(commit, {"header": header, "sha256": digest})
            staged.unlink()
        print(f"{split}/{dataset} shard {number + 1}/{len(plan)} | {len(rows)} rows", flush=True)
        shards.append({"path": relative.as_posix(), "sha256": digest, "header": header})
        windows += len(rows)
        by_dataset[dataset] += len(rows)
        sources.update(row["recording_observation_id"] for row in rows)
        flags.update(flag for row in rows for flag in row["audio_quality"]["flags"] + row["source_flags"])
        if split != "test":
            flags.update(row["label_scope"] for row in rows)
        for taxon in layout["taxon_slices"]:
            taxon_rows[taxon] += len(rows)
        top_taxa.update(encoder.labels[int(i)]["taxon_group"] for i in arrays["top_indices"].flat)
        zero += int(np.count_nonzero(norms == 0))
        norm_min, norm_max = min(norm_min, float(norms.min())), max(norm_max, float(norms.max()))
        if split != "test":
            for idx, code in enumerate(classes[dataset]):
                entry = support.setdefault(code, {"positive_windows": 0, "evaluated_pairs": 0,
                                                   "usable_positive_windows": 0})
                entry["positive_windows"] += int(np.count_nonzero(arrays["targets"][:, idx]))
                entry["evaluated_pairs"] += int(np.count_nonzero(arrays["target_mask"][:, idx]))
                for row, positive in zip(rows, arrays["targets"][:, idx], strict=True):
                    if positive and row["audio_quality"]["usable"]:
                        entry["usable_positive_windows"] += 1
                        groups_by_label.setdefault(code, set()).add(row["independence_group"])
                        parents_by_label.setdefault(code, set()).add(row["parent_recording_id"])
    expected_sources = {r.id: window_count(r.frames, r.rate, config["hop"]) for r in records}
    if sources != expected_sources or set(by_dataset) != expected_datasets:
        raise ValueError("Missing or duplicated window coverage")
    for code, item in support.items():
        item["usable_positive_groups"] = len(groups_by_label.get(code, ()))
        item["usable_positive_parents"] = len(parents_by_label.get(code, ()))
    report = {"split": split, "version": config["version"], "windows": windows, "datasets": dict(by_dataset),
              "source_windows": dict(sources), "flags": dict(flags), "shards": shards, "reused_shards": reused,
              "embedding_norm": {"min": norm_min, "max": norm_max, "zero": zero},
              "class_support": support, "taxon_prediction_rows": dict(taxon_rows),
              "global_top_taxon_slots": dict(top_taxa), "vocabulary_coverage": layout["vocabulary_coverage"]}
    write_json(root_report, report)
    return report


def load_training(root, dataset, split):
    """Yield verified (arrays, aligned metadata) only from a completed fitting partition."""
    if split not in NORMAL_SPLITS:
        raise ValueError("The fit loader accepts train and validation only")
    root = Path(root)
    contract = read_json(root / "feature_config.json")
    if contract.get("kind") != "fit" or dataset not in contract["classes"]:
        raise ValueError("Expected a fitting cache and an admitted dataset")
    index = read_json(root / split / "feature_manifest.json")
    if index["split"] != split or index["version"] != contract["version"] or dataset not in index["datasets"]:
        raise ValueError("Selected dataset or split does not match the feature manifest")
    seen, counts = set(), Counter()
    for record in index["shards"]:
        header = record["header"]
        if header["dataset"] != dataset:
            continue
        rel = Path(record["path"])
        if (rel.parts[:2] != (split, dataset) or len(rel.parts) != 3
                or not rel.name.startswith("shard-") or rel.suffix != ".zip"
                or (header["split"], header["version"]) != (split, contract["version"])
                or header["config_sha256"] != _fingerprint(contract)):
            raise ValueError("Invalid fitting shard path or provenance")
        path = root / rel
        if not path.resolve().is_relative_to((root / split / dataset).resolve()) or path.is_symlink():
            raise ValueError("Fitting shard escapes its partition")
        arrays, rows, _, _ = _read_shard(path, record["sha256"], header)
        ids = {row["observation_id"] for row in rows}
        if seen & ids:
            raise ValueError("Duplicate feature IDs across fitting shards")
        seen.update(ids)
        counts.update(row["recording_observation_id"] for row in rows)
        yield arrays, rows
    expected = {key: count for key, count in index["source_windows"].items() if key.startswith(dataset + "/")}
    if len(seen) != index["datasets"][dataset] or counts != expected:
        raise ValueError("Fitting partition is missing expected feature rows")
