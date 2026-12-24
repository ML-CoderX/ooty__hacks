from fastapi.testclient import TestClient
import os
from pathlib import Path
import shutil
import subprocess
import sys

from sprint.preview import app


def test_discovery_rejects_cross_origin_writes():
    with TestClient(app) as client:
        response = client.post("/api/discovery/review", json={"id": "x", "decision": "undo"},
                               headers={"Origin": "https://example.org"})
        assert response.status_code == 403


def test_discovery_rejects_invalid_upload():
    with TestClient(app) as client:
        response = client.post("/api/discovery/import", files={"files": ("bad.wav", b"invalid", "audio/wav")})
        assert response.status_code == 422


def test_real_survey_review_and_export(tmp_path):
    cache = Path(__file__).parent / "local" / "vectors"
    if not cache.exists():
        import pytest
        pytest.skip("Prewarm the discovery vector cache to run the local survey test.")
    shutil.copytree(cache, tmp_path / "vectors")
    script = """
import time
from io import BytesIO
import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient
from sprint.preview import app
with TestClient(app) as client:
    for _ in range(180):
        data = client.get('/api/discovery').json()
        if data['state'] == 'ready':
            break
        time.sleep(1)
    assert data['state'] == 'ready', data
    assert data['summary']['observations'] == 846
    row = next(r for r in data['rows'].values() if r['kind'] == 'audio')
    assert client.get(row['media']).status_code == 200
    assert client.get(row['plot']).status_code == 200
    result = client.post('/api/discovery/review', json={'id': row['id'], 'decision': 'reference'})
    assert result.json()['reviews'][row['id']] == 'reference'
    assert client.get('/api/discovery/report').status_code == 200
    undone = client.post('/api/discovery/review', json={'id': row['id'], 'decision': 'undo'})
    assert row['id'] not in undone.json()['reviews']
    audio = BytesIO()
    t = np.arange(96000) / 32000
    signal = .15 * np.sin(2 * np.pi * 1200 * t) * (t < 2) + .12 * np.sin(2 * np.pi * 2800 * t) * (t > 1)
    sf.write(audio, signal, 32000, format='WAV')
    files = [('files', ('sample.wav', audio.getvalue(), 'audio/wav')),
             ('files', ('metadata.csv', b'Filename,Site,Timestamp\\nsample.wav,Test,2025-01-02T12:00:00+00:00\\n', 'text/csv'))]
    uploaded = client.post('/api/discovery/import', files=files)
    assert uploaded.status_code == 200, uploaded.text
    for _ in range(180):
        combined = client.get('/api/discovery').json()
        if combined['state'] == 'ready':
            break
        time.sleep(1)
    assert combined['summary']['observations'] == 847
    imported = next(r for r in combined['rows'].values() if r['name'] == 'sample.wav')
    assert imported['site'] == 'Test' and imported['time'].startswith('2025-01-02T12:00:00')
    assert client.get(imported['media']).status_code == 200
    for part in (1, 2):
        layer = client.get(f"/api/discovery/layers/{imported['id']}/{part}")
        assert layer.status_code == 200 and layer.headers['content-type'] == 'audio/wav', layer.text[:100] if layer.status_code != 200 else ''
    assert client.get(f"/api/discovery/layers/{imported['id']}/3").status_code == 422
"""
    env = dict(os.environ, SHOLA_DISCOVERY_HOME=str(tmp_path), PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([sys.executable, "-c", script], env=env, check=True, timeout=240)
