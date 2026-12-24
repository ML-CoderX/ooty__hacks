"""Offline, optional second opinion."""
import hashlib
from functools import lru_cache
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
WEIGHTS = Path(__file__).parent / "weights/camera/model.onnx"
MODEL = "MegaDetector v6 YOLOv10c FP16 + SpeciesNet"
DIGEST = "621f35f0873121f3af3de9b280b3de39635270b4dcab51bd9dc20fc3a87e726f"


@lru_cache(maxsize=1)
def _verified(path, mtime, size):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == DIGEST


def status():
    try:
        info = WEIGHTS.stat()
        ready = _verified(WEIGHTS, info.st_mtime_ns, info.st_size)
    except OSError:
        ready = False
    return dict(state="ready" if ready else "absent", model=MODEL)


@lru_cache(maxsize=2)
def _session(path):
    import onnxruntime as ort
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.log_severity_level = 3
    return ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])


def _overlap(a, b):
    intersection = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))
    area = sum((box[2]-box[0])*(box[3]-box[1]) for box in (a, b))
    return intersection / (area - intersection)


def _detect(rgb):
    # Also inspect both halves of wide frames so small subjects survive resizing.
    candidates = _frame(rgb)
    if rgb.width >= 2 * rgb.height:
        for left, right in ((0, rgb.width // 2), (rgb.width // 2, rgb.width)):
            for region in _frame(rgb.crop((left, 0, right, rgb.height))):
                for i in (0, 2):
                    region["box"][i] = (left + region["box"][i] * (right-left)) / rgb.width
                candidates.append(region)
    keep = []
    for region in sorted(candidates, key=lambda r: -r["score"]):
        if any(r["label"] == region["label"] and _overlap(r["box"], region["box"]) > .45 for r in keep):
            continue
        keep.append(region)
        if len(keep) == 12:
            break
    return keep


def _frame(rgb):
    import numpy as np
    from PIL import Image
    scale = 320 / max(rgb.size)
    w, h = [max(1, round(d * scale)) for d in rgb.size]
    left, top = (320-w)//2, (320-h)//2
    frame = Image.new("RGB", (320, 320), (114, 114, 114))
    frame.paste(rgb.resize((w, h), Image.Resampling.BILINEAR), (left, top))
    tensor = np.asarray(frame)[None]
    rows = _session(WEIGHTS).run(None, {"images": tensor})[0][0].T
    scores = rows[:, 4:].max(axis=1)
    keep = []
    for i in np.argsort(-scores):
        if scores[i] < .25:
            break
        if not np.isfinite(rows[i]).all():
            continue
        cx, cy, width, height = map(float, rows[i, :4])
        x, y = (cx-left)/w, (cy-top)/h
        dx, dy = width/(2*w), height/(2*h)
        box = [max(0., x-dx), max(0., y-dy), min(1., x+dx), min(1., y+dy)]
        label = ("animal", "person", "vehicle")[rows[i, 4:].argmax()]
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        keep.append(dict(box=box, label=label, score=float(scores[i]), species=[]))
    return keep


def _classify(rgb, box):
    import numpy as np
    from PIL import Image
    folder = ROOT / "models"
    names = [line.split(";")[-1].title() for line in
             (folder / "species.txt").read_text(encoding="utf8").splitlines()]
    x, y, right, bottom = box
    w, h = rgb.size
    crop = rgb.crop((int(x*w), int(y*h), min(w, int(right*w)+1), min(h, int(bottom*h)+1)))
    data = np.asarray(crop.resize((480, 480), Image.Resampling.BILINEAR), dtype="f") / 255
    logits = _session(folder / "species.onnx").run(None, {"image": data[None]})[0][0]
    scores = np.exp(logits - logits.max())
    scores /= scores.sum()
    return [dict(name=names[i], score=float(scores[i])) for i in np.argsort(-scores)[:3]]


def inspect_image(path: Path):
    from PIL import Image, ImageOps
    start = perf_counter()
    result = dict(model=MODEL, mode="unavailable", regions=[], note="Detector unavailable or unverified.")
    if status()["state"] == "ready":
        try:
            with Image.open(path) as source:
                if source.width * source.height > 36_000_000:
                    raise ValueError("Image exceeds 36 megapixels")
                rgb = ImageOps.exif_transpose(source).convert("RGB")
            regions = _detect(rgb)
            result.update(mode="detector", regions=regions,
                          note="Up to 12 candidate boxes. Scores are uncalibrated. Misses and duplicate detections are possible.")
            for region in regions:
                if region["label"] == "animal":
                    region["species"] = _classify(rgb, region["box"])
        except Exception as error:
            stage = "Species classification" if result["regions"] else "Image detection"
            result["note"] = f"{stage} unavailable ({type(error).__name__})."
    result["elapsed_ms"] = round(1000 * (perf_counter() - start), 2)
    return result

