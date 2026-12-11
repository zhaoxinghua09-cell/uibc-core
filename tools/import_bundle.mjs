#!/usr/bin/env node
/**
 * Restore an export bundle into a directory, with Node's standard library only.
 *
 *   node tools/import_bundle.mjs bundle.json --into DIR [--apply] [--json]
 *
 * The Python side has done this since v32. This file exists so the answer to
 * "can someone take the data and use it without your toolchain?" does not depend on
 * Python being installed -- which, on a great many machines, it is not.
 *
 * The same three rules as the Python importer, because they are about not losing the
 * newer copy rather than about a language:
 *
 *   missing at the target        -> create
 *   both present, same digest    -> identical, nothing to do
 *   both present, different      -> conflict, and the bundle loses
 *   carried by reference only    -> unavailable, listed rather than skipped
 *
 * A bundle that fails verification restores nothing, even with --apply.
 *
 * Exit codes: 0 plan is clean (created what was asked, or dry run), 1 refused, 2 unreadable.
 */
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { createHash } from "node:crypto";
import { check, sha } from "./verify_bundle.mjs";

const shaBytes = (buf) => createHash("sha256").update(buf).digest("hex");

function planImport(bundle, into, apply) {
  const verdict = check(bundle);
  const counts = { create: 0, identical: 0, conflict: 0, unavailable: 0 };
  const plan = [];
  for (const [kind, section] of Object.entries(bundle.kinds || {})) {
    for (const ent of section.entries || []) {
      const rel = ent.path;
      if (!ent.embedded) {
        plan.push({ kind, path: rel, action: "unavailable" });
        counts.unavailable += 1;
        continue;
      }
      const data = Buffer.from(ent.content ?? "", "utf8");
      const dest = resolve(join(into, rel));
      if (resolve(dest) !== dest || !dest.startsWith(resolve(into))) {
        plan.push({ kind, path: rel, action: "conflict" });
        counts.conflict += 1;
        continue;
      }
      let action;
      if (!existsSync(dest)) action = "create";
      else action = shaBytes(readFileSync(dest)) === shaBytes(data) ? "identical" : "conflict";
      plan.push({ kind, path: rel, action, sha256: ent.sha256 });
      counts[action] += 1;
      if (action === "create" && apply && verdict.problems.length === 0) {
        mkdirSync(dirname(dest), { recursive: true });
        writeFileSync(dest, data);
      }
    }
  }
  return {
    ok: verdict.problems.length === 0 && counts.conflict === 0,
    applied: Boolean(apply) && verdict.problems.length === 0,
    errors: verdict.problems,
    counts,
    plan,
  };
}

function main(argv) {
  const positional = argv.filter((a) => !a.startsWith("--"));
  const bundlePath = positional[0];
  const into = argv.includes("--into") ? argv[argv.indexOf("--into") + 1] : ".";
  const apply = argv.includes("--apply");
  if (!bundlePath) {
    console.log("usage: import_bundle.mjs BUNDLE --into DIR [--apply] [--json]");
    return 2;
  }
  let bundle;
  try {
    bundle = JSON.parse(readFileSync(bundlePath, "utf8"));
  } catch (err) {
    console.log(`could not read ${bundlePath}: ${err.message}`);
    return 2;
  }
  if (existsSync(into) && !statSync(into).isDirectory()) {
    console.log(`not a directory: ${into}`);
    return 2;
  }
  const result = planImport(bundle, into, apply);
  if (argv.includes("--json")) {
    console.log(JSON.stringify(result, null, 2));
  } else {
    for (const row of result.plan) {
      if (row.action !== "identical") console.log(`${row.action.padEnd(12)} ${row.path}`);
    }
    const c = result.counts;
    console.log(`IMPORT ${result.ok ? "OK" : "REFUSED"}: ${c.create} create, ` +
                `${c.identical} identical, ${c.conflict} conflict, ` +
                `${c.unavailable} unavailable${result.applied ? "" : " (dry run)"}`);
    for (const e of result.errors) console.log("FAIL", e);
  }
  return result.ok ? 0 : 1;
}

process.exit(main(process.argv.slice(2)));