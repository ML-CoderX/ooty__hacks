"""Deterministic parent-level roles shared by the pilot and full audit."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import random

from training.evaluation.splits import ManifestRow, SplitPolicy

from .metadata import ESC, WESTERN, SOURCES, Recording, western_identity
from .quality import event_issues

SEED = SOURCES["seed"]
FOLD_ROLES = {1: "development", 2: "train", 3: "train", 4: "validation", 5: "test"}
POLICIES = {
    WESTERN: SplitPolicy(strict_unknowns=True, site_independence=True),
    ESC: SplitPolicy(strict_unknowns=True, required_fields=("official_split",)),
}
CLOSED_MINIMUM = {"train": 3, "validation": 2, "test": 2}
OPEN_MINIMUM = {"taxa_per_role": 2, "groups_per_taxon": 2}


@dataclass(frozen=True)
class PreparedRow:
    manifest: ManifestRow
    filename: str
    media_path: str | None
    media_verified: bool
    independence_group: str
    native_metadata: dict


def recording_groups(data, media):
    """Union site, source, annotation-sequence, exact-file and decoded-audio relationships."""
    nodes, bins, parents = {}, defaultdict(list), {}
    for source in ("western", "esc"):
        metadata = data[source]
        audited = media.get(metadata.dataset, {})
        for name in sorted(set(metadata.recordings) | set(audited)):
            item = audited.get(name, {})
            record = metadata.recordings.get(name)
            if record is None:
                if metadata.dataset == WESTERN:
                    native, site, clock = western_identity(item.get("filename", name))
                    record = Recording(name, native, native, (), site, clock)
                else:
                    record = Recording(name, name, name, ())
            key = (metadata.dataset, name)
            nodes[key], parents[key] = (record, item), key
            values = [("recording", key[0], record.recording_id), ("source", key[0], record.source_id),
                      ("site", key[0], record.site), ("sequence", key[0], record.annotation_group),
                      ("sha256", "", item.get("sha256")), ("pcm", "", item.get("pcm_sha256"))]
            for field, domain, value in values:
                if value:
                    bins[field, domain, value].append(key)

    def root(key):
        while key != parents[key]:
            parents[key] = parents[parents[key]]
            key = parents[key]
        return key

    for related in bins.values():
        for other in related[1:]:
            a, b = root(related[0]), root(other)
            if a != b:
                parents[max(a, b)] = min(a, b)
    groups = defaultdict(list)
    for node in nodes:
        groups[root(node)].append(node)
    relationships = defaultdict(dict)
    for (field, scope, value), related in sorted(bins.items()):
        if len(related) > 1 and field != "site":
            relationships[field][f"{scope}/{value}" if scope else value] = ["/".join(k) for k in related]
    return nodes, sorted(groups.values()), dict(relationships)


def positive_taxa(record, item, dataset):
    if dataset == ESC:
        return record.labels
    return {event.label for event in record.events if not event_issues(event, item)}


def counts_for_role(roles, positives):
    counts = defaultdict(Counter)
    for index, role in roles.items():
        counts[role].update(positives[index])
    return counts


def supported_taxa(counts):
    return [taxon for taxon in counts["train"]
            if all(counts[role][taxon] >= minimum for role, minimum in CLOSED_MINIMUM.items())]


def assign_western(groups, eligible, positives, seed):
    """Select a seed-replayable grouped partition by positive support, before any models or scores."""
    n = len(eligible)
    if not n:
        return {}
    held = min(max(1, round(n * .15)), (n - 1) // 2)
    rng = random.Random(seed)
    best = None
    total = sum(len(groups[i]) for i in eligible)
    for _ in range(256):
        order = rng.sample(eligible, n)
        roles = {index: "validation" if rank < held else "test" if rank < 2 * held else "train"
                 for rank, index in enumerate(order)}
        counts = counts_for_role(roles, positives)
        coverage = supported_taxa(counts)
        sizes = Counter()
        for i, role in roles.items():
            sizes[role] += len(groups[i])
        deviation = sum(abs(sizes[role] / total - fraction)
                        for role, fraction in (("train", .7), ("validation", .15), ("test", .15)))
        score = (min(len(coverage), 20), -round(deviation, 10), len(coverage),
                 sum(min(counts["validation"][t], counts["test"][t]) for t in coverage))
        if best is None or score > best[0]:
            best = score, roles
    return best[1]


def reserve_unknowns(roles, positives, presence):
    """Find validation-only and test-only taxa with all occurrences excluded from closed fitting."""
    by_role = defaultdict(set)
    roles_by_label = defaultdict(set)
    for group, role in roles.items():
        by_role[role].add(group)
        for label in presence[group]:
            roles_by_label[label].add(role)

    def candidates(role):
        support = Counter()
        for group in sorted(by_role[role]):
            support.update(sorted(positives[group]))
        return sorted((label for label in support if roles_by_label[label] == {role}),
                      key=lambda label: (-support[label], label))

    final = candidates("test")[:5]
    valid, reserved = [], set()
    # Keep closed-set support when setting aside complete validation components.
    initial_support = len(supported_taxa(counts_for_role(roles, positives)))
    for label in candidates("validation"):
        taken = reserved | {group for group in by_role["validation"] if label in presence[group]}
        remaining = {i: role for i, role in roles.items() if i not in taken}
        if len(supported_taxa(counts_for_role(remaining, positives))) >= min(10, initial_support) and remaining != roles:
            if "validation" in remaining.values():
                valid.append(label)
                reserved = taken
        if len(valid) == 5:
            break
    return valid, final, reserved


def prepare_splits(data, media=None, *, seed=SEED):
    provisional = media is None
    media = media or {}
    nodes, groups, relationships = recording_groups(data, media)
    roles, exclusions = {}, data["exclusions"]
    exclude_sites, exclude_sources, exclude_hashes = (set(exclusions.get(k, ())) for k in
                                                      ("western_sites", "esc_sources", "media_sha256"))
    eligible, positives, presence, reasons = [], {}, {}, {}
    for i, group in enumerate(groups):
        datasets = {k[0] for k in group}
        western = datasets == {WESTERN}
        development, problems, original_roles = False, set(), set()
        positive, any_labels = set(), set()
        for key in group:
            record, item = nodes[key]
            dataset = key[0]
            any_labels.update(record.labels)
            positive.update(positive_taxa(record, item, dataset))
            problems.update(record.issues)
            problems.update(issue for issue in item.get("issues", ()) if issue != "outside_publisher_duration_range")
            if item.get("sha256") in exclude_hashes:
                development = True
            if dataset == WESTERN:
                development |= record.site in exclude_sites or record.filename in exclusions.get("western_filenames", ())
                if not record.site:
                    problems.add("missing_site")
                if record.recording_id in data["western"].audit.get("repeated_recording_ids", {}):
                    problems.add("repeated_recording_id")
            elif record.official:
                original_roles.add(FOLD_ROLES[record.official["fold"]])
                development |= record.source_id in exclude_sources
        positives[i], presence[i] = positive, any_labels
        if len(datasets) > 1:
            problems.add("cross_dataset_duplicate")
        if len(original_roles) > 1:
            problems.add("cross_experimental_role_source_or_duplicate")
        if problems:
            roles[i], reasons[i] = "quarantine", ";".join(sorted(problems))
        elif development:
            roles[i], reasons[i] = "development", "FieldPack site, source or media relationship"
        elif western:
            eligible.append(i)
        else:
            roles[i] = next(iter(original_roles), "quarantine")
    western_roles = assign_western(groups, eligible, positives, seed)
    roles.update(western_roles)
    val_unknown, test_unknown, reserved = reserve_unknowns(western_roles, positives, presence)
    unknown = {"validation": val_unknown, "test": test_unknown}

    def build(open_set):
        rows = []
        for i, group in enumerate(groups):
            if open_set and not any(k[0] == WESTERN for k in group):
                continue
            group_key = hashlib.sha256("\n".join("/".join(k) for k in group).encode()).hexdigest()
            role = "quarantine" if i in reserved and not open_set else roles[i]
            reason = reasons.get(i)
            if i in reserved and not open_set:
                reason = "Reserved for open-set validation; excluded from closed-set fitting"
            for dataset, name in group:
                record, item = nodes[dataset, name]
                if open_set and dataset != WESTERN:
                    continue
                sha = item.get("sha256", "")
                manifest_id = f"{dataset}/{name}"
                cfg = SOURCES["western" if dataset == WESTERN else "esc"]
                official = record.official
                fields = {
                    "id": manifest_id, "split": role, "dataset": dataset, "version": cfg["version"],
                    "source_id": record.source_id, "recording_id": record.recording_id, "media_sha256": sha,
                    "modality": "audio", "license": cfg["license"] if dataset == WESTERN else
                    ("CC-BY-3.0" if official.get("esc10") else "CC-BY-NC-3.0"),
                    "annotation_status": "source-positive-intervals" if dataset == WESTERN and record.events
                    else "source-clip-category" if official else "missing_metadata",
                    "site": record.site, "capture_time": record.capture_time,
                    "clock_provenance": "publisher filename IST" if record.capture_time else None,
                    "annotation_group": record.annotation_group, "duplicate_group": item.get("pcm_sha256"),
                    "official_split": f"fold-{official['fold']}" if official else None,
                    "annotation_provenance": cfg["url"], "license_source": cfg["license_url"],
                    "labels": record.labels, "exclusion_reason": reason,
                    "unknown_labels": tuple(sorted(set(record.labels) & set(unknown.get(role, ())))) if open_set else (),
                }
                blockers = set(item.get("issues", ())) - {"outside_publisher_duration_range"}
                verified = not provisional and bool(sha) and not blockers
                rows.append(PreparedRow(ManifestRow(**fields), record.filename, item.get("path"),
                                        verified, group_key, official))
        return sorted(rows, key=lambda row: row.manifest.id)

    closed, opened = build(False), build(True)
    support = species_support(closed, nodes)
    shortlisted = [r for r in support if r["dataset"] == WESTERN and
                   all(r[f"{role}_groups"] >= num for role, num in CLOSED_MINIMUM.items())]
    shortlisted.sort(key=lambda r: (-r["train_groups"], -r["train_recordings"], r["taxon"]))
    return {"closed": closed, "open": opened, "unknown": unknown, "support": support,
            "shortlist": [r["taxon"] for r in shortlisted[:20]], "relationships": relationships,
            "open_support": species_support(opened, nodes), "seed": seed, "provisional": provisional}


def species_support(rows, nodes):
    stats = defaultdict(lambda: {"sites": set(), "roles": defaultdict(set), "groups": defaultdict(set),
                                 "annotations": 0, "seconds": 0.0})
    for prepared in rows:
        row = prepared.manifest
        key = (row.dataset, row.id.split("/", 1)[1])
        record, media = nodes[key]
        positives = positive_taxa(record, media, row.dataset)
        for label in sorted(positives):
            value = stats[row.dataset, label]
            if record.site:
                value["sites"].add(record.site)
            value["roles"][row.split].add(row.id)
            value["groups"][row.split].add(prepared.independence_group)
        # Sum box durations. Overlapping boxes may describe simultaneous calls.
        for event in record.events:
            if not event_issues(event, media):
                value = stats[row.dataset, event.label]
                value["annotations"] += 1
                value["seconds"] += event.end - event.start
        if row.dataset == ESC and record.official:
            value = stats[row.dataset, record.labels[0]]
            value["annotations"] += 1
            value["seconds"] += media.get("duration", 0)
    result = []
    for (dataset, label), value in sorted(stats.items()):
        roles = value["roles"]
        entry = {"dataset": dataset, "taxon": label, "recordings": sum(map(len, roles.values())),
                 "sites": len(value["sites"]), "annotations": value["annotations"],
                 "positive_seconds_sum_of_boxes": round(value["seconds"], 6)}
        for role in ("train", "validation", "test", "development", "quarantine"):
            entry[f"{role}_recordings"] = len(roles[role])
            entry[f"{role}_groups"] = len(value["groups"][role])
        result.append(entry)
    return result

