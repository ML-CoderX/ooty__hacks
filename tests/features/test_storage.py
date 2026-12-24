from dataclasses import replace
from pathlib import Path
import shutil

import numpy as np
import pytest

from test_audio import ROOT
from training.datasets.acquisition import file_hash


def test_real_nonbird_predictions_masks_and_resume_through_the_training_loader(tmp_path):
    from training.features.audio import AcousticEncoder, WINDOW
    from training.features.manifests import Recording
    from training.features.storage import run_partition, load_training

    source = ROOT / "FieldPack/noise/1-17367-A-10.wav"
    media = tmp_path / "media"
    path = media / "esc50/wrapper/audio/sample.wav"
    path.parent.mkdir(parents=True)
    shutil.copyfile(source, path)
    row = Recording("esc50/sample", "esc50", "train", "esc50/sample", "src-group", None, "src",
                    path.relative_to(media).as_posix(), file_hash(path), 220500, 44100, 1,
                    clip_label="esc:rain")
    root, scratch = tmp_path / "fit", tmp_path / "scratch"
    encoder = AcousticEncoder(ROOT / "models")
    classes = {"esc50": ["esc:rain", "esc:frog"], "western_ghats": ["mawthr1"]}
    config = {"kind": "fit", "version": "fixture-v1", "hop": WINDOW}

    def run(split, records, target=root, settings=config):
        return run_partition(target, scratch, split, records, media, encoder,
                             classes, {}, settings, batch_size=2)

    result = run("train", [row])
    assert result["windows"] == 2
    assert result["taxon_prediction_rows"]["Amphibia"] == 2
    assert result["vocabulary_coverage"]["Mammalia"] == 419
    (arrays, rows), = load_training(root, "esc50", "train")
    assert rows[1]["valid_duration"] == 2
    assert arrays["embeddings"].shape == (2, 1280)
    np.testing.assert_array_equal(arrays["target_mask"], [[True, False], [True, False]])
    np.testing.assert_array_equal(arrays["targets"], arrays["target_mask"])
    for taxon in ("Insecta", "Amphibia", "Mammalia"):
        a, b = encoder.prediction_layout()["taxon_slices"][taxon]
        assert {encoder.labels[i]["taxon_group"] for i in arrays["taxon_indices"][0, a:b]} == {taxon}
    shard = next((root / "train/esc50").glob("*.zip"))
    original_times = shard.stat().st_mtime_ns
    shard.with_suffix(".interrupted.part").write_bytes(b"unfinished temporary copy")
    assert run("train", [row])["reused_shards"] == 1
    assert shard.stat().st_mtime_ns == original_times
    shard.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="fingerprint"):
        list(load_training(root, "esc50", "train"))
    assert run("train", [row])["reused_shards"] == 0
    assert len(list(load_training(root, "esc50", "train"))) == 1
    with pytest.raises(ValueError, match="Duplicate"):
        run("train", [row, row])

    validation = replace(row, id="esc50/val", split="validation", parent="esc50/val", group="other")
    with pytest.raises(ValueError, match="split"):
        run("train", [validation])
    run("validation", [validation])
    (_, validation_rows), = load_training(root, "esc50", "validation")
    assert {r["split"] for r in validation_rows} == {"validation"}
    assert {r["split"] for r in rows} == {"train"}
    test = replace(row, id="esc50/test", split="test", clip_label=None)
    sealed = tmp_path / "sealed"
    run("test", [test], sealed, config | {"kind": "sealed-test"})
    with pytest.raises(ValueError, match="fit|train|validation"):
        list(load_training(sealed, "esc50", "train"))
    with pytest.raises(ValueError, match="train|validation"):
        list(load_training(root, "esc50", "test"))


def test_saving_rejects_invalid_feature_dimensions(tmp_path):
    from training.features.storage import write_shard

    with pytest.raises(ValueError, match="dimensions"):
        write_shard(tmp_path / "invalid.zip", {"embeddings": np.zeros((1, 128), dtype="f")},
                    [{"observation_id": "bad"}], {}, ["bad"])
