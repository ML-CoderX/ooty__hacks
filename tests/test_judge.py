import numpy as np
from fastapi.testclient import TestClient
from app import create_app
from analysis_core import PACK, analyse, annotate_groups, parse_meta, visual

def test_repeated_intervals_and_overlap_are_data_driven(tmp_path):
    annotations=tmp_path/'boxes.csv'
    annotations.write_text('filename,start,end,low_freq_hz,high_freq_hz,species,site,timestamp\n'
        'a.wav,4,5,100,200,A,S,invalid\na.wav,4.5,6,300,400,B,T,\n'
        'b.wav,4.5,6,300,400,B,S,\nb.wav,4,5,100,200,A,S,\n')
    d=analyse([('boxes.csv',annotations),('a.wav',PACK/'replay/0184.wav'),
               ('b.wav',PACK/'replay/0185.wav')],lambda *_:None)
    assert all(r['flag'] for r in d['rows'])
    assert len({r['auditGroup'] for r in d['rows']})==1
    assert [r['start'] for r in d['rows'] if r['focus']]==[3,3]
    assert d['rows'][1]['overlap'] and d['rows'][1]['boxes'][0]['low']==100
    assert 'timestamp' in str(d['issues']) and 'conflict' in str(d['issues'])
    assert not d['rows'][0]['site']
    assert d['metrics']['labelled']==0

def test_separate_regions_have_actual_inference():
    frame=visual(next((PACK/'camera').glob('594846bb*.jpg')),'')[0]
    assert len(frame['regions'])==2
    assert frame['regions'][0]['side']=='Left'
    assert all(0 < p['score']<=1 for p in frame['regions'])
    assert frame['regions'][0]!=dict(frame['regions'][1],side='Left')

def test_group_support_and_similarity():
    rows=[dict(id=str(i),key=str(i//2),site='S',time='2025-02-01',flag=False,kind='audio',status='unfamiliar') for i in range(3)]
    annotate_groups(rows,[np.array([1.,0]),np.array([1.,0]),np.array([.96,.28])])
    assert rows[0]['members']==3 and rows[0]['sourcesCount']==2 and rows[0]['days']==1
    assert .96<rows[0]['cohesion']<1

def test_feature_only_bonus_table_isolated_and_reviewable(tmp_path):
    raw=b'id,mfcc_1,mfcc_2,species,site\na,1,0,secret,S\nb,1,.05,other,S\nc,-1,0,secret,U\nd,nan,1,bad,X\na,1,0,secret,S'
    with TestClient(create_app(tmp_path,demo=False)) as client:
        k=client.post('/api/import',files={'files':('bonus.csv',raw)}).json()['id']
        url='/api/runs/'+k
        d=client.get(url).json()
        assert d['state']=='ready' and len(d['rows'])==3 and d['issues']
        a,b,c=d['rows']
        assert a['group']==b['group']!=c['group'] and a['kind']=='feature'
        assert not a['predictions'] and a['score'] is None and a['name']=='a'
        assert client.get(url+'/play/'+a['id']).status_code==404
        assert client.post(url+'/review',json={'id':c['id'],'decision':'verify'}).is_success
        export=client.get(url+'/export').json()
        assert export['reviews'][c['id']]=='verify' and export['models']==[]

def test_benchmark_and_environmental_context(tmp_path):
    m=tmp_path/'meta.csv'
    m.write_text('filename,site,habitat,expected_species,category\nframe.jpg,S,grassland,Bobcat,raccoon')
    d=analyse([('frame.jpg',next((PACK/'camera').glob('594846bb*.jpg'))),('meta.csv',m)],lambda *_:None)
    assert d['rows'][0]['ecology']=='outside checklist'
    assert d['metrics']['frames']==d['metrics']['correctFrames']==1
    assert d['metrics']['labelled']==0
