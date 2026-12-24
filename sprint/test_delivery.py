from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile


def test_portable_training_has_no_raw_media_or_dependencies(tmp_path):
    from sprint.delivery import build

    package = build(tmp_path / "heads.zip")
    before = package.read_bytes()
    assert build(package).read_bytes() == before
    with ZipFile(package) as archive:
        assert "sprint/training/heads.py" in archive.namelist()
        assert all(name.endswith(".py") for name in archive.namelist())
    subprocess.run([sys.executable, "-I", "-B", str(package), "--help"], cwd=tmp_path, check=True)


def test_only_one_complete_feature_run_is_auto_selected(tmp_path):
    import json
    import pytest
    from sprint.fit import select_run

    for name in ("session04-old", "session04-new"):
        run = tmp_path / name
        run.mkdir()
        for split in ("train", "validation"):
            (run / split).mkdir()
            (run / split / "feature_manifest.json").write_text("{}")
        (run / "summary.json").write_text(json.dumps({"status":"EXTRACTION COMPLETE", "kind":"fit"}))
        assert select_run(tmp_path, name) == run
    with pytest.raises(ValueError, match="Choose"):
        select_run(tmp_path)
    with pytest.raises(ValueError):
        select_run(tmp_path, "../sealed-final-test")
    (tmp_path / "session04-old" / "summary.json").unlink()
    assert select_run(tmp_path) == tmp_path / "session04-new"


def test_zip_cli_fits_verified_synthetic_shards(tmp_path, monkeypatch):
    import hashlib
    import json
    import numpy as np
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from sprint.delivery import build
    from sprint.training.example import _fixture
    from sprint.training.features import _frozen_codes, _regional_indices
    from training.features.audio import LABELS_SHA, MODEL_SHA, PREPROCESSING
    from training.features.manifests import SESSION03_SHA
    from training.features.storage import _fingerprint, write_shard, write_json

    support = tmp_path / "support"
    with ZipFile("training/colab/shola_session04_bundle.zip") as bundle:
        for name in bundle.namelist():
            if name.startswith("training/") and name.endswith((".py", ".json")) or name in (
                "frozen/shola_session03_results.zip", "models/labels.csv"
            ):
                path = support / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(bundle.read(name))
    frozen = support / "frozen/shola_session03_results.zip"
    labels = support / "models/labels.csv"
    classes, manifests, evidence = _frozen_codes(frozen, SESSION03_SHA)
    config = dict(kind="fit", schema="session04-features-v1", version="synthetic",
                  session03_sha256=SESSION03_SHA, encoder_sha256=MODEL_SHA,
                  vocabulary_sha256=LABELS_SHA, preprocessing=PREPROCESSING,
                  embedding_dimensions=1280, embedding_dtype="float32",
                  embedding_normalization="l2", classes=classes, manifest_hashes=manifests,
                  evidence_hashes=evidence,
                  regional_indices=_regional_indices(labels, classes["western_ghats"], LABELS_SHA))
    project = tmp_path / "project"
    root = project / "embeddings/fit/session04-synthetic"
    write_json(root / "feature_config.json", config)
    for split in ("train", "validation"):
        shards, counts, sources = [], {}, {}
        for dataset, codes in classes.items():
            arrays, rows = _fixture(dataset, codes, split)
            n = len(rows)
            for row in rows:
                identity = dataset + "/" + row["recording_observation_id"]
                row.update(recording_observation_id=identity, observation_id=identity + "@0",
                           parent_recording_id=identity, independence_group=identity,
                           encoder_sha256=MODEL_SHA, preprocessing=PREPROCESSING,
                           embedding_normalization="l2")
                sources[identity] = 1
            arrays.update(top_indices=np.zeros((n, 5), np.int32), top_scores=np.zeros((n, 5), np.float32),
                          bird_scores=np.zeros((n, 13), np.float32),
                          taxon_indices=np.zeros((n, 1), np.int32), taxon_scores=np.zeros((n, 1), np.float32),
                          environment_scores=np.zeros((n, 1), np.float32))
            ids = [row["observation_id"] for row in rows]
            header = dict(version="synthetic", config_sha256=_fingerprint(config), dataset=dataset,
                          split=split, windows=n, row_ids_sha256=_fingerprint(ids),
                          regional_width=13, taxon_width=1, environment_width=1, target_width=n)
            relative = f"{split}/{dataset}/shard-0000.zip"
            path = root / relative
            write_shard(path, arrays, rows, header, ids)
            shards.append(dict(path=relative, sha256=hashlib.sha256(path.read_bytes()).hexdigest(), header=header))
            counts[dataset] = n
        write_json(root / split / "feature_manifest.json",
                   dict(split=split, version="synthetic", datasets=counts, source_windows=sources, shards=shards))
    write_json(root / "summary.json", dict(status="EXTRACTION COMPLETE", kind="fit"))
    package = build(tmp_path / "fit.zip")
    subprocess.run([sys.executable, "-I", "-B", str(package), "--support", str(support),
                    "--project", str(project)], cwd=tmp_path, check=True)
    archive = project / "artifacts/prototypes/session04-synthetic/fit-001/shola_validation_heads.zip"
    with ZipFile(archive) as bundle:
        assert set(bundle.namelist()) == {f"{dataset}/head.{ext}" for dataset in classes for ext in ("json", "npz")}
        for dataset in classes:
            assert json.loads(bundle.read(f"{dataset}/head.json"))["dataset"] == dataset


def test_fit_upload_checks_bytes_without_trusting_name():
    import hashlib
    import pytest
    from sprint.run_after_04 import checked_upload

    data = b"synthetic package"
    digest = hashlib.sha256(data).hexdigest()
    assert checked_upload({"anything.zip": data}, digest) == data
    for upload in ({}, {"one": data, "two": data}, {"shola_fit.zip": b"wrong"}):
        with pytest.raises(ValueError):
            checked_upload(upload, digest)
