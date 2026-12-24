"""Read-only validation-head archive inspection and experimental audio scoring."""

from functools import lru_cache
import csv
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile, BadZipFile

import numpy as np
from fastapi import APIRouter, HTTPException

from sprint.training.artifacts import load_head
from sprint.training.heads import WIDTHS
from training.features.audio import MODEL_SHA, LABELS_SHA, PREPROCESSING
from training.features.manifests import SESSION03_SHA

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = Path(__file__).resolve().parent / 'models'
BUNDLE = ROOT / 'training/colab/shola_session04_bundle.zip'
BUNDLE_SHA = 'c2aa690b9c7a5a8e6b64d3ea77405bd637c0da6debc87e37d60749802918881f'
router = APIRouter(prefix='/api/unified/models')


@lru_cache(maxsize=1)
def _pins():
    if sha256(BUNDLE.read_bytes()).hexdigest() != BUNDLE_SHA:
        raise ValueError('Support bundle mismatch')
    with ZipFile(BUNDLE) as bundle:
        frozen = bundle.read('frozen/shola_session03_results.zip')
        labels = bundle.read('models/labels.csv')
    if sha256(labels).hexdigest() != LABELS_SHA:
        raise ValueError('Vocabulary mismatch')
    indices = {row['ebird_code']: int(row['ix']) for row in csv.DictReader(
        labels.decode('utf-8-sig').splitlines())}
    if sha256(frozen).hexdigest() != SESSION03_SHA:
        raise ValueError('Frozen source mismatch')
    with ZipFile(BytesIO(frozen)) as source:
        classes = {'western_ghats': json.loads(source.read('pilot_species.json'))['codes'],
                   'esc50': json.loads(source.read('session03_summary.json'))['esc_admitted_categories']}
        manifests = json.loads(source.read('manifest_hashes.json'))
        evidence = {name: sha256(source.read(name)).hexdigest() for name in (
            'positive_intervals.jsonl', 'species_mapping.json', 'unknown_species.json',
            'dataset_inventory.json', 'split_policy.json', 'annotation_audit.json')}
    return classes, manifests, evidence, [indices[c] for c in classes['western_ghats']]


def _hash_string(value, length=64):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{%d}' % length, value) is not None


def _load(folder):
    classes, manifests, evidence, indices = _pins()
    archive = folder / 'shola_validation_heads.zip'
    if archive.is_symlink() or archive.stat().st_size > 2_000_000:
        raise ValueError('Invalid archive')
    expected = {f'{dataset}/head.{ext}' for dataset in WIDTHS for ext in ('json', 'npz')}
    heads, reports, shared = {}, {}, None
    with ZipFile(archive) as z, TemporaryDirectory() as temp:
        entries = z.infolist()
        if len(entries) != 4 or {e.filename for e in entries} != expected:
            raise ValueError('Unexpected archive members')
        if any(e.file_size > (150_000 if e.filename.endswith('.json') else 400_000) for e in entries):
            raise ValueError('Oversized member')
        for dataset in WIDTHS:
            metadata = json.loads(z.read(f'{dataset}/head.json'))
            p = metadata['provenance']
            if (not isinstance(p, dict) or metadata.get('dataset') != dataset or metadata.get('classes') != classes[dataset]
                    or len(classes[dataset]) != WIDTHS[dataset] or p.get('kind') != 'session04a'
                    or p.get('session03_sha256') != SESSION03_SHA or p.get('encoder_sha256') != MODEL_SHA
                    or p.get('vocabulary_sha256') != LABELS_SHA or p.get('preprocessing') != PREPROCESSING
                    or p.get('embedding_dimensions') != 1280 or p.get('embedding_dtype') != 'float32'
                    or p.get('embedding_normalization') != 'l2' or not _hash_string(p.get('feature_version'), 20)
                    or not _hash_string(p.get('feature_config_sha256'))
                    or p.get('source_manifest_hashes') != manifests or p.get('source_evidence_hashes') != evidence
                    or p.get('regional_birdnet_indices') != (indices if dataset == 'western_ghats' else None)
                    or set(p.get('fit_split_manifest_sha256', {})) != {'train', 'validation'}
                    or not all(_hash_string(v) for v in p['fit_split_manifest_sha256'].values())):
                raise ValueError('Head provenance mismatch')
            identity = {k: v for k, v in p.items() if k != 'regional_birdnet_indices'}
            if shared is not None and shared != identity:
                raise ValueError('Heads have different feature provenance')
            shared = identity
            numeric = z.read(f'{dataset}/head.npz')
            with ZipFile(BytesIO(numeric)) as inner:
                members = inner.infolist()
                if (len(members) != 1 or members[0].filename != 'prototypes.npy'
                        or members[0].file_size > WIDTHS[dataset] * 1280 * 4 + 256):
                    raise ValueError('Invalid numeric member')
                with inner.open(members[0]) as array:
                    if np.lib.format.read_magic(array) != (1, 0):
                        raise ValueError('Unsupported numeric format')
                    shape, fortran, dtype = np.lib.format.read_array_header_1_0(array)
                    if shape != (WIDTHS[dataset], 1280) or fortran or dtype != np.dtype('<f4'):
                        raise ValueError('Invalid numeric shape')
            dest = Path(temp) / dataset
            dest.mkdir()
            (dest / 'head.json').write_text(json.dumps(metadata), encoding='utf8')
            (dest / 'head.npz').write_bytes(numeric)
            head, _ = load_head(dest)
            heads[dataset] = head
            validation = metadata['report']['validation']
            total = validation['eligible_queries']
            scores = validation['prototype']
            first, five = scores['top1_query_hits'], scores['top5_query_hits']
            if not all(type(v) is int for v in (total, first, five)) or not 0 <= first <= five <= total or total <= 0:
                raise ValueError('Invalid validation counts')
            reports[dataset] = {'queries': total, 'top1_hits': first, 'top5_hits': five}
    return heads, reports


def inspect_models(folder=MODEL_DIR):
    folder = Path(folder)
    if not (folder / 'shola_validation_heads.zip').exists():
        return {'state': 'absent'}
    try:
        _, reports = _load(folder)
        return {'state': 'ready', 'validation': reports}
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, OverflowError):
        return {'state': 'invalid'}


@lru_cache(maxsize=2)
def _encoder_matches(bird_stamp, labels_stamp):
    for path, expected in ((ROOT / 'models/bird.onnx', MODEL_SHA), (ROOT / 'models/labels.csv', LABELS_SHA)):
        with path.open('rb') as stream:
            from hashlib import file_digest
            if file_digest(stream, 'sha256').hexdigest() != expected:
                return False
    return True


@router.get('')
def model_status():
    return inspect_models()


@router.get('/{eid}')
def model_window(eid: str):
    from sprint.discovery import api
    snapshot = api._data
    if snapshot is None or eid not in snapshot[1]:
        raise HTTPException(404, 'Observation unavailable')
    row = next((r for r in snapshot[0] if r['id'] == eid), None)
    if not row or row.get('kind') != 'audio' or not row.get('usable') or row.get('flag'):
        raise HTTPException(422, 'Choose usable, unflagged audio')
    try:
        stamps = tuple((p.stat().st_size, p.stat().st_mtime_ns) for p in
                       (ROOT / 'models/bird.onnx', ROOT / 'models/labels.csv'))
        if not _encoder_matches(*stamps):
            raise ValueError('Local encoder mismatch')
        heads, _ = _load(MODEL_DIR)
        vector = snapshot[1][eid]
        clip_rows = [r for r in snapshot[0] if r.get('key') == row.get('key') and r.get('kind') == 'audio'
                     and r.get('usable') and not r.get('flag') and r['id'] in snapshot[1]]
        pooled = np.average([snapshot[1][r['id']] for r in clip_rows], axis=0,
                            weights=[r.get('duration', 3) for r in clip_rows])
        result = {}
        for dataset, values in (('western_ghats', vector), ('esc50', pooled)):
            head = heads[dataset]
            scores = head.score(values)
            result[dataset] = [{'class': head.classes[i], 'cosine': float(scores[i])}
                               for i in np.argsort(-scores, kind='stable')[:3]]
        return {'state': 'ready', 'experimental': result, 'baseline_window': row.get('predictions', []),
                'scope': {'western_ghats': 'window', 'esc50': 'duration-weighted clip'}}
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, OverflowError):
        raise HTTPException(409, 'Validation heads unavailable') from None
