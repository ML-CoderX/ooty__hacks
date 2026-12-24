"""Shola Signal local workspace. Run with uv run python app.py."""
import io, json, threading, uuid, shutil, logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from functools import lru_cache
from fastapi import FastAPI, HTTPException, BackgroundTasks, File, Form, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import soundfile as sf
from analysis_core import ROOT,PACK,AUDIO,IMAGE,META,analyse,read_audio,plot,model,contrasts

STORE=ROOT/".shola"
DEMO="fieldpack-v4"
WEB=ROOT/"web"

class Review(BaseModel):
    id:str
    decision:Literal["verify","known","background","unresolved","undo"]

def demo_items():
    return [(p.name,p) for p in sorted(PACK.rglob("*")) if p.is_file()
            and p.suffix.lower() in AUDIO|IMAGE|META and p.parent.name!="replay"
            and p.name not in ("species.csv",)]

def create_app(folder=STORE,demo=True):
    folder.mkdir(parents=True,exist_ok=True)
    lock=threading.RLock()
    worker=threading.Lock()
    jobs={}
    for f in sorted(folder.glob("*/result.json"),key=lambda p:p.parent.stat().st_ctime):
        try:
            d=json.loads(f.read_text(encoding="utf-8"))
            if d["id"].startswith("fieldpack-") and d["id"]!=DEMO:
                continue
            if d["id"]==DEMO:
                d["sources"]={k:str(PACK/Path(p).relative_to(next(t for t in Path(p).parents if t.name=="FieldPack"))) for k,p in d["sources"].items()}
            jobs[d["id"]]=d
        except (ValueError,KeyError,StopIteration):
            logging.warning("Cannot recover %s",f)

    def save(d):
        target=folder/d["id"]/"result.json"
        temp=target.with_suffix(".tmp")
        temp.write_text(json.dumps(d,allow_nan=False),encoding="utf-8")
        temp.replace(target)

    def begin(key,name,items):
        (folder/key).mkdir(exist_ok=True)
        jobs[key]=dict(id=key,name=name,state="waiting",done=0,total=len(items),issues=[],
                       files=0,rows=[],reviews={},sources={},queue=[],duplicates=0)

    def work(key,items):
        d=jobs[key]
        def progress(i,name):
            d.update(done=i,current=name,state="analysing")
        with worker:
            try:
                if any(p.suffix.lower() in AUDIO|IMAGE for _,p in items):
                    model()
                result=analyse(items,progress)
                if not result["files"]:
                    result["issues"].append("No readable media or feature rows. Check files and column names.")
                d.update(result,state="ready" if result["files"] else "failed",done=len(items))
                save(d)
            except Exception as ex:
                logging.exception("Analysis failed")
                d.update(state="failed",issues=[f"Analysis stopped ({type(ex).__name__}). Check the local model files and server log."])

    @asynccontextmanager
    async def lifespan(app):
        if demo and (DEMO not in jobs or jobs[DEMO]["state"]!="ready"):
            items=demo_items()
            begin(DEMO,"Western Ghats · Field pack",items)
            threading.Thread(target=work,args=(DEMO,items),daemon=True).start()
        yield

    app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None)
    from starlette.middleware.trustedhost import TrustedHostMiddleware
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost","127.0.0.1","testserver"])

    @app.middleware("http")
    async def local_only(request,call_next):
        origin=request.headers.get("origin")
        if request.method=="POST" and origin and origin!=str(request.base_url).rstrip("/"):
            return Response(status_code=403)
        return await call_next(request)

    def job(key):
        if key not in jobs:
            raise HTTPException(404,"Unknown survey")
        return jobs[key]

    def event(key,eid):
        d=job(key)
        r=next((r for r in d["rows"] if r["id"]==eid),None)
        if not r:
            raise HTTPException(404,"Unknown observation")
        return r,Path(d["sources"][r["key"]])

    @app.get("/api/runs")
    def runs():
        return [{k:v for k,v in d.items() if k not in ("sources","rows","trial","reviews")}
                for d in reversed(list(jobs.values()))]

    @app.get("/api/runs/{key}")
    def get(key:str):
        return {k:v for k,v in job(key).items() if k!="sources"}

    @app.post("/api/import")
    def upload(tasks:BackgroundTasks,files:list[UploadFile]=File(),name:str=Form("New survey")):
        key=uuid.uuid4().hex
        base=folder/key
        items=[]
        total=0
        names=set()
        if len(files)>500:
            raise HTTPException(413,"Select at most 500 files per batch")
        base.mkdir()
        for f in files:
            filename=(f.filename or "").replace(chr(92),"/").split("/")[-1]
            ext=Path(filename).suffix.lower()
            if ext not in AUDIO|IMAGE|META:
                continue
            if filename.lower() in names:
                raise HTTPException(400,"Duplicate filenames. Use unique basenames per survey.")
            names.add(filename.lower())
            total+=f.size or 0
            if total>1_000_000_000:
                raise HTTPException(413,"Split into batches under 1 GB")
            dest=base/(str(len(items))+ext)
            with dest.open("wb") as target:
                shutil.copyfileobj(f.file,target)
            items.append((filename,dest))
        if not items:
            raise HTTPException(400,"No supported files selected")
        begin(key,name.strip()[:75] or "Imported survey",items)
        tasks.add_task(work,key,items)
        return {"id":key}

    @app.post("/api/drill")
    def drill(tasks:BackgroundTasks):
        key="pairing-drill"
        if key not in jobs or jobs[key]["state"]=="failed":
            base=folder/key
            base.mkdir(exist_ok=True)
            wav=PACK/"replay/0184.wav"
            photo=next((PACK/"camera").glob("594846bb*.jpg"))
            meta=base/"simulation.csv"
            meta.write_text("filename,site,timestamp,habitat\ncall.wav,SIM-01,2026-01-01T05:00:00Z,Simulated\nframe.jpg,SIM-01,2026-01-01T05:00:04Z,Simulated\n")
            bad=base/"corrupt.wav"
            bad.write_bytes(b"intentionally invalid media")
            items=[("call.wav",wav),("copy.wav",wav),("corrupt.wav",bad),
                   ("frame.jpg",photo),("simulation.csv",meta)]
            begin(key,"Simulation · Sensor drill",items)
            jobs[key]["simulated"]=True
            tasks.add_task(work,key,items)
        return {"id":key}

    @app.get("/api/runs/{key}/image/{eid}")
    def image(key:str,eid:str):
        r,p=event(key,eid)
        if r["kind"]!="image":
            raise HTTPException(404)
        return FileResponse(p)

    @lru_cache(maxsize=48)
    def media(key,eid,mode,context):
        row,path=event(key,eid)
        if row["kind"]!="audio":
            raise HTTPException(404)
        start=max(0,row["start"]-2) if context else row["start"]
        audio=read_audio(path,start,10 if context else row["duration"])
        if mode=="plot":
            return plot(audio)
        buf=io.BytesIO()
        sf.write(buf,audio,32000,format="WAV")
        return buf.getvalue()

    @app.get("/api/runs/{key}/contrast/{eid}")
    def contrast(key:str,eid:str):
        row,path=event(key,eid)
        if row["kind"]!="audio":
            raise HTTPException(404)
        start=max(0,row["start"]-2)
        boxes=[box for r in job(key)["rows"] if r["key"]==row["key"] for box in r.get("boxes",[])]
        return contrasts(read_audio(path,start),start,boxes)

    @app.get("/api/runs/{key}/play/{eid}")
    def sound(key:str,eid:str,context:bool=True):
        return Response(media(key,eid,"play",context),media_type="audio/wav")

    @app.get("/api/runs/{key}/plot/{eid}")
    def chart(key:str,eid:str,context:bool=True):
        return Response(media(key,eid,"plot",context),media_type="image/png")

    @app.post("/api/runs/{key}/review")
    def review(key:str,action:Review):
        with lock:
            event(key,action.id)
            d=job(key)
            if action.decision=="undo":
                d["reviews"].pop(action.id,None)
            else:
                d["reviews"][action.id]=action.decision
            save(d)
            return d["reviews"]

    @app.get("/api/runs/{key}/export")
    def export(key:str):
        d=get(key)
        return JSONResponse({**d,"models":[] if d.get("featureOnly") else ["BirdNET+ 3.0 FP16 pruned","SpeciesNet 4.0.3b FP16","DINOv2 Small INT8"],
            "note":"Uncalibrated outputs. Site IDs and source filenames included. Review before sharing."},
            headers={"Content-Disposition":'attachment; filename="shola-survey.json"'})

    @app.get("/")
    def home():
        return FileResponse(WEB/"index.html")
    if WEB.exists():
        app.mount("/assets",StaticFiles(directory=WEB))
    return app

if __name__=="__main__":
    import uvicorn
    uvicorn.run(create_app(),host="127.0.0.1",port=8765)
