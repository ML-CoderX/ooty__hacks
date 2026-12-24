"""Download and extract immutable dataset inputs with bounded, restartable I/O."""

from http.client import HTTPException
import hashlib
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
from tempfile import TemporaryDirectory
from time import sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

CHUNK = 1024 * 1024
GIB = 1024 ** 3


class DownloadError(ValueError):
    """A file could not be verified and published."""


def file_hash(path, algorithm="sha256"):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def verify_file(path, expected_size=None, checksum=None):
    path = Path(path)
    if not path.is_file() or (expected_size is not None and path.stat().st_size != expected_size):
        raise DownloadError(f"Missing or incomplete file: {path.name}")
    if checksum:
        algorithm, expected = checksum.split(":", 1)
        if file_hash(path, algorithm) != expected:
            raise DownloadError(f"{algorithm} checksum mismatch: {path.name}")
    return path


def download(url, path, *, expected_size=None, checksum=None, attempts=4, timeout=45, progress=None, validate=None):
    """Resume only on a matching 206. A server returning 200 restarts the file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    if path.exists():
        verify_file(path, expected_size, checksum)
        if validate:
            validate(path)
        return path
    if attempts < 1:
        raise ValueError("At least one download attempt is required.")
    resume = True
    for attempt in range(attempts):
        try:
            offset = partial.stat().st_size if partial.exists() else 0
            if resume and expected_size is not None and offset == expected_size and checksum:
                verify_file(partial, expected_size, checksum)
                if validate:
                    validate(partial)
                return partial.replace(path)
            # Only resume content with a pinned byte checksum. For generated ZIPs
            # the complete response and publisher's member hashes verify content.
            offset = offset if resume and checksum and (expected_size is None or offset < expected_size) else 0
            headers = {"Accept-Encoding": "identity", "User-Agent": "Shola-Signal-Session03"}
            if offset:
                headers["Range"] = f"bytes={offset}-"
            with urlopen(Request(url, headers=headers), timeout=timeout) as response:
                length = response.headers.get("Content-Length")
                total = expected_size
                if response.status == 206:
                    match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
                    if not offset or not match:
                        resume = False
                        raise DownloadError("Invalid partial response.")
                    start, end, size = map(int, match.groups())
                    if start != offset or end != size - 1 or total not in (None, size):
                        resume = False
                        raise DownloadError("Server returned an incompatible byte range.")
                    total = size
                elif response.status == 200:
                    offset = 0
                    if length is not None:
                        if total not in (None, int(length)):
                            raise DownloadError("Response length disagrees with the pinned length.")
                        total = int(length)
                else:
                    raise DownloadError(f"Unexpected HTTP status {response.status}.")
                if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise DownloadError("Expected an unencoded download.")
                if total is not None and shutil.disk_usage(path.parent).free < total - offset:
                    raise DownloadError("Free more temporary disk space before downloading.")
                count, reported = offset, offset
                with partial.open("ab" if offset else "wb") as output:
                    while chunk := response.read(CHUNK):
                        count += len(chunk)
                        if total is not None and count > total:
                            raise DownloadError("Response exceeds expected length.")
                        output.write(chunk)
                        if progress and count - reported >= 128 * CHUNK:
                            progress(path.name, count, total)
                            reported = count
                if count == 0 or (total is not None and count != total):
                    raise DownloadError(f"Incomplete download: {count} of {total} bytes.")
                try:
                    verify_file(partial, total, checksum)
                    if validate:
                        validate(partial)
                except ValueError:
                    partial.unlink(missing_ok=True)
                    raise
                if progress:
                    progress(path.name, count, total)
                return partial.replace(path)
        except (OSError, HTTPException, ValueError) as error:
            if isinstance(error, HTTPError) and error.code == 416:
                resume = False
            if isinstance(error, DownloadError) and "checksum mismatch" in str(error):
                partial.unlink(missing_ok=True)
            if attempt + 1 == attempts:
                raise DownloadError(f"{path.name}: {error}. Rerun acquisition or use the archive fallback.") from error
            sleep(min(2 ** attempt, 8))


def zip_members(archive):
    """Validate every path before writing any archive member."""
    entries = archive.infolist()
    seen = {}
    for entry in entries:
        name = entry.orig_filename.rstrip("/")
        pieces = name.split("/")
        windows = PureWindowsPath(name)
        if (not name or "\\" in name or windows.drive or windows.root or
                any(p in ("", ".", "..") or p.endswith((" ", ".")) or
                    re.search(r'[\x00-\x1f:<>|?*"]', p) or
                    re.fullmatch(r"(CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³])(?:\..*)?", p, re.I)
                    for p in pieces)):
            raise ValueError(f"Unsafe ZIP member: {entry.orig_filename!r}")
        mode = stat.S_IFMT(entry.external_attr >> 16)
        if mode not in (0, stat.S_IFREG, stat.S_IFDIR) or entry.flag_bits & 1:
            raise ValueError(f"Unsupported ZIP member: {name}")
        key = name.casefold()
        if key in seen:
            raise ValueError(f"Duplicate ZIP member: {name}")
        seen[key] = entry
    for name in seen:
        parts = name.split("/")
        for index in range(1, len(parts)):
            parent = seen.get("/".join(parts[:index]))
            if parent is not None and not parent.is_dir():
                raise ValueError(f"ZIP file used as directory: {parent.filename}")
    return [entry for entry in entries if not entry.is_dir()]


def extract_zip(archive, target, *, select=None, reserve=0):
    """Extract a selection to a new directory or leave the target absent."""
    target = Path(target)
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with ZipFile(archive) as bundle:
            members = [m for m in zip_members(bundle) if select is None or select(m.filename)]
            if not members:
                raise ValueError("ZIP contains no expected files.")
            needed = sum(m.file_size for m in members) + reserve
            if shutil.disk_usage(target.parent).free < needed:
                raise ValueError(f"Extraction needs {needed / GIB:.2f} GiB free. Use a fresh runtime with more disk.")
            with TemporaryDirectory(dir=target.parent, prefix=".extract-") as scratch:
                staged = Path(scratch) / "payload"
                for member in members:
                    out = staged.joinpath(*member.filename.split("/"))
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with bundle.open(member) as source, out.open("xb") as output:
                        shutil.copyfileobj(source, output, CHUNK)
                    if out.stat().st_size != member.file_size:
                        raise ValueError(f"Incomplete ZIP member: {member.filename}")
                staged.rename(target)
    except (BadZipFile, EOFError) as error:
        raise ValueError(f"Invalid ZIP: {Path(archive).name}") from error
    return target

