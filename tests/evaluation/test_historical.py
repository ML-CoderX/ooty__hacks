import json
import subprocess
import sys
from pathlib import Path

from training.evaluation.fieldpack import evaluate_fieldpack
from training.evaluation.reporting import compare_baseline


ROOT = Path(__file__).resolve().parents[2]


def test_frozen_fieldpack_recomputes_historical_decisions():
    report = evaluate_fieldpack(ROOT, budgets=(1, 3, 5, 10))
    baseline = json.loads((ROOT / "docs/ai/baseline_v1.json").read_text(encoding="utf-8"))
    assert compare_baseline(report, baseline) == []
    primary = report["discovery"][5]
    assert primary["aggregate"]["lowest_raw"]["rain_ambiguous_reviews"] == 10
    reuse = primary["aggregate"]["lowest_same_pool"]["successful_cross_trial_reuse"]["windows"]
    assert sorted(map(len, reuse.values())) == [3]
    assert report["discovery"][10]["aggregate"]["shola"]["hits"] is None
    assert report["acoustic"]["classification"]["micro_f1"] is None
    assert report["clustering"]["purity"] is None


def test_cli_writes_valid_reports_that_reproduce_byte_for_byte(tmp_path):
    command = [sys.executable, "-m", "training.evaluation", "--output", str(tmp_path)]
    subprocess.run(command, check=True, cwd=ROOT)
    path = tmp_path / "fieldpack-v4-evaluation-v1.json"
    md_path = path.with_suffix(".md")
    first = (path.read_bytes(), md_path.read_bytes())
    parsed = json.loads(first[0])
    assert parsed["regression"]["disagreements"] == []
    assert "historical replay" in first[1].decode()
    assert str(ROOT).encode() not in first[0]
    subprocess.run(command, check=True, cwd=ROOT)
    assert (path.read_bytes(), md_path.read_bytes()) == first
