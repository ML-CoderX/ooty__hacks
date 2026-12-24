import json
from pathlib import Path


def test_catalog_retains_non_bird_outputs_and_camera_labels():
    static = Path(__file__).parent / "static"
    info = json.loads((static / "taxa.json").read_bytes())
    assert sum(info["coverage"].values()) == 11725
    assert info["coverage"]["Mammalia"] == 419
    assert info["labels"]["Coyote"] == "Mammalia"
    assert {"Insecta", "Amphibia", "Reptilia", "Aves"} <= set(info["coverage"])
    assert "Coyote" in info["camera_labels"]
    assert len(info["camera_labels"]) == 2498
    assert "/unified/taxa.js" in (static / "workbench.js").read_text(encoding="utf8")
