'use strict';
const $=id=>document.getElementById(id);
const data=JSON.parse($('measurements').textContent);
const pics=JSON.parse($('pictures').textContent);
const names={start:'初稿',maps:'補助図のみ',edges:'原画の輪郭のみ',both:'原画＋補助図',tailored:'0.3.0 調整済み',final:'0.3.1 最終形',drawing:'原画'};
let shot='hem',part='head',cutWidth=0;
const controls=[ $('left'), $('right') ];
for (const s of controls){
 for (const [v,label] of Object.entries(names))s.add(new Option(label,v));
 s.addEventListener('change',show);
}
const views={
 front:[400,1024,0,0,400,1024,10],side:[400,1024,0,0,400,1024,368],
 portrait:[792,1024,0,0,792,1024,744],hem:[400,1024,18,290,364,404,10]
};
function balance(){
 const width=$('frame').clientWidth;
 const v=+$('cut').value;
 $('frame').style.setProperty('--cut',v+'%');
 const percent=Math.min(100,Math.max(0,50+(v-50)*width/(cutWidth||width)));
 $('imgLeft').style.setProperty('--pct',percent+'%');
 $('cut').setAttribute('aria-valuetext',names[$('left').value]+' '+v+'%');
}
function fit(){
 const frame=$('frame');
 const [w,h,x,y,cw,ch,off]=views[shot];
 const scale=Math.min(frame.clientWidth/cw,frame.clientHeight/ch);
 cutWidth=cw*scale;
 frame.style.setProperty('--w',cutWidth+'px');frame.style.setProperty('--h',ch*scale+'px');
 for(const [i,k] of ['imgLeft','imgRight'].entries()){
  const ref=controls[i].value==='drawing';
  const img=$(k).querySelector('img');
  const fromX=x+(ref?off:0);
  img.style.width=(ref?1536:w)*scale+'px';img.style.height=h*scale+'px';
  img.style.left=-fromX*scale+'px';img.style.top=-y*scale+'px';
 }
 balance();
}
function pcs(value){return (100*value).toFixed(2)+'%'}
function show(){
 const a=$('left').value,b=$('right').value;
 const source=key=>key==='drawing'?pics.drawing:pics[key][shot==='hem'?'front':shot];
 $('imgLeft').querySelector('img').src=source(a);$('imgRight').querySelector('img').src=source(b);
 $('hereL').textContent=names[a];$('hereR').textContent=names[b];
 const m=data.conditions[a],n=data.conditions[b];
 const fmt=(row,k)=>row?pcs(row[k]):'原画';
 $('delta').textContent=fmt(m,'body_iou')+' → '+fmt(n,'body_iou');
 $('readings').replaceChildren();
 for(const [title,k] of [['正面','front_iou'],['側面','side_iou'],['顔の境界 F1','portrait_f1_8px']]){
  const el=document.createElement('div');
  const s=document.createElement('span');s.textContent=title;
  const r=document.createElement('b');r.textContent=fmt(m,k)+' → '+fmt(n,k);el.append(s,r);$('readings').append(el);
 }
 for(const el of $('modes').children)el.setAttribute('aria-pressed',el.dataset.shot===shot);
 fit();
}
function set(a,b,which){
 $('left').value=a;$('right').value=b;shot=which;$('cut').value='50';show();
}
$('swap').onclick=()=>set($('right').value,$('left').value,shot);
$('cut').oninput=balance;
for(const el of $('modes').children)el.onclick=()=>{shot=el.dataset.shot;show()};
for(const el of document.querySelectorAll('.preset'))el.onclick=()=>set(...el.dataset.preset.split(','));
set('start','both','hem');
new ResizeObserver(fit).observe($('frame'));

const palette={start:'#8d919e',maps:'#c27622',edges:'#7752b0',both:'#087862'};
const ns='http://www.w3.org/2000/svg';
function append(tag,attrs,text){
 const e=document.createElementNS(ns,tag);
 for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);
 if(text!==undefined)e.textContent=text;
 $('chart').append(e);
}
function plot(){
 const base=data.plot[part], mobile=window.innerWidth<=640;
 for(const el of $('chartmode').children)el.setAttribute('aria-pressed',el.dataset.part===part);
 $('legend').replaceChildren();$('chart').replaceChildren();
 const W=mobile?408:740,H=mobile?267:294,L=mobile?40:47,R=W-16,B=H-31,T=20;
 $('chart').setAttribute('viewBox','0 0 '+W+' '+H);
 const lines=base.values;
 const peak=Math.max(...Object.values(lines).flat());
 const step=peak>12?5:peak>8?3:peak>4?2:1;
 const limit=Math.ceil(peak/step)*step;
 const length=base.rows.length-1;
 const x=i=>L+(R-L)*i/length;
 const y=v=>B-(B-T)*v/limit;
 const text={fill:'#53646a','font-size':mobile?12:13};
 for(let v=0;v<=limit;v+=step){
   append('line',{x1:L,x2:R,y1:y(v),y2:y(v),stroke:'#dce4e2'});
   append('text',{...text,x:L-6,y:y(v)+4,'text-anchor':'end'},v+(v===limit?' px':''));
 }
 for(const row of base.control){
   const u=x(base.rows.indexOf(row));
   append('line',{x1:u,x2:u,y1:T,y2:B,stroke:'#8a9d96','stroke-dasharray':'3 4'});
 }
 for(let k=0;k<=4;k++){
   const i=Math.round(k*length/4);
   append('text',{...text,x:x(i),y:B+22,'text-anchor':'middle'},base.rows[i]);
 }
 for(const [key,clr] of Object.entries(palette)){
   const p=lines[key].map((v,i)=>(i?'L':'M')+x(i).toFixed(2)+' '+y(v).toFixed(2)).join(' ');
   append('path',{d:p,fill:'none',stroke:clr,'stroke-width':key==='both'?2.75:1.9,'stroke-linejoin':'round','stroke-linecap':'round'});
   const leg=document.createElement('span'),bar=document.createElement('i');
   bar.style.setProperty('--c',clr);
   leg.append(bar,names[key]);$('legend').append(leg);
 }
 const head=part==='head';
 $('axisL').textContent=head?'鼻':'腰側';
 $('axisR').textContent=head?'あご':'裾側';
 $('axisNote').textContent=head?'側面の各行で、実際の頭部メッシュの最前端と原画の輪郭の差を絶対値で表示しています。':'各行で正面の左右と側面の前後、計 4 点の誤差を RMS で表示しています。段ごとに原画へ近づく度合いが異なります。';
}
for(const el of $('chartmode').children)el.onclick=()=>{part=el.dataset.part;plot()};
plot();
window.addEventListener('resize',plot);
const notes={
 drawing:'全条件で使った「星の配達人」の設定画。左から正面、側面、顔の拡大図。',
 turnaround:'全身のカラー三面図。衣装と手が重なり、スカートの断面を直接決めるのは困難でした。',
 normal_sheet:'全身の法線三面図。資料に照らして各区画の原点と縮尺を確認しました。重なりが残るため、衣装の単体図を依頼しました。',
 face:'顔の正面法線図。髪や装飾を除いて顔の面を観察します。目、口、あごの高さを手で対応付けました。',
 skirt:'スカート単体の法線三面図。ポーチや裾のレースを避けて測っています。'
};
function sheet(key){
 for(const el of $('sheets').children)el.setAttribute('aria-pressed',el.dataset.sheet===key);
 $('sheet').src=pics[key];$('sheet').alt=notes[key];$('sheetNote').textContent=notes[key];
 $('sheet').classList.toggle('normal',['normal_sheet','face','skirt'].includes(key));
}
for(const el of $('sheets').children)el.onclick=()=>sheet(el.dataset.sheet);
sheet('drawing');
if($('film')){
 const movie=$('film');
 movie.addEventListener('error',()=>{const frame=new Image();frame.src=movie.poster;frame.alt='挨拶する Lyra のレンダー';movie.replaceWith(frame)});
}

