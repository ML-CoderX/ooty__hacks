"""Streaming audio audit and recoverable per-file inventory."""

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import zlib

from .acquisition import CHUNK
from .metadata import ESC, WESTERN, western_identity

AUDIO_SUFFIXES = {".wav", ".flac", ".mp3", ".ogg", ".aif", ".aiff"}
CHECKPOINT_VERSION = 1


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stage = path.with_name(path.name + ".tmp")
    stage.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    stage.replace(path)


def media_hashes(path):
    sha, crc = hashlib.sha256(), 0
    with path.open("rb") as stream:
        while block := stream.read(CHUNK):
            sha.update(block)
            crc = zlib.crc32(block, crc)
    return sha.hexdigest(), crc


def decode_audio(path, dataset):
    import soundfile as sf

    result = {}
    try:
        pcm = hashlib.sha256()
        with sf.SoundFile(path) as source:
            rate, channels, frames = source.samplerate, source.channels, source.frames
            result.update(sample_rate=rate, channels=channels, frames=frames, format=source.format,
                          subtype=source.subtype, duration=frames / rate)
            pcm.update(f"{rate}:{channels}\n".encode())
            read = 0
            while len(block := source.read(65536, dtype="int32", always_2d=True)):
                read += len(block)
                pcm.update(block.astype("<i4", copy=False).tobytes())
            if read != frames or not read:
                return result | {"issues": ["short_decode"]}
        result["pcm_sha256"] = pcm.hexdigest()
        expected = (32000, "FLAC") if dataset == WESTERN else (44100, "WAV")
        issues = []
        if (rate, result["format"]) != expected or channels != 1:
            issues.append("unexpected_audio_format")
        if dataset == ESC and frames != rate * 5:
            issues.append("unexpected_esc_duration")
        if dataset == WESTERN and not 240 <= result["duration"] <= 300:
            issues.append("outside_publisher_duration_range")
        return result | {"issues": issues}
    except (OSError, RuntimeError, ValueError, ZeroDivisionError):
        return result | {"issues": ["decode_error"]}


def audit_media(metadata, media_dir, media_root, checkpoint, *, archive_members=None, progress=None):
    """Hash actual bytes on every run. Reuse a decode only for the same bytes and decoder."""
    import soundfile as sf

    media_dir, media_root, checkpoint = map(Path, (media_dir, media_root, checkpoint))
    key = {"schema": CHECKPOINT_VERSION, "dataset": metadata.dataset,
           "soundfile": sf.__version__, "libsndfile": sf.__libsndfile_version__}
    try:
        previous = json.loads(checkpoint.read_text(encoding="utf-8"))
        cached = previous["entries"] if previous["key"] == key else {}
    except (OSError, ValueError, KeyError, TypeError):
        cached = {}
    candidates = defaultdict(list)
    for path in sorted(media_dir.rglob("*")):
        if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES:
            candidates[path.name].append(path)
    missing_members = defaultdict(list)
    if archive_members is not None:
        paths_found = {path.relative_to(media_dir).as_posix() for paths in candidates.values() for path in paths}
        for relative in sorted(set(archive_members) - paths_found):
            missing_members[Path(relative).name].append(relative)
    results, entries = {}, {}
    names = sorted(set(candidates) | set(metadata.recordings) | set(missing_members))
    for i, name in enumerate(names, 1):
        paths = candidates.get(name, [])
        if not paths:
            issues = ["missing_media"]
            if name in missing_members:
                issues.append("archive_member_mismatch")
            results[name] = {"issues": issues}
            continue
        for index, path in enumerate(paths):
            relative = path.relative_to(media_root).as_posix()
            sha, crc = media_hashes(path)
            old = cached.get(relative)
            decoded = old["decoded"] if old and old.get("sha256") == sha and "decoded" in old else decode_audio(path, metadata.dataset)
            entries[relative] = {"sha256": sha, "decoded": decoded}
            issues = list(decoded["issues"])
            if len(paths) > 1:
                issues.append("repeated_archive_basename")
            if name in missing_members:
                issues.append("archive_member_mismatch")
            if name not in metadata.recordings:
                issues.append("missing_metadata")
            expected = archive_members.get(path.relative_to(media_dir).as_posix()) if archive_members is not None else None
            if archive_members is not None and expected != (path.stat().st_size, crc):
                issues.append("archive_member_mismatch")
            if metadata.dataset == WESTERN and not western_identity(name)[2]:
                issues.append("invalid_recording_filename_or_clock")
            result_name = name if index == 0 else f"{name}#{index + 1}"
            results[result_name] = decoded | {"sha256": sha, "path": relative,
                                             "filename": name, "issues": issues, "archive_crc32": f"{crc:08x}"}
        if i % 25 == 0:
            atomic_json(checkpoint, {"key": key, "entries": entries | {k: v for k, v in cached.items() if k not in entries}})
            if progress:
                progress(metadata.dataset, i, len(names))
    atomic_json(checkpoint, {"key": key, "entries": entries})
    if progress:
        progress(metadata.dataset, len(names), len(names))
    return results


def event_issues(event, media):
    issues = list(event.flags)
    duration = media.get("duration")
    rate = media.get("sample_rate")
    if duration is not None and event.end is not None and event.end > duration:
        issues.append("past_recording_end")
    if rate and event.high is not None and event.high > rate / 2:
        issues.append("above_actual_nyquist")
    return issues

