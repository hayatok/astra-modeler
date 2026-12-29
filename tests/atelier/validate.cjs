// SPDX-License-Identifier: GPL-3.0-or-later
// Usage: node tests/atelier/validate.cjs work/study/*/model/model.glb
// Install Khronos glTF Validator in the test environment only.
"use strict";

const fs = require("node:fs");
const crypto = require("node:crypto");
const validator = require("gltf-validator");

async function main(files) {
  if (!files.length) throw new Error("Provide one or more GLB files");
  for (const file of files) {
    const bytes = fs.readFileSync(file);
    const report = await validator.validateBytes(new Uint8Array(bytes), { maxIssues: 5000 });
    report.sha256 = crypto.createHash("sha256").update(bytes).digest("hex");
    fs.writeFileSync(file + ".json", JSON.stringify(report, null, 2) + "\n");
    const { numErrors, numWarnings, numInfos, truncated } = report.issues;
    console.log(file, "errors", numErrors, "warnings", numWarnings, "infos", numInfos);
    if (numErrors || numWarnings || truncated) process.exitCode = 1;
  }
}

main(process.argv.slice(2)).catch(err => {
  console.error(err);
  process.exitCode = 1;
});
