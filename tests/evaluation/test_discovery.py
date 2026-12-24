from dataclasses import replace
from fractions import Fraction

import pytest

from training.evaluation.discovery import Candidate, evaluate_trial, mask_target_confidence, summarize_trials


def test_matched_pools_diversity_ties_and_shared_successes():
    rows = [
        Candidate("rain", "r0", 0, "ambiguous", rain=True),
        Candidate("a", "r1", .1, "unfamiliar", group="g1"),
        Candidate("b", "r1", .1, "unfamiliar", {"x", "y"}, "g2"),
        Candidate("c", "r2", .2, "unfamiliar", group="g2"),
        Candidate("bg", "r3", .05, "background", {"x"}),
    ]
    rows = [replace(row, assessed_labels={"x", "y"}) for row in rows]
    x = evaluate_trial(rows, "x", budget=2, shola_ids=["b"])
    y = evaluate_trial(rows, "y", budget=2, shola_ids=["b"])
    assert x["lowest_raw"]["selected_ids"] == ["rain", "bg"]
    assert x["lowest_raw"]["rain_ambiguous_reviews"] == 1
    assert x["lowest_raw"]["background_reviews"] == 1
    assert x["lowest_non_background"]["candidate_count"] == 4
    matched = x["lowest_same_pool"]
    assert matched["selected_ids"] == ["a", "b"]
    assert matched["distinct_recordings"] == 1 and matched["distinct_groups"] == 2
    assert matched["first_hit_rank"] == 2 and matched["reciprocal_rank"] == .5
    assert x["lowest_recording_diverse_same_pool"]["selected_ids"] == ["a", "c"]
    assert x["random_same_pool"]["expected_hit_fraction"] == str(Fraction(2, 3))
    assert x["shola"]["candidate_count"] == x["random_same_pool"]["candidate_count"] == 3
    assert x["shola"]["pool_sha256"] == matched["pool_sha256"] == x["random_same_pool"]["pool_sha256"]
    assert x["lowest_raw"]["pool_sha256"] != matched["pool_sha256"]
    summary = summarize_trials({"x": x, "y": y})["lowest_same_pool"]
    assert summary["hits"] == 2 and summary["unique_positive_windows"] == 1
    assert summary["successful_cross_trial_reuse"]["windows"] == {"b": ["x", "y"]}


def test_small_empty_ineligible_and_all_positive_pools():
    rows = [Candidate("p", "r", .2, "unfamiliar", {"t"}, assessed_labels={"absent"})]
    result = evaluate_trial(rows, "t")
    random = result["random_same_pool"]
    assert (random["selected_count"], random["expected_hit_probability"]) == (1, 1)
    assert evaluate_trial(rows, "absent")["random_same_pool"]["expected_hit_probability"] == 0
    assert evaluate_trial([], "absent")["random_same_pool"]["expected_hit_probability"] == 0
    assert evaluate_trial(rows, "t", budget=0)["lowest_raw"]["first_hit_rank"] is None
    with pytest.raises(ValueError, match="duplicate"):
        evaluate_trial(rows * 2, "t")
    with pytest.raises(ValueError, match="eligible"):
        evaluate_trial(rows, "t", shola_ids=["outside"])
    with pytest.raises(ValueError, match="matched pool"):
        evaluate_trial(rows, "t", shola_ids=["p"], shola_pool_ids=[])


def test_incomplete_target_adjudication_and_missing_scores_are_visible():
    rows = [Candidate("p", "r", None, "unfamiliar", assessed_labels={"other"})]
    result = evaluate_trial(rows, "target", shola_ids=["p"])
    assert result["lowest_same_pool"]["hit"] is None
    assert result["shola"]["hit"] is None
    assert result["random_same_pool"]["expected_hit_probability"] is None
    incomplete = evaluate_trial([Candidate("unreviewed", "r", .2, "unfamiliar")], "target")
    assert incomplete["random_same_pool"]["expected_hit_probability"] is None
    assert incomplete["random_same_pool"]["no_eligible_positives"] is None


def test_masking_only_changes_the_best_retained_prediction():
    ranking = [("target", .8), ("companion", .6), (None, .5)]
    assert mask_target_confidence(ranking, "target") == .6
    assert mask_target_confidence(ranking, "absent") == .8
    assert mask_target_confidence(ranking[:1], "target") is None
