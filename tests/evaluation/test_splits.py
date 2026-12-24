from dataclasses import replace

from training.evaluation.splits import FitRecord, ManifestRow, SplitPolicy, validate_manifest


def row(id, split, **fields):
    values = dict(
        id=id, split=split, dataset="survey", version="v1", source_id=id, media_sha256="a" * 64,
        modality="audio", license="CC-BY-4.0", annotation_status="reviewed", recording_id=id,
    )
    return ManifestRow(**(values | fields))


def test_detects_group_hash_augmentation_and_multilabel_alias_crossings():
    train = row("t", "train", recording_id="recording", annotation_group="dup",
                labels=("common", "alias-name"), site="site", deployment="deploy")
    test = row("e", "test", recording_id="recording", annotation_group="dup",
               labels=("Held", "common"), unknown_labels=("Held",), parents=("t",), augmented=True,
               site="site", deployment="deploy")
    validation = row("v", "validation", labels=("ALIAS-name",), unknown_labels=("ALIAS-name",),
                     media_sha256="b" * 64, site="other", deployment="other")
    reference = row("r", "reference", labels=("ALIAS-name",), media_sha256="c" * 64, reference_verified=True,
                    site="reference", deployment="reference")
    issues = validate_manifest(
        [train, test, validation, reference], policy=SplitPolicy(site_independence=True, deployment_independence=True),
        aliases={"alias-name": "held"}, held_out={"held"},
        fits=[FitRecord("preprocessing", ("e",)), FitRecord("threshold", ("t", "e"))],
    )
    codes = {i.code for i in issues}
    assert {
        "shared_recording_id", "shared_media_sha256", "shared_annotation_group", "shared_site",
        "shared_deployment", "parent_split", "held_out_training_taxon", "held_out_reference_taxon",
        "unknown_species_overlap", "fit_split",
    } <= codes
    assert {"t", "e"} <= set(next(i.observation_ids for i in issues if i.code == "shared_recording_id"))


def test_official_splits_and_modality_provenance_are_dataset_policy_choices():
    a = row("a", "train", modality="image", burst_id="burst", site="shared", official_split="train")
    b = row("b", "test", modality="image", burst_id="burst", site="shared", official_split="test",
            media_sha256="b" * 64)
    c = row("c", "test", modality="video", event_id="event", official_split="test", media_sha256="c" * 64)
    d = row("d", "train", modality="video", event_id="event", official_split="test", media_sha256="d" * 64)
    e = row("e", "test", modality="image", burst_id=None, augmented=True, media_sha256="e" * 64)
    issues = validate_manifest([a, b, c, d, e], policy=SplitPolicy(require_official_split=True))
    codes = {i.code for i in issues}
    assert {"shared_burst_id", "shared_event_id", "official_split_mismatch", "missing_provenance"} <= codes
    assert "shared_site" not in codes


def test_valid_separated_manifest_and_fit_provenance():
    train = row("t", "train")
    v = row("v", "validation", media_sha256="b" * 64, labels=("v-taxon",), unknown_labels=("v-taxon",))
    e = row("e", "test", media_sha256="c" * 64, labels=("e-taxon",), unknown_labels=("e-taxon",))
    derived = replace(train, id="derived", media_sha256="d" * 64, parents=("t",), augmented=True)
    assert validate_manifest([train, derived, v, e], fits=[
        FitRecord("preprocessing", ("t",)), FitRecord("threshold", ("v",)), FitRecord("calibration", ("v",)),
    ]) == []


def test_parent_cycles_and_missing_material_are_actionable():
    a = row("a", "train", parents=("b", "missing"), media_sha256="invalid")
    b = row("b", "train", parents=("a",))
    issues = validate_manifest([a, b], fits=[FitRecord("threshold", ("missing",))])
    assert {i.code for i in issues} >= {"invalid_media_hash", "missing_parent", "parent_cycle", "unknown_fit_observation"}


def test_strict_policy_checks_secondary_aliases_and_fit_scope():
    rows = [
        row("t", "train", labels=("common", "Ａlias")),
        row("v", "validation", media_sha256="b" * 64, labels=("common", "Ａlias")),
        row("e", "test", media_sha256="c" * 64, labels=("unknown-e", "unknown-v"),
            unknown_labels=("unknown-v",)),
        row("r", "reference", media_sha256="d" * 64, labels=("common", "Ａlias")),
        row("d", "development", media_sha256="e" * 64),
        row("q", "quarantine", media_sha256="f" * 64),
    ]
    fits = [FitRecord("threshold", ("v", "q")), FitRecord("calibration", ("v", "d")),
            FitRecord("supervised_training", ("t",)), FitRecord("reference", ("r",))]
    policy = dict(aliases={"alias": "other", "other": "unknown-e"},
                  final_unknown=("unknown-e",), validation_unknown=("unknown-v",))
    assert validate_manifest([rows[1]], fits=[FitRecord("calibration", ("v",))], **policy) == []
    issues = validate_manifest(rows, policy=SplitPolicy(strict_unknowns=True), fits=fits, **policy)
    observed = {(issue.code, issue.observation_ids) for issue in issues}
    assert {
        ("held_out_training_taxon", ("t",)), ("held_out_reference_taxon", ("r",)),
        ("final_unknown_in_validation", ("v",)), ("invalid_unknown_assignment", ("e",)),
        ("validation_unknown_in_test", ("e",)), ("fit_taxon", ("v",)),
        ("fit_taxon", ("t",)), ("fit_taxon", ("r",)), ("fit_split", ("d",)), ("fit_split", ("q",)),
        ("unverified_reference_fit", ("r",)),
    } <= observed


def test_strict_policy_accepts_declared_disjoint_unknown_and_rejects_undeclared_unknown():
    v = row("v", "validation", labels=("common", "val"), unknown_labels=("val",))
    e = row("e", "test", labels=("final",), unknown_labels=("final",), media_sha256="b" * 64)
    rules = SplitPolicy(strict_unknowns=True)
    assert validate_manifest([v, e], policy=rules, validation_unknown=("val",), final_unknown=("final",)) == []
    assert {i.code for i in validate_manifest([v], policy=rules)} == {"invalid_unknown_assignment"}
