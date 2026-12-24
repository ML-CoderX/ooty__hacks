"""Paste into a new Colab cell after Session 04 prints EXTRACTION COMPLETE."""

import hashlib
import hmac
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

FIT_SHA256 = "de4af888a9c8bf36d9b2b804e85c5f39952ab183dc2c04dfa3a7b7a328ac6e46"


def checked_upload(uploaded, expected):
    if len(uploaded) != 1:
        raise ValueError("Select exactly one shola_fit.zip")
    data = next(iter(uploaded.values()))
    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), expected):
        raise ValueError("Fit ZIP SHA-256 mismatch")
    return data


def run_after_04():
    from google.colab import files

    if "_SESSION04_CONFIG" not in globals() or "activate_bundle" not in globals():
        raise RuntimeError("Run the Session 04 launcher and complete fit extraction first")
    archive, runtime, _, project, support, python = _SESSION04_CONFIG
    activate_bundle(archive, support, SESSION04_BUNDLE_SHA256)
    completed = []
    for run in (project / "embeddings/fit").glob("session04-*"):
        summary = run / "summary.json"
        if run.is_symlink() or not summary.is_file():
            continue
        info = json.loads(summary.read_bytes())
        if (info.get("status") == "EXTRACTION COMPLETE" and info.get("kind") == "fit"
                and all((run / split / "feature_manifest.json").is_file() for split in ("train", "validation"))):
            completed.append(run)
    if len(completed) != 1:
        raise ValueError("Exactly one completed Session 04 fit extraction is required")
    output = project / "artifacts/prototypes" / completed[0].name
    before = set(output.glob("fit-*/shola_validation_heads.zip"))
    runtime.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=runtime, prefix="fit-upload-") as temporary:
        uploaded = files.upload(target_dir=temporary)
        package = Path(temporary) / "shola_fit.zip"
        package.write_bytes(checked_upload(uploaded, FIT_SHA256))
        subprocess.run([str(python), "-I", "-B", str(package), "--support", str(support),
                        "--project", str(project), "--run", completed[0].name], check=True)
    results = set(output.glob("fit-*/shola_validation_heads.zip")) - before
    if len(results) != 1:
        raise RuntimeError("Could not identify the new validation archive")
    result = results.pop()
    print("Validation results and model weights:", result)
    files.download(str(result))


if __name__ == "__main__":
    run_after_04()
