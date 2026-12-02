// Run the JS verifier's own JCS function without importing the verifier.
//
// verify.mjs is a 1,315-line CLI with no export and a main body that runs on
// import, so `import` would execute the verifier. Instead this reads the file,
// extracts the `function jcs(value) {...}` block verbatim, and evaluates that
// text on its own. The extracted source is hashed and printed, so anyone can
// confirm the function that ran is the one in the file.
//
// usage: node tools/verify-js/jcs-cli.mjs vectors.json
//   vectors.json: [{"id": "...", "json": "<raw JSON text>"}, ...]
// prints: {"source_sha256": "...", "results": [{"id": "...", "sha256": "..."}]}
// exit 3 if the extraction finds no function or the vectors do not parse.

import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const src = readFileSync(join(here, "verify.mjs"), "utf8");
const m = src.match(/^function jcs\(value\) \{[\s\S]*?^\}/m);
if (!m) {
  process.stderr.write("jcs-cli: could not extract function jcs from verify.mjs\n");
  process.exit(3);
}
const extracted = m[0];
const sourceSha = createHash("sha256").update(extracted, "utf8").digest("hex");
// eslint-disable-next-line no-new-func
const jcs = new Function(extracted + "\nreturn jcs;")();

const path = process.argv[2];
if (!path) {
  process.stderr.write("jcs-cli: give a vectors file\n");
  process.exit(3);
}
let vectors;
try {
  vectors = JSON.parse(readFileSync(path, "utf8"));
} catch (err) {
  process.stderr.write("jcs-cli: unreadable vectors file: " + err.message + "\n");
  process.exit(3);
}

const results = [];
for (const v of vectors) {
  try {
    const value = JSON.parse(v.json);
    const bytes = Buffer.from(jcs(value), "utf8");
    results.push({ id: v.id, sha256: createHash("sha256").update(bytes).digest("hex"), bytes: bytes.length });
  } catch (err) {
    results.push({ id: v.id, error: String(err && err.message || err) });
  }
}
process.stdout.write(JSON.stringify({ implementation: "verify-js:jcs (extracted)", source_sha256: sourceSha, results }, null, 1));
