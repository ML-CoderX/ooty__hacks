"""Turn independent media files into inspectable events without training on imports."""
from collections import defaultdict
from datetime import datetime, timedelta
from functools import lru_cache
import csv, hashlib, io, json, math, re
from pathlib import Path

import numpy as np
from PIL import Image
import soundfile as sf

from engine import Engine, ROOT, decide, linked, shortlist

PACK = ROOT/"FieldPack"
AUDIO = {".wav",".flac",".ogg",".mp3"}
IMAGE = {".jpg",".jpeg",".png",".webp"}
META = {".csv",".json"}
RATE = 32000
HOLDOUT = "mawthr1"

@lru_cache(maxsize=1)
def model():
    return Engine()

def digest(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp,"sha256").hexdigest()

def table(path):
    if path.stat().st_size > 24_000_000:
        raise ValueError("Metadata exceeds 24 MB")
    data = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower()==".json":
        rows=json.loads(data)
        if isinstance(rows,dict):
            rows=rows.get("records",rows.get("images",[rows]))
        if not isinstance(rows,list):
            raise ValueError("Expected a JSON array")
        return rows
    return list(csv.DictReader(io.StringIO(data), delimiter=";" if data.partition("\n")[0].count(";")>data.partition("\n")[0].count(",") else ","))

def parse_meta(items,issues):
    info=defaultdict(dict)
    boxes=defaultdict(list)
    conflicts=set()
    for name,path in items:
        if path.suffix.lower() not in META:
            continue
        invalid=0
        try:
            for raw in table(path):
                if not isinstance(raw,dict):
                    invalid+=1
                    continue
                row={re.sub("[^a-z0-9]","",str(k).lower()): str(v).strip()[:300] for k,v in raw.items() if v is not None}
                def get(*keys):
                    return next((row[k] for k in keys if row.get(k)),"")
                f=get("filename","file","path","filepath","recording","audio","image","media").replace(chr(92),"/").split("/")[-1].lower()
                if not f:
                    invalid+=1
                    continue
                fields=dict(site=get("site","siteid","station","stationid","location","deployment","sensorid"),
                            time=get("timestamp","datetime","datecaptured","recordedat","time","date"),
                            habitat=get("habitat","ecosystem","biome"),category=get("category"),
                            expected=get("expectedspecies","checklist"))
                if fields["time"]:
                    try:
                        datetime.fromisoformat(fields["time"])
                    except ValueError:
                        issues.append(f"{f} · invalid timestamp")
                        fields["time"]=""
                for k,v in fields.items():
                    if not v or (f,k) in conflicts:
                        continue
                    if k in info[f] and info[f][k]!=v:
                        conflicts.add((f,k))
                        info[f].pop(k)
                        issues.append(f"{f} · conflicting {k} excluded")
                    else:
                        info[f][k]=v
                if get("starttimes","start","starttime"):
                    try:
                        start=float(get("starttimes","start","starttime"))
                        end=float(get("endtimes","end","endtime"))
                        if not (0<=start<end<1e8):
                            raise ValueError
                        boxes[f].append((start,end,get("speciesebirdcode","ebirdcode","species","label"),
                                         get("lowfreqhz"),get("highfreqhz")))
                    except ValueError:
                        invalid+=1
            if invalid:
                issues.append(f"{name} · {invalid} rows missing a filename or valid interval")
        except Exception as ex:
            issues.append(f"{name} · {type(ex).__name__} while reading metadata")
    for f,seq in boxes.items():
        boxes[f]=sorted(set(seq))
        if len(boxes[f])<len(seq):
            issues.append(f"{f} · repeated annotation rows merged")
    return info,boxes

def read_audio(path,start=0,length=10):
    with sf.SoundFile(path) as f:
        if not 4000<=f.samplerate<=384000 or f.channels>16:
            raise ValueError("Unsupported channel count or rate")
        f.seek(int(start*f.samplerate))
        data=f.read(round(length*f.samplerate),dtype="float32",always_2d=True).mean(axis=1)
        if f.samplerate!=RATE:
            n=round(len(data)*RATE/f.samplerate)
            if n and len(data):
                data=np.fft.irfft(np.fft.rfft(data),n=n)*(n/len(data))
        return np.nan_to_num(data).clip(-1,1)

def contrasts(audio,offset,boxes):
    """Mean band power in each marked interval against unmarked time in the same clip."""
    n=len(audio)//800
    times=offset+(np.arange(n)+.5)/40
    clean=np.ones(n,dtype=bool)
    spans={}
    for b in boxes:
        a,z=b['start'],b['end']
        if z<=offset or a>=offset+n/40:
            continue
        mask=(times>=a)&(times<z)
        clean &= ~mask
        lo,hi=b['low'],b['high']
        if lo is not None and hi is not None and 0<=lo<hi<=16000 and mask.sum()>=4:
            spans[(a,z,lo,hi)]=mask
    if not spans or clean.sum()<10:
        return []
    power=np.abs(np.fft.rfft(audio[:n*800].reshape(n,800)*np.hanning(800),axis=1))**2
    bins=np.arange(401)*40
    out=[]
    for (a,z,lo,hi),active in sorted(spans.items()):
        band=(bins>=lo)&(bins<=hi)
        if band.any():
            energy=power[:,band].mean(axis=1)
            ratio=(energy[active].mean()+1e-12)/(energy[clean].mean()+1e-12)
            out.append(dict(start=a,end=z,low=lo,high=hi,db=round(10*math.log10(ratio),1)))
    return out

def plot(x):
    x=np.pad(x,(0,max(0,1024-len(x))))
    frames=np.lib.stride_tricks.sliding_window_view(np.pad(x,512),1024)[::160]
    stft=np.fft.rfft(frames*np.hanning(1024),axis=1).T/512
    db=20*np.log10(np.abs(stft[:257][::-1])+1e-7)
    stops=np.array([[5,17,18],[12,37,35],[33,73,54],[92,131,66],[210,194,71],[255,195,80],[255,249,200]])
    rgb=np.stack([np.interp(db,[-97,-84,-73,-62,-54,-44,-25],c) for c in stops.T],axis=-1)
    out=io.BytesIO()
    Image.fromarray(rgb.astype('uint8')).resize((1250,300)).save(out,'PNG')
    return out.getvalue()

def visual(path,key):
    v,clarity=model().see(path)
    preds=model().classify(path)
    regions=[dict(side=side,**model().classify(path,side)[0]) for side in ("Left","Right")]
    top=preds[0]["score"]
    blank=next((p["score"] for p in preds if p["name"]=="Blank"),0)
    status="ambiguous"
    if clarity>10:
        if top<.25:
            status="unfamiliar"
        elif top>=.8:
            status="background" if preds[0]["name"] in {"Blank","Vehicle","Human"} else "known"
    return [dict(start=0,duration=0,score=top,quality=min(1,clarity/250),status=status,
                 model="SpeciesNet 4.0.3b + DINOv2 Small",predictions=preds,
                 regions=regions,noise=blank,noiseName="Blank in top 3",vector=v,usable=clarity>10)]

def acoustic(path):
    meta=sf.info(path)
    if not 0<meta.duration<=7200:
        raise ValueError("Expected up to two hours per file")
    output=[]
    e=model()
    for base in range(0,math.ceil(meta.duration),36):
        x=read_audio(path,base,36)
        if not len(x):
            continue
        batch=np.pad(x,(0,(-len(x))%(3*RATE))).reshape(-1,3*RATE)
        scores,vecs=e.listen(batch)
        for i,(a,s,v) in enumerate(zip(batch,scores,vecs)):
            start=base+i*3
            dur=min(3.,meta.duration-start)
            if dur<.01:
                continue
            usable=bool(dur>=.5 and np.std(a)>.0004 and np.mean(np.abs(a)>.998)<.05)
            j=int(np.argmax(np.where(e.bg,s,-1)))
            tops=np.argsort(np.where(e.bg,-1,s))[-5:][::-1]
            preds=[dict(name=e.labels[k]["common_name"],code=e.labels[k]["ebird_code"],
                        score=round(float(s[k]),5)) for k in tops]
            # Concentrated, time-varying energy above the local background, not a biological probability.
            power=np.abs(np.fft.rfft(a.reshape(-1,800),axis=1))[:,8:201]
            crest=np.percentile(np.max(power,axis=1)/(np.mean(power,axis=1)+1e-6),85)
            q=round(float(np.clip((crest-3.6)/6,0,1)),3)
            sc=preds[0]["score"]
            noise=round(float(s[j]),4)
            output.append(dict(start=start,duration=round(dur,3),score=sc,quality=q,usable=usable,model="BirdNET+ 3.0 FP16 pruned",
                predictions=preds,noise=noise,noiseName=e.labels[j]["common_name"],vector=v,
                status=decide(sc,noise,q,usable)))
    return output

def clusters(vectors,radius):
    # For DBSCAN with min_samples=2 including self, every connected pair
    # is core. Traverse cosine-neighbour components, retaining singletons.
    labels=np.full(len(vectors),-1)
    n=0
    for offset in range(0,len(vectors),128):
        near=vectors[offset:offset+128]@vectors.T >= 1-radius
        for i,mask in enumerate(near,offset):
            neighbors=np.flatnonzero(mask)
            if len(neighbors)<2:
                continue
            old=np.unique(labels[neighbors])
            old=old[old>=0]
            if len(old):
                group=old[0]
                for previous in old[1:]:
                    labels[labels==previous]=group
            else:
                group=n
                n+=1
            labels[neighbors]=group
    return labels

def feature_survey(items,issues,progress):
    """Keep every uploaded representation in its own coordinate system."""
    rows,sources=[],{}
    for index,(name,path) in enumerate(items):
        progress(index,name)
        try:
            records=table(path)
        except Exception:
            issues.append(f"{name} · unreadable feature table")
            continue
        if not records or not isinstance(records[0],dict):
            continue
        cols=[k for k in records[0] if re.fullmatch(r"(?:feature|mfcc|embedding)[_-]?\d+",str(k),re.I)]
        if len(cols)<2 or len(cols)>4096:
            issues.append(f"{name} · expected 2–4096 numbered feature, mfcc or embedding columns")
            continue
        key=digest(path)
        if key in sources:
            issues.append(f"{name} · repeated table")
            continue
        ids,events,vectors=set(),[],[]
        for i,record in enumerate(records,1):
            if len(rows)+len(events)>=4500:
                issues.append(f"{name} · 4,500 event limit")
                break
            try:
                ident=str(record.get('id') or record.get('filename') or record.get('recording_id') or '').strip()
                values=np.array([float(record[k]) for k in cols])
                norm=np.linalg.norm(values)
                if not ident or ident in ids or not np.isfinite(norm) or norm<=1e-9:
                    raise ValueError
            except (KeyError,AttributeError,ValueError,TypeError):
                continue
            ids.add(ident)
            eid=f"{key[:16]}-{i}"
            vectors.append(values/norm)
            events.append(dict(id=eid,name=ident,key=key,table=name,dimensions=len(cols),kind="feature",
                site=str(record.get("site","")),time="",habitat=str(record.get("habitat","")),links=[],truth=[],
                flag=False,start=0,duration=0,group=eid,members=1,days=0,predictions=[],score=None,
                status="ambiguous",model="Supplied vector",usable=True,quality=0))
        if len(events)!=len(records):
            issues.append(f"{name} · {len(records)-len(events)} excluded rows (missing or repeated ID, invalid vector or limit)")
        if events:
            sources[key]=str(path.resolve())
            assign(events,np.array(vectors),.19,f"F{index+1}–")
            rows.extend(events)
    return dict(rows=rows,sources=sources,files=len(sources),duplicates=0,issues=issues,trial=None,
                queue=list(dict((r["group"],r["id"]) for r in sorted(rows,key=lambda r:-r["members"])).values())[:5],
                featureOnly=True,metrics={})

def assign(events,vectors,radius,prefix):
    groups=defaultdict(list)
    for i,label in enumerate(clusters(vectors,radius)):
        if label>=0:
            groups[int(label)].append(i)
    for n,idx in groups.items():
        group=[events[i] for i in idx]
        days=len({(r["site"],r["time"][:10]) for r in group if r["site"] and r["time"] and not r["flag"]})
        # Sum all off-diagonal pair similarities without materialising a square matrix.
        s=vectors[idx].astype(float).sum(axis=0)
        cohesion=round(float((s@s-len(group))/(len(group)*(len(group)-1))),4)
        sources=len({r["key"] for r in group})
        for r in group:
            r.update(group=prefix+str(n+1).zfill(2),members=len(group),days=days,sourcesCount=sources,cohesion=cohesion)

def benchmark(rows):
    labelled=[r for r in rows if r['kind']=='audio' and not r['flag'] and any(c.strip('?') for c in r['truth'])]
    accepted=[r for r in labelled if r['status']=='known']
    def hits(n):
        return sum(any(p['code'] and p['code'] in r['truth'] for p in r['predictions'][:n]) for r in accepted)
    frames=[r for r in rows if r['kind']=='image' and r.get('category')]
    rain=[r for r in rows if r['kind']=='audio' and r.get('category')=='rain']
    aliases={'raccoon':'northern raccoon','empty':'blank'}
    return dict(labelled=len(labelled),accepted=len(accepted),top1=hits(1),top5=hits(5),
        frames=len(frames),correctFrames=sum(aliases.get(r['category'],r['category'])==r['predictions'][0]['name'].casefold() for r in frames),
        rain=len(rain),rejected=sum(r['status']=='background' for r in rain),
        alarms=sum(r['status']=='unfamiliar' for r in rain))

def evidence(event,attrs,seq,stamp,group):
    start=event["start"]
    end=start+event["duration"]
    def hz(n):
        try:
            f=float(n)
            if 0<=f<=192000:
                return f
        except ValueError:
            pass
        return None
    boxes=[dict(start=a,end=b,label=c,low=hz(l),high=hz(h)) for a,b,c,l,h in seq if a<end and b>start]
    overlap=any(x["label"]!=y["label"] and max(start,x["start"],y["start"])<min(end,x["end"],y["end"]) for x in boxes for y in boxes)
    focus=False
    if group:
        a,b,*_=next((item for item in seq if not item[2].strip("?")),seq[0])
        focus=start<=(a+b)/2<end
    pred=event['predictions'][0]
    checklist={c.strip().casefold() for c in attrs.get("expected","").split("|") if c.strip()}
    ecology="no checklist"
    if checklist:
        ecology="listed" if checklist.intersection([pred['name'].casefold(),pred.get('code','').casefold()]) else "outside checklist"
    event.update(boxes=boxes,focus=focus,auditGroup=group,overlap=overlap,ecology=ecology,
                 category=attrs.get("category","").casefold(),expected=attrs.get("expected",""),
                 multiple=sum(p['score']>=.35 for p in event['predictions'])>=2 if event.get("duration") else
                 all(p['score']>=.8 and p['name'] not in ('Blank','Vehicle','Human') for p in event['regions']))

def annotate_groups(rows,vectors):
    for kind in ("audio","image"):
        idx=[i for i,r in enumerate(rows) if r["kind"]==kind]
        if not idx:
            continue
        arr=np.array([vectors[i] for i in idx])
        for label in ("known","background"):
            pool=[j for j,i in enumerate(idx) if rows[i]["status"]==label]
            if pool:
                base=arr[pool]
                for j0 in range(0,len(idx),64):
                    sims=arr[j0:j0+64]@base.T
                    for j,sim in enumerate(sims,j0):
                        if rows[idx[j]]["status"]==label:
                            continue
                        k=int(np.argmax(sim))
                        rows[idx[j]][label+"Similarity"]=round(float(sim[k]),4)
                        rows[idx[j]][label+"Ref"]=rows[idx[pool[k]]]["id"]
        unknown=[j for j,i in enumerate(idx) if rows[i]["status"]=="unfamiliar"]
        if not unknown:
            continue
        assign([rows[idx[j]] for j in unknown],arr[unknown],.19 if kind=="audio" else .24,kind[0].upper())

def challenges(rows,vectors):
    idx=[i for i,r in enumerate(rows) if r["kind"]=="audio" and not r["flag"]]
    support=defaultdict(int)
    for i in idx:
        for code in set(rows[i]["truth"]):
            support[code]+=1
    if not support:
        return []
    names={p['ebird_code']:p['common_name'] for p in model().labels if p['ebird_code']}
    names[HOLDOUT]="Malabar Whistling-Thrush"
    trials=[]
    features=[vectors[i] for i in idx]
    for code,n in sorted(support.items(),key=lambda x:-x[1]):
        if not code or code not in names or n<5:
            continue
        masked=[]
        for i in idx:
            r=rows[i]
            score=max((p["score"] for p in r["predictions"] if p.get("code")!=code),default=0)
            masked.append(dict(r,score=score,status=decide(score,r["noise"],r["quality"],r["usable"])))
        annotate_groups(masked,features)
        def report(seq):
            return [dict(id=r["id"],hit=code in r["truth"]) for r in seq]
        trials.append(dict(code=code,target=names[code],support=n,
            baseline=report(sorted(masked,key=lambda r:r["score"])[:5]),ranked=report(shortlist(masked))))
        if len(trials)==20:
            break
    return trials

def analyse(items,progress):
    issues=[]
    if items and all(path.suffix.lower() in META for _,path in items):
        return feature_survey(items,issues,progress)
    info,boxes=parse_meta(items,issues)
    repeat=defaultdict(list)
    for f,seq in boxes.items():
        if len(seq)>=2:
            repeat[tuple(seq)].append(f)
    flags={f:i for i,group in enumerate(repeat.values(),1) if len(group)>1 for f in group}
    rows,vectors,seen,sources=[],[],set(),{}
    duplicates=0
    for index,(name,path) in enumerate(items):
        ext=path.suffix.lower()
        if ext in META:
            continue
        progress(index,name)
        key=digest(path)
        if key in seen:
            duplicates+=1
            continue
        seen.add(key)
        lower=name.lower()
        attrs=info.get(lower,{})
        when=attrs.get("time","")
        site=attrs.get("site","")
        m=re.fullmatch(r"WGH_\d+_(\d+)_(\d{8}_\d{6})\.flac",name,re.I)
        if m:
            site=site or "WGH "+m[1]
            if not when:
                try:
                    when=datetime.strptime(m[2],"%Y%m%d_%H%M%S").isoformat()+"+05:30"
                except ValueError:
                    pass
        try:
            stamp=datetime.fromisoformat(when)
        except ValueError:
            stamp=None
        try:
            kind="audio" if ext in AUDIO else "image"
            if len(rows)>=4500 or (kind=="audio" and sf.info(path).duration>(4500-len(rows))*3):
                issues.append(f"{name} · 4,500 event limit, split the batch")
                continue
            obs=acoustic(path) if kind=="audio" else visual(path,key)
            if not obs:
                raise ValueError("No observations")
        except Exception as ex:
            issues.append(f"{name} · cannot analyse ({type(ex).__name__})")
            continue
        sources[key]=str(path.resolve())
        for event in obs:
            start=event["start"]
            ident=f"{key[:16]}-{start}"
            truth=[c for a,b,c,_,_ in boxes[lower] if a<start+event["duration"] and b>start]
            vectors.append(event.pop("vector"))
            event.update(id=ident,key=key,name=name,kind=kind,site=site,habitat=attrs.get("habitat",""),
                time=(stamp+timedelta(seconds=start)).isoformat() if stamp else "",
                flag=lower in flags,truth=truth,links=[],group=ident,members=1,days=int(bool(stamp and site and lower not in flags)))
            evidence(event,attrs,boxes[lower],stamp,flags.get(lower))
            rows.append(event)
    images=[r for r in rows if r["kind"]=="image"]
    for a in rows:
        if a["kind"]=="audio" and a["site"]:
            for b in images:
                if linked(a,b):
                    a["links"].append(b["id"])
                    b["links"].append(a["id"])
    trials=challenges(rows,vectors)
    trial=next((t for t in trials if t["code"]==HOLDOUT),trials[0] if trials else None)
    annotate_groups(rows,vectors)
    return dict(metrics=benchmark(rows),rows=rows,queue=[r["id"] for r in shortlist(rows)],sources=sources,issues=issues,
                duplicates=duplicates,files=len(sources),trial=trial,trials=trials)
