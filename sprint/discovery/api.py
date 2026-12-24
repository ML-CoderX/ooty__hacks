"""Local discovery survey, imports, review and export."""
from collections import defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
from functools import lru_cache
from io import BytesIO
import json
import os
from pathlib import Path
import math
import threading
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

import numpy as np
from PIL import Image, ImageOps
import soundfile as sf
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from analysis_core import AUDIO, IMAGE, META, PACK, ROOT, acoustic, visual, digest, parse_meta, read_audio, plot

router = APIRouter(prefix="/api/discovery")
HOME = Path(os.environ.get("SHOLA_DISCOVERY_HOME", Path(__file__).parent / "local")).resolve()
PACK_RESULT = ROOT / ".shola" / "fieldpack-v4" / "result.json"
_guard = threading.Lock()
_worker = None
_data = None
_error = None
_signature = None
_registry_guard = threading.Lock()
_registry_cache = None
MAX_ROWS = 1500
MAX_STORAGE = 256 * 1024 * 1024


class ImportBodyLimit:
    """Bound multipart input before the framework spools uploaded files."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] != "/api/discovery/import" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        limit = 66 * 1024 * 1024
        headers = dict(scope["headers"])
        try:
            length = int(headers.get(b"content-length", b"0"))
        except ValueError:
            return await JSONResponse({"detail": "Invalid content length."}, 400)(scope, receive, send)
        if length > limit:
            return await JSONResponse({"detail": "Upload too large."}, 413)(scope, receive, send)
        size = 0

        async def bounded_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > limit:
                raise StarletteHTTPException(413, "Upload too large.")
            return message

        return await self.app(scope, bounded_receive, send)


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    try:
        temp.write_bytes(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, obj):
    atomic(path, json.dumps(obj, ensure_ascii=False, allow_nan=False).encode())


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else default


def signature():
    global _signature
    if _signature is None:
        h = sha256(b"discovery-v1")
        for p in [PACK_RESULT, ROOT / "analysis_core.py", ROOT / "engine.py",
                  *sorted((ROOT / "models").glob("*"))]:
            if p.is_file():
                h.update(p.name.encode())
                h.update(digest(p).encode())
        _signature = h.hexdigest()
    return _signature


def pack_sources():
    result = read_json(PACK_RESULT, {})
    grouped = defaultdict(list)
    for row in result["rows"]:
        grouped[row["key"]].append(row)
    sources, issues = {}, []
    for key, rows in grouped.items():
        name = Path(result["sources"][key].replace(chr(92), "/")).name
        for folder in (PACK, PACK / "camera", PACK / "replay", PACK / "noise"):
            p = (folder / name).resolve()
            if p.is_relative_to(PACK.resolve()) and p.is_file() and digest(p) == key:
                sources[key] = p
                break
        else:
            issues.append(f"{name} · original media missing or changed")
    return grouped, sources, issues


def vectors_for(path, key, rows):
    cache = HOME / "vectors" / signature() / (key + ".npz")
    if cache.exists():
        try:
            with np.load(cache, allow_pickle=False) as z:
                starts, vectors = z["starts"], z["vectors"]
            return {float(s): v for s, v in zip(starts, vectors)}
        except (ValueError, OSError, KeyError):
            pass
    obs = acoustic(path) if path.suffix.lower() in AUDIO else visual(path, key)
    starts = np.array([r["start"] for r in obs])
    vectors = np.array([r["vector"] for r in obs], dtype=np.float32)
    buf = BytesIO()
    np.savez_compressed(buf, starts=starts, vectors=vectors)
    atomic(cache, buf.getvalue())
    return dict(zip(map(float, starts), vectors))


def build():
    grouped, sources, issues = pack_sources()
    rows, vectors, paths = [], {}, {}
    for key, path in sources.items():
        try:
            vec = vectors_for(path, key, grouped[key])
            for r in grouped[key]:
                if float(r["start"]) in vec:
                    rows.append(dict(r))
                    vectors[r["id"]] = vec[float(r["start"])]
                    paths[r["id"]] = path
        except Exception as exc:
            issues.append(f"{path.name} · {type(exc).__name__}")
    imports = read_json(HOME / "imports.json", [])
    meta_items = [(r["name"], HOME / "blobs" / (r["key"] + r["ext"]))
                  for r in imports if r["ext"] in META]
    info, boxes = parse_meta(meta_items, issues)
    seen = set(sources)
    for item in imports:
        key, ext, name = item["key"], item["ext"], item["name"]
        if ext in META or key in seen:
            continue
        seen.add(key)
        path = HOME / "blobs" / (key + ext)
        try:
            cache = HOME / "events" / signature() / (key + ".json")
            events = read_json(cache, None)
            if events is None:
                obs = acoustic(path) if ext in AUDIO else visual(path, key)
                events = [{k:v for k,v in e.items() if k != "vector"} for e in obs]
                buf = BytesIO()
                np.savez_compressed(buf, starts=[e["start"] for e in obs],
                                    vectors=np.array([e["vector"] for e in obs], dtype=np.float32))
                atomic(HOME / "vectors" / signature() / (key + ".npz"), buf.getvalue())
                write_json(cache, events)
            vec = vectors_for(path, key, events)
            attrs = info.get(name.lower(), {})
            try:
                stamp = datetime.fromisoformat(attrs.get("time", ""))
            except ValueError:
                stamp = None
            for e in events:
                start = e["start"]
                rid = f"{key[:16]}-{start}"
                row = dict(e, id=rid, key=key, name=name, kind="audio" if ext in AUDIO else "image",
                           site=attrs.get("site", ""), time=(stamp + timedelta(seconds=start)).isoformat() if stamp else "",
                           flag=False, links=[])
                rows.append(row)
                vectors[rid] = vec[float(start)]
                paths[rid] = path
        except Exception as exc:
            issues.append(f"{name} · {type(exc).__name__}")
    return rows, vectors, paths, issues


def _run():
    global _data, _error
    try:
        result = build()
        with _guard:
            _data, _error = result, None
    except Exception as exc:
        with _guard:
            _error = str(exc)


def start():
    global _worker
    with _guard:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, daemon=True)
            _worker.start()


def ready():
    if _data is None:
        start()
        return False
    return _worker is None or not _worker.is_alive()


def same_origin(request):
    origin = request.headers.get("origin")
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Cross-site writes are disabled.")
    if origin:
        parsed = urlsplit(origin)
        if parsed.scheme != request.url.scheme or parsed.netloc != request.url.netloc:
            raise HTTPException(403, "Cross-origin writes are disabled.")


def payload():
    global _registry_cache
    if not ready():
        return {"state": "building", "message": _error or "Preparing the local survey."}
    from sprint.discovery.registry import build_registry
    snapshot = _data
    rows, vectors, _, issues = snapshot
    reviews = read_json(HOME / "reviews.json", {})
    review_key = json.dumps(reviews, sort_keys=True)
    with _registry_guard:
        if _registry_cache is None or _registry_cache[0] is not snapshot or _registry_cache[1] != review_key:
            _registry_cache = (snapshot, review_key, build_registry(rows, vectors, reviews))
        registry = _registry_cache[2]
    public = {}
    for r in rows:
        rid = r["id"]
        public[rid] = {k:r.get(k) for k in ("id", "name", "kind", "site", "time", "start", "quality",
                                            "score", "noise", "noiseName", "flag", "status", "predictions")}
        public[rid]["media"] = f"/api/discovery/media/{rid}"
        if r["kind"] == "audio":
            public[rid]["plot"] = f"/api/discovery/plot/{rid}"
    return dict(state="ready", rows=public, issues=issues, **registry)


@router.get("")
def discovery():
    return payload()


class Review(BaseModel):
    id: str
    decision: Literal["reference", "background", "known", "undo"]


@router.post("/review")
def review(body: Review, request: Request):
    same_origin(request)
    if not ready():
        raise HTTPException(409, "Survey is building.")
    with _guard:
        if body.id not in _data[1]:
            raise HTTPException(404, "Observation not found.")
        reviews = read_json(HOME / "reviews.json", {})
        if body.decision == "undo":
            reviews.pop(body.id, None)
        else:
            reviews[body.id] = body.decision
        write_json(HOME / "reviews.json", reviews)
    return payload()


@router.post("/import")
async def import_files(request: Request, files: list[UploadFile] = File(...)):
    global _data
    same_origin(request)
    if len(files) > 32:
        raise HTTPException(422, "Choose at most 32 files.")
    pending = []
    total = 0
    for file in files:
        name = (file.filename or "").replace(chr(92), "/").split("/")[-1]
        ext = Path(name).suffix.lower()
        if not name or ext not in AUDIO | IMAGE | META:
            raise HTTPException(422, "Unsupported file type.")
        data = await file.read(32 * 1024 * 1024 + 1)
        if not data or len(data) > 32 * 1024 * 1024:
            raise HTTPException(422, "Files must be between 1 byte and 32 MB.")
        total += len(data)
        if total > 64 * 1024 * 1024:
            raise HTTPException(422, "A batch may contain at most 64 MB.")
        estimated = 0
        try:
            if ext in AUDIO:
                meta = sf.info(BytesIO(data))
                if not (0 < meta.duration <= 900 and 4000 <= meta.samplerate <= 96000 and meta.channels <= 2):
                    raise ValueError()
                estimated = math.ceil(meta.duration / 3)
            elif ext in IMAGE:
                with Image.open(BytesIO(data)) as image:
                    if image.width * image.height > 12_000_000:
                        raise ValueError()
                    image.verify()
                estimated = 1
            else:
                data.decode("utf-8-sig")
                if ext == ".json":
                    json.loads(data)
        except Exception:
            raise HTTPException(422, f"Invalid or unsupported file: {name}") from None
        pending.append((dict(name=name[:200], ext=ext, key=sha256(data).hexdigest(), estimated=estimated), data))
    if not ready():
        raise HTTPException(409, "Survey is building.")
    with _guard:
        if _worker is not None and _worker.is_alive():
            raise HTTPException(409, "Survey is building.")
        entries = read_json(HOME / "imports.json", [])
        keys = {r["key"] for r in entries}
        pack_keys = {r["key"] for r in _data[0]}
        unique = {}
        for entry, data in pending:
            if entry["key"] not in keys | pack_keys:
                unique[entry["key"]] = (entry, data)
        pending = list(unique.values())
        existing_size = sum(p.stat().st_size for p in (HOME / "blobs").glob("*") if p.is_file())
        if len(entries) + len(pending) > 128 or existing_size + sum(len(d) for _, d in pending) > MAX_STORAGE:
            raise HTTPException(422, "Local import storage limit reached.")
        if len(_data[0]) + sum(e["estimated"] for e, _ in pending) > MAX_ROWS:
            raise HTTPException(422, "Survey observation limit reached.")
        for entry, data in pending:
            if entry["key"] in keys:
                continue
            atomic(HOME / "blobs" / (entry["key"] + entry["ext"]), data)
            entries.append(entry)
            keys.add(entry["key"])
        write_json(HOME / "imports.json", entries)
        _data = None
    start()
    return {"state": "building", "message": "Analyzing imported files."}


def asset(eid):
    if not ready():
        raise HTTPException(409, "Survey is building.")
    rows, _, paths, _ = _data
    path = paths.get(eid)
    row = next((r for r in rows if r["id"] == eid), None)
    if row is None or path is None or not path.is_file() or digest(path) != row["key"]:
        raise HTTPException(404, "Original media missing or changed.")
    return row, path


@router.get("/media/{eid}")
def media(eid: str):
    row, path = asset(eid)
    output = BytesIO()
    if row["kind"] == "audio":
        sf.write(output, read_audio(path, row["start"], row["duration"]), 32000, format="WAV", subtype="PCM_16")
        return Response(output.getvalue(), media_type="audio/wav")
    with Image.open(path) as image:
        ImageOps.exif_transpose(image).convert("RGB").save(output, "PNG")
    return Response(output.getvalue(), media_type="image/png")


@router.get("/plot/{eid}")
def event_plot(eid: str):
    row, path = asset(eid)
    if row["kind"] != "audio":
        raise HTTPException(404)
    return Response(plot(read_audio(path, row["start"], row["duration"])), media_type="image/png")


@lru_cache(maxsize=24)
def layer_wavs(path, key, start, duration):
    from sprint.discovery.layers import estimated_layers
    audio = read_audio(Path(path), start, duration)
    layers = estimated_layers(audio, 32000)
    outputs = []
    for layer in layers:
        output = BytesIO()
        sf.write(output, np.clip(layer, -1, 1), 32000, format="WAV", subtype="PCM_16")
        outputs.append(output.getvalue())
    return outputs


@router.get("/layers/{eid}/{part}")
def estimated_layer(eid: str, part: int):
    if part not in (1, 2):
        raise HTTPException(422, "Choose estimated layer 1 or 2.")
    row, path = asset(eid)
    if row["kind"] != "audio":
        raise HTTPException(422, "Estimated layers require audio.")
    try:
        outputs = layer_wavs(str(path), row["key"], row["start"], row["duration"])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return Response(outputs[part - 1], media_type="audio/wav")


@router.get("/report")
def report():
    data = payload()
    if data["state"] != "ready":
        raise HTTPException(409, "Survey is building.")
    def safe(value):
        return "".join("\\" + c if c in r"\`*_{}[]()#+-.!|>" else c for c in str(value).replace("\n", " ").replace("\r", " "))

    lines = ["# Discovery survey report", "", "## Survey summary", ""]
    lines.extend(f"- {k.title()}: {v}" for k, v in data["summary"].items())
    lines.extend([f"- Reassessed observations: {data['reassessed']}", ""])
    for label in ("before", "after"):
        lines.append(f"## {label.title()} expert review")
        lines.extend(f"- {k.title()}: {v}" for k, v in data[label].items())
        lines.append("")
    lines.extend(["## Ranked evidence", ""])
    candidates = [c for c in data["clusters"] if c["state"] == "candidate"]
    for rank, cluster in enumerate(candidates, 1):
        lines.append(f"### {rank}. {safe(cluster['id'])} · {safe(cluster['kind'])}")
        lines.append(f"Priority {cluster['priority']}, confidence {cluster['confidence']}, uncertainty {cluster['uncertainty']}.")
        lines.append(f"Representative {safe(cluster['representative'])}. Distinct sources {cluster['sources']}.")
        lines.append(f"Novelty {cluster['novelty']}, reliability {cluster['reliability']}, recurrence {cluster['recurrence']}.")
        lines.append("Members " + ", ".join(map(safe, cluster["members"])) + ".")
        lines.append("Reference proximity " + ", ".join(f"{safe(k)} {v}" for k, v in cluster["proximity"].items()) + ".")
        lines.append("Context IDs " + (", ".join(map(safe, cluster["links"])) or "none") + ".")
        lines.extend(f"- {safe(reason)}" for reason in cluster["reasons"])
        if rank <= 5:
            lines.append("Recommendation · Review the representative and linked context with an expert, then seek independent observations.")
        lines.append("")
    lines.extend(["## Expert decisions", ""])
    lines.extend(f"- {safe(key)} · {safe(value)}" for key, value in data["reviews"].items())
    lines.extend(["", "## Limitations and recommendations", "",
                  "Model scores and similarity are uncalibrated indicators, not species probabilities. "
                  "Repeated observations can share sources and environmental noise. Candidate clusters do not establish a new species.",
                  "Review representative media and neighboring observations with a domain expert. "
                  "Collect independent recordings or images across sites and dates before drawing biological conclusions."])
    return Response("\n".join(lines), media_type="text/markdown",
                    headers={"Content-Disposition": 'attachment; filename="discovery-report.md"'})
