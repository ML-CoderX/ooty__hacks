import json
from pathlib import Path

import numpy as np
import soundfile as sf

from unified.second import audio

FIELD = Path(__file__).resolve().parents[2] / "FieldPack"


def test_rain_is_not_a_wildlife_alert():
    samples, rate = sf.read(FIELD / "noise/1-17367-A-10.wav", dtype="float32")
    result = audio.inspect_audio(samples, rate)
    json.dumps(result, allow_nan=False)
    assert result["mode"] == "audio"
    assert result["interference"]
    assert not result["animals"]
    assert result["elapsed_ms"] < 5000


def test_annotated_overlap_has_bird_evidence():
    result = audio.inspect_audio(*sf.read(FIELD / "replay/0001-overlap.wav"))
    assert any(p["name"] == "Bird" for p in result["animals"])
    assert audio.status() == {"state": "ready", "model": result["model"]}


def test_missing_weights_leave_no_predictions(tmp_path, monkeypatch):
    monkeypatch.setattr(audio, "WEIGHTS", tmp_path)
    assert audio.status()["state"] == "absent"
    result = audio.inspect_audio(np.zeros(32000))
    assert result["mode"] == "unavailable"
    assert not (result["predictions"] or result["animals"] or result["interference"])
