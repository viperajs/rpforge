// Deterministic frame clock; original JS executes unchanged in a minimal DOM mock.
const fs = require('node:fs');
const vm = require('node:vm');
const elements = {};
const frames = new Map();
let nextId = 1, now = 0;
const context = {
  document: {getElementById(id) {return elements[id] ??= {textContent:'',dataset:{},classList:{remove(){},add(){},toggle(){}}};}},
  window:{addEventListener(){}}, performance:{now:()=>now},
  requestAnimationFrame(fn) {const id=nextId++;frames.set(id,fn);return id;},
  cancelAnimationFrame(id) {frames.delete(id);}, setTimeout() {},
};
vm.createContext(context);
vm.runInContext(fs.readFileSync('original/html/script.js','utf8'),context);
function frame(time) {now=time;const batch=[...frames.values()];frames.clear();batch.forEach(fn=>fn(time));}
vm.runInContext('applyMoney({cash:100,bank:0})',context);
frame(210);
const before=elements['cash-value'].textContent;
vm.runInContext('applyMoney({cash:200,bank:0})',context);
frame(210);
const after=elements['cash-value'].textContent;
console.log(`${before===after?'PASS':'FAIL'} Animation continuity at the same timestamp: ${before} -> ${after}`);
frame(630);
console.log(`${elements['cash-value'].textContent==='$200'?'PASS':'FAIL'} Final balance after rapid updates: ${elements['cash-value'].textContent}`);
process.exitCode = before === after ? 0 : 1;
