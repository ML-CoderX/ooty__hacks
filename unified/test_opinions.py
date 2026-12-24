from fastapi.testclient import TestClient


def test_temporal_rank_uses_only_adjacent_windows_of_same_file():
    from unified.opinions import context

    def window(start, a, b, key="one"):
        return dict(key=key,start=start,kind="audio",predictions=[
            dict(name="owl", code="owl",score=a),dict(name="frog",code="",score=b)])
    center = window(3,.38,.4)
    rows = [window(0,.5,0),center,window(6,.9,0),window(9,0,1),window(0,0,1,"two")]
    assert context(center,rows)[0] == dict(name="owl",code="owl",score=.54)
    assert context(center,[center]) == []


def test_review_api_is_read_only_and_handles_unknown_media(tmp_path,monkeypatch):
    from unified.server import create_app
    monkeypatch.setenv("SHOLA_UNIFIED_HOME",str(tmp_path))
    with TestClient(create_app()) as client:
        assert client.get("/api/second/fieldpack-v4/nonexistent").status_code==404
        assert client.get("/api/second/unknown/xyz").status_code==404
        assert "/unified/check.js" in client.get("/surveys").text
        dataset = client.get("/api/runs/fieldpack-v4").json()
        for kind in ("audio","image"):
            row = next(r for r in dataset["rows"] if r["kind"]==kind)
            result = client.get("/api/second/fieldpack-v4/"+row["id"])
            assert result.status_code==200, result.text
            payload = result.json()
            assert payload["mode"] in {"audio","detector","regions","unavailable"}
            assert {"Birds","Mammals","Insects"} <= {v["group"] for v in payload["taxa"]}
            assert all(0<=v["score"]<=1 for v in payload["taxa"])
            assert "sources" not in payload
            if kind=="image":
                assert isinstance(payload["visual"],list)
        assert dataset==client.get("/api/runs/fieldpack-v4").json()


def test_window_comparison_reproduces_frozen_cohort():
    from unified.compare import compare
    report = compare()
    assert report["windows"] == 199
    for k, baseline in (("top1",39),("top5",81)):
        scores = report[k]
        assert scores["original"] == baseline
        assert scores["nearby"] == baseline + scores["gains"] - scores["losses"]


def test_checker_recovers_when_optional_model_returns(tmp_path, monkeypatch):
    from unified.opinions import check, locate, ROOT
    from unified.second import audio
    import json
    home = ROOT / ".shola"
    data = json.loads((home/"fieldpack-v4/result.json").read_bytes())
    row = next(r for r in data["rows"] if r.get("category")=="rain")
    _, _, path = locate(home, "fieldpack-v4", row["id"])
    # Start cold even when another test has already checked this survey.
    import shutil
    path = shutil.copyfile(path,tmp_path/path.name)
    args = ("audio", path, row["start"], row["key"])
    with monkeypatch.context() as m:
        m.setattr(audio, "WEIGHTS", tmp_path)
        assert check(*args)["mode"] == "unavailable"
    assert check(*args)["mode"] == "audio"
