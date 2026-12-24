"""Masked single-label and multi-label classification evaluation."""

from collections import defaultdict
from dataclasses import dataclass
from math import isfinite

from ._metrics import OUTCOMES, average_precision, ratio


@dataclass(frozen=True)
class Recognition:
    id: str
    labels: frozenset[str]
    ranking: tuple[str | None, ...]
    status: str
    mask: frozenset[str] | None = None
    predicted: frozenset[str] | None = None
    scores: dict[str, float] | None = None
    recording: str | None = None
    site: str | None = None
    known_truth: bool | None = None

    def __post_init__(self):
        for name in ("labels", "mask", "predicted"):
            value = getattr(self, name)
            if value is not None:
                if isinstance(value, str):
                    raise ValueError(f"{name} must contain a collection of labels")
                object.__setattr__(self, name, frozenset(value))
        object.__setattr__(self, "ranking", tuple(self.ranking))


def _agreement(rows, budgets):
    labelled = [row for row in rows if row.labels]
    result = {}
    for k in budgets:
        eligible = [row for row in labelled if len(row.ranking) >= k]
        hits = sum(bool(row.labels.intersection(row.ranking[:k])) for row in eligible)
        result[k] = dict(hits=hits, count=len(eligible), rate=ratio(hits, len(eligible)),
                         missing_ranks=len(labelled) - len(eligible))
    return result


def _per_class(rows, classes):
    assessed = defaultdict(list)
    for row in rows:
        for label in row.labels if row.mask is None else row.mask:
            assessed[label].append(row)
    result = {}
    for label in classes:
        eligible = assessed[label]
        support = sum(label in r.labels for r in eligible)
        decisions = [r for r in eligible if r.predicted is not None]
        score_rows = [r for r in eligible if r.scores is not None and label in r.scores]
        counts = dict.fromkeys(("true_positives", "false_positives", "false_negatives", "precision", "recall", "f1"))
        if eligible and len(decisions) == len(eligible):
            tp = sum(label in r.labels and label in r.predicted for r in decisions)
            fp = sum(label not in r.labels and label in r.predicted for r in decisions)
            fn = support - tp
            counts.update(true_positives=tp, false_positives=fp, false_negatives=fn,
                          precision=ratio(tp, tp + fp), recall=ratio(tp, tp + fn), f1=ratio(2 * tp, 2 * tp + fp + fn))
        ap = None
        if support and len(score_rows) == len(eligible):
            ap = average_precision([(r.scores[label], label in r.labels) for r in score_rows])
        result[label] = dict(counts, support=support, evaluated_count=len(eligible),
                             decision_count=len(decisions), score_count=len(score_rows), average_precision=ap)
    return result


def _summary(rows, classes, budgets):
    accepted = [row for row in rows if row.status == "known"]
    known = [row for row in rows if row.known_truth is True or (row.known_truth is None and row.labels)]
    unfamiliar = sum(row.status == "unfamiliar" for row in known)
    per_class = _per_class(rows, classes)
    evaluated = [r for r in per_class.values() if r["evaluated_count"]]
    f1s = [r["f1"] for r in evaluated if r["f1"] is not None]
    aps = [r["average_precision"] for r in evaluated if r["average_precision"] is not None]
    micro_f1 = None
    if all(r["true_positives"] is not None for r in evaluated):
        tp, fp, fn = (sum(r[key] for r in evaluated) for key in ("true_positives", "false_positives", "false_negatives"))
        micro_f1 = ratio(2 * tp, 2 * tp + fp + fn)
    return dict(
        sample_count=len(rows), labelled_count=sum(bool(r.labels) for r in rows),
        per_class=per_class, macro_f1=ratio(sum(f1s), len(f1s)), macro_f1_class_count=len(f1s),
        micro_f1=micro_f1, mean_average_precision=ratio(sum(aps), len(aps)), map_class_count=len(aps),
        agreement=_agreement(rows, budgets), accepted_agreement=_agreement(accepted, budgets),
        accepted_count=len(accepted), acceptance_coverage=ratio(len(accepted), len(rows)),
        rejection_rate=ratio(len(rows) - len(accepted), len(rows)),
        ambiguous_rate=ratio(sum(r.status == "ambiguous" for r in rows), len(rows)),
        known_count=len(known), known_routed_unfamiliar=unfamiliar,
        known_routed_unfamiliar_rate=ratio(unfamiliar, len(known)),
        outcome_counts={status: sum(r.status == status for r in rows) for status in OUTCOMES},
    )


def evaluate_classification(rows, classes, *, mode, top_k=(1, 5)):
    """Evaluate explicit decisions and scores only on independently assessed class pairs."""
    rows, classes, budgets = list(rows), set(classes), tuple(top_k)
    if mode not in ("single", "multilabel"):
        raise ValueError("mode must be single or multilabel")
    if any(type(k) is not int or k < 1 for k in budgets):
        raise ValueError("top-k values must be positive integers")
    if len({r.id for r in rows}) != len(rows):
        raise ValueError("duplicate classification observation ID")
    recordings, sites = defaultdict(list), defaultdict(list)
    for row in rows:
        assessed = row.labels if row.mask is None else row.mask
        if not row.id or not row.labels <= assessed <= classes or row.status not in OUTCOMES:
            raise ValueError(f"invalid truth, mask, ID or decision outcome on {row.id}")
        if mode == "single" and (len(row.labels) > 1 or len(row.predicted or ()) > 1):
            raise ValueError(f"single-label mode requires at most one truth and prediction on {row.id}")
        if row.predicted is not None and not row.predicted <= classes:
            raise ValueError(f"predicted class outside the vocabulary on {row.id}")
        if row.scores is not None and any(not isfinite(s) for s in row.scores.values()):
            raise ValueError(f"non-finite class score on {row.id}")
        if row.recording:
            recordings[row.recording].append(row)
        if row.site:
            sites[row.site].append(row)
    classes = sorted(classes)
    return dict(
        _summary(rows, classes, budgets), mode=mode,
        by_recording={name: _summary(group, classes, budgets) for name, group in sorted(recordings.items())},
        by_site={name: _summary(group, classes, budgets) for name, group in sorted(sites.items())},
    )
