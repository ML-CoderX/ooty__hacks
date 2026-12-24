"""Inspectable, reversible similarity triage for audio and image observations.

Scores are heuristic ranking aids. Reviews are supplied by the caller and never
mutate the observations or vectors. Counts refer to observations unless noted.
"""

from datetime import datetime, timezone
from hashlib import sha256

import numpy as np


def _time(value):
    try:
        stamp = datetime.fromisoformat(value)
        return stamp.astimezone(timezone.utc) if stamp.utcoffset() is not None else None
    except (TypeError, ValueError, OverflowError):
        return None


def _number(value, default=0.):
    try:
        value = float(value)
        return float(np.clip(value, 0, 1)) if np.isfinite(value) else default
    except (ValueError, TypeError):
        return default


def _state(row):
    if row.get("status") == "known":
        return "known"
    if not row.get("usable", True) or row.get("status") == "ambiguous":
        return "ambiguous"
    if row.get("status") == "background":
        return "background"
    return "candidate"


def _counts(groups):
    candidates = [g for g in groups if g["state"] == "candidate"]
    return dict(candidates=sum(len(g["members"]) for g in candidates),
                clusters=len(candidates), recurring=sum(g["sources"] > 1 for g in candidates),
                known=sum(len(g["members"]) for g in groups if g["state"] == "known"))


def build_registry(rows, vectors, reviews):
    """Build baseline and reviewed registries from same-modality embeddings.

    Similarity thresholds are conservative heuristics. Cluster counts describe
    candidate groups, recurring counts require at least two distinct files.
    Learned counts valid explicit reviews, including reviews of known rows.
    """
    rows = sorted((r for r in rows if r.get("kind") in {"audio", "image"}), key=lambda r: r["id"])
    ids = [r["id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise ValueError("Observation IDs must be unique")
    reviews = {i: v for i, v in sorted(reviews.items()) if i in ids and v in {"reference", "background", "known"}}
    base = [_state(r) for r in rows]
    reasons = [[] for _ in rows]
    for i, r in enumerate(rows):
        if r.get("flag"):
            reasons[i].append("Shared annotations excluded")
        if not r.get("usable", True):
            reasons[i].append("Unusable observation")
        if r.get("status") == "ambiguous":
            reasons[i].append("Ambiguous model evidence")
    buckets = {}
    for i, r in enumerate(rows):
        try:
            v = np.asarray(vectors[r["id"]], dtype=float)
            norm = np.linalg.norm(v)
            if v.ndim != 1 or not np.isfinite(v).all() or not np.isfinite(norm) or norm <= 0:
                raise ValueError
            buckets.setdefault((r["kind"], len(v)), []).append((i, v / norm))
        except (KeyError, ValueError, TypeError):
            reasons[i].append("Embedding unavailable")

    matrices = []
    for entries in buckets.values():
        idx = [i for i, _ in entries]
        arr = np.stack([v for _, v in entries])
        matrix = np.clip(arr @ arr.T, -1, 1)
        matrices.append((idx, matrix))

    def make_groups(current, notes):
        groups = []
        for idx, sim in matrices:
            # Complete-link assignment prevents chains of weakly related endpoints.
            partitions = []
            minima = np.empty_like(sim)
            for p, i in enumerate(idx):
                threshold = .81 if rows[i]["kind"] == "audio" else .76
                n = len(partitions)
                possible = [j for j in np.flatnonzero(minima[:n, p] >= threshold)
                            if current[idx[partitions[j][0]]] == current[i]]
                if possible:
                    j = max(possible, key=lambda j: (minima[j, p], j))
                    partitions[j].append(p)
                    minima[j] = np.minimum(minima[j], sim[p])
                else:
                    partitions.append([p])
                    minima[n] = sim[p]
            refs = [p for p, i in enumerate(idx) if current[i] in {"known", "background", "reference"}]
            for members in partitions:
                ri = [idx[p] for p in members]
                state = current[ri[0]]
                sub = sim[np.ix_(members, members)]
                rep = members[int(np.argmax(sub.mean(axis=1)))]
                representative = ids[idx[rep]]
                cohesion = float(sub[np.triu_indices(len(members), 1)].mean()) if len(members) > 1 else 1.
                sources = len({rows[i].get("key") or rows[i].get("name") or ids[i] for i in ri})
                alternatives = [p for p in refs if p not in members]
                closest = max((float(sim[rep, p]) for p in alternatives), default=None)
                novelty = 1 - max(0., closest) if closest is not None else .5
                reliability = float(np.mean([_number(rows[i].get("quality")) * (.75 if rows[i].get("flag") else 1.) for i in ri]))
                recurrence = 1 - 1 / sources
                uncertainty = min(1., .45 * (1 - reliability) + .35 * (1 - recurrence) +
                                  .20 * (1 if closest is None else max(0., closest)))
                priority = float(np.clip(.45 * novelty + .30 * recurrence + .25 * reliability, 0, 1))
                why = list(dict.fromkeys(n for i in ri for n in notes[i]))
                why.append("Distinct files" if sources > 1 else "Single file")
                if closest is None:
                    why.append("No comparison references")
                else:
                    why.append("Compared with reference observations")
                proximity = {}
                for label in ("known", "background", "reference"):
                    scores = [float(sim[rep, p]) for p, j in enumerate(idx)
                              if p not in members and
                              ("known" if base[j] == "known" else reviews.get(ids[j], base[j])) == label]
                    proximity[label] = round(max(scores), 4) if scores else None
                prefix = "UNKNOWN" if any(base[i] == "candidate" for i in ri) else state.upper()
                groups.append(dict(id=prefix + "-" + sha256(min(ids[i] for i in ri).encode()).hexdigest()[:12],
                    kind=rows[ri[0]]["kind"], members=[ids[i] for i in ri], representative=representative,
                    sources=sources, novelty=round(novelty, 4), reliability=round(reliability, 4),
                    recurrence=round(recurrence, 4), priority=round(priority, 4),
                    confidence=round(1 - uncertainty, 4), uncertainty=round(uncertainty, 4),
                    reasons=why, state=state, cohesion=round(cohesion, 4), links=[], proximity=proximity))
        covered = {m for g in groups for m in g["members"]}
        for i, r in enumerate(rows):
            if ids[i] not in covered:
                groups.append(dict(id="UNKNOWN-" + sha256(ids[i].encode()).hexdigest()[:12], kind=r["kind"],
                    members=[ids[i]], representative=ids[i], sources=1, novelty=.5, reliability=0.,
                    recurrence=0., priority=0., confidence=0., uncertainty=1., reasons=notes[i] + ["Cannot compare"],
                    state=current[i], cohesion=1., links=[], proximity=dict(known=None, background=None, reference=None)))
        return groups

    def assess(decisions):
        states = base.copy()
        notes = [[] for _ in rows]
        for i, ident in enumerate(ids):
            if ident in decisions:
                if base[i] == "known":
                    notes[i].append("Existing known observation preserved")
                else:
                    states[i] = decisions[ident]
                    notes[i].append("Explicit review")
        for idx, sim in matrices:
            labels = ["known" if base[j] == "known" else decisions.get(ids[j], base[j]) for j in idx]
            for p, i in enumerate(idx):
                if base[i] != "candidate" or ids[i] in decisions:
                    continue
                strong = {labels[q] for q in np.flatnonzero(sim[p] >= .94)
                          if q != p and not rows[idx[q]].get("flag") and rows[idx[q]].get("usable", True)
                          and labels[q] in {"known", "background", "reference"}}
                if len(strong) == 1:
                    label = strong.pop()
                    states[i] = label
                    notes[i].append("Possible known variation" if label == "known" else
                                    "Strong similarity to " + label + " examples")
                elif len(strong) > 1:
                    notes[i].append("Conflicting reference matches")
        return states, notes

    initial, initial_notes = assess({})
    states, notes = assess(reviews)
    reasons = [a + b for a, b in zip(reasons, notes)]
    before = make_groups(initial, initial_notes)
    after = make_groups(states, reasons)
    stamps = [_time(r.get("time")) for r in rows]
    by_id = {i: p for p, i in enumerate(ids)}
    for g in after:
        links = set()
        missing = False
        site_conflict = False
        for m in g["members"]:
            i = by_id[m]
            a = rows[i]
            if not a.get("site") or stamps[i] is None or a.get("flag"):
                missing = True
                continue
            for j, b in enumerate(rows):
                if b["kind"] == a["kind"] or b.get("flag") or not b.get("site") or stamps[j] is None:
                    continue
                if abs((stamps[j] - stamps[i]).total_seconds()) <= 30:
                    if b["site"] == a["site"]:
                        links.add(ids[j])
                    else:
                        site_conflict = True
        g["links"] = sorted(links)
        if missing:
            g["reasons"].append("Context missing or flagged")
        if site_conflict:
            g["reasons"].append("Nearby observations have different sites")
        if links:
            g["reasons"].append("Nearby cross-media context only")
    after.sort(key=lambda g: (g["state"] != "candidate", -g["priority"], g["id"]))
    summary = dict(observations=len(rows), **{status: sum(r.get("status") == status for r in rows)
                   for status in ("known", "background", "ambiguous", "unfamiliar")})
    reassessed = sum(states[i] != initial[i] and ids[i] not in reviews
                     for i in range(len(rows)))
    return dict(summary=summary, before=_counts(before), after=_counts(after), learned=len(reviews), reassessed=reassessed,
                clusters=after, reviews=reviews)
