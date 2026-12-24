"""Read-only interpretation of the saved FieldPack and pairing-drill results."""

import csv
import json
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path, PureWindowsPath


FIELD_RUN = "fieldpack-v4"
DRILL_RUN = "pairing-drill"
MAX_CLOCK_GAP_SECONDS = 30
GROUPS = {
    "aves": "Birds",
    "mammalia": "Mammals",
    "insecta": "Insects",
    "amphibia": "Amphibians",
    "reptilia": "Reptiles",
    "actinopterygii": "Ray-finned fish",
    "arachnida": "Arachnids",
    "diplopoda": "Millipedes",
    "gastropoda": "Gastropods",
    "malacostraca": "Crustaceans",
    "anthropogenic": "Human-made sounds",
    "geophony": "Environmental sounds",
    "music": "Music",
}


def _key(value: str | None) -> str:
    normalized = unicodedata.normalize("NFKD", value or "").casefold()
    return "".join(char for char in normalized if char.isalnum())


@dataclass(frozen=True)
class _Label:
    identity: str
    taxon: str


@dataclass
class _Labels:
    names: dict[str, set[_Label]]
    codes: dict[str, set[_Label]]

    def resolve(self, prediction: dict) -> tuple[_Label | None, str]:
        named = self.names.get(_key(prediction.get("name")), set())
        coded = self.codes.get(_key(prediction.get("code")), set())
        matches = coded or named
        if coded and named:
            matches = coded & named
            if not matches:
                return None, "conflicting code and name"
        if len(matches) == 1:
            return next(iter(matches)), "code" if coded else "name"
        if matches:
            return None, "ambiguous label"
        return None, "unmatched label" if prediction else "missing label"


def _label(identity: str, group: str) -> _Label:
    return _Label(_key(identity), GROUPS.get(group.casefold(), "Unknown"))


def _labels(path: Path, kind: str) -> _Labels:
    names = defaultdict(set)
    codes = defaultdict(set)
    if kind == "audio":
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                identity = row.get("scientific_name") or row.get("birdnet_id") or row.get("common_name")
                if not identity:
                    continue
                label = _label(identity, row.get("taxon_group") or "")
                for value in (row.get("common_name"), row.get("common_name_en"), identity):
                    if value:
                        names[_key(value)].add(label)
                for value in (row.get("ebird_code"), row.get("birdnet_id")):
                    if value:
                        codes[_key(value)].add(label)
    else:
        with path.open(encoding="utf-8-sig") as handle:
            for line in handle:
                if not line.strip():
                    continue
                code, group, order, family, genus, species, name = line.strip().split(";", 6)
                scientific = " ".join(part for part in (genus, species) if part)
                identity = scientific or family or order or name or code
                label = _label(identity, group)
                for value in (name, scientific, family if not genus else "", order if not family else ""):
                    if value:
                        names[_key(value)].add(label)
                if code:
                    codes[_key(code)].add(label)
    return _Labels(names, codes)


def _archive_sources(root: Path, run: dict, cameras: dict) -> dict:
    sources = {}
    for key, source in (run.get("sources") or {}).items():
        parts = PureWindowsPath(source).parts
        if "FieldPack" not in parts:
            continue
        relative = Path(*parts[parts.index("FieldPack"):])
        if ".." in relative.parts or not (root / relative).is_file():
            continue
        camera = cameras.get(relative.name) if relative.parent.parts == ("FieldPack", "camera") else None
        collection, region = None, None
        if camera:
            collection, region = "Caltech Camera Traps", "California, US"
        elif relative.name.startswith("WGH_") or relative.parent.parts == ("FieldPack", "replay"):
            collection, region = "Western Ghats soundscapes", "Western Ghats, India"
        sources[key] = (relative.as_posix(), collection, region, camera)
    return sources


@lru_cache(maxsize=4)
def _inventory(root: Path) -> tuple[dict, dict, _Labels, _Labels, dict, dict]:
    def load(run_id: str) -> dict:
        path = root / ".shola" / run_id / "result.json"
        return json.loads(path.read_text(encoding="utf-8-sig"))

    camera_csv = root / "FieldPack" / "cameras.csv"
    cameras = {}
    if camera_csv.is_file():
        with camera_csv.open(encoding="utf-8-sig", newline="") as handle:
            cameras = {row["filename"]: row for row in csv.DictReader(handle)}
    field, drill = load(FIELD_RUN), load(DRILL_RUN)
    return (
        field, drill,
        _labels(root / "models" / "labels.csv", "audio"),
        _labels(root / "models" / "species.txt", "image"),
        _archive_sources(root, field, cameras), _archive_sources(root, drill, cameras),
    )


def _top(row: dict) -> dict:
    return next(iter(row.get("predictions") or ()), {})


def _coverage(run: dict, labels: _Labels) -> list[dict]:
    counts = Counter()
    for row in run["rows"]:
        if row["kind"] == "audio":
            label, _ = labels.resolve(_top(row))
            counts[label.taxon if label else "Unknown"] += 1
    return [
        {"taxon": taxon, "windows": windows}
        for taxon, windows in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]


def _stamp(row: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(row.get("time") or "")
    except (TypeError, ValueError):
        return None


def _media(row: dict, run_id: str, labels: _Labels, sources: dict, shift: int = 0) -> dict:
    prediction = _top(row)
    label, resolution = labels.resolve(prediction)
    site = row.get("site") or "Unknown site"
    filename = row.get("name") or ""
    stamp = _stamp(row)
    if stamp and shift:
        stamp += timedelta(seconds=shift)
    archive_file, collection, region, camera = sources.get(row.get("key"), (None, None, None, None))
    if run_id == FIELD_RUN:
        if row["kind"] == "audio" and region and site.startswith("WGH "):
            site = f"{site} · {region}"
        if row["kind"] == "image" and camera and site == camera.get("location"):
            site = f"Site {site} · {region}"
    result = {
        "name": prediction.get("name") or "Unknown",
        "score": prediction.get("score", row.get("score", 0)),
        "time": stamp.isoformat() if stamp else "",
        "site": site,
        "taxon": label.taxon if label else "Unknown",
        "media": f"/media/{run_id}/{row['id']}",
        "source_file": filename,
        "label_resolution": resolution,
        "identity_status": row.get("status") or "unknown",
        "timezone_known": stamp is not None and stamp.utcoffset() is not None,
        "provenance": {
            "archive_file": archive_file,
            "archive_file_verified": archive_file is not None,
            "collection": collection,
            "staged_metadata": run_id == DRILL_RUN,
        },
    }
    if row["kind"] == "audio":
        result["plot"] = f"/plot/{run_id}/{row['id']}"
    return result


@dataclass(frozen=True)
class _Link:
    same_site: bool
    delta_seconds: float | None

    @property
    def linked(self) -> bool:
        return (
            self.same_site and self.delta_seconds is not None
            and self.delta_seconds <= MAX_CLOCK_GAP_SECONDS
        )


def _link(audio: dict, image: dict, shift: int = 0) -> _Link:
    audio_site = audio.get("site")
    same_site = bool(audio_site and audio_site == image.get("site"))
    audio_time, image_time = (_stamp(row) for row in (audio, image))
    if any(stamp is None or stamp.utcoffset() is None for stamp in (audio_time, image_time)):
        return _Link(same_site, None)
    return _Link(same_site, abs((image_time + timedelta(seconds=shift) - audio_time).total_seconds()))


def _association(audio: dict, image: dict, audio_labels: _Labels, image_labels: _Labels) -> tuple[str, str]:
    audio_label, _ = audio_labels.resolve(_top(audio))
    image_label, _ = image_labels.resolve(_top(image))
    audio_habitat, image_habitat = (_key(row.get("habitat")) for row in (audio, image))
    if audio_habitat and image_habitat and audio_habitat != image_habitat:
        return "habitat mismatch", "The habitat records differ. Review the observations separately."
    uncertain = [
        name for name, label, row in (("caller", audio_label, audio), ("camera subject", image_label, image))
        if label is None or row.get("status") != "known" or not row.get("usable", True)
    ]
    if uncertain:
        return "context only", f"Identity remains uncertain for the {' and the '.join(uncertain)}. The staged link supplies context only."
    if audio_label.identity == image_label.identity:
        return "matching suggestions", "The canonical labels agree. The staged association provides context only."
    return "disagreement", "The resolved labels differ. Keep the two identity suggestions separate."


def _field_case(run: dict, audio_labels: _Labels, image_labels: _Labels, sources: dict) -> dict:
    rows = run["rows"]
    audio = next(row for row in rows if row["name"].startswith("WGH_0186_") and row["start"] == 93)
    image = next(row for row in rows if row["name"].startswith("5949ceb1-"))
    acoustic = _media(audio, FIELD_RUN, audio_labels, sources)
    visual = _media(image, FIELD_RUN, image_labels, sources)
    match = _link(audio, image)
    reasons = []
    if _key(acoustic["name"]) == _key(visual["name"]):
        reasons.append(f"Both models suggest {acoustic['name']}. A shared model label alone leaves corroboration unverified.")
    if not match.same_site:
        reasons.append(f"The recorded sites differ. Audio comes from {acoustic['site']} and the frame from {visual['site']}.")
    audio_time, image_time = (_stamp(row) for row in (audio, image))
    if audio_time and image_time and audio_time.year != image_time.year:
        reasons.append(f"The audio window is from {audio_time.year} and the camera frame is from {image_time.year}.")
    if not visual["timezone_known"]:
        reasons.append("The camera timestamp has no verified timezone.")
    if audio.get("flag"):
        reasons.append("The recorder file is flagged for repeated annotations shared across distinct recordings.")
    return {
        "audio": acoustic, "image": visual, "linked": match.linked,
        "corroborates": False, "reasons": reasons,
    }


def _pairing_drill(
    run: dict, audio_labels: _Labels, image_labels: _Labels, sources: dict, shift: int, hide: bool,
) -> dict:
    audio = min((row for row in run["rows"] if row["kind"] == "audio"), key=lambda row: row["start"])
    candidates = [] if hide else [
        (_link(audio, row, shift), row) for row in run["rows"] if row["kind"] == "image"
    ]
    reasons = ["Simulation with staged timestamps and site IDs."]
    image = None
    interpretation = "unpaired"
    match = _Link(False, None)
    if candidates:
        match, image = min(candidates, key=lambda item: (
            not item[0].linked, not item[0].same_site, item[0].delta_seconds is None,
            item[0].delta_seconds or 0,
        ))
        if match.linked:
            reasons.append(f"The staged sensors share a site and are {match.delta_seconds:g} seconds apart.")
            interpretation, explanation = _association(audio, image, audio_labels, image_labels)
            reasons.append(explanation)
        else:
            if not match.same_site:
                reasons.append("A link requires the same recorded site for both sensors.")
            if match.delta_seconds is None:
                reasons.append("A link requires both timestamps to have a verified timezone offset.")
            elif match.delta_seconds > MAX_CLOCK_GAP_SECONDS:
                reasons.append(f"The staged timestamps are {match.delta_seconds:g} seconds apart, outside the 30-second window.")
    elif hide:
        reasons.append("The camera is hidden. The acoustic suggestion still stands on its own.")
    else:
        reasons.append("There is no camera observation in the saved drill.")
    if image and all(row.get("key") in sources for row in (audio, image)):
        reasons.append("Both media files were verified in the local archive. They come from separate source collections.")
    return {
        "audio": _media(audio, DRILL_RUN, audio_labels, sources),
        "image": _media(image, DRILL_RUN, image_labels, sources, shift) if image else None,
        "linked": match.linked,
        "corroborates": False,
        "delta_seconds": match.delta_seconds,
        "reasons": reasons,
        "simulated": True,
        "interpretation": interpretation,
    }


def build_evidence(root: Path, shift: int = 0, hide: bool = False) -> dict:
    """Return saved evidence with optional camera clock and availability changes in the drill."""
    field, drill, audio_labels, image_labels, field_sources, drill_sources = _inventory(root.resolve())
    return {
        "case": _field_case(field, audio_labels, image_labels, field_sources),
        "drill": _pairing_drill(drill, audio_labels, image_labels, drill_sources, shift, hide),
        "coverage": _coverage(field, audio_labels),
    }
