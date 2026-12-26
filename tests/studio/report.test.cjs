// SPDX-License-Identifier: GPL-3.0-or-later
// Optional DOM test. Run on the bundled report with jsdom@26, no browser or API required.
'use strict';
const {JSDOM,VirtualConsole}=require('jsdom');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {execFileSync}=require('node:child_process');
const file=process.argv[2] || 'dist/Astra-0.6.0-Review-ja.html';
const html=readFileSync(file,'utf8');
const errors=[];
const vc=new VirtualConsole();
vc.on('jsdomError',e=>errors.push(e));
let saved,download;
const app=new JSDOM(html,{
  virtualConsole:vc,
  url:'file:///review.html',
  runScripts:'dangerously',
  beforeParse(w){
    w.scrollTo=()=>{};
    w.TextEncoder=TextEncoder;
    w.Blob=Blob;
    w.URL.createObjectURL=blob=>{saved=blob;return 'blob:mock';};
    w.URL.revokeObjectURL=()=>{};
    Object.defineProperty(w,'crypto',{value:require('node:crypto').webcrypto});
    w.HTMLAnchorElement.prototype.click=function(){download=this.download;};
  }
});
const w=app.window;
const get=id=>w.document.getElementById(id);
const click=selector=>w.document.querySelector(selector).click();
const checkImages=()=>w.document.querySelectorAll('img').forEach(img=>{
  assert.match(img.src,/^data:image\/webp;base64,UklGR/);
});
function validate(json,holdout){
  const payload=JSON.parse(json);
  assert.equal(payload.events.length,22);
  assert.deepEqual(new Set(payload.events.map(e=>e.holdout)),new Set([holdout]));
  const summary=execFileSync('python3',['-c',
    'import json,sys,tempfile\nfrom pathlib import Path\n'+
    'from astra_modeler.studio.preference import read_profile,calibration\n'+
    'with tempfile.TemporaryDirectory() as td:\n p=Path(td)/"mock.json"\n p.write_text(sys.stdin.read())\n'+
    ' events=read_profile(p)\n print(json.dumps(calibration(events)))'
  ],{input:json,encoding:'utf8'});
  assert.equal(JSON.parse(summary).holdout,holdout?21:0);
}
async function run(){
  assert.deepEqual(errors,[]);
  assert.equal(get('faces').children.length,6);
  for(const view of get('viewList').children){view.click();checkImages();}
  assert.equal(get('hairViews').children.length,8);
  for(const b of get('hairViews').children){b.click();assert.equal(get('lockGrid').children.length,3);checkImages();}
  for(const [i,id] of ['base','lift','short'].entries()){
    get('recipeLinks').children[i].click();
    assert.equal(download,'Lyra-'+id+'.json');
    const recipe=JSON.parse(await saved.text());
    const source=id==='base'?'astra_modeler/demo/studio/lyra.json':'results/v6/Lyra-'+id+'.json';
    assert.deepEqual(recipe,JSON.parse(readFileSync(source,'utf8')));
  }
  get('showArt').click();
  assert.equal(get('reference').hidden,false);
  get('toggle').click();
  assert.ok(get('stage').classList.contains('slide'));
  get('position').value='25';
  get('position').oninput({target:get('position')});
  assert.equal(get('stage').style.getPropertyValue('--pos'),'25%');
  click('[data-page="inspection"]');
  let screens=0;
  for(const b of get('auditGroups').children){
    b.click();
    const items=get('thumbs').children;
    screens+=items.length;
    items[items.length-1].click();
    assert.equal(get('nextImage').disabled,true);
    get('prevImage').click();
    assert.equal(get('auditPos').value,String(items.length-1));
    checkImages();
  }
  assert.equal(screens,53);
  click('[data-page="evidence"]');
  assert.equal(get('evidence').hidden,false);
  assert.equal(get('adopted').textContent,'0 組');
  assert.equal(get('appealWin').textContent,'2 組');
  get('seeRight').click();
  assert.equal(get('compare').hidden,false);
  assert.equal(get('original').src,w.eval('data.images[data.before.right]'));
  click('[data-page="blind"]');
  assert.equal(get('agreement').hidden,true);
  assert.equal(get('download').disabled,true);
  assert.equal(get('pair').options.length,22);
  for(let i=0;i<22;i++){
    for(const angle of get('angle').options){
      get('angle').value=angle.value;
      get('angle').onchange();
      checkImages();
    }
    const p=w.eval('list[current]');
    assert.equal(get('left').src,w.eval('data.images[list[current].views[document.getElementById("angle").value][+list[current].flip]]'));
    const choice=i===0?'uncertain':i===1?'tie':p.flip?'A':'B';
    click('[data-choice="'+choice+'"]');
    get('next').click();
  }
  assert.equal(get('next').disabled,true);
  get('prev').click();
  assert.equal(get('pair').value,'20');
  assert.equal(get('agreement').hidden,false);
  await get('download').onclick();
  assert.equal(download,'profile.json');
  let json=await saved.text();
  validate(json,true);
  assert.equal(JSON.parse(json).events.filter(e=>e.human==='alternative').length,20);
  get('learn').click();
  await get('download').onclick();
  validate(await saved.text(),false);
  assert.deepEqual(errors,[]);
  w.close();
  console.log('PASS offline report, 22 synthetic ballots in both modes, Python import');
}
run().catch(e=>{console.error(e);process.exitCode=1;w.close();});
