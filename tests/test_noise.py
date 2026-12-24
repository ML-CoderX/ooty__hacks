from analysis_core import PACK,acoustic,clusters
from engine import unit
import numpy as np

def test_environmental_controls_and_silence():
    events=[e for path in (PACK/"noise").glob("*.wav") for e in acoustic(path)]
    assert len(events)==10
    assert sum(r["status"]=="background" for r in events)>=6
    assert not any(r["status"]=="unfamiliar" for r in events)
    assert any(r["status"]=="known" for r in acoustic(PACK/"replay/0001-overlap.wav"))

def test_density_chain_and_isolated_point():
    v=unit(np.array([[1,.01],[1,.4],[1,.8],[-1,0]]))
    y=clusters(v,.1)
    assert y[0]==y[1]==y[2]!=-1 and y[3]==-1
