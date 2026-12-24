# Shola Unified demo

From the project folder, double-click `Start-Shola-Unified.cmd`. Keep the window open and visit [Shola Unified](http://127.0.0.1:8888/). The launcher uses the existing local Python environment. Close the window to stop the server.

## Walkthrough

For a 45-second demo, [open the FieldPack raccoon](http://127.0.0.1:8888/surveys?check=1&survey=fieldpack-v4&event=bbfe86fc82ae43c1-0). Click **Run cross-check**. Compare the marked animal with the crop suggestions. Select **Audio** and run it again, then repeat with **Rain**. For a new recording, use **Import survey**, select a file and open **Cross-check**. The insect demo recording is in `Wildlife-Samples`. None of these checks change the original decisions.

### Evidence and limits

- YAMNet suggests sound types. On 16 positive ESC-50 fold 1 development clips, 14 showed an insect label in at least one window. All 10 rain windows showed interference and none showed an animal after ambiguous sounds were excluded from that summary. The raw rankings remain visible. This was tuned on development data. Interference can coexist with real calls.
- Nearby BirdNET+ windows raised top-five annotation agreement from 81 to 91 of 199 across six recordings, with 18 gains and 8 losses. Reproduce with `uv run python -m unified.compare`.
- SpeciesNet remains primary with 12/16 FieldPack category matches. MegaDetector plus SpeciesNet crops matched 10/16. A duplicated-photo test demonstrates separate boxes. Reliable animal counts have yet to be measured.
- CLIP comparisons are exploratory with 2/16 first-choice matches. On the external chital example, no box appeared and CLIP favored sambar. The full-frame SpeciesNet check favored waterbuck. Escalate conflicts for review. Verification of paired audiovisual gains still requires paired data.
- See `unified/second/*_results.json` for the tests and model sources. The additional models run locally on CPU. Keep this copy private and check model and dataset terms before sharing.

1. Start at **Overview** (/). Open **Surveys** (/surveys) to inspect the copied field pack or import a new survey.
2. Import media with an optional metadata CSV. Use unique filenames within the survey. Review observations and use undo to reverse a decision. Export the survey report when useful.
3. Select the completed imported survey and choose **Send to Discovery**. The first send can wait while Discovery prepares its local index. In **Discovery** (/discovery), inspect candidates, listen or view evidence, record a review, undo it, and download the report.
4. **Listen** (/listen) demonstrates measured audio comparisons. **Wildlife** (/wildlife) shows the field evidence and clock alignment controls.

Example CSV (match the media basename exactly; include a timezone for cross-site comparison):

```csv
Filename,Site,Timestamp
sample.wav,GH-01,2025-01-02T12:00:00+05:30
```

Keep filenames, site IDs and timestamps private when sharing exports. Reports can contain these fields. Local operation needs no external sharing or Colab.

## Limits and storage

- Sending accepts completed media surveys with up to 31 media files, 32 MB per file and 63 MB of media per batch. Discovery also enforces its own format, duration, storage and observation limits. Simulated drills and feature-only surveys cannot be sent.
- Duplicate content with conflicting site or time metadata is rejected. Filename collisions receive a prefix in Discovery. Original survey names and files are preserved.
- Surveys and reviews persist in `unified/local` (override with `SHOLA_UNIFIED_HOME`). Discovery uses `sprint/discovery/local` (override with `SHOLA_DISCOVERY_HOME`). The initial field pack result is copied only when absent. The original workspace remains available through `Start-Shola.cmd`.
- Trial results use saved evidence and masking. Open-set candidates and similarity scores are review aids and do not establish a new species. Simulated sensor drills illustrate behavior and are marked as simulations.

## Optional validation heads

The local baseline works offline. No real validation heads are included yet. For a future experiment, place `shola_validation_heads.zip` in `unified/models/` and refresh. The experimental audio view requires matching provenance and the pinned support bundle in `training/colab/shola_session04_bundle.zip`. It remains separate from the baseline. An absent or rejected archive leaves the baseline available.
