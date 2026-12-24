from pathlib import Path
import numpy as np
import soundfile as sf
from engine import Engine, decide, shortlist, linked

def test_real_models():
    e = Engine()
    x, sr = sf.read(next(Path("FieldPack").glob("WGH_0001*")), frames=96000)
    assert sr == 32000
    scores, vectors = e.listen(np.stack([x, np.zeros_like(x)]))
    assert vectors.shape == (2,1280)
    assert len(e.labels) == scores.shape[1] > 10000
    assert np.isfinite(scores).all() and not np.allclose(vectors[0], vectors[1])
    vector, clarity = e.see(next(Path("FieldPack/camera").glob("*.jpg")))
    assert vector.shape == (384,) and np.isclose(np.linalg.norm(vector),1)
    assert clarity > 0

def test_four_decisions():
    assert decide(.02,.97,.1,True) == 'background'
    assert decide(.82,.9,.6,True) == 'known'
    assert decide(.91,.01,.5,False) == 'ambiguous'
    assert decide(.04,.18,.9,True) == 'unfamiliar'
    assert decide(.25,.03,.06,True) == 'ambiguous'

def test_rank_preserves_singleton():
    rows = [dict(id=str(i),status='unfamiliar',group=str(i//2),days=2,quality=1,score=.05) for i in range(12)]
    rows.append(dict(id='rare',group='rare',status='unfamiliar',days=1,quality=.65,score=.03))
    chosen = shortlist(rows)
    assert len(chosen)==len({x['group'] for x in chosen})==5
    assert 'rare' in {x['id'] for x in chosen}

def test_retract_sensor_link():
    a = dict(site='A',time='2026-01-01T05:00:00+05:30',kind='audio')
    b = dict(a,kind='image',time='2025-12-31T23:30:20Z')
    assert linked(a,b) and not linked(a,b,60)
    assert not linked(a,dict(b,site=None))
    assert not linked(a,dict(b,time='2026-01-01T05:00:01'))
