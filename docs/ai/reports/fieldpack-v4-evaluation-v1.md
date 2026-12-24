# FieldPack v4 evaluation v1

Shola uses a historical replay of the saved ranked IDs on frozen development data.

Protocol evaluation-v1. Dataset fieldpack-v4.

Combined SHA-256 7d22133288105900ddfa5c88a3449ad0ce80c713a5dd75805605b98b129988d2.

Predictions from BirdNET+ 3.0 FP16 pruned, SpeciesNet 4.0.3b + DINOv2 Small.

## Recognition, controls and clusters

| Measurement | Value |
| --- | ---: |
| Audio windows | 830 |
| Unflagged mapped audio | 199 |
| Accepted labelled audio | 90 |
| Audio top-1 and top-5 agreement | 39/199 and 81/199 |
| Accepted audio top-1 and top-5 | 35/90 and 58/90 |
| Labelled audio routed unfamiliar | 92/199 |
| Camera top-category agreement | 12/16 |
| Actual rain windows | 10 |
| Rain background / ambiguous / unfamiliar | 7 / 3 / 0 |
| Unfamiliar / repeating groups / singletons | 446 / 13 / 309 |
| Verified audiovisual pairs | 0 |

Labelled audio covers 6 recordings and 5 filename-derived sites. The camera subset covers 16 trigger sequences across 6 locations.

## Discovery at five reviews

| Method | Candidate pool and order | Hits / targets | Rain | Background | Ambiguous |
| --- | --- | ---: | ---: | ---: | ---: |
| Shola historical replay | post-mask unfamiliar pool, saved ranked IDs from the historical five-slot queue | 2/10 | 0 | 0 | 0 |
| Raw lowest confidence | all unflagged audio, ascending post-mask maximum score including rain | 0/10 | 47 | 37 | 10 |
| Lowest confidence excluding background | unflagged audio excluding post-mask background | 2/10 | 18 | 0 | 18 |
| Lowest confidence on matched pool | post-mask unfamiliar pool, ascending post-mask maximum score | 5/10 | 0 | 0 | 0 |
| Recording-diverse lowest confidence on matched pool | same unfamiliar pool, first window per parent recording, then remaining windows | 2/10 | 0 | 0 | 0 |
| Uniform random on matched pool | uniform without replacement from the same unfamiliar pool, exact expectation | 2.023250 expected/10 | 0 | 0 | 0 |

Raw lowest confidence reviewed 47 actual rain windows, including 10 routed ambiguous. Predicted background accounted for 37 reviews.

Each deterministic cell shows eligible / positive · first-hit rank. Random cells show hit probability.

| Target | Shola | Raw | No background | Matched | Recording-diverse | Random |
| --- | --- | --- | --- | --- | --- | --- |
| mawthr1 | 213/77 · 1 | 530/137 · — | 522/137 · 3 | 213/77 · 2 | 213/77 · 2 | 213/77 · 89.7% |
| gyhcaf1 | 236/34 · 3 | 530/73 · — | 522/73 · 4 | 236/34 · 3 | 236/34 · 2 | 236/34 · 54.4% |
| grewar3 | 214/0 · — | 530/11 · — | 522/11 · — | 214/0 · — | 214/0 · — | 214/0 · 0.0% |
| kerlau2 | 207/4 · — | 530/9 · — | 522/9 · — | 207/4 · — | 207/4 · — | 207/4 · 9.4% |
| plaflo1 | 211/6 · — | 530/8 · — | 522/8 · — | 211/6 · — | 211/6 · — | 211/6 · 13.6% |
| plhpar1 | 207/4 · — | 530/8 · — | 522/8 · — | 207/4 · — | 207/4 · — | 207/4 · 9.4% |
| rewbul | 207/1 · — | 530/7 · — | 522/7 · — | 207/1 · — | 207/1 · — | 207/1 · 2.4% |
| crbsun2 | 207/4 · — | 530/7 · — | 522/7 · — | 207/4 · 5 | 207/4 · — | 207/4 · 9.4% |
| yebbul3 | 207/4 · — | 530/6 · — | 522/6 · — | 207/4 · 5 | 207/4 · — | 207/4 · 9.4% |
| lblwar1 | 208/2 · — | 530/6 · — | 522/6 · — | 208/2 · 5 | 208/2 · — | 208/2 · 4.8% |

### Successful windows reused across targets

- Lowest confidence on matched pool reused 495a525fee6589ac-228 for crbsun2, lblwar1, yebbul3.

### Successful recordings reused across targets

- Shola historical replay reused WGH_0001_001_20181128_065000.flac for gyhcaf1, mawthr1.
- Lowest confidence on matched pool reused WGH_0314_003_20201212_163500.flac for crbsun2, lblwar1, mawthr1, yebbul3.
- Recording-diverse lowest confidence on matched pool reused WGH_0001_001_20181128_065000.flac for gyhcaf1, mawthr1.

## Scientific limitations

- Source annotation agreement is descriptive development evidence.
- Post-hoc masking leaves encoder and pretraining exposure unchanged.
- Multiple target trials can report successes on the same window or recording.
- Rounded saved scores are used for historical comparators.

The post-mask routing cutoffs are the original uncalibrated production heuristics. The JSON records the numeric cutoffs, cohort exclusions, pool fingerprints and full reviewed IDs.

## Unavailable historical measurements

- **Audio full classifier metrics.** Incomplete source negatives and only five saved ranks, without complete class decisions or scores.
- **Camera full classifier metrics.** Only the three saved ranks and source categories are evaluated here, without full-vocabulary decisions and scores.
- **Genuine open set.** The historical experiment masks output codes after inference and provides no independent verified unknown labels.
- **Noise robustness.** Rain-only controls provide routing counts without paired clean and SNR conditions.
- **Field fusion.** Camera and audio have unrelated capture provenance and no verified paired events.
- **Cluster geometry.** Saved rows have component assignments and rounded cohesion, without embeddings or direct-neighbour edges.
- **Cluster species purity.** Source intervals are incomplete and do not verify the signal that drives a group.
- **Post mask group diversity.** Target-specific component members were not saved.
- **Historical ranking regeneration.** Target-specific embeddings are required. The default command scores saved ranked IDs.
- **Field uncertainty.** The curated development set has six unflagged labelled recordings and no established independent deployment sample.

## Regression and reproduction

Every checked metric and per-target deterministic selection order matches the frozen Session 01 baseline.

    uv run python -m training.evaluation
