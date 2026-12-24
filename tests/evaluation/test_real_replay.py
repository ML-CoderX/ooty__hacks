import json
import os
from pathlib import Path

import pytest


@pytest.mark.skipif(os.getenv("SHOLA_REGENERATE_FIELDPACK") != "1", reason="opt-in real FieldPack inference")
def test_real_inference_regenerates_all_historical_shola_ranks():
    from training.evaluation.real_replay import regenerate_rankings

    root = Path(__file__).resolve().parents[2]
    frozen = json.loads((root / ".shola/fieldpack-v4/result.json").read_bytes())
    expected = {trial["code"]: [r["id"] for r in trial["ranked"]] for trial in frozen["trials"]}
    assert regenerate_rankings(root) == expected
