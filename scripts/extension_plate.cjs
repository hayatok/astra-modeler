// SPDX-License-Identifier: GPL-3.0-or-later
// Lay out original Blender renders. Node + Playwright, with Noto Sans CJK JP installed.
const fs = require("node:fs");
const path = require("node:path");
const {chromium} = require("playwright");
const data = require("../results/v15/checks.json");
const [root, output]=process.argv.slice(2);
const png = file => "data:image/png;base64,"+fs.readFileSync(path.join(root,file+".png")).toString("base64");
const thumb=(file,caption)=>'<figure><img src="'+png("verify-png/"+file)+'"><figcaption>'+caption+"</figcaption></figure>";
const orbit = d=>'<figure><div class="frame"><img src="'+png("turn/frame-"+String(d.frame).padStart(6,'0'))+'"><span style="left:'+(d.at[0]+.5)*100/540+'%;top:'+(d.at[1]+.5)*100/480+'%"></span></div><figcaption>F'+String(d.frame).padStart(2,'0')+'　/　'+d.piece+'</figcaption></figure>';
const html=`<!doctype html><html lang="ja"><meta charset="utf-8"><style>
*{box-sizing:border-box}body{color:#202f33;background:#f6f3ee;margin:0;font:21px/1.55 "Noto Sans CJK JP",sans-serif}
main{width:1480px;padding:50px 58px 38px}
header,footer,h2,.line,.stats{display:flex;align-items:center;justify-content:space-between}
header{border-bottom:2px solid #263d43;padding-bottom:21px;margin-bottom:27px}
h1{font-size:43px;letter-spacing:.032em;font-weight:700;line-height:1.23;margin:9px 0 0}
.kicker,small,.index{font:700 16px "DejaVu Sans Mono",monospace;letter-spacing:.11em;color:#a44532}
.version{font:31px "DejaVu Sans Mono",monospace;color:#173e44}
.upper{display:grid;grid-template-columns:446px 1fr;gap:32px}
.portrait{background:#fcf9f6;overflow:hidden;border:1px solid #e0dbd5}
.hero{width:100%;height:420px;object-fit:cover;display:block;transform:scale(1.12);transform-origin:50% 51%}
.meta{position:relative;background:#183f45;color:#f9f3ea;padding:23px 27px 24px}
.meta .kicker{color:#dbb99e;font-size:14px;margin-bottom:14px}
.meta strong{font-size:27px;letter-spacing:.04em}
.stats{margin-top:15px;color:#eae4dc;font-size:17px}
.stats b{color:white;font:27px "DejaVu Sans Mono",monospace}
h2{margin:0 0 8px;letter-spacing:.014em;justify-content:flex-start;gap:17px;font-size:26px}
.index{font-size:19px;border-right:1px solid #bcc5c1;padding-right:14px}
p{margin:7px 0 17px;font-size:19px;color:#435554}
figure{margin:0;overflow:hidden;position:relative;border:1px solid #e4ded5;background:#fdfaf7}
figure img{display:block;width:100%}
figcaption{padding:6px 0 8px;text-align:center;background:#fffdf9;font-size:15px;color:#2e4447;font-weight:600}
.vowels,.cuffs,.orbit{display:grid;grid-template-columns:repeat(6,1fr);gap:9px}
.vowels{margin-bottom:23px}
.cuffs,.orbit{grid-template-columns:repeat(3,1fr);gap:13px}
.cuffs img{height:204px;object-fit:cover}
.lower{margin-top:28px;border-top:1px solid #bfc8c6;padding-top:23px}
.lower .line{align-items:flex-start}
.line .tag{font-size:19px;font-weight:bold;color:#1b635e;background:#e0ece6;padding:7px 17px}
.frame{position:relative;overflow:hidden}
.frame img{margin:-11% 0 -8%}
.frame span{position:absolute;width:25px;height:25px;border:2px solid white;outline:2px solid #1d6363;border-radius:50%;transform:translate(-50%,-50%);box-shadow:0 0 0 5px #ffffff44}
.frame span:after{content:"";position:absolute;top:9px;left:9px;width:3px;height:3px;background:white;border-radius:50%}
.frame{overflow:visible}.orbit figure{overflow:hidden}
.orbit .frame img{margin:0}
.orbit .frame{margin:-10% 0 -6%}
.orbit figcaption{position:relative;font:16px "DejaVu Sans Mono",monospace;padding:11px 0}
footer{border-top:1px solid #bfc8c6;margin-top:26px;padding-top:16px;font-size:16px;color:#59706f}small{font-size:14px;color:#59706f}
</style><main>
<header><div><div class="kicker">ASTRA MODELER　/　ATELIER</div><h1>ナオの衣装・表情・髪を動かす</h1></div><div class="version">v0.15.0</div></header>
<div class="upper"><section class="portrait"><img class="hero" src="${png('delivery/face')}"><div class="meta"><div class="kicker">JEWEL　/　CONCERT 1.0.0</div><strong>GLB を再読込して確認</strong><div class="stats"><div><b>${data.reimport.targets.length}</b> 表情</div><div><b>${data.reimport.joints}</b> 骨</div><div><b>${data.mounts}</b> 追加部品</div></div></div></section>
<section>
<h2><span class="index">01</span>歌唱用に5つの口形を追加</h2>
<p>同じ顔とカメラで、口の開き・横幅・口角を変えたシェイプキーを確認。</p>
<div class="vowels">${thumb("Rest","無表情")}${[..."AIUEO"].map((v,i)=>thumb("Vowel."+v, "あいうえお"[i]+"　"+v)).join("")}</div>
<h2><span class="index">02</span>袖口に沿う金の縁と宝石</h2>
<p>左右の袖口と星形の飾りからウェイトを転送。下は右腕の動き。</p>
<div class="cuffs">${thumb("stand","直立")}${thumb("wave","手を振る")}${thumb("bend","深く曲げる")}</div>
</section></div>
<section class="lower"><div class="line"><h2><span class="index">03</span>回転中の画像から、同じ飾り束を特定</h2><div class="tag">髪 88 → 89 束　／　髪の骨 57 → 57 本</div></div>
<p>白い丸の中心が指定した画素。飾り束 Ripple は主束 Fall7 の骨を共有し、カメラと髪が動く3フレームで一致。</p>
<div class="orbit">${data.picks_by_frame.map(orbit).join("")}</div></section>
<footer><span>Blender ${data.blender}　・　掲載画像は Blender のレンダー　・　GLB の輪郭線と光沢は表示環境によって異なります。</span><small>ASTRA　/　0.15</small></footer>
</main></html>`;
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME||undefined});
 try{
  const page=await browser.newPage({viewport:{width:1480,height:1500},offline:true});
  await page.setContent(html);
  await page.evaluate(()=>Promise.all([document.fonts.ready,...Array.from(document.images,im=>im.decode())]));
  await page.locator("main").screenshot({path:output,type:"jpeg",quality:95});
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
