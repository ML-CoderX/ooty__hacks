# Session 04A handoff for Colab and master review

Use the [Session 04 guide](COLAB_SESSION_04.md) to paste the launcher below Cell 11 in the current Session 03 Colab CPU runtime. Reuse its media and mounted Drive. Local verification passed. The active Colab pilot and full extraction remain pending. Bring back the compact results ZIP, the pilot verdict and timings, and the exact fitting-cache version. Preserve the complete multi-taxon vocabulary and the separately reserved test and open-set evidence. Session 05 should use the documented fit loader and decide how it will handle positive-only truth before training.

## Archived Session 03A local handoff

The [Session 03 Colab guide](COLAB_SESSION_03.md) documents acquisition, the locally verified fixes for the download callback and pilot state, and the completed full release. The master approved closed-set progression. Open-set readiness still needs independent support.

## Archived Session 02 handoff for Session 03

Session 02 passed. Start with [STATUS](STATUS.md), the [evaluation guide](EVALUATION.md), the [protocol](protocols/evaluation-v1.md) and the [manifest contract](protocols/manifest-v1.md). The [historical report](reports/fieldpack-v4-evaluation-v1.md) and its [JSON](reports/fieldpack-v4-evaluation-v1.json) reproduce the frozen development results. The CLI reports zero disagreements and does not load inference libraries. An opt-in CPU test regenerated all ten Shola queues against the saved survey.

At five reviews Shola hit 2/10 targets, matched low confidence hit 5/10 and the recording-diverse comparator hit 2/10. Exact random expectation was 2.023250401493407/10. Three matched low-confidence targets used the same multiply labelled window and four used its parent recording. Use independent recording or site groups when testing a generalization claim. FieldPack supplies zero verified audio–visual pairs and only development annotations, so define held-out cohorts and paired provenance before interpreting novelty, noise or fusion performance.

On authorization for Session 03, follow [DATASETS](DATASETS.md) and inventory selected sources, licenses, parent identifiers, split provenance, aliases and possible leakage from FieldPack and pretraining. Build and validate the actual manifests. Keep validation unknown taxa disjoint from the final unknown set and quarantine related assets together. Record official benchmark policies explicitly. Use `$grill-me` before implementation, `$tdd` for feature work and `$handoff` before session end.

## Archived Session 01 handoff for Session 02

Read [MASTER](MASTER.md), [STATUS](STATUS.md), [DECISIONS](DECISIONS.md), [DATASETS](DATASETS.md), [RESULTS](RESULTS.md), and [baseline_v1.json](baseline_v1.json). Then inspect [analysis_core.py](../../analysis_core.py), [engine.py](../../engine.py), [the masked-trial tests](../../tests/test_trials.py), and the pinned [FieldPack v4 snapshot](../../.shola/fieldpack-v4/result.json).

Session 01 established persistent project memory and measured the development baseline. Preserve the saved surveys and review decisions, models, FieldPack originals, current UI, and normal offline application entry points. There is no Git metadata in this workspace. Use the hashes and exact saved identifiers for regression checks.

The ranking comparison changes materially with candidate eligibility. The original raw lowest-score method is 0/10, Shola 2/10, matched-pool lowest-score 5/10 and recording-diverse lowest-score 2/10. Three matched-pool hits share one multiply-labelled window. Exact random expectation is 2.023 targets out of ten. The masked maximum was correct at stored precision, but masking represents post-hoc label suppression, with no evidence of unseen-to-model generalization. There are zero real pairs. Quality saturates in the development pack, and A12 shows chaining. [RESULTS](RESULTS.md) has denominators, audited IDs, and per-target data.

## Exact starting point

In a separately authorized Session 02 turn, use the baseline's saved rows as a read-only fixture. First agree on the evaluator's public interface and independent units. Specify frozen original and matched-pool methods, the recording-diverse definition and tie rules, eligibility and positive counts, background cost, exact random probabilities, and aggregation of shared windows and recordings. Freeze the role of FieldPack as development data. Define future split validation for recording/site groups and disjoint validation/final unknown classes before any new dataset or training work. Use a test-first fixture with a shared multiply-labelled window and divergent candidate pools, then reproduce the Session 01 counts. Keep the production application and results intact.

Suggested skills for Session 02 are `$grill-me` to stress-test protocol decisions, `$tdd` for the evaluator's confirmed seam, and `$handoff` to preserve outcomes. Use Context7 for library APIs if needed and Firecrawl for external evidence. Update project memory at completion.
