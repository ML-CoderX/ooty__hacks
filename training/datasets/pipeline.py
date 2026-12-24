"""Notebook entry points for auditing, splitting, validation and export."""

from collections import Counter
from dataclasses import asdict
import csv
import json
from pathlib import Path
import shutil
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .acquisition import file_hash
from .manifests import (json_line, read_manifest, taxonomy_aliases, validate_prepared, write_manifest,
                        write_role_csvs)
from .metadata import ESC, WESTERN, SOURCES, git_blob_hash, pilot_metadata, parse_esc
from .quality import atomic_json, audit_media, event_issues
from .smoke import run_smoke
from .splitting import CLOSED_MINIMUM, FOLD_ROLES, OPEN_MINIMUM, POLICIES, prepare_splits


def run_pilot(metadata_dir, fieldpack=None):
    data = pilot_metadata(metadata_dir, fieldpack)
    attribution = (Path(fieldpack) / "ESC-license.txt" if fieldpack else
                   Path(metadata_dir) / "esc50_attribution.txt")
    if git_blob_hash(attribution) != SOURCES["esc"]["license_blob"]:
        raise ValueError("ESC-50 attribution does not match the pinned publisher LICENSE.")
    run_smoke()
    split = prepare_splits(data)
    result = {"data": data, "split": split, "media": {}, "releases": {}, "attribution": attribution}
    result["validation"] = validate(result)
    if result["validation"]["issues"]:
        raise ValueError(f"Pilot split policy violations: {result['validation']['issues'][:3]}")
    return result


def audit_releases(pilot, releases, checkpoint_dir, *, progress=None):
    if set(releases) != {WESTERN, ESC}:
        raise ValueError("Both verified release archives are required.")
    esc_root = next(releases[ESC]["media_dir"].iterdir())
    archive_esc = parse_esc(esc_root / "meta" / "esc50.csv")
    if archive_esc != pilot["data"]["esc"]:
        raise ValueError("Pinned ESC-50 archive metadata differs from the pilot metadata.")
    result = {}
    for source, dataset in (("western", WESTERN), ("esc", ESC)):
        info = releases[dataset]
        result[dataset] = audit_media(pilot["data"][source], info["media_dir"], info["media_root"],
                                      Path(checkpoint_dir) / f"{dataset}.json",
                                      archive_members=info["archive_members"], progress=progress)
    return result


def prepare_full(pilot, audited, releases):
    if set(audited) != {WESTERN, ESC} or set(releases) != set(audited):
        raise ValueError("Finish both media audits before generating verified manifests.")
    data = pilot["data"]
    return {"data": data, "media": audited, "releases": releases,
            "split": prepare_splits(data, audited)}


def validate(result, split=None):
    split = result["split"] if split is None else split
    return validate_prepared(split, provisional=split["provisional"],
                             aliases=taxonomy_aliases(result["data"]["western"].taxonomy))


def policy_report(result):
    split = result["split"]
    return {
        "version": SOURCES["version"], "manifest_contract": "manifest-v1", "evaluation_protocol": "evaluation-v1",
        "provisional": split["provisional"], "seed": split["seed"],
        "western_target_fractions": {"train": .7, "validation": .15, "test": .15},
        "grouping": "Union native recording/source, site, exact annotation sequence, exact media and decoded PCM hashes.",
        "western_search": "256 seeded group permutations. Prefer support up to 20 taxa, then approximate recording ratios.",
        "esc_original_fold_mapping": FOLD_ROLES,
        "esc_experiment": "Group Freesound sources across all folds. Quarantine complete groups across experimental roles.",
        "closed_support_per_species_minimum_groups": CLOSED_MINIMUM,
        "esc_minimum_admitted_categories": SOURCES["esc"]["minimum_admitted_categories"],
        "esc_minimum_groups_per_category_per_role": 2,
        "open_support_minimum": OPEN_MINIMUM,
        "unknown_policy": "Propose validation-only and test-only observed taxa. Reserve complete validation components outside closed fitting.",
        "fitting": {"preprocessing": "train", "supervised_training": "train", "calibration": "validation",
                    "threshold": "validation", "reference": "verified reference"},
        "preprocessing": SOURCES["preprocessing"], "validator_policies": {k: asdict(v) for k, v in POLICIES.items()},
        "fieldpack_exclusions": result["data"]["exclusions"],
        "reference_policy": "No independently reviewed reference candidates admitted.",
    }


def quality_report(result):
    info = {"provisional": result["split"]["provisional"], "datasets": {},
            "publisher_archive_integrity_pass": all(result["releases"].get(dataset, {}).get("publisher_verified")
                                                   is True for dataset in (WESTERN, ESC))}
    if result["media"]:
        import soundfile as sf

        info["decoder"] = {"soundfile": sf.__version__, "libsndfile": sf.__libsndfile_version__}
    by_id = {row.manifest.id: row.manifest for row in result["split"]["closed"]}
    all_mismatches_quarantined = True
    for dataset, inventory in sorted(result["media"].items()):
        mismatches = {}
        hours = sum(record.get("duration", 0) for record in inventory.values() if "decode_error" not in record["issues"]) / 3600
        for name, record in inventory.items():
            issues = set(record["issues"]) - {"outside_publisher_duration_range"}
            if issues:
                row = by_id.get(f"{dataset}/{name}")
                quarantined = row is not None and row.split == "quarantine"
                mismatches[name] = {"issues": sorted(issues), "quarantined": quarantined}
                all_mismatches_quarantined &= quarantined
        info["datasets"][dataset] = {
            "files_scanned": sum("sha256" in r for r in inventory.values()), "observed_hours": round(hours, 6),
            "sample_rates": dict(Counter(str(r["sample_rate"]) for r in inventory.values() if "sample_rate" in r)),
            "channel_counts": dict(Counter(str(r["channels"]) for r in inventory.values() if "channels" in r)),
            "encoding_counts": dict(Counter(f"{r['format']}/{r['subtype']}" for r in inventory.values() if "format" in r)),
            "media_issues": dict(Counter(flag for r in inventory.values() for flag in r["issues"])),
            "mismatches": mismatches,
        }
    info["audit_pass"] = (not info["provisional"] and info["publisher_archive_integrity_pass"]
                           and set(info["datasets"]) == {WESTERN, ESC}
                           and all_mismatches_quarantined
                           and not any("archive_member_mismatch" in item["issues"]
                                       for group in result["media"].values() for item in group.values())
                           and info["datasets"][WESTERN]["observed_hours"] >= SOURCES["western"]["minimum_hours"])
    return info


def annotation_quality(result, *, intervals_path=None):
    metadata = result["data"]["western"]
    records = result["media"].get(WESTERN, {})
    adjusted = []
    for name, recording in sorted(metadata.recordings.items()):
        for event in recording.events:
            flags = event_issues(event, records.get(name, {}))
            added = sorted(set(flags) - set(event.flags))
            if added:
                adjusted.append({"recording": name, "csv_line": event.line, "raw": event.raw, "issues": added})
    if intervals_path is not None:
        closed = {p.manifest.id: p.manifest for p in result["split"]["closed"]}
        open_rows = {p.manifest.id: p.manifest for p in result["split"]["open"]}
        with intervals_path.open("w", encoding="utf-8", newline="\n") as out:
            for name, recording in sorted(metadata.recordings.items()):
                id = f"{WESTERN}/{name}"
                row = closed[id]
                if row.split == "quarantine" and open_rows[id].split == "quarantine":
                    continue
                for event in recording.events:
                    if not event_issues(event, records.get(name, {})):
                        out.write(json_line({
                            "id": id, "csv_line": event.line, "label": event.label, "start_seconds": event.start,
                            "end_seconds": event.end, "low_hz": event.low, "high_hz": event.high,
                            "closed_role": row.split, "open_role": open_rows[id].split,
                            "provisional": result["split"]["provisional"],
                        }) + "\n")
    return {"western": metadata.audit, "western_actual_media_interval_flags": adjusted,
            "esc": result["data"]["esc"].audit}


def summarize(result, quality, leakage):
    split = result["split"]
    roles = {dataset: dict(Counter(r.manifest.split for r in split["closed"] if r.manifest.dataset == dataset))
             for dataset in (WESTERN, ESC)}
    esc_support = [row for row in split["support"] if row["dataset"] == ESC]
    esc_admitted = sorted(row["taxon"] for row in esc_support
                          if all(row[role + "_groups"] >= 2 for role in ("train", "validation", "test")))
    esc_covered = len(esc_admitted)
    support = {row["taxon"]: row for row in split["open_support"] if row["dataset"] == WESTERN}
    unknown_counts = {role: {label: support.get(label, {}).get(role + "_groups", 0) for label in labels}
                      for role, labels in split["unknown"].items()}
    open_support_ok = all(sum(n >= OPEN_MINIMUM["groups_per_taxon"] for n in counts.values()) >= OPEN_MINIMUM["taxa_per_role"]
                          for counts in unknown_counts.values())
    master_pass = bool(quality["audit_pass"] and leakage["passed"])
    ready = master_pass and len(split["shortlist"]) >= 10 and esc_covered >= SOURCES["esc"]["minimum_admitted_categories"]
    return {
        "version": SOURCES["version"], "provisional": split["provisional"], "pilot_pass": True,
        "full_data_audit_pass": quality["audit_pass"], "manifest_validation_pass": leakage["passed"],
        "ready_for_session04": ready, "open_set_ready": ready and open_support_ok,
        "open_set_support_feasible": open_support_ok,
        "open_set_scope": "Downstream species exclusion only. Encoder pretraining and confirmed unknown labels require separate evidence.",
        "roles_by_dataset": roles, "pilot_species": split["shortlist"], "unknown_groups_by_taxon": unknown_counts,
        "esc_categories_with_independent_support": esc_covered, "references_admitted": 0,
        "esc_admitted_categories": esc_admitted,
        "esc_categories_below_support": sorted(set(result["data"]["esc"].taxonomy) - set(esc_admitted)),
    }


def summary_text(summary):
    progress = ["# Shola Signal Session 03", "", "PILOT PASS"]
    for label, field in (("FULL DATA AUDIT", "full_data_audit_pass"), ("MANIFEST VALIDATION", "manifest_validation_pass")):
        status = "PASS" if summary[field] else ("PENDING" if summary["provisional"] else "FAIL")
        progress.append(f"- {label} {status}")
    progress.append("- READY FOR SESSION 04 (closed-set)" if summary["ready_for_session04"] else
                    "- Session 04 closed-set readiness pending" if summary["provisional"] else "- Session 04 closed-set readiness blocked")
    progress.append("- Open-set dataset support ready for review" if summary["open_set_ready"] else
                    "- Open-set readiness pending. See independent group counts in unknown_species.json.")
    progress.extend(["", "Provisional manifests have empty media hashes and paths until actual media are audited.",
                     "The source archives can be reacquired from dataset_inventory.json after a runtime reset.",
                     "Use the saved manifests and hashes to reopen matching media. Session 04 starts only after review.",
                     "", "## Closed-set role counts", ""])
    for dataset, counts in sorted(summary["roles_by_dataset"].items()):
        progress.append(f"- {dataset} " + ", ".join(f"{role} {n}" for role, n in sorted(counts.items())))
    progress.append(f"- {len(summary['pilot_species'])} proposed Western Ghats taxa and "
                    f"{summary['esc_categories_with_independent_support']} ESC categories meet support minima.")
    progress.extend(["", "Site codes are grouping proxies. The publisher did not supply site-to-deployment mappings.",
                     "Unannotated pairs have no negative truth. No trained models, scores or embeddings were generated."])
    return "\n".join(progress) + "\n"


def write_zip(path, files):
    """Emit stable ZIP bytes for stable inputs on the same runtime."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stage = path.with_name(path.name + ".tmp")
    with ZipFile(stage, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, payload in sorted(files.items()):
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, payload, compress_type=ZIP_DEFLATED, compresslevel=9)
    stage.replace(path)
    return path


def save_results(result, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    split = result["split"]
    files = set()

    def report(name, value):
        atomic_json(output / name, value)
        files.add(name)

    reloaded = {}
    for track, datasets in (("closed", (WESTERN, ESC)), ("open", (None,))):
        by_track = []
        for dataset in datasets:
            name = f"{dataset}_manifest.jsonl" if dataset else "open_set_manifest.jsonl"
            rows = [r for r in split[track] if dataset is None or r.manifest.dataset == dataset]
            write_manifest(output / name, rows)
            by_track.extend(read_manifest(output / name))
            files.add(name)
        reloaded[track] = by_track
        if sorted(by_track, key=lambda r: r.manifest.id) != split[track]:
            raise ValueError(f"Manifest changed during the {track} round trip.")
    write_role_csvs(output, split["closed"])
    files.update(f"{role}_manifest.csv" for role in ("train", "validation", "test", "development", "quarantine", "reference"))
    manifest_hashes = {name: file_hash(output / name) for name in sorted(files)}
    leakage = validate(result, split | reloaded)
    quality = quality_report(result)
    summary = summarize(result, quality, leakage)
    report("manifest_hashes.json", manifest_hashes)
    report("split_policy.json", policy_report(result))
    reports_omitted = {"archive", "media_dir", "media_root", "archive_members"}
    release = {name: {k: v for k, v in data.items() if k not in reports_omitted}
               for name, data in result["releases"].items()}
    report("dataset_inventory.json", {"sources": SOURCES, "release_archives": release,
                                     "publisher_metadata_verified": True,
                                     "provisional": split["provisional"], "media": result["media"]})
    license_file = (next(result["releases"][ESC]["media_dir"].iterdir()) / "LICENSE" if result["releases"]
                    else result.get("attribution"))
    if license_file is not None:
        shutil.copyfile(license_file, output / "esc50_attribution.txt")
        files.add("esc50_attribution.txt")
    report("species_mapping.json", {"western": result["data"]["western"].taxonomy, "esc": result["data"]["esc"].taxonomy})
    report("pilot_species.json", {"provisional": split["provisional"], "codes": split["shortlist"]})
    report("unknown_species.json", {"provisional": split["provisional"], "taxa": split["unknown"],
                                   "group_support": summary["unknown_groups_by_taxon"],
                                   "ready": summary["open_set_ready"]})
    report("annotation_audit.json", annotation_quality(result, intervals_path=output / "positive_intervals.jsonl"))
    files.add("positive_intervals.jsonl")
    report("duplicate_report.json", {"relationships": split["relationships"]})
    report("leakage_report.json", leakage)
    report("data_quality_report.json", quality)
    support_fields = ["dataset", "taxon", "recordings", "sites", "annotations", "positive_seconds_sum_of_boxes"] + [
        f"{role}_{unit}" for role in ("train", "validation", "test", "development", "quarantine") for unit in ("recordings", "groups")
    ]
    with (output / "species_support.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, support_fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(split["support"])
    files.add("species_support.csv")
    report("session03_summary.json", summary)
    (output / "session03_summary.md").write_text(summary_text(summary), encoding="utf-8", newline="\n")
    files.add("session03_summary.md")
    archive = write_zip(output / "shola_session03_results.zip", {name: (output / name).read_bytes() for name in files})
    return {"summary": summary, "archive": archive, "output": output, "files": sorted(files)}


def save_to_drive(exported, project):
    project = Path(project)
    if project.name != "SholaSignal" or project.parent.name != "MyDrive":
        raise ValueError("Select only the isolated MyDrive/SholaSignal folder.")
    tag = ("pilot-" if exported["summary"]["provisional"] else "full-") + file_hash(exported["archive"])[:16]
    paths = {}
    for name in exported["files"] + [exported["archive"].name]:
        category = ("manifests" if "manifest" in name or name == "positive_intervals.jsonl" else "metadata"
                    if name in {"dataset_inventory.json", "esc50_attribution.txt", "species_mapping.json", "split_policy.json"}
                    else "artifacts" if name.endswith(".zip") else "reports")
        target = project / category / tag / name
        target.parent.mkdir(parents=True, exist_ok=True)
        stage = target.with_name(target.name + ".tmp")
        shutil.copyfile(exported["output"] / name, stage)
        stage.replace(target)
        paths[category] = target.parent
    return paths

