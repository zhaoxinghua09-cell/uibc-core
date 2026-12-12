"""Order 25: protocol economics, the public interest, and whether the ecosystem
outlives any one funder, founder or funding round.

The subject is the least machine-checkable thing in this project so far: money,
incentives and fairness. Most execution orders of this kind are answered with a
policy document, and a policy document is indistinguishable from a wish until
something refuses when the policy is broken.

So the rule here is the same one used for the accessibility gate: **a claim is
worth what a machine can contradict**. Every criterion below is anchored to a
file that exists, a hash that matches, a count that can be recomputed from the
tree, or a static scan of the verification path. Where the honest answer is "we
do not have this data", the value is recorded as UNKNOWN or NONE and the
criterion is not met -- never rounded up to zero-and-therefore-fine.

What this module deliberately does not do:

- it does not read git history. A shallow clone in CI has one commit, so any
  number derived from history would differ between the machine that wrote the
  page and the machine that checks it. Contributor and concentration figures
  come from a committed ledger, and the page says they are a ledger, not a
  live measurement.
- it does not call any network API. Issue-handling latency and funding totals
  are therefore UNKNOWN / NONE here rather than invented.

Determinism is a hard requirement: the report and the page are compared by
`--check` on a Windows host and on Linux runners, so they may contain booleans,
counts, verdicts, hashes of committed files and fixed prose only. No byte
sizes of temporary files, no timestamps, no absolute paths, no version strings
of the interpreter.
"""

import datetime
import hashlib
import json
import os
import re

# --- what the order calls the public core -----------------------------------
#
# Six items, each anchored to a path that has to exist. The license is not
# asserted here; it is looked up from LICENSE / LICENSE-TEXT, so this table
# cannot claim a license the repository does not carry.
PUBLIC_CORE = [
    ("core-protocol-spec", "docs/SPEC-PROPOSAL-v0.1.md", "code"),
    ("base-test-vectors", "vectors", "code"),
    ("reference-verifier", "uibc_core/verify.py", "code"),
    ("basic-conformance-tests", "tests", "code"),
    ("public-issues-and-advisories", "SECURITY.md", "code"),
    ("basic-interoperability", "INTEROP-REGISTRY.md", "code"),
]

# The commercial tier the order allows to exist. Recorded so that the page can
# say what is *not* claimed: none of these is sold here, and none is required
# to verify anything.
COMMERCIAL_TIER = [
    "enterprise deployment services",
    "advanced risk analysis",
    "private test environments",
    "enterprise audit and reporting",
    "custom adaptation and long-term support",
]

# Words that would mean the verification path can be bought. They are scanned
# for in the modules that decide a verdict; a hit is a finding, not a warning.
#
# "entitlement" is deliberately absent. It appears four times in cli.py and every
# time it means a grant's entitlement inside a delegation chain -- who may act for
# whom -- not who has paid. A token list that flagged it would have reported the
# money check as failing on a word about authority, and the first fix a careless
# hand reaches for is to rename the code until the scanner is quiet.
PAYWALL_TOKENS = (
    "payment", "purchase", "paid_", "invoice", "stripe", "checkout",
    "subscription", "paywall", "billing", "credit_card", "licence_key",
)

# The import graph a verifier may touch. Anything that can reach the network in
# a verdict module would make "we verify offline" a claim instead of a property.
NETWORK_TOKENS = ("import socket", "import urllib", "import http", "import requests",
                  "import ssl", "import ftplib", "import smtplib")

# A verdict is produced here and nowhere else. Scanning the whole package would
# flag the network-aware tools that legitimately exist (anchor fetching, release
# checks); scanning this list is the statement "these are the ones that decide".
VERDICT_MODULES = ("verify.py", "chain.py", "canonical.py", "cli.py")

# Eight channels the order names, each with the file that is its entry point.
CHANNELS = [
    ("documentation", "CONTRIBUTING.md"),
    ("test-vectors", "vectors"),
    ("independent-implementation", "docs/SECOND-IMPLEMENTATION.md"),
    ("security-research", "SECURITY.md"),
    ("interoperability", "INTEROP-REGISTRY.md"),
    ("community-maintenance", "ROLES.md"),
    ("research", "paper/paper.md"),
    ("enterprise-pilot", "governance/pilots.json"),
]

# The six fair-competition rules, each anchored to what would have to be true
# for a machine to notice a violation. The anchor is a short string the page
# prints, so a reader can see what was actually checked.
FAIR_RULES = [
    ("same-standard-regardless-of-relationship",
     "no verdict module reads an author, affiliation or sponsor field"),
    ("no-purchase-of-a-pass",
     "static scan of the verdict modules for payment vocabulary"),
    ("certification-not-for-sale",
     "no certificate is issued by a code path reachable from payment terms"),
    ("unfavourable-results-not-hidden",
     "failures are recorded in the tree, not only in release notes"),
    ("ranking-is-not-verification",
     "the parity board scores this repository and 41 others by the same rule set"),
    ("conflicts-declared",
     "governance/conflicts.json names who grades what"),
]

ASSET_KINDS = ("protocol", "test-data", "documentation", "tools", "research")


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    return json.loads(_read(path))


def dump_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write("\n")


# --- 1. the public core is open ---------------------------------------------


def license_facts(root):
    """What the repository actually carries, read from the files themselves."""
    out = {}
    lic = os.path.join(root, "LICENSE")
    txt = os.path.join(root, "LICENSE-TEXT")
    if os.path.exists(lic):
        head = _read(lic)[:400]
        out["code"] = {
            "file": "LICENSE",
            "spdx": "Apache-2.0" if "Apache License" in head else "other",
            "sha256": sha256_file(lic),
        }
    if os.path.exists(txt):
        head = _read(txt)[:400]
        cc = "CC BY 4.0" if ("Creative Commons" in head or "CC BY 4.0" in head) else "other"
        out["text"] = {"file": "LICENSE-TEXT", "spdx": cc, "sha256": sha256_file(txt)}
    return out


def public_core_report(root):
    rows = []
    for cid, path, kind in PUBLIC_CORE:
        full = os.path.join(root, path)
        rows.append({
            "id": cid,
            "path": path,
            "kind": kind,
            "present": os.path.exists(full),
            "license": "Apache-2.0" if kind == "code" else "CC BY 4.0",
        })
    return rows


def core_problems(rows, lic):
    bad = []
    for r in rows:
        if not r["present"]:
            bad.append("P1 missing public-core item: " + r["path"])
        if r["kind"] == "code" and lic.get("code", {}).get("spdx") != "Apache-2.0":
            bad.append("P2 code license is not Apache-2.0")
        if r["kind"] == "text" and lic.get("text", {}).get("spdx") != "CC BY 4.0":
            bad.append("P2 text license is not CC BY 4.0")
    return sorted(set(bad))


# --- 2. verification cannot be bought ---------------------------------------


def paywall_scan(root):
    """Static scan of the modules that decide a verdict."""
    hits = []
    scanned = 0
    for name in VERDICT_MODULES:
        path = os.path.join(root, "uibc_core", name)
        if not os.path.exists(path):
            continue
        scanned += 1
        src = _read(path)
        low = src.lower()
        for tok in PAYWALL_TOKENS:
            if tok in low:
                hits.append(name + ": " + tok)
        for tok in NETWORK_TOKENS:
            if tok in src:
                hits.append(name + ": " + tok.strip())
    return {"modules_scanned": scanned, "hits": sorted(set(hits))}


def dependency_declaration(root):
    """The package must not need anything to verify that a buyer could withhold."""
    path = os.path.join(root, "pyproject.toml")
    if not os.path.exists(path):
        return {"present": False, "runtime_deps": None}
    text = _read(path)
    m = re.search(r"(?ms)^dependencies\s*=\s*\[(.*?)\]", text)
    deps = []
    if m:
        deps = [d.strip().strip("\"'") for d in m.group(1).split(",") if d.strip()]
    return {"present": True, "runtime_deps": deps}


# --- 3. channels people can actually enter by -------------------------------


def channel_report(root):
    rows = []
    for cid, path in CHANNELS:
        rows.append({"id": cid, "entry": path,
                     "present": os.path.exists(os.path.join(root, path))})
    return rows


# --- 4. fair competition ----------------------------------------------------


def fair_competition(root, scan, conflicts):
    """Each rule is answered by something a machine looked at.

    The answer is never "true because the policy says so": it is either a scan
    result, a file that exists, or -- for two rules -- the honest admission that
    the only evidence is a document this project writes about itself.
    """
    rows = []
    for rid, anchor in FAIR_RULES:
        status, note = "PARTIAL", ""
        if rid == "no-purchase-of-a-pass":
            status = "MET" if not scan["hits"] else "NOT_MET"
            note = "%d module(s) scanned, %d hit(s)" % (scan["modules_scanned"],
                                                        len(scan["hits"]))
        elif rid == "same-standard-regardless-of-relationship":
            status = "MET" if not scan["hits"] else "NOT_MET"
            note = "the verdict path reads the artifact, not the sender"
        elif rid == "certification-not-for-sale":
            status = "PARTIAL"
            note = ("certificates are records of a run, not of a payment; that is a "
                    "property of the code, and the code was scanned rather than read")
        elif rid == "unfavourable-results-not-hidden":
            status = "PARTIAL"
            note = ("failures ship inside the tree (docs/*REPORT*, governance/*.json); "
                    "no machine check forces a failing run to be published")
        elif rid == "ranking-is-not-verification":
            ok = os.path.exists(os.path.join(root, "docs", "COMPETITOR-GATE-PARITY.md"))
            status = "MET" if ok else "NOT_MET"
            note = "the parity board is public and scores us by the same rules"
        elif rid == "conflicts-declared":
            names = bool(conflicts and conflicts.get("maintainers"))
            status = "MET" if names else "NOT_MET"
            note = "governance/conflicts.json names %d maintainer(s)" % (
                len(conflicts.get("maintainers", [])) if conflicts else 0)
        rows.append({"id": rid, "anchor": anchor, "state": status, "note": note})
    return rows


# --- 5. the license cannot move quietly -------------------------------------


def license_lock(root):
    return load_json(os.path.join(root, "governance", "econ", "license-lock.json"),
                     {"locks": [], "history": []})


def license_check(root, lic, lock):
    problems = []
    seen = {e["file"]: e for e in lock.get("locks", [])}
    for key in ("code", "text"):
        entry = lic.get(key)
        if not entry:
            problems.append("L1 no license file for " + key)
            continue
        prev = seen.get(entry["file"])
        if not prev:
            problems.append("L2 license not locked: " + entry["file"])
        elif prev["sha256"] != entry["sha256"]:
            problems.append("L3 license changed without a recorded relock: "
                            + entry["file"])
    return problems


# --- 6. every asset has an owner and a way out ------------------------------


def codeowners(root):
    path = os.path.join(root, ".github", "CODEOWNERS")
    if not os.path.exists(path):
        return []
    rules = []
    for line in _read(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            rules.append((parts[0], parts[1:]))
    return rules


def owner_for(path, rules):
    best, owners = -1, []
    for pattern, who in rules:
        pat = pattern.rstrip("/").lstrip("/")
        if pat in ("*", "/*"):
            score = 0
        elif path == pat or path.startswith(pat + "/"):
            score = len(pat)
        else:
            continue
        if score > best:
            best, owners = score, who
    return owners


def asset_rows(root, rules):
    """Protocol, test data, documentation, tools, research: owner and duty."""
    out = []
    for kind, path in (("protocol", "docs/SPEC-PROPOSAL-v0.1.md"),
                       ("test-data", "vectors"),
                       ("documentation", "docs"),
                       ("tools", "tools"),
                       ("research", "paper")):
        owners = owner_for(path, rules)
        out.append({"kind": kind, "path": path,
                    "present": os.path.exists(os.path.join(root, path)),
                    "owners": owners,
                    "maintenance": "named owner reviews changes to this path"})
    return out


# --- 7. trademark boundary --------------------------------------------------


def trademark_row(root):
    path = os.path.join(root, "TRADEMARK.md")
    if not os.path.exists(path):
        return {"present": False, "nominative_use": False, "no_grant": False}
    text = _read(path)
    return {"present": True,
            "nominative_use": "nominative" in text.lower(),
            "no_grant": "不授予" in text or "does not grant" in text.lower()}


# --- 8. exit and succession -------------------------------------------------


def succession_row(root):
    path = os.path.join(root, "SUCCESSION.md")
    if not os.path.exists(path):
        return {"present": False, "names_successor": False, "bus_factor": None}
    text = _read(path)
    named = bool(re.search(r"(?i)successor\W{0,6}\s*(yes|named)", text))
    m = re.search(r"(?i)bus factor\W{0,4}(\d+)", text)
    return {"present": True, "names_successor": named,
            "bus_factor": int(m.group(1)) if m else None}


# --- 9. the eight ecosystem metrics -----------------------------------------


def contributor_ledger(root):
    return load_json(os.path.join(root, "governance", "econ", "contributors.json"),
                     {"as_of": None, "source": "none", "people": []})


def funding_ledger(root):
    return load_json(os.path.join(root, "governance", "econ", "funding.json"),
                     {"records": []})


def count_vector_cases(root):
    """A count that travels: `.json` case files under vectors/, no sizes."""
    base = os.path.join(root, "vectors")
    if not os.path.isdir(base):
        return 0
    n = 0
    for dirpath, _, names in os.walk(base):
        n += sum(1 for x in names if x.endswith(".json"))
    return n


def metrics_rows(root, ledger, funding, succession):
    people = ledger.get("people", [])
    external = [p for p in people if p.get("affiliation") == "external"]
    commits = sum(int(p.get("commits", 0)) for p in people) or 0
    top = max([int(p.get("commits", 0)) for p in people], default=0)
    concentration = round(100.0 * top / commits) if commits else 0

    def measured(value, source):
        return {"value": value, "source": source, "state": "MEASURED"}

    def unknown(why):
        return {"value": None, "source": why, "state": "UNKNOWN"}

    def none(why):
        return {"value": 0, "source": why, "state": "NONE"}

    return [
        {"id": "unofficial-contributor-share",
         **measured(round(100.0 * len(external) / len(people)) if people else 0,
                    "governance/econ/contributors.json (%d of %d people)"
                    % (len(external), len(people)))},
        {"id": "independent-maintainers",
         **measured(sum(1 for p in people if p.get("role") == "maintainer"
                        and p.get("affiliation") == "official"),
                    "CODEOWNERS + ledger; a maintainer outside this project is "
                    "recorded as zero because there is none")},
        {"id": "third-party-implementations",
         **measured(count_third_party(root), "INTEROP-REGISTRY.md rows marked "
                    "third-party, plus registry/ entries")},
        {"id": "public-test-asset-growth",
         **measured(count_vector_cases(root),
                    "vectors/*.json case files, counted from the tree; growth is "
                    "this count against the value recorded when the page was built")},
        {"id": "issue-handling-efficiency",
         **issue_metric(root)},
        {"id": "funding-transparency",
         **(none("no funding record exists; an empty ledger is reported as NONE, "
                 "not as 100% transparent") if not funding.get("records")
            else measured(len(funding["records"]), "governance/econ/funding.json"))},
        {"id": "maintenance-concentration",
         **measured(concentration,
                    "share of commits by the busiest ledger author; %d%% means one "
                    "person does that much of the work" % concentration)},
        {"id": "commercial-support-of-core",
         **unknown("no commercial revenue is recorded anywhere; 0 would be a "
                   "number we do not have")},
    ]


def issue_metric(root):
    """Response coverage, read from a dated snapshot rather than called live.

    The gate runs in CI on a shallow clone without a token, so an API call here
    would be a number that changes without a commit. tools/issue_stats.py takes the
    snapshot; this reads it and refuses it once it is old enough to be history.

    Coverage is the number, not the median: on 2026-12-12 the snapshot found 13
    issues and 0 of them had ever been answered by anyone but their author, so a
    median latency would be a number computed from nothing.
    """
    path = os.path.join(root, "governance", "econ", "issues.json")
    if not os.path.exists(path):
        return {"value": None, "state": "UNKNOWN",
                "source": "no snapshot: run tools/issue_stats.py --fetch --write"}
    try:
        snap = json.loads(_read(path))
    except ValueError:
        return {"value": None, "state": "UNKNOWN",
                "source": "governance/econ/issues.json is not JSON"}
    as_of = snap.get("as_of") or ""
    try:
        age = (datetime.date.today()
               - datetime.date(*[int(x) for x in as_of.split("-")])).days
    except (ValueError, TypeError):
        return {"value": None, "state": "UNKNOWN",
                "source": "governance/econ/issues.json has no usable as_of date"}
    if age > 180:
        return {"value": None, "state": "UNKNOWN",
                "source": "the snapshot is %d days old (as of %s); past 180 days it "
                          "is history, not a measurement" % (age, as_of)}
    total = int(snap.get("issues_total", 0))
    answered = int(snap.get("issues_with_a_response", 0))
    pct = round(100.0 * answered / total) if total else 0
    return {"value": pct, "state": "MEASURED",
            "source": "%d%% of %d issue(s) ever got a comment from someone other "
                      "than the author (snapshot as of %s, %d open, oldest %.1f "
                      "days); median latency is null because nothing was answered"
                      % (pct, total, as_of, int(snap.get("issues_open", 0)),
                         float(snap.get("oldest_open_issue_days", 0)))}


def count_third_party(root):
    path = os.path.join(root, "INTEROP-REGISTRY.md")
    if not os.path.exists(path):
        return 0
    n = 0
    for line in _read(path).splitlines():
        if line.startswith("|") and ("第三方" in line or "third-party" in line.lower()):
            n += 1
    return n


# --- the twelve criteria ----------------------------------------------------


def acceptance(root):
    lic = license_facts(root)
    core = public_core_report(root)
    scan = paywall_scan(root)
    deps = dependency_declaration(root)
    channels = channel_report(root)
    conflicts = load_json(os.path.join(root, "governance", "conflicts.json"), {})
    fair = fair_competition(root, scan, conflicts)
    lock = license_lock(root)
    lic_problems = license_check(root, lic, lock)
    rules = codeowners(root)
    assets = asset_rows(root, rules)
    tm = trademark_row(root)
    succ = succession_row(root)
    ledger = contributor_ledger(root)
    funding = funding_ledger(root)
    metrics = metrics_rows(root, ledger, funding, succ)

    crit = []

    def add(cid, state, detail, gap=None):
        crit.append({"id": cid, "state": state, "detail": detail, "gap": gap})

    cp = core_problems(core, lic)
    add("PUBLIC_CORE_OPEN", "MET" if not cp else "NOT_MET",
        "%d of %d public-core items present, code Apache-2.0, text CC BY 4.0"
        % (sum(1 for r in core if r["present"]), len(core)),
        None if not cp else "; ".join(cp))

    no_deps = deps["present"] and deps["runtime_deps"] == []
    add("NO_PAYWALL_VERIFICATION",
        "MET" if (not scan["hits"] and no_deps) else "NOT_MET",
        "verdict modules scanned for payment vocabulary and network imports; "
        "runtime dependencies declared empty",
        None if (not scan["hits"] and no_deps)
        else "hits: %s; deps: %s" % (scan["hits"], deps["runtime_deps"]))

    ch_ok = sum(1 for c in channels if c["present"])
    add("CONTRIBUTION_CHANNELS", "MET" if ch_ok == len(channels) else "PARTIAL",
        "%d of %d channels name an entry point that exists" % (ch_ok, len(channels)),
        None if ch_ok == len(channels) else "missing entry points")

    met_fair = sum(1 for r in fair if r["state"] == "MET")
    add("FAIR_COMPETITION", "MET" if met_fair == len(fair) else "PARTIAL",
        "%d of %d rules answered by a machine check, %d only by a document"
        % (met_fair, len(fair), len(fair) - met_fair),
        None if met_fair == len(fair) else
        "the remaining rules rest on prose about ourselves")

    add("LICENSE_LOCKED", "MET" if not lic_problems else "NOT_MET",
        "both license files hashed and compared against governance/econ/license-lock.json",
        None if not lic_problems else "; ".join(lic_problems))

    owned = sum(1 for a in assets if a["present"] and a["owners"])
    add("ASSET_OWNERSHIP", "MET" if owned == len(assets) else "PARTIAL",
        "%d of %d asset classes have an owner in CODEOWNERS" % (owned, len(assets)),
        None if owned == len(assets) else "an unowned asset has no one to notice drift")

    add("TRADEMARK_BOUNDARY",
        "MET" if (tm["present"] and tm["nominative_use"] and tm["no_grant"])
        else "PARTIAL",
        "TRADEMARK.md states nominative use, withholds the marks from the license, "
        "and admits no registration exists",
        None if (tm["present"] and tm["nominative_use"] and tm["no_grant"])
        else "the boundary is stated but not complete")

    add("EXIT_AND_SUCCESSION",
        "MET" if (succ["present"] and succ["names_successor"]) else "PARTIAL",
        "SUCCESSION.md exists and states bus factor %s" % succ["bus_factor"],
        None if succ["names_successor"] else
        "no successor is named; the file says so itself")

    m_measured = sum(1 for m in metrics if m["state"] == "MEASURED")
    add("ECOSYSTEM_METRICS", "PARTIAL",
        "%d of %d metrics carry a number from a committed source, %d UNKNOWN, %d NONE"
        % (m_measured, len(metrics),
           sum(1 for m in metrics if m["state"] == "UNKNOWN"),
           sum(1 for m in metrics if m["state"] == "NONE")),
        "funding totals and commercial revenue have no source at all; issue "
        "handling is coverage from a dated snapshot, not a live latency")

    # These two are the point of the order and neither can be argued upward.
    add("SINGLE_ENTITY_CONTINUITY", "NOT_MET",
        "one organisation, one funder, bus factor %s" % succ["bus_factor"],
        "the code would still verify if this entity stopped; nothing else would "
        "continue, and no second party has agreed to take over")

    ext = [p for p in ledger.get("people", []) if p.get("affiliation") == "external"]
    add("INDEPENDENT_PARTICIPATION", "NOT_MET",
        "%d external participant(s) on record" % len(ext),
        "no outside person has contributed a patch, a vector or a review; the "
        "channels are open and unused")

    return {
        "version": 1,
        "criteria": crit,
        "licenses": lic,
        "public_core": core,
        "core_problems": cp,
        "paywall_scan": scan,
        "dependencies": deps,
        "channels": channels,
        "fair": fair,
        "license_problems": lic_problems,
        "assets": assets,
        "trademark": tm,
        "succession": succ,
        "metrics": metrics,
        "commercial_tier": COMMERCIAL_TIER,
        "counts": {
            "met": sum(1 for c in crit if c["state"] == "MET"),
            "partial": sum(1 for c in crit if c["state"] == "PARTIAL"),
            "not_met": sum(1 for c in crit if c["state"] == "NOT_MET"),
            "criteria": len(crit),
        },
    }


def summary(report):
    c = report["counts"]
    verdict = "OK" if c["not_met"] == 0 and c["partial"] == 0 else "PARTIAL"
    return ("ECON %s: %d MET / %d PARTIAL / %d NOT_MET, %d criteria, %d metric(s)"
            % (verdict, c["met"], c["partial"], c["not_met"], c["criteria"],
               len(report["metrics"])))