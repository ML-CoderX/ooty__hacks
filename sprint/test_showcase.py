import io
from pathlib import Path

import soundfile as sf
from fastapi.testclient import TestClient


def test_preview_launcher_uses_project_environment():
    launcher = Path(__file__).with_name("Start-Preview.cmd").read_text()
    assert 'cd /d "%~dp0.."' in launcher
    assert '.\\.venv\\Scripts\\python.exe -B -m sprint.preview' in launcher
    assert 'http://127.0.0.1:8877/' in launcher
    assert 'pause' in launcher.lower()


def test_listening_experiment_uses_shared_annotations_and_real_media():
    from sprint.preview import app

    with TestClient(app) as client:
        data = client.get("/api/listening").json()
        assert data["duration"] == 10
        assert data["intervals"] == [[1, 3.2], [6.2, 8.2]]
        clips = data["clips"]
        assert [c["id"] for c in clips] == ["0184", "0185", "0186"]
        assert [c["db"] for c in clips] == [[16.7, 19.9], [1.3, 3.9], [-5.4, 2.6]]
        for clip in clips:
            sound = client.get(clip["audio"])
            assert sf.info(io.BytesIO(sound.content)).duration == 10
            assert client.get(clip["audio"], headers={"Range": "bytes=0-3"}).content == b"RIFF"
            assert client.get(clip["plot"]).content.startswith(b"\x89PNG")
        assert client.get("/clips/9999.wav").status_code == 404
        assert client.get("/assets/desk.js").status_code == 404


def test_media_and_simulation_stay_separate():
    from sprint.preview import app

    with TestClient(app) as client:
        response = client.get("/api/evidence")
        assert response.status_code == 200
        first = response.json()
        assert not first["case"]["linked"]
        assert first["drill"]["linked"] and first["drill"]["simulated"]
        shifted = client.get("/api/evidence?shift=120").json()
        assert shifted["case"] == first["case"]
        assert shifted["drill"]["delta_seconds"] == 124 and not shifted["drill"]["linked"]
        assert client.get("/api/evidence?hide=1").json()["drill"]["image"] is None
        for item in (first["case"], first["drill"]):
            assert client.get(item["image"]["media"]).content[:2] == b"\xff\xd8"
            assert client.get(item["audio"]["plot"]).content.startswith(b"\x89PNG")
            media = client.get(item["audio"]["media"])
            assert sf.info(io.BytesIO(media.content)).duration == 3
        assert client.get("/media/fieldpack-v4/unknown").status_code == 404
        assert client.get("/api/evidence").json() == first


def test_local_preview_exposes_only_its_own_interface():
    from sprint.preview import app

    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/preview.js").status_code == 200
        assert client.get("/style.css").status_code == 200
        assert client.get("/preview.py").status_code == 404
        assert client.get("/api/runs").status_code == 404
        assert client.get("/", headers={"Host": "other.test"}).status_code == 400
