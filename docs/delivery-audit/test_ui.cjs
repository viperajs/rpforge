const fs=require('node:fs'),vm=require('node:vm');
const el={},frames=new Map(),timers=new Map();let id=1,listener,ready=0,pass=0,fail=0;
function element(name){return el[name]??=(function(){const classes=new Set(['panel','hold-wrap','message'].includes(name)?['hidden']:[]);return {textContent:'',style:{},classList:{add(...cs){cs.forEach(c=>classes.add(c));},remove(...cs){cs.forEach(c=>classes.delete(c));},contains(c){return classes.has(c);}},set className(v){classes.clear();v.split(' ').forEach(c=>classes.add(c));}};})();}
const ctx={document:{readyState:'complete',getElementById:element},window:{addEventListener(n,fn){listener=fn;}},fetch(){ready++;return Promise.resolve({});},requestAnimationFrame(fn){const key=id++;frames.set(key,fn);return key;},cancelAnimationFrame(key){frames.delete(key);},setTimeout(fn,ms){const key=id++;timers.set(key,{fn,ms});return key;},clearTimeout(key){timers.delete(key);},GetParentResourceName:()=> 'audit_delivery_job'};
vm.runInNewContext(fs.readFileSync('original/html/script.js','utf8'),ctx);
function send(data){listener({data});}function frame(t){const all=[...frames.values()];frames.clear();all.forEach(fn=>fn(t));}function check(name,value){value?pass++:fail++;console.log((value?'PASS ':'FAIL ')+name);}
check('NUI-ready callback requested once',ready===1);
check('Initially hidden',el.panel.classList.contains('hidden'));
send({action:'state',data:{active:true,delivered:1,total:3,earnings:1100,destination:{label:'Store'},lifetime:{deliveries:6,earnings:2200}}});frame(0);frame(400);
check('Progress destination earnings and lifetime render',el['progress-text'].textContent==='1 / 3'&&el.destination.textContent==='Store'&&el.earnings.textContent==='$1100'&&el.lifetime.textContent==='6 drops · $2200');
send({action:'state',data:{active:true,delivered:99,total:3,stage:'return',earnings:1100}});
check('Progress clamp and return destination',el['progress-text'].textContent==='3 / 3'&&el.destination.textContent==='Depot (return van)');
send({action:'hold',value:3});check('Hold progress clamped to 100%',el['hold-bar'].style.width==='100%');
send({action:'hold',value:NaN});check('Invalid hold hidden',el['hold-wrap'].classList.contains('hidden'));
send({action:'message',text:'<img src=x onerror=alert(1)>',kind:'error'});check('Message remains literal text',el.message.textContent==='<img src=x onerror=alert(1)>');
send({action:'state',data:{active:false}});check('Inactive state hides panel',el.panel.classList.contains('hidden'));
console.log(`RESULT ${pass} passed, ${fail} failed`);process.exitCode=fail?1:0;
