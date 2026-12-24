import io
import json
import time

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient


def test_pages_and_origin(tmp_path, monkeypatch):
    monkeypatch.setenv('SHOLA_UNIFIED_HOME', str(tmp_path / 'surveys-home'))
    from unified.server import create_app
    with TestClient(create_app()) as client:
        for path in ('/', '/surveys', '/listen', '/wildlife', '/discovery', '/ghost-population'):
            response = client.get(path)
            assert response.status_code == 200
            assert response.headers['cache-control'] == 'no-store'
        assert client.post('/api/drill', headers={'Origin': 'https://example.org'}).status_code == 403
        assert client.post('/api/unified/attach/nope', headers={'Sec-Fetch-Site': 'cross-site'}).status_code == 403
        assert client.get('/unified/../server.py').status_code == 404


def test_import_review_attach_restart(tmp_path, monkeypatch):
    monkeypatch.setenv('SHOLA_UNIFIED_HOME', str(tmp_path / 'survey'))
    from sprint.discovery import api
    monkeypatch.setattr(api, 'HOME', tmp_path / 'discovery')
    monkeypatch.setattr(api, 'pack_sources', lambda: ({}, {}, []))
    for attr, value in (('_data', None), ('_worker', None), ('_error', None), ('_registry_cache', None)):
        monkeypatch.setattr(api, attr, value)
    from unified.server import create_app
    audio = io.BytesIO()
    t = np.arange(96000) / 32000
    sf.write(audio, .15 * np.sin(2 * np.pi * 1200 * t), 32000, format='WAV')
    files = [('files', ('sample.wav', audio.getvalue(), 'audio/wav')),
             ('files', ('meta.csv', b'Filename,Site,Timestamp\nsample.wav,Test,2025-01-02T12:00:00+00:00\n', 'text/csv'))]
    def wait(client):
        for _ in range(180):
            result = client.get('/api/discovery').json()
            if result['state'] == 'ready':
                return result
            time.sleep(1)
        raise AssertionError(result)
    with TestClient(create_app()) as client:
        key = client.post('/api/import', files=files).json()['id']
        survey = client.get('/api/runs/' + key).json()
        row = next(r for r in survey['rows'] if r['kind'] == 'audio')
        assert client.post(f'/api/runs/{key}/review', json={'id': row['id'], 'decision': 'verify'}).status_code == 200
        assert client.post(f'/api/runs/{key}/review', json={'id': row['id'], 'decision': 'undo'}).status_code == 200
        client.post(f'/api/runs/{key}/review', json={'id': row['id'], 'decision': 'verify'})
        wait(client)
        assert client.post('/api/unified/attach/' + key).status_code == 200
        result = wait(client)
        imported = next(r for r in result['rows'].values() if r['name'] == 'sample.wav')
        assert imported['site'] == 'Test' and imported['time'].startswith('2025-01-02')
        assert client.post('/api/unified/attach/' + key).status_code == 200
        assert sum(r['name'] == 'sample.wav' for r in wait(client)['rows'].values()) == 1
        assert client.post('/api/discovery/review', json={'id': imported['id'], 'decision': 'reference'}).status_code == 200
        assert client.get('/api/discovery/report').status_code == 200
        other = io.BytesIO()
        sf.write(other, .15 * np.sin(2 * np.pi * 1800 * t), 32000, format='WAV')
        def survey_upload(payload, site):
            batch = [('files', ('sample.wav', payload, 'audio/wav')),
                     ('files', ('meta.csv', f'Filename,Site,Timestamp\nsample.wav,{site},2025-01-02T12:00:00+00:00\n'.encode(), 'text/csv'))]
            return client.post('/api/import', files=batch).json()['id']
        second = survey_upload(other.getvalue(), 'Other')
        assert client.post('/api/unified/attach/' + second).status_code == 200
        combined = wait(client)
        assert {r['site'] for r in combined['rows'].values()} == {'Test', 'Other'}
        assert client.post('/api/unified/attach/' + second).status_code == 200
        wait(client)
        conflicting = survey_upload(audio.getvalue(), 'Different')
        response = client.post('/api/unified/attach/' + conflicting)
        assert response.status_code == 409 and 'metadata' in response.json()['detail'].lower()
    with TestClient(create_app()) as client:
        assert client.get('/api/runs/' + key).json()['reviews'][row['id']] == 'verify'
        assert wait(client)['reviews'][imported['id']] == 'reference'
