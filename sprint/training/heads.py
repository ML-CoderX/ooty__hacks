"""Closed-set cosine prototypes over verified, row-aligned acoustic features."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import math

import numpy as np


DIMENSIONS = 1280
WIDTHS = {"western_ghats": 13, "esc50": 48}


def _class_codes(dataset, classes):
    classes = tuple(classes)
    if (dataset not in WIDTHS or not classes
            or any(not isinstance(code, str) or not code for code in classes)
            or len(set(classes)) != len(classes)):
        raise ValueError("Invalid dataset or ordered class mapping")
    return classes


def _vectors(values):
    vectors = np.asarray(values)
    if (vectors.ndim not in (1, 2) or vectors.shape[-1] != DIMENSIONS
            or vectors.dtype.kind != "f" or not np.isfinite(vectors).all()):
        raise ValueError(f"Expected finite floating point embeddings with {DIMENSIONS} dimensions")
    return vectors.astype(np.float64, copy=False)


def _normalize(vectors):
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    if np.any((norms <= 0) | ~np.isfinite(norms)):
        raise ValueError("Cannot score or fit an invalid or zero-norm embedding")
    return vectors / norms


@dataclass(frozen=True)
class Head:
    dataset: str
    classes: tuple[str, ...]
    prototypes: np.ndarray

    def score(self, embeddings):
        """Return cosine scores in classes order, one vector per window or pooled clip."""
        return np.clip(_normalize(_vectors(embeddings)) @ self.prototypes.T, -1, 1)


def _rows(dataset, classes, split, shards, partitions):
    seen = set()
    positions = {code: i for i, code in enumerate(classes)}
    for arrays, rows in shards:
        count = len(rows)
        try:
            embeddings = _vectors(arrays["embeddings"])
            targets, mask = arrays["targets"], arrays["target_mask"]
            baseline = arrays["bird_scores"] if dataset == "western_ghats" and split == "validation" else None
        except KeyError as error:
            raise ValueError(f"04A shard is missing {error.args[0]} for {dataset}/{split}") from error
        if embeddings.shape != (count, DIMENSIONS):
            raise ValueError("Embedding and metadata row dimensions disagree")
        if (targets.shape != (count, len(classes)) or mask.shape != targets.shape
                or targets.dtype != np.bool_ or mask.dtype != np.bool_ or np.any(targets & ~mask)):
            raise ValueError("Targets and target_mask must align with rows and ordered classes")
        if baseline is not None and (baseline.shape != targets.shape or baseline.dtype.kind != "f"
                                     or not np.isfinite(baseline).all()
                                     or np.any((baseline < 0) | (baseline > 1))):
            raise ValueError("Regional bird_scores must align with the approved class columns")
        for index, row in enumerate(rows):
            try:
                if row["split"] != split or row["dataset"] != dataset:
                    raise ValueError(f"Expected only {dataset}/{split} feature rows")
                key = row["observation_id"]
                identifiers = {field: row[field] for field in (
                    "recording_observation_id", "parent_recording_id", "independence_group", "media_sha256"
                )}
                labels = row["positive_labels"]
                usable = row["audio_quality"]["usable"]
                duration = row["valid_duration"]
            except (KeyError, TypeError) as error:
                raise ValueError(f"04A metadata is incomplete for {dataset}/{split}: {error}") from error
            if (any(not isinstance(value, str) or not value for value in [key, *identifiers.values()])
                    or type(usable) is not bool
                    or type(duration) not in (int, float) or not math.isfinite(duration) or duration <= 0
                    or not isinstance(labels, list) or any(not isinstance(label, str) for label in labels)):
                raise ValueError("Invalid feature row identity, duration, quality or labels")
            if key in seen:
                raise ValueError(f"Duplicate feature observation: {key}")
            seen.add(key)
            for field, value in identifiers.items():
                if partitions.setdefault((field, value), split) != split:
                    raise ValueError(f"Train/validation collision in {field}: {value}")
            positives = tuple(np.flatnonzero(targets[index]))
            if set(positives) != {positions[label] for label in labels if label in positions}:
                raise ValueError(f"Target columns disagree with positive_labels for {key}")
            vector = embeddings[index]
            usable = usable and bool(np.any(vector))
            yield row, vector, positives, usable, None if baseline is None else baseline[index]
    if not seen:
        raise ValueError(f"No features for {dataset}/{split}. Complete Session 04A extraction.")


def _western_queries(rows):
    for row, vector, positives, usable, baseline in rows:
        if usable and positives:
            parent = row["parent_recording_id"]
            yield parent, parent, row["independence_group"], vector, positives, baseline


def _esc_queries(rows):
    clips, scoped = {}, {}
    for row, vector, positives, usable, _ in rows:
        clip = row["recording_observation_id"]
        parent, group = row["parent_recording_id"], row["independence_group"]
        identity = (parent, group, positives)
        if len(positives) > 1 or scoped.setdefault(clip, identity) != identity:
            raise ValueError(f"Inconsistent ESC-50 clip label or identity: {clip}")
        if usable and positives:
            duration = row["valid_duration"]
            total, weight = clips.get(clip, (0, 0))
            clips[clip] = total + duration * vector, weight + duration
    for clip, (total, weight) in sorted(clips.items()):
        parent, group, positives = scoped[clip]
        pooled = total / weight
        if np.any(pooled):
            yield clip, parent, group, pooled, positives, None


def _fit(dataset, classes, queries):
    by_class = [dict() for _ in classes]
    class_parents = [set() for _ in classes]
    groups = [set() for _ in classes]
    parents = set()
    unit_count = 0
    for unit, parent, group, vector, positives, _ in queries:
        parents.add(parent)
        unit_count += 1
        for index in positives:
            class_parents[index].add(parent)
            groups[index].add(group)
            if unit not in by_class[index]:
                by_class[index][unit] = (vector.copy(), 1)
            else:
                total, count = by_class[index][unit]
                total += vector
                by_class[index][unit] = (total, count + 1)
    unsupported = [code for code, contributions in zip(classes, by_class, strict=True) if not contributions]
    if unsupported:
        raise ValueError(f"Missing usable train positives for classes: {', '.join(unsupported)}")
    centroids = [np.mean([total / count for _, (total, count) in sorted(contributions.items())], axis=0)
                 for contributions in by_class]
    prototypes = _normalize(np.stack(centroids)).astype("<f4")
    return Head(dataset, classes, prototypes), {
        "eligible_queries": unit_count,
        "parents": len(parents),
        "positive_parents_by_class": dict(zip(classes, map(len, class_parents), strict=True)),
        "positive_groups_by_class": dict(zip(classes, map(len, groups), strict=True)),
    }


def _hits(scores, positives):
    ranked = np.argsort(-scores, kind="stable")
    return ranked[0] in positives, any(column in positives for column in ranked[:5])


def _agreement(by_parent):
    counts = [by_parent[key] for key in sorted(by_parent)]
    return {
        "top1_parent_mean": math.fsum(first / n for first, _, n in counts) / len(counts),
        "top5_parent_mean": math.fsum(five / n for _, five, n in counts) / len(counts),
        "top1_query_hits": sum(first for first, _, _ in counts),
        "top5_query_hits": sum(five for _, five, _ in counts),
    }


def _evaluate(head, queries):
    models = ["prototype"] + (["regional_birdnet"] if head.dataset == "western_ghats" else [])
    counts = {model: defaultdict(Counter) for model in models}
    parents_by_class = defaultdict(set)
    groups = set()
    total = 0
    for _, parent, group, vector, positives, baseline in queries:
        for index in positives:
            parents_by_class[index].add(parent)
        groups.add(group)
        total += 1
        scores = [head.score(vector), baseline]
        for model, values in zip(models, scores[:len(models)], strict=True):
            first, five = _hits(values, positives)
            item = counts[model][parent]
            item.update({0: int(first), 1: int(five), 2: 1})
    if not total:
        raise ValueError("No usable annotated validation queries")
    by_method = {
        model: _agreement({parent: (item[0], item[1], item[2]) for parent, item in per_parent.items()})
        for model, per_parent in counts.items()
    }
    return {
        "eligible_queries": total,
        "parents": len(counts["prototype"]),
        "independence_groups": len(groups),
        "positive_parents_by_class": {code: len(parents_by_class[i]) for i, code in enumerate(head.classes)},
        "top5_candidates": min(5, len(head.classes)),
        **by_method,
    }


def fit_evaluate(dataset, classes, train_shards, validation_shards):
    """Fit from train shards, then measure top-k annotation agreement on validation."""
    classes = _class_codes(dataset, classes)
    partitions = {}
    queries = _western_queries if dataset == "western_ghats" else _esc_queries
    train = queries(_rows(dataset, classes, "train", train_shards, partitions))
    head, support = _fit(dataset, classes, train)
    validation = queries(_rows(dataset, classes, "validation", validation_shards, partitions))
    return head, {"train": support, "validation": _evaluate(head, validation)}
