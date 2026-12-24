"""Offline same-recording perturbation check for reversible discovery memory.

Run with python -m sprint.discovery.replay_check. Queries are generated in memory.
This measures retrieval of perturbed copies, not species recognition.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from sprint.discovery.registry import build_registry


def mix_at_snr(signal, noise, target=15.):
    signal = np.asarray(signal, dtype=float)
    noise = np.resize(np.asarray(noise, dtype=float), len(signal))
    srms = np.sqrt(np.mean(signal ** 2))
    nrms = np.sqrt(np.mean(noise ** 2))
    if not len(signal) or srms <= 0 or nrms <= 0:
        raise ValueError("Signal and noise must have nonzero RMS")
    added = noise * srms / (nrms * 10 ** (target / 20))
    measured = 20 * np.log10(srms / np.sqrt(np.mean(added ** 2)))
    return signal + added, float(measured)


def select(rows, groups, limit=5):
    by_id = {r["id"]: r for r in rows}
    chosen, files = [], set()
    for group in sorted(groups, key=lambda g: (-g["priority"], g["id"])):
        r = by_id[group["representative"]]
        if (group["state"] != "candidate" or group["kind"] != "audio" or
                not r.get("usable", True) or r.get("flag") or r["key"] in files):
            continue
        chosen.append(r)
        files.add(r["key"])
        if len(chosen) >= limit:
            break
    return chosen


def _states(registry):
    return {m: c["state"] for c in registry["clusters"] for m in c["members"]}


def compare(rows, queries, vectors, seeds):
    all_rows = rows + queries
    before = build_registry(all_rows, vectors, {})
    after = build_registry(all_rows, vectors, {r["id"]: "reference" for r in seeds})
    b, a = _states(before), _states(after)
    seed_ids = {r["id"] for r in seeds}
    eligible = [r for r in queries if r.get("usable", True) and r.get("status") == "unfamiliar"]
    details = []
    for r, seed in zip(queries, seeds):
        x, y = vectors[r["id"]], vectors[seed["id"]]
        similarity = float(np.dot(x, y) / (np.linalg.norm(x) * np.linalg.norm(y)))
        details.append(dict(id=r["id"], seed=seed["id"], seed_cosine=round(similarity, 5),
                            before=b[r["id"]], after=a[r["id"]], eligible=r in eligible,
                            seed_match=similarity >= .94))
    return dict(eligible=len(eligible),
                before_retrieved=sum(d["eligible"] and d["seed_match"] and d["before"] == "reference" for d in details),
                after_retrieved=sum(d["eligible"] and d["seed_match"] and d["after"] == "reference" for d in details),
                known_changes=sum(b[r["id"]] != a[r["id"]] for r in rows if r.get("status") == "known"),
                non_seed_changes=sum(b[r["id"]] != a[r["id"]] for r in rows if r["id"] not in seed_ids),
                queries=details)


def run():
    from analysis_core import PACK, acoustic, read_audio
    from sprint.discovery.api import build
    import soundfile as sf

    rows, vectors, paths, issues = build()
    baseline = build_registry(rows, vectors, {})
    seeds = select(rows, baseline["clusters"])
    noise_path = sorted((PACK / "noise").glob("*.wav"))[0]
    noise = read_audio(noise_path, 0, 3)
    queries, selected = [], []
    for seed in seeds:
        signal = read_audio(paths[seed["id"]], seed["start"], seed.get("duration", 3))
        mixed, snr = mix_at_snr(signal, noise)
        # Preserve SNR while avoiding clipping in the normal audio reader.
        mixed *= min(1., .95 / max(float(np.max(np.abs(mixed))), 1e-12))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "replay.wav"
            sf.write(path, mixed, 32000, subtype="FLOAT")
            obs = acoustic(path)
        if not obs:
            continue
        e = obs[0]
        qid = "replay-" + sha256(seed["id"].encode()).hexdigest()[:16]
        vectors[qid] = e.pop("vector")
        queries.append(dict(e, id=qid, key=qid, kind="audio", flag=False))
        selected.append(dict(id=seed["id"], source=seed["name"], query=qid, measured_snr_db=round(snr, 3),
                             model_status=e["status"], usable=e["usable"]))
    actual_seeds = [s for s in seeds if any(x["id"] == s["id"] for x in selected)]
    result = compare(rows, queries, vectors, actual_seeds)
    return dict(noise=noise_path.name, target_snr_db=15, selected=selected, issues=issues,
                **result, limitation="Same-recording perturbations measure memory retrieval only. "
                "They do not measure independent species recognition or performance on unknowns. "
                "Eligible queries require usable audio and an unfamiliar model status.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = json.dumps(run(), indent=2, allow_nan=False)
    if args.output:
        args.output.write_text(report + "\n", encoding="utf8")
    else:
        print(report)
