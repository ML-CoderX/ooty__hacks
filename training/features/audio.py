"""Acoustic-only implementation of the production waveform and encoder contract."""

import csv
from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np
import onnxruntime as ort
import soundfile as sf

from training.datasets.acquisition import file_hash

RATE = 32_000
WINDOW = 3 * RATE
BLOCK = 12 * WINDOW
DIMS = 1280
SCORES = 11725
MODEL_SHA = "feadeccc84feb021aeb9c51ec5288f6f5bd7065fe3773e2d48a69ea8a26b412a"
LABELS_SHA = "88d976477fac81127ac8ac4c215c37749d0a6537944112ea606d321317cb7640"
PREPROCESSING = "production-waveform-v1"
BACKGROUND = {"Geophony", "Anthropogenic", "Music"}
TAXON_COUNTS = {"Aves": 9788, "Insecta": 802, "Amphibia": 649, "Mammalia": 419,
                "Actinopterygii": 35, "Reptilia": 15, "Arachnida": 1}


def _top(scores, columns, k):
    candidates = scores[:, columns]
    boundary = np.partition(candidates, -k, axis=1)[:, -k]
    ranked = []
    for row, cutoff in zip(candidates, boundary, strict=True):
        above = np.flatnonzero(row > cutoff)
        selected = np.concatenate((above, np.flatnonzero(row == cutoff)[:k - len(above)]))
        ranked.append(columns[selected[np.lexsort((selected, -row[selected]))]])
    return np.asarray(ranked, dtype=np.int32)


class AcousticEncoder:
    def __init__(self, model_dir, provider="CPUExecutionProvider", threads=4):
        model_dir = Path(model_dir)
        for name, expected in (("bird.onnx", MODEL_SHA), ("labels.csv", LABELS_SHA)):
            if file_hash(model_dir / name) != expected:
                raise ValueError(f"BirdNET SHA-256 mismatch: {name}")
        with (model_dir / "labels.csv").open(encoding="utf-8-sig", newline="") as stream:
            self.labels = list(csv.DictReader(stream))
        if len(self.labels) != SCORES or any(int(r["ix"]) != i for i, r in enumerate(self.labels)):
            raise ValueError("BirdNET label order mismatch")
        self.background = np.array([r["taxon_group"] in BACKGROUND for r in self.labels])
        groups = np.array([r["taxon_group"] for r in self.labels])
        self.taxa = {name: np.flatnonzero(groups == name).astype(np.int32) for name in TAXON_COUNTS}
        self.biological = np.flatnonzero(~self.background).astype(np.int32)
        self.environment = np.flatnonzero(self.background).astype(np.int32)
        if ({name: len(rows) for name, rows in self.taxa.items()} != TAXON_COUNTS or
                len(self.environment) != 16 or len({r["birdnet_id"] for r in self.labels}) != SCORES):
            raise ValueError("BirdNET taxonomy vocabulary mismatch")
        if provider not in ort.get_available_providers():
            raise ValueError(f"Unavailable ONNX execution provider: {provider}")
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        self.session = ort.InferenceSession(str(model_dir / "bird.onnx"), options, providers=[provider])
        if self.session.get_providers()[0] != provider:
            raise ValueError(f"ONNX could not initialize {provider}")
        self.session.disable_fallback()
        inputs, outputs = self.session.get_inputs(), self.session.get_outputs()
        if (len(inputs) != 1 or inputs[0].name != "input" or len(inputs[0].shape) != 2
                or inputs[0].type != "tensor(float)" or
                [(o.name, o.shape[-1], o.type) for o in outputs] !=
                [("predictions", SCORES, "tensor(float)"), ("embeddings", DIMS, "tensor(float)")]):
            raise ValueError("Unexpected BirdNET ONNX contract")

    def class_indices(self, codes):
        indices = []
        for code in codes:
            matches = [i for i, row in enumerate(self.labels) if row["ebird_code"] == code]
            if len(matches) != 1:
                raise ValueError(f"BirdNET score column is missing or ambiguous: {code}")
            indices.append(matches[0])
        return indices

    def infer(self, batch):
        batch = np.asarray(batch, dtype=np.float32)
        if batch.ndim != 2 or batch.shape[1] != WINDOW or not len(batch) or not np.isfinite(batch).all():
            raise ValueError("Expected finite waveform batches with 96000 samples per row")
        scores, embeddings = self.session.run(["predictions", "embeddings"], {"input": batch})
        if (scores.shape != (len(batch), SCORES) or embeddings.shape != (len(batch), DIMS)
                or not np.isfinite(scores).all() or not np.isfinite(embeddings).all()
                or np.any((scores < 0) | (scores > 1))):
            raise ValueError("Invalid BirdNET output")
        # Identical to engine.unit for finite production output.
        return scores, embeddings / np.maximum(np.linalg.norm(embeddings, axis=-1, keepdims=True), 1e-9)

    def prediction_layout(self):
        slices = {}
        offset = 0
        for name, columns in self.taxa.items():
            end = offset + min(5, len(columns))
            slices[name] = [offset, end]
            offset = end
        return {"taxon_slices": slices, "vocabulary_coverage": TAXON_COUNTS,
                "environment_indices": self.environment.tolist()}

    def compact_scores(self, scores, indices):
        top = _top(scores, self.biological, 5)
        taxa = np.concatenate([_top(scores, columns, min(5, len(columns)))
                               for columns in self.taxa.values()], axis=1)
        return {
            "bird_scores": scores[:, indices],
            "top_indices": top,
            "top_scores": np.take_along_axis(scores, top, axis=1),
            "taxon_indices": taxa,
            "taxon_scores": np.take_along_axis(scores, taxa, axis=1),
            "environment_scores": scores[:, self.environment],
        }


@dataclass(frozen=True)
class Window:
    start: int
    duration: float
    samples: np.ndarray


def window_count(frames, rate, hop=WINDOW):
    if type(hop) is not int or not 0 < hop <= WINDOW or frames < 0 or rate <= 0:
        raise ValueError("Invalid window grid")
    if frames == 0:
        return 0
    return 1 + max(0, -(-(frames * RATE - WINDOW * rate) // (hop * rate)))


def _read_mono(stream, start, length):
    # Match analysis_core.read_audio, including the 36-second FFT boundary.
    stream.seek(start * stream.samplerate // RATE)
    data = stream.read(round(length * stream.samplerate / RATE), dtype="float32", always_2d=True).mean(axis=1)
    if stream.samplerate != RATE:
        n = round(len(data) * RATE / stream.samplerate)
        if n and len(data):
            data = np.fft.irfft(np.fft.rfft(data), n=n) * (n / len(data))
        elif not n:
            data = data[:0]
    return np.nan_to_num(data).clip(-1, 1)


def audio_windows(path, hop=WINDOW, limit=None):
    """Stream production-size blocks by default and use window-local FFT for overlap."""
    with sf.SoundFile(path) as stream:
        if not 4000 <= stream.samplerate <= 384000 or not 1 <= stream.channels <= 16:
            raise ValueError("Unsupported channel count or rate")
        count = window_count(stream.frames, stream.samplerate, hop)
        if limit is not None:
            count = min(count, limit)
        duration = stream.frames / stream.samplerate
        for start in range(0, count * hop, hop):
            if hop == WINDOW:
                if start % BLOCK == 0:
                    block = _read_mono(stream, start, BLOCK)
                offset = start % BLOCK
                data = block[offset:offset + WINDOW]
            else:
                data = _read_mono(stream, start, WINDOW)
            samples = np.zeros(WINDOW, dtype=np.float32)
            samples[:len(data)] = data
            yield Window(start, min(3.0, duration - start / RATE), samples)


def diagnostics(window):
    data = window.samples
    std = float(np.std(data))
    clipping = float(np.mean(np.abs(data) > .998))
    rms = math.sqrt(float(np.mean(data * data)))
    power = np.abs(np.fft.rfft(data.reshape(-1, 800), axis=1))[:, 8:201]
    crest = np.percentile(np.max(power, axis=1) / (np.mean(power, axis=1) + 1e-6), 85)
    flags = [name for name, flagged in (
        ("insufficient_duration", window.duration < .5),
        ("silent" if rms == 0 else "low_variation", std <= .0004),
        ("clipped", clipping >= .05),
    ) if flagged]
    return {"std": std, "rms": rms, "clipping_fraction": clipping, "usable": not flags,
            "quality": round(float(np.clip((crest - 3.6) / 6, 0, 1)), 3), "flags": flags}
