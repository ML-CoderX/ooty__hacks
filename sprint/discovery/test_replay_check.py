import numpy as np

from sprint.discovery.replay_check import compare, mix_at_snr, select


def test_measured_snr_and_determinism():
    signal = np.sin(np.arange(1000) * .2)
    noise = np.cos(np.arange(1000) * .37)
    mixed, snr = mix_at_snr(signal, noise)
    assert abs(snr - 15) < 1e-8
    assert np.allclose(mixed - signal, (mix_at_snr(signal, noise)[0] - signal))


def test_select_distinct_unflagged_audio_representatives():
    rows = [dict(id=i, key=k, kind="audio", usable=True, flag=f) for i, k, f in
            [("a", "x", False), ("b", "x", False), ("c", "y", True), ("d", "z", False)]]
    groups = [dict(id=r["id"], representative=r["id"], kind="audio", state="candidate", priority=1-i/10)
              for i, r in enumerate(rows)]
    assert [r["id"] for r in select(rows, groups)] == ["a", "d"]


def test_comparison_uses_reference_memory_and_preserves_known():
    rows = [dict(id="a", key="x", kind="audio", status="unfamiliar", usable=True),
            dict(id="k", key="y", kind="audio", status="known", usable=True)]
    query = dict(id="q", key="q", kind="audio", status="unfamiliar", usable=True)
    vectors = {"a": np.array([1., 0.]), "k": np.array([0., 1.]), "q": np.array([1., 0.])}
    result = compare(rows, [query], vectors, [rows[0]])
    assert result["before_retrieved"] == 0 and result["after_retrieved"] == 1
    assert result["known_changes"] == 0


def test_retrieval_requires_matching_original_seed():
    rows = [dict(id=i, key=i, kind="audio", status="unfamiliar", usable=True) for i in "ab"]
    query = dict(id="q", key="q", kind="audio", status="unfamiliar", usable=True)
    vectors = {"a": np.array([1., 0.]), "b": np.array([0., 1.]), "q": np.array([0., 1.])}
    result = compare(rows, [query], vectors, rows)
    assert result["after_retrieved"] == 0
