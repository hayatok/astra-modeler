"use strict";
const assets=__ASSETS__;
const $=id=>document.getElementById(id);
const titles={head:"顔と髪",whole:"全身"};
const lines={head:"目、鼻、口、あご",whole:"目、肩、腰、ひざ、地面"};
const labels={identity:"原画から残す特徴",right:"本人の右側だけにある部品",left:"本人の左側だけにある部品",side:"横顔と重なり",rear:"背面"};
let choice="head";
function say(text){$("status").textContent=text}
function update(){
 const target=choice==="head"?"頭頂から首までです。髪の外側と頭に付けた飾りも枠に収めてください。":"頭頂から足元までの全身です。両腕の位置と両足の間隔を全方向でそろえてください。";
 const paragraphs=[
 "作画担当者は、添付の原画に描かれた同じキャラクターを、もう1枚の台紙に合わせて6方向から描いてください。描く範囲は"+target,
 "作画担当者は同じ大きさの正方形を横3列、縦2段に、隙間なく並べてください。全体の横と縦の比率は3対2です。枠の順番は次のとおりです。",
 "上段の左　正面（0度）\n上段の中央　鼻先が画面の左を向く斜め（＋45度）\n上段の右　鼻先が画面の左を向く真横（＋90度）\n下段の左　鼻先が画面の右を向く斜め（−45度）\n下段の中央　鼻先が画面の右を向く真横（−90度）\n下段の右　背面（180度）",
 "キャラクターは同じ姿勢、表情、視線を維持します。カメラだけが同じ高さでキャラクターの周囲を水平に回ります。作画担当者は平行投影を使い、6方向で縮尺、回転軸、目の高さをそろえてください。台紙の横線は上から"+lines[choice]+"の高さの目安です。原画と異なる場合は原画の比率を全方向に適用してください。",
 "作画担当者は、左右の向きを別々に描いてください。左右で異なる部品は必ず本人の同じ側に残し、髪や体の後ろに回る部品は自然に隠してください。"
 ];
 for(const [key,label] of Object.entries(labels)){
  const value=$(key).value.trim();
  if(value)paragraphs.push("【"+label+"】\n"+value);
 }
 paragraphs.push("作画担当者は背景を白にし、台紙の補助線、枠、文字、目盛り、番号を完成した絵から取り除いてください。");
 $("final").value=paragraphs.join("\n\n")+"\n";
 say("");
}
function choose(value){
 choice=value;
 for(const k of Object.keys(titles))$(k).setAttribute("aria-pressed",String(k===value));
 $("paper").src="data:image/png;base64,"+assets[value].paper;
 if(value==="whole"){
  $("identity").placeholder="例　上着の裾は腰の高さにあり、襟には細い白線が2本あります。";
  $("right").placeholder="例　右の腰に小さな革のかばんがあります。";
  $("left").placeholder="例　左肩から短いマントが背中に垂れています。";
  $("side").placeholder="例　襟の後ろは高く、髪の先が襟に重なります。";
  $("rear").placeholder="例　背中には逆三角形の切り替えがあります。";
 }else{
  for(const k of Object.keys(labels))$(k).placeholder=examples[k];
 }
 $("levels").textContent="横線は上から"+lines[value]+"の高さの目安です。原画と異なる場合、制作者は原画の比率を全方向に適用します。";
 $("review").textContent=titles[value]+"の確認画面を保存（HTML）";
 update();
}
function download(name,data,type){
 const url=URL.createObjectURL(new Blob([data],{type}));
 const a=document.createElement("a");
 a.href=url;a.download="Astra-"+choice+"-"+name;
 document.body.appendChild(a);a.click();a.remove();
 setTimeout(()=>URL.revokeObjectURL(url),60000);
}
const bytes=key=>Uint8Array.from(atob(assets[choice][key]),c=>c.charCodeAt(0));
for(const k of Object.keys(titles)) $(k).onclick=()=>choose(k);
for(const k of Object.keys(labels)) $(k).oninput=update;
$("layout").onclick=()=>download("layout.png",bytes("paper"),"image/png");
$("review").onclick=()=>download("review.html",bytes("review"),"text/html;charset=utf-8");
$("full").onclick=()=>download("views.zip",bytes("full"),"application/zip");
$("save").onclick=()=>{download("prompt-ja.txt",$("final").value,"text/plain;charset=utf-8");say("ブラウザーに作画指示文の保存をリクエストしました。")};
$("copy").onclick=async()=>{
 const text=$("final").value;
 try{await navigator.clipboard.writeText(text);say("ブラウザーが日本語の指示文をコピーしました。")}
 catch{
  $("final").focus();$("final").select();
  say("制作者は Ctrl+C または ⌘C で、選択された指示文をコピーできます。");
 }
};
const examples=Object.fromEntries(Object.keys(labels).map(k=>[k,$(k).placeholder]));
choose(choice);
