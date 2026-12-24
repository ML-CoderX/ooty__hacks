import hashlib

import numpy as np
import pytest


def shard(dataset, split, classes, observations):
    embeddings = np.zeros((len(observations), 1280), dtype=np.float32)
    targets = np.zeros((len(observations), len(classes)), dtype=bool)
    scores = np.zeros(targets.shape, dtype=np.float32)
    rows = []
    for i, (parent, coordinates, positives, seconds) in enumerate(observations):
        embeddings[i, :len(coordinates)] = coordinates
        targets[i, positives] = True
        scores[i, 0] = 1
        rows.append({
            "observation_id": f"{split}/{parent}/{i}",
            "recording_observation_id": parent,
            "parent_recording_id": parent,
            "independence_group": parent,
            "media_sha256": hashlib.sha256(parent.encode()).hexdigest(),
            "dataset": dataset,
            "split": split,
            "valid_duration": seconds,
            "positive_labels": [classes[j] for j in positives],
            "audio_quality": {"usable": True},
        })
    return dict(embeddings=embeddings, targets=targets, target_mask=targets.copy(), bird_scores=scores), rows


def test_western_parent_weighting_and_validation_agreement():
    from sprint.training.heads import fit_evaluate

    dataset = "western_ghats"
    classes = ("bird-a", "bird-b")
    train = shard(dataset, "train", classes, [
        ("one", (1, 0), [0], 3), ("one", (1, 0), [0], 3),
        ("two", (0, 1), [0, 1], 3),
    ])
    validation = shard(dataset, "validation", classes, [
        ("three", (1, 0), [0], 3), ("three", (1, 0), [0], 3),
        ("four", (0, 1), [1], 3), ("four", (1, 0), [], 3),
    ])
    head, report = fit_evaluate(dataset, classes, [train], [validation])
    np.testing.assert_allclose(head.score(train[0]["embeddings"][0]), [2**-0.5, 0])
    assert report["train"]["positive_parents_by_class"] == {"bird-a": 2, "bird-b": 1}
    assert report["validation"]["eligible_queries"] == 3
    assert report["validation"]["parents"] == 2
    assert report["validation"]["prototype"]["top1_parent_mean"] == 1
    assert report["validation"]["regional_birdnet"]["top1_parent_mean"] == 0.5


def test_esc_duration_weights_windows_then_counts_clips_once():
    from sprint.training.heads import fit_evaluate

    dataset = "esc50"
    classes = ("esc:frog", "esc:crickets")
    train_a = shard(dataset, "train", classes, [
        ("frog-train", (1, 0), [0], 3), ("cricket-train", (0, 1), [1], 3),
    ])
    train_b = shard(dataset, "train", classes, [("unused", (0, 1), [], 3), ("frog-train", (0, 1), [0], 1)])
    validation = shard(dataset, "validation", classes, [
        ("frog-val", (1, 0), [0], 3), ("frog-val", (0, 1), [0], 1),
        ("cricket-val", (0, 1), [1], 3),
    ])
    head, report = fit_evaluate(dataset, classes, [train_a, train_b], [validation])
    np.testing.assert_allclose(head.score(train_a[0]["embeddings"][0]), [0.9486833, 0])
    assert report["train"]["eligible_queries"] == 2
    assert report["validation"]["eligible_queries"] == report["validation"]["parents"] == 2
    assert report["validation"]["prototype"]["top1_parent_mean"] == 1
    assert "regional_birdnet" not in report["validation"]


def test_portable_export_reloads_scores_and_detects_changed_weights(tmp_path):
    from sprint.training.artifacts import export_head, load_head
    from sprint.training.heads import fit_evaluate

    dataset = "western_ghats"
    classes = ("bird-a", "bird-b")
    train = shard(dataset, "train", classes, [
        ("one", (1, 0), [0], 3), ("two", (0, 1), [1], 3),
    ])
    validation = shard(dataset, "validation", classes, [("three", (1, 0), [0], 3)])
    head, report = fit_evaluate(dataset, classes, [train], [validation])
    provenance = {"kind": "synthetic", "source": "test fixture"}
    first = export_head(tmp_path / "first", head, report, provenance)
    second = export_head(tmp_path / "second", head, report, provenance)
    loaded, metadata = load_head(first)
    inputs = validation[0]["embeddings"]
    assert loaded.classes == classes
    assert metadata["provenance"] == provenance
    np.testing.assert_array_equal(loaded.score(inputs), head.score(inputs))
    for name in ("head.json", "head.npz"):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    (first / "head.npz").write_bytes(b"broken")
    with pytest.raises(ValueError, match="fingerprint"):
        load_head(first)


@pytest.mark.parametrize("field", ["parent_recording_id", "independence_group", "media_sha256", "split"])
def test_fit_refuses_leaked_or_sealed_validation_even_if_unannotated(field):
    from sprint.training.heads import fit_evaluate

    dataset = "western_ghats"
    classes = ("bird-a",)
    train = shard(dataset, "train", classes, [("train", (1, 0), [0], 3)])
    validation = shard(dataset, "validation", classes, [
        ("val", (1, 0), [0], 3), ("leaked", (1, 0), [], 3),
    ])
    validation[1][1][field] = "test" if field == "split" else train[1][0][field]
    with pytest.raises(ValueError, match="collision|Expected only"):
        fit_evaluate(dataset, classes, [train], [validation])


@pytest.mark.parametrize("fault", ["column_order", "mask", "nonfinite", "dimensions"])
def test_fit_rejects_incompatible_feature_arrays(fault):
    from sprint.training.heads import fit_evaluate

    dataset = "western_ghats"
    classes = ("bird-a", "bird-b")
    train = shard(dataset, "train", classes, [
        ("one", (1, 0), [0], 3), ("two", (0, 1), [1], 3),
    ])
    validation = shard(dataset, "validation", classes, [("other", (1, 0), [0], 3)])
    arrays, _ = train
    if fault == "column_order":
        arrays["targets"] = arrays["targets"][:, ::-1]
        arrays["target_mask"] = arrays["target_mask"][:, ::-1]
    elif fault == "mask":
        arrays["target_mask"][0, 0] = False
    elif fault == "nonfinite":
        arrays["embeddings"][0, 0] = np.nan
    else:
        arrays["embeddings"] = arrays["embeddings"][:, :-1]
    with pytest.raises(ValueError, match="columns|target_mask|finite|dimensions"):
        fit_evaluate(dataset, classes, [train], [validation])


def test_production_entry_reports_missing_feature_cache(tmp_path):
    from sprint.training.features import train_from_cache

    with pytest.raises(ValueError, match="Session 04A.*feature_config.json"):
        train_from_cache(tmp_path / "cache", "western_ghats", tmp_path / "frozen.zip")


def test_esc_training_gives_each_clip_one_vote_with_shared_parent():
    from sprint.training.heads import fit_evaluate

    dataset = "esc50"
    classes = ("esc:frog",)
    train = shard(dataset, "train", classes, [
        ("frog-a", (1, 0), [0], 3),
        ("frog-b", (1, 0), [0], 3),
        ("frog-c", (0, 1), [0], 3),
    ])
    train[1][1]["parent_recording_id"] = train[1][0]["parent_recording_id"]
    validation = shard(dataset, "validation", classes, [("frog-val", (1, 0), [0], 3)])
    head, report = fit_evaluate(dataset, classes, [train], [validation])
    np.testing.assert_allclose(head.score(train[0]["embeddings"][0]), [0.8944272])
    assert report["train"]["positive_parents_by_class"] == {"esc:frog": 2}
