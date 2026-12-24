import json

import numpy as np

from sprint.discovery.registry import build_registry


def row(id, kind="audio", key=None, status="unfamiliar", **kw):
    return dict(id=id, kind=kind, key=key or id, status=status, usable=True,
                quality=.8, score=.2, site="A", time="2026-01-01T10:00:00Z", **kw)


def test_recurring_independent_sources_and_modalities():
    rows = [row("a"), row("b"), row("c", key="a"), row("i", kind="image")]
    vectors = {r["id"]: np.array([1., 0.]) for r in rows}
    result = build_registry(rows, vectors, {})
    group = next(c for c in result["clusters"] if "a" in c["members"])
    assert set(group["members"]) == {"a", "b", "c"}
    assert group["sources"] == 2 and group["recurrence"] > 0
    assert group["links"] == ["i"]
    assert all(c["kind"] == "audio" or c["members"] == ["i"] for c in result["clusters"])
    json.dumps(result, allow_nan=False)


def test_review_memory_and_undo_preserve_known():
    rows = [row("a"), row("b"), row("k", status="known")]
    vectors = {"a": np.array([1., 0.]), "b": np.array([.999, .02]), "k": np.array([0., 1.])}
    initial = build_registry(rows, vectors, {})
    reviewed = build_registry(rows, vectors, {"a": "background"})
    assert reviewed["learned"] == 1
    assert reviewed["after"]["candidates"] < initial["after"]["candidates"]
    assert reviewed["after"]["known"] == initial["after"]["known"] == 1
    assert build_registry(rows, vectors, {}) == initial
    assert any("b" in c["members"] and c["state"] == "background" for c in reviewed["clusters"])


def test_known_variation_and_noise_explain_candidates():
    rows = [row("k", status="known"), row("n", status="background"), row("a"), row("b"), row("c")]
    vectors = {"k": np.array([1., 0., 0.]), "n": np.array([0., 1., 0.]),
               "a": np.array([1., .01, 0.]), "b": np.array([0., 1., .01]), "c": np.array([0., 0., 1.])}
    result = build_registry(rows, vectors, {})
    states = {m: c["state"] for c in result["clusters"] for m in c["members"]}
    assert states["a"] == "known" and states["b"] == "background" and states["c"] == "candidate"


def test_context_requires_aware_time_and_site_and_excludes_flags():
    rows = [row("a"), row("b", kind="image"), row("c", kind="image"), row("d", kind="image")]
    rows[2]["time"] = "2026-01-01T10:00:00"
    rows[3]["site"] = "B"
    vectors = {r["id"]: np.array([1., 0.]) for r in rows}
    group = next(c for c in build_registry(rows, vectors, {})["clusters"] if "a" in c["members"])
    assert group["links"] == ["b"]
    rows[1]["flag"] = True
    group = next(c for c in build_registry(rows, vectors, {})["clusters"] if "a" in c["members"])
    assert group["links"] == []


def test_no_transitive_bridging_and_stable_order():
    rows = [row("a"), row("b"), row("c")]
    vectors = {k: np.array([np.cos(t), np.sin(t)]) for k, t in zip("abc", [0, .35, .70])}
    result = build_registry(rows, vectors, {})
    assert not any(len(c["members"]) == 3 for c in result["clusters"])
    assert result == build_registry(rows[::-1], vectors, {})


def test_conflicting_memory_remains_candidate_and_reports_proximity():
    rows = [row("a"), row("b"), row("c")]
    vectors = {k: np.array([1., 0.]) for k in "abc"}
    result = build_registry(rows, vectors, {"a": "reference", "b": "background"})
    group = next(c for c in result["clusters"] if "c" in c["members"])
    assert group["state"] == "candidate"
    assert "Conflicting reference matches" in group["reasons"]
    assert group["proximity"]["reference"] > .99
    assert group["proximity"]["background"] > .99
    assert result["reassessed"] == 0


def test_review_without_vector_and_reassessment_count():
    rows = [row("a"), row("b"), row("c")]
    result = build_registry(rows, {"b": np.array([1., 0.]), "c": np.array([1., 0.])},
                            {"a": "reference", "b": "background"})
    assert result["reassessed"] == 1
    assert next(c for c in result["clusters"] if "a" in c["members"])["state"] == "reference"
    assert next(c for c in result["clusters"] if "c" in c["members"])["state"] == "background"


def test_context_conflicts_and_timezone_conversion():
    rows = [row("a"), row("b", kind="image"), row("c", kind="image")]
    rows[1]["time"] = "2026-01-01T15:30:30+05:30"
    rows[2]["site"] = "B"
    vectors = {k: np.array([1., 0.]) for k in "abc"}
    group = next(c for c in build_registry(rows, vectors, {})["clusters"] if "a" in c["members"])
    assert group["links"] == ["b"]
    assert "Nearby observations have different sites" in group["reasons"]


def test_ambiguous_is_quarantined_and_flagged_known_preserved():
    rows = [row("a", status="ambiguous"), row("b", status="known"), row("c"), row("d")]
    rows[1]["flag"] = True
    rows[2]["flag"] = True
    rows[3]["usable"] = False
    vectors = {k: np.array([1., 0.]) for k in "abcd"}
    result = build_registry(rows, vectors, {})
    states = {m: c["state"] for c in result["clusters"] for m in c["members"]}
    assert states == dict(a="ambiguous", b="known", c="candidate", d="ambiguous")
    assert result["summary"]["observations"] == sum(result["summary"][k] for k in
        ("known", "background", "ambiguous", "unfamiliar"))
    assert result["reassessed"] == 0
