from analysis_core import analyse, PACK

def test_holdouts_require_repeated_labels_and_recalculate_groups(tmp_path):
    csv=tmp_path/'labels.csv'
    csv.write_text('filename,start,end,ebird_code\na.wav,0,9,mawthr1\na.wav,0,9,grewar3\na.wav,0,1,lblwar1\nb.wav,0,9,grewar3\nb.wav,0,9,mawthr1')
    d=analyse([('a.wav',PACK/'replay/0184.wav'),('b.wav',PACK/'replay/0185.wav'),('labels.csv',csv)],lambda *_:None)
    assert {t['code'] for t in d['trials']}=={'mawthr1','grewar3'}
    assert all(t['support']==6 and len(t['baseline'])==5 for t in d['trials'])
    assert d['trial']['target']=='Malabar Whistling-Thrush'
