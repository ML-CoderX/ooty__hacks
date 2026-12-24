# Session 03A Colab guide

The [notebook](../../training/notebooks/01_prepare_data.ipynb) and [support ZIP](../../training/colab/shola_session03_bundle.zip) support reproduction and recovery. The full Colab run completed and the master session accepted its closed-set readiness. Its [verified full results ZIP](../../work/session03-full-3cf0f84f3bf979f2/shola_session03_results.zip) has SHA-256 `3cf0f84f3bf979f215b601ef4dc4f49aa34d10af9bdc32555c26f268f347db3a`. The earlier local metadata pilot is separate. For the next user-run stage, use the [Session 04 launcher](COLAB_SESSION_04.md) and reuse the existing audio.

Session 04A fixed two Session 03 regressions. The archive download callback validates ZIP paths and structure. Extracted ESC release verification checks the WAV inventory, all pinned audio blobs, the metadata CSV and license. Notebook Cell 01 initializes the full-run state so Cells 01, 02, 03, 04, 10 and 11 can export the pilot directly. The rebuilt support ZIP has SHA-256 `adbbeaa903a9cd6e905812c5f62c8394ca5fe713a74e4aa33b46e5e7493dfcb7`, also pinned in the notebook.

## Run the metadata pilot

1. Open [Google Colab](https://colab.research.google.com/). In **File → Upload notebook**, select `01_prepare_data.ipynb`. Click **Connect** and keep the default CPU runtime. Each numbered section has a code cell with a ▶ button at its left.
2. Run **01**. Use Python 3.12 or newer. The cell reports runtime, RAM and disk. The pilot needs 1 GiB of free temporary storage and 0.5 GiB of available RAM.
3. Run **02**, click **Choose Files**, and choose `shola_session03_bundle.zip`. Wait for **BUNDLE VERIFIED**. The notebook checks the ZIP's pinned SHA-256 and its internal manifest before importing any support code.
4. Run **03** with `USE_DRIVE = False` if you want a browser download. If you prefer Drive, set `USE_DRIVE = True`, run **03** and approve Colab's prompt yourself. The project folder is `MyDrive/SholaSignal`. Compact files are saved in content-addressed subfolders of `manifests`, `reports`, `metadata` and `artifacts`. A full run can also persist compact inventory checkpoints there.
5. Run **04**. Wait for **PILOT PASS**. **PILOT FAIL** means that the pilot must be repaired before acquisition. Default settings in **05** leave full acquisition disabled.
6. To save just the pilot, go directly to **10** and **11**. For an explicit browser download, set `DOWNLOAD_RESULTS = True` in **10**. The printed ZIP path is also available in the Colab **Files** panel. A pilot ZIP uses the same name as the full ZIP and states `provisional: true` in its reports.

## Run the full audit

A fresh runtime should start with 25 GiB free temporary storage and at least 1 GiB available RAM. The two downloads are about 10.1 GB combined before extraction. The notebook checks actual ZIP member sizes again before extracting. CPU is sufficient. Colab can disconnect while downloading or decoding.

1. After **PILOT PASS**, edit **05** and run it with the following settings.

   ```python
   PILOT_ONLY = False
   DOWNLOAD_FULL_DATA = True
   SAVE_RAW_ARCHIVES_TO_DRIVE = False
   CONFIRMATION = "DOWNLOAD LABELLED DATA"
   ```

   Wait for **FULL RUN ENABLED**. Keep the raw-archive setting at `False` unless you want approximately 10 GB of raw ZIPs on Drive and have already enabled Drive. Default **Run all** settings cannot start acquisition.

2. Run **06**. It displays download progress and prints **ARCHIVES VERIFIED** after source and archive checks. For an interruption, rerun **06** in the same runtime. Western Ghats resume requires a matching HTTP range response. A full response restarts the file. ESC-50 downloads a fresh stream on retry, then checks the ZIP structure and pinned publisher blobs.
3. If download access is blocked, get the official ZIP through the links below. In Colab’s **Files** panel, use **Upload to session storage** and put one or both files in a folder such as `/content/shola_uploads`. Name them `soundscape_data.zip` and `ESC-50.zip`. Set `ARCHIVE_UPLOAD_FOLDER = "/content/shola_uploads"` in **06** and rerun. Colab may limit very large browser uploads. Both routes apply the same publisher integrity checks. The supplied Western Ghats archive can be checked offline against the published size and MD5.
4. Run **07** until you see **MEDIA INVENTORY COMPLETE**. Rerun it after an interruption in the same runtime. Checkpoints reuse a prior audio decode only when the file SHA-256 and decoder versions match. If the archive member and extracted bytes disagree, start in a fresh runtime and rerun **01–07**.
5. Run **08** to prepare the split, then **09** to validate it. Read any listed violations. **10** exports a compact ZIP and reruns validation on the serialized manifests. **11** prints the verdict and separately reports open-set readiness.
6. Bring `shola_session03_results.zip` and the four verdicts from **11** back to the master session. Include any acquisition errors or blocked readiness outcome. Keep a copy of the full ZIP even if the pilot ZIP used the same filename.

| Notebook verdict | Evidence |
| --- | --- |
| PILOT PASS | Pinned metadata, schema and grouping checks, and packaged smoke tests passed. |
| FULL DATA AUDIT PASS | Both publisher archives were verified, actual media were inventoried, archive membership reconciled, and blocking discrepancies resolved or quarantined. |
| MANIFEST VALIDATION PASS | Actual media records passed the split contract. Provisional rows are ineligible for this verdict. |
| READY FOR SESSION 04 | The verified closed-set data meet the support and leakage gates. Open-set support is reported independently. |

## Publisher versions and attribution

- **Western Ghats Soundscapes v1** is CC BY 4.0. Credit Vijay Ramesh, Stefan Kahl and coauthors and cite DOI `10.5281/zenodo.16881041`. The record lists `soundscape_data.zip` at 9,492,839,299 bytes with MD5 `9e11b69283678cd426d267a598c667e2`. Metadata files are `annotation.csv`, `species.csv`, `recording_location.txt` and `description.pdf`. The larger unlabelled archive is excluded. [Publisher record](https://zenodo.org/records/16881041) · [Publisher file checksums](https://zenodo.org/api/records/16881041)
- **ESC-50 WAV version** is pinned to commit `33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6`. The official pinned audio tree contains 2,000 blob hashes. The pipeline verifies the WAVs, metadata CSV and attribution file against those pins and records the observed ZIP SHA-256. Credit Karol J. Piczak and the Freesound contributors from the per-clip license. The full corpus is CC BY–NC 3.0 and the ESC-10 subset is CC BY 3.0. Cite DOI `10.1145/2733373.2806390`. [Pinned repository](https://github.com/karolpiczak/ESC-50/tree/33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6) · [Pinned archive](https://codeload.github.com/karolpiczak/ESC-50/zip/33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6) · [Per-clip attribution](https://github.com/karolpiczak/ESC-50/blob/33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6/LICENSE)

## Local evidence and split feasibility

The Western Ghats CSVs match the publisher checksums. They contain 30,324 annotations for 1,115 recordings, 116 mapped species and 45 filename site codes. The historical index contains 1,093 entries and omits 22 annotation filenames. These omissions are provisional. The audit found 761 zero-duration rows, 22 unmapped rows, 22 repeated rows after the first occurrence and six repeated annotation sequences spanning 26 recordings. The published description says kHz, while the CSV headers say Hz and values span 40–13,047. The pipeline uses Hz and checks the bounds against each recording’s measured sample rate. Filename times use publisher-stated IST, UTC+05:30. The location text names Kodaikanal and Valparai and provides approximate regional coordinates. No per-site device or deployment map is available. The full media audit measures duration, sample rate, channel count, file and decoded PCM hashes and interval bounds. It does not infer background negatives from missing annotations.

The pilot keeps the five FieldPack Western Ghats sites `001`, `002`, `003`, `005` and `006` in development. Sites linked by recording identity, annotation sequence, byte hash or decoded PCM are kept together. Seed `303` searches grouped partitions near 70/15/15, prioritizing class support. The provisional closed-set roles are 535 train, 62 validation, 118 final test, 347 development and 53 quarantine. These span 28, 3, 6, 5 and 3 independent grouping components respectively. Three otherwise eligible Western Ghats groups are reserved outside closed-set fitting for open-set validation. Thirteen taxa currently meet the closed-set minima of three training, two validation and two test components per taxon. The published CSV, media audit and `species_support.csv` provide support counts and positive box seconds.

ESC-50 metadata contain 2,000 clips, 50 categories, five folds and 1,524 Freesound IDs. The four cross-fold sources are `131943` and `134049` in folds 2/3 and `209698` and `234879` in folds 4/5. The experiment uses fold 1 for development, folds 2/3 for train, fold 4 for validation and fold 5 for final test. Five clips from the two sources crossing validation and final test are quarantined. The five FieldPack rain source groups are development only. Forty-eight categories currently have at least two independent sources in each fitting and evaluation role. Fireworks and washing machine fall below that support rule and remain in the audit. The original fold assignments are preserved for provenance. The custom experimental roles do not implement the official five-fold benchmark.

Validation and final unknown proposals are disjoint. The pilot has only one validation taxon with support in two components and none on final test. The open-set gate requires two taxa per role with at least two components each. For a later open-set run, acquire or independently adjudicate more recordings for candidate taxa in separate sites or verified deployments, and freeze the cohort before fitting. Keep the proposed candidates protected in the meantime. No reference recordings were admitted. The source annotations establish positive evidence. Confirmed negatives, unknown adjudication and encoder pretraining exclusion require separate evidence before making open-set performance claims.

## Rebuild and recover

Build the same allowlisted support ZIP and update the notebook’s expected hash from the project root.

```powershell
$env:UV_CACHE_DIR = 'work/.uvcache'
uv run python -m training.datasets.packaging
uv run pytest --last-failed
uv run pytest
```

The packaged pilot runs on the Python standard library. The full decoder uses the project’s existing SoundFile dependency. On Colab the notebook reuses compatible SoundFile 0.13 or 0.14. If SoundFile is missing, it tries a uv install into an isolated target. The local project dependencies and lockfile need no changes.

After a Colab reset, use the saved full report to retrieve pinned archives in a new runtime. Repeat **01–07**, or use the explicitly saved source ZIPs as the fallback inputs in **06**. Reopen media by relative path under the runtime media folder and verify each SHA-256 against the saved manifests. If a regenerated GitHub ZIP changes wrapper bytes, use its verified revision and per-file blobs to locate candidates, then require the saved media SHA-256 before reuse. Retain the frozen split roles and hashes. The [Session 04 guide](COLAB_SESSION_04.md) also provides an explicitly gated recovery command.

