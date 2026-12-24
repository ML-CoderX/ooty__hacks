"""Read audited recordings and explicit positive evidence from the frozen release."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
from zipfile import ZipFile

from training.datasets.acquisition import file_hash
from training.datasets.manifests import read_manifest, taxonomy_aliases, validate_prepared

from .audio import WINDOW, window_count

SESSION03_SHA = "3cf0f84f3bf979f215b601ef4dc4f49aa34d10af9bdc32555c26f268f347db3a"
DATASETS = {"western_ghats": "western", "esc50": "esc"}
NORMAL_SPLITS = ("train", "validation")
EXTRA_SPLITS = ("development", "test")


@dataclass(frozen=True)
class Recording:
    id: str
    dataset: str
    split: str
    parent: str
    group: str
    site: str | None
    source: str
    path: str
    sha256: str
    frames: int
    rate: int
    channels: int
    flags: tuple = ()
    clip_label: str | None = None
    official_split: str | None = None


def window_truth(classes, intervals, start, end):
    positive = {label for a, b, label in intervals if min(b, end) > max(a, start)}
    truth = [code in positive for code in classes]
    return truth, truth.copy()


class FrozenInputs:
    def __init__(self, archive, scratch, manifest_dirs=()):
        if file_hash(archive) != SESSION03_SHA:
            raise ValueError("Frozen full Session 03 ZIP SHA-256 mismatch; provisional inputs are ineligible")
        scratch = Path(scratch)
        scratch.mkdir(parents=True, exist_ok=True)
        with ZipFile(archive) as bundle:
            def read(name):
                return json.loads(bundle.read(name))

            self.summary = read("session03_summary.json")
            policy = read("split_policy.json")
            inventory = read("dataset_inventory.json")
            quality = read("data_quality_report.json")
            shortlist = read("pilot_species.json")
            self.unknown = read("unknown_species.json")
            inputs = (self.summary, policy, inventory, quality, shortlist, self.unknown)
            if (any(record.get("provisional") is not False for record in inputs)
                    or not all(self.summary.get(k) is True for k in
                               ("full_data_audit_pass", "manifest_validation_pass", "ready_for_session04"))
                    or read("leakage_report.json")["passed"] is not True):
                raise ValueError("Session 03 full-media readiness or split validation is missing")

            self.manifest_hashes = read("manifest_hashes.json")
            for name, expected in self.manifest_hashes.items():
                if hashlib.sha256(bundle.read(name)).hexdigest() != expected:
                    raise ValueError(f"Manifest SHA-256 mismatch: {name}")
            def load_rows(name):
                for directory in manifest_dirs:
                    path = Path(directory) / name
                    if path.is_file() and file_hash(path) == self.manifest_hashes[name]:
                        return read_manifest(path)
                path = scratch / name
                path.write_bytes(bundle.read(name))
                return read_manifest(path)

            closed = [row for dataset in DATASETS for row in load_rows(f"{dataset}_manifest.jsonl")]
            opened = load_rows("open_set_manifest.jsonl")
            self.taxonomy = read("species_mapping.json")
            prepared = {"closed": closed, "open": opened, "unknown": self.unknown["taxa"]}
            verified = validate_prepared(prepared, provisional=False, aliases=taxonomy_aliases(self.taxonomy["western"]))
            if not verified["passed"]:
                raise ValueError(f"Frozen split policy failed: {verified['issues'][:3]}")
            self.class_codes = {"western_ghats": shortlist["codes"],
                                "esc50": self.summary["esc_admitted_categories"]}
            if any(len(codes) != len(set(codes)) or not set(codes) <= self.taxonomy[DATASETS[dataset]].keys()
                   for dataset, codes in self.class_codes.items()):
                raise ValueError("Shortlisted classes disagree with the Session 03 taxonomy")
            self.evidence_hashes = {name: hashlib.sha256(bundle.read(name)).hexdigest() for name in
                                    ("positive_intervals.jsonl", "species_mapping.json", "unknown_species.json",
                                     "dataset_inventory.json", "split_policy.json", "annotation_audit.json")}

            audit = read("annotation_audit.json")
            self.annotation_flags = defaultdict(set)
            for item in audit["western"]["flagged_rows"]:
                self.annotation_flags[item["file"]].update(item["flags"])
            for item in audit["western_actual_media_interval_flags"]:
                self.annotation_flags[item["recording"]].update(item["issues"])

            self.by_split = defaultdict(list)
            by_id = {row.manifest.id: row for row in closed}
            if len(by_id) != len(closed):
                raise ValueError("Duplicate recording observation IDs")
            reported = {dataset: Counter() for dataset in DATASETS}
            for p in closed:
                row = p.manifest
                reported[row.dataset][row.split] += 1
                if row.split not in NORMAL_SPLITS + EXTRA_SPLITS:
                    continue
                media = inventory["media"][row.dataset][p.filename]
                if (not all((row.recording_id, row.source_id, p.independence_group, p.media_verified))
                        or (row.media_sha256, p.media_path) != (media["sha256"], media["path"])
                        or min(media["frames"], media["sample_rate"], media["channels"]) <= 0
                        or (row.dataset == "western_ghats" and not row.site)
                        or (row.dataset == "esc50" and policy["esc_original_fold_mapping"][
                            str(p.native_metadata["fold"])] != row.split)):
                    raise ValueError(f"Unverified recording or split assignment: {row.id}")
                clip_label = row.labels[0] if row.dataset == "esc50" and row.split != "test" else None
                if clip_label and clip_label not in self.taxonomy["esc"]:
                    raise ValueError(f"Unknown clip category: {row.id}")
                flags = set(media["issues"])
                if row.split != "test" and self.annotation_flags.get(p.filename):
                    flags.add("source_annotation_flags")
                self.by_split[row.split].append(Recording(
                    row.id, row.dataset, row.split, f"{row.dataset}/{row.recording_id}", p.independence_group,
                    row.site, row.source_id, p.media_path, row.media_sha256, media["frames"],
                    media["sample_rate"], media["channels"], tuple(sorted(flags)), clip_label, row.official_split,
                ))
            if reported != self.summary["roles_by_dataset"]:
                raise ValueError("Session 03 split counts disagree with the manifest")
            self.intervals = defaultdict(list)
            with bundle.open("positive_intervals.jsonl") as stream:
                for line in stream:
                    item = json.loads(line)
                    parent = by_id[item["id"]].manifest
                    start, end, label = item["start_seconds"], item["end_seconds"], item["label"]
                    if (item["provisional"] is not False or parent.dataset != "western_ghats"
                            or item["closed_role"] != parent.split
                            or not (0 <= start < end and math.isfinite(end))
                            or label not in self.taxonomy["western"]):
                        raise ValueError(f"Invalid positive interval: {parent.id}")
                    if parent.split in (*NORMAL_SPLITS, "development"):
                        self.intervals[parent.id].append((start, end, label))

    def recordings(self, split):
        if split not in NORMAL_SPLITS + EXTRA_SPLITS:
            raise ValueError(f"Ineligible extraction split: {split}")
        return sorted(self.by_split[split], key=lambda row: (row.dataset, row.id))

    def counts(self, split, hop=WINDOW):
        counts = Counter()
        for row in self.recordings(split):
            counts[row.dataset] += window_count(row.frames, row.rate, hop)
        return dict(counts)


def media_file(root, recording):
    root = Path(root).resolve()
    candidate = root / recording.path
    if candidate.is_file():
        if not candidate.resolve().is_relative_to(root) or file_hash(candidate) != recording.sha256:
            raise ValueError(f"Media fingerprint mismatch: {recording.id}")
        return candidate
    # Publisher-generated ESC ZIP wrapper hashes can change on a fresh acquisition.
    dataset, _, remainder = recording.path.split("/", 2)
    matches = [path for path in (root / dataset).glob(f"*/{remainder}") if path.is_file()
               and path.resolve().is_relative_to(root) and file_hash(path) == recording.sha256]
    if len(matches) == 1:
        return matches[0]
    raise FileNotFoundError(f"Missing verified media (or multiple alternate copies): {recording.id}")
