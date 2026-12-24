"""Paste this complete cell below Session 03 Cell 11, then select the Session 04 ZIP."""

import hashlib
import hmac
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

SESSION04_BUNDLE_SHA256 = "c2aa690b9c7a5a8e6b64d3ea77405bd637c0da6debc87e37d60749802918881f"


def _session04_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def activate_bundle(path, destination, expected_sha256):
    path, destination = Path(path), Path(destination)
    if not 0 < path.stat().st_size <= 110_000_000:
        raise ValueError("Select the private Session 04 support ZIP (110 MB maximum)")
    if not hmac.compare_digest(_session04_hash(path), expected_sha256):
        raise ValueError("Session 04 support ZIP SHA-256 mismatch")
    with ZipFile(path) as bundle:
        entries = bundle.infolist()
        names = [entry.filename for entry in entries]
        if (len({name.casefold() for name in names}) != len(names) or "bundle.json" not in names
                or sum(entry.file_size for entry in entries) > 110_000_000):
            raise ValueError("Invalid Session 04 support ZIP layout")
        for entry in entries:
            name = entry.filename
            if (entry.is_dir() or PurePosixPath(name).is_absolute() or PureWindowsPath(name).drive
                    or "\\" in name or ":" in name or entry.orig_filename != name
                    or any(part in {"", ".", ".."} for part in name.split("/"))
                    or stat.S_IFMT(entry.external_attr >> 16) not in {0, stat.S_IFREG}):
                raise ValueError(f"Unsafe support ZIP member: {name!r}")
        inventory = json.loads(bundle.read("bundle.json"))
        if inventory["version"] != "session04-v1" or inventory["python_minimum"] != [3, 12]:
            raise ValueError("Unsupported Session 04 bundle version")
        listed = inventory["files"]
        if set(listed) != set(names) - {"bundle.json"}:
            raise ValueError("Support ZIP members differ from the integrity manifest")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=destination.parent, prefix=".session04-verify-") as temporary:
            root = Path(temporary) / "support"
            root.mkdir()
            for name, expected in sorted(listed.items()):
                output = destination / name if destination.exists() else root / name
                if destination.exists():
                    if (not output.is_file() or output.is_symlink()
                            or not output.resolve().is_relative_to(destination.resolve())):
                        raise ValueError(f"Existing support member changed: {name}")
                else:
                    output.parent.mkdir(parents=True, exist_ok=True)
                    with bundle.open(name) as source, output.open("xb") as target:
                        shutil.copyfileobj(source, target)
                if not hmac.compare_digest(_session04_hash(output), expected):
                    raise ValueError(f"Support member SHA-256 mismatch: {name}")
            if not destination.exists():
                root.rename(destination)
            else:
                existing = {p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file()}
                if existing != set(listed):
                    raise ValueError("Unexpected files in verified support directory")
    return destination


def _session04_python(runtime, support):
    specified = globals().get("SESSION04_WORKER_PYTHON")
    if specified:
        return Path(specified)
    environment = runtime / f"worker-{SESSION04_BUNDLE_SHA256[:16]}-py{sys.version_info.major}{sys.version_info.minor}"
    python = environment / "bin" / "python"
    ready = environment / ".requirements.sha256"
    requirements = support / "training/colab/session04-requirements.txt"
    digest = _session04_hash(requirements)
    if python.is_file() and ready.is_file() and ready.read_text() == digest:
        return python
    uv = shutil.which("uv")
    if uv:
        command, env = [uv], None
    else:
        bootstrap = runtime / "uv-bootstrap"
        if not (bootstrap / "uv").is_dir():
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", str(bootstrap), "uv"],
                           check=True)
        command = [sys.executable, "-m", "uv"]
        env = os.environ | {"PYTHONPATH": str(bootstrap)}
    if not python.is_file():
        subprocess.run(command + ["venv", "--python", sys.executable, str(environment)], check=True, env=env)
    subprocess.run(command + ["pip", "install", "--python", str(python), "--only-binary", ":all:",
                              "-r", str(requirements)], check=True, env=env)
    ready.write_text(digest)
    return python


def _session04_setup():
    if sys.version_info < (3, 12):
        raise RuntimeError("Session 04 requires Python 3.12+")
    local = globals().get("SESSION04_LOCAL")
    if local is not None:
        archive, runtime, s03, project = map(Path, local)
    else:
        from google.colab import drive, files

        runtime = Path("/content/shola_session04")
        s03 = Path("/content/shola_session03")
        mounted = Path("/content/drive/MyDrive")
        if not mounted.is_dir():
            drive.mount("/content/drive")
        if not mounted.is_dir():
            raise RuntimeError("Google Drive is unavailable")
        project = mounted / "SholaSignal"
        project.mkdir(exist_ok=True)
        upload_dir = runtime / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        basename = "shola_session04_bundle.zip"
        archive = upload_dir / basename
        if not archive.is_file() or _session04_hash(archive) != SESSION04_BUNDLE_SHA256:
            with TemporaryDirectory(dir=upload_dir) as picker:
                uploaded = files.upload(target_dir=picker)
                if len(uploaded) != 1:
                    raise ValueError("Choose exactly one Session 04 support ZIP")
                name = next(iter(uploaded))
                if Path(name).name != name:
                    raise ValueError("Unexpected uploaded ZIP name")
                chosen = Path(picker) / name
                if not chosen.is_file():
                    chosen.write_bytes(uploaded[name])
                if _session04_hash(chosen) != SESSION04_BUNDLE_SHA256:
                    raise ValueError("Session 04 support ZIP SHA-256 mismatch")
                chosen.replace(archive)
    support = activate_bundle(archive, runtime / ("support-" + SESSION04_BUNDLE_SHA256[:16]),
                              SESSION04_BUNDLE_SHA256)
    return archive, runtime, s03, project, support, _session04_python(runtime, support)


def session04(action="pilot", *, approve="", overlap=0, archives=None):
    """Call again in a separate cell with explicit approval to start extraction."""
    archive, runtime, s03, project, support, python = _SESSION04_CONFIG
    activate_bundle(archive, support, SESSION04_BUNDLE_SHA256)
    entry = ("import runpy, sys; sys.path.insert(0, sys.argv.pop(1));"
             "runpy.run_module('training.features.runner', run_name='__main__')")
    args = [str(python), "-I", "-B", "-c", entry, str(support), action, "--support", str(support),
            "--runtime", str(runtime), "--drive", str(project), "--session03-runtime", str(s03),
            "--bundle-sha256", SESSION04_BUNDLE_SHA256, "--approve", approve, "--overlap", str(overlap)]
    if archives is not None:
        args += ["--archives", str(archives)]
    subprocess.run(args, cwd=support, check=True)


if __name__ == "__main__":
    try:
        _SESSION04_CONFIG = _session04_setup()
    except Exception:
        print("PILOT FAIL")
        raise
    if not globals().get("SESSION04_SETUP_ONLY", False):
        session04()
