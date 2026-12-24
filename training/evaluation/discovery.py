"""Review queues, matched candidate pools and exact random expectations."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from json import dumps
from math import comb, isfinite


@dataclass(frozen=True)
class Candidate:
    id: str
    recording: str
    score: float | None
    status: str
    labels: frozenset[str] = frozenset()
    group: str | None = None
    rain: bool = False
    assessed_labels: frozenset[str] | None = frozenset()


def mask_target_confidence(ranking, target):
    """Return the maximum retained score from a complete or top-ranked cache."""
    retained = [score for label, score in ranking if label != target]
    if not retained or any(score is None or not isfinite(score) for score in retained):
        return None
    return max(retained)


def _known(row, target):
    return row.assessed_labels is None or target in row.assessed_labels or target in row.labels


def _choose(n, k):
    return comb(n, k) if 0 <= k <= n else 0


def _base(pool, target):
    positives = sum(target in row.labels for row in pool)
    unassessed = sum(not _known(row, target) for row in pool)
    return {
        "candidate_count": len(pool), "positive_count": positives,
        "unassessed_count": unassessed,
        "no_eligible_positives": None if unassessed and not positives else positives == 0,
        "pool_sha256": sha256(dumps(sorted(r.id for r in pool), ensure_ascii=False).encode("utf-8")).hexdigest(),
    }


def _counts(rows):
    return {
        "rain_reviews": sum(r.rain for r in rows),
        "background_reviews": sum(r.status == "background" for r in rows),
        "ambiguous_reviews": sum(r.status == "ambiguous" for r in rows),
        "rain_ambiguous_reviews": sum(r.rain and r.status == "ambiguous" for r in rows),
    }


def _score(pool, selected, target, reason=None):
    result = _base(pool, target)
    result.update(dict.fromkeys((
        "selected_ids", "selected_count", "hit", "first_hit_rank", "reciprocal_rank",
        "distinct_recordings", "distinct_groups", "positive_windows", "positive_recordings",
        "unique_positive_windows", "unique_positive_recordings",
        *_counts([]),
    )))
    result["unavailable_reason"] = reason
    if selected is None:
        return result
    positives = [r for r in selected if target in r.labels]
    first = next((i for i, r in enumerate(selected, 1) if target in r.labels), None)
    complete = all(_known(r, target) for r in selected)
    result.update(
        selected_ids=[r.id for r in selected], selected_count=len(selected),
        hit=first is not None if complete else None, first_hit_rank=first if complete else None,
        reciprocal_rank=1 / first if complete and first else None,
        distinct_recordings=len({r.recording for r in selected}),
        distinct_groups=len({r.group for r in selected}) if all(r.group for r in selected) else None,
        positive_windows=[r.id for r in positives],
        positive_recordings=sorted({r.recording for r in positives}),
        unique_positive_windows=len(positives),
        unique_positive_recordings=len({r.recording for r in positives}),
        **_counts(selected),
    )
    if not complete:
        result["unavailable_reason"] = "selected target truth is incomplete"
    return result


def _random(pool, target, budget):
    result = _base(pool, target)
    n, k = len(pool), result["positive_count"]
    b = min(n, budget)
    total = comb(n, b)
    complete = not result["unassessed_count"]
    p = 1 - Fraction(_choose(n - k, b), total) if complete else None
    ranks = [Fraction(_choose(n - r, k - 1), comb(n, k)) for r in range(1, b + 1)] if complete else None

    def distinct(values):
        return float(sum(1 - Fraction(_choose(n - count, b), total)
                         for count in Counter(values).values()))

    return dict(
        result, selected_count=b, selected_ids=None, hit=None, first_hit_rank=None,
        reciprocal_rank=None, distinct_recordings=None, distinct_groups=None,
        unique_positive_windows=None, unique_positive_recordings=None,
        unavailable_reason=None if complete else "eligible target truth is incomplete",
        expected_hit_fraction=str(p) if p is not None else None,
        expected_hit_probability=float(p) if p is not None else None,
        first_hit_rank_probabilities=[float(v) for v in ranks] if ranks is not None else None,
        expected_first_hit_rank_given_hit=float(sum(i * v for i, v in enumerate(ranks, 1)) / p) if p else None,
        expected_reciprocal_rank_given_hit=float(sum(v / i for i, v in enumerate(ranks, 1)) / p) if p else None,
        expected_distinct_recordings=distinct(r.recording for r in pool),
        expected_distinct_groups=distinct(r.group for r in pool) if all(r.group for r in pool) else None,
        expected_unique_positive_windows=b * k / n if n and complete else (0 if complete else None),
        expected_unique_positive_recordings=distinct(r.recording for r in pool if target in r.labels) if complete else None,
        **{f"expected_{name}": (b * count / n if n else 0) for name, count in _counts(pool).items()},
    )


def evaluate_trial(rows, target, *, budget=5, shola_ids=None, shola_pool_ids=None):
    """Score one target after eligibility and any masking have been determined."""
    if type(budget) is not int or budget < 0:
        raise ValueError("review budget must be a nonnegative integer")
    rows = list(rows)
    indexed = {r.id: r for r in rows}
    if len(indexed) != len(rows):
        raise ValueError("duplicate candidate observation ID")
    if any(not r.id or not r.recording for r in rows):
        raise ValueError("candidate observation and recording IDs are required")
    unfamiliar = [r for r in rows if r.status == "unfamiliar"]
    eligible_ids = {r.id for r in unfamiliar}
    if shola_pool_ids is not None:
        shola_pool_ids = list(shola_pool_ids)
        if set(shola_pool_ids) != eligible_ids or len(shola_pool_ids) != len(eligible_ids):
            raise ValueError("Shola candidate IDs must equal the matched pool")
    if shola_ids is not None:
        shola_ids = list(shola_ids)
        if len(set(shola_ids)) != len(shola_ids):
            raise ValueError("duplicate selection ID")
        if not set(shola_ids) <= eligible_ids:
            raise ValueError("Shola selection contains an ineligible observation")
    result = {
        "shola": _score(unfamiliar, [indexed[i] for i in shola_ids[:budget]] if shola_ids is not None else None,
                        target, "ranking unavailable at this budget" if shola_ids is None else None),
    }
    for name, pool in (
        ("lowest_raw", rows),
        ("lowest_non_background", [r for r in rows if r.status != "background"]),
        ("lowest_same_pool", unfamiliar),
        ("lowest_recording_diverse_same_pool", unfamiliar),
    ):
        if any(r.score is None or not isfinite(r.score) for r in pool):
            result[name] = _score(pool, None, target, "candidate confidence missing or non-finite")
            continue
        ranked = sorted(pool, key=lambda r: r.score)
        if name == "lowest_recording_diverse_same_pool":
            first, remaining, seen = [], [], set()
            for row in ranked:
                (remaining if row.recording in seen else first).append(row)
                seen.add(row.recording)
            ranked = first + remaining
        result[name] = _score(pool, ranked[:budget], target)
    result["random_same_pool"] = _random(unfamiliar, target, budget)
    return result


def summarize_trials(trials):
    """Aggregate without treating targets or shared windows as independent."""
    by_method = defaultdict(list)
    for target, methods in trials.items():
        for method, result in methods.items():
            by_method[method].append((target, result))
    summary = {}
    for method, results in by_method.items():
        rows = [row for _, row in results]
        random = method == "random_same_pool"
        windows, recordings = defaultdict(list), defaultdict(list)
        for target, row in results:
            for window in row.get("positive_windows") or []:
                windows[window].append(target)
            for recording in row.get("positive_recordings") or []:
                recordings[recording].append(target)
        hits = [r["hit"] for r in rows]
        probabilities = [r.get("expected_hit_fraction") for r in rows]
        complete = not random and all(hit is not None for hit in hits)
        review_keys = [f"expected_{key}" if random else key for key in _counts([])]
        summary[method] = {
            "targets": len(rows), "hits": sum(hits) if complete else None,
            "expected_hits": float(sum(map(Fraction, probabilities))) if random and all(p is not None for p in probabilities) else None,
            "targets_without_eligible_positives": [target for target, r in results if r["no_eligible_positives"]],
            "unique_positive_windows": len(windows) if complete else None,
            "unique_positive_recordings": len(recordings) if complete else None,
            "successful_cross_trial_reuse": {
                "windows": {k: sorted(v) for k, v in sorted(windows.items()) if len(v) > 1},
                "recordings": {k: sorted(v) for k, v in sorted(recordings.items()) if len(v) > 1},
            } if complete else None,
            **{key: sum(r[key] for r in rows) if all(r[key] is not None for r in rows) else None
               for key in review_keys},
        }
    return summary
