"""Read-only adapter for the historical FieldPack v4 experiment."""

import csv
import hashlib
import json
from collections import Counter, defaultdict

from . import PROTOCOL_VERSION
from ._metrics import OUTCOMES
from .classification import Recognition, evaluate_classification
from .clustering import ClusterMember, evaluate_clustering
from .discovery import Candidate, evaluate_trial, mask_target_confidence, summarize_trials


INPUTS = (
    ".shola/fieldpack-v4/result.json", "FieldPack/annotation.csv", "FieldPack/species.csv",
    "FieldPack/cameras.csv", "FieldPack/noise.csv",
)
CAMERA_ALIASES = {"northern raccoon": "raccoon", "blank": "empty"}
COMMAND = "uv run python -m training.evaluation"
POOLS = {
    "shola": "post-mask unfamiliar pool, saved ranked IDs from the historical five-slot queue",
    "lowest_raw": "all unflagged audio, ascending post-mask maximum score including rain",
    "lowest_non_background": "unflagged audio excluding post-mask background",
    "lowest_same_pool": "post-mask unfamiliar pool, ascending post-mask maximum score",
    "lowest_recording_diverse_same_pool": "same unfamiliar pool, first window per parent recording, then remaining windows",
    "random_same_pool": "uniform without replacement from the same unfamiliar pool, exact expectation",
}
UNSUPPORTED = {
    "audio_full_classifier_metrics": "Incomplete source negatives and only five saved ranks, without complete class decisions or scores.",
    "camera_full_classifier_metrics": "Only the three saved ranks and source categories are evaluated here, without full-vocabulary decisions and scores.",
    "genuine_open_set": "The historical experiment masks output codes after inference and provides no independent verified unknown labels.",
    "noise_robustness": "Rain-only controls provide routing counts without paired clean and SNR conditions.",
    "field_fusion": "Camera and audio have unrelated capture provenance and no verified paired events.",
    "cluster_geometry": "Saved rows have component assignments and rounded cohesion, without embeddings or direct-neighbour edges.",
    "cluster_species_purity": "Source intervals are incomplete and do not verify the signal that drives a group.",
    "post_mask_group_diversity": "Target-specific component members were not saved.",
    "historical_ranking_regeneration": "Target-specific embeddings are required. The default command scores saved ranked IDs.",
    "field_uncertainty": "The curated development set has six unflagged labelled recordings and no established independent deployment sample.",
}


def _read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _annotations(path, mapped):
    intervals, signatures = defaultdict(set), defaultdict(list)
    for row in _read_csv(path):
        start, end = float(row["Start Time (s)"]), float(row["End Time (s)"])
        if 0 <= start < end:
            intervals[row["Filename"]].add((start, end, row["Species eBird Code"],
                                            row["Low Freq (Hz)"], row["High Freq (Hz)"]))
    for recording, rows in intervals.items():
        if len(rows) >= 2:
            signatures[tuple(sorted(rows))].append(recording)
    flagged = {name for names in signatures.values() if len(names) > 1 for name in names}
    return {name: [(start, end, taxon) for start, end, taxon, _, _ in rows if taxon in mapped]
            for name, rows in intervals.items()}, flagged


def _routing(score, noise, quality, usable):
    """Frozen historical routing thresholds applied to saved numeric precision."""
    if not usable:
        return "ambiguous"
    if score >= .35:
        return "known"
    if noise >= .55 or (quality < .32 and score < .06):
        return "background"
    if score < .25 and quality >= .45 and noise < .35:
        return "unfamiliar"
    return "ambiguous"


def _masked_candidate(row, target, truth, rain):
    score = mask_target_confidence(((p.get("code"), p["score"]) for p in row["predictions"]), target)
    if score is None:
        raise ValueError(f"saved ranking cannot recover the masked maximum on {row['id']}")
    return Candidate(row["id"], row["name"], score,
                     _routing(score, row["noise"], row["quality"], row["usable"]), truth[row["id"]],
                     rain=row["name"] in rain, assessed_labels=None)


def _discovery(rows, truth, rain, taxonomy, saved_trials, budgets):
    supports = Counter(taxon for r in rows for taxon in truth[r["id"]])
    saved = {trial["code"]: trial for trial in saved_trials}
    order = {code: i for i, code in enumerate(saved)}
    targets = sorted((code for code, n in supports.items() if n >= 5),
                     key=lambda code: (-supports[code], order.get(code, len(order)), code))[:20]
    result = {}
    for budget in budgets:
        trials = {}
        metadata = {}
        for code in targets:
            candidates = [_masked_candidate(row, code, truth, rain) for row in rows]
            trial = saved.get(code)
            ids = [r["id"] for r in trial["ranked"]] if trial and budget <= 5 else None
            methods = evaluate_trial(candidates, code, budget=budget, shola_ids=ids)
            metadata[code] = dict(target=taxonomy[code], support=supports[code])
            trials[code] = methods
        result[budget] = dict(
            aggregate=summarize_trials(trials),
            targets=[dict(code=code, **metadata[code], methods=trials[code]) for code in targets],
        )
    return result


def evaluate_fieldpack(root, *, budgets=(5,)):
    """Recompute FieldPack metrics from survey predictions and source metadata."""
    budgets = tuple(dict.fromkeys((5, *budgets)))
    survey = json.loads((root / INPUTS[0]).read_bytes())
    rows = survey["rows"]
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("duplicate observation ID in survey")
    taxonomy = {r["Species eBird Code"]: r["Common Name"] for r in _read_csv(root / INPUTS[2])
                if r["Species eBird Code"] and r["Species eBird Code"] != "????"}
    intervals, flagged = _annotations(root / INPUTS[1], taxonomy)
    camera = {r["filename"]: r for r in _read_csv(root / INPUTS[3])}
    rain = {r["filename"] for r in _read_csv(root / INPUTS[4]) if r["category"] == "rain"}
    audio = [r for r in rows if r["kind"] == "audio"]
    frames = [r for r in rows if r["kind"] == "image" and r["name"] in camera]
    controls = [r for r in audio if r["name"] in rain]
    truth = {}
    for row in audio:
        start, end = row["start"], row["start"] + row["duration"]
        truth[row["id"]] = frozenset(taxon for a, b, taxon in intervals.get(row["name"], ())
                                     if max(a, start) < min(b, end))
    unflagged = [r for r in audio if r["name"] not in flagged]
    acoustic_rows = [
        Recognition(r["id"], truth[r["id"]], tuple(p.get("code") for p in r["predictions"]), r["status"],
                    recording=r["name"], site=r["site"])
        for r in unflagged if truth[r["id"]]
    ]
    visual_rows = []
    categories = {r["category"] for r in camera.values()}
    for row in frames:
        source = camera[row["name"]]
        ranks = [p["name"].casefold() for p in row["predictions"]]
        visual_rows.append(Recognition(
            row["id"], {source["category"]}, tuple(CAMERA_ALIASES.get(p, p) for p in ranks), row["status"],
            mask=categories, recording=source["seq_id"], site=source["location"],
            known_truth=source["category"] != "empty",
        ))
    groups = evaluate_clustering([
        ClusterMember(r["id"], r["group"], recording=r["name"], site=r["site"],
                      day=r["time"][:10], flagged=r["name"] in flagged)
        for r in rows if r["status"] == "unfamiliar"
    ])
    audio_pair_ids = {r["verified_pair_id"] for r in audio if r.get("verified_pair_id")}
    visual_pair_ids = {r["verified_pair_id"] for r in frames if r.get("verified_pair_id")}
    fingerprints = {path: hashlib.sha256((root / path).read_bytes()).hexdigest() for path in INPUTS}
    return dict(
        protocol=PROTOCOL_VERSION, dataset=survey["id"], track="historical regression",
        fingerprints=fingerprints, input_fingerprint=hashlib.sha256(
            json.dumps(fingerprints, sort_keys=True).encode()).hexdigest(),
        prediction_source=sorted({r["model"] for r in rows}),
        reproduction_command=COMMAND,
        threshold_provenance={
            "kind": "historical heuristic, no calibration",
            "known_score_min": .35, "background_score_min": .55, "unfamiliar_score_exclusive_max": .25,
            "unfamiliar_quality_min": .45, "unfamiliar_noise_exclusive_max": .35,
            "background_low_quality_exclusive_max": .32, "background_low_score_exclusive_max": .06,
        },
        units={
            "audio_scoring_unit": "window", "audio_independence_unit": "parent recording",
            "visual_scoring_unit": "frame", "visual_independence_unit": "burst or camera deployment",
            "labelled_audio_recordings": len({r.recording for r in acoustic_rows}),
            "labelled_audio_sites": len({r.site for r in acoustic_rows if r.site}),
            "camera_bursts": len({r.recording for r in visual_rows if r.recording}),
            "camera_locations": len({r.site for r in visual_rows if r.site}),
        },
        method_configuration=dict(primary_budget=5, budgets=sorted(budgets), pools=POOLS,
                                  score_ties="frozen survey row order", random="exact, no seed required"),
        acoustic=dict(windows=len(audio), recordings=len({r["name"] for r in audio}),
                      flagged_windows=len(audio) - len(unflagged), unflagged_windows=len(unflagged),
                      classification=evaluate_classification(acoustic_rows, taxonomy, mode="multilabel")),
        camera=evaluate_classification(visual_rows, categories, mode="single", top_k=(1, 3)),
        environmental=dict(windows=len(controls), recordings=len({r["name"] for r in controls}),
                           outcome_counts={s: sum(r["status"] == s for r in controls) for s in OUTCOMES}),
        discovery=_discovery(unflagged, truth, rain, taxonomy, survey["trials"], budgets),
        clustering=groups,
        multimodal=dict(verified_pairs=len(audio_pair_ids & visual_pair_ids),
                        audio_side_link_count=sum(len(r["links"]) for r in audio),
                        provenance="Independent Western Ghats/ESC audio and Caltech camera sources."),
        uncertainty=dict(interval=None, method=None, seed=None, independent_unit_count=len({r.recording for r in acoustic_rows}),
                         effective_population=len(acoustic_rows), reason=UNSUPPORTED["field_uncertainty"]),
        unsupported=UNSUPPORTED,
        limitations=[
            "Source annotation agreement is descriptive development evidence.",
            "Post-hoc masking leaves encoder and pretraining exposure unchanged.",
            "Multiple target trials can report successes on the same window or recording.",
            "Rounded saved scores are used for historical comparators.",
        ],
    )
