"""Serialize split manifests and enforce the Session 02 contract on reloaded rows."""

import csv
from dataclasses import asdict
import json
from pathlib import Path, PurePosixPath, PureWindowsPath

from training.evaluation.splits import ManifestRow, validate_manifest

from .metadata import WESTERN
from .splitting import POLICIES, PreparedRow

ROLE_NAMES = ("train", "validation", "test", "reference", "development", "quarantine")


def json_line(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def write_manifest(path, rows):
    with Path(path).open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            value = asdict(row.manifest)
            value.update(filename=row.filename, media_path=row.media_path, media_verified=row.media_verified,
                         independence_group=row.independence_group, native_metadata=row.native_metadata)
            stream.write(json_line(value) + "\n")


def read_manifest(path):
    result = []
    with Path(path).open(encoding="utf-8") as stream:
        for line in stream:
            raw = json.loads(line)
            extras = {name: raw.pop(name) for name in
                      ("filename", "media_path", "media_verified", "independence_group", "native_metadata")}
            for key in ("parents", "labels", "unknown_labels"):
                raw[key] = tuple(raw[key])
            result.append(PreparedRow(ManifestRow(**raw), **extras))
    return result


def taxonomy_aliases(taxonomy):
    lookup = {}
    for code, names in sorted(taxonomy.items()):
        for key in ("scientific_name", "common_name"):
            if names.get(key):
                alias = names[key].strip().casefold()
                lookup.setdefault(alias, set()).add(code)
    return {key: next(iter(codes)) for key, codes in lookup.items() if len(codes) == 1 and key not in taxonomy}


def portable_media(path):
    return (isinstance(path, str) and bool(path) and "\\" not in path and
            not PurePosixPath(path).is_absolute() and not PureWindowsPath(path).drive and
            all(part not in {"", ".", ".."} for part in path.split("/")))


def validate_prepared(prepared, *, provisional, aliases=None):
    issues = []

    def flag(track, code, ids, message):
        issues.append({"track": track, "code": code, "observation_ids": list(ids), "message": message})

    for track in ("closed", "open"):
        rows = prepared[track]
        by_id = {r.manifest.id: r for r in rows}
        for p in rows:
            row = p.manifest
            if p.media_path is not None and not portable_media(p.media_path):
                flag(track, "nonportable_media_path", [row.id], "Media paths must be portable and relative.")
            if not provisional and row.split != "quarantine" and (not p.media_verified or not p.media_path):
                flag(track, "unverified_media", [row.id], "Use only actual audited and verified media.")
            if row.split == "quarantine" and not row.exclusion_reason:
                flag(track, "missing_exclusion_reason", [row.id], "Document every quarantined row.")
        for issue in validate_manifest(
            [p.manifest for p in rows], dataset_policies=POLICIES, aliases=aliases,
            held_out=prepared["unknown"]["validation"] + prepared["unknown"]["test"] if track == "closed" else (),
            validation_unknown=prepared["unknown"]["validation"] if track == "open" else (),
            final_unknown=prepared["unknown"]["test"] if track == "open" else (),
        ):
            if issue.code == "missing_provenance" and len(issue.observation_ids) == 1:
                p = by_id[issue.observation_ids[0]]
                if provisional and issue.message == "Supply required provenance fields media_sha256.":
                    continue
                if p.manifest.split == "quarantine" and p.manifest.exclusion_reason:
                    continue  # The quarantine ledger preserves missing inputs without synthetic hashes.
            flag(track, issue.code, issue.observation_ids, issue.message)
    reserved = set(prepared["unknown"]["validation"] + prepared["unknown"]["test"])
    for row in prepared["closed"]:
        if (row.manifest.dataset == WESTERN and row.manifest.split in {"train", "validation", "reference"}
                and set(row.manifest.labels) & reserved):
            flag("closed", "reserved_taxon_in_closed_fit", [row.manifest.id], "Protect open-set candidates from closed-set fitting.")
    return {"passed": not provisional and not issues, "provisional": provisional,
            "policy_checks_passed": not issues, "issues": issues}


def write_role_csvs(directory, rows):
    columns = ["id", "split", "dataset", "version", "filename", "media_path", "media_sha256", "recording_id",
               "site", "source_id", "official_split", "labels", "media_verified", "independence_group", "exclusion_reason"]
    for role in ROLE_NAMES:
        with (Path(directory) / f"{role}_manifest.csv").open("w", encoding="utf-8", newline="") as out:
            writer = csv.DictWriter(out, columns, lineterminator="\n", extrasaction="ignore")
            writer.writeheader()
            for p in rows:
                row = p.manifest
                if row.split == role:
                    writer.writerow(asdict(row) | {"filename": p.filename, "media_path": p.media_path,
                                                   "media_verified": p.media_verified,
                                                   "independence_group": p.independence_group, "labels": json_line(row.labels)})

