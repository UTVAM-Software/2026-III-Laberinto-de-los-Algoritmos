const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync(require('node:path').join(__dirname, '../static/screen.js'), 'utf8');
function setup(enabled, reject=false) {
  const classes = new Set(), events = {}, attrs = {};
  const button = {addEventListener: (_, fn) => button.click=fn, setAttribute: (k,v)=>attrs[k]=v};
  const doc = {fullscreenEnabled: enabled, fullscreenElement: null,
    querySelectorAll: ()=>[button], addEventListener:(k,v)=>events[k]=v,
    body:{classList:{contains:x=>classes.has(x),remove:x=>classes.delete(x),add:x=>classes.add(x),toggle:(x,force)=>{const on=force ?? !classes.has(x);on?classes.add(x):classes.delete(x);return on;}}},
    documentElement:{requestFullscreen:async()=>{if(reject)throw Error('denied');doc.fullscreenElement={};}},
    exitFullscreen:async()=>{doc.fullscreenElement=null;}
  };
  vm.runInNewContext(source, {document:doc});
  return {button, doc, attrs, events, classes};
}
test('enters and exits fullscreen without navigation',async()=>{
  const x=setup(true);await x.button.click();assert.equal(x.attrs['aria-pressed'],'true');
  await x.button.click();assert.equal(x.doc.fullscreenElement,null);assert.equal(x.attrs['aria-pressed'],'false');
});
test('browser Escape updates the button',async()=>{
  const x=setup(true);await x.button.click();x.doc.fullscreenElement=null;x.events.fullscreenchange();
  assert.equal(x.button.textContent,'Pantalla completa');
});
for(const [label,enabled,reject] of [['unsupported',false,false],['rejected',true,true]]) {
 test(label+' fullscreen uses reversible presentation mode',async()=>{
   const x=setup(enabled,reject);await x.button.click();assert(x.classes.has('presentation-mode'));
   await x.button.click();assert(!x.classes.has('presentation-mode'));
   await x.button.click();x.events.keydown({key:'Escape'});assert(!x.classes.has('presentation-mode'));
   assert.equal(x.attrs['aria-pressed'],'false');
 });
}

test('native fullscreen applies and removes the layout state', async()=>{
 const x=setup(true);await x.button.click();assert(x.classes.has('screen-mode'));
 x.doc.fullscreenElement=null;x.events.fullscreenchange();assert(!x.classes.has('screen-mode'));
});
test('fallback names the expanded view accurately',async()=>{
 const x=setup(false);await x.button.click();assert.equal(x.button.textContent,'Salir de vista ampliada');
 assert(x.classes.has('screen-mode'));x.events.keydown({key:'Escape'});assert(!x.classes.has('screen-mode'));
});

test('rejected exit preserves real state and allows retry',async()=>{
 const x=setup(true);await x.button.click();
 x.doc.exitFullscreen=async()=>{throw Error('denied')};
 await x.button.click();assert.equal(x.attrs['aria-pressed'],'true');assert.equal(x.button.disabled,false);
 x.doc.exitFullscreen=async()=>{x.doc.fullscreenElement=null};
 await x.button.click();assert.equal(x.attrs['aria-pressed'],'false');
});
test('rapid repeated activation does not submit two fullscreen requests',async()=>{
 const x=setup(true);let resolve,calls=0;
 x.doc.documentElement.requestFullscreen=()=>{calls++;return new Promise(r=>{resolve=r})};
 const first=x.button.click();await x.button.click();assert.equal(calls,1);
 x.doc.fullscreenElement={};resolve();await first;assert.equal(x.button.disabled,false);
});
test('board height adapts while keeping a readable minimum',()=>{
 let top=150,bottom=500,stageBottom=580,value='';
 const stage={querySelector:()=>({getBoundingClientRect:()=>({top,bottom})}),getBoundingClientRect:()=>({bottom:stageBottom}),style:{getPropertyValue:()=>value,setProperty:(_,v)=>value=v}};
 const callbacks={};
 const document={querySelectorAll:()=>[],getElementById:()=>stage,addEventListener:(k,v)=>callbacks[k]=v};
 const window={innerHeight:768,scrollY:0,addEventListener:(k,v)=>callbacks[k]=v};
 vm.runInNewContext(source,{document,window,ResizeObserver:class{observe(){}},MutationObserver:class{observe(){}},cancelAnimationFrame:()=>{},requestAnimationFrame:fn=>{fn();return 1}});
 assert.equal(value,'506px');window.innerHeight=390;callbacks.resize();assert.equal(value,'200px');
 window.innerHeight=1080;callbacks.fullscreenchange();assert.equal(value,'520px');
});
