import json
from pathlib import Path

from unified.second import visual


def test_invalid_image_returns_no_guesses(tmp_path):
    assert visual.inspect_visual(tmp_path / "missing.jpg") == []


def test_visual_ranks_three_finite_cosines():
    root = Path(__file__).resolve().parents[2]
    path = next((root / "FieldPack/camera").glob("*.jpg"))
    predictions = visual.inspect_visual(path)
    assert len({p["name"] for p in predictions}) == 3
    scores = [p["score"] for p in predictions]
    assert 1 >= scores[0] >= scores[1] >= scores[2] >= -1
    json.dumps(predictions, allow_nan=False)
