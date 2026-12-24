"""Read-only Session 04 status. Paste this file into a Colab cell after reconnecting."""

import hashlib
import json
from pathlib import Path


def _read(path):
    try:
        value = json.loads(path.read_bytes())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def inspect_status(content=Path('/content'), config=None, bundle_sha=None):
    content = Path(content)
    runtime = content / 'shola_session04'
    project = content / 'drive/MyDrive/SholaSignal'
    media = content / 'shola_session03/media'
    if config is not None:
        archive, runtime, _, project, support, python = map(Path, config)
    else:
        archive, support, python = runtime / 'uploads/shola_session04_bundle.zip', None, None
    local = list((runtime / 'work').glob('pilot-*.json'))
    drive = list((project / 'embeddings/pilots').glob('*/pilot.json'))
    valid = False
    for path in local:
        report = _read(path)
        base = report.get('provenance')
        if (report.get('status') != 'PILOT PASS' or not isinstance(base, dict)
                or not bundle_sha or base.get('bundle_sha256') != bundle_sha):
            continue
        digest = _fingerprint(base)
        if path.name == f'pilot-{digest}.json' and _read(project / 'embeddings/pilots' / digest[:20] / 'pilot.json') == report:
            valid = True
    completed = 0
    for path in (project / 'embeddings/fit').glob('session04-*/summary.json'):
        summary = _read(path)
        contract = _read(path.parent / 'feature_config.json')
        version = summary.get('version')
        if (summary.get('status') == 'EXTRACTION COMPLETE' and summary.get('kind') == 'fit'
                and version and path.parent.name == f'session04-{version}'
                and contract.get('version') == version and contract.get('kind') == 'fit'
                and bundle_sha and contract.get('bundle_sha256') == bundle_sha
                and all(_read(path.parent / split / 'feature_manifest.json').get('version') == version
                        for split in ('train', 'validation'))):
            completed += 1
    next_step = ('Reconnect launcher configuration' if config is None or not (
                     archive.is_file() and support.is_dir() and python.is_file()) else
                 'Fit extraction complete' if completed else
                 'Ready to call full' if valid else 'Run pilot or reconnect runtime')
    return {'media_files': sum(p.is_file() for p in media.rglob('*')),
            'archive_present': archive.is_file(), 'support_present': bool(support and support.is_dir()),
            'worker_present': bool(python and python.is_file()), 'config_active': config is not None,
            'local_pilots': len(local), 'drive_pilots': len(drive), 'matching_pilot': valid,
            'completed_fit_summaries': completed, 'next': next_step}


if __name__ == '__main__':
    print(json.dumps(inspect_status(config=globals().get('_SESSION04_CONFIG'),
                                    bundle_sha=globals().get('SESSION04_BUNDLE_SHA256')), indent=2))
