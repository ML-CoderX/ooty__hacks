import shutil

import pytest

from test_audio import ROOT


ARCHIVE = ROOT / "work/session03-full-3cf0f84f3bf979f2/shola_session03_results.zip"


def test_verified_manifest_counts_and_pinned_original_media(tmp_path):
    from training.features.manifests import FrozenInputs, media_file

    frozen = FrozenInputs(ARCHIVE, tmp_path / "manifests")
    assert frozen.counts("train") == {"esc50": 1600, "western_ghats": 42800}
    assert frozen.counts("validation") == {"esc50": 796, "western_ghats": 4960}
    assert len(frozen.class_codes["western_ghats"]) == 13
    assert len(frozen.class_codes["esc50"]) == 48
    assert not frozen.summary["open_set_ready"]
    recording = next(r for r in frozen.recordings("development") if r.id.startswith("western_ghats/WGH_0001_"))
    media = tmp_path / "media"
    with pytest.raises(FileNotFoundError, match="Missing verified media"):
        media_file(media, recording)
    dest = media / recording.path
    dest.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / "FieldPack/WGH_0001_001_20181128_065000.flac", dest)
    assert media_file(media, recording) == dest
    dest.write_bytes(b"changed")
    with pytest.raises(ValueError, match="fingerprint"):
        media_file(media, recording)
    with pytest.raises(ValueError, match="SHA-256"):
        FrozenInputs(ROOT / "work/session03-pilot/shola_session03_results.zip", tmp_path / "pilot")


def test_positive_masks_preserve_overlap_and_unknown_pairs():
    from training.features.manifests import window_truth

    classes = ["a", "b", "c"]
    intervals = [(0.8, 3.0, "a"), (2.5, 3.5, "b"), (2.9, 4.0, "unmapped-to-head")]
    assert window_truth(classes, intervals, 0, 3) == ([True, True, False], [True, True, False])
    assert window_truth(classes, intervals, 3, 6) == ([False, True, False], [False, True, False])
    assert window_truth(classes, intervals, 6, 9) == ([False] * 3, [False] * 3)
