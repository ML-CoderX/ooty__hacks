"""Download and verify the exact models used by Shola Signal."""
import hashlib
from pathlib import Path
import shutil
import tempfile
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
BIRDNET = "https://zenodo.org/records/24362980/files"
SPECIESNET = (
    "https://huggingface.co/sasakiuri/speciesnet-v4.0.3b-onnx/resolve/"
    "7317802fda363b1c9dd91e5a8769bdbb77814514"
)
DINO = (
    "https://huggingface.co/onnx-community/dinov2-small-ONNX/resolve/"
    "08c606e3123472a388efa59181b677d428f69bbd"
)
YAMNET = (
    "https://huggingface.co/rostrumstudios/yamnet/resolve/"
    "8a60ee8ab77a3306461331f5011a1df603f4b38b"
)
MEGA = "https://huggingface.co/mgranberry/megadetector-v6-yolov10c-320-nhwc-fp16-onnx/resolve/main"
CLIP = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/6b7c523703ae26e39be4b03774966f8571c7f523"
EXTRAS = "unified/second/weights"
FILES = (
    ("models/bird.onnx", f"{BIRDNET}/BirdNET+_V3.0_Global_12K_FP16_pruned.onnx",
     "feadeccc84feb021aeb9c51ec5288f6f5bd7065fe3773e2d48a69ea8a26b412a"),
    ("models/labels.csv", f"{BIRDNET}/BirdNET+_V3.0_Global_12K_Labels.csv",
     "88d976477fac81127ac8ac4c215c37749d0a6537944112ea606d321317cb7640"),
    ("models/species.onnx", f"{SPECIESNET}/speciesnet-v4.0.3b-full_image.fp16.onnx",
     "236f5be75be4781627b6d077dfdac541f173f11a38c2cb55836617950c556936"),
    ("models/species.txt", f"{SPECIESNET}/labels.txt",
     "e0c41415d9b29dfd6d2e2494205d1197d28595cc6f69cb129495f9827155547e"),
    ("models/dino.onnx", f"{DINO}/onnx/model_quantized.onnx",
     "7cfc69bd1874d20b9dbecdab057f21aeac7b90c2f560bd0fb66af86c78024f62"),
    (f"{EXTRAS}/audio/yamnet.onnx", f"{YAMNET}/yamnet.onnx",
     "1510041dce24a2e9e84ec546807ac408ae496da6d1ed41bc3ccba649623f8e19"),
    (f"{EXTRAS}/audio/yamnet_class_map.csv", f"{YAMNET}/yamnet_class_map.csv",
     "cdf24d193e196d9e95912a2667051ae203e92a2ba09449218ccb40ef787c6df2"),
    (f"{EXTRAS}/camera/model.onnx", f"{MEGA}/model.onnx",
     "621f35f0873121f3af3de9b280b3de39635270b4dcab51bd9dc20fc3a87e726f"),
    (f"{EXTRAS}/visual/vision.onnx", f"{CLIP}/onnx/vision_model_quantized.onnx",
     "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299"),
)


def checksum(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def install(url, target, expected):
    if target.is_file() and checksum(target) == expected:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as directory:
        candidate = Path(directory) / target.name
        request = Request(url, headers={"User-Agent": "Shola-Signal model setup"})
        with urlopen(request, timeout=60) as response, candidate.open("wb") as output:
            shutil.copyfileobj(response, output, length=1024 * 1024)
        if checksum(candidate) != expected:
            raise ValueError(f"SHA-256 mismatch for {target.name}")
        candidate.replace(target)


def main():
    for path, url, expected in FILES:
        print(f"Checking {path}", flush=True)
        install(url, ROOT / path, expected)
    print("All model files verified.")


if __name__ == "__main__":
    main()
