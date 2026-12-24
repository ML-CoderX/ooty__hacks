import hashlib
import sys
import types
from pathlib import Path

import pytest


@pytest.mark.parametrize("name,good", [("plain.zip", True), ("/tmp/picker/full.zip", True), ("../bad.zip", True), ("wrong.zip", False)])
def test_upload(tmp_path, monkeypatch, name, good):
    source = Path(__file__).with_name("start_04.py")
    ns = {"__name__": "launcher_test"}
    exec(compile(source.read_text(), str(source), "exec"), ns)
    payload = b"valid" if good else b"invalid"
    ns["SESSION04_BUNDLE_SHA256"] = hashlib.sha256(b"valid").hexdigest()
    ns["activate_bundle"] = lambda *args: tmp_path
    ns["_session04_python"] = lambda *args: Path("python")
    monkeypatch.chdir(tmp_path)
    # Redirect Colab paths into the test directory.
    def local_path(*args):
        if args and str(args[0]).startswith("/content/"):
            args = (str(tmp_path / str(args[0]).removeprefix("/content/")), *args[1:])
        return Path(*args)
    ns["Path"] = local_path
    (tmp_path / "drive/MyDrive").mkdir(parents=True)
    colab = types.ModuleType("google.colab")
    colab.drive = types.SimpleNamespace(mount=lambda *args: None)
    colab.files = types.SimpleNamespace(upload=lambda **kwargs: {name: payload})
    monkeypatch.setitem(sys.modules, "google.colab", colab)
    google = types.ModuleType("google")
    google.colab = colab
    monkeypatch.setitem(sys.modules, "google", google)
    if good:
        archive, *_ = ns["_session04_setup"]()
        assert archive.read_bytes() == payload
        assert archive.name == "shola_session04_bundle.zip"
    else:
        with pytest.raises(ValueError, match="SHA-256"):
            ns["_session04_setup"]()


