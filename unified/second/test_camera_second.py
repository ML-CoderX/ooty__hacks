import json
from pathlib import Path

import pytest
from PIL import Image

from unified.second import camera


def test_missing_or_broken_camera_never_invents_boxes(tmp_path, monkeypatch):
    monkeypatch.setattr(camera, "WEIGHTS", tmp_path / "missing.onnx")
    assert camera.status()["state"] == "absent"
    result = camera.inspect_image(tmp_path / "missing.jpg")
    assert result["mode"] == "unavailable" and result["regions"] == []
    assert result["note"] and result["elapsed_ms"] >= 0
    json.dumps(result, allow_nan=False)


def test_two_animals_are_localized_and_classified(tmp_path):
    if not camera.WEIGHTS.exists():
        pytest.skip("Optional detector weights absent")
    assert camera.status()["state"] == "ready"
    with Image.open(next((camera.ROOT / "FieldPack/camera").glob("594846bb*"))) as photo:
        pair = Image.new("RGB", (2 * photo.width, photo.height))
        pair.paste(photo)
        pair.paste(photo, (photo.width, 0))
        pair.save(tmp_path / "pair.png")
    result = camera.inspect_image(tmp_path / "pair.png")
    json.dumps(result, allow_nan=False)
    assert result["mode"] == "detector", result
    halves = set()
    for region in result["regions"]:
        x, y, right, bottom = region["box"]
        assert 0 <= x < right <= 1 and 0 <= y < bottom <= 1
        if region["label"] == "animal":
            assert 0 < region["score"] <= 1
            assert len(region["species"]) == 3
            halves.add((x + right) / 2 < .5)
    assert halves == {True, False}, result
    assert 0 < result["elapsed_ms"] < 10000
    assert camera.inspect_image(tmp_path / "broken.jpg")["mode"] == "unavailable"

