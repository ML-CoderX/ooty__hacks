import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile

import pytest

from test_audio import ROOT
from test_manifests import ARCHIVE


def test_benchmark_runs_real_audio_with_safe_provider_and_sizes(tmp_path):
    from training.features.manifests import FrozenInputs
    from training.features.runner import benchmark

    inputs = FrozenInputs(ARCHIVE, tmp_path / "manifests")
    available = {
        "western_ghats/WGH_0001_001_20181128_065000.flac":
            ROOT / "FieldPack/WGH_0001_001_20181128_065000.flac",
        "esc50/1-17367-A-10.wav": ROOT / "FieldPack/noise/1-17367-A-10.wav",
    }
    media = tmp_path / "media"
    rows = [r for r in inputs.recordings("development") if r.id in available]
    assert len(rows) == 2
    for row in rows:
        target = media / row.path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(available[row.id], target)
    result = benchmark(ROOT / "models", media, rows, inputs.class_codes["western_ghats"],
                       full_count=50_156, threads=2, batch_sizes=(1, 4), sample_limit=3)
    assert result["chosen_provider"] == "CPUExecutionProvider"
    assert result["chosen_batch_size"] in {1, 4}
    assert {row["batch_size"] for row in result["benchmarks"]} == {1, 4}
    assert result["sampled_datasets"] == {"esc50": 2, "western_ghats": 3}
    assert all(item["windows_per_second"] > 0 for item in result["benchmarks"])


def test_launcher_verifies_hash_and_inventory_before_publishing(tmp_path):
    from training.colab.session04_launcher import activate_bundle

    path = tmp_path / "support.zip"
    with ZipFile(path, "w") as bundle:
        bundle.writestr("worker.py", b"valid")
        bundle.writestr("bundle.json", json.dumps({"version": "session04-v1", "python_minimum": [3, 12],
                                                   "files": {"worker.py": hashlib.sha256(b"valid").hexdigest()}}))
    pin = hashlib.sha256(path.read_bytes()).hexdigest()
    destination = tmp_path / "unpacked"
    with pytest.raises(ValueError, match="SHA-256"):
        activate_bundle(path, destination, "0" * 64)
    assert not destination.exists()
    assert activate_bundle(path, destination, pin) == destination
    (destination / "worker.py").write_bytes(b"tamper")
    with pytest.raises(ValueError, match="SHA-256"):
        activate_bundle(path, destination, pin)


def test_colab_notebook_and_launcher_have_the_same_pinned_bootstrap():
    support = ROOT / "training/colab/shola_session04_bundle.zip"
    pin = hashlib.sha256(support.read_bytes()).hexdigest()
    launcher = (ROOT / "training/colab/session04_launcher.py").read_text(encoding="utf-8")
    note = json.loads((ROOT / "training/notebooks/02_extract_embeddings.ipynb").read_text(encoding="utf-8"))
    setup = next(cell for cell in note["cells"] if cell["id"] == "session04-pilot")
    assert launcher.rstrip() == "".join(setup["source"]).rstrip()
    assert pin in launcher
    for cell in note["cells"]:
        if cell["cell_type"] == "code":
            compile("".join(cell["source"]), cell["id"], "exec")
    with ZipFile(support) as bundle:
        names = set(bundle.namelist())
        assert {"models/bird.onnx", "models/labels.csv", "models/model.json", "bundle.json",
                "frozen/shola_session03_results.zip", "training/datasets/releases.py"} <= names
        assert [name for name in names if name.endswith(".onnx")] == ["models/bird.onnx"]
        assert not [name for name in names if Path(name).suffix in {".wav", ".flac"}]


def test_standalone_pilot_uses_isolated_bundle_without_downloading_missing_media(tmp_path, capfd):
    note = json.loads((ROOT / "training/notebooks/02_extract_embeddings.ipynb").read_text(encoding="utf-8"))
    pilot = next(cell for cell in note["cells"] if cell["id"] == "session04-pilot")
    project, previous = tmp_path / "drive", tmp_path / "session03"
    project.mkdir()
    namespace = {"__name__": "__main__", "SESSION04_SETUP_ONLY": True, "SESSION04_WORKER_PYTHON": sys.executable,
                 "SESSION04_LOCAL": (ROOT / "training/colab/shola_session04_bundle.zip",
                                    tmp_path / "runtime", previous, project)}
    exec(compile("".join(pilot["source"]), pilot["id"], "exec"), namespace)
    with pytest.raises(subprocess.CalledProcessError):
        namespace["session04"]()
    output = capfd.readouterr()
    assert "PILOT FAIL" in output.out
    assert "Session 03 media directory is missing" in output.err
    assert not previous.exists()
    assert not (project / "embeddings/pilots").exists()


def test_repeated_pilot_keeps_the_previous_passing_batch_for_resume(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from training.features import runner

    project, previous = tmp_path / "drive", tmp_path / "session03"
    project.mkdir()
    (previous / "media").mkdir(parents=True)
    frozen = tmp_path / "support/frozen"
    frozen.mkdir(parents=True)
    shutil.copyfile(ARCHIVE, frozen / "shola_session03_results.zip")
    choices = iter([4, 1])

    def benchmark_twice(*args, **kwargs):
        provider = "CPUExecutionProvider"
        return {"benchmarks": [{"provider": provider, "batch_size": size, "estimated_fit_wall_hours": 1,
                                "audio_hours_per_wall_hour": 20} for size in [1, 4, 8]],
                "chosen_provider": provider, "chosen_batch_size": next(choices), "sampled_datasets": {},
                "estimated_fit_wall_hours": 1}

    monkeypatch.setattr(runner, "benchmark", benchmark_twice)
    args = SimpleNamespace(support=frozen.parent, runtime=tmp_path / "runtime", drive=project,
                           session03_runtime=previous, action="pilot", overlap=0, bundle_sha256="fixture")
    runner.run(args)
    runner.run(args)
    path, = project.glob("embeddings/pilots/*/pilot.json")
    assert json.loads(path.read_text())["chosen_batch_size"] == 4
