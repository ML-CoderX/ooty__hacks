"""Reproduce the exploratory nearby-window comparison on frozen FieldPack."""
import json
from pathlib import Path

from unified.opinions import ROOT, context


def compare():
    data = json.loads((ROOT/".shola/fieldpack-v4/result.json").read_bytes())
    rows = data["rows"]
    cohort = [r for r in rows if r["kind"]=="audio" and not r["flag"]
              and any(c.strip("?") for c in r["truth"])]
    results = dict(windows=len(cohort), recordings=len({r["key"] for r in cohort}),
                   dataset="FieldPack v4 development only",
                   method="Saved top five, center weight 2, usable immediate neighbors 1 each")
    nearby = [context(r, rows) or r["predictions"] for r in cohort]
    for k in (1,5):
        def hit(r, preds):
            return any(p.get("code") and p["code"] in r["truth"] for p in preds[:k])
        pairs = [(hit(r,r["predictions"]),hit(r,p)) for r,p in zip(cohort,nearby)]
        results[f"top{k}"] = dict(original=sum(a for a,b in pairs), nearby=sum(b for a,b in pairs),
                                  gains=pairs.count((False,True)), losses=pairs.count((True,False)))
    return results


if __name__ == "__main__":
    output = json.dumps(compare(), indent=2)
    print(output)
    (Path(__file__).parent/"second/context_results.json").write_text(output+"\n",encoding="utf8")
