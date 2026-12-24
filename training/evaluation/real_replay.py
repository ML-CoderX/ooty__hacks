"""Opt-in CPU verification using real waveforms and inference embeddings."""

import json


def regenerate_rankings(root):
    """Re-run the historical production ranker in memory against the original media."""
    from analysis_core import analyse

    survey = json.loads((root / ".shola/fieldpack-v4/result.json").read_bytes())
    names = dict.fromkeys(r["name"] for r in survey["rows"] if r["kind"] == "audio" and not r["flag"])
    pack = root / "FieldPack"
    items = []
    for name in names:
        path = pack / name
        if not path.is_file():
            path = pack / "noise" / name
        if not path.is_file():
            raise FileNotFoundError(f"original FieldPack audio missing for {name}")
        items.append((name, path))
    for name in ("annotation.csv", "noise.csv"):
        items.append((name, pack / name))
    result = analyse(items, lambda *_: None)
    if result["issues"]:
        raise RuntimeError(f"FieldPack inference reported issues: {result['issues']}")
    return {trial["code"]: [row["id"] for row in trial["ranked"]] for trial in result["trials"]}
