"""Additional, independent evidence for an observation. Never writes a survey."""
from functools import lru_cache
from pathlib import Path, PureWindowsPath
from threading import Lock
import json
import math
import re

from fastapi import HTTPException
import numpy as np
from PIL import Image, ImageOps

from analysis_core import RATE, PACK, ROOT, read_audio, model, digest


GROUPS = {"Mammalia":"Mammals", "Aves":"Birds", "Insecta":"Insects",
          "Amphibia":"Amphibians", "Reptilia":"Reptiles", "Arachnida":"Arachnids",
          "Actinopterygii":"Fish"}
LOCKS = {"audio": Lock(), "image": Lock()}


def context(row, rows):
    """Weighted neighbor check over saved top-five lists, never across file edges."""
    adjacent = [r for r in rows if r["kind"] == "audio" and r["key"] == row["key"]
                and abs(r["start"] - row["start"]) == 3 and r.get("usable", True)]
    if not adjacent:
        return []
    totals = {}
    for event, weight in [(row, 2), *((r, 1) for r in adjacent)]:
        for p in event["predictions"]:
            k = (p["name"],p.get("code",""))
            totals[k] = totals.get(k,0.) + weight * p["score"]
    return [dict(name=n,code=c,score=round(s/(2+len(adjacent)),6))
            for (n,c),s in sorted(totals.items(),key=lambda t:-t[1])[:5]]


def locate(home, run, eid):
    if not re.fullmatch(r"fieldpack-v4|pairing-drill|[0-9a-f]{32}",run):
        raise HTTPException(404,"Unknown survey")
    result = home / run / "result.json"
    if not result.is_file() or result.is_symlink() or result.parent.is_symlink():
        raise HTTPException(404,"Survey unavailable")
    data = json.loads(result.read_bytes())
    if data.get("featureOnly") or data.get("state") != "ready":
        raise HTTPException(409,"Select a completed media survey")
    event = next((r for r in data["rows"] if r["id"] == eid), None)
    if not event or event["kind"] not in ("audio","image"):
        raise HTTPException(404,"Observation unavailable")
    source = data["sources"][event["key"]]
    if run in ("fieldpack-v4","pairing-drill"):
        parts = PureWindowsPath(source).parts
        if "FieldPack" not in parts:
            raise HTTPException(409,"Missing original media")
        source = PACK.joinpath(*parts[parts.index("FieldPack")+1:])
        allowed = PACK
    else:
        allowed = result.parent
    path = Path(source).resolve()
    if not path.is_relative_to(allowed.resolve()) or not path.is_file() or digest(path) != event["key"]:
        raise HTTPException(409,"Original media missing or changed")
    return event, data["rows"], path


@lru_cache(maxsize=1)
def camera_labels():
    return [s.split(";") for s in (ROOT/"models/species.txt").read_text(encoding="utf8").splitlines()]


def leaders(kind, path, start):
    """Best model score in each supported group, including weak alternatives."""
    net = model()
    samples = None
    if kind == "audio":
        # Match the application's resampling grid, even near the last short window.
        block = start // 36 * 36
        offset = int((start - block) * RATE)
        samples = read_audio(path,block,36)[offset:offset+RATE*3]
        frame = np.pad(samples, (0,RATE*3-len(samples))).astype("f")
        scores = net.listen(frame[None])[0][0]
        classes = ((r["taxon_group"],r["common_name"],False) for r in net.labels)
    else:
        # Deliberately include the frame edges that a centre crop can miss.
        with Image.open(path) as image:
            if image.width * image.height > 36_000_000:
                raise ValueError("Image too large")
            rgb = ImageOps.exif_transpose(image).convert("RGB")
            resized = rgb.resize((480,480),Image.Resampling.BILINEAR)
            pixels = np.asarray(resized,dtype="f")/255
        logits = net.species.run(None, {"image":pixels[None]})[0][0]
        scores = np.exp(logits-logits.max())
        scores /= scores.sum()
        classes = ((r[1].title(),r[-1].title(),r[3]=="cervidae") for r in camera_labels())
    top = {}
    for (taxon,name,deer), value in zip(classes,scores,strict=True):
        if taxon not in GROUPS or not math.isfinite(value):
            continue
        for group in ([GROUPS[taxon],"Deer"] if deer else [GROUPS[taxon]]):
            if group not in top or value > top[group]["score"]:
                top[group] = dict(group=group,name=name,score=float(value))
    return sorted(top.values(),key=lambda item:-item["score"]),samples


def check(kind, path, start, checksum):
    with LOCKS[kind]:
        result = _cached_check(kind, path, start, checksum)
        if result["mode"] == "unavailable":
            _cached_check.cache_clear()
        return result


@lru_cache(maxsize=80)
def _cached_check(kind, path, start, checksum):
    taxa, samples = leaders(kind,path,start)
    try:
        if kind == "audio":
            from unified.second.audio import inspect_audio
            extra = inspect_audio(samples,rate=RATE)
        else:
            from unified.second.camera import inspect_image
            extra = inspect_image(path)
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("Secondary model unavailable (%s)",type(exc).__name__)
        extra = dict(mode="unavailable",model="Additional check",regions=[],predictions=[],
                     animals=[],interference=[],note="Additional model unavailable. Original scores are unchanged.")
    if kind == "image":
        try:
            from unified.second.visual import inspect_visual
            extra["visual"] = inspect_visual(path)
        except Exception:
            extra["visual"] = []
    return dict(extra,taxa=taxa)


def register(app,home):
    @app.get("/api/second/{run}/{eid}")
    def second(run: str,eid: str):
        row, rows, path = locate(home,run,eid)
        result = check(row["kind"],path,row["start"],row["key"])
        return dict(result,context=context(row,rows) if row["kind"]=="audio" else [],
                    scope="BirdNET+ window" if row["kind"]=="audio" else "SpeciesNet full frame")
