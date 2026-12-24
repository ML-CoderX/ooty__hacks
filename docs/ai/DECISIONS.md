# Architecture and scientific decisions

## Confirmed for this program

| Decision | Rationale and trade-off |
| --- | --- |
| Preserve the existing app and improve it incrementally. | The working offline review workflow remains available while each AI change can be evaluated in isolation. The initial evaluation work belongs outside live application behavior. |
| Use FieldPack and its saved survey as a pinned development fixture. | It is reproducible and useful for regressions, but curated examples and tuned thresholds prevent independent performance claims. Preserve the survey and existing human reviews. |
| Keep the five-review budget fixed for the primary comparison. | This makes reviewer time explicit. Report full-system eligibility alongside ablations and rankers evaluated on precisely matched pools. Retain a random baseline with an exact probability when possible. |
| Group by parent asset, then enforce independence at deployment/site or camera/video event as applicable. | Window splits, re-encoded assets, adjacent bursts, copied annotation sequences, or repeated unknown calls can inflate performance. Use normalized taxon IDs to prevent aliases crossing known/unknown partitions. Where support is thin, disclose exclusions and measure uncertainty at the independent unit. |
| Partition train, tuning/calibration, and final evaluation before training. | Freeze manifests and checksums. Reserve disjoint unknown taxa for validation and final evaluation. Protect final labels from model fitting, reference updates, threshold choice, candidate selection, and repeated exploratory tuning. Downstream class exclusion gives a different claim from encoder-level unfamiliarity. |
| Keep source domains distinct and pair only synchronized observations with verified provenance. | The Western Ghats audio and US camera frames have unrelated capture histories. Site and timestamps are contextual metadata. SSW60/MammAlps provide possible controlled audiovisual experiments, with geographic and capture-domain limits. |
| Deploy offline against pinned artifacts with local CPU support. | Record model and label-map hashes, preprocessing and inference versions, runtime requirements, and representative CPU resource measurements. Keep import, playback, review, and export usable offline. An optional GPU path can accelerate extraction or training. |
| Separate four outcomes and their evidence. | Distinguish known, unfamiliar, ambiguous, and background. Preserve raw scores, uncertainty/calibration, ecological plausibility, and review priority as separate fields. Treat unknown and ecological conflicts as reviewable evidence. Do not use pseudo-labels as expert truth. |
| Preserve acoustic recognition across the complete BirdNET+ wildlife vocabulary. | Keep complete frozen embeddings, global biological top five, up to five predictions per animal group, 16 environmental scores, and the 13 regional baseline scores. Stable BirdNET identifiers and the original vocabulary order preserve labels without eBird codes. |
| Use Session 03's verified positive evidence and frozen splits for acoustic feature storage. | Unannotated species pairs remain unassessed. ESC clip labels are weak positives and retain biological categories. Restrict fit access to train and validation. An optional sealed test cache omits truth and uses the identical frozen waveform and model contract. |

## Proposals to verify

- Compare BirdNET+ and Perch with identical downstream splits, heads, and budgets. Choose using held-out agreement, calibration, robustness, extraction time, artifact size, local CPU latency, licensing, and pretraining-overlap risk. Keep a simple baseline.
- Train multi-label regional and environmental heads on curated inputs. An annotated call may coexist with noise or other calls. Include known co-occurrence and held-out noise controls and audit label completeness.
- Test detector-assisted crops against full-frame and simple region baselines. Evaluate actual instance counts and boxes. Train fusion only with validated pairs, benchmark audio-only and visual-only controls, and test missing, corrupted, and contradictory inputs.
- Store compact, versioned embeddings keyed by content hash, time/crop, encoder, and preprocessing. A separate reviewer-verified gallery should support provenance, rollbacks, and explicit recomputation. Storage, index format, score calibration, and any schema migration remain design choices.
- Validate clusters with annotated same/different examples across sensors and recordings. Compare graph thresholds, alternative clustering and representatives, and review ranking ablations. Require evidence that gains survive recording/site diversity and controlled noise.

## Session 02 evaluation decisions

- Use source annotation overlaps, a frozen target budget and the original row-order tie break for historical scoring. Score saved Shola queues by ID. Regenerate them only in the opt-in CPU test. Future candidate rankings must be supplied on declared matched pools.
- Require assessed negatives and explicit decision sets for classifier error counts. Retain nulls for unavailable metrics. Treat recording, deployment, site, camera burst and recording event as alternative units of independence according to the sampling design.
- Use exact matched-pool random probabilities without drawing queues. Report successful window and recording reuse even when target hit counts rise. Use equal-unit paired bootstrap estimates when independent support permits.
- Keep preprocessing statistics in training, calibration and novelty thresholds in validation, and scoring in the final partition. Official benchmark assignments and independent site holdouts have separate policy settings. See the [protocol](protocols/evaluation-v1.md) and [manifest contract](protocols/manifest-v1.md).

## Session 03A preparation decisions

- Gate closed-set and open-set data readiness independently. Let verified closed-set preparation support Session 04 after master review. Reserve open-set candidates and all related groups from downstream training, reference construction and closed-set calibration.
- Use whole recording parents and Western Ghats site groups as the available spatial partition. Treat device and deployment independence as unresolved. Preserve quarantine and development provenance and keep any positive duration separate from the original questionable annotation rows.
- Preserve ESC-50 official fold numbers and Freesound identities, and maintain a custom role mapping for the leakage-controlled experiment. Admit only categories with support across independent source groups. Keep all source clips in the audit ledger.
- Validate pinned publisher content without materializing the full datasets locally. The portable notebook defaults to metadata-only execution. Freeze the full manifest hashes only after the actual user-run audit and review.

## Alternatives ruled out for scientific claims

Random window splits from the same recording, pairing files by shared species name, masking an output name and calling it an unseen species test, treating all low-confidence or unannotated windows as biological unknowns or noise, using singleton exceptions to change evaluation denominators retroactively, and reporting uncalibrated values as probabilities all compromise the interpretation. Preserve the original application heuristic as a historical comparison. See [RESULTS](RESULTS.md) for observed baseline failure modes.
