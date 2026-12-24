from fastapi.testclient import TestClient


def test_funnel_protects_all_routes_and_keeps_same_origin_writes(tmp_path, monkeypatch):
    from unified.funnel import protected_app

    monkeypatch.setenv("SHOLA_UNIFIED_HOME", str(tmp_path))
    host = "shola.example.ts.net"
    password = "test-credential-not-used-in-production"
    with TestClient(protected_app(host, password), base_url=f"https://{host}") as client:
        for path in ("/", "/api/runs", "/api/discovery", "/unified/check.js", "/docs"):
            response = client.get(path)
            assert response.status_code == 401
            assert response.headers["www-authenticate"].startswith("Basic")
            assert "no-store" in response.headers["cache-control"]
        assert client.get("/", auth=("judge", "incorrect")).status_code == 401
        auth = ("judge", password)
        assert client.get("/api/runs", auth=auth).status_code == 200
        assert client.get("/", auth=auth, headers={"Host": "other.ts.net"}).status_code == 400
        for origin, expected in ((f"https://{host}", 422), ("https://elsewhere.example", 403)):
            assert client.post("/api/import", auth=auth, headers={"Origin": origin}).status_code == expected
