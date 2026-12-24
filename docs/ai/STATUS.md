# Project status

## Session 04A local delivery complete

The [Session 04 guide](COLAB_SESSION_04.md) links the private support ZIP, launcher for the active Session 03 notebook and standalone notebook. The frozen BirdNET+ audio worker, shard recovery, split protections, multi-taxon predictions and fitting loader passed local verification. The active-runtime Colab pilot, fit cache and runtime results ZIP are pending. Classifier training awaits the completed cache and master review.

## Session 03 full Colab audit verified

The full Session 03 results ZIP passed independent SHA-256 and manifest checks. Western Ghats has 1,115 recordings and 79.065895 hours. ESC-50 has 2,000 recordings. The verified release supports closed-set progression for 13 regional bird classes and 48 ESC-50 categories. Open-set readiness remains pending and the reserved taxa remain protected. The earlier local metadata pilot is provisional. See the [Session 03 guide](COLAB_SESSION_03.md) for the two regression fixes and rebuilding the support files.

The strict validator checks aliases and all co-occurring labels against unknown and held-out policies. The Session 04A Python suite recorded 79 passes and two skips. The JavaScript signal and tour tests and syntax checks passed. The historical reports reproduced byte-for-byte with zero disagreements.

## Session 02 complete

The standalone [evaluation framework](EVALUATION.md), [protocol v1](protocols/evaluation-v1.md) and [manifest contract](protocols/manifest-v1.md) are ready. The [FieldPack report](reports/fieldpack-v4-evaluation-v1.md) reproduces the checked Session 01 counts and selected IDs with zero disagreements. Both report formats reproduced byte-for-byte. The opt-in CPU integration regenerated the five-slot Shola queues for all ten targets. The held-out and paired interfaces have deterministic tests and await independent data.

The [handoff](HANDOFF.md) records the current session and preserves the Session 02 context below it.

Verification on Windows with Python 3.13 returned 41 passing Python tests and two skips by default. The full run with real FieldPack inference enabled returned 42 passes and one skip. Windows application control blocked the optional scikit-learn reference import. The required hand-calculated metric cases passed. JavaScript signal and tour checks passed. All 42 Session 01 protected-input SHA-256 values matched after the work, and the frozen baseline file also matched its pre-session hash. No dependencies were added.

## Session 01 complete

Session 01 established the project memory and the FieldPack v4 development audit. The [baseline](RESULTS.md) remains available beside the live survey and demo.

The workspace contains a working offline FastAPI application with BirdNET+, SpeciesNet, DINOv2, local review/export, and an explicitly simulated sensor drill. The assessment found no existing trained regional or environmental head, automated instance detector, trained fusion, persistent embeddings, calibrated open-set evaluation, or reviewer-verified reference updates. Production behavior, source assets and saved runs were preserved.

The largest scientific blocker is the absence of a manifest for independently held-out, expert-scored observations and genuinely paired field observations. Remaining data and licensing constraints are in [DATASETS](DATASETS.md). The priority is to specify a fair review-budget protocol and grouping before acquiring or training.

## Environment and storage

| Item | Verified locally |
| --- | --- |
| Interpreter and tools | Project Python 3.13.17, uv 0.13.5, pytest 9.2.0, Node v24.21.0 |
| Declared runtime | FastAPI, Uvicorn, Pydantic v2, python-multipart, Pillow, NumPy, SoundFile, ONNX Runtime |
| Declared development | pytest and HTTPX |
| Selected installed versions | FastAPI 0.168.3, Uvicorn 0.58.0, Pydantic 2.14.4, python-multipart 0.0.37, Pillow 13.0.0, NumPy 2.5.5, SoundFile 0.14.0, ONNX Runtime 1.32.0, HTTPX 0.29.0 |
| CPU and RAM | Intel Core Ultra 5 135U, 14 logical processors visible. Windows reported 16,597,598,208 bytes physical RAM (15.46 GiB) and about 1.53 GiB available at inspection. |
| Graphics | Windows registry identified Intel Graphics. No CUDA-capable adapter was verified, and application inference uses CPUExecutionProvider. Shared graphics memory is not dedicated VRAM. |
| Disk | System drive had 51,438,788,608 bytes free (47.91 GiB) at inspection. Existing FieldPack 90.05 MB, models and maps 217.30 MB, saved runs 3.34 MB, `work/` 750.50 MB including 534.65 MB existing uv cache, and `.venv/` 298.54 MB. Values are rounded decimal sizes except where GiB is marked. |
| Git state | No Git repository found from the workspace root and no root `.git` entry. Branch and diff status are unavailable. Protected-input hashes give an independent preservation check. |

| Local artifact | Exact bytes | Role |
| --- | ---: | --- |
| `models/bird.onnx` | 72,317,224 | BirdNET+ graph, 1,280 embedding dimensions and 11,725 label scores |
| `models/labels.csv` | 8,007,144 | BirdNET+ label/taxon map |
| `models/species.onnx` | 112,297,037 | SpeciesNet graph, 2,498 logits |
| `models/species.txt` | 255,693 | SpeciesNet label map |
| `models/dino.onnx` | 24,427,763 | DINOv2 graph, 384-dimensional CLS embedding |

**Storage estimates.** Use vector count × dimension × bytes per element before manifest, index, and cache overhead. Three-second nonoverlapping windows over 79 hours give approximately 94,800 acoustic vectors and 485 MB float32 (243 MB float16). Round-up at individual file boundaries and the additional recording duration raise the actual count. Use ~0.51 GB of float32 for 100,000 vectors, or ~1.02 GB for 200,000 windows with denser overlap. Full float32 outputs for 94,800 windows across 11,725 labels would add about 4.45 GB. 243,100 image vectors at 384 dimensions would be about 373 MB float32 before separate crops. Float16 is an option to verify for threshold, ranking, and retrieval parity. These estimates exclude duplicated view/crop representations, cache versions, augmented media, labels and raw assets.

Stage the labelled Western Ghats archive (9.5 GB) with space for both archive and extraction, plus scratch. Staging the 40.3 GB unlabelled archive together with labelled assets would consume nearly all current free space before extraction. The full Caltech and MammAlps archives exceed current free space. SSW60 compressed plus extracted also exceeds it. A later session should prioritize subset/streaming options or use remote staging. The laptop is suitable for offline CPU testing of the current models. Full-corpus extraction and training throughput, memory peaks, Colab quotas/GPU availability, and any speedups are unmeasured.

The intended plan is Colab for primary extraction/training as available, Google Drive for compact persistent manifests, embeddings, configuration and model checkpoints, and ONNX Runtime CPU for local use. A friend's GTX 1660 Ti laptop with a presumed 6 GB of VRAM is an unverified backup. Confirm the exact GPU, driver/runtime, RAM, and storage before planning around it. Perform a bounded throughput and memory pilot before scheduling training.

## Recent verification

- The Python suite ran with the existing environment and offline/no-sync settings. `uv run pytest --last-failed` and `uv run pytest` each reported 20 passed and one upstream Starlette TestClient deprecation warning. Node syntax check and both existing JavaScript test scripts passed.
- The [baseline JSON](baseline_v1.json) and cross-references were checked. The saved FieldPack results, production code and assets, models and test source matched their audit fingerprints.
- Independently reproduced 10/10 saved masked ranking orders and 10/10 original baseline orders. Full-output masking agreed with cached maxima at the saved precision for all 5,300 checks.
