from analysis_core import PACK, model, table

def test_camera_classification_uses_speciesnet_not_nearest_scenery():
    rows=table(PACK/"cameras.csv")
    hits=0
    for row in rows:
        preds=model().classify(PACK/"camera"/row["filename"])
        assert len(preds)==3 and 0<=preds[0]["score"]<=1
        name=preds[0]["name"].lower()
        hits+=name=={"raccoon":"northern raccoon","empty":"blank"}.get(row["category"],row["category"])
    assert hits>=8, f"{hits} correct out of 16"
