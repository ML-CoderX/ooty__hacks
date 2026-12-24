"""Compare historical measures with frozen expectations and render Markdown."""

import math

from .fieldpack import POOLS


METHOD_NAMES = {
    "shola": "Shola historical replay",
    "lowest_raw": "Raw lowest confidence",
    "lowest_non_background": "Lowest confidence excluding background",
    "lowest_same_pool": "Lowest confidence on matched pool",
    "lowest_recording_diverse_same_pool": "Recording-diverse lowest confidence on matched pool",
    "random_same_pool": "Uniform random on matched pool",
}


def compare_baseline(report, baseline):
    differences = []

    def check(name, actual, expected):
        if actual != expected:
            differences.append(dict(metric=name, computed=actual, expected=expected))

    acoustic = report["acoustic"]["classification"]
    expected_audio = baseline["acoustic"]["unflagged_mapped_labelled"]
    check("audio.windows", report["acoustic"]["windows"], baseline["acoustic"]["windows"])
    for name, actual in {
        "n": acoustic["sample_count"], "accepted": acoustic["accepted_count"],
        "top1": acoustic["agreement"][1]["hits"], "top5": acoustic["agreement"][5]["hits"],
        "accepted_top1": acoustic["accepted_agreement"][1]["hits"],
        "accepted_top5": acoustic["accepted_agreement"][5]["hits"],
    }.items():
        check(f"audio.{name}", actual, expected_audio[name])
    check("audio.unfamiliar", acoustic["known_routed_unfamiliar"], baseline["acoustic"]["unflagged_labelled_unfamiliar"])
    check("camera.n", report["camera"]["sample_count"], baseline["camera"]["n"])
    check("camera.correct", report["camera"]["agreement"][1]["hits"], baseline["camera"]["correct"])
    check("camera.statuses", report["camera"]["outcome_counts"], baseline["camera"]["statuses"])
    check("environmental.windows", report["environmental"]["windows"], baseline["environmental"]["windows"])
    check("environmental.statuses", report["environmental"]["outcome_counts"], baseline["environmental"]["statuses"])
    for actual, expected in (("observation_count", "unfamiliar"), ("repeating_groups", "repeating_groups"),
                             ("singletons", "singleton_observations")):
        check(f"clustering.{actual}", report["clustering"][actual], baseline["clusters"][expected])
    check("multimodal.genuine_pairs", report["multimodal"]["verified_pairs"], baseline["multimodal"]["genuine_paired_observations"])
    check("multimodal.links", report["multimodal"]["audio_side_link_count"], baseline["multimodal"]["fieldpack_link_edges"])
    primary = report["discovery"][5]
    trials = {t["code"]: t["methods"] for t in primary["targets"]}
    expected_trials = {t["code"]: t["methods"] for t in baseline["discovery"]["trial_results"]}
    check("discovery.target_set", sorted(trials), sorted(expected_trials))
    check("discovery.target_support", {t["code"]: t["support"] for t in primary["targets"]},
          {t["code"]: t["support"] for t in baseline["discovery"]["trial_results"]})
    for target in sorted(trials.keys() & expected_trials.keys()):
        for method, expected in expected_trials[target].items():
            actual = trials[target][method]
            name = f"{target}.{method}"
            check(f"{name}.eligible", actual["candidate_count"], expected["eligible"])
            check(f"{name}.positive", actual["positive_count"], expected["positive"])
            if method == "random_same_pool":
                check(f"{name}.exact_probability", actual["expected_hit_fraction"], expected["probability_fraction"])
            else:
                check(f"{name}.hit", actual["hit"], expected["hit_at_5"])
                check(f"{name}.first_hit_rank", actual["first_hit_rank"], expected["first_hit_rank"])
                check(f"{name}.background", actual["background_reviews"], expected["background_reviews"])
                check(f"{name}.selected_ids", actual["selected_ids"], [r["id"] for r in expected["selected"]])
    for method, expected in baseline["discovery"]["totals"].items():
        actual = primary["aggregate"][method]
        check(f"discovery.{method}.hits", actual["hits"], expected["hits"])
        if expected["expected_hits"] is not None and (
            actual["expected_hits"] is None or not math.isclose(actual["expected_hits"], expected["expected_hits"], abs_tol=1e-12)
        ):
            check(f"discovery.{method}.expected_hits", actual["expected_hits"], expected["expected_hits"])
    check("discovery.lowest_raw.rain_reviews", primary["aggregate"]["lowest_raw"]["rain_reviews"],
          baseline["discovery"]["totals"]["lowest_raw"]["rain_reviews"])
    return differences


def _fraction(metric):
    return f"{metric['hits']}/{metric['count']}"


def render_markdown(report):
    audio = report["acoustic"]["classification"]
    camera, rain, clusters = (report[k] for k in ("camera", "environmental", "clustering"))
    discovery = report["discovery"][5]
    aggregate = discovery["aggregate"]
    raw = aggregate["lowest_raw"]
    lines = [
        "# FieldPack v4 evaluation v1", "",
        "Shola uses a historical replay of the saved ranked IDs on frozen development data.",
        "", f"Protocol {report['protocol']}. Dataset {report['dataset']}.",
        "", f"Combined SHA-256 {report['input_fingerprint']}.",
        "", f"Predictions from {', '.join(report['prediction_source'])}.", "",
        "## Recognition, controls and clusters", "",
        "| Measurement | Value |", "| --- | ---: |",
        f"| Audio windows | {report['acoustic']['windows']} |",
        f"| Unflagged mapped audio | {audio['sample_count']} |",
        f"| Accepted labelled audio | {audio['accepted_count']} |",
        f"| Audio top-1 and top-5 agreement | {_fraction(audio['agreement'][1])} and {_fraction(audio['agreement'][5])} |",
        f"| Accepted audio top-1 and top-5 | {_fraction(audio['accepted_agreement'][1])} and {_fraction(audio['accepted_agreement'][5])} |",
        f"| Labelled audio routed unfamiliar | {audio['known_routed_unfamiliar']}/{audio['known_count']} |",
        f"| Camera top-category agreement | {_fraction(camera['agreement'][1])} |",
        f"| Actual rain windows | {rain['windows']} |",
        f"| Rain background / ambiguous / unfamiliar | {' / '.join(str(rain['outcome_counts'][s]) for s in ('background', 'ambiguous', 'unfamiliar'))} |",
        f"| Unfamiliar / repeating groups / singletons | {clusters['observation_count']} / {clusters['repeating_groups']} / {clusters['singletons']} |",
        f"| Verified audiovisual pairs | {report['multimodal']['verified_pairs']} |",
        "",
        f"Labelled audio covers {report['units']['labelled_audio_recordings']} recordings and "
        f"{report['units']['labelled_audio_sites']} filename-derived sites. The camera subset covers "
        f"{report['units']['camera_bursts']} trigger sequences across {report['units']['camera_locations']} locations.",
        "",
        "## Discovery at five reviews", "",
        "| Method | Candidate pool and order | Hits / targets | Rain | Background | Ambiguous |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for method, definition in POOLS.items():
        row = aggregate[method]
        value, prefix = str(row["hits"]), ""
        if row["expected_hits"] is not None:
            value, prefix = f"{row['expected_hits']:.6f} expected", "expected_"
        lines.append(f"| {METHOD_NAMES[method]} | {definition} | {value}/{row['targets']} | "
                     f"{row[prefix + 'rain_reviews']:g} | {row[prefix + 'background_reviews']:g} | "
                     f"{row[prefix + 'ambiguous_reviews']:g} |")
    lines.extend([
        "", f"Raw lowest confidence reviewed {raw['rain_reviews']} actual rain windows, including "
        f"{raw['rain_ambiguous_reviews']} routed ambiguous. Predicted background accounted for "
        f"{raw['background_reviews']} reviews.",
        "", "Each deterministic cell shows eligible / positive · first-hit rank. Random cells show hit probability.",
        "", "| Target | Shola | Raw | No background | Matched | Recording-diverse | Random |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    for target in discovery["targets"]:
        cells = []
        for method in POOLS:
            row = target["methods"][method]
            hit = f"{row['expected_hit_probability']:.1%}" if method == "random_same_pool" else row["first_hit_rank"] or "—"
            cells.append(f"{row['candidate_count']}/{row['positive_count']} · {hit}")
        lines.append(f"| {target['code']} | {' | '.join(cells)} |")
    for key in ("windows", "recordings"):
        lines.extend(["", f"### Successful {key} reused across targets", ""])
        for method, summary in aggregate.items():
            reuse = summary["successful_cross_trial_reuse"]
            if reuse:
                for item, targets in reuse[key].items():
                    lines.append(f"- {METHOD_NAMES[method]} reused {item} for {', '.join(targets)}.")
    lines.extend(["", "## Scientific limitations", ""])
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    lines.extend(["", "The post-mask routing cutoffs are the original uncalibrated production heuristics. "
                  "The JSON records the numeric cutoffs, cohort exclusions, pool fingerprints and full reviewed IDs."])
    lines.extend(["", "## Unavailable historical measurements", ""])
    lines.extend(f"- **{key.replace('_', ' ').capitalize()}.** {reason}" for key, reason in report["unsupported"].items())
    lines.extend(["", "## Regression and reproduction", ""])
    differences = report["regression"]["disagreements"]
    if differences:
        lines.extend(f"- {d['metric']} computed {d['computed']}, expected {d['expected']}." for d in differences)
    else:
        lines.append("Every checked metric and per-target deterministic selection order matches the frozen Session 01 baseline.")
    lines.extend(["", "    " + report["reproduction_command"], ""])
    return "\n".join(lines)
