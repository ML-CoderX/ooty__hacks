"""Parse pinned metadata while retaining unresolved events and provenance."""

from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import re

from .acquisition import verify_file, file_hash

SOURCES = json.loads(Path(__file__).with_name("sources.json").read_text(encoding="utf-8"))
WESTERN = "western_ghats"
ESC = "esc50"
WGH_NAME = re.compile(r"WGH_(\d{4})_(\d{3})_(\d{8})_(\d{6})\.flac")
ESC_NAME = re.compile(r"([1-5])-(\d+)-([A-Z])-(\d+)\.wav")
ANNOTATION_COLUMNS = (
    "Filename", "Start Time (s)", "End Time (s)", "Low Freq (Hz)", "High Freq (Hz)", "Species eBird Code",
)
SPECIES_COLUMNS = ("Species eBird Code", "Scientific Name", "Common Name")
ESC_COLUMNS = ("filename", "fold", "target", "category", "esc10", "src_file", "take")
IST = timezone(timedelta(hours=5, minutes=30))


@dataclass(frozen=True)
class Event:
    line: int
    start: float | None
    end: float | None
    low: float | None
    high: float | None
    label: str
    raw: tuple[str, ...]
    flags: tuple[str, ...]

    @property
    def usable(self):
        return not self.flags


@dataclass
class Recording:
    filename: str
    recording_id: str
    source_id: str
    labels: tuple[str, ...]
    site: str | None = None
    capture_time: str | None = None
    annotation_group: str | None = None
    events: list[Event] = field(default_factory=list)
    issues: tuple[str, ...] = ()
    official: dict = field(default_factory=dict)


@dataclass
class Metadata:
    dataset: str
    recordings: dict[str, Recording]
    taxonomy: dict
    audit: dict


def read_csv(path, columns):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        header = reader.fieldnames or []
        missing = set(columns) - set(header)
        if missing or len(set(header)) != len(header):
            raise ValueError(f"{path.name}: missing columns {sorted(missing)} or duplicate column names.")
        for row in reader:
            if None in row or any(row[key] is None for key in columns):
                raise ValueError(f"{path.name}:{reader.line_num}: malformed CSV row.")
            yield reader.line_num, tuple(row[key].strip() for key in columns)


def western_identity(filename):
    match = WGH_NAME.fullmatch(filename)
    if not match:
        return filename, None, None
    recording, site, day, clock = match.groups()
    try:
        time = datetime.strptime(day + clock, "%Y%m%d%H%M%S").replace(tzinfo=IST)
    except ValueError:
        return recording, site, None
    return recording, site, time.isoformat()


def finite_number(value):
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def parse_western(annotation, species, partial_index=None):
    taxonomy = {}
    scientific = set()
    for line, (code, latin, common) in read_csv(species, SPECIES_COLUMNS):
        code = code.casefold()
        if not re.fullmatch(r"[a-z0-9]+", code) or not latin or not common or code in taxonomy or latin.casefold() in scientific:
            raise ValueError(f"{species.name}:{line}: empty, unresolved or duplicate species mapping.")
        taxonomy[code] = {"scientific_name": latin, "common_name": common}
        scientific.add(latin.casefold())

    raw_groups = defaultdict(list)
    for line, (name, *fields) in read_csv(annotation, ANNOTATION_COLUMNS):
        if not name or "/" in name or "\\" in name:
            raise ValueError(f"{annotation.name}:{line}: expected a recording basename.")
        raw_groups[name].append((line, tuple(fields)))

    recordings, sequences = {}, defaultdict(list)
    same_id = defaultdict(list)
    audited, count = [], Counter()
    for name, rows in sorted(raw_groups.items()):
        recording_id, site, clock = western_identity(name)
        same_id[recording_id].append(name)
        seen, sequence, labels, events = set(), [], set(), []
        recording_issues = [] if clock else ["invalid_recording_filename_or_clock"]
        for line, raw in rows:
            start, end, low, high = map(finite_number, raw[:4])
            label = raw[-1].casefold()
            flags = []
            if start is None or end is None or not 0 <= start <= end:
                flags.append("invalid_interval")
            elif start == end:
                flags.append("zero_duration")
            if low is None or high is None or not 0 <= low < high:
                flags.append("invalid_frequency_range")
            elif high > 16000:
                flags.append("above_expected_nyquist")
            if label in taxonomy:
                labels.add(label)  # All mapped taxa remain visible to the leakage validator.
            else:
                flags.append("unmapped_rows")
            value = (start, end, low, high, label)
            key = json.dumps(value)
            sequence.append(key)
            if key in seen:
                flags.append("repeated_rows")
            seen.add(key)
            count.update(flags)
            if flags:
                audited.append({"file": name, "csv_line": line, "values": raw, "flags": flags})
            events.append(Event(line, start, end, low, high, label, raw, tuple(flags)))
        # An exact time/frequency/taxon multiset, independent of CSV sort order.
        sequence_key = hashlib.sha256("\n".join(sorted(sequence)).encode()).hexdigest()
        sequences[sequence_key].append(name)
        recordings[name] = Recording(name, recording_id, recording_id, tuple(sorted(labels)), site,
                                     clock, sequence_key, events, tuple(recording_issues))
    repeated = {k: sorted(v) for k, v in sequences.items() if len(v) > 1}
    repeated_ids = {k: sorted(v) for k, v in same_id.items() if len(v) > 1}
    overlap = {}
    for name, recording in recordings.items():
        active = []
        pairs = Counter()
        for event in sorted((e for e in recording.events if e.usable), key=lambda e: (e.start, e.end, e.label)):
            active = [prior for prior in active if prior.end > event.start]
            pairs.update("|".join(sorted((prior.label, event.label))) for prior in active if prior.label != event.label)
            active.append(event)
        if pairs:
            overlap[name] = dict(sorted(pairs.items()))
    index_names = None
    if partial_index is not None:
        index = json.loads(Path(partial_index).read_text(encoding="utf-8"))
        index_names = {item["f"] for item in index}
        if len(index_names) != len(index):
            raise ValueError("Duplicate filenames in the historical partial index.")
    frequencies = [f for r in recordings.values() for e in r.events for f in (e.low, e.high) if f is not None]
    return Metadata(WESTERN, recordings, taxonomy, {
        "recordings": len(recordings), "annotations": sum(map(len, raw_groups.values())), "species": len(taxonomy),
        "mapped_codes_observed": sorted({code for r in recordings.values() for code in r.labels}),
        "site_codes": len({r.site for r in recordings.values() if r.site}),
        "zero_duration": count["zero_duration"], "unmapped_rows": count["unmapped_rows"],
        "repeated_rows": count["repeated_rows"], "row_flag_counts": dict(count), "flagged_rows": audited,
        "repeated_sequences": repeated, "repeated_recording_ids": repeated_ids, "overlapping_species": overlap,
        "frequency_units": {"csv": "Hz", "description": "kHz", "interpreted_as": "Hz",
                            "rationale": "Explicit CSV headers and numeric scale relative to 32 kHz audio."},
        "frequency_range_hz": [min(frequencies), max(frequencies)] if frequencies else [],
        "indexed_files": len(index_names) if index_names is not None else None,
        "missing_from_partial_index": sorted(set(recordings) - index_names) if index_names is not None else None,
        "only_in_partial_index": sorted(index_names - set(recordings)) if index_names is not None else None,
        "clock_provenance": "Filename wall clock in IST, UTC+05:30, publisher description.",
        "deployment_provenance": "Publisher location note names Kodaikanal and Valparai with regional coordinates. No per-site device or deployment identifiers are provided. Site codes are grouping proxies.",
        "annotation_scope": "Observed positives; uncertain, ungeolocated and unannotated events are not negative truth.",
    })


def parse_esc(path):
    recordings, folds = {}, defaultdict(set)
    target_categories, category_targets = {}, {}
    for line, values in read_csv(path, ESC_COLUMNS):
        name, fold, target, category, esc10, source, take = values
        match = ESC_NAME.fullmatch(name)
        if (not match or match.groups() != (fold, source, take, target) or int(target) >= 50
                or not re.fullmatch(r"[a-z0-9_]+", category) or esc10 not in {"True", "False"} or name in recordings):
            raise ValueError(f"{path.name}:{line}: invalid or repeated ESC-50 identity.")
        if target_categories.setdefault(target, category) != category or category_targets.setdefault(category, target) != target:
            raise ValueError(f"{path.name}:{line}: conflicting ESC-50 category mapping.")
        folds[source].add(int(fold))
        detail = dict(zip(ESC_COLUMNS, values, strict=True))
        detail.update(fold=int(fold), target=int(target), esc10=esc10 == "True")
        recordings[name] = Recording(name, name, source, (f"esc:{category}",), official=detail)
    category_folds = Counter((r.official["category"], r.official["fold"]) for r in recordings.values())
    return Metadata(ESC, recordings, {f"esc:{c}": {"target": int(t), "category": c}
                                      for t, c in target_categories.items()}, {
        "recordings": len(recordings), "categories": len(target_categories),
        "fold_count": len({fold for _, fold in category_folds}),
        "fold_counts": dict(Counter(r.official["fold"] for r in recordings.values())),
        "category_fold_counts": {f"{category}|{fold}": count for (category, fold), count in sorted(category_folds.items())},
        "freesound_sources": len(folds),
        "esc10_count": sum(r.official["esc10"] for r in recordings.values()),
        "cross_fold_sources": {key: sorted(value) for key, value in sorted(folds.items()) if len(value) > 1},
    })


def git_blob_hash(path):
    path = Path(path)
    digest = hashlib.sha1(f"blob {path.stat().st_size}\0".encode())
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def fieldpack_exclusions(fieldpack):
    western_names = sorted({fields[0] for _, fields in read_csv(fieldpack / "annotation.csv", ANNOTATION_COLUMNS)})
    esc_rows = parse_esc(fieldpack / "noise.csv").recordings
    sites = sorted({western_identity(name)[1] for name in western_names})
    hashes = [file_hash(fieldpack / name) for name in western_names]
    hashes.extend(file_hash(fieldpack / "noise" / name) for name in esc_rows)
    return {"western_sites": sites, "western_filenames": western_names, "esc_filenames": sorted(esc_rows),
            "esc_sources": sorted({r.source_id for r in esc_rows.values()}), "media_sha256": sorted(set(hashes))}


def pilot_metadata(root, fieldpack=None):
    root = Path(root)
    for name in ("annotation.csv", "species.csv"):
        verify_file(root / name, *SOURCES["western"]["files"][name])
    if git_blob_hash(root / "esc.csv") != SOURCES["esc"]["metadata_blob"]:
        raise ValueError("ESC-50 metadata does not match the pinned publisher Git blob.")
    western = parse_western(root / "annotation.csv", root / "species.csv", root / "index.json")
    esc = parse_esc(root / "esc.csv")
    for loaded, source in ((western, "western"), (esc, "esc")):
        mismatches = {k: (expected, loaded.audit[k]) for k, expected in SOURCES[source]["expected"].items()
                      if loaded.audit[k] != expected}
        if mismatches:
            raise ValueError(f"{loaded.dataset} metadata inventory mismatch: {mismatches}")
    if set(esc.audit["fold_counts"].values()) != {400} or set(esc.audit["category_fold_counts"].values()) != {8}:
        raise ValueError("ESC-50 metadata has unexpected category/fold support.")
    exclusions = (fieldpack_exclusions(Path(fieldpack)) if fieldpack else
                  json.loads((root / "fieldpack_exclusions.json").read_text(encoding="utf-8")))
    return {"western": western, "esc": esc, "exclusions": exclusions}

