# Running the evaluation

The [frozen protocol](protocols/evaluation-v1.md) defines cohorts, independent units, masks, scoring and exclusions. The [FieldPack JSON](reports/fieldpack-v4-evaluation-v1.json) and [readable report](reports/fieldpack-v4-evaluation-v1.md) are historical development evidence. Use the [manifest contract](protocols/manifest-v1.md) for future independent evaluation.

Session 03 activates the strict manifest policy described in the [manifest contract](protocols/manifest-v1.md). [Colab preparation](COLAB_SESSION_03.md) verifies input archives and validates all co-occurring taxonomic labels and declared fit IDs before use.

The [Session 04 feature contract](COLAB_SESSION_04.md) preserves the frozen grouping and includes positive-only masks. Per-taxon prediction counts describe retained model outputs. Report recognition only against independently supported truth under the evaluation protocol. Session 04A reproduced the historical reports byte-for-byte in an ignored local directory.

## Historical FieldPack report

Run from the project root with the frozen survey and metadata in place.

```powershell
uv run python -m training.evaluation
uv run python -m training.evaluation --budgets 1 3 5 10 --output work/evaluation-sensitivity
```

The default command writes versioned JSON and Markdown under `docs/ai/reports`. It scores saved ranked IDs for Shola against recomputed reference overlaps. The remaining rankings and the exact random expectation are calculated from input rows. The report command reads the old baseline only to compare output and exits with status 1 on a disagreement. Its normal path needs neither model inference nor a running application. Budget five is always included in the sensitivity output. Shola entries above five are unavailable because the saved queue stops at five.

To check the actual ranker separately, opt in to CPU inference on the original local FLAC and rain WAV files. This regenerates embeddings and reruns the original ranker in memory.

```powershell
$env:SHOLA_REGENERATE_FIELDPACK = '1'
uv run pytest tests/evaluation/test_real_replay.py
Remove-Item Env:SHOLA_REGENERATE_FIELDPACK
```

If uv needs a writable cache in this Windows workspace, use `$env:UV_CACHE_DIR = 'work/uv-cache'`. The evaluator adds no packages.

## Interfaces for future predictions

Import these directly from `training.evaluation` submodules. Deserialize prediction JSON into the named records and retain manifest IDs on every record. Metric functions return ordinary Python dictionaries and lists, using null when serialized for unsupported results.

| Module | Entry point | Required evidence |
| --- | --- | --- |
| `classification` | `evaluate_classification(Recognition rows, classes, mode=...)` | Supply ordered ranks for top-k. Supply an explicit `predicted` set for TP/FP/FN and a complete score per assessed class for AP. `mask` names judged classes, including judged negatives. Omitting it scores only positive class pairs. `mode` is `single` or `multilabel`. |
| `discovery` | `evaluate_trial(Candidate rows, target, budget=...)`, `summarize_trials`, `mask_target_confidence` | Use one row per eligible observation across comparator pools. Declare target-level assessment even for negatives. An empty `assessed_labels` is incomplete. An explicit null declares the whole target vocabulary assessed under the study endpoint. The FieldPack endpoint counts annotation hits. Externally produced rankings can pass `shola_pool_ids` to require exact matched eligibility. Per-method pool hashes audit identity. |
| `novelty` | `select_threshold`, `evaluate_novelty` | Use verified four-outcome truth, an explicit score direction, and a validated split. Pass a validation manifest fingerprint to threshold selection. Frozen operating-point metrics can use the threshold while the four-outcome confusion matrix describes supplied decisions. Recording effort must cover the same evaluated scope and avoid overlapping time. |
| `robustness` | `evaluate_noise`, `evaluate_fusion` | Use `ConditionResult` per sample with the same higher-is-better metric across conditions. Use matched clean IDs for `snr_10`, `snr_0`, and `snr_minus_5`. Supply separate verified negative IDs for `noise_only`. Fusion requires `PairedCapture` with synchronized event provenance and condition rows on the exact same pair IDs. Negative and missing-sensor controls are separately scored. The stronger-modality comparison uses common complete cases. |
| `clustering` | `evaluate_clustering(ClusterMember rows, representatives=..., edges=...)` | Supply memberships, reviewed label sets, capture provenance, and optional nonzero embedding vectors. Pass explicit undirected neighbour edges from the declared clustering rule for density. |
| `splits` | `validate_manifest` | Validate a complete split manifest, canonical alias map, declared held-out taxa, dataset policies and fitting audit. Treat returned issues as blocking before training or final scoring. |
| `uncertainty` | `bootstrap_units(UnitOutcome rows, comparator=..., unit_type=...)` | Use whole independent-unit IDs. For paired comparisons use matching sample and unit IDs. The point estimate is the equal-unit mean, with the percentile interval based on whole-unit draws. |

The FieldPack report leaves generalization, independently verified open-set performance, paired SNR and fusion effects, species purity, and independent uncertainty unavailable. The future APIs are tested on deterministic fixtures pending suitable data.
