// SPDX-License-Identifier: GPL-3.0-or-later
// Generate an offline contact sheet from a *completed* study. This is a
// documentation tool. Neither the Blender package nor the agent depends on Node.
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const hash = require("node:crypto");
const sharp = require("sharp");

const root = path.resolve(__dirname, "..");
const [study, output, report, bends, game, looks] = process.argv.slice(2);
const names = ["Nagi", "Rei", "Yura", "Sora", "Mei"];
const angles = ["portrait", "front", "turn", "side", "back", "face", "quarter", "profile", "knees"];
const list = ["other", "opposite", "reverse", "high", "low", "crown", "nape", "hand", "boot", "chest"];
const readBytes = k => fs.readFileSync(k);
const json = k => JSON.parse(fs.readFileSync(k, "utf8"));
const digest = c => hash.createHash("sha256").update(c).digest("hex");
sharp.concurrency(1);

async function character(name, evidence) {
  const model = path.join(study, name);
  const src = key => path.join(model, key);
  const meta = json(src("model/handoff.json"));
  const info = { images: {}, counts: json(src("model/hair.json")).counts, export: json(src("model/export.json")) };
  const samples = {};
  for (const k of ["model", "wave", "present", "bend"]) {
    for (const r of json(src(k + "/handoff.json")).renders) samples[k + "/" + r.view] = r.sha256;
  }
  if (name !== meta.name || meta.renders.length !== 19) throw new Error("Unexpected view set " + name);
  const proof = evidence?.characters[name];
  if (proof && proof.hashes["recipe.json"] !== digest(readBytes(src("model/recipe.json"))))
    throw new Error("Wrong recipe for " + name);
  const cache = process.env.ASTRA_WEBP_CACHE;
  if (cache) fs.mkdirSync(cache, {recursive:true});
  async function add(key, size = 960, quality = 88, filename = src(key + ".png")) {
    const source = Buffer.isBuffer(filename) ? filename : readBytes(filename);
    const fingerprint = digest(source);
    if (samples[key] && samples[key] !== fingerprint) throw new Error("Changed image " + filename);
    const memo = cache && path.join(cache, [size, quality, fingerprint, "a.webp"].join("-"));
    let bytes;
    if (memo && fs.existsSync(memo)) bytes = readBytes(memo);
    else {
      const image = sharp(source).resize({height:size,width:size,fit:"inside",withoutEnlargement:true});
      bytes = await image.webp(quality === 100 ? {lossless:true,effort:3} : {
        quality,alphaQuality:94,smartSubsample:true,effort:3
      }).toBuffer();
      if (memo) fs.writeFileSync(memo, bytes);
    }
    info.images[key] = "data:image/webp;base64," + bytes.toString("base64");
  }
  for (const k of [...angles, ...list]) await add("model/" + k, k === "portrait" ? 1130 : 960);
  await add("face-thumb", 168, 87, src("model/face.png"));
  const plan = fs.readFileSync(src("model/hair.svg"), "utf8");
  for (const [i, key] of ["mass", "layers", "layout"].entries()) {
    // Keep the landmark drawings and view box identical through all three stages.
    const level = plan.replace(/<g data-key="[^"]+" data-rank="([012])"[^>]*>[^]*?<\/g>/g,
      (group, rank) => Number(rank) <= i ? group : "");
    const count = (level.match(/<g data-key=/g) || []).length;
    const expected = ["primary", "secondary", "accent"].slice(0, i+1)
      .reduce((s,k) => s + info.counts[k], 0);
    if (count !== expected * 4) throw new Error("Unexpected guide count " + name + "/" + key);
    await add(key, 1720, 92, Buffer.from(level));
  }
  const section = json(path.join(bends,"bends.json")).characters[name];
  if (section.source !== digest(readBytes(src("model/model.blend"))))
    throw new Error("Wrong joint test " + name);
  info.bends = {};
  for(const [key, joint] of [["wave","Elbow.R"],["bend","Knee.L"]]){
    info.bends[key] = [];
    for(const method of ["control", "assisted"]){
      const tag=key+"-"+method;
      samples[tag] = section.png[tag+".png"];
      if(!samples[tag])throw new Error("Missing comparison photograph");
      info.bends[key].push(section[method][key][joint]);
      await add(tag,844,92,path.join(bends,name,tag+".png"));
    }
  }
  const receipt = json(path.join(game,"godot.json")).renderers.forward_plus;
  const avatar = receipt.checks.find(c=>c.name===name);
  if (avatar.glb_sha256 !== digest(readBytes(src("model/model.glb"))) || receipt.failures.length)
    throw new Error("Wrong Godot example " + name);
  for (const frame of ["wave","face","blink"]) {
    await add("godot/"+frame,1000,90,path.join(game,"forward_plus",name+"-"+frame+".png"));
  }
  for (const k of ["wave/turn", "wave/portrait", "present/turn", "present/other", "present/portrait",
    "bend/side", "bend/knees", "bend/quarter"]) await add(k, 908);
  const studies = ["unfitted", "marks", "model"];
  if (name !== "Mei") {
    const before = json(src("matched/capture.json"));
    if (before.fit_recipe !== digest(readBytes(src("model/recipe.json")))) throw new Error("Camera mismatch");
    for (const k of angles) {
      samples["matched/" + k] = before.views[k].sha256;
      await add("matched/" + k, k === "portrait" ? 1130 : 960);
    }
    studies.push("legacy");
    info.overlap = {};
    info.portrait = {};
    const original = path.join(root, "examples", "atelier", name + ".png");
    const reference = digest(readBytes(original));
    await add("sheet", 1536, 91, original);
    for (const k of ["front", "side", "back"]) await add("model/" + k + "-drawing", 1280, 91);
    for (const m of studies) {
      const record = json(src(m + "/comparison.json"));
      if (record.input_sha256 !== reference) throw new Error("Wrong sheet " + name);
      info.overlap[m] = {};
      for (const [k, v] of Object.entries(record.views)) {
        if (v.cropped || v.reference_at_edge) throw new Error("Clipped region " + name + " " + k);
        if (proof && proof.shape[m === "legacy" ? "v09" : m][k].iou !== v.iou)
          throw new Error("Overlap differs from the report");
        info.overlap[m][k] = v.iou;
        samples[m + "/" + k + "-aligned"] = v.aligned_sha256;
        await add(m + "/" + k + "-aligned", 1280);
        await add(m + "/" + k + "-delta", 1280, 100);
      }
    }
    await add("portrait-after/closeup-drawing", 1100, 94);
    for (const m of ["portrait-before", "portrait-after"]) {
      const rec = json(src(m + "/comparison.json")).portrait;
      info.portrait[m] = rec;
      samples[m + "/closeup-aligned"] = rec.aligned_sha256;
      await add(m + "/closeup-aligned", 1100, 94);
    }
  }
  // Ship the exact JSON that produced each full model in the comparison.
  // Retain the native formatting so the saved file can be verified byte for byte.
  info.recipes = { model: fs.readFileSync(src("model/recipe.json"),"utf8") };
  if (info.portrait) info.recipes.portrait = fs.readFileSync(src("portrait-after/recipe.json"),"utf8");
  if (name === "Yura") {
    info.fringe = {};
    for (const tag of ["before","after"]) {
      const dir = "fringe-"+tag, receipt=proof.fringe_trial;
      const raw = fs.readFileSync(src(dir+"/recipe.json"),"utf8");
      if(digest(raw)!==receipt[tag].recipe)throw new Error("Check fringe proposal "+tag);
      info.recipes[dir]=raw;
      for(const [view,pair] of Object.entries(receipt.views)){
        samples[dir+"/"+view]=pair[tag];
        await add(dir+"/"+view,960,90);
      }
      info.fringe[tag]=receipt[tag].eyes["-35"].R;
    }
  }
  if (name==="Rei" && looks) {
    const design=path.join(root,"examples","atelier","rei");
    const receipt=json(path.join(looks,"looks.json"));
    const checked=f=>JSON.stringify(f);
    info.looks={items:{},pairs:receipt.pairs};
    for(const style of ["base","colour","look"]) {
      const folder=style==="base"?src("portrait-after"):path.join(looks,style);
      const file=k=>path.join(folder,k);
      const raw=fs.readFileSync(file("recipe.json"),"utf8");
      const run=receipt.examples[style];
      if(digest(raw)!==run.recipe || digest(readBytes(path.join(design,style+".json")))!==run.recipe)
        throw new Error("Check portrait recipe "+style);
      const closeup=json(file("comparison.json")).portrait;
      if(run.frame!==closeup.aligned_sha256 || closeup.registration!==info.portrait["portrait-after"].registration ||
         checked(run.per_mark)!==checked(closeup.per_mark))throw new Error("Wrong portrait crop "+style);
      for (const v of ["closeup-aligned","portrait","quarter","profile","front"]) {
        if(v==="closeup-aligned"&&style==="base")continue;
        const key=style+"/"+v;
        samples[key]=v==="closeup-aligned"?run.frame:json(file("handoff.json")).renders.find(x=>x.view===v).sha256;
        await add(key,1100,94,file(v+".png"));
      }
      if(style==="base")continue;
      info.recipes[style]=raw;
      const guide=fs.readFileSync(path.join(design,(style==="look"?"look-":"")+"frame.json"),"utf8");
      if(JSON.parse(guide).portrait.gaze!==run.gaze)throw new Error("Wrong guide for "+style);
      info.looks.items[style]={guide,edits:run.edits};
    }
    info.looks.svg=fs.readFileSync(path.join(design,"shadows.svg"),"utf8");
  }
  if (name === "Sora") {
    const evidence = json(src("revision-proof.json"));
    if (evidence.input_recipe !== proof.hashes["recipe.json"]) throw new Error("Wrong initial Sora");
    info.recipes.revision = fs.readFileSync(src("finish/recipe.json"),"utf8");
    if (digest(info.recipes.revision) !== evidence.hashes["recipe.json"]) throw new Error("Wrong revision");
    const overlap = {};
    for (const v of evidence.comparison.pairs) {
      if (v.mode === "aligned") overlap[v.view.replace("-aligned","")] = v.after_iou;
    }
    info.revision = { overlap, counts: json(src("finish/hair.json")).counts, export:json(src("finish/export.json")) };
    for (const dir of ["finish","finish-wave","finish-present","finish-bend"]) {
      for (const item of json(src(dir+"/handoff.json")).renders) {
        const key=dir+"/"+item.view;
        if (dir!=="finish" && !info.images[key.replace("finish-","")]) continue;
        samples[key]=item.sha256;
        await add(key,item.view==="portrait"?1130:960);
      }
    }
  }
  return info;
}

async function main() {
  if (!study || !output || !report || !bends || !game) throw new Error("Provide study, HTML, report, bends, game");
  const data = {characters:{}};
  const evidence = json(report);
  if (evidence.study.version !== json(path.join(study, "study.json")).version)
    throw new Error("Study version mismatch");
  data.version = evidence.study.version;
  data.summary = evidence.mean_iou;
  for (const name of names) {
    data.characters[name] = await character(name, evidence);
    console.log(name, Object.keys(data.characters[name].images).length);
  }
  const template = fs.readFileSync(path.join(root, "docs/v10/inspection.html.in"),"utf8");
  const safe = JSON.stringify(data).replace(/</g, "\\u003c");
  const html = template.replace("/*ATELIER_STUDY*/", () => safe);
  fs.writeFileSync(output, html, {flag:"wx"});
  console.log("Offline gallery", output, html.length);
}

main().catch(e => {
  console.error(e);
  process.exitCode = 1;
});
