"""Paired noise and audiovisual comparisons on precomputed outputs."""

from dataclasses import dataclass
from math import isfinite
from statistics import fmean

from ._metrics import ratio


NOISE_CONDITIONS = ("clean", "snr_10", "snr_0", "snr_minus_5", "noise_only")
FUSION_CONDITIONS = (
    "audio_only", "visual_only", "combined", "missing_audio", "missing_visual",
    "conflicting", "timestamp_shuffled",
)


@dataclass(frozen=True)
class ConditionResult:
    id: str
    score: float | None
    biological_detected: bool | None = None
    unfamiliar_alert: bool | None = None
    unfamiliar_truth: bool | None = None


@dataclass(frozen=True)
class PairedCapture:
    id: str
    audio_id: str
    visual_id: str
    audio_event: str
    visual_event: str
    verification: str
    simulated: bool = False


def _prepare(conditions, allowed):
    if set(conditions) - set(allowed):
        raise ValueError("unrecognized evaluation condition")
    indexed = {}
    for condition, rows in conditions.items():
        rows = list(rows)
        batch = {r.id: r for r in rows}
        if len(batch) != len(rows) or "" in batch:
            raise ValueError(f"duplicate or missing sample IDs in {condition}")
        if any(r.score is not None and not isfinite(r.score) for r in rows):
            raise ValueError(f"non-finite metric in {condition}")
        indexed[condition] = batch
    return indexed


def _match(reference, observed, condition):
    if set(reference) != set(observed):
        raise ValueError(f"{condition} sample IDs differ from the paired reference")


def _summary(rows, *, noise_only=False):
    scores = [r.score for r in rows if r.score is not None]
    alerts = [r.unfamiliar_alert for r in rows if r.unfamiliar_alert is not None]
    biological = [r.biological_detected for r in rows if r.biological_detected is not None]
    negatives = [r for r in rows if (noise_only or r.unfamiliar_truth is False) and r.unfamiliar_alert is not None]
    return dict(
        sample_count=len(rows), scored_count=len(scores), mean_score=fmean(scores) if scores else None,
        alert_evaluated_count=len(alerts), unfamiliar_alerts=sum(alerts) if alerts else None,
        biological_evaluated_count=len(biological),
        biological_detection_rate=ratio(sum(biological), len(biological)),
        false_alert_evaluated_count=len(negatives),
        false_unfamiliar_alerts=sum(r.unfamiliar_alert for r in negatives) if negatives else None,
    )


def _paired_difference(reference, observed):
    changes = [r.score - reference[i].score for i, r in sorted(observed.items())
               if r.score is not None and reference[i].score is not None]
    return len(changes), fmean(changes) if changes else None


def evaluate_noise(conditions):
    """Compare SNR conditions on clean biological sample IDs and score noise-only separately."""
    batches = _prepare(conditions, NOISE_CONDITIONS)
    clean = batches.get("clean", {})
    result = {}
    for name in NOISE_CONDITIONS:
        observed = batches.get(name, {})
        detail = _summary(list(observed.values()), noise_only=name == "noise_only")
        if name in batches and name not in ("clean", "noise_only"):
            _match(clean, observed, name)
            n, delta = _paired_difference(clean, observed)
            retained = [r.biological_detected for i, r in observed.items()
                        if clean[i].biological_detected is True and r.biological_detected is not None]
            detail.update(paired_comparison_count=n, paired_difference_from_clean=delta,
                          biological_activity_retention=ratio(sum(retained), len(retained)),
                          retention_denominator=len(retained))
        if name == "noise_only" and set(observed) & set(clean):
            raise ValueError("noise-only controls require separate sample IDs")
        result[name] = detail
    return result


def evaluate_fusion(pairs, conditions):
    """Evaluate higher-is-better per-event scores from verified synchronized source pairs."""
    pairs = list(pairs)
    pair_ids = {p.id for p in pairs}
    if "" in pair_ids or len(pair_ids) != len(pairs):
        raise ValueError("duplicate or missing audiovisual pair IDs")
    for pair in pairs:
        if (pair.simulated or not pair.verification.strip() or not pair.audio_event
                or pair.audio_event != pair.visual_event or not pair.audio_id or not pair.visual_id):
            raise ValueError(f"pair {pair.id} lacks genuine synchronized capture provenance")
    batches = _prepare(conditions, FUSION_CONDITIONS)
    for name, batch in batches.items():
        _match(pair_ids, batch, name)
    result = {}
    for name in FUSION_CONDITIONS:
        observed = batches.get(name, {})
        detail = _summary(list(observed.values()))
        if observed and name != "combined" and "combined" in batches:
            n, delta = _paired_difference(batches["combined"], observed)
            detail.update(paired_comparison_count=n, paired_difference_from_combined=delta)
        result[name] = detail
    genuine = ("audio_only", "visual_only", "combined")
    common = [i for i in sorted(pair_ids) if all(i in batches.get(c, {}) and batches[c][i].score is not None for c in genuine)]
    means = {c: fmean(batches[c][i].score for i in common) if common else None for c in genuine}
    strongest = max(genuine[:2], key=means.get) if common else None
    return dict(
        pair_count=len(pairs), recording_event_count=len({p.audio_event for p in pairs}),
        complete_case_count=len(common), conditions=result, complete_case_means=means,
        stronger_individual_modality=strongest,
        difference_from_stronger=means["combined"] - means[strongest] if common else None,
    )
