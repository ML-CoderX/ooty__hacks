"""Run the bounded Colab pilot, then optionally extract frozen feature partitions."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import NamedTemporaryFile
from time import perf_counter

import numpy as np
import onnxruntime as ort
import soundfile as sf

from training.datasets.acquisition import GIB, file_hash
from training.datasets.manifests import json_line
from training.datasets.pipeline import write_zip
from training.datasets.releases import acquire

from .audio import AcousticEncoder, LABELS_SHA, MODEL_SHA, PREPROCESSING, RATE, WINDOW, audio_windows, diagnostics
from .manifests import FrozenInputs, NORMAL_SPLITS, SESSION03_SHA, media_file
from .storage import atomic_file, read_json, run_partition, write_json


def _peak_memory():
    try:
        import resource
    except ImportError:
        return None
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def benchmark(model_dir, media, recordings, regional_classes, *, full_count, threads,
              batch_sizes=(1, 4, 8), sample_limit=8, hop=WINDOW, try_accelerator=False):
    start = perf_counter()
    waves, valid_seconds, sampled = [], 0.0, {}
    for recording in recordings:
        path = media_file(media, recording)
        observed = sf.info(path)
        if (observed.frames, observed.samplerate, observed.channels) != (recording.frames, recording.rate,
                                                                       recording.channels):
            raise ValueError(f"Sampled media header disagrees with audit: {recording.id}")
        for wave in audio_windows(path, hop, sample_limit):
            waves.append(wave.samples)
            valid_seconds += wave.duration
            sampled[recording.dataset] = sampled.get(recording.dataset, 0) + 1
            diagnostics(wave)
    if set(sampled) != {"western_ghats", "esc50"}:
        raise ValueError("Pilot requires verified media from both datasets")
    samples = np.stack(waves)
    decode_seconds = perf_counter() - start
    available = ort.get_available_providers()
    providers = ["CPUExecutionProvider"]
    if try_accelerator and "CUDAExecutionProvider" in available:
        providers.append("CUDAExecutionProvider")
    elif try_accelerator and "DmlExecutionProvider" in available:
        providers.append("DmlExecutionProvider")
    measured, failures = [], {}
    cpu_scores, cpu_embeddings = None, None
    for provider in providers:
        try:
            encoder = AcousticEncoder(model_dir, provider=provider, threads=threads)
            columns = encoder.class_indices(regional_classes)
            scores, embeddings = encoder.infer(samples[:1])
            if provider == "CPUExecutionProvider":
                cpu_scores, cpu_embeddings = scores, embeddings
            if not (np.allclose(scores, cpu_scores, atol=.02, rtol=.005)
                    and np.allclose(embeddings, cpu_embeddings, atol=.005, rtol=.005)):
                raise ValueError("Provider failed the CPU numerical check")
            for size in batch_sizes:
                start = perf_counter()
                first = None
                for at in range(0, len(samples), size):
                    scores, embeddings = encoder.infer(samples[at:at + size])
                    if first is None:
                        first = (scores[:1], embeddings[:1])
                    encoder.compact_scores(scores, columns)
                if not (np.allclose(first[0], cpu_scores, atol=.02, rtol=.005)
                        and np.allclose(first[1], cpu_embeddings, atol=.005, rtol=.005)):
                    raise ValueError(f"Batch size {size} failed numerical check")
                elapsed = perf_counter() - start
                measured.append({"provider": provider, "batch_size": size, "windows": len(samples),
                                 "inference_seconds": elapsed, "windows_per_second": len(samples) / elapsed,
                                 "audio_hours_per_wall_hour": valid_seconds / (elapsed + decode_seconds),
                                 "estimated_fit_wall_hours": (elapsed + decode_seconds) / len(samples)
                                 * full_count / 3600, "peak_process_bytes": _peak_memory()})
                print(f"{provider} batch {size}: {len(samples) / elapsed:.2f} windows/s", flush=True)
        except (RuntimeError, ValueError, MemoryError) as error:
            if provider == "CPUExecutionProvider":
                raise
            measured = [item for item in measured if item["provider"] != provider]
            failures[provider] = str(error)
    best = max(item["windows_per_second"] for item in measured)
    choice = min((item for item in measured if item["windows_per_second"] >= .95 * best),
                 key=lambda item: (item["batch_size"], -item["windows_per_second"]))
    return {"benchmarks": measured, "available_providers": available, "provider_failures": failures,
            "chosen_batch_size": choice["batch_size"], "chosen_provider": choice["provider"],
            "estimated_fit_wall_hours": choice["estimated_fit_wall_hours"], "sampled_datasets": sampled,
            "sampled_source_hashes": [row.sha256 for row in recordings], "decode_and_hash_seconds": decode_seconds,
            "audio_hours_per_wall_hour": choice["audio_hours_per_wall_hour"]}


def _sample(frozen):
    used, selected = set(), []
    for dataset in frozen.class_codes:
        rows = [r for r in frozen.recordings("train") if r.dataset == dataset]
        for row in sorted(rows, key=lambda r: hashlib.sha256(r.id.encode()).digest()):
            if row.group not in used:
                selected.append(row)
                used.add(row.group)
            if sum(r.dataset == dataset for r in selected) == 2:
                break
    return selected


def _resources(scratch, drive):
    scratch.mkdir(parents=True, exist_ok=True)
    if not drive.is_dir():
        raise FileNotFoundError("Mounted Drive project is unavailable")
    target = drive / "embeddings"
    target.mkdir(exist_ok=True)
    with NamedTemporaryFile(dir=target, prefix=".session04-write-check-") as probe:
        probe.write(b"session04")
        probe.flush()
    ram = None
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text().splitlines():
            if line.startswith("MemAvailable:"):
                ram = int(line.split()[1]) * 1024
    scratch_free = shutil.disk_usage(scratch).free
    drive_free = shutil.disk_usage(target).free
    if min(scratch_free, drive_free) < GIB or (ram is not None and ram < GIB):
        raise ValueError("Feature extraction needs 1 GiB available RAM and 1 GiB free on scratch and Drive")
    return {"cpu_count": os.cpu_count(), "available_ram_bytes": ram,
            "temporary_free_bytes": scratch_free, "drive_free_bytes": drive_free}


def _copy_verified(source, target):
    digest = file_hash(source)
    if target.is_file() and file_hash(target) == digest:
        return
    with atomic_file(target) as stage:
        shutil.copyfile(source, stage)
        if file_hash(stage) != digest:
            raise ValueError(f"Drive copy failed verification: {target.name}")


@contextmanager
def _exclusive_worker(scratch):
    """Prevent overlapping runs from cells in the same Colab runtime."""
    scratch.mkdir(parents=True, exist_ok=True)
    with (scratch / ".worker.lock").open("a+b") as lock:
        if sys.platform == "win32":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def run(args):
    support, runtime, drive = args.support, args.runtime, args.drive
    scratch = runtime / "work"
    s03 = args.session03_runtime
    media = s03 / "media"
    resources = _resources(scratch, drive)
    tag = "full-" + SESSION03_SHA[:16]
    saved_zip = drive / "artifacts" / tag / "shola_session03_results.zip"
    archive = saved_zip if saved_zip.is_file() else support / "frozen/shola_session03_results.zip"
    manifest_dirs = (s03 / "full_results", drive / "manifests" / tag)
    frozen = FrozenInputs(archive, scratch / "frozen", manifest_dirs)
    if args.action == "reacquire":
        if args.approve != "REACQUIRE LABELLED AUDIO":
            raise ValueError("Reacquisition requires REACQUIRE LABELLED AUDIO")
        overrides = {name: args.archives / name for name in ("soundscape_data.zip", "ESC-50.zip")
                     if args.archives is not None and (args.archives / name).is_file()}
        existing = sum(p.stat().st_size for folder in ("archives", "media")
                       for p in (s03 / folder).rglob("*") if p.is_file())
        if resources["temporary_free_bytes"] + existing < 25 * GIB:
            raise ValueError("Reacquisition needs 25 GiB across existing data and free scratch")
        acquire(s03, overrides=overrides, progress=lambda n, count, total: print(
            f"{n}: {count / GIB:.2f} GiB", flush=True))
        print("Verified publisher material staged. Run the Session 04 pilot again.", flush=True)
        return

    if not media.is_dir():
        raise FileNotFoundError("Session 03 media directory is missing. See the explicit notebook reacquisition step.")
    hop = WINDOW - round(args.overlap * RATE)
    if not RATE // 2 <= hop <= WINDOW:
        raise ValueError("Overlap must be 0 to 2.5 seconds on the 32 kHz grid")
    counts = {split: frozen.counts(split, hop) for split in NORMAL_SPLITS}
    total = sum(sum(part.values()) for part in counts.values())
    base = {"schema": "session04-features-v1", "hop": hop, "sample_rate": RATE, "window_samples": WINDOW,
            "encoder_sha256": MODEL_SHA, "vocabulary_sha256": LABELS_SHA, "session03_sha256": SESSION03_SHA,
            "preprocessing": PREPROCESSING, "manifest_hashes": frozen.manifest_hashes,
            "evidence_hashes": frozen.evidence_hashes, "bundle_sha256": args.bundle_sha256,
            "runtime": {"onnxruntime": ort.__version__, "numpy": np.__version__, "soundfile": sf.__version__,
                        "libsndfile": sf.__libsndfile_version__}}
    receipt_id = hashlib.sha256(json_line(base).encode()).hexdigest()
    receipt = scratch / f"pilot-{receipt_id}.json"
    drive_cache = drive / "embeddings"
    drive_receipt = drive_cache / "pilots" / receipt_id[:20] / "pilot.json"
    if args.action == "pilot":
        receipt.unlink(missing_ok=True)
        prior = read_json(drive_receipt) if drive_receipt.is_file() else {}
        if prior.get("status") != "PILOT PASS" or prior.get("provenance") != base:
            prior = {}
        threads = prior.get("threads", min(4, os.cpu_count() or 1))
        report = benchmark(support / "models", media, _sample(frozen), frozen.class_codes["western_ghats"],
                           full_count=total, threads=threads, hop=hop, try_accelerator=True)
        for option in report["benchmarks"]:
            if (option["provider"], option["batch_size"]) == (prior.get("chosen_provider"),
                                                              prior.get("chosen_batch_size")):
                report.update(chosen_provider=option["provider"], chosen_batch_size=option["batch_size"],
                              estimated_fit_wall_hours=option["estimated_fit_wall_hours"],
                              audio_hours_per_wall_hour=option["audio_hours_per_wall_hour"])
                break
        report.update(status="PILOT PASS", expected_windows=counts, resources=resources, provenance=base,
                      threads=threads)
        write_json(drive_receipt, report)
        write_json(receipt, report)
        print(json.dumps({key: report[key] for key in ("sampled_datasets", "expected_windows", "chosen_provider",
                         "chosen_batch_size", "estimated_fit_wall_hours", "resources")}, indent=2), flush=True)
        print("PILOT PASS", flush=True)
        return

    approvals = {"full": "EXTRACT", "development": "EXTRACT DEVELOPMENT", "sealed-test": "SEAL TEST FEATURES"}
    if args.approve != approvals[args.action]:
        raise ValueError(f"Explicit approval required: {approvals[args.action]}")
    if not receipt.is_file():
        raise ValueError("Run a passing pilot for this configuration before extracting")
    report = read_json(receipt)
    if report["status"] != "PILOT PASS" or report["provenance"] != base:
        raise ValueError("Passing pilot receipt disagrees with this run")
    provider, batch, threads = report["chosen_provider"], report["chosen_batch_size"], report["threads"]
    base |= {"provider": provider, "batch_size": batch, "threads": threads}
    version = hashlib.sha256(json_line(base).encode()).hexdigest()[:20]
    category, splits, kind = {
        "full": ("fit", NORMAL_SPLITS, "fit"),
        "development": ("development", ("development",), "development"),
        "sealed-test": ("sealed-final-test", ("test",), "sealed-test"),
    }[args.action]
    root = drive_cache / category / f"session04-{version}"
    encoder = AcousticEncoder(support / "models", provider=provider, threads=threads)
    parts, elapsed_start = {}, perf_counter()
    for split in splits:
        parts[split] = run_partition(root, scratch / category / version, split, frozen.recordings(split),
                                     media, encoder, frozen.class_codes, frozen.intervals,
                                     base | {"version": version, "kind": kind}, batch_size=batch)
    _copy_verified(support / "models/labels.csv", root / "birdnet_vocabulary.csv")
    _copy_verified(support / "models/model.json", root / "model.json")
    summary = {"status": "EXTRACTION COMPLETE", "kind": kind, "version": version,
               "windows": {key: value["datasets"] for key, value in parts.items()},
               "run_seconds_including_resume": perf_counter() - elapsed_start,
               "peak_process_bytes": _peak_memory(),
               "note": "Prediction and taxonomy coverage are diagnostic counts. No recognition was evaluated."}
    write_json(root / "summary.json", summary)
    if kind != "sealed-test":
        write_json(root / "task_taxonomy.json", frozen.taxonomy)
        write_json(root / "unknown_species.json", frozen.unknown)
    if kind == "fit":
        files = {name: (root / name).read_bytes() for name in
                 ("feature_config.json", "summary.json", "model.json", "task_taxonomy.json", "unknown_species.json")}
        files |= {f"{split}/feature_manifest.json": (root / split / "feature_manifest.json").read_bytes()
                  for split in splits}
        files["pilot.json"] = receipt.read_bytes()
        artifact = write_zip(scratch / "shola_session04_results.zip", files)
        _copy_verified(artifact, root / artifact.name)
        print(f"Results ZIP: {root / artifact.name}", flush=True)
    print(f"EXTRACTION COMPLETE | {category}/session04-{version}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("pilot", "full", "development", "sealed-test", "reacquire"))
    for name in ("support", "runtime", "drive", "session03-runtime"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--bundle-sha256", required=True)
    parser.add_argument("--approve", default="")
    parser.add_argument("--overlap", type=float, default=0)
    parser.add_argument("--archives", type=Path)
    args = parser.parse_args()
    try:
        with _exclusive_worker(args.runtime / "work"):
            run(args)
    except Exception:
        if args.action == "pilot":
            print("PILOT FAIL", flush=True)
        raise


if __name__ == "__main__":
    main()
