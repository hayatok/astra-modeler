// SPDX-License-Identifier: GPL-3.0-or-later
// Test the pure camera math from the shipped review page, with no DOM or network.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const page = readFileSync(new URL("../../astra_modeler/fit/turn.html", import.meta.url), "utf8");
const script = page.split('<script>')[1].split('</script>')[0].replace("/*DATA*/", "{}");
const functions = (from, to) => {
  const a = script.indexOf("function " + from + "("), b = script.indexOf("function " + to + "(");
  assert(a > 0 && b > a);
  return script.slice(a, b);
};
const N = 512;
const cameras = [[0, 0], [47, -16], [-85, 8], [150, 19], [-37, 32]];
const frames = cameras.map(([yaw, pitch], i) => {
  const az = yaw * Math.PI / 180, el = pitch * Math.PI / 180;
  const u = [Math.cos(az), Math.sin(az), 0];
  const v = [-Math.sin(az)*Math.sin(el), Math.cos(az)*Math.sin(el), Math.cos(el)];
  const w = [Math.sin(az)*Math.cos(el), -Math.cos(az)*Math.cos(el), Math.sin(el)];
  const camera = {center:[4+0.05*i, -2-0.04*i, 7], scale:240 + i*3};
  return {axes:[u,v,w], camera};
});
const order = [0,1,2,3,4];
const landmark = [4.25, -2.27, 6.98];
const project = (frame, xyz) => frame.axes.slice(0,2).map((vec, k) =>
  N/2 + (k?-1:1) * frame.camera.scale * vec.reduce((s,v,j)=>s+v*(xyz[j]-frame.camera.center[j]), 0));
const layers = frames.map((f,i) => {
  const w = 480 + 13*i, h = 513 - i*12, zoom = 73 + 4*i, x = i-7, y = 33-i;
  const k = zoom/100*N/Math.max(w,h);
  const [a,b] = project(f, landmark);
  return {crop:[819*i, 65, w, h], zoom, x, y, point:[w/2 + (a-N/2-x)/k, h/2 + (b-N/2-y)/k]};
});
const api = runInNewContext(
  functions("source","paint") + functions("placement","writeMemo") + "({point,predict,placement})",
  {layers,order,N,frames}, {timeout:3000}
);
const near = (a,b) => assert(Math.hypot(a[0]-b[0],a[1]-b[1]) < 1e-7);
for (let i=0;i<frames.length;i++){
  near(api.point(i),project(frames[i],landmark));
  near(api.predict(i),api.point(i));
  const snapshot = JSON.stringify(layers);
  const result = api.placement(order,i);
  assert.equal(JSON.stringify(layers),snapshot);
  for (const r of result){
    near(r.xy,api.point(r.i));
    near(r.dest,r.old);
  }
}
// The prediction must not use the point it is testing.
const old = api.predict(1);
layers[1].point[0] -= 43;
near(api.predict(1), old);
const adjusted = api.placement(order, 0);
near(adjusted[0].xy,api.point(0));
assert(adjusted[1].dest[0] > adjusted[1].old[0]);
assert(Math.abs(adjusted[2].xy[0]-api.point(2)[0])>0.01);
// The corrections must agree with one world point along the anchor ray.
const ray=frames[0].axes[2];
const error = depth => frames.reduce((sum,f,i) => {
  const test=project(f,landmark.map((v,j)=>v+depth*ray[j]));
  return sum+test.reduce((s,v,k)=>s+(v-api.point(i)[k])**2,0);
},0);
const t = (error(-1)-error(1))/(2*(error(1)+error(-1)-2*error(0)));
for (const r of adjusted) near(r.xy,project(frames[r.i],landmark.map((v,j)=>v+t*ray[j])));
assert.equal(api.placement([1,2],1),null);
assert.equal(api.placement([1,2,3],4),null);
for (const i of [2,3,4]) layers[i].point=null;
assert.equal(api.predict(0),null);
frames[1].axes=frames[0].axes;
frames[2].axes=frames[0].axes.map(row=>row.map(v=>-v));
layers[2].point=[120,50];
assert.equal(api.predict(2),null);
assert.equal(api.placement([0,1,2],0),null);

// Check error amplification in the drawing stage, before there is a model.
// Use a point with known 3D coordinates and three independent horizontal cameras.
function horizontal(yaws) {
  const views = yaws.map(yaw => {
    const a = yaw * Math.PI / 180;
    return {
      axes:[[Math.cos(a),Math.sin(a),0],[0,0,1],[Math.sin(a),-Math.cos(a),0]],
      camera:{center:[4,-2,7],scale:240}
    };
  });
  const marks = views.map(f => project(f, landmark));
  const drawings = marks.map(([x,y]) => ({
    crop:[0,0,N,N],zoom:100,x:0,y:0,point:[x,y]
  }));
  const math = runInNewContext(functions("source","paint") + "({predict})", {
    frames:views, layers:drawings, N, order:[0,1,2]
  }, {timeout:3000});
  return {marks,drawings,predict:math.predict};
}

for (const second of [15,180]) {
  assert.equal(horizontal([0,second,90]).predict(2),null);
}
for (const [a,b,worst] of [[0,30,3.732051],[0,45,2.414214],[0,75,1.303225],[-45,45,1.414214]]) {
  const {marks,drawings,predict} = horizontal([a,b,90]);
  const offsets = [-1,0,1].flatMap(x => [-1,0,1].map(y => [x,y]));
  const errors = [];
  for (const first of offsets) for (const second of offsets) {
    for (const [i,shift] of [first,second].entries()){
      drawings[i].point = marks[i].map((v,j) => v+shift[j]);
    }
    const [u,v] = predict(2);
    assert(Math.abs(v-marks[2][1]) <= 1+1e-9);
    errors.push(Math.abs(u-marks[2][0]));
  }
  assert.equal(errors.length,81);
  const peak = Math.max(...errors);
  assert(Math.abs(peak-worst)<1e-6);
  console.log("PROFILE CHECK",a,b,errors.length,peak.toFixed(3));
}
// One bad click can give a larger error on a completely correct drawing.
// A residual measures disagreement between views. The cause can be elsewhere.
{
  const {drawings,predict} = horizontal([0,45,90]);
  drawings[1].point[0] += 4;
  const error = drawings.map((d,i) => Math.abs(d.point[0] - predict(i)[0]));
  assert(Math.abs(error[1]-4)<1e-7);
  for (const j of [0,2]) assert(Math.abs(error[j]-4*Math.SQRT2)<1e-7);
  console.log("MISPLACED OBLIQUE",error.map(e=>e.toFixed(3)).join(" "));
}
console.log("LANDMARK PASS: projection, held point, fixed view, least squares, zoom and degenerate rays");
