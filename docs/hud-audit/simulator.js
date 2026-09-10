'use strict';
const frame = document.getElementById('preview');
const results = document.getElementById('results');
const status = document.getElementById('status');
const byId = id => document.getElementById(id);
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const send = data => frame.contentWindow.postMessage(data, location.origin);
const hud = () => frame.contentDocument.getElementById('hud');
const text = id => frame.contentDocument.getElementById(id).textContent;
const visible = () => Number(frame.contentWindow.getComputedStyle(hud()).opacity) > .99;
function config(extra = {}) {send({action:'config',position:byId('position').value,showCash:byId('cashToggle').checked,showBank:byId('bankToggle').checked,prefix:'$',animate:byId('animate').checked,...extra});}
function money() {send({action:'money',cash:Number(byId('cash').value),bank:Number(byId('bank').value)});}
function show() {config();money();send({action:'show'});}
frame.addEventListener('load', () => { status.textContent='Интерфейсът е зареден. Натисни „Вход / покажи“ или стартирай тестовете.'; });
byId('show').onclick=show;
byId('hide').onclick=()=>send({action:'hide'});
byId('pause').onclick=()=>send({action:'hide'});
byId('resume').onclick=()=>send({action:'show'});
byId('money').onclick=money;
for(const id of ['position','cashToggle','bankToggle','animate']) byId(id).onchange=()=>config();
byId('burst').onclick=async()=>{for(let i=0;i<15;i++){send({action:'money',cash:100*i,bank:42000-i*10});await sleep(35);}};
let serial=0;
function reload() {return new Promise(resolve=>{frame.addEventListener('load',resolve,{once:true});frame.src='original/html/index.html?test='+ ++serial;});}
byId('run').onclick=async()=>{
  const controls=[...document.querySelectorAll('button,input,select')];controls.forEach(el=>el.disabled=true);
  results.replaceChildren();let passed=0,failed=0;
  function check(name,condition){const item=document.createElement('li');item.className=condition?'pass':'fail';item.textContent=(condition?'PASS · ':'FAIL · ')+name;results.append(item);condition?passed++:failed++;}
  try{
    await reload();await sleep(100);
    check('При стартиране HUD-ът е скрит',!visible());
    config({animate:false});send({action:'money',cash:1250,bank:42000});send({action:'show'});await sleep(350);
    check('Вход: показва $1,250 и $42,000',visible()&&text('cash-value')==='$1,250'&&text('bank-value')==='$42,000');
    send({action:'hide'});await sleep(320);check('Pause / изход скрива HUD-а',!visible());
    send({action:'show'});await sleep(320);check('Затваряне на pause показва HUD-а',visible());
    config({animate:false,prefix:'€',showCash:false,showBank:true,position:'bottom-left'});await sleep(50);
    check('Настройки: валута, скрит cash, позиция',text('bank-value')==='€42,000'&&frame.contentWindow.getComputedStyle(frame.contentDocument.getElementById('card-cash')).display==='none'&&hud().dataset.pos==='bottom-left');
    for(const position of ['top-left','top-right','bottom-left','bottom-right']){
      config({position,animate:false,showCash:true});await sleep(50);
      const r=hud().getBoundingClientRect();check('Позиция '+position+' е в рамките на екрана',r.left>=0&&r.top>=0&&r.right<=frame.clientWidth&&r.bottom<=frame.clientHeight);
    }
    config({animate:true,position:'top-right'});send({action:'money',cash:0,bank:0});await sleep(500);
    for(let i=1;i<=12;i++){send({action:'money',cash:i*100,bank:i*1000});await sleep(30);}await sleep(500);
    check('Бързи промени: правилни крайни суми',text('cash-value')==='$1,200'&&text('bank-value')==='$12,000');
    send({action:'money',cash:-250,bank:1234567890});await sleep(500);
    check('Отрицателна и голяма сума',text('cash-value')==='$-250'&&text('bank-value')==='$1,234,567,890');
    await reload();await sleep(1100);
    check('Късно готов интерфейс възстановява пропуснатото начално състояние',visible()&&text('cash-value')==='$1,250');
    // Emulate a pause toggle after the Lua client has already cached the initial money.
    send({action:'hide'});await sleep(30);send({action:'show'});await sleep(320);
    check('След късно зареждане pause възстановява и сумите',visible()&&text('cash-value')==='$1,250');
    show();await sleep(500);
    status.textContent=`Завършено: ${passed} успешни, ${failed} неуспешни. Оригиналът не е променян.`;
  }catch(error){status.textContent='Грешка в тестовата среда: '+error.message;}
  finally{controls.forEach(el=>el.disabled=false);}
};
