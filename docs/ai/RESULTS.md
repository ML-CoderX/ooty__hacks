# Acoustic extraction and FieldPack baseline

Session 04A locally verified the pinned BirdNET+ V3.0.1 graph and original vocabulary, checked the full Session 03 release, and reproduced the protected FieldPack historical reports byte-for-byte. All 42 protected input hashes matched. The separate opt-in CPU replay regenerated all ten historical queues. On two original development clips and synthetic silence, score and embedding deltas against production inference and between batch and individual inference were zero. Maximum observed L2 norm error was about `6e-8`. The train and validation media pilot and full feature cache require user-run Colab execution. [Session 04 procedure and feature contract](COLAB_SESSION_04.md)

# FieldPack v4 scientific baseline

The [Session 02 evaluation](reports/fieldpack-v4-evaluation-v1.md) independently recomputes counts, eligibility and ranking metrics from frozen rows and source metadata. It reproduced every checked Session 01 value and per-target selection order. The original results below and [baseline_v1.json](baseline_v1.json) are preserved. The default evaluation scores saved Shola ranked IDs as a historical replay. The separate CPU integration regenerated those rankings for all ten targets.

**Retrospective development audit.** The frozen [survey](../../.shola/fieldpack-v4/result.json), [source code](../../analysis_core.py), and checksummed [machine-readable report](baseline_v1.json) identify the exact inputs. The audit uses saved scores, metadata and outputs, independently joins the source annotation intervals, and regenerates BirdNET+ embeddings on CPU for clustering and replay. No labelled field holdout, expert reannotation, or paired field performance was measured.

## A. Acoustic recognition

**Cohort.** 830 windows from 14 audio files. Nine Western Ghats FLACs account for 820 windows and five rain clips account for 10. The three flagged Western Ghats files contribute 300 windows. Excluding them leaves 530 audio windows, of which 520 are Western Ghats. There are 265 windows with any stored annotation, 202 after flag exclusion. Requiring at least one mapped code leaves 235 and 199, respectively. The 199 have six recordings and five filename-derived site IDs. Across all audio, 314 windows were accepted (`known`), including 269 in the unflagged pool and 90 in the unflagged mapped cohort.

| Cohort | Windows | Top-1 | Top-5 | Accepted | Accepted top-1 | Accepted top-5 | Unfamiliar |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Unflagged mapped-labelled | 199 | 39/199 (19.6%) | 81/199 (40.7%) | 90 | 35/90 (38.9%) | 58/90 (64.4%) | 92 |
| Single mapped label, unflagged | 139 | 13/139 (9.4%) | 41/139 (29.5%) | 48 | 12/48 (25.0%) | 23/48 (47.9%) | 81 |
| Multiple mapped labels, unflagged | 60 | 26/60 (43.3%) | 40/60 (66.7%) | 42 | 23/42 (54.8%) | 35/42 (83.3%) | 11 |
| Mapped-labelled, including flagged files | 235 | 46/235 (19.6%) | 93/235 (39.6%) | 101 | 40/101 (39.6%) | 64/101 (63.4%) | 114 |

**Definition.** Use positive-duration intersection between the model window and an original time-frequency annotation, plus deduplicate by code within each window. Remove `????` or empty codes from mapped truth. Agreement means any retained truth code appears in the first 1 or 5 predictions. It measures annotation agreement and can reward a window with multiple labels even when some true labels are missed. Accepted-only agreement is conditioned on selection. Multilabel and single-label outcomes have different species composition and numbers of chances to match. Thirty-three unflagged windows have genuinely overlapping differently labelled annotation intervals, while 60 have two or more mapped labels anywhere in the window. The inference multiple-suggestion rule fires on 63 total audio windows, including 61 unflagged. It does not demonstrate acoustic separation.

| Species | Support windows | Distinct files / sites / site-days | Top-1 / top-5 correct | Accepted support | Accepted correct top-1 / top-5 | Unfamiliar |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Malabar Whistling-Thrush (`mawthr1`) | 137 | 5 / 5 / 5 | 10 / 29 | 55 | 7 / 16 | 74 |
| Gray-headed Canary-Flycatcher (`gyhcaf1`) | 73 | 1 / 1 / 1 | 29 / 52 | 54 | 28 / 43 | 10 |
| Greenish Warbler (`grewar3`) | 11 | 1 / 1 / 1 | 0 / 7 | 11 | 0 / 7 | 0 |
| Palani Laughingthrush (`kerlau2`) | 9 | 2 / 1 / 2 | 0 / 2 | 3 | 0 / 0 | 4 |
| Nilgiri Flowerpecker (`plaflo1`) | 8 | 1 / 1 / 1 | 0 / 0 | 0 | 0 / 0 | 6 |
| Plum-headed Parakeet (`plhpar1`) | 8 | 1 / 1 / 1 | 0 / 0 | 2 | 0 / 0 | 4 |
| Crimson-backed Sunbird (`crbsun2`) | 7 | 1 / 1 / 1 | 0 / 1 | 3 | 0 / 1 | 4 |
| Red-whiskered Bulbul (`rewbul`) | 7 | 1 / 1 / 1 | 0 / 2 | 5 | 0 / 2 | 1 |
| Large-billed Leaf Warbler (`lblwar1`) | 6 | 2 / 2 / 2 | 0 / 0 | 2 | 0 / 0 | 2 |
| Yellow-browed Bulbul (`yebbul3`) | 6 | 1 / 1 / 1 | 0 / 0 | 2 | 0 / 0 | 4 |
| Black-and-orange Flycatcher (`barfly1`) | 3 | 1 / 1 / 1 | 0 / 0 | 2 | 0 / 0 | 1 |
| Orange-headed Thrush (`orhthr1`) | 2 | 1 / 1 / 1 | 0 / 0 | 1 | 0 / 0 | 1 |

Per-species correctness requires the specific code, so rows can share windows. Site and site-day labels derive from metadata or filenames. Independent deployments and individuals cannot be inferred solely from these counts. Gray-headed Canary-Flycatcher contributes 73 windows from a single file. Positive agreement and error rates depend heavily on such recordings. Unannotated windows may contain birds or other biology. Window-level accuracy over all 830 audio windows cannot be established.

**Inference.** Decode with SoundFile, average to mono, FFT-resample to 32 kHz when needed, clip to [−1, 1], read in 36-second batches, and zero-pad the final three-second block. BirdNET+ consumes float32 waveform batches (`input`, 96,000 samples/window at runtime) and returns 11,725 raw label scores plus 1,280-dimensional L2-normalized embeddings. Store five highest non-background predictions rounded to five decimals and the maximal environment-group score rounded to four. Quality is a clipped spectral crest heuristic. A usable window has ≥0.5 s duration, standard deviation >0.0004 and <5% near clipping. Decision order is unusable → ambiguous, score ≥0.35 → known, environment max ≥0.55 or (quality <0.32 and score <0.06) → background, otherwise score <0.25 with quality ≥0.45 and environment max <0.35 → unfamiliar, else ambiguous. The environment score shares the same model output vocabulary. Neither score nor quality is a calibrated probability.

## B. Camera recognition

16 frames, 12 correct top categories (75.0%). `Northern Raccoon` matches raccoon and `Blank` matches empty. There were **11 known, 3 ambiguous, 0 unfamiliar, and 2 backgrounds**. All 11 known were correct within these four supplied categories. An empty image labelled Human at high score counted as a background decision and as a category mismatch.

| Category | Correct top | Known / ambiguous / unfamiliar / background | Top suggestions |
| --- | ---: | ---: | --- |
| bobcat | 3/4 | 3 / 1 / 0 / 0 | Bobcat × 3, Blank × 1 |
| coyote | 4/4 | 4 / 0 / 0 / 0 | Coyote × 4 |
| empty | 1/4 | 0 / 2 / 0 / 2 | Bobcat × 1, Rabbit And Hare Family × 1, Human × 1, Blank × 1 |
| raccoon | 4/4 | 4 / 0 / 0 / 0 | Northern Raccoon × 4 |

Image handling applies EXIF orientation and RGB conversion. SpeciesNet uses a center-height crop with height `max(int(.7*h), h-400, 1)`, bilinear 480×480 resizing, and an RGB float32 NHWC batch scaled to [0, 1]. The `image` input produces 2,498 logits. Apply softmax and save the best three. Score each left/right half separately with the same classifier. DINOv2 uses a bicubic center-fit to 224×224, ImageNet normalization, and float32 NCHW input. Its normalized CLS vector has 384 dimensions. A grayscale second-difference variance is the clarity heuristic. At clarity >10, top score <0.25 means unfamiliar and ≥0.80 means known, except Blank/Vehicle/Human which are background. Other cases are ambiguous.

All 16 images had two half-frame inferences and **zero** met the rule that both sides score ≥0.80 on a non-background class. These passes provide no animal boxes or validated counts. Stored quality saturates at 1 for **16/16**, so the saved quality cannot rank their sharpness. The snapshot does not include uncapped clarity, multi-animal truth, or matched challenge conditions for assessing blur, occlusion or subject size. Coyotes are outside the demo's suggested reference set and in SpeciesNet's vocabulary. The model accepted all four as Coyote.

## C. Environmental recognition

Five ESC fold-1 rain recordings yield 10 windows. **7 background, 3 ambiguous, 0 unfamiliar, 0 known.** All are development controls. Rain quality ranges from 0.012 to 0.447 (median 0.158), with zero saturated. Audio quality saturates at 1 in 653/830 overall (78.7%), all of these in Western Ghats audio (653/820, 79.6%). The rain cohort is insufficient to measure independent noise resilience or performance when birds vocalize over rain.

The model's 16 environment-routing labels are Aircraft, Boat, Chainsaw, Engine, Explosion, Fireworks, Gun, Hammer, Motor vehicle, Power tool, Sawing, Siren, Train and Vehicle horn (Anthropogenic), Fire (Geophony), and Music (Music). There is no Rain, Wind, or explicit insect-noise class in that routing list. BirdNET+ does contain biological insect labels. Winning environment scores on rain are Engine ×3, Motor vehicle ×2, Music ×2, Boat ×1, Explosion ×1 and Fire ×1. The evaluated outcomes are routing decisions. Specific environmental class accuracy and false rejections of mixed biology/noise remain unmeasured.

## D. Masked-label discovery ranking

The original trial chooses supported eBird codes with ≥5 labelled unflagged windows, in descending support, up to 20. The data yields ten targets. Mask one taxon code at a time in the raw non-background prediction list, recompute the four-way decision, and reform audio unfamiliar components. Use the saved record order to break tied scores. A hit means the target's source annotation overlaps any of five reviewed windows. Background waste counts windows routed to background after masking. An eligible positive is a window with the target in its truth, and a single window may be positive for multiple targets.

| Method | Eligible pool | Target hits / 10 | Background reviews / 50 |
| --- | --- | ---: | ---: |
| Shola rank | Exact post-mask unfamiliar pool | 2 | 0 |
| Original lowest raw score | All 530 unflagged audio windows, including rain | 0 | 37 |
| Lowest score excluding background | All 522 unflagged windows that do not route to background | 2 | 0 |
| Lowest score, matched pool | Exact post-mask unfamiliar pool | 5 | 0 |
| Lowest score, recording diversity | Exact post-mask unfamiliar pool, first window per file before additional windows | 2 | 0 |
| Uniform random without replacement | Exact post-mask unfamiliar pool | 2.023 expected | 0 |

The raw baseline spends **47/50** reviews on ESC rain material, inclusive of ambiguous as well as background windows. Fixed-review conditional comparisons show no Hit@5 advantage for Shola over the diversity rule, and the same-pool lowest-score baseline recovers more target trials. Hide/drop-one label behavior never establishes a generalization advantage.

Each deterministic cell has **eligible / positive · Hit@5 · first-hit rank within budget · background reviews**. Random cells use **eligible / positive · exact hit probability displayed rounded · expected first-hit rank conditional on a hit · expected background reviews**. A dash means no hit or rank undefined.

| Target | Shola | Raw | No background | Matched pool | Recording diversity | Random matched pool |
| --- | --- | --- | --- | --- | --- | --- |
| `mawthr1` | 213/77 · 1 · 1 · 0 | 530/137 · 0 · — · 4 | 522/137 · 1 · 3 · 0 | 213/77 · 1 · 2 · 0 | 213/77 · 1 · 2 · 0 | 213/77 · 89.7% · 2.18 · 0 |
| `gyhcaf1` | 236/34 · 1 · 3 · 0 | 530/73 · 0 · — · 3 | 522/73 · 1 · 4 · 0 | 236/34 · 1 · 3 · 0 | 236/34 · 1 · 2 · 0 | 236/34 · 54.4% · 2.70 · 0 |
| `grewar3` | 214/0 · 0 · — · 0 | 530/11 · 0 · — · 2 | 522/11 · 0 · — · 0 | 214/0 · 0 · — · 0 | 214/0 · 0 · — · 0 | 214/0 · 0.0% · — · 0 |
| `kerlau2` | 207/4 · 0 · — · 0 | 530/9 · 0 · — · 4 | 522/9 · 0 · — · 0 | 207/4 · 0 · — · 0 | 207/4 · 0 · — · 0 | 207/4 · 9.4% · 2.97 · 0 |
| `plaflo1` | 211/6 · 0 · — · 0 | 530/8 · 0 · — · 4 | 522/8 · 0 · — · 0 | 211/6 · 0 · — · 0 | 211/6 · 0 · — · 0 | 211/6 · 13.6% · 2.95 · 0 |
| `plhpar1` | 207/4 · 0 · — · 0 | 530/8 · 0 · — · 4 | 522/8 · 0 · — · 0 | 207/4 · 0 · — · 0 | 207/4 · 0 · — · 0 | 207/4 · 9.4% · 2.97 · 0 |
| `rewbul` | 207/1 · 0 · — · 0 | 530/7 · 0 · — · 4 | 522/7 · 0 · — · 0 | 207/1 · 0 · — · 0 | 207/1 · 0 · — · 0 | 207/1 · 2.4% · 3.00 · 0 |
| `crbsun2` | 207/4 · 0 · — · 0 | 530/7 · 0 · — · 4 | 522/7 · 0 · — · 0 | 207/4 · 1 · 5 · 0 | 207/4 · 0 · — · 0 | 207/4 · 9.4% · 2.97 · 0 |
| `yebbul3` | 207/4 · 0 · — · 0 | 530/6 · 0 · — · 4 | 522/6 · 0 · — · 0 | 207/4 · 1 · 5 · 0 | 207/4 · 0 · — · 0 | 207/4 · 9.4% · 2.97 · 0 |
| `lblwar1` | 208/2 · 0 · — · 0 | 530/6 · 0 · — · 4 | 522/6 · 0 · — · 0 | 208/2 · 1 · 5 · 0 | 208/2 · 0 · — · 0 | 208/2 · 4.8% · 2.99 · 0 |

**Dependence across trials.** Shola first hits thrush in 0336 at 141 s and flycatcher in 0001 at 99 s. Its second thrush hit, 0001 at 9 s, shares a recording with the flycatcher hit but is a different window. The non-background baseline first hits thrush in 0314 at 75 s and flycatcher in 0001 at 99 s, with no cross-target file reuse among its successes. The matched-pool lowest-score baseline uses 0314 at **228 s** for all three added targets (`crbsun2`, `yebbul3`, `lblwar1`), and 0314 at 75 s for its first thrush hit. All four therefore share a recording. The diverse baseline also reuses 0001 across successful target trials via two different windows. These dependencies matter when counting independent discoveries. No random trial was drawn. For N eligible, K positive and b = min(5, N), exact hit probability is 1 − C(N−K,b)/C(N,b); summing probabilities gives expected hits without an independence assumption. The JSON includes exact fractions, full first-hit distributions within budget, reviewed IDs and cross-trial reuse.

**Check of the masking claim.** Each trial code occurs exactly once in the local 11,725-row label map. Removing that entry cannot erase all of the saved top five. The best remaining saved candidate has the same rounded score as the maximum after full-output masking, because an omitted candidate could never score above every retained top-five entry. The audit compared each of 10 masks across 530 unflagged windows against full ONNX output after excluding the same environmental groups. There were **0/5,300** mismatches at five decimal places. The masked maximum differed from the original maximum in 81 cases. The audit also found zero saved-vs-regenerated differences in original top-one score, top-five code order or rounded background max across 830 audio windows. The argument is about a maximum. Dropping a label can leave only four stored alternatives, and reconstructing a complete masked top five, an unrounded score, or normalized probabilities requires additional outputs. If no stored predictions survived a future multi-class mask, the top-five cache alone would not recover the maximum.

**Interpretation.** The current masked-label experiment hides a prediction output while keeping the encoder and pretrained knowledge. A downstream held-out species design excludes targets from the trained local head/gallery and threshold fitting, with evaluation on independent recordings, while pretraining may still recognize them. A genuinely unseen-to-model species claim requires evidence that the relevant model and reference training omitted the species, with disjoint tuning species and independent labelled observations. Available model provenance cannot establish that here. New call types and unidentified sounds can also come from known species.

## E. Unfamiliar clustering and review order

446 unfamiliar events, all acoustic. There are 13 repeating components covering 137 windows and 309 singletons. Flagged files contribute 239 unfamiliar windows, including 28 in repeating groups and 211 singletons. Eight repeating components have only flagged members. Flagged members still participate in geometry and may influence representation and rank. They do not provide site-day credit or enter the masked trial cohort.

| Group | Windows | Files × count | Eligible site-days | Flagged | Mean cosine | Pairs ≥0.81 |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| A01 | 4 | 0184 × 1, 0185 × 3 | 0 | 4 | 0.7894 | 3/6 |
| A02 | 4 | 0185 × 3, 0186 × 1 | 0 | 4 | 0.7955 | 3/6 |
| A03 | 2 | 0185 × 2 | 0 | 2 | 0.8119 | 1/1 |
| A04 | 3 | 0185 × 3 | 0 | 3 | 0.7902 | 2/3 |
| A05 | 5 | 0185 × 3, 0186 × 2 | 0 | 5 | 0.7508 | 4/10 |
| A06 | 3 | 0185 × 2, 0186 × 1 | 0 | 3 | 0.8208 | 2/3 |
| A07 | 7 | 0186 × 1, 0265 × 6 | 1 | 1 | 0.7737 | 7/21 |
| A08 | 2 | 0186 × 2 | 0 | 2 | 0.8122 | 1/1 |
| A09 | 4 | 0186 × 4 | 0 | 4 | 0.8114 | 5/6 |
| A10 | 2 | 0265 × 2 | 1 | 0 | 0.8656 | 1/1 |
| A12 | 95 | 0314 × 43, 0336 × 52 | 2 | 0 | 0.6865 | 670/4465 |
| A13 | 4 | 0314 × 4 | 1 | 0 | 0.8146 | 4/6 |
| A15 | 2 | 0336 × 2 | 1 | 0 | 0.8706 | 1/1 |

Audio connects normalized embeddings at cosine ≥0.81 and images at ≥0.76. These are connected components (DBSCAN with min_samples 2 including self), so distant members can be joined by intermediate neighbours. Cohesion is average cosine across all distinct member pairs. Recomputed audio component membership matches all saved groups. Seven groups use one recording each. A12 joins 43 windows from 0314 and 52 from 0336 across two site-days. It includes 52 windows overlapping thrush annotations, four overlapping Nilgiri Flowerpecker and one overlapping Plum-headed Parakeet. Its mean is 0.6865, minimum pair cosine ≈0.364, and only 670/4,465 pairs clear the neighbour cutoff. These figures show chaining and two-file dependence. Without curated cluster truth, purity, biological coherence and the influence of equipment or habitat cannot be isolated.

The main queue ranks by capped eligible site-day count (cap 3), then quality minus score, in descending order. It keeps the first ranked member of each group, puts each recording's first representative before repeated recordings, and replaces slot five with the first singleton if none already appears. The ranked member is not a centroid/medoid. A12's displayed queue representative is 0336 at 141 s. The Patterns view also shows the first saved member per source file for comparisons, which can differ from the queue representative. Nearest known/background observations are same-modality, score-defined references computed within the survey, with no expert gallery or learned reference updates.

## F. Multimodal association

There are **0 genuine paired observations and 0 links** in FieldPack. The backend links different modalities only at identical, non-empty site IDs with both timestamps offset-aware and ≤30 s apart. Audio event time is file capture time plus window-start offset. Western Ghats filenames can supply site and IST. Caltech location IDs and timestamps are retained from the manifest, with no timezone inferred. The saved pack has zero habitat or checklist entries.

The frontend recomputes temporal links and uses the closest remaining match. It surfaces habitat mismatch for two provided, differing strings, matching/different common names for two known predictions, or context only otherwise. The clock-shift and hide controls alter displayed associations, leaving stored logits, decisions, clusters and links unchanged. An unavailable second sensor leaves single-modality analysis. There is no learned fusion, source identity model, habitat veto, or measured paired gain.

The [drill snapshot](../../.shola/pairing-drill/result.json) is a simulation with one audio source and one independent image, assigned site SIM-01 with a four-second start-time separation. Four windows from that audio source each link to the same image, giving four displayed event edges from one staged source pair. One repeated file was deduplicated and a corrupt input was surfaced. The drill verifies link control behavior. It cannot validate multimodal recognition.

## Reproduce the audit

1. Verify the SHA-256 values in [baseline_v1.json](baseline_v1.json). Use the saved survey as input and resolve media under FieldPack by basename and content hash. Never reimport into the saved run to reproduce this report. Source paths in the original snapshot are local-only and omitted from the portable report.
2. Load the snapshot's `rows` and the FieldPack annotation CSV. Compare positive-duration overlaps to saved `truth` sets and use `flag` plus mapped labels for denominators. Group by actual species code and content key, and count distinct nonempty site/site-day metadata. For images use `category` and the two aliases above. Read `models/labels.csv` for the environment-group vocabulary.
3. Recreate the 36 s batches in each source file with `analysis_core.read_audio`, pad to blocks of 96,000 samples, and run `Engine.listen` on CPU. Align using file hash and start seconds. Keep raw scores and embeddings in memory. Recompute decisions and maximum scores with the thresholds above. For the full-output mask, exclude the environment labels and every local label-map row matching the target code before taking the maximum and rounding to five decimals.
4. For each saved trial target in order, start from unflagged audio in original saved order. Recompute score and decision. Use fresh cosine graph components on its unfamiliar subset, deduplicated site-day support, and the queue rule above. Keep ranking ties stable. For each lowest-score comparator apply the documented eligibility, preserve source row order on ties, and draw no more than five. Recording diversity is a stable first-per-hash pass followed by remaining observations in original confidence order. For random, the first-hit rank probability at r is C(N−r,K−1)/C(N,K), defined as zero where impossible. Compare IDs and per-review hits to the saved historical trials. The independent Shola and original baseline rankings matched for all ten.
5. Confirm repeating groups by comparing component member-ID sets, without relying on sequential group names. Use direct cosine pairs and exclude diagonal elements for cohesion. Count links once from the audio side. Keep the simulated run separate.

The JSON uses null for quantities without observations or where a deterministic value does not apply. It is a frozen development record. Future experiments record the analysis version, dataset manifest and split hashes, independent units, taxonomy and unknown policy, source and model IDs, hardware/runtime, thresholds and tuning set, comparator/pool definitions, exclusions and sample sizes, scores, scores' uncertainty, and per-target/group outcomes. Retain an explicit final test registry and report failures as measured.
