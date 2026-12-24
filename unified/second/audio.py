"""Local YAMNet evidence for one excerpt. See weights/audio/README.md."""
import csv
from functools import lru_cache
from pathlib import Path
from time import perf_counter

import numpy as np

WEIGHTS = Path(__file__).parent / "weights" / "audio"
MODEL = "YAMNet (AudioSet)"
# Ambiguous sounds (Hiss, Patter, Buzz, Rattle) remain in raw predictions only.
ANIMALS = set(range(67, 132)) - {79, 120, 125, 130}
INTERFERENCE = {*range(0, 10), 132, *range(277, 292), *range(294, 347), *range(507, 518)}


@lru_cache(maxsize=1)
def _load(folder):
    import onnxruntime as ort

    with (folder / "yamnet_class_map.csv").open(encoding="utf8", newline="") as f:
        labels = {int(r["index"]): r["display_name"] for r in csv.DictReader(f)}
    if set(labels) != set(range(521)):
        raise ValueError("Incomplete AudioSet labels")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(folder / "yamnet.onnx"), options,
                                   providers=["CPUExecutionProvider"])
    return session, labels


def inspect_audio(samples, rate=32000):
    start = perf_counter()
    try:
        return _classify(samples, rate, start)
    except Exception as exc:
        return dict(model=MODEL, mode="unavailable", predictions=[], animals=[], interference=[],
                    note=f"Local YAMNet unavailable ({type(exc).__name__}).",
                    elapsed_ms=(perf_counter() - start) * 1000)


def _classify(samples, rate, start):
    session, labels = _load(WEIGHTS)
    x = np.asarray(samples, dtype=np.float32)
    if x.ndim != 1 or not x.size or not np.isfinite(x).all() or rate <= 0:
        raise ValueError("Expected finite mono waveform and positive sample rate")
    if rate != 16000:
        n = round(len(x) * 16000 / rate)
        x = np.fft.irfft(np.fft.rfft(x), n=n) * (n / len(x))
    waveform = x.clip(-1, 1).astype(np.float32)
    frames, = session.run(["output_0"], {"waveform": waveform})
    scores = frames.max(axis=0)
    order = np.argsort(-scores).tolist()

    def ranked(ids):
        return [{"name": labels[i], "score": float(scores[i])} for i in ids[:5]]

    return dict(model=MODEL, mode="audio", predictions=ranked(order),
                animals=ranked([i for i in order if i in ANIMALS and scores[i] >= .10]),
                interference=ranked([i for i in order if i in INTERFERENCE and scores[i] >= .10]),
                note="Peak frame scores, uncalibrated. Group lists show scores >= 0.10.",
                elapsed_ms=(perf_counter() - start) * 1000)


def status():
    try:
        _load(WEIGHTS)
    except Exception:
        return {"state": "absent", "model": MODEL}
    return {"state": "ready", "model": MODEL}

