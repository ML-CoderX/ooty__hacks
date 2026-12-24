"""Build the reproducible private Session 04 support ZIP and pin both entry points."""

import argparse
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from training.datasets.acquisition import file_hash
from training.datasets.packaging import CODE, EVALUATION

from .audio import LABELS_SHA, MODEL_SHA
from .manifests import SESSION03_SHA
from .storage import atomic_file

BUNDLE = Path("training/colab/shola_session04_bundle.zip")
LAUNCHER = Path("training/colab/session04_launcher.py")
NOTEBOOK = Path("training/notebooks/02_extract_embeddings.ipynb")
ARCHIVE = Path("work/session03-full-3cf0f84f3bf979f2/shola_session03_results.zip")
EXTRA = ("__init__.py", "audio.py", "manifests.py", "runner.py", "storage.py")
STATIC = ("training/colab/session04-requirements.txt", "training/colab/BirdNET-MODEL_LICENSE.txt",
          "training/colab/BirdNET-ACCEPTABLE_USE.txt", "training/colab/session04-model.json")


def build_bundle(root, output, archive):
    for path, pin in ((root / "models/bird.onnx", MODEL_SHA), (root / "models/labels.csv", LABELS_SHA),
                      (archive, SESSION03_SHA)):
        if file_hash(path) != pin:
            raise ValueError(f"Bundle input SHA-256 mismatch: {path.name}")
    files = {name: root / name for name in (
        *(f"training/features/{name}" for name in EXTRA),
        *(f"training/datasets/{name}" for name in CODE),
        *(f"training/evaluation/{name}" for name in EVALUATION),
        *STATIC[:-1], "models/bird.onnx", "models/labels.csv",
    )}
    files.update({"frozen/shola_session03_results.zip": archive, "models/model.json": root / STATIC[-1]})
    manifest = {"version": "session04-v1", "python_minimum": [3, 12],
                "files": {name: file_hash(source) for name, source in sorted(files.items())}}

    def info(name):
        entry = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
        entry.create_system = 3
        entry.external_attr = 0o100644 << 16
        return entry

    with atomic_file(output) as stage, ZipFile(stage, "w", compression=ZIP_STORED) as package:
        package.writestr(info("bundle.json"), json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        for name, path in sorted(files.items()):
            with package.open(info(name), "w") as target, path.open("rb") as source:
                while buffer := source.read(1024 * 1024):
                    target.write(buffer)
    return file_hash(output)


def pin_entrypoints(root, digest):
    launcher = root / LAUNCHER
    script = launcher.read_text(encoding="utf-8")
    script, count = re.subn(r'^SESSION04_BUNDLE_SHA256 = "[^"]+"$',
                            f'SESSION04_BUNDLE_SHA256 = "{digest}"', script, flags=re.M)
    if count != 1:
        raise ValueError("Expected exactly one hardcoded launcher SHA-256")
    launcher.write_text(script, encoding="utf-8", newline="\n")
    notebook = root / NOTEBOOK
    contents = json.loads(notebook.read_text(encoding="utf-8"))
    pilot = next(cell for cell in contents["cells"] if cell["id"] == "session04-pilot")
    pilot["source"] = script.splitlines(keepends=True)
    notebook.write_text(json.dumps(contents, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{BUNDLE.as_posix()} | SHA-256 {digest}")
    print(f"{LAUNCHER.as_posix()} | SHA-256 {hashlib.sha256(launcher.read_bytes()).hexdigest()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--session03", type=Path)
    args = parser.parse_args()
    root = args.root
    digest = build_bundle(root, root / BUNDLE, args.session03 or root / ARCHIVE)
    pin_entrypoints(root, digest)


if __name__ == "__main__":
    main()
