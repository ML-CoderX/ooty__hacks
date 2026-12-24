# Shola Signal 2.0

Shola Signal is a local biodiversity review desk for Ooty Hacks 2026, Mission 02, Beyond the Canopy. It helps an ecologist select unfamiliar observations for investigation and trace each recommendation back to its supporting media, alternatives, and uncertainty.

**Research question.** If an ecologist can investigate only five observations, can Shola Signal recover more genuinely unfamiliar biological signals than simpler selection strategies?

Start each session with [STATUS](STATUS.md), [HANDOFF](HANDOFF.md), [DECISIONS](DECISIONS.md), [DATASETS](DATASETS.md), and [RESULTS](RESULTS.md). The [baseline JSON](baseline_v1.json) contains machine-readable counts, methods, per-target predictions, and source hashes. The [mission brief](../../PS2_BEYOND_THE_CANOPY.pdf), [vision](../../Shola-Signal.md), [playbook](../../ORCHESTRATE.md), and [judge audit](../../JUDGE-AUDIT.md) provide historical context.

## What the mission requires

| Brief | Requirement |
| --- | --- |
| §§1–3 | Identify known species, detect unfamiliar biological patterns, prioritize review, and handle uncertainty using wildlife audio, imagery, signal features, noise recordings, taxonomy, and ecological metadata. |
| §4A–B | Integrate audio, images, and tables. Handle missing data, duplicates, and inconsistent annotations. Extract meaningful features, identify species, detect overlapping signals and multiple animals, distinguish noise, and handle degraded observations. |
| §4C–D | Combine acoustic, visual, and ecological evidence, handle conflicting and missing modalities, assess plausibility, learn representations from unlabelled observations, find recurring patterns, and distinguish biological similarity from artefacts. |
| §4E–F | Distinguish known, unfamiliar, environmental or false, and ambiguous observations. Explain confidence and scientific priorities using habitat, environment, and biodiversity patterns. |
| §§5–7 | Provide an interactive dashboard for predictions, audio and spectrograms, images, clusters, biodiversity/ecological trends, and review priorities. Judges assess recognition, novelty, multimodality, noise and uncertainty, clustering, scientific reasoning, function, and innovation. |

The five-case budget, offline laptop workflow, comparison desk, undo, cache and database choices, staged clock controls, specific encoders, and external dataset choices come from project design or this roadmap. The brief supplies functional criteria. The [vision](../../Shola-Signal.md) proposed Streamlit, SQLite, and medoid representatives. The current application uses FastAPI, per-survey JSON, and ranking-based representatives.

## Current architecture

- [app.py](../../app.py) serves a loopback FastAPI app. It imports supported media with optional CSV/JSON sidecars, uses unique basenames for metadata and SHA-256 for exact deduplication, and persists atomic per-survey JSON under `.shola/`. Metadata conflicts and exact repeated annotation sequences are surfaced. A metadata-only numbered-vector import clusters within each separate table.
- [analysis_core.py](../../analysis_core.py) and [engine.py](../../engine.py) run three pinned ONNX graphs on the CPU. Audio uses SoundFile, channel averaging, FFT resampling to 32 kHz if needed, and nonoverlapping three-second windows. SpeciesNet classifies full and left/right image views. DINOv2 supplies normalized image features. Separate within-modality cosine components and a rule-based five-case shortlist use raw scores and quality.
- [web/index.html](../../web/index.html), [desk.js](../../web/desk.js), [signals.mjs](../../web/signals.mjs), [style.css](../../web/style.css), and [field.css](../../web/field.css) present local playback and spectrograms, crops, patterns, scorecards, masked trials, and review actions. A metadata link test can expose agreement and conflict, or remove a simulated sensor.
- A process-local model singleton and an LRU for playback and plots avoid some repeat work. Saved JSON stores labels, scores, cluster summaries, links, and decisions, with local source paths used to reopen media. Embeddings are transient. Review actions persist a reversible event decision and do not train, recalibrate, change a reference library, or rerank. Exports omit internal source paths but include filenames and site identifiers.
- The [evaluation package](EVALUATION.md) reads prediction records independently of the live app. Its historical FieldPack report checks the frozen development baseline. Its future interfaces cover recognition, discovery, novelty, paired conditions, clustering, uncertainty and split validation.

## Target architecture

1. Use the frozen BirdNET+ encoder across its complete multi-taxon vocabulary. Treat the 13-species Western Ghats head as a regional specialist in the broader wildlife system. Extract the first baseline before comparing Google Perch. Train the regional and environmental heads in their later sessions.
2. Evaluate MegaDetector or a compatible instance detector, SpeciesNet for taxonomy, and DINOv2 for visual similarity. Verify multiple animals and empty scenes with suitable annotations.
3. Build synchronized audiovisual experiments with confirmed pairing provenance, single-modality baselines, conflict and missing-modality tests, and separate field-domain validation.
4. Calibrate open-set decisions with distinct validation and final unknown classes. Combine verified reference libraries, ecological and geographic evidence, and human review without suppressing unexpected credible observations.
5. Persist versioned embeddings, improve clustering and review ranking, and support reversible reference changes. Train and extract primarily in Colab when available, retain compact artifacts on Drive, and deploy pinned ONNX inference on local CPU. Evaluate all claims independently.

## Roadmap

| Session | Scope |
| --- | --- |
| 01 | Project memory and scientific baseline |
| 02 | Fair scientific evaluation framework, complete |
| 03 | Dataset acquisition and independent splits. Full Colab audit and manifest validation verified. Closed-set progression approved. |
| 04 | [Multi-taxon acoustic embedding extraction](COLAB_SESSION_04.md). 04A local delivery verified. User-run Colab pilot and feature extraction pending. |
| 05 | Western Ghats species classifier training |
| 06 | Environmental sound classifier training |
| 07 | Calibrated open-set recognition |
| 08 | Camera-trap visual intelligence |
| 09 | Genuine paired audiovisual dataset preparation |
| 10 | Multimodal fusion model training |
| 11 | Ecological intelligence |
| 12 | Clustering and discovery ranking |
| 13 | Offline application integration |
| 14 | Human feedback and explainability |
| 15 | Final independent evaluation and judge preparation |

## Scientific success and constraints

Predefine the candidate pool, review budget, units of independence, baselines, and success criteria before evaluation. Compare paired methods on the same held-out queries with matched review budgets and candidate pools. Publish candidate coverage and the behavior of full-system baselines using different eligibility. Measure Hit@5, first-hit rank, wasted reviews, and independent species, recording, and site recovery. Quantify uncertainty at the recording or deployment level when support allows. Report outcomes separately for annotated known signals, withheld classes, environmental controls, ambiguous inputs, and missing sensors.

A scientifically defensible win is improved recovery of independently verified unfamiliar biological evidence at the five-review budget on independent data, with the comparison, uncertainty, and failure modes disclosed. Report null or adverse results. The FieldPack is development evidence. Recognition metrics against source labels measure agreement. An unfamiliar observation is a lead for review. A confirmed new species would require evidence and taxonomic work outside this project.

Preserve original media, survey results, and review provenance. Keep candidate truth out of inference and ranking, keep final observations out of training, and separate validation unknown classes from final unknown classes. Use grouped splits and duplicate audits. Keep raw model scores, calibrated confidence, ecological plausibility, and review priority as separately inspectable values. Unannotated audio may contain biology. Comparisons depend on data and calibration, independently of parameter count.

At the start of every session, inspect the actual checkout and instructions, resolve scope with `$grill-me` before implementation, and use `$tdd` for executable features. Use uv and pytest for Python, and run `uv run pytest --last-failed` after changes plus applicable regression checks. Use Context7 for library/API documentation and Firecrawl for external verification. At completion update this memory, record verification and uncertainties, and use `$handoff`. Move to the next numbered session only when requested.
