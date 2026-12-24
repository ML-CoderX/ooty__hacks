# Acoustic prototype training

Sessions 05 and 06 consume the full Session 04A **fit** cache. The cache supplies three-second BirdNET+ embeddings, target masks and row metadata. Only its train and validation manifests are read.

## Run the small example

From the repository root with the project environment available:

```shell
uv run --no-sync python -m sprint.training.example
uv run --no-sync pytest --last-failed sprint/training
```

The example fits, validates, exports and reloads each head using synthetic vectors for two classes. Pass `--output NEW_DIRECTORY` to keep its two artifacts.

## Run in Colab after Session 04A

Use the Python environment that completed Session 04A. Make the `sprint/training/` package and the 04A `training/` package available from the same source directory. In Colab, set that directory as the working directory, then set the three input locations in this cell.

```python
from pathlib import Path
import subprocess
import sys

drive = Path("/content/drive/MyDrive/SholaSignal")
fit = drive / "embeddings/fit/session04-REPLACE_WITH_COMPLETED_VERSION"
frozen = drive / "artifacts/full-3cf0f84f3bf979f2/shola_session03_results.zip"
out = drive / "heads" / fit.name

for dataset in ("western_ghats", "esc50"):
    subprocess.run([
        sys.executable, "-m", "sprint.training",
        "--features", str(fit),
        "--session03", str(frozen),
        "--dataset", dataset,
        "--output", str(out / dataset),
    ], check=True)
```

The fit directory needs `feature_config.json`, `birdnet_vocabulary.csv`, and complete train and validation features. If the vocabulary CSV is stored separately, pass `--labels PATH`. Choose a fresh output directory for each model. The command verifies the frozen archive, feature configuration, class order, annotation and split fingerprints, and regional score columns before publishing a model.

## Model and metrics

- **Western Ghats** averages usable positive windows per class and parent recording, then averages parent means and L2-normalizes each prototype. A window can support several classes. Validation ranks the frozen 13 species with the prototype head and the same-class regional BirdNET+ scores.
- **ESC-50** averages usable embeddings per clip using each window's valid duration as its weight, then averages eligible clips per class and normalizes each prototype. The frozen 48 categories include frogs, crickets and insects. Fireworks and washing-machine clips fall outside the approved label order and contribute no positives.
- **Validation** measures top-1 and top-5 source annotation agreement. A hit means the ranked set contains any observed approved positive. Western Ghats queries are windows and ESC-50 queries are clips. The report gives query counts, hits, parent and independence-group counts, and the mean of within-parent hit rates. It excludes queries with no usable positive evidence and leaves unassessed label pairs unknown.
- **Export** contains `head.npz` with numeric weights and `head.json` with ordered class codes, input fingerprints, support and the validation report. Load both with `from sprint.training.artifacts import load_head`. `head, metadata = load_head(directory)` returns a scorer where `head.score(embedding)` gives cosine scores in `head.classes` order. Supply one 1280-dimensional window embedding for Western Ghats and one duration-pooled clip embedding for ESC-50. Scores measure similarity and carry no calibrated confidence or novelty decision.

The example verifies the workflow and export. Real recognition metrics depend on a completed full 04A fit extraction.
