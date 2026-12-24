"""Publish numeric cosine weights and a JSON class map as one artifact directory."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .heads import DIMENSIONS, Head, _class_codes, _vectors


def _weights(head):
    _class_codes(head.dataset, head.classes)
    values = _vectors(head.prototypes)
    if (values.shape != (len(head.classes), DIMENSIONS)
            or not np.allclose(np.linalg.norm(values, axis=1), 1, rtol=0, atol=2e-6)):
        raise ValueError("Expected one unit prototype per mapped class")
    return values.astype("<f4")


def export_head(output, head, report, provenance):
    """Write a complete artifact to a new directory. Existing exports are protected."""
    output = Path(output)
    if output.exists():
        raise FileExistsError(f"Choose a new export directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    numeric = BytesIO()
    np.savez_compressed(numeric, prototypes=_weights(head))
    payload = numeric.getvalue()
    metadata = {
        "schema": "shola-cosine-head-v1",
        "dataset": head.dataset,
        "classes": list(head.classes),
        "dimensions": DIMENSIONS,
        "score": "cosine",
        "numeric_sha256": sha256(payload).hexdigest(),
        "provenance": provenance,
        "report": report,
    }
    with TemporaryDirectory(prefix=".head-", dir=output.parent) as temporary:
        stage = Path(temporary) / "artifact"
        stage.mkdir()
        (stage / "head.npz").write_bytes(payload)
        (stage / "head.json").write_text(
            json.dumps(metadata, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8", newline="\n",
        )
        stage.rename(output)
    return output


def load_head(directory):
    """Load the model and metadata without the feature extraction dependencies."""
    directory = Path(directory)
    metadata = json.loads((directory / "head.json").read_text(encoding="utf-8"))
    if (metadata.get("schema") != "shola-cosine-head-v1" or metadata.get("dimensions") != DIMENSIONS
            or metadata.get("score") != "cosine" or not isinstance(metadata.get("classes"), list)):
        raise ValueError("Unsupported head metadata schema")
    payload = (directory / "head.npz").read_bytes()
    if sha256(payload).hexdigest() != metadata.get("numeric_sha256"):
        raise ValueError("Head weights fingerprint mismatch")
    with np.load(BytesIO(payload), allow_pickle=False) as numeric:
        if numeric.files != ["prototypes"]:
            raise ValueError("Expected a single float32 prototype matrix")
        prototypes = numeric["prototypes"]
        if prototypes.dtype != np.dtype("<f4"):
            raise ValueError("Expected a single float32 prototype matrix")
        head = Head(metadata["dataset"], tuple(metadata["classes"]), prototypes)
    _weights(head)
    return head, metadata
