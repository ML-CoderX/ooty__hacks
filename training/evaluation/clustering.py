"""Cluster membership, reference overlap and embedding cohesion."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from math import comb, dist, isfinite, sumprod

from ._metrics import ratio


@dataclass(frozen=True)
class ClusterMember:
    id: str
    group: str | None = None
    labels: frozenset[str] = frozenset()
    recording: str | None = None
    site: str | None = None
    day: str | None = None
    flagged: bool = False
    embedding: tuple[float, ...] | None = None


def _geometry(members, unit_vectors, representative):
    if not all(r.id in unit_vectors for r in members):
        return None, None, None
    total, minimum = 0.0, 1.0
    for a, b in combinations(members, 2):
        cosine = max(-1.0, min(1.0, sumprod(unit_vectors[a.id], unit_vectors[b.id])))
        total += cosine
        minimum = min(minimum, cosine)
    similarities = None
    if representative is not None:
        rep = unit_vectors[representative]
        similarities = {r.id: max(-1.0, min(1.0, sumprod(rep, unit_vectors[r.id])))
                        for r in members if r.id != representative}
    return total / comb(len(members), 2), minimum, similarities


def evaluate_clustering(rows, *, representatives=None, edges=None):
    """Summarize supplied assignments and optional complete neighbour graph."""
    rows = list(rows)
    representatives = representatives or {}
    ids = {r.id for r in rows}
    if len(ids) != len(rows) or "" in ids:
        raise ValueError("cluster observation IDs must be nonempty and unique")
    groups, vectors, dimensions = defaultdict(list), {}, set()
    membership = {}
    for row in rows:
        key = ("group", row.group) if row.group else ("singleton", row.id)
        groups[key].append(row)
        membership[row.id] = key
        if row.embedding is not None:
            norm = dist(row.embedding, [0] * len(row.embedding))
            if not norm or not isfinite(norm):
                raise ValueError(f"invalid embedding on {row.id}")
            dimensions.add(len(row.embedding))
            vectors[row.id] = tuple(x / norm for x in row.embedding)
    if len(dimensions) > 1:
        raise ValueError("embedding dimensions must agree")
    edge_counts, unique_edges = Counter(), set()
    for a, b in edges if edges is not None else ():
        edge = frozenset((a, b))
        if a == b or not edge <= ids or edge in unique_edges:
            raise ValueError(f"invalid or duplicate direct-neighbour edge {a}, {b}")
        unique_edges.add(edge)
        if membership[a] == membership[b]:
            edge_counts[membership[a]] += 1
    for group, representative in representatives.items():
        if membership.get(representative) != ("group", group):
            raise ValueError(f"representative {representative} is outside group {group}")
    fragmentation, detail = Counter(), {}
    purity_count = purity_denominator = 0
    for (kind, group), members in sorted(groups.items()):
        counts = Counter(label for row in members for label in set(row.labels))
        fragmentation.update(counts.keys())
        if len(members) < 2:
            continue
        labelled = sum(bool(r.labels) for r in members)
        modal_count = max(counts.values(), default=0)
        purity_count += modal_count
        purity_denominator += labelled
        mean, minimum, representative_cosines = _geometry(members, vectors, representatives.get(group))
        density = ratio(edge_counts[(kind, group)], comb(len(members), 2)) if edges is not None else None
        detail[group] = dict(
            size=len(members), member_ids=[r.id for r in members], flagged=sum(r.flagged for r in members),
            labelled_count=labelled, labelled_coverage=ratio(labelled, len(members)),
            label_support=dict(sorted(counts.items())), purity=ratio(modal_count, labelled),
            distinct_recordings=len({r.recording for r in members if r.recording}),
            distinct_site_days=len({(r.site, r.day) for r in members if r.site and r.day}),
            missing_recording=sum(not r.recording for r in members),
            missing_site_day=sum(not (r.site and r.day) for r in members),
            pairwise_cosine_mean=mean, pairwise_cosine_min=minimum,
            representative_id=representatives.get(group), representative_member_cosines=representative_cosines,
            representative_cosine_mean=(sum(representative_cosines.values()) / len(representative_cosines)
                                        if representative_cosines else None),
            direct_neighbour_density=density,
        )
    sizes = Counter(map(len, groups.values()))
    return dict(
        observation_count=len(rows), repeating_groups=len(detail), singletons=sizes[1],
        clustered_coverage=ratio(len(rows) - sizes[1], len(rows)), cluster_sizes=dict(sorted(sizes.items())),
        flagged_count=sum(r.flagged for r in rows),
        flagged_in_repeating_groups=sum(group["flagged"] for group in detail.values()),
        labelled_coverage=ratio(sum(bool(r.labels) for r in rows), len(rows)),
        purity=ratio(purity_count, purity_denominator), purity_labelled_count=purity_denominator,
        fragmentation=dict(sorted(fragmentation.items())), groups=detail,
    )
