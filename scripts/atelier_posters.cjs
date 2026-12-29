// SPDX-License-Identifier: GPL-3.0-or-later
// Pair the actual Blender shots without repainting, perspective warps or manual face placement.
// node scripts/atelier_posters.cjs work/study docs/v10
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const sharp = require("sharp");
const [study, dest, individual] = process.argv.slice(2);
sharp.concurrency(1);
const background = "#f3f1ec", ink = "#203940", paper = "#fcf9f6", teal = "#13695c";
const n = key => ["Nagi", "Rei", "Yura", "Sora", "Mei"].indexOf(key) + 1;

function print(width, height) {
  const shapes = [], images = [];
  function text(x, y, content, size=30, fill=ink, anchor="start", weight=600) {
    shapes.push(`<text x="${x}" y="${y}" font-family="Noto Sans CJK JP, sans-serif" text-anchor="${anchor}" font-weight="${weight}" font-size="${size}" fill="${fill}">${content}</text>`);
  }
  function line(x1, y1, x2, y2, color="#afbfba", stroke=1.6) {
    shapes.push(`<path d="M${x1},${y1} L${x2},${y2}" stroke="${color}" stroke-width="${stroke}"/>`);
  }
  async function shot(file, left, top, w, h, rect) {
    const source=path.join(study,file+".png");
    const picture=sharp(source);
    if(rect)picture.extract(rect);
    const input=await picture.resize(w,h,{fit:"contain",background:paper})
        .flatten({background:paper}).png({compressionLevel:1}).toBuffer();
    images.push({input,left,top});
  }
  async function save(name) {
    const svg=Buffer.from(`<svg width="${width}" height="${height}" xmlns="http://www.w3.org/2000/svg">${shapes.join("")}</svg>`);
    fs.mkdirSync(dest, {recursive:true});
    const file=path.join(dest,name+".jpg");
    await sharp({create:{width,height,channels:3,background}})
      .composite([...images,{input:svg,left:0,top:0}])
      .jpeg({quality:94,chromaSubsampling:"4:4:4",mozjpeg:true}).toFile(file);
    console.log(file);
  }
  return {text,line,shot,save};
}

async function checkLooks(primary, variant, choice) {
  const verify=require("node:assert/strict");
  const input=path.resolve(__dirname,"..","examples","atelier","rei");
  const read=(folder,name)=>JSON.parse(fs.readFileSync(path.join(folder,name+".json"),"utf8"));
  const hash=name=>require("node:crypto").createHash("sha256").update(fs.readFileSync(name)).digest("hex");
  const shot="closeup-aligned.png";
  const report={examples:{},pairs:{}};
  const reference=read(primary,"comparison").portrait;
  const first=read(primary,"recipe");
  for (const [label,folder] of [["base",primary],["colour",path.join(variant,"colour")],["look",path.join(variant,choice)]]) {
    const info=read(folder,"comparison").portrait, audit=read(folder,"audit"), recipe=read(folder,"recipe");
    verify.deepEqual(read(input,label),recipe);
    verify.deepEqual(info.camera,reference.camera);
    verify.deepEqual(info.observed,reference.observed);
    verify.equal(info.registration,reference.registration);
    verify.equal(info.aligned_sha256,hash(path.join(folder,shot)));
    verify(audit.passed&&!audit.errors.length&&!audit.review.length);
    verify.deepEqual(recipe.body,first.body);
    verify.deepEqual(recipe.outfit,first.outfit);
    if(label==="colour"){
      verify.deepEqual({...recipe,palette:first.palette,light:first.light},first);
      verify.notDeepEqual(recipe.palette,first.palette);
      verify.notDeepEqual(recipe.light,first.light);
      verify.deepEqual(info.projected,reference.projected);
      verify.deepEqual(info.per_mark,reference.per_mark);
      verify.deepEqual(read(primary,"hair"),read(folder,"hair"));
    }
    report.examples[label]={recipe:hash(path.join(input,label+".json")),frame:info.aligned_sha256,
      registration:info.registration,gaze:info.gaze,rms_px:info.rms_px,holdout_rms_px:info.holdout_rms_px,
      per_mark:info.per_mark,edits:Object.keys(recipe.locks).length};
  }
  for (const view of ["front","portrait","quarter","profile","front-aligned","side-aligned","back-aligned","closeup-aligned"]) {
    const readImage=dir=>sharp(path.join(dir,view+".png")).ensureAlpha().raw().toBuffer({resolveWithObject:true});
    const firstImage=await readImage(primary),secondImage=await readImage(path.join(variant,"colour"));
    const a=firstImage.data,b=secondImage.data;
    verify.equal(firstImage.info.width,secondImage.info.width);
    verify.equal(firstImage.info.height,secondImage.info.height);
    verify.equal(firstImage.info.channels,4);
    verify.equal(a.length,b.length);
    let alpha=0,colours=0;
    for(let i=0;i<a.length;i+=4){
      if(a[i+3]!==b[i+3]) alpha++;
      if(a[i+3]&&(a[i]!==b[i]||a[i+1]!==b[i+1]||a[i+2]!==b[i+2])) colours++;
    }
    verify(alpha===0 && colours>0,"Inspect "+view);
    report.pairs[view]={width:firstImage.info.width,height:firstImage.info.height,alpha_changed:alpha,visible_rgb_changed:colours};
  }
  fs.writeFileSync(path.join(variant,"looks.json"),JSON.stringify(report,null,2)+"\n");
  console.log("Paired close-up",report.pairs["closeup-aligned"]);
}

async function shadow(){
  const changed=process.argv[5];
  if(!changed)throw new Error("Provide the render with soft.svg");
  const {text,line,shot,save}=print(1688,714);
  text(44,62,"レイの鼻の影",39);
  text(1644,62,"同じ立体とカメラ   /   SVG の1パスを編集",28,teal,"end");
  line(44,94,1644,94,ink,2);
  for(const [i,[caption,root]] of [["元の影",study],["幅と濃さを調整",changed]].entries()){
    const left=44+816*i;
    text(left,155,caption,33,i?teal:ink);
    const f=k=>path.relative(study,path.join(root,k));
    await shot(f("closeup-aligned"),left,190,784,468,{left:77,top:173,width:382,height:228});
  }
  await save("shadow");
}

async function looks() {
  const other=process.argv[5],choice=process.argv[6]||"look";
  if(!other)throw new Error("Specify the directory with the colour and look variants");
  await checkLooks(study,other,choice);
  const {text,line,shot,save}=print(2584,903);
  const file=p=>path.relative(study,p);
  const columns=[
    ["設定画","closeup-drawing"],
    ["顔の位置を調整","closeup-aligned"],
    ["配色と光を変更",file(path.join(other,"colour/closeup-aligned"))],
    ["目元と髪を仕上げる",file(path.join(other,choice,"closeup-aligned"))]
  ];
  text(57,76,"Rei",49);
  text(196,74,"顔の位置と表情を見比べる",39);
  text(2527,74,"同一カメラ    /    左から2・3列目は同じ形",31,teal,"end");
  line(56,115,2527,115,ink,2);
  for(const [i,[title,src]] of columns.entries()){
    const left=57+626*i;
    text(left+296,185,title,37,i===2?teal:ink,"middle");
    await shot(src,left,213,592,548);
  }
  line(683,789,1899,789,teal,4);
  text(1292,848,"この2枚は、顔の目印の誤差も、瞳の中心の誤差も同じ。",33,teal,"middle");
  await save("looks");
}

async function density() {
  const read = key => JSON.parse(fs.readFileSync(path.join(study,key+".json"),"utf8"));
  const cfg=read("recipe"), result=read("export"), revision=read("revision");
  const control=process.argv[5];
  const get=key => JSON.parse(fs.readFileSync(path.join(control,key+".json"),"utf8"));
  const prior=get("export");
  if(cfg.quality!=="studio"||get("recipe").quality!=="game")throw new Error("Compare against game quality");
  const verify = require("node:assert/strict");
  verify.deepEqual({...cfg,quality:"game"},get("recipe"));
  verify.deepEqual(read("hair"),get("hair"));
  const crops=[
    ["portrait",432,"顔と前髪",{left:625,top:562,width:646,height:646}],
    ["hand",1108,"指先",{left:704,top:964,width:646,height:646}],
    ["knees",1784,"膝頭",{left:184,top:585,width:646,height:646}]
  ];
  const {text,line,shot,save}=print(2482,1664);
  text(55,80,"Kohaku",52);
  text(346,77,"同じ設計でメッシュの密度を変える",39);
  text(2428,76,"Blender    /    1,800 px  の画像から等倍で抜粋",33,teal,"end");
  line(54,116,2429,116,ink,2);
  for(const [name,x,title,rect] of crops) {
    text(x+323,181,title,38,ink,"middle");
    verify(revision.pairs.some(row=>row.mode==="camera"&&row.view===name));
    verify(fs.readFileSync(path.join(study,"before-"+name+".png")).equals(fs.readFileSync(path.join(control,name+".png"))));
    for(const [i,key] of ["before-",""].entries())await shot(key+name,x,214+i*675,646,646,rect);
  }
  for(const [i,info] of [prior,result].entries()){
    const y=447+i*675;
    const format=v=>v.toLocaleString("en-US");
    text(64,y,i?"studio":"game",65,teal);
    text(64,y+89,format(info.triangles)+" 三角形",34);
    text(64,y+147,format(info.vertices)+" 頂点",34);
    text(64,y+205,"GLB   "+(info.bytes/1048576).toFixed(2)+" MiB",34);
  }
  text(54,1619,"毛束73本、骨126本、同一の設定・カメラ・照明。変更したのは品質だけ。",31);
  text(2430,1619,"Astra Modeler 0.10.0",31,teal,"end");
  await save("density");
}

async function playable() {
  if(!process.argv[5])throw new Error("Provide the directory of Godot captures");
  const source=path.relative(study,process.argv[5]);
  const config=JSON.parse(fs.readFileSync(path.join(process.argv[5],"godot.json"),"utf8"));
  const model=path.join(study,"model","model.glb");
  const digest=require("node:crypto").createHash("sha256").update(fs.readFileSync(model)).digest("hex");
  const check=config.renderers.forward_plus.checks;
  if(check.length!==1||check[0].glb_sha256!==digest||check[0].name!=="Kohaku")
    throw new Error("Use a matching capture of the painted model");
  const {text,line,shot,save}=print(2672,1214);
  text(56,82,"Kohaku",55);
  text(330,77,"設定画からゲームでの表示まで",41);
  text(2614,77,"Astra Modeler    /    0.10.0",33,teal,"end");
  line(56,117,2616,117,ink,2);
  const cells = [
    ["model/front-drawing","設定画",56,525],
    ["model/front-aligned","Blender",597,525],
    [path.join(source,"forward_plus/Kohaku-wave"),"Godot    /    手振り",1138,607,{left:146,top:0,width:610,height:1000}],
    [path.join(source,"forward_plus/Kohaku-face"),"Godot    /    笑顔",1761,855],
  ];
  for(const [image,label,x,width,crop] of cells) {
    text(x+width/2,181,label,37,x>1122?teal:ink,"middle");
    await shot(image,x,213,width,952,crop);
  }
  await save("playback");
}

async function sculpture() {
  const w = 3056, h = 2182;
  const {text,line,shot,save} = print(w,h);
  text(55,81,"肩から手首、膝から足首",51);
  text(w-54,78,"Blender Workbench     /     同じマットキャップとカメラ角度",35,teal,"end");
  line(52,122,w-52,122,ink,2);
  for(const [i,id] of ["Nagi","Rei"].entries()) {
    const y=129+986*i;
    if(i)line(52,y,w-52,y);
    for(const [j,phase] of ["legacy","model"].entries()) {
      const x=54+1490*j;
      const label=j?"0.10.0":"0.9.0";
      text(x+6,y+62,id+"    /    "+label,40,j?teal:ink);
      text(x+1448,y+61,"斜め24°　/　側面　/　肩・手首・膝",28,ink,"end");
      const src=id+"/"+phase+"/";
      await shot(src+"turn",x,y+88,473,880);
      await shot(src+"side",x+488,y+88,473,880);
      await shot(src+"shoulder",x+994,y+88,441,443);
      await shot(src+"knees",x+1032,y+546,365,423);
    }
    line(1528,y+24,1528,y+968);
  }
  text(54,2156,"靴底から頭頂までの高さを揃え、色・輪郭線を除いて撮影。衣装とポーズの違いも含む。",30);
  text(w-54,2156,"Astra Modeler",30,teal,"end");
  await save("clay");
}

async function locks() {
  const {text,line,shot,save}=print(2520,948);
  text(55,86,"Astra Atelier",55);
  text(462,82,"コハクの髪を組み立てる",42);
  text(2460,82,"自由設計   /   正面",32,teal,"end");
  line(53,124,2463,124,ink,2);
  const tags=["設定画","主束  13束","補助束まで  44束","毛先まで  73束"];
  const names=["model/front-drawing","mass/front-aligned","layer/front-aligned","model/front-aligned"];
  const rect={left:90,top:67,width:478,height:482};
  for(const [j,name] of names.entries()){
    const x=54+608*j;
    text(x+294,205,tags[j],38,j===3?teal:ink,"middle");
    await shot(name,x,248,588,593,rect);
  }
  text(55,906,"同じ顔・身体・衣装に、奥行きと太さの異なる毛束を重ねていく。",32);
  text(2460,906,"Astra Modeler 0.10.0",30,teal,"end");
  await save("kohaku");
}

async function paint() {
  const {text,line,shot,save}=print(2620,1244);
  text(61,83,"Kohaku",54);
  text(332,78,"SVGで衣装と髪を塗る",43);
  text(2559,78,"同じ73束と身体    /    三角形 144,000",32,teal,"end");
  line(59,123,2561,123,ink,2);
  const columns=[["portrait","髪の色筋と結び目"],["chest","襟と縫い目"],["hand","手袋"],["back","背面の切り替え"],["turn","全身"]];
  for(const [i,[view,label]] of columns.entries()){
    const start=224+i*471;
    text(start+224,186,label,34,ink,"middle");
    for(const [j,dir] of ["plain","model"].entries()){
      const rect=view==="back"? {left:226,top:165,width:580,height:580} : undefined;
      await shot(dir+"/"+view,start,220+j*474,450,450,rect);
    }
  }
  text(117,438,"下地",36,ink,"middle");
  text(117,910,"着色後",36,teal,"middle");
  text(61,1206,"上段と下段は同じカメラと光源でレンダー。下段の模様はメッシュと一緒に変形する。",29);
  text(2559,1206,"Astra Modeler 0.10.0",28,teal,"end");
  await save("paint");
}

async function recovery() {
  const {text,line,shot,save}=print(2610,1030);
  text(66,88,"Sora",55);
  text(257,83,"編み込み、顔まわり、衣装の見直し",41);
  text(2545,82,"同じバージョンでの修正",32,teal,"end");
  line(64,125,2546,125,ink,2);
  const labels=["設定画","比較実験のモデル","修正後","比較実験のモデル","修正後"];
  for(const [i,name] of ["model/front-drawing","model/front-aligned","finish/front-aligned","model/portrait","finish/portrait"].entries()){
    const x=[58,446,834,1278,1923][i];
    const width=i<3?368:624;
    text(x+width/2,191,labels[i],34,i===2||i===4?teal:ink,"middle");
    await shot(name,x,i<3?222:298,width,i<3?767:625);
  }
  line(1237,243,1237,975);
  await save("sora");
}

async function paired(names) {
  const w=2656, h=196+names.length*794;
  const {text,line,shot,save}=print(w,h);
  const starts=[74,470,866,1310,1954];
  const sizes=[376,376,376,624,624];
  text(78,74,"Astra Modeler",52);
  text(502,72,"正面と斜め35°の比較",38);
  text(w-78,70,names.map((name,i)=>(i+1)+"   "+name).join("     /     "),32,teal,"end");
  line(76,107,w-78,107,ink,2);
  ["設定画","0.9.0","0.10.0","0.9.0","0.10.0"].forEach((v,j)=>
    text(starts[j]+sizes[j]/2,161,v,38,j===2||j===4?teal:ink,"middle"));
  for(const [index,name] of names.entries()) {
    const y=191+794*index;
    const files=["model/front-drawing","legacy/front-aligned","model/front-aligned","matched/quarter","model/quarter"];
    for(const [k,file] of files.entries()) {
      const size=sizes[k];
      const dy=k>=3?69:0;
      await shot(name+"/"+file,starts[k],y+dy,size,762-dy*2);
    }
    text(39,y+66,String(index+1),32,teal,"middle");
    line(1274,y+20,1274,y+742);
  }
  await save(names.length>1?"characters":names[0]);
}

async function movement() {
  const w=2688, h=1574;
  const {text,line,shot,save}=print(w,h);
  text(66,75,"Astra Modeler",50);
  text(466,73,"身振りと表情",36);
  text(w-66,73,"0.10.0    /    Blender",32,teal,"end");
  line(64,105,w-64,105,ink,2);
  for(const [name,pose,view,face] of [
    ["Nagi","wave","turn","wave"],
    ["Rei","present","front","model"],
    ["Yura","present","turn","present"],
    ["Sora","wave","front","wave"],
    ["Mei","present","other","model"]
  ]) {
    const x=66+(n(name)-1)*514;
    text(x+247,162,name,36,ink,"middle");
    await shot([name,pose,view].join("/"),x,190,494,828);
    await shot([name,face,"portrait"].join("/"),x,1038,494,494);
  }
  await save("movement");
}

async function bends() {
  const info=JSON.parse(fs.readFileSync(path.join(study,"bends.json"),"utf8")).characters.Nagi;
  const {text,line,shot,save}=print(2456,858);
  text(58,75,"曲げたときの断面積",48);
  text(2394,72,"ナギ   /   同じ形・姿勢・カメラ     ｜     立ち姿を100%とした比率",32,ink,"end");
  line(58,109,2398,109,ink,2);
  for (const [i,k,bone,name] of [[0,"wave","Elbow.R","右肘"],[1,"bend","Knee.L","左膝"]]) {
    for (const [j,mode,label] of [[0,"control","補助なし"],[1,"assisted","補助あり"]]) {
      const x=58+i*1200+j*580;
      text(x+12,176,name+"    "+label,34);
      text(x+541,176,(100*info[mode][k][bone]).toFixed(1)+"%",43,j?teal:ink,"end");
      await shot("Nagi/"+k+"-"+mode,x,208,556,556);
    }
  }
  line(1225,132,1225,765);
  text(58,820,"0.10.0 の線形スキニングで比較。補助なしは、補助ボーンのウェイトを上下の骨に半分ずつ移しています。",30);
  await save("bends");
}

async function design(){
  const read=(phase,key)=>JSON.parse(fs.readFileSync(path.join(study,phase,key+".json"),"utf8"));
  const {text,line,shot,save}=print(2456,922);
  text(44,76,"ユラの髪と衣装",50);
  text(2412,74,"Astra Modeler 0.10.0 　/　 正面と背面",34,teal,"end");
  line(44,110,2412,110,ink,2);
  const columns=[["設定画","drawing"],["初期案","initial"],["採用案","model"]];
  for(const [i,[label,phase]] of columns.entries()){
    const x=44+798*i;
    text(x+12,178,label,40);
    if(i>0){
      const counts=read(phase,"hair").counts;
      const clumps=Object.values(counts).reduce((a,b)=>a+b,0);
      const all=Object.values(read(phase,"comparison").views);
      const score=all.reduce((v,shot)=>v+shot.iou,0)/all.length;
      text(x+740,177,clumps+"束　　 "+(score*100).toFixed(2)+"%",33,i===2?teal:ink,"end");
    }
    for(const [j,side] of ["front","back"].entries()){
      const src=phase==="drawing"?"model/"+side+"-drawing":phase+"/"+side+"-aligned";
      const rect={left:side==="front"?86:88,top:68,width:352,height:476};
      await shot(src,x+10+j*382,212,370,512,rect);
    }
  }
  line(44,760,2412,760);
  text(44,828,"3方向の平均は初期案のほうが高い",37,teal);
  text(44,880,"数値は正面・側面・背面で計測した全身シルエットの平均 IoU。画像は同じ範囲を切り出したものです。",30);
  text(2412,826,"採用案では編み込みとウェーブ、短い上着、三日月の留め具を再現。",31,ink,"end");
  await save("design");
}

async function fringe() {
  const w=2424, h=1012;
  const {text,line,shot,save}=print(w,h);
  text(60,72,"ユラの前髪",50);
  text(2380,71,"斜め35°   /   右の虹彩にかかる割合",36,ink,"end");
  line(52,105,w-52,105,ink,2);
  for(const [step,tag] of [["fringe-before","設計時"],["fringe-after","根元を残して上げた案"]]) {
    const before=step==="fringe-before";
    const x=before?60:846;
    const info=JSON.parse(fs.readFileSync(path.join(study,"Yura",step,"audit.json"),"utf8"));
    const pct=info.poses.current.hair.iris_covered["-35"].R.fraction;
    text(x+4,176,tag,37);
    text(x+724,176,(pct*100).toFixed(1)+"%",46,before?ink:teal,"end");
    await shot("Yura/"+step+"/reverse",x,208,740,740);
  }
  text(1640,176,"反対側を確認",37);
  await shot("Yura/fringe-after/quarter",1632,208,740,740);
  await save("fringe");
}

async function engine() {
  const w=2588,h=980;
  const {text,line,shot,save}=print(w,h);
  text(58,79,"Godot 4.7.2",50);
  text(w-58,78,"Forward+   /   GLB    1.05 秒・2.71 秒",34,ink,"end");
  line(56,115,w-58,115,ink,2);
  for(const [i,part,caption] of [[0,"Nagi-wave","ナギ   /   手振り"],[1,"Yura-face","ユラ   /   笑顔"],[2,"Rei-blink","レイ   /   まばたき"],[3,"Sora-wave","ソラ   /   手振り"]]){
    text(354+626*i,184,caption,36,teal,"middle");
    await shot("forward_plus/"+part,59+626*i,220,591,711);
  }
  await save("godot");
}

(async()=>{
  if(individual==="looks")return looks();
  if(individual==="shadow")return shadow();
  if(individual==="density")return density();
  if(individual==="playback")return playable();
  if(individual==="clay")return sculpture();
  if(individual==="bends")return bends();
  if(individual==="fringe")return fringe();
  if(individual==="design")return design();
  if(individual==="engine")return engine();
  if(individual==="kohaku")return locks();
  if(individual==="sora")return recovery();
  if(individual==="paint")return paint();
  await paired(individual?[individual]:["Nagi","Rei"]);
  if(!individual){await movement();await fringe();}
})().catch(e=>{console.error(e);process.exitCode=1;});
