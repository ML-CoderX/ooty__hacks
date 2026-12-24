"""Build the portable Session 03 bundle from an explicit allowlist."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from .bootstrap import verify_bundle as verify_bundle
from .metadata import fieldpack_exclusions

CODE = (
    "__init__.py", "acquisition.py", "metadata.py", "quality.py", "splitting.py", "manifests.py",
    "releases.py", "pipeline.py", "smoke.py", "sources.json", "esc_audio_tree.json",
)
EVALUATION = ("__init__.py", "splits.py")
METADATA = ("annotation.csv", "species.csv", "index.json", "esc.csv")
NOTEBOOK = Path("training/notebooks/01_prepare_data.ipynb")
BUNDLE = Path("training/colab/shola_session03_bundle.zip")


def build_bundle(root, destination):
    root, destination = Path(root), Path(destination)
    files = {name: (root / name).read_bytes() for name in [
        *(f"training/datasets/{name}" for name in CODE),
        *(f"training/evaluation/{name}" for name in EVALUATION),
        "training/colab/requirements.txt",
    ]}
    files.update({f"metadata/{name}": (root / "work" / name).read_bytes() for name in METADATA})
    files["metadata/esc50_attribution.txt"] = (root / "FieldPack" / "ESC-license.txt").read_bytes()
    files["metadata/fieldpack_exclusions.json"] = (
        json.dumps(fieldpack_exclusions(root / "FieldPack"), sort_keys=True, indent=2) + "\n"
    ).encode()
    manifest = {"version": "session03-v1", "python_minimum": [3, 12],
                "files": {name: hashlib.sha256(value).hexdigest() for name, value in sorted(files.items())}}
    files["bundle.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = destination.with_name(destination.name + ".tmp")
    with ZipFile(stage, "w", compression=ZIP_STORED) as out:
        for name, content in sorted(files.items()):
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            out.writestr(info, content)
    stage.replace(destination)
    return destination


def pin_notebook(root, digest):
    notebook = root / NOTEBOOK
    value = json.loads(notebook.read_text(encoding="utf-8"))
    cell = next(c for c in value["cells"] if c["id"] == "step-02")
    source = "".join(cell["source"])
    rest = source.split("# End embedded bootstrap\n", 1)[-1]
    bootstrap = (root / "training/datasets/bootstrap.py").read_text(encoding="utf-8").rstrip()
    content = f'BUNDLE_SHA256 = "{digest}"\n{bootstrap}\n# End embedded bootstrap\n{rest}'
    cell["source"] = content.splitlines(keepends=True)
    notebook.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Project root")
    args = parser.parse_args()
    path = build_bundle(args.root, args.root / BUNDLE)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    pin_notebook(args.root, digest)
    print(f"{BUNDLE.as_posix()} | SHA-256 {digest}")


if __name__ == "__main__":
    main()

