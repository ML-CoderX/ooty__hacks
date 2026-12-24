"""Four-outcome decisions and binary, threshold-aware novelty metrics."""

from dataclasses import asdict, dataclass
from math import isfinite

from ._metrics import OUTCOMES, average_precision, ratio, score_steps


@dataclass(frozen=True)
class NoveltyObservation:
    id: str
    truth: str
    prediction: str
    score: float | None
    split: str
    recording: str | None = None


@dataclass(frozen=True)
class TaxonExclusion:
    post_hoc_masked: bool = False
    excluded_from_supervised_training: bool = False
    excluded_from_references: bool = False
    encoder_pretraining_exclusion_verified: bool = False
    encoder_pretraining_evidence: str | None = None

    def __post_init__(self):
        if self.encoder_pretraining_exclusion_verified and not self.encoder_pretraining_evidence:
            raise ValueError("verified encoder pretraining exclusion requires evidence")


@dataclass(frozen=True)
class FrozenThreshold:
    cutoff: float
    direction: str
    manifest: str
    validation_ids: frozenset[str]
    selection_rule: str = "maximum validation unknown F1 with ties resolved at the stricter cutoff"

    def __post_init__(self):
        if not self.manifest or not self.validation_ids or not isfinite(self.cutoff):
            raise ValueError("threshold requires a finite cutoff and validation provenance")
        _direction(self.direction)


def _direction(direction):
    if direction not in ("higher", "lower"):
        raise ValueError("unknown score direction must be higher or lower")
    return 1 if direction == "higher" else -1


def _validate(rows):
    if len({r.id for r in rows}) != len(rows) or any(not r.id for r in rows):
        raise ValueError("novelty observation IDs must be nonempty and unique")
    for row in rows:
        if row.truth not in OUTCOMES or row.prediction not in OUTCOMES:
            raise ValueError(f"unrecognized novelty outcome on {row.id}")
        if row.score is not None and not isfinite(row.score):
            raise ValueError(f"non-finite novelty score on {row.id}")


def _scored(rows, sign):
    if any(r.score is None for r in rows):
        return None
    return [(sign * r.score, r.truth == "unfamiliar") for r in rows]


def select_threshold(rows, *, direction, manifest):
    """Freeze an operating point from a verified validation partition."""
    rows = list(rows)
    _validate(rows)
    sign = _direction(direction)
    if not rows or any(r.split != "validation" for r in rows):
        raise ValueError("threshold selection requires validation rows only")
    scored = _scored([r for r in rows if r.truth != "ambiguous"], sign)
    if not scored or len({positive for _, positive in scored}) != 2:
        raise ValueError("validation needs known negatives, unknown positives and complete scores")
    positives = sum(positive for _, positive in scored)
    cutoff, _, _ = max(score_steps(scored), key=lambda step: (2 * step[1] / (positives + step[1] + step[2]), step[0]))
    return FrozenThreshold(sign * cutoff, direction, manifest, frozenset(r.id for r in rows))


def _ranking_metrics(scored, positives, negatives):
    if scored is None:
        return None, None, None
    ap = average_precision(scored)
    if not positives or not negatives:
        return ap, None, None
    area = previous_tp = previous_fp = 0
    fpr95 = None
    for _, tp, fp in score_steps(scored):
        area += (fp - previous_fp) * (tp + previous_tp)
        previous_tp, previous_fp = tp, fp
        if fpr95 is None and 20 * tp >= 19 * positives:
            fpr95 = fp / negatives
    return ap, area / (2 * positives * negatives), fpr95


def evaluate_novelty(rows, *, direction, threshold=None, recording_hours=None, exclusion=None):
    rows = list(rows)
    _validate(rows)
    sign = _direction(direction)
    if threshold is not None:
        if threshold.direction != direction:
            raise ValueError("score direction differs from the frozen threshold")
        if any(r.split != "test" or r.id in threshold.validation_ids for r in rows):
            raise ValueError("frozen threshold requires test rows disjoint from validation")
    matrix = {truth: dict.fromkeys(OUTCOMES, 0) for truth in OUTCOMES}
    for row in rows:
        matrix[row.truth][row.prediction] += 1
    eligible = [r for r in rows if r.truth != "ambiguous"]
    positives = sum(r.truth == "unfamiliar" for r in eligible)
    negatives = len(eligible) - positives
    scored = _scored(eligible, sign)
    ap, auc, fpr95 = _ranking_metrics(scored, positives, negatives)
    tp = fp = noise_alerts = None
    if threshold is None or scored is not None:
        alerts = [r for r in eligible if (r.prediction == "unfamiliar" if threshold is None
                                          else sign * r.score >= sign * threshold.cutoff)]
        tp = sum(r.truth == "unfamiliar" for r in alerts)
        fp = len(alerts) - tp
        noise_alerts = sum(r.truth == "background" for r in alerts)
    effort = None
    if recording_hours is not None:
        if any(not isfinite(h) or h <= 0 for h in recording_hours.values()):
            raise ValueError("recording effort must be positive, finite hours")
        if eligible and {r.recording for r in eligible} == set(recording_hours) and None not in recording_hours:
            effort = sum(recording_hours.values())
    return dict(
        sample_count=len(rows), binary_sample_count=len(eligible), unknown_support=positives,
        missing_scores=sum(r.score is None for r in eligible), direction=direction,
        threshold=None if threshold is None else {
            "cutoff": threshold.cutoff, "direction": threshold.direction, "manifest": threshold.manifest,
            "selection_rule": threshold.selection_rule, "validation_count": len(threshold.validation_ids),
        },
        binary_decision_source="saved four-outcome decisions" if threshold is None else "frozen score threshold",
        exclusion=asdict(exclusion) if exclusion else None,
        unknown_precision=ratio(tp, tp + fp) if tp is not None else None,
        unknown_recall=ratio(tp, positives) if tp is not None else None,
        unknown_f1=ratio(2 * tp, positives + tp + fp) if tp is not None else None,
        unknown_average_precision=ap, auroc=auc, fpr_at_95_unknown_recall=fpr95,
        false_positive_rate=ratio(fp, negatives) if fp is not None else None,
        known_rejection_rate=ratio(sum(matrix["known"].values()) - matrix["known"]["known"], sum(matrix["known"].values())),
        ambiguous_rate=ratio(sum(row["ambiguous"] for row in matrix.values()), len(rows)),
        noise_mistaken_unfamiliar=noise_alerts, false_unfamiliar_alerts=fp,
        effort_recording_hours=effort,
        false_unfamiliar_alerts_per_hour=ratio(fp, effort) if fp is not None else None,
        four_outcome_confusion=matrix,
    )
