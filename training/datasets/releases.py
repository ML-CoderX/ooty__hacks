"""Reconcile full archives with the pinned publisher releases."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from .acquisition import GIB, DownloadError, download, extract_zip, file_hash, verify_file, zip_members
from .metadata import ESC, WESTERN, SOURCES, git_blob_hash
from .quality import AUDIO_SUFFIXES


def small_json(url, folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as directory:
        path = download(url, Path(directory) / name)
        if path.stat().st_size > 8_000_000:
            raise ValueError(f"Unexpectedly large source verification response: {name}")
        return json.loads(path.read_text(encoding="utf-8"))


def verify_zenodo(record):
    config = SOURCES["western"]
    if record.get("id") != config["record_id"] or record.get("metadata", {}).get("version") != config["version"]:
        raise ValueError("Zenodo returned an unexpected record or version.")
    files = {f["key"]: [f["size"], f["checksum"]] for f in record["files"]}
    if any(files.get(name) != digest for name, digest in config["files"].items()):
        raise ValueError("The publisher's file checksums or sizes differ from the pinned record.")


def esc_blobs(tree=None):
    config = SOURCES["esc"]
    if tree is None:
        tree = json.loads(Path(__file__).with_name("esc_audio_tree.json").read_text(encoding="utf-8"))
    if tree.get("sha") != config["audio_tree"] or tree.get("truncated") is not False:
        raise ValueError("Expected the full pinned ESC-50 Git audio tree.")
    members, encoded = {}, bytearray()
    for entry in sorted(tree["tree"], key=lambda e: e["path"]):
        name, digest, mode = entry["path"], entry["sha"], entry["mode"]
        if ("/" in name or "\\" in name or not name.endswith(".wav") or entry["type"] != "blob"
                or mode != "100644" or name in members):
            raise ValueError("Unexpected entry in the ESC-50 publisher audio tree.")
        members[name] = (entry["size"], digest)
        encoded.extend(f"{mode} {name}\0".encode() + bytes.fromhex(digest))
    tree_hash = hashlib.sha1(f"tree {len(encoded)}\0".encode() + encoded).hexdigest()
    if tree_hash != config["audio_tree"] or len(members) != config["expected"]["recordings"]:
        raise ValueError("The ESC-50 publisher audio tree does not match the pinned checksum.")
    return members


def verify_esc_content(root):
    members = esc_blobs()
    audio = root / "audio"
    actual = {p.name for p in audio.glob("*.wav")}
    if members.keys() != actual:
        raise ValueError("ESC-50 WAV names do not match the pinned publisher tree.")
    for name, (size, digest) in sorted(members.items()):
        path = audio / name
        if path.stat().st_size != size or git_blob_hash(path) != digest:
            raise ValueError(f"ESC-50 publisher blob mismatch: {name}")
    for name, expected in (("meta/esc50.csv", SOURCES["esc"]["metadata_blob"]),
                           ("LICENSE", SOURCES["esc"]["license_blob"])):
        path = root / name
        if not path.is_file() or git_blob_hash(path) != expected:
            raise ValueError(f"ESC-50 publisher blob mismatch: {name}")


def check_audio_zip(path):
    try:
        with ZipFile(path) as archive:
            if not any(Path(m.filename).suffix.lower() in AUDIO_SUFFIXES for m in zip_members(archive)):
                raise DownloadError("Archive contains no audio members.")
    except BadZipFile as error:
        raise DownloadError("Invalid ZIP structure.") from error


def acquire(runtime, *, overrides=None, progress=None):
    """Acquire only the pinned labelled archives. A manual override gets the same checks."""
    runtime = Path(runtime)
    archive_dir, metadata_dir = runtime / "archives", runtime / "publisher_metadata"
    archive_dir.mkdir(parents=True, exist_ok=True)
    metadata_dir.mkdir(parents=True, exist_ok=True)
    overrides = {name: Path(path) for name, path in (overrides or {}).items()}
    western, esc = SOURCES["western"], SOURCES["esc"]
    western_zip, esc_zip = "soundscape_data.zip", "ESC-50.zip"
    record = None
    try:
        record = small_json(western["api"], metadata_dir, "zenodo.json")
    except (OSError, ValueError):
        if western_zip not in overrides:
            raise
        # A blocked Zenodo endpoint can be bypassed by using the preverified
        # pinned record and verifying every byte of the manually uploaded ZIP.
        if progress:
            print("Zenodo is unavailable. Using the recorded publisher size and MD5 for the supplied archive.")
    if record is not None:
        verify_zenodo(record)
        for name in ("recording_location.txt", "description.pdf"):
            url = f"{western['url']}/files/{name}?download=1"
            try:
                download(url, metadata_dir / name, expected_size=western["files"][name][0],
                         checksum=western["files"][name][1])
            except (OSError, ValueError):
                if western_zip not in overrides:
                    raise
                print(f"Optional publisher sidecar unavailable: {name}. Its checksum and provenance are recorded.")

    western_url = f"{western['url']}/files/{western_zip}?download=1"
    size, checksum = western["files"][western_zip]
    wpath = (verify_file(overrides[western_zip], size, checksum) if western_zip in overrides else
             download(western_url, archive_dir / western_zip, expected_size=size, checksum=checksum, progress=progress))
    epath = (verify_file(overrides[esc_zip]) if esc_zip in overrides else
             download(esc["archive_url"], archive_dir / esc_zip, progress=progress, validate=check_audio_zip))

    release = {}
    for dataset, archive, source_url, expected_checksum in (
        (WESTERN, wpath, western_url, checksum), (ESC, epath, esc["archive_url"], None),
    ):
        digest = file_hash(archive)
        media_root = runtime / "media"
        parent = media_root / dataset / digest
        with ZipFile(archive) as bundle:
            entries = zip_members(bundle)
        scope = {m.filename: (m.file_size, m.CRC) for m in entries
                 if Path(m.filename).suffix.lower() in AUDIO_SUFFIXES}
        select = (lambda name: name in scope) if dataset == WESTERN else (
            lambda name: name in scope or name.endswith(("/LICENSE", "/meta/esc50.csv"))
        )
        if not scope:
            raise ValueError(f"{archive.name}: no audio members found.")
        if not parent.exists():
            extract_zip(archive, parent, select=select, reserve=GIB)
        if dataset == ESC:
            roots = list(parent.iterdir())
            if len(roots) != 1 or not roots[0].is_dir():
                raise ValueError("ESC-50 archive must contain one repository root.")
            verify_esc_content(roots[0])
        release[dataset] = {
            "archive": archive, "sha256": digest, "archive_bytes": archive.stat().st_size, "media_dir": parent,
            "media_root": media_root, "archive_members": scope, "source_url": source_url,
            "publisher_verified": True, "archive_audio_members": len(scope),
            "expected_checksum": expected_checksum or f"git-tree-sha1:{esc['audio_tree']}",
            "metadata_files": sorted(p.name for p in metadata_dir.iterdir() if p.is_file()),
        }
    return release

