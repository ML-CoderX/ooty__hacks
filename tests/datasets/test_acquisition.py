from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
from pathlib import Path
from threading import Thread
from zipfile import ZipFile

import pytest

from training.datasets.acquisition import DownloadError, download, extract_zip
from training.datasets.releases import check_audio_zip, verify_esc_content
from training.datasets import releases


@pytest.mark.parametrize("mode", ["range", "ignore-range", "short", "wrong-content"])
def test_download_recovers_and_only_publishes_verified_bytes(tmp_path, mode):
    content = b"0123456789"
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.headers.get("Range"))
            start = 4 if mode == "range" else 0
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(content) - start))
            if start:
                self.send_header("Content-Range", "bytes 4-9/10")
            self.end_headers()
            self.wfile.write(content[:5] if mode == "short" else
                             b"x" * 10 if mode == "wrong-content" else content[start:])

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/file"
            path = tmp_path / "file"
            partial = path.with_suffix(".part")
            partial.write_bytes(content[:4])
            kwargs = dict(expected_size=10, checksum="sha256:" + hashlib.sha256(content).hexdigest(), attempts=1)
            if mode in {"short", "wrong-content"}:
                with pytest.raises(DownloadError):
                    download(url, path, **kwargs)
                assert not path.exists()
            else:
                assert download(url, path, **kwargs).read_bytes() == content
                assert requests == ["bytes=4-"]
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("member", ["../outside", "C:/absolute", "a\\b", "a/../b", "a/CON.wav"])
def test_unsafe_zip_fails_before_publishing(tmp_path, member):
    archive = tmp_path / "archive.zip"
    with ZipFile(archive, "w") as z:
        z.writestr("valid.wav", b"ok")
        z.writestr(member.replace("\\", "/"), b"bad")
    if "\\" in member:
        archive.write_bytes(archive.read_bytes().replace(b"a/b", b"a\\b"))
    with pytest.raises(ValueError):
        extract_zip(archive, tmp_path / "extracted")
    assert not (tmp_path / "extracted").exists()


def test_corrupt_zip_fails_before_publishing(tmp_path):
    archive = tmp_path / "archive.zip"
    with ZipFile(archive, "w") as z:
        z.writestr("sample.wav", b"original")
    archive.write_bytes(archive.read_bytes().replace(b"original", b"corrupt!"))
    with pytest.raises(ValueError, match="Invalid ZIP"):
        extract_zip(archive, tmp_path / "extracted")
    assert not (tmp_path / "extracted").exists()


def test_valid_esc_download_callback_and_extracted_publisher_checks(tmp_path, monkeypatch):
    fieldpack = Path(__file__).resolve().parents[2] / "FieldPack"
    wav = fieldpack / "noise/1-17367-A-10.wav"
    pins = releases.esc_blobs()
    # One original ESC clip exercises the pinned size and blob comparison offline.
    monkeypatch.setattr(releases, "esc_blobs", lambda: {wav.name: pins[wav.name]})
    source = tmp_path / "source.zip"
    with ZipFile(source, "w") as archive:
        archive.write(wav, f"esc/audio/{wav.name}")
        archive.write(fieldpack.parent / "work/esc.csv", "esc/meta/esc50.csv")
        archive.write(fieldpack / "ESC-license.txt", "esc/LICENSE")
    payload = source.read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            archive = download(f"http://127.0.0.1:{server.server_port}/esc", tmp_path / "cache.zip",
                               attempts=1, validate=check_audio_zip)
        finally:
            server.shutdown()
            thread.join()

    repository = extract_zip(archive, tmp_path / "extracted") / "esc"
    verify_esc_content(repository)
    for name in ("meta/esc50.csv", "LICENSE", f"audio/{wav.name}"):
        path = repository / name
        original = path.read_bytes()
        path.write_bytes(bytes([original[0] ^ 1]) + original[1:])
        with pytest.raises(ValueError, match="publisher blob mismatch"):
            verify_esc_content(repository)
        path.write_bytes(original)


def test_unframed_truncated_audio_zip_is_not_cached(tmp_path):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"PK\x03\x04truncated zip")

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            path = tmp_path / "archive.zip"
            with pytest.raises(DownloadError, match="Invalid ZIP"):
                download(f"http://127.0.0.1:{server.server_port}/file", path, attempts=1, validate=check_audio_zip)
            assert not path.exists()
        finally:
            server.shutdown()
            thread.join()
