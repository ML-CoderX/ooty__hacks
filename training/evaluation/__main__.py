"""Command-line historical evaluation."""

import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from .fieldpack import COMMAND, evaluate_fieldpack
from .reporting import compare_baseline, render_markdown


def _write(path, contents):
    with NamedTemporaryFile(dir=path.parent, delete=False, mode="wb") as handle:
        temporary = Path(handle.name)
        handle.write(contents.encode("utf-8"))
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="project directory with frozen inputs")
    parser.add_argument("--output", type=Path, help="report directory (default: docs/ai/reports)")
    parser.add_argument("--budgets", type=int, nargs="+", default=[5], help="additional nonnegative budgets")
    args = parser.parse_args()
    if any(b < 0 for b in args.budgets):
        parser.error("budgets must be nonnegative")
    report = evaluate_fieldpack(args.root, budgets=sorted(set(args.budgets)))
    if set(args.budgets) != {5}:
        report["reproduction_command"] = COMMAND + " --budgets " + " ".join(map(str, sorted(set(args.budgets))))
    baseline = json.loads((args.root / "docs/ai/baseline_v1.json").read_bytes())
    differences = compare_baseline(report, baseline)
    report["regression"] = dict(baseline=baseline["baseline_id"], disagreements=differences)
    output = args.output or args.root / "docs/ai/reports"
    output.mkdir(parents=True, exist_ok=True)
    stem = "fieldpack-v4-evaluation-v1"
    _write(output / f"{stem}.json", json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    _write(output / f"{stem}.md", render_markdown(report))
    print(f"Wrote {stem}.json and {stem}.md. Regression disagreements: {len(differences)}.")
    return int(bool(differences))


if __name__ == "__main__":
    raise SystemExit(main())
