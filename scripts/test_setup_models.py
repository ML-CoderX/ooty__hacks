import pytest


def test_model_download_keeps_prior_file_until_sha_matches(tmp_path):
    from hashlib import sha256
    from scripts.setup_models import install

    source = tmp_path / "upstream"
    target = tmp_path / "downloaded" / "asset"
    source.write_bytes(b"model from publisher")
    pinned = sha256(b"model from publisher").hexdigest()
    install(source.as_uri(), target, pinned)
    assert target.read_bytes() == source.read_bytes()
    source.write_bytes(b"changed upstream")
    with pytest.raises(ValueError, match="SHA-256"):
        install(source.as_uri(), target, "0" * 64)
    assert target.read_bytes() == b"model from publisher"
