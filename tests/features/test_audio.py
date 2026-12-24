from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from analysis_core import read_audio
from engine import Engine


ROOT = Path(__file__).resolve().parents[2]


def test_real_encoder_matches_production_and_individual_inference():
    from training.features.audio import AcousticEncoder, audio_windows

    encoder = AcousticEncoder(ROOT / "models")
    reference = Engine.__new__(Engine)
    reference.bird = encoder.session  # Only the acoustic model is needed by listen.
    clips = [
        ROOT / "FieldPack/WGH_0001_001_20181128_065000.flac",
        ROOT / "FieldPack/noise/1-17367-A-10.wav",
    ]
    batch = np.stack([next(audio_windows(path)).samples for path in clips]
                     + [np.zeros(96000, dtype=np.float32)])
    for path, sample in zip(clips, batch):
        np.testing.assert_array_equal(sample, read_audio(path, 0, 36)[:96000].astype("f"))
    scores, embeddings = encoder.infer(batch)
    old_scores, old_embeddings = reference.listen(batch)
    assert scores.shape == (3, 11725)
    assert embeddings.shape == (3, 1280)
    assert np.isfinite(embeddings).all() and np.isfinite(scores).all()
    assert np.all((scores >= 0) & (scores <= 1))
    assert not np.allclose(scores.sum(axis=1), 1)
    compact = encoder.compact_scores(scores, encoder.class_indices(["mawthr1"]))
    assert compact["taxon_indices"].shape == (3, 31)
    assert compact["environment_scores"].shape == (3, 16)
    insects = encoder.prediction_layout()["taxon_slices"]["Insecta"]
    indices = compact["taxon_indices"][0, slice(*insects)]
    assert len(indices) == 5 and all(encoder.labels[i]["taxon_group"] == "Insecta" for i in indices)
    assert any(not encoder.labels[i]["ebird_code"].strip() for i in indices)
    np.testing.assert_array_equal(compact["taxon_scores"][0, slice(*insects)], scores[0, indices])
    spider, = [i for i, r in enumerate(encoder.labels) if r["taxon_group"] == "Arachnida"]
    assert spider in compact["taxon_indices"][0]
    np.testing.assert_allclose(np.linalg.norm(embeddings, axis=1), 1, atol=2e-7)
    np.testing.assert_array_equal(scores, old_scores)
    np.testing.assert_array_equal(embeddings, old_embeddings)
    for index, wave in enumerate(batch):
        s, e = encoder.infer(wave[None])
        np.testing.assert_allclose(s[0], scores[index], rtol=1e-4, atol=2e-5)
        np.testing.assert_allclose(e[0], embeddings[index], rtol=1e-4, atol=2e-5)


def test_windows_preserve_mono_resampling_short_tail_and_quality(tmp_path):
    from training.features.audio import audio_windows, diagnostics

    path = tmp_path / "short.wav"
    frames = np.zeros((44100 * 3 + 2205, 2), dtype=np.float32)
    frames[:, 0] = 0.1
    frames[:, 1] = 0.3
    sf.write(path, frames, 44100, subtype="FLOAT")
    first, tail = list(audio_windows(path))
    assert (first.start, tail.start) == (0, 96000)
    assert tail.duration == pytest.approx(0.05)
    np.testing.assert_allclose(first.samples, 0.2, atol=1e-6)
    np.testing.assert_allclose(tail.samples[:1600], 0.2, atol=1e-6)
    assert np.count_nonzero(tail.samples[1600:]) == 0
    assert "insufficient_duration" in diagnostics(tail)["flags"]
    assert [w.start for w in audio_windows(path, hop=48000)] == [0, 48000]
    sf.write(path, np.zeros(100, dtype=np.float32), 32000)
    silent, = audio_windows(path)
    assert {"silent", "insufficient_duration"} <= set(diagnostics(silent)["flags"])
