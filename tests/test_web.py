from fastapi.testclient import TestClient
from app import create_app

def test_offline_entry(tmp_path):
    with TestClient(create_app(tmp_path,demo=False)) as client:
        home=client.get("/")
        assert home.is_success and "Shola Signal" in home.text
        for asset in ["desk.js","style.css","shola.png"]:
            assert client.get("/assets/"+asset).is_success
        assert client.get("/assets/../app.py").status_code==404
        assert client.post("/api/import",headers={"origin":"https://other.example"}).status_code==403
