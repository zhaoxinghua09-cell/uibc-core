#!/usr/bin/env node
/**
 * Read, or restore, an export bundle with Node's standard library only.
 *
 *   node tools/verify_bundle.mjs bundle.json [--json]
 *   node tools/import_bundle.mjs bundle.json --into DIR [--apply] [--json]
 *
 * This is the second, independent reader: Python in read_bundle.py, JavaScript here,
 * neither importing the code that wrote the bundle. Two languages agreeing on the
 * digests is the cheapest honest evidence that the format is parseable outside its
 * author's toolchain -- and it is still the same operator running it, which is why
 * the report keeps that claim at PARTIAL rather than upgrading it.
 *
 * `import_bundle.mjs` is the reason this file exports instead of only running:
 * a receiver that must install Python to restore is not portable to a large part of
 * the world, and a second implementation that copies the first one's code would agree
 * with it by construction rather than by correctness. One implementation, two entry
 * points, is the honest version of "two readers".
 *
 * JSON.stringify already emits ECMAScript Number::toString and escapes exactly as
 * RFC 8785 requires; only key order has to be imposed, and default string comparison
 * in JS *is* the UTF-16 code-unit order JCS asks for.
 *
 * Exit codes: 0 intact, 1 a check failed, 2 unreadable.
 */
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

export const SEAL_FIELDS = ["path", "first_verified", "verifier_version", "rule_version"];

// The eight kinds the format defines. Hard-coded on purpose: a reader that asks the
// writer which kinds exist cannot notice a ninth one appearing. The tamper corpus
// found this missing in v33 -- a bundle with an invented kind verified cleanly in
// both standalone readers and only the package's own verifier rejected it.
export const EXPORT_KINDS = ["IDENTITY", "AUTHORIZATION", "TEST_VECTOR",
  "VERIFICATION_REPORT", "EVIDENCE", "VERSION_RULE", "INTEROP", "AUDIT_EVENT"];

export const canon = (v) => {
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

export const sha = (s) => createHash("sha256").update(s, "utf8").digest("hex");

export function check(bundle) {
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
  const seen = new Map();
  for (const [kind, section] of Object.entries(bundle.kinds)) {
    if (!EXPORT_KINDS.includes(kind)) {
      problems.push(`${kind}: not one of the eight kinds the format defines`);
      continue;
    }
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
      // Two entries claiming the same path: a restore would write one and lose the
      // other, and which one survives depends on iteration order.
      if (seen.has(ent.path)) {
        problems.push(`${where}: path also claimed by ${seen.get(ent.path)}`);
      } else seen.set(ent.path, where);
      if (ent.embedded) {
        if (typeof ent.content !== "string") {
          problems.push(`${where}: embedded but content is not text`);
        } else if (sha(ent.content) !== ent.sha256) {
          problems.push(`${where}: content does not match sha256`);
        } else readable += 1;
      } else {
        // "Not embedded" and "has content" cannot both be true; one of the two is a
        // lie and a restore would act on the wrong one.
        if (ent.content !== undefined && ent.content !== null) {
          problems.push(`${where}: marked not embedded but carries content`);
        }
        unreadable += 1;
      }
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

function main(argv) {
  const target = argv.find((a) => !a.startsWith("--"));
  if (!target) {
    console.log("usage: verify_bundle.mjs BUNDLE [--json]");
    return 2;
  }
  let bundle;
  try {
    bundle = JSON.parse(readFileSync(target, "utf8"));
  } catch (err) {
    console.log(`could not read ${target}: ${err.message}`);
    return 2;
  }
  const { problems, notes } = check(bundle);
  if (argv.includes("--json")) {
    console.log(JSON.stringify({ ok: problems.length === 0, problems, notes }, null, 2));
  } else {
    for (const n of notes) console.log("NOTE", n);
    for (const p of problems) console.log("FAIL", p);
    console.log("VERDICT:", problems.length ? "BROKEN" : "READABLE AND INTACT");
  }
  return problems.length ? 1 : 0;
}

if (import.meta.url === pathToFileURL(process.argv[1] || "").href) {
  process.exit(main(process.argv.slice(2)));
}