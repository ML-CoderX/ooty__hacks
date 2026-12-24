from analysis_core import PACK,read_audio

def test_same_labels_different_energy():
    from analysis_core import contrasts
    boxes=[dict(start=38,end=40.2,low=1543,high=3210),dict(start=43.2,end=45.2,low=1644,high=3363)]
    levels=[]
    for file in sorted(PACK.glob('WGH_018[456]*.flac')):
        levels.append([x['db'] for x in contrasts(read_audio(file,37),37,boxes+boxes)])
    assert len(levels)==3 and all(len(pair)==2 for pair in levels)
    assert min(levels[0])>10 and max(levels[1]+levels[2])<5
    assert contrasts(read_audio(file,37),37,[])==[]
    assert contrasts(read_audio(file,37),37,[dict(start=0,end=90,low=10,high=2000)])==[]
