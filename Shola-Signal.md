# Shola Signal
## A five-case review desk for a field ecologist

**Ooty Hacks 2026, Mission 02.** Build a local app that helps an ecologist decide which unfamiliar signals merit a second field visit. The core experiment is whether five expert reviews recover more distinct withheld species than five low-confidence predictions. Five is a deliberately small demo budget, not an industry standard.

[Open the rehearsal guide](FieldPack/README.md) · [View the interface concept](Concept.png) · [Read the brief](PS2_BEYOND_THE_CANOPY.pdf)

## 1. What goes wrong in the field

**The human bottleneck is verification.** [Cole et al. (2022), p. 12](https://birdpop.org/docs/pubs/Cole%20et%20al%202022%20ARU.pdf#page=12) took about 30 minutes per species to check 100 detections. Applying that procedure to all 104 detected species would have required an estimated 52 person-hours in their study. This is context for a review tool, not a forecast of savings in Ooty. Ask an ecologist to compare two queues blind, time the reviews and record what they would investigate. No local interviews have been conducted.

**The local soundscape is hard.** [BirdCLEF 2024](https://ceur-ws.org/Vol-3740/paper-184.pdf) describes scarce examples for rare Western Ghats birds and overlapping calls. At 2.6–3.3 seconds in field recording 0001, two species have simultaneous expert labels. Forcing one winner discards a valid observation. The [Shola Sky Islands lab](https://www.skyisland.in/sholakili-song-diversity.html) studies variation even within an individual bird's repertoire. A novel sound can be a familiar animal.

**An annotation can look more convincing than its evidence.** I checked the version 1 [Western Ghats collection](https://zenodo.org/records/16881041). The downloaded [annotation table](work/annotation.csv) and [species lookup](work/species.csv) match the publisher's checksums. The following are independent counts on those CSVs, before deduplication.

| Finding | Interpretation for the prototype |
|---|---|
| 30,324 rows, 1,115 distinct filenames, 116 mapped codes | Count recordings separately from annotation rows. |
| 22 rows in 10 files use the unmapped code ???? | Keep these for exploration. They are unsuitable as confirmed unknown species. |
| 761 rows have equal start and end times | Flag them. They could reflect rounding. Retain them for review and exclude them from duration calculations. |
| 196 of 1,114 files with usable mapped intervals have at least one overlap between different species | Use multiple labels. This counts strictly positive time intersections after dropping unmapped and zero-duration intervals. Unlabelled sounds may also overlap. |
| 26 files form six groups with identical ordered sequences of time, frequency and code | Flag these groups before counting repeats or splitting data. Identical annotations alone establish neither identical recordings nor an annotation error. |

**The live opening.** At site 001 on 2 December 2018, files 0184, 0185 and 0186 have the same 14 annotation rows apart from filename. Compare their first unresolved interval, seconds 38.0–40.2. The audio in the published frequency range differs markedly.

| Start in IST | Audio excerpt | Spectrogram | Filtered mean level |
|---|---|---|---:|
| 13:20 | [0184](FieldPack/replay/0184.wav) | [View](FieldPack/replay/0184.png) | −30.9 dBFS |
| 13:30 | [0185](FieldPack/replay/0185.wav) | [View](FieldPack/replay/0185.png) | −53.9 dBFS |
| 13:50 | [0186](FieldPack/replay/0186.wav) | [View](FieldPack/replay/0186.png) | −57.6 dBFS |

Each preview spans 37–47 seconds. The first shows two conspicuous sequences of notes. The other two lack that clear pattern at the same scale. For the levels, take 2.2 seconds from 38 s in each original, apply FFmpeg highpass at 1543 Hz twice and lowpass at 3210 Hz twice, then volumedetect. These are digital levels after filtering, not measured sound pressure or species probabilities. The cause of the matching rows remains unresolved. Keep the first lead and mark the two others for verification.

## 2. Product decisions

[Perch](https://research.google/blog/how-ai-trained-on-birds-is-surfacing-underwater-mysteries/) already supports searching and learning from audio examples. [SpeciesNet](https://github.com/google/cameratrapai) covers camera recognition. [Research on temporal patterns](https://doi.org/10.1002/rse2.385) already uses repeated detections to help reject false positives. The contribution to demonstrate is an explicit decision about independence, how that changes a limited review queue, and an experiment in which the judge can remove evidence. Avoid claiming a first in the field.

**The review screen.** Show five rows on the left with one specific reason per row. The main area holds aligned spectrograms with a shared time cursor, the original clip and nearest alternatives. On the right show the image crop, capture time difference and habitat match when available. Show raw model score, reference similarity and supporting site-days separately. Use a small chart of reviewed detections per recorded hour by site and time. If effort is unknown show raw counts with coverage marked missing. No abundance estimate.

**Three controls make the argument.** Compare the nearest known example and nearest rain sample. Hide the camera to show what depends on it. Mark a group as known, noise or unresolved and restore it with undo. Save a review packet with original file, time offsets, nearest examples, model version, quality flags, observation history and the next check. Keep exact sensitive locations out of the public export.

**Decision table.** Apply it to each event or crop. A window may contain multiple events.

| Evidence | Output | What a reviewer sees |
|---|---|---|
| Adequate quality and a supported local class | Known | All supported labels and nearest references |
| Clear rain or blank scene without residual animal evidence | Background | Noise match or blank frame and reason |
| Clipped, faint, blurred, contradictory or insufficient evidence | Ambiguous | Failure reason and what would resolve it |
| Plausible biological signal far from the local references and unlike noise | Unfamiliar candidate | Representative, alternatives, independent repeats and contrary evidence |

A known bird can sing in rain. Never discard a whole window because its loudest component is rain. A clear, isolated observation remains eligible even without recurrence.

## 3. Laptop architecture

Use one Python 3.12 process with uv, Pydantic v2, SQLite and Streamlit. Cache model weights before the bonus round. Store embeddings as NumPy arrays keyed by file fingerprint, crop or time, preprocessing and model version. Recompute scores and ranks when the reference set changes. Keep the embeddings. The [BirdNET runtime guide](https://birdnet-team.github.io/birdnet/stable/get-started/choose-a-model.html) and [DINOv2 Small model card](https://huggingface.co/facebook/dinov2-small) describe the proposed encoders. These are recommendations, not installed or benchmarked models.

1. **Import.** Accept a folder plus optional CSV or JSON. Store source ID, content hash, modality, deployment, site, timestamp with timezone, habitat, effort, offset or bounding box, quality flags and links to raw data. Preserve missing values. Use dataset-prefixed site IDs. Deduplicate exact files, merge adjacent windows from a bout and group bursts from one camera trigger. Report rejected rows. Keep annotations outside the prediction path.
2. **Audio.** Use SoundFile or FFmpeg to decode, SciPy for spectral features, BirdNET 3.0 ONNX on CPU at 32 kHz with three-second windows. Start with no overlap for speed, then recheck promising sections with a 1.5 s hop. Use multiple label scores and embedding distances. For overlaps show separate time-frequency regions above the local spectral background. If the model cannot separate them, retain a mixture flag. Do not claim source separation. If weights fail, compare log-mel patches to labelled exemplars and disclose the reduced baseline.
3. **Images.** Use a manually selected crop for the first working path. Compare normalized DINOv2 Small features to local exemplars, including empty frames. Allow multiple crops per frame. DINOv2 supplies pretrained self-supervised features. Use the label-free features for clustering, not as a species vocabulary. If time allows, add MegaDetector for automatic boxes. Check blur, tiny subjects and night images separately. A low detector score alone cannot establish an empty frame.
4. **Open-set decision.** Within each modality, compute cosine distances to the nearest local exemplars by class and to backgrounds. Check separation from the runner-up on single-event examples. Use known validation examples to set a distance cutoff and a separate withheld class for tuning when available. Never tune on the final hidden species. If samples are scarce, label cutoffs provisional and show raw scores. Avoid fake percentage certainty.
5. **Cluster within modality.** Use cosine DBSCAN with min_samples 2 on deduplicated unfamiliar candidates. Tune radius from reviewed same/different example pairs. Choose the actual observation with the smallest total distance to its group as representative. Keep outliers for the single-observation slot. Check if each group tracks a single recorder or a fixed mechanical schedule. Count independent site-days only after reviewing suspect annotation matches.
6. **Link evidence.** Join only compatible deployment IDs and trustworthy clocks. Start with a configurable ±30 s window for synchronized sensors. Show the time offset. If the same supported taxon appears, increase evidence for presence at that site. If a deer appears beside a bird call, retain both as separate observations. If times are uncertain, show only site-level context. Never compare raw image and audio embeddings directly. Habitat can raise a review flag. It cannot veto an unexpected sighting. [Paired sensor research](https://www.sciencedirect.com/science/article/pii/S2351989418303573) explains their complementary coverage.
7. **Rank.** First exclude obvious background and withhold corrupt evidence. For repeated groups, sort by verified site-days capped at three, then separation from known examples, then quality. Use one representative per group. Reserve the fifth slot for the clearest isolated candidate. If fewer groups exist, fill the gaps with other distinct singletons. Never pad the queue. Make every comparison visible. A confirmed label proposes new neighbours for review without relabelling the archive.

## 4. The 24-hour build

The [event site](https://ootyhacks.hackhere.in/) specifies 24 hours and a twist at hour 12. The organizer dataset timing comes from your update. Count from kickoff. If already behind, preserve the hour-12 checkpoint and cut automatic image detection first.

| Hours | Person A or solo | Person B if available | Exit condition |
|---|---|---|---|
| 0–2 | Write import checks. Load one FLAC, rain and JPEG. Start weight downloads. | Build a local audio player and static case view. | A file opens with source and time. |
| 2–5 | Cache audio scores and embeddings. Add noise and ambiguity logic. | Implement reference crops, empty scene and camera gallery. | One real example per input type reaches the screen. |
| 5–8 | Group candidates, collapse repeats, add the singleton slot. | Build aligned spectrograms and nearest-example playback. | All three 018x files can be challenged side by side. |
| 8–10 | Add site and time matching, missing-data behavior and one staged sensor test. | Add hide-camera control and review export. | A mismatched image cannot name a call. |
| 10–12 | Freeze reference set, thresholds, model IDs and baseline. Save a working copy. | Rehearse offline and time a batch. | Existing demo still works after an unfamiliar import. |
| 12–14 | Inspect the bonus schema. Map it into the same records. | Check labels, clocks, class balance and bad files. | Report counts imported, excluded and unpaired. |
| 14–18 | Run a small representative batch, then expand within measured time. | Compare both queues and inspect failures. | Export a reproducible baseline comparison or unlabelled audit. |
| 18–21 | Fix the biggest observed failure. Stop adding features. | Add a reviewed trend chart and export the actual result. | One success and one honest failure are ready. |
| 21–24 | Run tests, restart offline, capture a backup screen recording and submit early. | Rehearse with sound and a silent fallback. | A clean restart can reproduce the demo. |

**Solo cut.** Use Streamlit alone. Start with manual image crops, a fixed five-row list, one trend chart and a CSV export. Skip a separate backend, training, maps, chatbot and automatic camera boxes. If a second person joins late, give them the bonus importer and evaluation.

## 5. Bonus round and scoring

* **First ten minutes.** Inventory extensions, schema, label vocabulary, missing times, durations and site IDs. Open a few files per type. Check the official evaluation unit and rules before deciding any split. Preserve the original files.
* **If labelled.** Respect supplied splits. Otherwise separate by original recording or burst and hold out sites or days where possible. Keep suspicious duplicate groups together. Set aside all examples of the hidden species from the reference and tuning pools. Suppress hidden names and aliases in both systems. The encoder may already know the species. This tests a local library gap.
* **If unlabelled.** Report coverage, unknown groups, quality exclusions, deduplication and rank changes when sensors disappear. Have a reviewer inspect five candidates and log disagreements. Keep measured accuracy confined to labelled tests. If features arrive without media, cluster compatible vectors separately and show missing playback.
* **If genuinely paired.** Compare audio alone, image alone and both for site-level presence. Shuffle image timestamps as a negative control. If links persist without plausible times, inspect the join. Without paired data, demonstrate the rule on a labelled simulation and avoid a fusion accuracy claim.

| Judging criterion | Evidence to put on screen |
|---|---|
| Known recognition | Multi-label macro F1 per modality with sample counts, plus the overlap example |
| Unknown detection | Unknown precision and recall, or average precision if there are enough labelled cases. Count noise and ambiguous false alarms separately. |
| Multimodal integration | Same deployment and clock check, disagreement example, sensor removal and timestamp shuffle |
| Noise and uncertainty | Compare clean clips with the same clips mixed with separate rain at +10 and 0 dB SNR. Count false unknowns on rain alone. |
| Cluster quality | Inspect nearest and farthest members. Report purity alongside coverage and singleton count on labelled groups. |
| Scientific reasoning | Replay the originals, show references and explain one rejected link. Separate model scores from review priority. |
| Function and innovation | Compare five equal-length plays per method, distinct hidden species recovered, wasted reviews and elapsed review time. |

Compare the same candidate pool in both methods. The baseline selects the lowest maximum known-class score. Use a second baseline with exact duplicates removed when possible. The proposed method picks representatives. Count a species once even if ten clips contain it. With only one hidden species, report hit@5 and rank of first hit. For several, report distinct species found out of the total present and known to be hidden. Do not claim generalization from the tiny rehearsal set.

## 6. Three-minute stage script

**0:00–0:30** Play the first two seconds of the 0184 pattern. “If you saw the same annotation in three recordings, would you send somebody back into the forest?” Reveal the three real spectrograms. “We checked the recordings. Only one clearly shows that pattern.”

**0:30–1:00** “An ecologist has time for five reviews. Which five deserve it?” Show the five-case list. Open the first case, then play the nearest known match and rain. Highlight the reason the system refuses to name it.

**1:00–1:35** Use a second, clearly marked simulation if genuine pairs are unavailable. “The camera caught a deer. Did the deer make this call?” Hide the camera. The acoustic label stays unresolved. Shift a supporting image outside the pairing window and show the site evidence change.

**1:35–2:20** Show the blind test. Reveal a withheld species only after showing its rank. Display both queues, the actual score and one mistake. If the method loses, explain the failure and keep the result visible.

**2:20–3:00** Return to 0184. Export the clip, the two weaker comparisons and a proposed check with a second recorder around 13:20 at site 001. “We still don't know what made this sound. We know exactly which recording to check next, and why.”

**Judge asks why a single rare call survives.** Point to the protected singleton slot. **Judge asks if this discovers new species.** Explain that unfamiliarity is relative to a library. An expert can investigate a dialect, device artefact or missed species. Formal identification requires additional evidence. **Judge asks how it scales.** Show measured seconds per input minute, cached embeddings and the size of the pending batch.
