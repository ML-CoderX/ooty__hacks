"""Local inference and review policy. Scores are uncalibrated model outputs."""
import csv
from datetime import datetime
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / "models"
BACKGROUND = {"Geophony", "Anthropogenic", "Music"}

def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)

class Engine:
    def __init__(self):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        opts.inter_op_num_threads = 1
        opts.log_severity_level = 3
        def model(name):
            return ort.InferenceSession(str(MODELS / name), opts, providers=["CPUExecutionProvider"])
        self.bird = model("bird.onnx")
        self.dino = model("dino.onnx")
        self.species = model("species.onnx")
        self.camera_labels = [row.split(";")[-1] for row in
                              (MODELS/"species.txt").read_text(encoding="utf8").splitlines()]
        with (MODELS / "labels.csv").open(encoding="utf-8-sig") as f:
            self.labels = [{k:r[k] for k in ("common_name","taxon_group","ebird_code","scientific_name")}
                           for r in csv.DictReader(f)]
        self.bg = np.array([l["taxon_group"] in BACKGROUND for l in self.labels])

    def listen(self, batch):
        key = self.bird.get_inputs()[0].name
        a,b = self.bird.run(None, {key: np.asarray(batch, dtype=np.float32)})
        if a.shape[-1] == 1280:
            a,b = b,a
        return np.nan_to_num(a.astype("f")), unit(np.nan_to_num(b.astype("f")))

    def classify(self,path,side=None):
        with Image.open(path) as image:
            rgb=ImageOps.exif_transpose(image).convert("RGB")
            w,h=rgb.size
            if side:
                left=0 if side=="Left" else w//2
                rgb=rgb.crop((left,0,max(1,w//2) if side=="Left" else w,h))
                w=rgb.width
            crop=max(int(.7*h),h-400,1)
            y=(h-crop)//2
            area=rgb.crop((0,y,w,y+crop))
            axis=np.arange(480)+.5
            def weights(n):
                pos=np.clip(axis*n/480-.5,0,n-1)
                lo=pos.astype(int)
                return lo,np.minimum(n-1,lo+1),pos-lo
            x0,x1,dx=weights(w)
            y0,y1,dy=weights(crop)
            pixels=np.asarray(area)
            def interp(y):
                return pixels[y[:,None],x0]*(1-dx[:,None])+pixels[y[:,None],x1]*dx[:,None]
            f=dy[:,None,None]
            data=np.rint(interp(y0)*(1-f)+interp(y1)*f).astype("f")/255
        logits=self.species.run(None,{"image":data[None]})[0][0]
        scores=np.exp(logits-logits.max())
        scores/=scores.sum()
        return [dict(name=self.camera_labels[i].title(),score=round(float(scores[i]),5))
                for i in np.argsort(scores)[-3:][::-1]]

    def see(self, path):
        with Image.open(path) as im:
            if im.width * im.height > 36_000_000:
                raise ValueError("Image exceeds 36 megapixels")
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            rgb = ImageOps.fit(rgb, (224,224), Image.Resampling.BICUBIC)
        gray = np.asarray(rgb.convert("L"), dtype="f")
        clarity = float((np.diff(gray,2,axis=0)[:,1:-1]+np.diff(gray,2,axis=1)[1:-1]).var())
        x = np.asarray(rgb, dtype="f") / 255
        x = (x - [.485,.456,.406]) / [.229,.224,.225]
        out = self.dino.run(None, {"pixel_values":x.transpose(2,0,1)[None].astype("f")})[0]
        return unit(out[0,0]), clarity

def decide(score, background, quality, usable):
    if not usable:
        return "ambiguous"
    if score >= .35:
        return "known"
    if background >= .55 or (quality<.32 and score<.06):
        return "background"
    if score < .25 and quality >= .45 and background < .35:
        return "unfamiliar"
    return "ambiguous"

def shortlist(rows):
    pool = sorted((r for r in rows if r["status"] == "unfamiliar"),
                  key=lambda r: (min(3,r["days"]), r["quality"]-r["score"]), reverse=True)
    unique = {}
    for r in pool:
        unique.setdefault(r["group"],r)
    first,remaining,seen=[],[],set()
    for r in unique.values():
        key=r.get("key",r["id"])
        (remaining if key in seen else first).append(r)
        seen.add(key)
    choices = first+remaining
    single = next((r for r in choices if r.get("members", r["days"]) == 1), None)
    if single and single not in choices[:5]:
        return choices[:4]+[single]
    return choices[:5]

def linked(a,b,shift=0):
    if not a.get("site") or a["site"] != b.get("site") or a["kind"] == b["kind"]:
        return False
    try:
        x,y = (datetime.fromisoformat(r["time"]) for r in (a,b))
        return bool(x.tzinfo and y.tzinfo and abs((y-x).total_seconds()+shift) <= 30)
    except (KeyError, TypeError, ValueError):
        return False
