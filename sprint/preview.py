"""Read-only field demonstration. Launch with python -m sprint.preview."""
import csv
from io import BytesIO
import json
from functools import lru_cache
from pathlib import Path
import soundfile as sf

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

from analysis_core import PACK, ROOT, contrasts, digest, plot, read_audio
from sprint.discovery.api import ImportBodyLimit, router as discovery_router

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
app.add_middleware(ImportBodyLimit)
app.include_router(discovery_router)
VISUAL = Path(__file__).resolve().parent / "visual"
CLIPS = ("0184", "0185", "0186")
START, LENGTH = 37, 10


@app.get("/api/listening")
@lru_cache(maxsize=1)
def listening():
    """Recompute the evidence from original FLAC samples on the app's 25 ms grid."""
    with (PACK / "annotation.csv").open(encoding="utf-8-sig", newline="") as source:
        annotations = list(csv.DictReader(source))
    clips, shared = [], None
    for code in CLIPS:
        recording, = PACK.glob(f"WGH_{code}_*.flac")
        boxes = [
            dict(start=float(row["Start Time (s)"]), end=float(row["End Time (s)"]),
                 low=float(row["Low Freq (Hz)"]), high=float(row["High Freq (Hz)"]))
            for row in annotations if row["Filename"] == recording.name
        ]
        levels = contrasts(read_audio(recording, START, LENGTH), START, boxes)
        bounds = [(v["start"], v["end"], v["low"], v["high"]) for v in levels]
        if len(bounds) != 2 or (shared is not None and bounds != shared):
            raise HTTPException(409, "The field recordings no longer share two measured intervals.")
        shared = bounds
        clips.append(dict(id=code, audio=f"/clips/{code}.wav", plot=f"/clips/{code}.png",
                          db=[v["db"] for v in levels]))
    return dict(clips=clips, duration=LENGTH,
                intervals=[[round(a-START, 2), round(b-START, 2)] for a,b,_,_ in shared])


@app.get("/clips/{code}.wav")
def clip_audio(code: str):
    if code not in CLIPS:
        raise HTTPException(404)
    return FileResponse(PACK / "replay" / (code + ".wav"), media_type="audio/wav")


@app.get("/clips/{code}.png")
@lru_cache(maxsize=3)
def clip_plot(code: str):
    if code not in CLIPS:
        raise HTTPException(404)
    return Response(plot(read_audio(PACK / "replay" / (code + ".wav"), 0, LENGTH)), media_type="image/png")


@app.get("/assets/shola.png")
def local_art():
    return FileResponse(ROOT / "web" / "shola.png")


@app.get("/api/evidence")
def evidence(shift: int = 0, hide: bool = False):
    from sprint.wildlife.evidence import build_evidence

    if shift not in (0, 120):
        raise HTTPException(422, "Choose the recorded clock or a two-minute shift.")
    return build_evidence(ROOT, shift=shift, hide=hide)


@lru_cache(maxsize=8)
def _asset(run: str, event: str):
    # Only serve files matching IDs in our two read-only demonstration surveys.
    # Never follow absolute paths in persisted source tables.
    if run not in {"fieldpack-v4", "pairing-drill"}:
        raise HTTPException(404)
    data = json.loads((ROOT / ".shola" / run / "result.json").read_bytes())
    row = next((r for r in data["rows"] if r["id"] == event), None)
    if not row:
        raise HTTPException(404)
    filename = Path(data["sources"][row["key"]].replace(chr(92), "/")).name
    for folder in (PACK, PACK / "camera", PACK / "replay", PACK / "noise"):
        candidate = (folder / filename).resolve()
        if candidate.is_relative_to(PACK) and candidate.is_file() and digest(candidate) == row["key"]:
            return row, candidate
    raise HTTPException(404, "Original media missing or changed.")


@app.get("/media/{run}/{event}")
def observation(run: str, event: str):
    row, path = _asset(run, event)
    if row["kind"] == "image":
        return FileResponse(path)
    audio = read_audio(path, row["start"], row["duration"])
    output = BytesIO()
    sf.write(output, audio, 32000, format="WAV", subtype="PCM_16")
    return Response(output.getvalue(), media_type="audio/wav")


@app.get("/plot/{run}/{event}")
def event_plot(run: str, event: str):
    row, path = _asset(run, event)
    if row["kind"] != "audio":
        raise HTTPException(404)
    return Response(plot(read_audio(path, row["start"], row["duration"])), media_type="image/png")


@app.get("/")
def home():
    return FileResponse(VISUAL / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/{name}")
def asset(name: str):
    types = {"preview.js": "text/javascript", "style.css": "text/css",
             "discovery.js": "text/javascript", "discovery.css": "text/css"}
    if name not in types:
        raise HTTPException(404)
    return FileResponse(VISUAL / name, media_type=types[name], headers={"Cache-Control": "no-store"})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8877, access_log=False)
