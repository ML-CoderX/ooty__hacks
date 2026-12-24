# Session 04A acoustic embeddings

The extraction code and Colab deliverables passed local verification. The user-run training-media pilot and full Drive extraction are pending. Session 03's verified full results are pinned at SHA-256 `3cf0f84f3bf979f215b601ef4dc4f49aa34d10af9bdc32555c26f268f347db3a`. The provisional metadata pilot is a separate artifact and fails the extraction gate.

## Run in the existing Session 03 notebook

1. Stay in the current Colab CPU runtime. It already contains `/content/shola_session03/media` and mounted Drive.
2. Paste the complete [launcher cell](../../training/colab/session04_launcher.py) below Cell 11 and run it. Choose [shola_session04_bundle.zip](../../training/colab/shola_session04_bundle.zip) when prompted. The launcher pins and checks the entire ZIP and the contents of its integrity manifest before starting the isolated acoustic worker.
3. Wait for **PILOT PASS**. The pilot verifies the full Session 03 results ZIP, checks the manifests and sampled media fingerprints, exercises Drive writes, and benchmarks batch sizes 1, 4, and 8 on two training recordings per dataset. It prints provider, selected batch, resource readings, expected window counts and estimated wall time. Expect 16 Western Ghats windows and 4 ESC-50 windows with the default grid, four verified media fingerprints, and a passing receipt under `SholaSignal/embeddings/pilots/`.
4. Paste the following command in a new cell to extract train and validation. Rerun it after interruption. After a runtime restart, rerun the pilot first. With the same verified bundle, dependency versions, media and provider, the pilot retains the previous passing execution settings so the worker can resume the same version.

```python
session04("full", approve="EXTRACT")
```

The worker uses a separate uv environment. It benchmarks CPU and an available CUDA or DirectML provider if the worker environment has one. The bundled requirements install the CPU runtime. An existing isolated GPU-enabled Python can be supplied as `SESSION04_WORKER_PYTHON` before the launcher runs. Keep the current Colab runtime to preserve the verified media. The estimated time includes sampled hashing, decoding, diagnostics and inference. Drive transfer and checkpoint verification add wall time.

## Standalone notebook and recovery

Open [02_extract_embeddings.ipynb](../../training/notebooks/02_extract_embeddings.ipynb) and select the same support ZIP. The notebook embeds the launcher and accepts the same commands. It first looks in the Session 03 runtime and the mounted Drive project. The worker uses matching manifests from the runtime or Drive when available. The bundled full results ZIP supplies the same verified manifests if the separate files are absent.

On a fresh runtime, recover the archived media using the [fixed Session 03 procedure](COLAB_SESSION_03.md) or use the explicit recovery command below. Set `archives` to a folder containing both publisher ZIPs if you already have them. The pinned publisher checks and extracted content verification run before Session 04 checks individual media against the frozen Session 03 SHA-256 values. Without archived inputs this can transfer roughly 10 GB. Budget at least 25 GiB across existing staging and free temporary disk. Session 04A local work did not acquire additional data.

```python
session04("reacquire", approve="REACQUIRE LABELLED AUDIO", archives="/content/publisher_archives")
session04()
```

The following separately approved commands use separate Drive roots. Use the same overlap value for the pilot and the extraction command when deliberately changing the grid. Supported overlap is 0–2.5 seconds. A nondefault hop uses window-local FFT resampling and its own version.

```python
session04("development", approve="EXTRACT DEVELOPMENT")
session04("sealed-test", approve="SEAL TEST FEATURES")
```

The final-test cache lives under `embeddings/sealed-final-test/session04-<version>`. It contains frozen embeddings, baseline predictions, audio diagnostics and test provenance. Extraction decisions depend on verified media and the frozen split, and are independent of test truth. Test shards omit target arrays, positive labels and class support. The fitting reader rejects this root and any request for the test role. Treat the sealed folder as reserved until final evaluation. Current test storage isolation is enforced by directory, feature schema and loader checks. Drive permissions remain controlled by the account owner.

## Model and window contract

- BirdNET+ V3.0.1 Global 12K FP16 pruned ONNX, SHA-256 `feadeccc84feb021aeb9c51ec5288f6f5bd7065fe3773e2d48a69ea8a26b412a`. The exact release model and CSV match the publisher MD5s and both are pinned by SHA-256. The model is Apache 2.0, and the package is for private project use. The publisher's model license and acceptable-use guidance ship with it. [BirdNET+ V3.0.1 release](https://doi.org/10.5281/zenodo.24362980)
- The graph accepts float32 `input[batch,samples]`. The production configuration uses mono 32 kHz and 96,000 samples. `predictions[batch,11725]` is emitted by a Sigmoid operator. Scores are independent, uncalibrated values in [0,1]. The graph supplies `embeddings[batch,1280]` and the worker uses production L2 normalization.
- The baseline averages channels, mirrors production FFT resampling on 36-second reads, clips to [−1,1], and zero-pads the last three-second window. Start times use a 32 kHz integer grid. End times reflect actual valid media. Even very short, silent, clipped and annotation-flagged rows remain traceable. `audio_quality.usable` uses the production 0.5 s, variance and clipping rules. Raw audio and annotation truth never enter the same inference call.
- The complete prediction vocabulary, copied as `birdnet_vocabulary.csv`, has the original score index `ix`, stable BirdNET ID, scientific and common names, taxon group, iNaturalist ID and eBird code where available. It covers Aves 9,788, Insecta 802, Amphibia 649, Mammalia 419, Actinopterygii 35, Reptilia 15, Arachnida 1, and 16 environmental outputs. Prediction coverage records what the encoder can score and what the artifact retained. Recognition performance requires independent adjudicated data.

## Session 05 feature input

Open the completed `SholaSignal/embeddings/fit/session04-<version>` directory. `feature_config.json` identifies the encoder, preprocessing, model and vocabulary fingerprints, frozen session inputs, runtime, class orders, and score layout. `task_taxonomy.json` contains the frozen annotated vocabulary. `unknown_species.json` preserves the separate open-set policy and reserved taxa. Absence of an encoder or catalog match is an error and requires the correct artifacts.

```python
from training.features.storage import load_training, read_json

contract = read_json(fit_root / "feature_config.json")
bird_classes = contract["classes"]["western_ghats"]
for arrays, rows in load_training(fit_root, "western_ghats", "train"):
    X = arrays["embeddings"]
    y = arrays["targets"]
    mask = arrays["target_mask"]
    usable = [row["audio_quality"]["usable"] for row in rows]
    groups = [row["independence_group"] for row in rows]
```

Use `load_training(fit_root, "western_ghats", "validation")` for the fixed validation partition. Exhaust each iterator to complete the coverage check. Use `parent_recording_id` and `independence_group` for grouped operations, sampling and uncertainty. The source clip label inherits no location or timing evidence for ESC-50. Its biological categories, including frogs, insects, mammals and birds, remain eligible for later biological tasks. The 48 eligible ESC classes have target columns, and positive labels for the two lower-support categories are retained in metadata for audit.

| Array or record | Meaning |
| --- | --- |
| `embeddings` | Float32 `N × 1280`, L2-normalized. Diagnostics report zero norms and extrema. These are the head's input features. |
| `targets` and `target_mask` | Boolean `N × C` in the selected dataset's class order. Western Ghats uses every verified positive-duration interval overlap. Multiple positives can coexist. Unannotated pairs are masked out. ESC-50 uses positive-only weak clip labels for each derived window. |
| `bird_scores` | Float32 `N × 13` with original regional species scores. `regional_indices` aligns them with the full BirdNET vocabulary. |
| `top_indices`, `top_scores` | Five global biological predictions and raw scores. |
| `taxon_indices`, `taxon_scores` | 31 slots in total. `prediction_layout.taxon_slices` gives each animal group's half-open slice. Each group has up to five predictions. The Arachnida slice contains one. Raw rankings are independent of training labels. |
| `environment_scores` | All 16 environmental score columns, ordered by `prediction_layout.environment_indices`. |
| `rows.jsonl` | Aligned observation ID and parent, dataset/split, site or source, independence group, grid start, actual end and duration, hash, encoder/preprocessing IDs, quality flags, source flags and label scope. |

Session 05 needs an explicit strategy for learning from positive-only Western Ghats masks or independently adjudicated absence. A zero in `targets` with a false mask is unassessed. Quality and annotation flags remain available for preregistered exclusions. Do not use baseline scores, source metadata, or labels as embedding inputs.

## Storage and delivery

| Partition | Western Ghats | ESC-50 |
| --- | ---: | ---: |
| Train | 42,800 | 1,600 |
| Validation | 4,960 | 796 |
| Development, optional | 33,440 | 800 |
| Sealed test, optional | 9,440 | 794 |

The baseline train and validation cache has 50,156 windows. Embeddings alone use 256.8 MB. All aligned numeric arrays total about 278.5 MB before ZIP headers, compressed row metadata and the 8 MB vocabulary. Plan for roughly 290–320 MB of persistent Drive space for the fitting cache and at least 1 GiB of reported temporary and Drive free space. Optional development adds approximately 200 MB and sealed test approximately 65–75 MB. Colab free-space reports may differ from the user's Drive quota.

Each shard holds a single split and dataset and is staged on the Colab filesystem. Drive receives a verified ZIP and a fingerprint checkpoint through temporary files and replacement. Partially written or corrupt shards are retried. Each partition has a completion manifest with row identity checks, source coverage, shard SHA-256 values, mask support and diagnostics. Use one Colab runtime per destination version. The worker rejects concurrent runs in the same runtime.

After **EXTRACTION COMPLETE**, bring back the Drive copy of `shola_session04_results.zip`, **PILOT PASS** output, the exact fitting-cache version or folder, and any failures or resumed shard counts. The ZIP contains pilot timings, feature manifests, fingerprints, class support and extraction diagnostics. Embedding arrays stay in Drive. Download individual shard ZIPs through Drive or the notebook's optional download cell. [Local verification evidence](../../work/session04-local/shola_session04_local_verification.zip) covers only FieldPack development audio and the verified Session 03 manifests.

## Rebuild

From the project root, use the preserved [full Session 03 artifact](../../work/session03-full-3cf0f84f3bf979f2/shola_session03_results.zip) or pass its identical copy with `--session03`.

```powershell
$env:UV_CACHE_DIR = 'work/.uvcache'
uv run python -m training.features.packaging
uv run pytest --last-failed
uv run pytest
```

The build writes a deterministic support ZIP and updates both launcher and notebook pins. It includes only the pinned acoustic model, full original model vocabulary, compact Session 03 results, the Python modules needed to extract or reacquire, dependencies and publisher notices. Keep the package private.
