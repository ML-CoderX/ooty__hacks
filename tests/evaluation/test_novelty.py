import pytest

from training.evaluation.novelty import NoveltyObservation, TaxonExclusion, evaluate_novelty, select_threshold


def rows(split="test", prefix=""):
    return [
        NoveltyObservation(prefix + "1", "unfamiliar", "unfamiliar", .8, split, "r"),
        NoveltyObservation(prefix + "2", "unfamiliar", "ambiguous", .4, split, "r"),
        NoveltyObservation(prefix + "3", "background", "unfamiliar", .4, split, "r"),
        NoveltyObservation(prefix + "4", "known", "known", .2, split, "r"),
        NoveltyObservation(prefix + "5", "ambiguous", "ambiguous", None, split, "r"),
    ]


def test_four_outcomes_and_threshold_free_metrics():
    report = evaluate_novelty(rows(), direction="higher", recording_hours={"r": .5})
    assert report["unknown_precision"] == report["unknown_recall"] == report["unknown_f1"] == .5
    assert report["unknown_average_precision"] == pytest.approx(5 / 6)
    assert report["auroc"] == .875
    assert report["fpr_at_95_unknown_recall"] == .5
    assert report["noise_mistaken_unfamiliar"] == 1
    assert report["false_unfamiliar_alerts_per_hour"] == 2
    assert report["four_outcome_confusion"]["unfamiliar"]["ambiguous"] == 1
    assert evaluate_novelty(rows()[:2], direction="higher")["auroc"] is None


def test_threshold_is_validation_selected_directional_and_frozen():
    with pytest.raises(ValueError, match="validation"):
        select_threshold(rows(), direction="higher", manifest="locked-val")
    validation = [
        NoveltyObservation("v1", "unfamiliar", "known", .1, "validation", "val"),
        NoveltyObservation("v2", "known", "known", .7, "validation", "val"),
    ]
    threshold = select_threshold(validation, direction="lower", manifest="locked-val")
    result = evaluate_novelty(rows(), direction="lower", threshold=threshold,
                             exclusion=TaxonExclusion(post_hoc_masked=True))
    assert threshold.cutoff == .1
    assert result["threshold"]["manifest"] == "locked-val"
    assert result["unknown_recall"] == 0
    assert result["exclusion"]["encoder_pretraining_exclusion_verified"] is False
    with pytest.raises(ValueError, match="direction"):
        evaluate_novelty(rows(), direction="higher", threshold=threshold)
    with pytest.raises(ValueError, match="validation"):
        evaluate_novelty(validation, direction="lower", threshold=threshold)
    with pytest.raises(ValueError, match="evidence"):
        TaxonExclusion(encoder_pretraining_exclusion_verified=True)


def test_auc_and_ap_match_scikit_learn_on_tied_scores():
    metrics = pytest.importorskip("sklearn.metrics", exc_type=ImportError)
    report = evaluate_novelty(rows(), direction="higher")
    truth = [1, 1, 0, 0]
    scores = [.8, .4, .4, .2]
    assert report["auroc"] == pytest.approx(metrics.roc_auc_score(truth, scores))
    assert report["unknown_average_precision"] == pytest.approx(metrics.average_precision_score(truth, scores))
