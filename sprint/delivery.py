"""Build the compact follow-up to 04A. Only our own training code is bundled."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import hashlib

HERE = Path(__file__).resolve().parent


def build(path):
    files = {"__main__.py": b"from sprint.fit import main\nmain()\n",
             "sprint/__init__.py": b"", "sprint/training/__init__.py": b"",
             "sprint/fit.py": (HERE / "fit.py").read_bytes()}
    for name in ("heads", "features", "artifacts", "__main__", "example"):
        files[f"sprint/training/{name}.py"] = (HERE / "training" / f"{name}.py").read_bytes()
    with ZipFile(path, "w") as z:
        for name, body in sorted(files.items()):
            z.writestr(ZipInfo(name), body, compress_type=ZIP_DEFLATED)
    return path


if __name__ == "__main__":
    path = build(HERE / "shola_fit.zip")
    print(path, hashlib.sha256(path.read_bytes()).hexdigest())
