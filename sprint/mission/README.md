# Discovery desk · Judge walkthrough

Open the preview and select **Discovery**. The FieldPack survey contains 846 observations, including 446 unfamiliar observations in 369 candidate groups. Three candidate groups span multiple files. These are review leads, and separate files may contain the same encounter.

1. Use **Candidates**, **All**, **Recurring**, **Single source**, and **References** to filter the registry. Select a list entry or map point to inspect its evidence.
2. Play the recording or inspect the camera image. Use **Example** to switch observations. Estimated audio layers are exploratory components, not identified callers. Nearby context links require matching sites and timestamps within 30 seconds.
3. Choose **Add reference**, **Mark known**, or **Mark noise** after expert review. Review impact shows before and after counts. **Undo last review** reverses the latest decision.
4. **Download report** exports the current survey. **Add evidence** imports supported media and metadata for analysis.

## Files

- [FieldPack-report.md](FieldPack-report.md) is the original survey report with no expert reviews.
- [FieldPack-registry.json](FieldPack-registry.json) contains the matching summary, counts, candidate groups and their observation metadata.

## Import metadata

Use a CSV with filenames matching the imported media. Include a timezone offset in each ISO timestamp and use the same site and a matching time window for related audio and images.

```csv
filename,site,timestamp,habitat
recording.wav,Site-A,2025-06-01T06:30:00+05:30,forest
camera.jpg,Site-A,2025-06-01T06:30:15+05:30,forest
```

The example illustrates formatting only. Missing or conflicting metadata prevents reliable context links. Shared annotations are flagged and excluded from strong review propagation. Similarity scores are uncalibrated review aids and cannot establish a species or independent encounter.
