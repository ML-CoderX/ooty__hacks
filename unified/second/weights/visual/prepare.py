"""One-time build from Xenova/clip-vit-base-patch32, revision
6b7c523703ae26e39be4b03774966f8571c7f523 on https://huggingface.co.
Place tokenizer.json and onnx/{text,vision}_model_quantized.onnx in
work/visual-clip (rename models to text.onnx and vision.onnx).
From repo root run uv run --no-sync --with tokenizers unified/second/weights/visual/prepare.py
No image data needed. Fixed prompt ensemble, equal weight per prompt.
"""
import hashlib
from pathlib import Path
import shutil

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

SOURCE = Path("work/visual-clip")
DEST = Path(__file__).resolve().parent
LABELS = """
Chital (spotted deer)|Sambar deer|Barking deer|Hog deer|White-tailed deer|Mule deer|Red deer|Fallow deer
Waterbuck|Impala|Blackbuck|Nilgai|Gazelle|Gaur|Water buffalo|Bison|Cow|Goat|Sheep|Nilgiri tahr|Ibex
Asian elephant|African elephant|Rhinoceros|Hippopotamus|Zebra|Horse|Donkey|Camel|Giraffe|Wild boar
Tiger|Lion|Leopard|Snow leopard|Cheetah|Jaguar|Bobcat|Lynx|Cougar|Ocelot|Domestic cat|Jungle cat
Coyote|Wolf|Jackal|Dhole|Domestic dog|Red fox|Hyena|Sloth bear|Black bear|Brown bear|Raccoon
Badger|Striped skunk|Opossum|Civet|Mongoose|Otter|Porcupine|Pangolin|Hare|Rabbit|Squirrel|Rat|Mouse
Macaque|Langur|Gibbon|Chimpanzee|Bat|Peacock|Chicken|Eagle|Owl|Vulture|Duck|Heron|Crow|Parrot|Songbird
Snake|Crocodile|Monitor lizard|Gecko|Tortoise|Turtle|Frog|Toad|Butterfly|Moth|Beetle|Dragonfly|Bee|Ant|Spider
Human|Vehicle|Empty
"""
PROMPTS = ("a photo of a {}", "a wildlife camera trap image of a {}", "a close-up photo of a {}")


def unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-9)


def build():
    for name, digest in {
        "text.onnx": "73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a",
        "vision.onnx": "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299",
        "tokenizer.json": "f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd",
    }.items():
        with (SOURCE / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(name)
    labels = LABELS.strip().replace("\n", "|").split("|")
    tokenizer = Tokenizer.from_file(str(SOURCE / "tokenizer.json"))
    tokenizer.enable_padding(pad_id=49407, pad_token="<|endoftext|>")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    session = ort.InferenceSession(str(SOURCE / "text.onnx"), opts, providers=["CPUExecutionProvider"])
    prompts = [p.format("vacant landscape with no animals" if label == "Empty" else label.lower())
               for label in labels for p in PROMPTS]
    ids = np.array([item.ids for item in tokenizer.encode_batch(prompts)], dtype=np.int64)
    vectors = np.vstack([session.run(None, {"input_ids": ids[i:i+16]})[0] for i in range(0, len(ids), 16)])
    features = unit(unit(vectors).reshape(len(labels), len(PROMPTS), 512).mean(axis=1))
    np.savez(DEST / "labels.npz", names=labels, vectors=features)
    shutil.copyfile(SOURCE / "vision.onnx", DEST / "vision.onnx")


if __name__ == "__main__":
    build()

