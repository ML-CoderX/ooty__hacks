"""Seeded equal-weight independent-unit bootstrap with paired resampling."""

import random
from collections import defaultdict
from dataclasses import dataclass
from math import floor, isfinite
from statistics import fmean


@dataclass(frozen=True)
class UnitOutcome:
    id: str
    unit: str
    value: float | None


def _index(rows):
    rows = list(rows)
    indexed = {r.id: r for r in rows}
    if len(indexed) != len(rows) or any(not r.id or not r.unit for r in rows):
        raise ValueError("sample IDs must be unique and independent units are required")
    if any(r.value is not None and not isfinite(r.value) for r in rows):
        raise ValueError("bootstrap outcomes must be finite or missing")
    return indexed


def _percentile(values, q):
    position = q * (len(values) - 1)
    lo = floor(position)
    fraction = position - lo
    return values[lo] * (1 - fraction) + values[min(lo + 1, len(values) - 1)] * fraction


def bootstrap_units(rows, comparator=None, *, unit_type, seed=0, resamples=2000, confidence=.95):
    """Estimate the average unit mean, or paired average unit mean difference."""
    if not unit_type or type(seed) is not int or type(resamples) is not int or resamples < 2 or not 0 < confidence < 1:
        raise ValueError("supply a named unit, integer seed, at least two draws and confidence in (0, 1)")
    indexed = _index(rows)
    paired = _index(comparator) if comparator is not None else None
    if paired is not None:
        if paired.keys() != indexed.keys():
            raise ValueError("paired comparisons require the same sample IDs")
        if any(paired[i].unit != row.unit for i, row in indexed.items()):
            raise ValueError("paired comparisons require the same independent units")
    by_unit = defaultdict(list)
    for id, row in sorted(indexed.items()):
        if row.value is not None and (paired is None or paired[id].value is not None):
            by_unit[row.unit].append(row.value if paired is None else row.value - paired[id].value)
    means = [fmean(values) for _, values in sorted(by_unit.items())]
    count = len(means)
    interval = None
    if count >= 5:
        rng = random.Random(seed)
        draws = sorted(fmean(rng.choices(means, k=count)) for _ in range(resamples))
        alpha = (1 - confidence) / 2
        interval = [_percentile(draws, alpha), _percentile(draws, 1 - alpha)]
    warning = None
    if count < 5:
        warning = "Fewer than five independent units. Interval unavailable."
    elif count < 10:
        warning = "Fewer than ten independent units. Treat the interval as descriptive."
    return dict(
        unit_type=unit_type, independent_units=count, effective_population=sum(map(len, by_unit.values())),
        input_population=len(indexed), paired=paired is not None,
        point_estimate=fmean(means) if means else None, interval=interval,
        method="equal-unit percentile bootstrap", confidence=confidence, seed=seed, resamples=resamples,
        warning=warning,
    )
