#!/usr/bin/env node
/**
 * Read an export bundle with Node's standard library only.
 *
 *   node tools/verify_bundle.mjs governance/export-bundle.json
 *   node tools/verify_bundle.mjs bundle.json --json
 *
 * This is the second, independent reader: Python in read_bundle.py, JavaScript here,
 * neither importing the code that wrote the bundle. Two languages agreeing on the
 * digests is the cheapest honest evidence that the format is parseable outside its
 * author's toolchain -- and it is still the same operator running it, which is why
 * the report keeps that claim at PARTIAL rather than upgrading it.
 *
 * JSON.stringify already emits ECMAScript Number::toString and escapes exactly as
 * RFC 8785 requires; only key order has to be imposed, and default string comparison
 * in JS *is* the UTF-16 code-unit order JCS asks for.
 *
 * Exit codes: 0 intact, 1 a check failed, 2 unreadable.
 */
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

const SEAL_FIELDS = ["path", "first_verified", "verifier_version", "rule_version"];

const canon = (v) => {
  if (Array.isArray(v)) return "[" + v.map(canon).join(",") + "]";
  if (v && typeof v === "object") {
    return "{" + Object.keys(v).sort().map((k) =>
      JSON.stringify(k) + ":" + canon(v[k])).join(",") + "}";
  }
  if (typeof v === "number" && !Number.isFinite(v)) {
    throw new Error("non-finite number is not valid JSON");
  }
  return JSON.stringify(v);
};

const sha = (s) => createHash("sha256").update(s, "utf8").digest("hex");

function check(bundle) {
  const problems = [];
  const notes = [];
  if (!bundle || typeof bundle !== "object" || !bundle.kinds) {
    return { problems: ["not a bundle: no `kinds`"], notes };
  }
  const body = {};
  for (const [k, v] of Object.entries(bundle)) if (k !== "bundle_digest") body[k] = v;
  if (!bundle.bundle_digest) problems.push("no bundle_digest");
  else if (sha(canon(body)) !== bundle.bundle_digest) {
    problems.push("bundle_digest does not match the body");
  }

  let readable = 0, unreadable = 0;
  for (const [kind, section] of Object.entries(bundle.kinds)) {
    for (const [i, ent] of (section.entries || []).entries()) {
      const where = `${kind}[${i}] ${ent.path || "?"}`;
      if (SEAL_FIELDS.some((f) => !(f in ent))) {
        problems.push(`${where}: missing a seal field`);
        continue;
      }
      const sealed = {};
      for (const f of SEAL_FIELDS) sealed[f] = ent[f];
      if (sha(canon(sealed)) !== ent.seal_sha) {
        problems.push(`${where}: first-verified stamp was rewritten`);
      }
      if (ent.embedded) {
        if (typeof ent.content !== "string") {
          problems.push(`${where}: embedded but content is not text`);
        } else if (sha(ent.content) !== ent.sha256) {
          problems.push(`${where}: content does not match sha256`);
        } else readable += 1;
      } else unreadable += 1;
      (ent.revalidations || []).forEach((rev, j) => {
        if (!rev.revalidated_at || !rev.verifier_version) {
          problems.push(`${where}: revalidation ${j} has no date or verifier`);
        }
      });
    }
  }
  notes.push(`${readable} entries read in full, ${unreadable} by reference only`);
  notes.push(`bundle dated ${bundle.generated_at}, rule ${bundle.rule_version}, ` +
             `verifier ${bundle.verifier_version}`);
  return { problems, notes };
}

const argv = process.argv.slice(2);
const target = argv.find((a) => !a.startsWith("--"));
if (!target) {
  console.log("usage: verify_bundle.mjs BUNDLE [--json]");
  process.exit(2);
}
let bundle;
try {
  bundle = JSON.parse(readFileSync(target, "utf8"));
} catch (err) {
  console.log(`could not read ${target}: ${err.message}`);
  process.exit(2);
}
const { problems, notes } = check(bundle);
if (argv.includes("--json")) {
  console.log(JSON.stringify({ ok: problems.length === 0, problems, notes }, null, 2));
} else {
  for (const n of notes) console.log("NOTE", n);
  for (const p of problems) console.log("FAIL", p);
  console.log("VERDICT:", problems.length ? "BROKEN" : "READABLE AND INTACT");
}
process.exit(problems.length ? 1 : 0);