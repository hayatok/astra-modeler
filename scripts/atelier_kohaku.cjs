// SPDX-License-Identifier: GPL-3.0-or-later
// Produce the portable annotated contact sheet from a completed run only.
// Usage: node scripts/atelier_kohaku.cjs work/kohaku work/colour dist/Astra-0.10.0-Kohaku-ja.html

"use strict";
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const sharp = require("sharp");
sharp.concurrency(1);
const [source, colour, target] = process.argv.slice(2);
const root = path.resolve(__dirname,"..");
const read = name => fs.readFileSync(path.join(source,name));
const json = name => JSON.parse(read(name).toString("utf8"));
const hash = b => crypto.createHash("sha256").update(b).digest("hex");
const proof = json("evidence.json");
const stepNames = ["mass","layer","model"];
const axes = ["front","side","back"];
const project = {rows:{},images:{},visibility:{}};
const drawings = {};
const template = fs.readFileSync(path.join(root,"docs/v10/kohaku.html.in"),"utf8");

async function place(key,photo,quality=93) {
 if(project.images[key])throw new Error("Repeated image "+key);
 const data=await photo.webp({quality,smartSubsample:true,alphaQuality:98,effort:4}).toBuffer();
 project.images[key]="data:image/webp;base64,"+data.toString("base64");
}
async function aligned(stage, axis) {
 const row = proof.stages[stage].comparison[axis];
 const art = read(stage+"/"+axis+"-drawing.png");
 const render = read(stage+"/"+axis+"-aligned.png");
 if (hash(render)!==row.aligned_sha256) throw new Error("Review changed since capture");
 if (drawings[axis] && drawings[axis]!==hash(art)) throw new Error("Drawing changed");
 drawings[axis] = hash(art);
 const size=await sharp(art).metadata();
 const expected=await sharp(render).metadata();
 if(size.height!==expected.height||size.width!==expected.width)throw new Error("Mismatched frames");
 // Crop the original and all three renders at the same coordinates relative
 // to the frozen guide. Retain a little space above and below each silhouette.
 const x=Math.round(row.origin[0]+row.padding_px+(axis==="side"?41:0));
 for(const [tag,height] of [["head",473],["body",1056]]) {
   const rect={left:x-236,top:row.padding_px-16,width:472,height};
   if(stage==="mass")await place("source/"+axis+"/"+tag,sharp(art).extract(rect));
   await place(stage+"/"+axis+"/"+tag,sharp(render).extract(rect));
 }
}
async function illustration(step) {
 const record = proof.stages[step];
 const plan = json("plan-"+step+"/hair.json");
 const file = read(step+"/recipe.json");
 const guide = read("plan-"+step+"/hair.svg");
 if(record.recipe_sha256!==hash(file) || record.plan!==plan.plan_id)throw new Error("Unverified design");
 const count=Object.keys(plan.clumps).length;
 if(count!==[13,44,73][stepNames.indexOf(step)])throw new Error("Unexpected clump count");
 project.rows[step]={count,recipe:JSON.parse(file.toString("utf8"))};
 for (const [i,axis] of axes.entries()) {
  if(!guide.includes('translate('+(44+412*i)+' 158)'))throw new Error("Guide layout changed");
  // Exclude the label above each diagram. Each uses the real stage SVG.
  await place(step+"/"+axis+"/guide",sharp(guide,{density:144}).extract({
    left:2*(45+412*i),top:2*217,width:788,height:950
  }),94);
  await aligned(step,axis);
 }
}
async function portrait(phase, views) {
 const meta=json(phase+"/handoff.json");
 for(const view of views) {
  const key=phase+"/"+view, photo=read(key+".png");
  const recorded = meta.renders.find(v=>v.view===view);
  if(!recorded||recorded.sha256!==hash(photo))throw new Error("Unverified portrait "+key);
  await place(key,sharp(photo).resize({width:980,height:980,fit:"inside",withoutEnlargement:true}),89);
 }
}
async function paint() {
 const input=p=>fs.readFileSync(path.join(colour,p));
 const evidence=JSON.parse(input("colour.json"));
 if(evidence.inputs.recipe!==proof.stages.model.recipe_sha256)throw new Error("Different hairstyle");
 const recipe=input("model/recipe.json");
 if(hash(recipe)!==evidence.products["recipe.json"])throw new Error("Unverified colour recipe");
 project.colour=JSON.parse(recipe);
 for (const part of ["portrait","chest","back","hand","boot","turn"]) {
  if(!(part in evidence.camera_changes))throw new Error("Cannot compare this view");
  for(const folder of ["plain","model"]) {
   const key=folder==="plain"?"plain":"colour";
   const photo=input(folder+"/"+part+".png");
   if(hash(photo)!==evidence.poses[folder].shots[part])throw new Error("Changed paint render");
   const image=sharp(photo);
   if(part==="back") {
    const {width,height}=await image.metadata(),size=Math.round(height*.322);
    image.extract({left:Math.floor((width-size)/2),top:Math.floor(height*.092),width:size,height:size});
   }
   await place(key+"/"+part,image.resize({width:964,height:964,fit:"inside",withoutEnlargement:true}),91);
  }
 }
}
async function build() {
 const logo=fs.readFileSync(path.join(root,"examples/atelier/challenge/kite.svg"));
 if(hash(logo)!==proof.inputs["kite.svg"])throw new Error("Kite changed");
 const shape=logo.toString("utf8").match(/<path[^>]+\/>/)[0].replace("#FFD370","#a03724");
 for(const step of stepNames)await illustration(step);
 for(const phase of ["before","after"]){
  project.visibility[phase]=json(phase+"/audit.json").poses.current.hair.iris_covered;
  await portrait(phase,["quarter","face","reverse","profile"]);
 }
 await portrait("model",["portrait","high","low","crown","nape","opposite"]);
 await portrait("wave",["turn"]);
 await portrait("present",["other"]);
 await portrait("bend",["side"]);
 await paint();
 const inline=JSON.stringify(project).replaceAll("<","\\u003c").replaceAll(">","\\u003e");
 const document=template.replace("@@KITE@@",()=>shape).replace("@@PROJECT@@",()=>inline);
 fs.writeFileSync(target,document,{flag:"wx"});
 console.log(target, Buffer.byteLength(document), Object.keys(project.images).length, "images");
}
build().catch(e=>{console.error(e);process.exitCode=1});
