import pytest

from training.evaluation.classification import Recognition, evaluate_classification


def test_multilabel_masks_metrics_acceptance_and_strata():
    rows = [
        Recognition("1", {"a", "b"}, ("b", "a"), "known", {"a", "b"}, {"a"}, {"a": .8, "b": .4}, "r1", "s"),
        Recognition("2", {"a"}, ("b", "a"), "unfamiliar", {"a"}, {"b"}, {"a": .3}, "r2", "s"),
        Recognition("3", set(), ("b", "a"), "ambiguous", {"a", "b"}, {"b"}, {"a": .4, "b": .3}, "r2", "s"),
    ]
    result = evaluate_classification(rows, ("a", "b", "c"), mode="multilabel", top_k=(1, 2))
    assert result["agreement"][1] == {"hits": 1, "count": 2, "rate": .5, "missing_ranks": 0}
    assert result["agreement"][2]["hits"] == 2
    assert result["accepted_agreement"][1]["rate"] == 1
    assert result["acceptance_coverage"] == 1 / 3
    assert result["known_routed_unfamiliar"] == 1
    assert result["per_class"]["a"]["f1"] == pytest.approx(2 / 3)
    assert result["per_class"]["a"]["average_precision"] == pytest.approx(5 / 6)
    assert result["per_class"]["b"]["false_positives"] == 1
    assert result["per_class"]["b"]["false_negatives"] == 1
    assert result["per_class"]["c"]["f1"] is None
    assert result["micro_f1"] == .4
    assert result["macro_f1"] == pytest.approx(1 / 3)
    assert result["mean_average_precision"] == pytest.approx(11 / 12)
    assert result["by_recording"]["r2"]["sample_count"] == 2
    assert result["by_site"]["s"]["sample_count"] == 3


def test_truncated_visual_scores_support_only_available_agreement():
    rows = [Recognition("i", {"bobcat"}, ("bobcat",), "known")]
    result = evaluate_classification(rows, ["bobcat"], mode="single", top_k=(1, 5))
    assert result["agreement"][1]["rate"] == 1
    assert result["agreement"][5]["rate"] is None
    assert result["agreement"][5]["missing_ranks"] == 1
    assert result["micro_f1"] is None
    assert result["mean_average_precision"] is None
    with pytest.raises(ValueError, match="single-label"):
        evaluate_classification([Recognition("i", {"a", "b"}, (), "ambiguous")], ["a", "b"], mode="single")


def test_zero_support_false_positives_and_incomplete_decisions():
    row = Recognition("i", set(), (), "background", {"a"}, {"a"}, {"a": 0})
    report = evaluate_classification([row], ["a"], mode="multilabel")
    assert report["per_class"]["a"]["support"] == 0
    assert report["per_class"]["a"]["recall"] is None
    assert report["macro_f1"] == 0
    assert report["mean_average_precision"] is None
