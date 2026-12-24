export function pairs(row,rows,seconds){
  const zoned=r=>r.site && /(?:Z|[+-]\d\d:\d\d)$/.test(r.time);
  if(!zoned(row))return [];
  const offset=r=>Date.parse(r.time)+(r.kind==='image'?seconds*1000:0);
  const distance=b=>Math.abs(offset(row)-offset(b));
  return rows.filter(b=>b.kind!==row.kind&&b.site===row.site&&zoned(b)&&distance(b)<=30000)
    .sort((b,c)=>distance(b)-distance(c));
}
export function association(a,b){
  if(a.habitat&&b.habitat&&a.habitat.toLowerCase()!==b.habitat.toLowerCase())return 'Habitat mismatch';
  if(a.status!=='known'||b.status!=='known')return 'Context only';
  return a.predictions[0].name.toLowerCase()===b.predictions[0].name.toLowerCase()?'Matching labels':'Different labels';
}
export function annotationBoxes(rows,start,duration){
  const unique=new Map();
  for(const row of rows)for(const box of row.boxes||[])unique.set(JSON.stringify(box),box);
  const boxes=[];
  for(const b of unique.values()){
    const a=Math.max(b.start,start),end=Math.min(b.end,start+duration);
    if(end<=a||b.low>=8000)continue;
    const low=b.low??0,high=Math.min(8000,b.high??8000);
    if(high>low)boxes.push({...b,left:(a-start)*100/duration,width:(end-a)*100/duration,top:(8000-high)/80,height:(high-low)/80});
  }
  return boxes;
}
