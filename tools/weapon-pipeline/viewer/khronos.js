#!/usr/bin/env node
// Khronos glTF validator:  node khronos.js <model.glb>   (exit 1 if it reports errors)
const fs = require('fs');
const { nodeModule } = require('./browser');
const validator = require(nodeModule('gltf-validator'));

validator.validateBytes(new Uint8Array(fs.readFileSync(process.argv[2])), { maxIssues: 200 }).then((report) => {
  const { numErrors, numWarnings, numInfos, messages } = report.issues;
  console.log(`${numErrors} errors, ${numWarnings} warnings, ${numInfos} infos`);
  const counts = {};
  for (const m of messages) counts[m.code] = (counts[m.code] || 0) + 1;
  for (const [code, n] of Object.entries(counts)) {
    const first = messages.find((m) => m.code === code);
    console.log(`    ${code} x${n}, first at ${first.pointer}: ${first.message}`);
  }
  process.exit(numErrors ? 1 : 0);
});
