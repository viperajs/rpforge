const fs=require('node:fs'),vm=require('node:vm');
function world(){const elements={},listeners={};let ready=0;
function element(id){if(elements[id])return elements[id];const classes=new Set();return elements[id]={value:'',textContent:'',style:{},disabled:false,classList:{add(...v){v.forEach(x=>classes.add(x))},remove(...v){v.forEach(x=>classes.delete(x))},contains(v){return classes.has(v)},toggle(v,b){b?classes.add(v):classes.delete(v)}},setAttribute(){},addEventListener(){},focus(){}}}
const ctx={document:{getElementById:element,addEventListener(){}},window:{addEventListener(n,fn){listeners[n]=fn}},fetch(){ready++;return Promise.resolve({json:()=>Promise.resolve({ok:true})})},setInterval(){return 1},clearInterval(){},setTimeout(){return 1},clearTimeout(){},Date};
vm.runInNewContext(fs.readFileSync((process.argv[2]||'original')+'/html/script.js','utf8'),ctx);
return {elements,send(data){listeners.message({data})},ready};}
let pass=0,fail=0;
function test(name,fn){try{if(!fn())throw Error('assertion failed');pass++;console.log('PASS '+name)}catch(e){fail++;console.log('FAIL '+name+': '+e.message)}}
test('NUI ready requested once',()=>world().ready===1);
test('Initially hidden',()=>world().elements.wrapper.classList.contains('hidden'));
for(const mode of ['create','unlock','note'])test('Fresh open '+mode,()=>{const w=world();w.send({action:'open',mode,lockout:0});return !w.elements.wrapper.classList.contains('hidden')&&!w.elements['view-'+mode].classList.contains('hidden')});
test('Lockout open shows unlock view',()=>{const w=world();w.send({action:'open',mode:'unlock',lockout:60});return !w.elements['view-unlock'].classList.contains('hidden')});
test('Opening note after lockout selects note view',()=>{const w=world();w.send({action:'open',mode:'unlock',lockout:60});w.send({action:'open',mode:'note',lockout:0,note:'hello'});return !w.elements['view-note'].classList.contains('hidden')});
console.log(`RESULT ${pass} passed, ${fail} failed`);process.exitCode=fail?1:0;
