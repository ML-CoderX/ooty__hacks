"use strict";
import {annotationBoxes,pairs,association} from './signals.mjs';
const $ = id => document.getElementById(id);
const esc = x => String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const paths={
patterns:'M4 14l4-5 7 6 5-9M3 18h18M6 5v2m6 2V5m5 12v-4',
desk:'M3 5h18v14H3z M10 5v14 M5 9h2m-2 4h2m6-1h1l1-4 2 8 1-4h1',
camera:'M3 7h4l2-3h6l2 3h4v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
stats:'M4 20V9m5 11V4m5 16v-8m5 8V6',test:'M9 3h6m-5 0v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8',
upload:'M12 16V3m-5 5 5-5 5 5M4 14v6h16v-6',down:'M12 3v13m-5-5 5 5 5-5M4 14v6h16v-6',
wave:'M2 11v3m4-6v9m4-13v16m4-13v10m4-8v6m4-5v4',pin:'M20 10c0 5-8 12-8 12s-8-7-8-12a8 8 0 1 1 16 0M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.5',
play:'M7 4v16l13-8z',pause:'M6 5h4v14H6zM14 5h4v14h-4z',compare:'M3 7h16l-3-3m5 13H5l3 3M3 7v4m18 6v-4',
close:'M5 5l14 14M5 19 19 5',check:'M4 12l5 5L20 6',next:'M9 6l6 6-6 6',back:'M15 6l-6 6 6 6',
again:'M4 5v6h6M4 11a8 8 0 1 1 2 7',link:'M10 8l3-3a5 5 0 0 1 7 7l-3 3M14 16l-3 3a5 5 0 0 1-7-7l3-3M8 16l8-8'};
const icon=(name,size=17)=>'<svg aria-hidden="true" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" stroke="currentColor" fill="'+(['play','pause'].includes(name)?'currentColor':'none')+'" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="'+paths[name]+'"/></svg>';
const tabs=[['desk','Investigate','Investigation desk'],['camera','Camera traps','Camera traps'],['patterns','Patterns','Pattern explorer'],['stats','Survey','Survey overview'],['test','Blind test','Five-review challenge']];
let d,byId={},key='',view='desk',mode='queue',selected,query='',filter='all',timer,seq=0,notice,hidden=false,shift=false,collapsed=false,revealed=false,speed=1,win=true;
const api=()=>'/api/runs/'+key;
const source=(r,what,context=true)=>api()+'/'+what+'/'+r.id+'?context='+context;
const pct=n=>(100*n).toFixed(1)+'%';
const secs=n=>String(Math.floor(n/60)).padStart(2,'0')+':'+String(Math.floor(n%60)).padStart(2,'0');
const stamp=r=>r.time?r.time.slice(0,19).replace('T',' · '):'Time unavailable';
const tag=r=>'<span class="pill '+r.status+'">'+r.status+'</span>';
const bestLabel=r=>r.predictions[0].name;
const number=r=>r.name.match(/^WGH_(\d+)/)?.[1];
function file(r){
  if(number(r))return 'Recording '+number(r);
  if(key===pack&&r.kind==='image')return 'Camera '+r.site;
  if(key===pack&&r.category==='rain')return 'Rain sample '+(1+[...new Set(d.rows.filter(x=>x.category==='rain').map(x=>x.key))].indexOf(r.key));
  return r.name;
}
const title=r=>r.status==='known'?bestLabel(r):r.kind==='image'?(r.status==='background'?bestLabel(r):'Unresolved sighting'):r.status==='background'?r.noiseName:r.status==='ambiguous'?'Unresolved call':'Unfamiliar call';
const ctr=(action,text,cls='ghost',id='')=>'<button type="button" class="'+cls+'" data-act="'+action+'" data-id="'+esc(id)+'">'+text+'</button>';
function toast(s){clearTimeout(notice);$('toast').textContent=s;notice=setTimeout(()=>$('toast').textContent='',3800)}
async function request(url,options){
  const res=await fetch(url,options);const obj=await res.json();
  if(!res.ok)throw Error(typeof obj.detail==='string'?obj.detail:'Could not complete request');return obj;
}
function modal(title,body){
  document.querySelectorAll('audio').forEach(a=>a.pause());
  $('modalcontent').innerHTML='<div class="pad"><div class="row"><h2>'+esc(title)+'</h2><button data-act="close" aria-label="Close">'+icon('close',21)+'</button></div>'+body+'</div>';
  $('modal').showModal();
}
$('modal').onclose=()=>{stopClip();$('modalcontent').innerHTML=''};
$('import').innerHTML=icon('upload')+'Import survey';
function showImport(){
  modal('Import survey',`<form id="uploader"><p>Files stay on this device.</p>
  <label for="batch">Survey name</label><input id="batch" maxlength="75" value="New survey" required>
  <div class="drop gap" id="drop">Drop survey files here<br><small>WAV, MP3, OGG, FLAC, JPG, PNG, WebP, CSV or JSON</small>
  <div class="line gap" style="justify-content:center">${ctr('files','Choose files')}${ctr('folder','Choose folder')}</div></div>
  <input hidden type="file" id="files" multiple><input hidden type="file" id="folder" multiple webkitdirectory>
  <p id="picked" class="break">Choose recordings, photos or a table.</p>
  <details class="gap"><summary>Metadata format and limits</summary><p>Use a CSV or JSON array with columns filename, site, timestamp and habitat. Use ISO 8601 with a timezone for pairing. Optional intervals use start, end and ebird_code. For ecology checks, add expected_species with pipe-separated common names or eBird codes. Use category for camera or rain reference labels.</p><p>Feature tables alone need id and 2–4096 numbered mfcc_, embedding_ or feature_ columns. Use one vector space per file.</p>
  <p>Use unique filenames. Maximum 500 files, 1 GB and 4,500 events per survey. Split long recordings into batches. Files stay on this computer.</p></details>
  <div class="actions gap"><button id="send" type="submit" class="lime" disabled>Start analysis</button><span role="alert" id="err"></span></div></form>`);
  let list=[];
  function pick(files){
    list=[...files].filter(f=>/\.(mp3|wav|ogg|flac|png|jpg|jpeg|webp|csv|json)$/i.test(f.name)&&!/(^|\/)replay\//i.test(f.webkitRelativePath||''));
    const media=list.filter(f=>!/\.(csv|json)$/i.test(f.name)).length;
    const size=list.reduce((a,f)=>a+f.size,0);
    $('picked').textContent=media+' media · '+(list.length-media)+' metadata · '+(size/1e6).toFixed(1)+' MB · '+(files.length-list.length)+' skipped';
    const error=!list.length?'Select a supported file.':size>1e9||list.length>500?'Split this batch into smaller groups.':new Set(list.map(f=>f.name.toLowerCase())).size!==list.length?'Choose files with unique names.':'';
    $('err').textContent=error;$('send').disabled=!!error;
  }
  for(const id of ['files','folder'])$(id).onchange=e=>pick(e.target.files);
  $('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('drag')};
  $('drop').ondragleave=()=>$('drop').classList.remove('drag');
  $('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('drag');pick(e.dataTransfer.files)};
  $('uploader').onsubmit=async e=>{
    e.preventDefault();const form=new FormData();form.set('name',$('batch').value);
    list.forEach(f=>form.append('files',f));$('send').disabled=true;$('send').textContent='Importing…';
    try{const data=await request('/api/import',{method:'POST',body:form});$('modal').close();step=-1;load(data.id)}
    catch(ex){if($('err')){$('err').textContent=ex.message;$('send').disabled=false;$('send').textContent='Retry'}}
  };
}
let step=-1,pack='',labels=true,pattern='',target='';
let inTransit=false;
const stages=['Repeated labels','Overlapping calls','Recurring patterns','Camera traps','Sensor timing','Blind test','Survey report'];
let clipAudio;
function stopClip(){
  if(clipAudio){clipAudio.pause();clipAudio=null}
}
function listen(button){
  const old=clipAudio;
  if(old&&old===button.playing){old.pause();clipAudio=null;return}
  stopClip();
  const sound=new Audio(button.dataset.src);
  button.playing=sound;
  clipAudio=sound;
  const draw=playing=>{
    if(button.playing!==sound)return;
    button.innerHTML=icon(playing?'pause':'play',17);
    button.classList.toggle('playing',playing);
    button.setAttribute('aria-pressed',String(playing));
  };
  sound.onplay=()=>draw(true);
  sound.onpause=()=>draw(false);
  sound.onended=()=>{draw(false);if(sound===clipAudio)clipAudio=null};
  sound.ontimeupdate=()=>button.style.setProperty('--played',pct(sound.ended?0:sound.currentTime/sound.duration||0));
  sound.play().catch(()=>{if(clipAudio===sound){draw(false);toast('Unable to play this clip.')}});
}
function listenButton(r,context=false,label=file(r)){
  return `<button class="listen" data-act="listen" aria-label="Play ${esc(label)} at ${secs(context?Math.max(0,r.start-2):r.start)}" aria-pressed="false" data-src="${source(r,'play',context)}">${icon('play',17)}</button>`;
}
function clipBoxes(r,duration,start){
  return annotationBoxes(d.rows.filter(x=>x.key===r.key),start,duration);
}
function outline(b,i){
  return `<div class="bbox mark${i%3}" style="left:${b.left}%;width:${b.width}%;top:${b.top}%;height:${b.height}%"></div>`;
}
function comparison(items){
  return `<div class="triptych">${items.map(r=>{
    const start=Math.max(0,r.start-2);
    const end=Math.max(...d.rows.filter(x=>x.key===r.key).map(x=>x.start+x.duration));
    const boxes=clipBoxes(r,Math.min(10,end-start),start);
    return `<div class="record"><div class="identity">${listenButton(r,true)}<div><b>${esc(file(r))}</b><small>${esc(r.time?.slice(11,16)||secs(start))}</small></div></div>
      <div class="traceimage"><img src="${source(r,'plot')}" alt="Spectrogram for ${esc(file(r))}">${boxes.map(outline).join('')}</div>
      <div class="level" id="band-${r.id}">Measuring…</div></div>`
  }).join('')}</div><p class="caption">Band power shows how much louder each marked interval is than nearby audio at the same frequencies.</p>`;
}
function measure(items){
  for(const item of items){
    const el=$('band-'+item.id);
    request(source(item,'contrast')).then(values=>{
      el.innerHTML=values.slice(0,2).map((b,i)=>`<div><small>${b.start} s</small><strong class="ink${i}">${b.db>0?'+':''}${b.db.toFixed(1)} <em>dB</em></strong></div>`).join('')||'No reference';
    }).catch(()=>el.textContent='Unavailable');
  }
}
function opening(){
  const items=audit();
  $('content').innerHTML=`<section class="presentation"><h1>Which recording contains the call?</h1><p class="lead">The same two intervals were marked in all three recordings.</p>${comparison(items)}</section>`;
  measure(items);
}
async function tour(i){
  if(inTransit)return;
  inTransit=true;
  try{await navigate(i)}finally{inTransit=false}
}
async function navigate(i){
  stopClip();$('toast').textContent='';window.scrollTo(0,0);
  if(i<0||i>=stages.length){step=-1;return load(pack)}
  step=i;
  if(i===4&&!d.simulated){
    try{const run=await request('/api/drill',{method:'POST'});return load(run.id)}
    catch(e){step=-1;toast(e.message);return render()}
  }
  if(i!==4&&key!==pack)return load(pack);
  place();
  render();
}
function place(){
  if(step===-1||d.state!=='ready')return;
  window.scrollTo(0,0);
  view=['desk','desk','patterns','desk','desk','test','stats'][step];
  mode='queue';hidden=shift=revealed=false;win=labels=true;collapsed=innerWidth<=850;
  if(step===0)selected=audit()[0]||queue()[0];
  if(step===1)selected=d.rows.find(x=>x.overlap&&!x.flag)||selected;
  if(step===2)pattern='';
  crop='';
  if(step===3)selected=d.rows.findLast(x=>x.kind==='image'&&x.status==='known'&&x.regions?.length)||d.rows.find(x=>x.kind==='image'&&x.multiple)||d.rows.find(x=>x.kind==='image'&&x.status==='known')||selected;
  if(step===4)selected=d.rows[0];
}
function tourBar(){
  document.body.classList.toggle('guided',step>=0);
  $('tour').innerHTML=step<0?'':`<div class="row"><div class="brand">${icon('wave',32)} Shola Signal</div><div class="chapter"><b>${step+1} / 7</b>${stages[step]}</div><div class="line">${step?ctr('prev',icon('back')+'Back','ghost'):''}${ctr('next',(step===6?'Finish':'Next')+icon('next'),'lime')}${ctr('exit','Exit','')}</div></div><div class="track"><i style="width:${pct((step+1)/7)}"></i></div>`;
  $('guide').hidden=!pack||step>=0||d.state!=='ready';
  $('guide').innerHTML=icon('play',14)+'Start tour';
}
// Common names from FieldPack/species.csv. Imported names and codes take precedence in other surveys.
const packNames={grewar3:'Greenish Warbler',gyhcaf1:'Gray-headed Canary-Flycatcher',mawthr1:'Malabar Whistling-Thrush',rewbul:'Red-whiskered Bulbul',kerlau2:'Palani Laughingthrush',lblwar1:'Large-billed Leaf Warbler',barfly1:'Black-and-orange Flycatcher',yebbul3:'Yellow-browed Bulbul',plhpar1:'Plum-headed Parakeet',crbsun2:'Crimson-backed Sunbird',plaflo1:'Nilgiri Flowerpecker',orhthr1:'Orange-headed Thrush'};
const common=c=>!c||/^\?+$/.test(c)?'Unidentified':(key===pack?packNames[c]:null)||d.rows.flatMap(r=>r.predictions).find(p=>p.code===c)?.name||c;
function toggleLabels(){
  labels=!labels;
  const a=$('audio');
  if(!a)return;
  a.onloadedmetadata();
  $('legend').innerHTML=legend(selected);
}
function legend(r){
  const codes=[...new Set((r.boxes||[]).map(b=>b.label))];
  return ctr('labels',icon('wave',17)+(labels?'Hide labels':'Show labels'),'ghost')+(labels?codes.map((c,i)=>`<span class="ink${i%3}"><i></i>${esc(common(c))}</span>`).join(''):'');
}
function overlaps(r){
  return r.boxes?.length?`<div class="line trace" id="legend">${legend(r)}</div>`:'';
}
function rankedScores(r){
  return r.predictions.slice(0,3).map(p=>`<div class="rank"><div class="row"><b>${esc(p.name)}</b><strong>${p.score.toFixed(3)}</strong></div><div class="track"><i style="width:${pct(p.score)}"></i></div></div>`).join('');
}
function overlapScene(r){
  $('content').innerHTML=`<section class="presentation" aria-label="Overlapping calls"><h1>Two calls overlap</h1>
    <p class="lead">${esc(file(r))} has two calls marked at ${Math.max(...r.boxes.map(b=>b.start))} seconds.</p>
    <div class="duo"><div>${player(r)}${overlaps(r)}</div>
    <aside class="readout"><h3>Species scores</h3>${rankedScores(r)}
    <p>${r.truth.includes(r.predictions[0].code)?'The top suggestion matches one of the field labels.':'The top suggestion differs from both field labels.'}</p></aside></div></section>`;
  wirePlayer(r);
}
function groupsScene(){
  const groups=groupBy(d.rows.filter(x=>x.members>1),x=>x.group).sort((a,b)=>b.length-a.length);
  const g=groups.find(x=>x[0].group===pattern)||groups[0];
  const files=groupBy(g,x=>x.key);
  const rows=files.slice(0,2).map(f=>{
    const sample=f[Math.floor(f.length/2)];
    const all=d.rows.filter(x=>x.key===sample.key);
    const total=all.length;
    const marks=all.map(x=>`<i class="${x.group===sample.group?'found':''}"></i>`).join('');
    return `<div class="samplecard"><div class="identity">${listenButton(sample)}<div><b>${esc(file(sample))}</b><small>${esc(sample.site)} · ${secs(sample.start)}</small></div></div>
      <div class="traceimage"><img src="${source(sample,'plot',false)}" alt="Three-second excerpt"></div>
      <div class="ticks">${marks}</div><small>${f.length} of ${total} clips in this recording</small></div>`;
  }).join('');
  $('content').innerHTML=`<section class="presentation"><div class="row"><h1>${g.length} clips from ${files.length} recording${files.length===1?'':'s'}</h1>
    <select id="groups" aria-label="Select pattern">${groups.map(x=>`<option value="${x[0].group}" ${x===g?'selected':''}>Group ${x[0].group} · ${x.length} clips</option>`).join('')}</select></div>
    <p class="lead">Highlighted segments show where the same pattern recurs.</p><div class="twosamples">${rows}</div>
    <p class="caption">Repeated sounds can come from one animal or a shared background.</p></section>`;
  $('groups').onchange=e=>{stopClip();pattern=e.target.value;groupsScene()};
}
let crop='';
function cameraScene(r){
  const left=crop==='Left';
  const subject=crop?r.regions.find(x=>x.side===crop):r.predictions[0];
  const image=source(r,'image');
  $('content').innerHTML=`<section class="presentation camera-scene"><div class="duo">
    <div class="enlarge ${crop?'cropped':''} ${crop==='Right'?'rightside':''}"><img style="object-position:${crop?(left?'left':'right'):'center'} center" alt="Original camera trap photograph" src="${image}"></div>
    <aside><h1>${esc(title(r))}</h1><p class="lead">Camera ${esc(r.site)} · ${esc(r.time.slice(0,10))}</p><div class="row"><h3>${crop?crop+' half':'Full frame'}</h3><strong>Score ${subject.score.toFixed(3)}</strong></div>
    <div class="crops">${r.regions.map(p=>ctr('crop',`<div class="cropimg ${p.side==='Right'?'rightside':''}"><img src="${image}" style="object-position:${p.side.toLowerCase()} center" alt=""></div><small>${p.side==='Left'?'Left half':'Right half'}</small><b>${p.name==='Blank'?'No animal seen':esc(p.name)}</b><span>${p.score.toFixed(3)}</span>`,'crop '+(crop===p.side?'selected':''),p.side)).join('')}</div>
    ${crop?ctr('crop','Show full frame','ghost',''):'<p class="caption">Select a half to inspect it.</p>'}
    </aside></div></section>`;
}
function sensorScene(r){
  const photo=d.rows.find(x=>x.kind==='image');
  const offset=shift?120:0;
  const delta=Math.abs(Date.parse(photo.time)-Date.parse(r.time))/1000+offset;
  const linked=!hidden&&pairs(r,[photo],offset).length;
  const clock=(x,extra=0)=>new Date(Date.parse(x.time)+extra*1000).toISOString().slice(11,19);
  $('content').innerHTML=`<section class="presentation timing"><div class="row"><h1>${hidden?'Recorder only':linked?'Same site, four seconds apart':'Outside the 30-second window'}</h1><span class="simulation">Simulated timing</span></div>
    <p class="lead">These files come from different places. The site and timestamps are staged.</p>
    <div class="pair">
      <div><div class="row"><h3>Audio recorder</h3><b>${clock(r)}</b></div><div class="media"><img src="${source(r,'plot')}" alt="Audio recording">${listenButton(r,true)}</div>
        <div class="row"><strong>${esc(title(r))}</strong><span>Score ${r.score.toFixed(3)}</span></div></div>
      <div class="join ${linked?'valid':''}">${icon(linked?'link':'close',28)}<strong>${hidden?'Hidden':delta+' s apart'}</strong><small>${linked?'Linked':'No link'}</small></div>
      <div><div class="row"><h3>Camera trap</h3><b>${hidden?'—':clock(photo,offset)}</b></div>
      <div class="media">${hidden?icon('camera',55):`<img class="night" alt="Night view of a raccoon" src="${source(photo,'image')}">`}</div>
      <div class="row"><strong>${hidden?'Camera hidden':esc(title(photo))}</strong><span>${hidden?'':'Score '+photo.score.toFixed(3)}</span></div></div>
    </div><div class="actions">${ctr('shift',shift?'Reset time':'Shift camera +2 min','lime')}${ctr('hide',hidden?'Restore sensor':'Hide camera')}</div></section>`;
}
function challenge(){
  const t=d.trials?.find(x=>x.code===target)||d.trial;
  const trials=d.trials||[t];
  const hits=k=>trials.filter(x=>x[k].some(y=>y.hit)).length;
  const col=(k,label)=>`<section class="method"><div class="row"><h3>${label}</h3>${revealed?`<b>${t[k].filter(x=>x.hit).length} / ${t[k].length} matches</b>`:''}</div>
    ${t[k].map((item,i)=>{
      const r=byId[item.id],label=revealed?file(r):"Clip "+(i+1);
      return `<div class="cliprow ${revealed&&item.hit?'matched':''}"><span>${i+1}</span>${listenButton(r,false,label)}
        <img alt="" src="${source(r,'plot',false)}"><div>${esc(label)}<small>${revealed?secs(r.start):r.duration+' s'}</small></div>
        ${revealed&&item.hit?'<b aria-label="Match">'+icon('check',22)+'</b>':''}</div>`
    }).join('')}</section>`;
  $('content').innerHTML=`<section class="presentation challenge"><div class="row"><h1>${revealed?esc(t.target):'Find the hidden species'}</h1>${ctr('reveal',revealed?'Hide results':'Reveal results','lime')}</div>
    <p class="lead">${revealed?'Across all tests, Shola Signal found '+hits('ranked')+' of '+trials.length+' species. Lowest confidence found '+hits('baseline')+'.':'Each method picks up to five clips with one species hidden from scoring.'}</p>
    <div class="methods">${col('baseline','Lowest confidence')}${col('ranked','Shola Signal')}</div>
    <div class="row trialfoot"><small>${revealed?'A match means the clip overlaps a field label.':'The first list takes the weakest species scores. The second favours distinct sounds.'}</small>${revealed?ctr('alltrials','All '+trials.length+' results '+icon('next'),'ghost compact'):''}</div>
    ${step<0?'<details><summary>How the test works</summary><p>We hide one species score, regroup the clips, then check the selected clips against field labels. The model may already know the species. This test measures review order on this survey.</p></details>':''}</section>`;
}
const reviewNames={verify:'Investigate',unresolved:'Unsure',background:'Background',known:'Known'};
function decisions(){
  const saved=Object.entries(d.reviews).filter(([id])=>byId[id]);
  return `<div class="decisions"><div class="row"><h3>Review decisions</h3><b>${saved.length} saved</b></div>
    <div class="savedlist">${saved.map(([id,what])=>{
      const r=byId[id];
      return `<div class="saved"><span>${esc(file(r))} ${r.kind==='audio'?' / '+secs(r.start):''}</span><b>${esc(reviewNames[what])}</b></div>`
    }).join('')||'<p>No decisions saved yet.</p>'}</div></div>`;
}
function closing(){
  const m=d.metrics;
  const line=(label,x,n)=>`<div class="rank"><div class="row"><b>${label}</b><strong>${x} / ${n}</strong></div><div class="track"><i style="width:${pct(n?x/n:0)}"></i></div></div>`;
  $('content').innerHTML=`<section class="presentation closing"><div class="row"><h1>Survey report</h1><a class="btn" href="${api()}/export" download>${icon('down')}Export JSON</a></div>
  <p class="lead">${d.files} files, including ${m.frames} photographs. The recordings yielded ${d.rows.filter(x=>x.kind==='audio').length} audio clips.</p>
  <div class="methods"><div class="readout"><h3>Agreement with field labels</h3>
    ${line('First audio suggestion',m.top1,m.accepted)}${line('Any of five suggestions',m.top5,m.accepted)}${line('First camera suggestion',m.correctFrames,m.frames)}${line('Rain marked as background',m.rejected,m.rain)}
    <p>Audio scores cover ${m.accepted} accepted clips out of ${m.labelled} with field labels.</p></div>
    <div class="readout">${decisions()}<p>The export includes filenames and site IDs.</p></div></div></section>`;
}
function present(){
  switch(step){
    case 0:return opening();
    case 1:return overlapScene(selected);
    case 2:return groupsScene();
    case 3:return cameraScene(selected);
    case 4:return sensorScene(selected);
    case 5:return challenge();
    case 6:return closing();
  }
}
document.addEventListener('keydown',e=>{
  if(step<0||$('modal').open||e.altKey||e.ctrlKey||e.metaKey||e.repeat||['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName))return;
  if(e.key==='ArrowRight')tour(step+1);
  if(e.key==='ArrowLeft'&&step>0)tour(step-1);
  if(e.key==='Escape')tour(-1);
});
function regions(r){
  if(!r.regions)return '';
  return `<div class="row regiontitle"><h3>Frame comparison</h3><small>${r.multiple?'Both sides flagged · check for multiple subjects':'Left and right halves'}</small></div><div class="halves">${r.regions.map(p=>`<div><span class="tag">${p.side}</span> ${esc(p.name)} <span class="mono">${p.score.toFixed(3)}</span></div>`).join('')}</div><small>The same animal can cross the centre line. Verify the full frame.</small>`
}
function sensor(r){
  const a=r.kind==='audio',matches=hidden?[]:pairs(r,d.rows,shift?120:0);
  const other=matches[0];
  const verdict=other?association(r,other):'Unpaired';
  const delta=other?Math.round(Math.abs(Date.parse(other.time)-Date.parse(r.time)+(shift?(a?120000:-120000):0))/1000):null;
  const text=hidden?'Second sensor excluded. The original score is unchanged.':other?
    (verdict==='Matching labels'?'Consistent suggestions. Verify identity independently.':verdict==='Context only'?'The timing matches. The caller is still unknown.':'Keep the two observations separate for review.') :
    shift&&r.links.length?'The clock correction removed this link.':'A link needs the same site and timezone-aware times within 30 seconds.';
  return `<section class="sensor"><div class="row"><h3>Sensor check</h3><span class="count">${matches.length} linked</span></div>
   <div class="bridge"><div>${icon(a?'wave':'camera',22)}<strong>${r.score.toFixed(3)}</strong><small>${a?'Call':'Frame'} score</small></div><div class="connector ${other?'joined':''}">${icon('link')}<small>${delta===null?'No link':delta+' s apart'}</small></div>
   <div>${other&&a?'<img alt="Paired camera frame" src="'+source(other,'image')+'">':icon(a?'camera':'wave',22)}<b>${other?esc(title(other)):hidden?'Hidden':'No match'}</b></div></div>
   <div class="actions">${ctr('hide',hidden?'Restore sensor':(a?'Hide camera':'Hide recorder'),'ghost compact')}${ctr('shift',shift?'Reset time':'Shift camera +2 min','ghost compact')}</div>
   <p><b>${verdict}.</b> ${text}</p>${matches.slice(0,5).map(b=>caseBtn(b)).join('')}${!r.links.length&&!d.simulated?ctr('drill','Try simulated pairing '+icon('next',14),'sectionlink'):''}</section>`
}
function features(){
  const r=selected;
  $('content').innerHTML=`<div class="panel pad"><div class="row"><h2>Feature table</h2><a class="btn" href="${api()}/export" download>Export JSON</a></div><p>${d.rows.length} supplied vectors · Cosine grouping within each table. No media or species scores.</p>
   <div class="note">${esc(r.name)} · ${esc(r.table)} · ${r.dimensions} dimensions · ${r.members>1?r.group+' · '+r.members+' rows · mean cosine '+r.cohesion:'Isolated vector'}</div>
   <div class="actions gap">${ctr('review',d.reviews[r.id]?'Undo review':'Investigate','lime',d.reviews[r.id]?'undo':'verify')}</div>
   <details class="gap"><summary>${d.issues.length} import issues</summary>${d.issues.map(i=>'<p>'+esc(i)+'</p>').join('')}</details>
   <div class="scroll gap">${d.rows.map(x=>ctr('case',esc(x.name)+' · '+(x.members===1?'Isolated':x.group+' × '+x.members)+(d.reviews[x.id]?' ✓':''),'case '+(r===x?'active':''),x.id)).join('')}</div></div>`;
}
function patterns(){
  const unknown=d.rows.filter(r=>r.status==='unfamiliar');
  const groups=groupBy(unknown.filter(r=>r.members>1),r=>r.group).sort((a,b)=>b.length-a.length);
  const chosen=groups.find(g=>g[0].group===pattern)||groups[0];
  const n=unknown.filter(r=>r.members===1).length;
  const overlaps=d.rows.filter(r=>r.overlap&&!r.flag),multi=d.rows.filter(r=>r.multiple&&r.kind==='audio');
  const g=chosen?.[0];
  const files=chosen?groupBy(chosen,r=>r.key):[];
  const samples=files.map(f=>f[0]);
  const sites=new Set(samples.map(r=>r.site).filter(Boolean));
  const dates=new Set(samples.map(r=>r.time.slice(0,10)).filter(Boolean));
  $('content').innerHTML=`<div class="row topline"><h3>${groups.length} repeating groups · ${n} isolated candidates</h3><div class="line">${overlaps.length?ctr('overlaplist',overlaps.length+' overlapping calls','ghost compact'):''}${multi.length?ctr('multi',multi.length+' possible mixed calls','ghost compact'):''}</div></div>
  <div class="grid"><aside class="panel"><div class="pad"><h3>Repeated patterns</h3></div>
   <div class="scroll">${groups.map(group=>ctr('pattern',`<div class="row"><b>${group[0].group}</b><small>${group.length} events</small></div><div class="track"><i style="width:${pct(group.length/groups[0].length)}"></i></div>`,'groupbar '+(group===chosen?'active':''),group[0].group)).join('')||'<p class="pad">No repeating groups.</p>'}</div></aside>
  <section class="panel pad">${!g?'<h2>Individual observations</h2><p>Review isolated signals individually.</p>'+unknown.slice(0,8).map(r=>caseBtn(r)).join(''):`<div class="row"><h2>Group ${g.group}</h2>${ctr('explore','Inspect events '+icon('next'),'ghost compact',g.id)}</div>
  <p>${g.kind==='audio'?'Sound':'Image'} similarity · ${g.cohesion?.toFixed(2)??'unavailable'}</p>
  <div class="metrics">${[[chosen.length,'Events'],[files.length,'Files'],[sites.size,'Sites'],[dates.size,'Dates']].map(([x,k])=>'<div><strong>'+x+'</strong><small>'+k+'</small></div>').join('')}</div>
  <h3>Across recordings</h3><p>One example per file. Repeated windows can share a background or an individual.</p>
  ${files.slice(0,12).map(f=>{const r=f[0];return `<div class="sample"><div class="row">${ctr('case',esc(file(r))+' '+icon('next',13),'sectionlink',r.id)}<small>${f.length} events · ${esc(r.site||'No site')}</small></div>
    ${r.kind==='audio'?`<img loading="lazy" src="${source(r,'plot',false)}" alt="Acoustic pattern"><div class="row"><small>${secs(r.start)} · ${esc(stamp(r))}</small>${listenButton(r)}</div>`:`<img class="photo" src="${source(r,'image')}" alt="Camera observation">`}</div>`}).join('')}
  <p>Shared background noise can also produce a repeating pattern.</p>`}</section></div>`;
}
function scorecard(){
  const m=d.metrics||{};
  const items=[[m.top1,m.accepted,'Audio · first choice'],[m.top5,m.accepted,'Audio · any of five'],[m.correctFrames,m.frames,'Camera · first choice'],[m.rejected,m.rain,'Rain · background']];
  const habitats=groupBy(d.rows.filter(r=>r.habitat),r=>r.habitat);
  const sources=groupBy(d.rows,r=>r.key);
  return `<div class="panel pad gap"><h2>Annotation agreement</h2>
  <div class="metrics">${items.map(([x,n,label])=>`<div><strong>${n?x+' / '+n:'—'}</strong><small>${label}</small></div>`).join('')}</div>
  <small>Audio results cover accepted clips from ${m.labelled??0} labelled examples. A dash means no reference labels.</small></div>
  ${habitats.length?`<section class="panel pad"><h2>Habitat evidence</h2><p>${sources.filter(f=>f[0].habitat).length} of ${sources.length} files have a habitat. ${sources.filter(f=>f[0].expected).length} have a local checklist.</p>
  ${habitats.map(group=>`<div class="reportline"><b>${esc(group[0].habitat)}</b> · ${group.filter(r=>r.status==='known').length} / ${group.length} accepted · ${group.filter(r=>r.ecology==='outside checklist'&&r.status==='known').length} outside checklist</div>`).join('')}</section>`:''}`;
}
function holdouts(){
  const trials=d.trials||[];
  if(!trials.length||!revealed)return '';
  const hits=key=>trials.filter(t=>t[key].some(x=>x.hit)).length;
  return `<section class="panel pad gap"><h3>Species found in five reviews</h3><p>Shola Signal ${hits('ranked')}/${trials.length} · Lowest confidence ${hits('baseline')}/${trials.length}.</p>
   
   <div class="matrix"><div class="tag">Species</div><div class="tag">Windows</div><div class="tag">Lowest</div><div class="tag">Shola</div>
   ${trials.map(t=>`${ctr('target',esc(t.target),'sectionlink',t.code)}<span>${t.support}</span>${['baseline','ranked'].map(k=>`<div class="dots" aria-label="${t[k].filter(x=>x.hit).length} hits">${t[k].map(x=>'<i class="'+(x.hit?'hit':'')+'"></i>').join('')}</div>`).join('')}`).join('')}</div><small>Each dot represents a review in rank order. Green marks a label match. Select a species to inspect the clips.</small></section>`;
}
const audit=(r)=>{const all=d.rows.filter(x=>x.focus);return all.filter(x=>x.auditGroup===(r?.auditGroup||all[0]?.auditGroup))};
function queue(){
  let rows=d.queue.map(id=>byId[id]);
  if(!rows.length)rows=d.rows.filter(r=>r.status==='ambiguous').slice(0,5);
  return rows.length?rows:d.rows.slice(0,5);
}
async function load(id=''){
  stopClip();clearTimeout(timer);const n=++seq;
  try{
    const runs=await request('/api/runs');if(n!==seq)return;
    $('survey').innerHTML=runs.map(r=>'<option value="'+r.id+'">'+esc(r.name)+'</option>').join('');
    pack=runs.find(run=>run.id.startsWith('fieldpack-'))?.id;key=id||pack||runs[0]?.id;
    if(!key){$('content').innerHTML='<div class="centred">Import a survey to begin.</div>';return}
    $('survey').value=key;
    let result=await request(api());if(n!==seq)return;
    d=result;byId=Object.fromEntries(d.rows.map(r=>[r.id,r]));
    labels=true;view='desk';query='';filter='all';mode='queue';revealed=false;hidden=shift=false;collapsed=innerWidth<=850;win=true;target=pattern='';
    selected=(d.simulated?d.rows[0]:audit()[0])||queue()[0];place();render();
    if(!['ready','failed'].includes(d.state))timer=setTimeout(()=>load(key),1300);
  }catch(ex){$('content').innerHTML='<div class="panel centred">Cannot reach the local workspace. '+ctr('retry','Reconnect')+'</div>'}
}
$('survey').onchange=e=>{step=-1;load(e.target.value)};
function render(){
  tourBar();
  $('title').textContent=d.featureOnly?'Feature explorer':tabs.find(t=>t[0]===view)[2];
  $('nav').innerHTML=d.featureOnly?'':tabs.map(([k,n])=>ctr('tab',icon(k)+n,k===view?'active':'',k)).join('');
  $('summary').textContent=d.state==='ready'?d.files+' files   /   '+d.rows.length+' observations':'';
  if(d.state!=='ready'){
    $('content').innerHTML='<div class="panel centred"><h2>'+(d.state==='failed'?'Survey needs attention':'Analysing locally…')+'</h2><p class="break">'+esc(d.issues.join(' · ')||((d.done||0)+' / '+d.total+' · '+(d.current||'Loading models')))+'</p></div>';return;
  }
  if(step>=0)return present();
  if(d.featureOnly)return features();
  if(view==='patterns')patterns();
  else if(view==='desk')desk();
  else if(view==='camera')camera();
  else if(view==='stats')stats();
  else trial();
}
function caseBtn(r,featured=false){
 const pic=r.kind==='audio'&&mode==='queue'&&view==='desk'?'<img class="caseThumb specthumb" alt="" loading="lazy" src="'+source(r,'plot',false)+'">':r.kind==='image'?'<img alt="" class="caseThumb" src="'+source(r,'image')+'">':'<span class="caseThumb">'+icon(featured?'compare':'wave',23)+'</span>';
 const name=featured?'Repeated labels':title(r)+(r.members>1?' · '+r.group:'');
 const hint=featured?audit().length+' recordings to compare':file(r)+(r.kind==='audio'?' · '+secs(r.start):'');
 return ctr('case',pic+'<span class="caseText"><span class="caseTitle">'+esc(name)+'</span><small>'+esc(hint)+'</small></span>'+(d.reviews[r.id]?icon('check'):icon('next',15)),'case '+(selected.id===r.id?'active':''),r.id);
}
function listRows(){
  const list=d.rows.filter(r=>(filter==='all'||filter===r.status||filter===r.kind||filter==='reviewed'&&d.reviews[r.id]||filter==='multiple'&&r.multiple&&r.kind==='audio'||filter==='overlap'&&r.overlap&&!r.flag)&&
    [r.name,r.site,r.habitat,r.group,...r.predictions.map(p=>p.name)].join(' ').toLowerCase().includes(query.toLowerCase()));
  $('list').innerHTML=list.map(r=>caseBtn(r)).join('')||'<p class="pad">No matching observations.</p>';
  $('matches').textContent=list.length+' results';
}
function desk(){
  const special=audit()[0],items=queue();
  $('content').innerHTML=`<div class="grid"><aside class="side panel">
    <div class="row"><h2>Review queue</h2><span class="count" id="matches">${items.length+(special&&!items.includes(special)?1:0)} cases</span>${ctr('collapse',collapsed?'Show':'Hide','mobile compact '+(collapsed?'on':''))}</div>
    <div class="tabs">${ctr('mode','Priority',mode==='queue'?'on':'','queue')}${ctr('mode','All events',mode==='all'?'on':'','all')}</div>
    ${mode==='queue'?(special?caseBtn(special,true):'')+items.filter(r=>r!==special).map(r=>caseBtn(r)).join('')+
    '<div class="hint">'+(d.queue.length?'One example from each selected pattern.':'No unfamiliar groups. Showing other events for review.')+'</div>':
    `<div class="filter"><input placeholder="Search…" aria-label="Search events" id="search" value="${esc(query)}"><select id="filter" aria-label="Filter events">${['all','audio','image','known','ambiguous','unfamiliar','background','multiple','overlap','reviewed'].map(f=>'<option '+(filter===f?'selected':'')+' value="'+f+'">'+f[0].toUpperCase()+f.slice(1)+'</option>').join('')}</select></div><div class="scroll" id="list"></div>`}</aside>
    <section class="panel detail pad" id="detail"></section></div>`;
  if(mode==='all'){
    listRows();$('search').oninput=e=>{query=e.target.value;listRows()};
    $('filter').onchange=e=>{filter=e.target.value;listRows()};
    const active=$('list').querySelector('.active');if(active)$('list').scrollTop=active.offsetTop-$('list').offsetTop;
  }
  detail();
}
function player(r){
  const start=win?Math.max(0,r.start-2):r.start;
  return `<div class="player"><div class="chart" id="chart"><img src="${source(r,'plot',win)}" alt="Spectrogram from zero to eight kilohertz"><div class="freq"><span>8 kHz</span><span>6</span><span>4</span><span>2</span><span>0</span></div><div class="cursor" id="cursor"></div></div>
    <div class="axis" id="axis"></div><div class="controls">
    <audio preload="metadata" id="audio" src="${source(r,'play',win)}"></audio><button class="lime" id="play" aria-label="Play recording">${icon('play')}</button>
    <span class="time" id="clock">${secs(start)}</span><input type="range" id="scrub" aria-label="Seek recording" min="0" max="1000" value="0">
    ${ctr('speed',speed+'×','')}${ctr('win',win?'Isolate clip':'Hear context','ghost compact')}
    <a class="download" title="Save WAV" aria-label="Save WAV" href="${source(r,'play',win)}" download="clip.wav">${icon('down')}</a></div></div>`;
}
function wirePlayer(r){
  const a=$('audio');if(!a)return;
  const start=win?Math.max(0,r.start-2):r.start;
  a.playbackRate=speed;
  const scale=()=>{
    if($('audio')!==a||!Number.isFinite(a.duration))return;
    const plot=$('chart');
    plot.querySelectorAll('.bbox,.window').forEach(el=>el.remove());
    const boxes=clipBoxes(r,a.duration,start).filter(b=>b.start<r.start+r.duration&&b.end>r.start);
    const names=[...new Set(boxes.map(b=>b.label))];
    if(win)plot.insertAdjacentHTML('beforeend','<div class="window" style="left:'+pct((r.start-start)/a.duration)+';width:'+pct(r.duration/a.duration)+'"></div>');
    if(labels)for(const b of boxes)plot.insertAdjacentHTML('beforeend',outline(b,names.indexOf(b.label)));
    $('axis').innerHTML=Array.from({length:6},(_,i)=>'<span>'+secs(start+a.duration*i/5)+'</span>').join('')};
  a.onloadedmetadata=scale;if(a.readyState)scale();
  $('play').onclick=()=>a.paused?a.play().catch(()=>toast('Unable to play this clip.')):a.pause();
  a.onplay=()=>{$('play').innerHTML=icon('pause');$('play').ariaLabel='Pause recording'};
  a.onpause=()=>{if($('play')){$('play').innerHTML=icon('play');$('play').ariaLabel='Play recording'}};
  a.ontimeupdate=()=>{if($('audio')!==a)return;const pos=a.currentTime/a.duration||0;$('cursor').style.left=pos*100+'%';$('scrub').value=pos*1000;$('clock').textContent=secs(start+a.currentTime)};
  $('scrub').oninput=e=>a.currentTime=a.duration*e.target.value/1000;
  $('chart').onclick=e=>{const rect=$('chart').getBoundingClientRect();a.currentTime=a.duration*(e.clientX-rect.left)/rect.width};
}
function detail(){
  const r=selected,a=r.kind==='audio',comparables=audit(r),special=comparables.includes(r);
  const reason=!r.usable?'Low signal quality. Check the original before assigning a species.':
    r.status==='background'?(a?'Weak wildlife evidence with diffuse energy or a strong noise match.':'The top label is a blank scene, vehicle or human.'):
    r.status==='known'?(a?'The strongest suggestion passed the audio review threshold.':'The image is clear enough to suggest a species.'):
    r.status==='unfamiliar'?(a?'Distinct spectral peaks with a weak species match. Check against persistent noise.':'Top visual score below 0.25. Check the frame for blur, habitat bias and small subjects.'):
    'Evidence falls between the decision thresholds. Verify before naming a species.';
  $('detail').innerHTML=`${d.simulated?`<div class="note" style="margin:0 0 15px">${icon("info")}<div><b>Simulated pairing</b> · Real media from unrelated locations. This drill uses staged times and site IDs. ${d.duplicates} duplicate skipped, ${d.issues.length} import issue.</div></div>`:""}<div class="heading"><div><div class="line">${tag(r)} <span class="tag">${a?'Acoustic':'Visual'} · ${esc(file(r))}</span></div>
    <h2>${esc(special?'Unidentified call':title(r))}</h2>
    <div class="sub">${icon('pin',14)}${esc(r.site||'Site unavailable')} &nbsp; / &nbsp; ${esc(stamp(r))} ${r.habitat?' · '+esc(r.habitat):''}</div></div>
    ${ctr('compare',icon('compare')+(special?'Compare '+comparables.length+' clips':'Compare evidence'),special?'lime':'ghost')}</div>
    ${d.simulated?sensor(r):''}
    ${a?player(r)+overlaps(r):'<div class="frame"><img src="'+source(r,'image')+'" class="photo" alt="Original camera trap image"></div>'+regions(r)}
    <div class="note">${icon('info',18)}<div>${r.flag?'<b>Repeated labels.</b> Compare the recordings before counting separate encounters.':(r.multiple&&a?'Several species may be calling at once.':r.overlap?'Two source labels overlap. Check both against the recording.':esc(reason))}</div></div>
    <div class="split"><div class="scores"><h3>${a?'Closest species':'Visual matches'}</h3>
    <small>${a?'Audio scores':'Image scores'}</small>
    ${r.predictions.slice(0,3).map(p=>`<div class="row"><span>${esc(p.name)}</span><span class="mono">${p.score.toFixed(3)}</span></div><div class="track"><i style="width:${pct(p.score)}"></i></div>`).join('')}</div>
    <div><h3>Evidence</h3><small>${r.members>1?'Group '+r.group+' · '+r.members+' observations':'Individual observation'}</small>
    <p>${esc(r.expected?'Checklist · '+r.ecology+' ('+r.expected+')':r.flag?reason:r.kind==='image'?'Check the original image before confirming.':'Listen for other calls in the surrounding audio.')}</p>
    ${r.knownSimilarity!=null?'<small>Closest accepted signal · '+r.knownSimilarity.toFixed(2)+' similarity</small><br>':''}
    ${r.backgroundSimilarity!=null?'<small>Closest background · '+r.backgroundSimilarity.toFixed(2)+' similarity</small><br>':''}
    ${r.members>1?ctr('group','Explore '+r.members+' related events '+icon('next',14),'sectionlink'):''}
    ${a?'<div class="mono gap">Scored interval &nbsp; '+secs(r.start)+' – '+secs(r.start+r.duration)+'</div>':''}
    </div></div>
    <div class="review"><span class="tag">Review decision</span>
    ${[['verify','Investigate'],['known','Known'],['background','Background'],['unresolved','Unsure']].map(([k,n])=>ctr('review',(d.reviews[r.id]===k?icon('check'):'')+n,'ghost '+(d.reviews[r.id]===k?'on':''),k)).join('')}
    ${d.reviews[r.id]?ctr('review','Undo','', 'undo'):''}</div>
    ${d.simulated?'':r.links.length?sensor(r):'<details class="gap"><summary>Sensor pairing</summary>'+sensor(r)+'</details>'}
    <details class="gap"><summary>Source &amp; model details</summary><p class="break">${esc(r.model)}<br>${esc(r.name)} · ${esc(r.time||'No reliable timestamp')}<br>${a?'Peak contrast index':'Image sharpness index'} ${r.quality.toFixed(2)} · ${esc(r.noiseName)} ${r.noise.toFixed(3)}<br>Source annotations · ${esc(r.truth.map(common).join(', ')||'None for this interval')}</p><p>Scores are uncalibrated. An unfamiliar pattern is a review lead. Exact site IDs stay in your export.</p></details>`;
  if(a)wirePlayer(r);
}
function compare(){
  let r=selected,compareSet=audit(r);
  const special=compareSet.includes(r),a=r.kind==='audio';
  let items=special?compareSet:[r,byId[r.knownRef],byId[r.backgroundRef]].filter(Boolean);
  if(!special&&items.length<2)items.push(...d.rows.filter(x=>x.kind===r.kind&&x!==r).slice(0,2));
  if(special){
    modal('Compare recordings',comparison(items));measure(items);return;
  }
  modal(special?'Matching annotations':'Compare evidence',`<p>${special?'Each value compares power inside a marked frequency band with unmarked time in the same clip. Higher dB means more energy. The source still needs verification.':'Check the candidate against available survey references. Labels are model suggestions.'}</p>`+
    items.map(x=>`<div class="compare"><div class="row"><b>${esc(file(x))} · ${a?secs(Math.max(0,x.start-2)):esc(title(x))}</b>
    ${a?'<audio controls preload="metadata" src="'+source(x,'play')+'"></audio>':''}</div>
    <img ${a?'':'style="height:220px;object-fit:contain"'} src="${source(x,a?'plot':'image')}" alt="Evidence for ${esc(x.name)}">
    <div class="row"><small>${esc(stamp(x))} · ${esc(x.status)}</small>${special?'<div class="energy" id="band-'+x.id+'">Measuring…</div>':''}</div></div>`).join(''));
}
function camera(){
  const frames=d.rows.filter(r=>r.kind==='image');
  $('content').innerHTML=`<div class="row topline"><h3>${frames.length} camera observations</h3><small>Select a photo to inspect it</small></div>
  <div class="gallery">${frames.map(r=>ctr('case','<img loading="lazy" alt="Camera trap frame" src="'+source(r,'image')+'"><div>'+tag(r)+'<h3>'+esc(title(r))+'</h3><small>'+'Score '+r.score.toFixed(2)+' · '+esc(r.site?'Camera '+r.site:'No site')+' · '+esc(stamp(r).slice(0,10))+'</small></div>','tile panel',r.id)).join('')}</div>
  ${!frames.length?'<div class="panel centred">No camera frames in this survey. Import JPG, PNG or WebP files.</div>':''}`;
}
function stats(){
  const rows=d.rows,au=rows.filter(r=>r.kind==='audio'),files=groupBy(rows,r=>r.key);
  const groups=groupBy(rows.filter(r=>r.members>1),r=>r.group);
  const hours=groupBy(au.filter(r=>r.time),r=>r.time.slice(11,13));
  $('content').innerHTML=`<div class="row topline"><h3>Survey report</h3><a class="btn" href="${api()}/export" download>${icon('down')}Export JSON</a></div>
  <div class="stats">${[[d.files,'Media files'],[au.length,'Audio windows'],[rows.length-au.length,'Camera frames'],[Object.keys(d.reviews).length,'Reviewed']].map(([x,n])=>'<div class="panel pad"><strong>'+x+'</strong><small>'+n+'</small></div>').join('')}</div>
  <div class="panel pad gap">${decisions()}<small>Export includes filenames and site IDs.</small></div>${scorecard()}
  <div class="split"><div class="panel pad"><h2>Classification</h2>
  ${['known','unfamiliar','ambiguous','background'].map(k=>{let n=rows.filter(r=>r.status===k).length;return '<div class="reportline"><div class="row">'+tag({status:k})+'<strong>'+n+'</strong></div><div class="track"><i style="width:'+pct(n/rows.length)+'"></i></div></div>'}).join('')}</div>
  <div class="panel pad" style="margin:0"><h2>Import audit</h2>
  ${[[d.duplicates,'Exact duplicates skipped'],[files.filter(g=>g[0].flag).length,'Repeated annotation sequences'],[files.filter(g=>!g[0].site||!g[0].time).length,'Missing site or time'],[au.filter(x=>x.links.length).length,'Windows with camera links'],[d.issues.length,'Import issues']].map(([n,l])=>'<div class="row reportline">'+l+'<strong>'+n+'</strong></div>').join('')}
  ${d.issues.map(x=>'<p class="break">'+esc(x)+'</p>').join('')}</div></div>
  <div class="split"><div class="panel pad"><h2>Unfamiliar groups</h2><p>Similar signals may include common background.</p>
  ${groups.sort((a,b)=>b.length-a.length).map(g=>ctr('explore',g[0].group+' · '+g.length+' events · '+(g[0].sourcesCount||1)+' files '+icon('next'),'sectionlink wide',g[0].id)).join('')||'<p>No repeating candidates.</p>'}</div>
  <div class="panel pad" style="margin:0"><h2>Activity by hour</h2><p>Share of audio windows with a supported species, by recorded hour. Sampling varies.</p>
  ${hours.sort((a,b)=>a[0].time.slice(11,13).localeCompare(b[0].time.slice(11,13))).map(g=>{const n=g.filter(r=>r.status==='known').length;return '<div class="reportline"><div class="row">'+g[0].time.slice(11,13)+':00 <small>'+n+' / '+g.length+' windows</small></div><div class="track"><i style="width:'+pct(n/g.length)+'"></i></div></div>'}).join('')||'<p>No timestamped audio available.</p>'}</div></div>
  <div class="panel pad gap"><h2>Source files</h2>${files.map(g=>caseBtn(g[0])).join('')}</div>`;
}
function groupBy(rows,fn){let map=new Map();for(const r of rows){let k=fn(r);if(!map.has(k))map.set(k,[]);map.get(k).push(r)}return [...map.values()]}
function trial(){
  const t=d.trials?.find(t=>t.code===target)||d.trial;
  if(!t){$('content').innerHTML='<div class="panel pad"><h2>No scored trial available</h2><p>Provide at least five unflagged windows annotated with the same supported eBird code. Switch to the Western Ghats field pack to try it.</p></div>';return}
  challenge();
}
function choose(r){
  if(d.featureOnly){selected=r;return features()}
  stopClip();selected=r;view='desk';hidden=shift=false;collapsed=innerWidth<=850;win=true;
  if(![...audit(),...queue()].includes(r)&&mode==='queue'){mode='all';query='';filter='all'}
  render();if(innerWidth<=850)$('detail').scrollIntoView({block:'start'});
}
$('import').onclick=showImport;
document.addEventListener('play',e=>{if(e.target.tagName==='AUDIO'){stopClip();document.querySelectorAll('audio').forEach(a=>{if(a!==e.target)a.pause()})}},true);
document.addEventListener('click',async e=>{
  const button=e.target.closest('[data-act]');if(!button)return;
  const {act,id}=button.dataset;
  if(act==='listen')return listen(button);
  if(act==='close')return $('modal').close();
  if(act==='files'||act==='folder')return $(act).click();
  if(act==='retry')return load(key);
  if(act==='drill'){
    button.disabled=true;
    try{const run=await request('/api/drill',{method:'POST'});$('modal').close();step=-1;await load(run.id)}
    catch(err){button.disabled=false;toast(err.message)}
    return;
  }
  if(act==='about')return modal('Models & data',`<p>BirdNET+ suggests species from three-second clips. SpeciesNet analyses photos and DINOv2 groups similar images. Scores indicate relative support.</p><p>Predictions can reflect background features. Check the original image. The camera and acoustic example collections come from different countries. Site context requires trusted timestamps.</p><p>Field recordings by Ramesh et al. (Zenodo 16881041, CC BY 4.0). Camera images from Caltech Camera Traps. Rain controls from ESC-10. </p>`);
  if(!d||d.state!=='ready')return;
  if(act==='start')return tour(0);
  if(act==='exit')return tour(-1);
  if(act==='next')return tour(step+1);
  if(act==='prev')return tour(step-1);
  if(act==='labels')return toggleLabels();
  if(act==='crop'){crop=crop===id?'':id;return cameraScene(selected)}
  if(act==='alltrials')return modal('Species results',holdouts());
  if(step===4&&(act==='shift'||act==='hide')){
    stopClip();
    if(act==='shift'){shift=!shift;hidden=false}else hidden=!hidden;
    return sensorScene(selected);
  }
  if(act==='pattern'){stopClip();pattern=id;patterns()}
  if(act==='target'){$('modal').close();stopClip();target=id;trial();window.scrollTo(0,0)}
  if(act==='overlaplist'){mode='all';query='';filter='overlap';choose(d.rows.find(x=>x.overlap&&!x.flag));collapsed=false;desk()}
  if(act==='multi'){mode='all';query='';filter='multiple';choose(d.rows.find(x=>x.kind==='audio'&&x.multiple));collapsed=false;desk()}
  if(act==='tab'){stopClip();step=-1;view=id;render()}
  if(act==='case')choose(byId[id]);
  if(act==='mode'){mode=id;query='';filter='all';desk()}
  if(act==='collapse'){collapsed=!collapsed;desk()}
  if(act==='compare')compare();
  if(act==='hide'){hidden=!hidden;detail();toast(hidden?'Sensor link excluded':'Sensor restored')}
  if(act==='shift'){shift=!shift;detail();toast(shift?'Camera time shifted by 2 minutes':'Original time restored')}
  if(act==='win'){win=!win;step===1?overlapScene(selected):detail()}
  if(act==='speed'){speed=speed===1?.5:speed===.5?1.5:1;$('audio').playbackRate=speed;button.textContent=speed+'×'}
  if(act==='group'||act==='explore'){mode='all';const r=byId[id]||selected;filter='unfamiliar';query=r.group;choose(r);collapsed=false;desk()}
  if(act==='reveal'){stopClip();revealed=!revealed;trial()}
  if(act==='review'){
    const survey=d;
    try{survey.reviews=await request(api()+'/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:selected.id,decision:id})});
      if(d===survey&&view==='desk'){render();toast(id==='undo'?'Decision removed':'Review saved on this device')}}
    catch(err){toast(err.message)}
  }
});
load();
