"""Run the local Ghost Population checkpoint on survey and detector tables."""

from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import logging
from pathlib import Path
from threading import Lock
from zipfile import BadZipFile

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse


MODEL_HOME = Path(__file__).resolve().parents[1] / 'models' / 'ghost_population'
# Joblib deserializes Python objects. Only load the checkpoint produced for this workspace.
MODEL_SHA256 = '292d3ed237523156a3c1a7a38b5a2b88bca27a4a31b922a16f34e7e42a6f8fb7'
router = APIRouter(prefix='/api/ghost-population')
_run_lock = Lock()
_log = logging.getLogger(__name__)


def run_occupancy():
    model = MODEL_HOME / 'occupancy_model.joblib'
    observations = MODEL_HOME / 'observations.zip'
    if not model.is_file() or not observations.is_file():
        raise HTTPException(503, 'Add occupancy_model.joblib and observations.zip to models/ghost_population.')

    try:
        import joblib
        import numpy as np
        import sklearn
        from threadpoolctl import threadpool_limits
        from training.ghost_population import WAVES, load_data, predict
    except ImportError as exc:
        raise HTTPException(503, 'Install the Ghost Population dependencies with uv sync --frozen --extra ghost-population.') from exc

    checkpoint = model.read_bytes()
    if sha256(checkpoint).hexdigest() != MODEL_SHA256:
        raise HTTPException(503, 'The Ghost Population checkpoint does not match the trained model.')
    if sklearn.__version__ != '1.10.0':
        raise HTTPException(503, 'The Ghost Population model requires scikit-learn 1.10.0.')

    artifact = joblib.load(BytesIO(checkpoint))
    with threadpool_limits(limits=4):
        features, _, regions, _ = load_data(observations, labels=False)
        probability = predict(artifact['members'], features)
    if not np.isfinite(probability).all() or not ((probability >= 0) & (probability <= 1)).all():
        raise ValueError('Invalid occupancy probabilities')

    populations = features.index.droplevel('wave').unique()
    probabilities = probability.reshape(len(populations), len(WAVES))
    cal_sites = set(artifact['trained_cal_sites'])
    return {
        'waves': WAVES,
        'populations': [
            {'site_id': site, 'species_id': species, 'region': regions.loc[site],
             'cohort': 'CAL' if site in cal_sites else 'BLIND', 'probabilities': values.tolist()}
            for (site, species), values in zip(populations, probabilities, strict=True)
        ],
    }


@lru_cache(maxsize=1)
def _latest_run():
    return run_occupancy()


def prediction_response(*, rerun=False):
    try:
        with _run_lock:
            if rerun:
                _latest_run.cache_clear()
            result = _latest_run()
    except (OSError, ValueError, KeyError, BadZipFile) as exc:
        _log.exception('Ghost Population inference failed')
        raise HTTPException(503, 'Could not run the occupancy model. Check the local observations ZIP and server log.') from exc
    return JSONResponse(result, headers={'Cache-Control': 'no-store'})


@router.get('')
def occupancy():
    return prediction_response()


@router.post('')
def rerun_occupancy():
    return prediction_response(rerun=True)
