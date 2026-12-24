import {pairs,annotationBoxes,association} from '../web/signals.mjs';
function check(condition){if(!condition)throw Error("Sensor or evidence check failed")}
const a={kind:'audio',time:'2026-01-01T00:02:00Z',site:'A',start:3,boxes:[{start:1,end:5,low:1000,high:5000}],predictions:[{name:'Bird'}],status:'known'};
const b={...a,kind:'image',time:'2026-01-01T00:00:01Z',predictions:[{name:'Coyote'}]};
check(pairs(a,[a,b],0).length===0)
check(pairs(a,[a,b],120).length===1)
check(pairs(b,[a,b],120).length===1)
check(pairs(b,[b,{...a,site:'B'}],120).length===0)
check(pairs(a,[{...b,time:'2026-01-01T00:02:02'}],0).length===0)
check(association(a,b)==='Different labels')
check(association(a,{...b,predictions:a.predictions})==='Matching labels')
check(association(a,{...b,status:'ambiguous'})==='Context only')
const [box]=annotationBoxes([a],3,4)
check(box.left===0 && box.width===50 && box.height===50)
console.log('Sensor alignment, conflict and time-frequency overlays passed')
