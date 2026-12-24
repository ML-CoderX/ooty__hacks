import hashlib
import csv
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np

from unified.models import inspect_models


def test_absent_and_malformed_archive(tmp_path):
    assert inspect_models(tmp_path)['state'] == 'absent'
    (tmp_path / 'shola_validation_heads.zip').write_bytes(b'bad')
    assert inspect_models(tmp_path)['state'] == 'invalid'


def test_non_object_provenance_is_invalid(tmp_path):
    archive = tmp_path / 'shola_validation_heads.zip'
    with ZipFile(archive, 'w') as z:
        for dataset in ('western_ghats', 'esc50'):
            z.writestr(f'{dataset}/head.json', json.dumps({'provenance': []}))
            z.writestr(f'{dataset}/head.npz', b'bad')
    assert inspect_models(tmp_path)['state'] == 'invalid'


def test_real_schema_requires_pinned_classes_and_provenance(tmp_path):
    from sprint.training.artifacts import export_head
    from sprint.training.heads import Head
    bundle = Path('training/colab/shola_session04_bundle.zip')
    with ZipFile(bundle) as z:
        raw = z.read('frozen/shola_session03_results.zip')
        labels = list(csv.DictReader(z.read('models/labels.csv').decode('utf-8-sig').splitlines()))
    with ZipFile(BytesIO(raw)) as z:
        classes = {'western_ghats': json.loads(z.read('pilot_species.json'))['codes'],
                   'esc50': json.loads(z.read('session03_summary.json'))['esc_admitted_categories']}
        evidence = {name: hashlib.sha256(z.read(name)).hexdigest() for name in (
            'positive_intervals.jsonl', 'species_mapping.json', 'unknown_species.json',
            'dataset_inventory.json', 'split_policy.json', 'annotation_audit.json')}
    from training.features.audio import MODEL_SHA, LABELS_SHA, PREPROCESSING
    from training.features.manifests import SESSION03_SHA
    files = {}
    indices = {row['ebird_code']: int(row['ix']) for row in labels}
    for dataset, codes in classes.items():
        weights = np.eye(1280, dtype=np.float32)[:len(codes)]
        provenance = dict(kind='session04a', session03_sha256=SESSION03_SHA, encoder_sha256=MODEL_SHA,
                          vocabulary_sha256=LABELS_SHA, preprocessing=PREPROCESSING, feature_version='a' * 20,
                          embedding_dimensions=1280, embedding_dtype='float32', embedding_normalization='l2',
                          feature_config_sha256='b' * 64,
                          fit_split_manifest_sha256={'train': 'c' * 64, 'validation': 'd' * 64},
                          source_manifest_hashes=json.loads(__import__('zipfile').ZipFile(BytesIO(raw)).read('manifest_hashes.json')),
                          source_evidence_hashes=evidence,
                          regional_birdnet_indices=[indices[c] for c in codes] if dataset == 'western_ghats' else None)
        report = {'validation': {'eligible_queries': 10, 'parents': 10, 'prototype': {
            'top1_query_hits': 3, 'top5_query_hits': 7, 'top1_parent_mean': .3, 'top5_parent_mean': .7}}}
        folder = export_head(tmp_path / dataset, Head(dataset, tuple(codes), weights), report, provenance)
        for p in folder.iterdir():
            files[f'{dataset}/{p.name}'] = p.read_bytes()
    archive = tmp_path / 'shola_validation_heads.zip'
    with ZipFile(archive, 'w', ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    assert inspect_models(tmp_path)['state'] == 'ready'
    metadata = json.loads(files['esc50/head.json'])
    metadata['provenance']['kind'] = 'synthetic_example'
    files['esc50/head.json'] = json.dumps(metadata).encode()
    with ZipFile(archive, 'w', ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    assert inspect_models(tmp_path)['state'] == 'invalid'
