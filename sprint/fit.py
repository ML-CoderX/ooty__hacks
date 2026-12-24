"""Run the isolated train/validation heads from the same verified 04A environment."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile


def select_run(folder, name=None):
    candidates = []
    for run in sorted(folder.glob("session04-*")):
        if name is not None and run.name != name:
            continue
        if run.is_symlink() or not (run / "summary.json").is_file():
            continue
        summary = json.loads((run / "summary.json").read_bytes())
        if (summary.get("status") == "EXTRACTION COMPLETE" and summary.get("kind") == "fit"
                and all((run / part / "feature_manifest.json").is_file() for part in ("train", "validation"))):
            candidates.append(run)
    if len(candidates) != 1:
        raise ValueError(f"Choose one completed feature run with --run. Options: {[p.name for p in candidates]}")
    return candidates[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True, help="SholaSignal Drive directory")
    parser.add_argument("--support", type=Path, required=True, help="Session 04 verified support directory")
    parser.add_argument("--run", help="One session04-* name, needed only when several fit runs exist")
    args = parser.parse_args()
    support = args.support.resolve()
    root = select_run(args.project / "embeddings" / "fit", args.run)
    out = args.project / "artifacts" / "prototypes" / root.name
    out.mkdir(parents=True, exist_ok=True)
    attempt = next(out / f"fit-{i:03d}" for i in range(1, 1000) if not (out / f"fit-{i:03d}").exists())
    attempt.mkdir()
    entry = ("import runpy, sys; sys.path[:0] = sys.argv[1:3]; del sys.argv[1:3];"
             "runpy.run_module('sprint.training', run_name='__main__')")
    for dataset in ("western_ghats", "esc50"):
        print("Training and validating", dataset, flush=True)
        subprocess.run([sys.executable, "-I", "-B", "-c", entry, str(Path(sys.argv[0]).resolve()),
                        str(support), "--features", str(root), "--session03",
                        str(support / "frozen/shola_session03_results.zip"), "--labels",
                        str(support / "models/labels.csv"), "--dataset", dataset,
                        "--output", str(attempt / dataset)], check=True)
    files = sorted(p for p in attempt.rglob("*") if p.is_file() and p.suffix in {".json", ".npz"})
    for dataset in ("western_ghats", "esc50"):
        if {p.suffix for p in files if p.parent == attempt / dataset} != {".json", ".npz"}:
            raise ValueError(f"Missing model or report for {dataset}")
    archive = attempt / "shola_validation_heads.zip"
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as bundle:
        for path in files:
            bundle.write(path, path.relative_to(attempt).as_posix())
    print("Validation results and model weights:", archive, flush=True)
