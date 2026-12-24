"""Manifest provenance, cross-split leakage and fit-scope checks."""

import re
from collections import defaultdict
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from unicodedata import normalize


SPLITS = {"train", "validation", "test", "reference", "development", "quarantine"}
FIT_SPLITS = {"preprocessing": "train", "threshold": "validation", "calibration": "validation",
              "supervised_training": "train", "reference": "reference"}


@dataclass(frozen=True)
class ManifestRow:
    id: str
    split: str
    dataset: str
    version: str
    source_id: str
    media_sha256: str
    modality: str
    license: str
    annotation_status: str
    recording_id: str | None = None
    burst_id: str | None = None
    event_id: str | None = None
    site: str | None = None
    deployment: str | None = None
    annotation_group: str | None = None
    duplicate_group: str | None = None
    parents: tuple[str, ...] = ()
    augmented: bool = False
    labels: tuple[str, ...] = ()
    unknown_labels: tuple[str, ...] = ()
    reference_verified: bool = False
    official_split: str | None = None
    capture_time: str | None = None
    clock_provenance: str | None = None
    annotation_provenance: str | None = None
    license_source: str | None = None
    exclusion_reason: str | None = None


@dataclass(frozen=True)
class SplitPolicy:
    site_independence: bool = False
    deployment_independence: bool = False
    require_burst_id: bool = True
    require_official_split: bool = False
    required_fields: tuple[str, ...] = ()
    strict_unknowns: bool = False

    def __post_init__(self):
        if set(self.required_fields) - ManifestRow.__dataclass_fields__.keys():
            raise ValueError("split policy names an unrecognized manifest field")


@dataclass(frozen=True)
class FitRecord:
    purpose: str
    observation_ids: tuple[str, ...]


@dataclass(frozen=True)
class ManifestIssue:
    code: str
    message: str
    observation_ids: tuple[str, ...] = ()


def _normalize_taxon(value):
    return normalize("NFKC", value).strip().casefold()


def _resolved_aliases(aliases):
    lookup = {}
    for source, target in (aliases or {}).items():
        key, value = _normalize_taxon(source), _normalize_taxon(target)
        if key in lookup and lookup[key] != value:
            raise ValueError(f"conflicting canonical aliases for {key}")
        if key in {"", "????"}:
            raise ValueError("unmapped placeholders cannot be taxonomy aliases")
        lookup[key] = value
    result = {}
    for source in lookup:
        seen, value = set(), source
        while value in lookup and lookup[value] != value:
            if value in seen:
                raise ValueError(f"taxonomy alias cycle involving {source}")
            seen.add(value)
            value = lookup[value]
        if not value or value == "????":
            raise ValueError(f"taxonomy alias {source} has no canonical mapped value")
        result[source] = value
    return result


def validate_manifest(rows, *, policy=None, dataset_policies=None, aliases=None, held_out=(),
                      validation_unknown=(), final_unknown=(), fits=()):
    """Return actionable violations. Dataset-level policies can preserve official assignments."""
    rows = list(rows)
    policy = policy or SplitPolicy()
    dataset_policies = dataset_policies or {}
    taxonomy = _resolved_aliases(aliases)

    def taxa(values):
        normalized = {_normalize_taxon(value) for value in values}
        return {taxonomy.get(value, value) for value in normalized}

    val_unknown = taxa(validation_unknown)
    test_unknown = taxa(final_unknown)
    declared = {"validation": val_unknown.copy(), "test": test_unknown.copy()}
    withheld = taxa(held_out) | val_unknown | test_unknown
    issues, indexed = [], {}
    groups, unknown_ids = defaultdict(list), defaultdict(set)

    def flag(code, message, ids=()):
        issues.append(ManifestIssue(code, message, tuple(sorted(set(ids)))))

    for row in rows:
        if row.id in indexed:
            flag("duplicate_observation_id", "Assign unique IDs across the evaluation manifest.", [row.id])
        indexed[row.id] = row
        unknown = taxa(row.unknown_labels)
        if row.split in ("validation", "test"):
            for value in unknown:
                unknown_ids[value].add(row.id)
        strict = dataset_policies.get(row.dataset, policy).strict_unknowns
        if row.split == "validation" and not strict:
            val_unknown.update(unknown)
        if row.split == "test" and not strict:
            test_unknown.update(unknown)
    withheld.update(val_unknown | test_unknown)
    for taxon in sorted(val_unknown & test_unknown):
        flag("unknown_species_overlap", f"Canonical taxon {taxon} occurs in validation and final unknown sets.",
             unknown_ids[taxon])

    for row in rows:
        rules = dataset_policies.get(row.dataset, policy)
        required = {"id", "dataset", "version", "source_id", "media_sha256", "modality", "license", "annotation_status"}
        required.update(rules.required_fields)
        if row.modality == "audio":
            required.add("recording_id")
        if row.modality == "image" and rules.require_burst_id:
            required.add("burst_id")
        if row.modality == "video":
            required.add("event_id")
        if rules.site_independence:
            required.add("site")
        if rules.deployment_independence:
            required.add("deployment")
        if rules.require_official_split:
            required.add("official_split")
        if row.augmented:
            required.add("parents")
        missing = sorted(name for name in required if not getattr(row, name)
                         or (isinstance(getattr(row, name), str) and not getattr(row, name).strip()))
        if missing:
            flag("missing_provenance", f"Supply required provenance fields {', '.join(missing)}.", [row.id])
        if row.split not in SPLITS:
            flag("invalid_split", f"Use one of the supported split names for {row.split!r}.", [row.id])
        if row.modality not in {"audio", "image", "video"}:
            flag("invalid_modality", "Specify audio, image or video modality.", [row.id])
        if row.media_sha256 and not re.fullmatch("[0-9a-fA-F]{64}", row.media_sha256):
            flag("invalid_media_hash", "Provide a 64-digit SHA-256 of the actual media bytes.", [row.id])
        if rules.require_official_split and row.official_split and row.official_split != row.split:
            flag("official_split_mismatch", f"Restore the official assignment {row.official_split}.", [row.id])
        for field in ("source_id", "recording_id", "burst_id", "event_id", "annotation_group", "duplicate_group"):
            value = getattr(row, field)
            if value:
                groups[field, row.dataset, value].append(row)
        if row.media_sha256:
            groups["media_sha256", "", row.media_sha256.lower()].append(row)
        if rules.site_independence and row.site:
            groups["site", row.dataset, row.site].append(row)
        if rules.deployment_independence and row.deployment:
            groups["deployment", row.dataset, row.deployment].append(row)

        labels, unknown = taxa(row.labels), taxa(row.unknown_labels)
        if {"", "????"} & (labels | unknown):
            flag("unmapped_taxon", "Keep unresolved annotations out of canonical species fields.", [row.id])
        if not unknown <= labels or (unknown and row.split not in ("validation", "test")):
            flag("invalid_unknown_labels", "Declare unknown taxa as reviewed labels in validation or test.", [row.id])
        if rules.strict_unknowns:
            expected = labels & declared.get(row.split, set())
            if unknown != expected:
                flag("invalid_unknown_assignment", "Declare exactly the canonical unknown taxa reserved for this split.", [row.id])
            if row.split == "validation" and (labels | unknown) & test_unknown:
                flag("final_unknown_in_validation", "Keep every final unknown taxon out of validation.", [row.id])
            if row.split == "test" and (labels | unknown) & val_unknown:
                flag("validation_unknown_in_test", "Keep validation unknown taxa out of final evaluation.", [row.id])
        overlap = sorted((labels | unknown) & withheld)
        if overlap and row.split == "train":
            flag("held_out_training_taxon", f"Remove supervised training observations containing {', '.join(overlap)}.", [row.id])
        if overlap and row.split == "reference" and (row.reference_verified or rules.strict_unknowns):
            flag("held_out_reference_taxon", f"Remove verified reference observations containing {', '.join(overlap)}.", [row.id])
        for parent in row.parents:
            if parent not in indexed:
                flag("missing_parent", f"Add or resolve the parent observation {parent}.", [row.id])
            elif indexed[parent].split != row.split:
                flag("parent_split", "Keep the derived observation with all parent assets in a single split.", [row.id, parent])

    for (field, _, value), group in sorted(groups.items()):
        splits = sorted({r.split for r in group})
        if len(splits) > 1:
            flag(f"shared_{field}", f"Group {field}={value} crosses {', '.join(splits)}. Assign one split or quarantine it.",
                 (r.id for r in group))
    try:
        TopologicalSorter({row.id: row.parents for row in rows}).prepare()
    except CycleError as error:
        flag("parent_cycle", "Correct cyclic parent lineage.", error.args[1])

    for fit in fits:
        allowed = FIT_SPLITS.get(fit.purpose)
        if allowed is None or not fit.observation_ids:
            flag("invalid_fit", "Record a supported fit purpose and the observation IDs used.")
            continue
        for id in sorted(set(fit.observation_ids)):
            if id not in indexed:
                flag("unknown_fit_observation", f"Add the observation used for {fit.purpose} to the manifest.", [id])
            elif indexed[id].split != allowed:
                flag("fit_split", f"Fit {fit.purpose} using only {allowed} observations.", [id])
            else:
                row = indexed[id]
                if fit.purpose == "reference" and not row.reference_verified:
                    flag("unverified_reference_fit", "Build references from verified reference observations.", [id])
                if dataset_policies.get(row.dataset, policy).strict_unknowns:
                    forbidden = test_unknown if allowed == "validation" else withheld
                    if taxa(row.labels + row.unknown_labels) & forbidden:
                        flag("fit_taxon", f"Exclude reserved taxa from {fit.purpose} inputs.", [id])
    return sorted(issues, key=lambda i: (i.code, i.observation_ids, i.message))
