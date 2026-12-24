import hashlib
import json

from unified.colab_status import inspect_status
from unified.colab_progress import worker_command


def test_worker_command_streams_and_requires_full_approval(tmp_path):
    config = tuple(tmp_path / name for name in ('zip', 'runtime', 's03', 'drive', 'support', 'python'))
    command = worker_command(config, 'sha')
    assert '-u' in command and 'pilot' in command
    import pytest
    with pytest.raises(ValueError):
        worker_command(config, 'sha', 'full')
    assert 'EXTRACT' in worker_command(config, 'sha', 'full', 'EXTRACT')


def test_reconnect_without_config_reports_media_and_requires_launcher(tmp_path):
    media = tmp_path / 'shola_session03/media'
    media.mkdir(parents=True)
    (media / 'sample.wav').write_bytes(b'audio')
    result = inspect_status(tmp_path, None)
    assert result['media_files'] == 1
    assert result['next'] == 'Reconnect launcher configuration'


def test_stale_drive_pilot_does_not_enable_full(tmp_path):
    runtime = tmp_path / 'shola_session04'
    project = tmp_path / 'drive/MyDrive/SholaSignal'
    receipt = project / 'embeddings/pilots/old/pilot.json'
    receipt.parent.mkdir(parents=True)
    receipt.write_text(json.dumps({'status': 'PILOT PASS', 'provenance': {'bundle_sha256': 'old'}}))
    runtime.mkdir()
    config = (runtime / 'bundle.zip', runtime, tmp_path / 'shola_session03', project, runtime / 'support', runtime / 'python')
    # Isolate stale Drive provenance from the missing-worker recovery branch.
    config[0].write_bytes(b'zip')
    config[4].mkdir()
    config[5].write_bytes(b'python')
    result = inspect_status(tmp_path, config, 'new')
    assert result['next'] == 'Run pilot or reconnect runtime'
    assert result['drive_pilots'] == 1


def test_matching_local_and_drive_pilot_enables_full(tmp_path):
    runtime = tmp_path / 'shola_session04'
    work = runtime / 'work'
    work.mkdir(parents=True)
    project = tmp_path / 'drive/MyDrive/SholaSignal'
    base = {'bundle_sha256': 'current'}
    digest = hashlib.sha256(json.dumps(base, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    data = json.dumps({'status': 'PILOT PASS', 'provenance': base})
    (work / f'pilot-{digest}.json').write_text(data)
    receipt = project / 'embeddings/pilots' / digest[:20] / 'pilot.json'
    receipt.parent.mkdir(parents=True)
    receipt.write_text(data)
    config = (runtime / 'bundle.zip', runtime, tmp_path / 'shola_session03', project, runtime / 'support', runtime / 'python')
    config[0].write_bytes(b'zip')
    config[4].mkdir()
    config[5].write_bytes(b'python')
    (tmp_path / 'shola_session03/media').mkdir(parents=True)
    assert inspect_status(tmp_path, config, 'current')['next'] == 'Ready to call full'


def test_missing_worker_cannot_report_ready(tmp_path):
    config = tuple(tmp_path / name for name in ('zip', 'runtime', 's03', 'drive', 'support', 'python'))
    result = inspect_status(tmp_path, config, 'current')
    assert result['next'] == 'Reconnect launcher configuration'
