// Component rendering test using local development outputs. No server or browser required.
import pack from '../.shola/fieldpack-v4/result.json' with {type:'json'};
import drill from '../.shola/pairing-drill/result.json' with {type:'json'};
const elements={},handlers={};
const get=id=>elements[id]??={innerHTML:'',querySelector:()=>null,querySelectorAll:()=>[],showModal(){},scrollIntoView(){},close(){}};
globalThis.document={body:{classList:{toggle(){}}},addEventListener:(key,fn)=>handlers[key]=fn,
  querySelectorAll:()=>[],getElementById:get};
globalThis.window={scrollTo(){}};
globalThis.innerWidth=468;
globalThis.fetch=async url=>({ok:true,json:async()=>url==='/api/runs'?[pack,drill]:
  url==='/api/drill'?{id:drill.id}:url.endsWith(drill.id)?drill:pack});
await import('../web/desk.js');
await new Promise(resolve=>setImmediate(resolve));
const click=async(act,id='')=>handlers.click({target:{closest:()=>({dataset:{act,id}})}});
function contains(id,value){
  if(!get(id).innerHTML.includes(value))throw Error(id+' missing '+value+' in '+get(id).innerHTML.slice(0,200));
}
contains('detail','Compare 3 clips');
await click('start');
contains('content','Recording 0184');
contains('content','Recording 0186');
contains('content','Band power');
if(get('content').innerHTML.includes('Review queue'))throw Error('Review queue competes with the presentation');
await click('compare');
contains('modalcontent','0186');
await click('close');
await click('next');
contains('content','Overlapping calls');
contains('content','Greenish Warbler');
if(get('content').innerHTML.includes('grewar3'))throw Error('Raw taxon code leaked');
await click('next');
contains('content','Group A12');
await click('next');
contains('content','Left half');
contains('content','Right half');
await click('next');
contains('content','4 s apart');
await click('shift');
contains('content','124 s apart');
await click('next');
await click('reveal');
contains('content','2 of 10 species');
await click('target','grewar3');
contains('content','Greenish Warbler');
await click('next');
contains('content','35 / 90');
contains('content','Review decisions');
await click('next');
contains('detail','Compare 3 clips');
await click('tab','camera');
contains('content','16 camera observations');
console.log('Seven tour stages, clip comparison, sensor change, reveal, second target, exit and camera gallery passed.');
