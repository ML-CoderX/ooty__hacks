"""Standard-library bootstrap embedded in the notebook before any bundle import."""

import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def verify_bundle(path, destination, expected_sha256):
    path, destination = Path(path), Path(destination)
    if path.stat().st_size > 12_000_000:
        raise ValueError("Support ZIP exceeds 12 MB. Choose shola_session03_bundle.zip, not an audio archive.")
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != expected_sha256:
        raise ValueError("Support bundle SHA-256 mismatch. Use the notebook and ZIP from the same build.")
    with ZipFile(path) as archive:
        entries = archive.infolist()
        names = [entry.filename for entry in entries]
        if len(names) != len(set(n.casefold() for n in names)) or "bundle.json" not in names:
            raise ValueError("Unexpected support ZIP layout.")
        if sum(entry.file_size for entry in entries) > 12_000_000:
            raise ValueError("Unexpected expanded support ZIP size.")
        for entry in entries:
            name = entry.filename
            if (entry.is_dir() or PurePosixPath(name).is_absolute() or PureWindowsPath(name).drive or
                    "\\" in name or ":" in name or entry.orig_filename != name or
                    any(part in {"", ".", ".."} for part in name.split("/")) or
                    (entry.external_attr >> 16) & 0o170000 not in {0, 0o100000}):
                raise ValueError(f"Unsafe support ZIP entry: {name!r}")
        inventory = json.loads(archive.read("bundle.json"))
        if inventory.get("version") != "session03-v1" or inventory.get("python_minimum") != [3, 12]:
            raise ValueError("Unsupported support bundle version.")
        listed = inventory["files"]
        if set(listed) != set(names) - {"bundle.json"}:
            raise ValueError("The support ZIP contents differ from the integrity manifest.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=destination.parent) as scratch:
            staged = Path(scratch) / "support"
            for name, expected in sorted(listed.items()):
                content = archive.read(name)
                if hashlib.sha256(content).hexdigest() != expected:
                    raise ValueError(f"Bundle member SHA-256 mismatch: {name}")
                output = staged / name
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(content)
            if destination.exists():
                actual_names = {p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file()}
                actual_names = {n for n in actual_names if "__pycache__" not in n.split("/")}
                if actual_names != set(listed) or any((destination / n).is_symlink() or
                        hashlib.sha256((destination / n).read_bytes()).hexdigest() != digest
                        for n, digest in listed.items()):
                    raise ValueError("Existing support files changed. Restart the runtime and upload the ZIP again.")
                return destination
            staged.rename(destination)
    return destination

