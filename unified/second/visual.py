"""Fixed-vocabulary CLIP cosine search. Scores are similarities, never probabilities."""
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

FOLDER = Path(__file__).parent / "weights/visual"


@lru_cache(maxsize=1)
def _runtime():
    with np.load(FOLDER / "labels.npz", allow_pickle=False) as data:
        names, vectors = data["names"].tolist(), data["vectors"]
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.log_severity_level = 3
    session = ort.InferenceSession(str(FOLDER / "vision.onnx"), opts, providers=["CPUExecutionProvider"])
    return session, names, vectors


def inspect_visual(path: Path):
    try:
        with Image.open(path) as source:
            if source.width * source.height > 36_000_000:
                return []
            frame = ImageOps.fit(ImageOps.exif_transpose(source).convert("RGB"),
                                 (224, 224), Image.Resampling.BICUBIC)
        session, names, vectors = _runtime()
        data = np.asarray(frame, dtype="f") / 255
        data -= [0.48145466, 0.4578275, 0.40821073]
        data /= [0.26862954, 0.26130258, 0.27577711]
        vector = session.run(None, {"pixel_values": data.transpose(2, 0, 1)[None]})[0][0]
        norm = np.linalg.norm(vector)
        if not np.isfinite(norm) or norm <= 0:
            return []
        scores = vectors @ (vector / norm)
        if not np.isfinite(scores).all():
            return []
        return [dict(name=names[i], score=float(scores[i])) for i in np.argsort(-scores)[:3]]
    except Exception:
        # Optional local models or image decoders can fail independently of the main app.
        return []
