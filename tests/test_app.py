from fastapi.testclient import TestClient
from pathlib import Path
from app import create_app

PACK = Path("FieldPack")

def test_import_review_and_export(tmp_path):
    clip = (PACK/"replay/0184.wav").read_bytes()
    frame = next((PACK/"camera").glob("*.jpg")).read_bytes()
    files = [("a.wav",clip),("copy.wav",clip),("bad.flac",b"oops"),("photo.jpg",frame),
             ("metadata.csv",b"file,station,timestamp,habitat\na.wav,A,2026-01-01T00:00:00Z,forest\nphoto.jpg,A,2026-01-01T00:00:01Z,forest")]
    with TestClient(create_app(tmp_path, demo=False)) as c:
        response = c.post("/api/import", files=[("files",f) for f in files],data={"name":"Bonus"})
        assert response.status_code == 200
        key = response.json()["id"]
        url = "/api/runs/"+key
        d = c.get(url).json()
        assert d["state"]=="ready" and d["duplicates"]==1 and len(d["issues"])==1
        assert d["files"]==2 and len(d["rows"])==5
        row = next(r for r in d["rows"] if r["kind"]=="audio")
        assert row["site"]=="A" and row["links"] and row["habitat"]=="forest"
        assert c.get(url+"/play/"+row["id"]).content.startswith(b"RIFF")
        assert c.get(url+"/plot/"+row["id"]).content.startswith(b"\x89PNG")
        assert c.post(url+"/review",json={"id":row["id"],"decision":"verify"}).is_success
        out = c.get(url+"/export").json()
        assert out["reviews"][row["id"]]=="verify"
        assert str(tmp_path) not in str(out)
        assert c.post(url+"/review",json={"id":row["id"],"decision":"undo"}).is_success
        assert not c.get(url).json()["reviews"]
        assert c.get("/api/runs/none").status_code==404
        assert c.get(url+"/play/not-here").status_code==404

def test_bad_batch_preserves_history(tmp_path):
    with TestClient(create_app(tmp_path,demo=False)) as c:
        rid=c.post("/api/import",files={"files":("a.json",b"{}")}).json()["id"]
        assert c.get("/api/runs/"+rid).json()["state"]=="failed"
        assert c.get("/api/runs").json()[0]["issues"]
        assert c.post("/api/import",files={"files":("bad.exe",b"bad")}).status_code==400
