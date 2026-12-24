import pytest

from training.evaluation.robustness import ConditionResult, PairedCapture, evaluate_fusion, evaluate_noise


def test_noise_reports_matched_degradation_and_retention_and_controls():
    clean = [ConditionResult("a", 1, True, False), ConditionResult("b", .5, True, False)]
    degraded = [ConditionResult("b", .5, True, True), ConditionResult("a", 0, False, False)]
    controls = [ConditionResult("rain", None, False, True)]
    report = evaluate_noise({"clean": clean, "snr_0": degraded, "noise_only": controls})
    assert report["snr_0"]["paired_difference_from_clean"] == -.5
    assert report["snr_0"]["biological_activity_retention"] == .5
    assert report["noise_only"]["false_unfamiliar_alerts"] == 1
    assert report["snr_0"]["unfamiliar_alerts"] == 1
    assert report["snr_10"]["sample_count"] == 0
    with pytest.raises(ValueError, match="sample IDs"):
        evaluate_noise({"clean": clean, "snr_0": degraded[:1]})


def test_fusion_requires_verified_provenance_and_complete_case_comparisons():
    pairs = [
        PairedCapture("p1", "a1", "v1", "event-1", "event-1", "capture manifest 1"),
        PairedCapture("p2", "a2", "v2", "event-2", "event-2", "capture manifest 2"),
    ]
    modes = {
        "audio_only": [ConditionResult("p1", .6), ConditionResult("p2", 1)],
        "visual_only": [ConditionResult("p1", .8), ConditionResult("p2", None)],
        "combined": [ConditionResult("p1", .9), ConditionResult("p2", .1)],
        "missing_visual": [ConditionResult("p1", .5), ConditionResult("p2", .6)],
        "timestamp_shuffled": [ConditionResult("p1", .4), ConditionResult("p2", .1)],
    }
    result = evaluate_fusion(pairs, modes)
    assert result["complete_case_count"] == 1
    assert result["stronger_individual_modality"] == "visual_only"
    assert result["difference_from_stronger"] == pytest.approx(.1)
    assert result["conditions"]["missing_visual"]["paired_comparison_count"] == 2
    assert result["conditions"]["timestamp_shuffled"]["paired_difference_from_combined"] == -.25
    for invalid in (
        PairedCapture("p1", "a", "v", "x", "y", "timestamps"),
        PairedCapture("p1", "a", "v", "x", "x", "simulation", simulated=True),
        PairedCapture("p1", "a", "v", "x", "x", ""),
    ):
        with pytest.raises(ValueError, match="genuine"):
            evaluate_fusion([invalid], modes)
