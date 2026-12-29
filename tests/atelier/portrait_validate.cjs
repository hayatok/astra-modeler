// SPDX-License-Identifier: GPL-3.0-or-later
// Run with Node and the optional Khronos gltf-validator package.
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const validator = require("gltf-validator");

async function check(paths) {
  const subjects = {};
  for (const file of paths) {
    const bytes = fs.readFileSync(file);
    const name = path.basename(path.dirname(file));
    const { issues, info } = await validator.validateBytes(new Uint8Array(bytes), {uri:"model.glb"});
    const {numErrors, numWarnings, numInfos, numHints, messages} = issues;
    if (numErrors || numWarnings) throw new Error(JSON.stringify(issues).slice(0, 1600));
    subjects[name] = {
      sha256: crypto.createHash("sha256").update(bytes).digest("hex"),
      numErrors, numWarnings, numInfos, numHints, messages,
      vertices:info.totalVertexCount,triangles:info.totalTriangleCount,
    };
  }
  return {validator:validator.version(), subjects};
}
check(process.argv.slice(2)).then(data=>console.log(JSON.stringify(data,null,2))).catch(e=>{console.error(e);process.exitCode=1;});
