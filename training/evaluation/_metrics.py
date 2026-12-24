"""Small numerical primitives shared by the evaluation measures."""

from itertools import groupby


OUTCOMES = ("known", "unfamiliar", "background", "ambiguous")


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def score_steps(scored):
    """Yield cutoff and cumulative counts after including its complete tie block."""
    tp = fp = 0
    for cutoff, tied in groupby(sorted(scored, reverse=True), key=lambda row: row[0]):
        positives = [positive for _, positive in tied]
        tp += sum(positives)
        fp += len(positives) - sum(positives)
        yield cutoff, tp, fp


def average_precision(scored):
    positives = sum(positive for _, positive in scored)
    if not positives:
        return None
    weighted = previous = 0
    for _, tp, fp in score_steps(scored):
        weighted += (tp - previous) * tp / (tp + fp)
        previous = tp
    return weighted / positives
