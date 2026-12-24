from fastapi.testclient import TestClient

from unified import ghost_population
from unified.server import create_app


def test_offline_occupancy_runs_and_can_be_refreshed(tmp_path, monkeypatch):
    monkeypatch.setenv('SHOLA_UNIFIED_HOME', str(tmp_path / 'surveys'))
    calls = []

    def run_model():
        calls.append(True)
        return {'waves': ['W0', 'W1'], 'populations': [
            {'site_id': 'SITE-001', 'species_id': 'SP01', 'region': 'CENTRAL',
             'cohort': 'BLIND', 'probabilities': [.3, .77]},
        ]}

    monkeypatch.setattr(ghost_population, 'run_occupancy', run_model)
    ghost_population._latest_run.cache_clear()
    path = '/api/ghost-population'
    try:
        with TestClient(create_app()) as client:
            first = client.get(path)
            assert first.status_code == 200
            assert first.headers['cache-control'] == 'no-store'
            assert first.json()['populations'][0]['probabilities'] == [.3, .77]
            assert client.get(path).json() == first.json()
            assert client.post(path, headers={'Origin': 'https://example.org'}).status_code == 403
            assert len(calls) == 1
            assert client.post(path, headers={'Origin': 'http://testserver'}).json() == first.json()
            assert len(calls) == 2
    finally:
        ghost_population._latest_run.cache_clear()


def test_missing_bundle_does_not_break_the_app(tmp_path, monkeypatch):
    monkeypatch.setenv('SHOLA_UNIFIED_HOME', str(tmp_path / 'surveys'))
    monkeypatch.setattr(ghost_population, 'MODEL_HOME', tmp_path / 'missing-model')
    ghost_population._latest_run.cache_clear()
    with TestClient(create_app()) as client:
        assert client.get('/').status_code == 200
        assert client.get('/ghost-population').status_code == 200
        result = client.get('/api/ghost-population')
        assert result.status_code == 503
        assert 'observations.zip' in result.json()['detail']
