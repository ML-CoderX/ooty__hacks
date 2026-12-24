from fastapi.testclient import TestClient
from app import create_app

def test_rehearsal_is_explicitly_simulated_and_reversible(tmp_path):
    with TestClient(create_app(tmp_path,demo=False)) as c:
        data=c.post("/api/drill").json()
        run=c.get("/api/runs/"+data["id"]).json()
        assert run["simulated"] and run["state"]=="ready"
        assert run["files"]==2 and run["duplicates"]==1 and len(run["issues"])==1
        assert run["rows"][0]["links"] and run["rows"][0]["site"]=="SIM-01"
        assert "SpeciesNet" in run["rows"][-1]["model"]
        assert not run["trial"]
    with TestClient(create_app(tmp_path,demo=False)) as c:
        assert c.get("/api/runs/"+data["id"]).json()["simulated"]
