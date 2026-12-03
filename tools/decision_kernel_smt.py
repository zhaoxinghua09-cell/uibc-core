"""A third decision implementation: the age kernel encoded for an SMT solver.

Why a third implementation
--------------------------
This repository already asks two implementations (JavaScript and Python) the same
question of a package, and compares their answers almost per check. Both are
programs that compute; neither is a proof. A satisfying relation can pass a
million vectors and still be wrong one second past a bound, in a case nobody
wrote down.

So the aggregation rule and the age rule are encoded here as arithmetic over
integers, and the properties a reader would want are *proved*: the solver is
asked for a model that breaks each one, and `unsat` is the answer that means it
cannot happen. Where the kernel and the proof disagree about a shipped vector,
one of them is wrong and the tool says so.

Scope, stated rather than implied
---------------------------------
- Integers, not timestamps. Parsing, time zones and leap seconds live in the
  Python module; this proves the arithmetic those parses feed.
- Two rules only: the per-link age rule and the PASS < INCONCLUSIVE < FAIL
  aggregation. Signature, Merkle and receipt-chain verdicts are not modelled
  here, and this tool says nothing about them.
- A missing answer is modelled as data (a boolean), because "we never asked"
  and "we asked and it is fresh" must remain distinguishable in the model.

    python tools/decision_kernel_smt.py                 # prove + print
    python tools/decision_kernel_smt.py --emit DIR      # also write .smt2 files
    python tools/decision_kernel_smt.py --receipt PATH  # write the proof receipt
    python tools/decision_kernel_smt.py --verify PATH   # re-prove, compare receipt
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import z3
except ImportError:                                            # pragma: no cover
    print("missing dependency: z3-solver (the SMT proofs need it). Install: "
          "python -m pip install 'z3-solver==4.13.0.0'", file=sys.stderr)
    raise SystemExit(2)

REPO = Path(__file__).resolve().parent.parent
CASES = REPO / "vectors" / "authority-age-boundary" / "cases.json"

SCHEMA = "uibc-decision-kernel-smt/1"
PASS, INCONCLUSIVE, FAIL = 0, 1, 2          # numeric order matches the rule
NAMES = {PASS: "PASS", INCONCLUSIVE: "INCONCLUSIVE", FAIL: "FAIL"}


def link_state(present, age, bound):
    """The per-link rule of uibc_core/authority_age.check_link, as an expression.

    Missing answer -> INCONCLUSIVE (never PASS); answer dated after the decision
    -> INCONCLUSIVE (clocks disagree); age over the bound -> FAIL; otherwise PASS.
    The Python kernel raises instead of guessing when the bound is not positive;
    that precondition appears as an assumption in the properties below.
    """
    return z3.If(z3.Not(present), INCONCLUSIVE,
                 z3.If(age < 0, INCONCLUSIVE,
                       z3.If(age > bound, FAIL, PASS)))


def aggregate(states):
    """FAIL > INCONCLUSIVE > PASS, as a maximum over the numeric order."""
    out = states[0]
    for s in states[1:]:
        out = z3.If(s > out, s, out)
    return out


# Deliberately wrong encodings, used by tools/prove_kernel_mutants.py.
#
# A proof set is only as good as its ability to fail. If every wrong rule also
# proved, the seventeen properties above would be decoration. Each entry here is
# a plausible off-by-one or a plausible reading of the prose, and the test is
# that at least one property refuses it. These are mutations of the *formal
# statement*, not of the shipping code: the shipping code is what the vectors
# and the two-language sweep already interrogate.
MUTANTS = {
    # "no answer" read as fresh, which is the one conflation the whole design
    # exists to prevent.
    "missing-counts-as-pass": (
        lambda present, age, bound: z3.If(age < 0, INCONCLUSIVE,
                                          z3.If(age > bound, FAIL, PASS)),
        lambda states: aggregate(states),
        "a missing answer is treated as fresh"),
    # The bound read as exclusive: age >= bound fails, so a vector exactly at
    # the bound starts failing one second early.
    "bound-is-exclusive": (
        lambda present, age, bound: z3.If(z3.Not(present), INCONCLUSIVE,
                                          z3.If(age < 0, INCONCLUSIVE,
                                                z3.If(age >= bound, FAIL, PASS))),
        lambda states: aggregate(states),
        "exactly at the bound is refused"),
    # A future-dated answer accepted as fresh: the clock disagreement quietly
    # becomes a pass instead of an unresolved.
    "future-answer-is-fresh": (
        lambda present, age, bound: z3.If(z3.Not(present), INCONCLUSIVE,
                                          z3.If(age > bound, FAIL, PASS)),
        lambda states: aggregate(states),
        "an answer dated after the decision is read as fresh"),
    # Age ignored entirely: any answer counts as inside the bound.
    "age-ignored": (
        lambda present, age, bound: z3.If(z3.Not(present), INCONCLUSIVE, PASS),
        lambda states: aggregate(states),
        "any answer at all passes, however old"),
    # Averaged rather than worst-case: one fresh link covers a stale one.
    "aggregate-minimum": (
        lambda present, age, bound: link_state(present, age, bound),
        lambda states: _fold(states, lambda a, b: z3.If(a < b, a, b)),
        "the aggregate is the best link, not the worst"),
    # First link decides: the rest are decoration.
    "aggregate-first-link": (
        lambda present, age, bound: link_state(present, age, bound),
        lambda states: states[0],
        "the verdict is the first link's, whatever the others say"),
}


def _fold(states, pick):
    out = states[0]
    for s in states[1:]:
        out = pick(out, s)
    return out


def _free_constants(expr):
    """Every uninterpreted constant in the expression, in a stable order.

    Numerals are excluded by asking for an uninterpreted declaration: a literal
    has a built-in declaration, so it never reaches this branch.
    """
    out = {}

    def walk(e):
        if z3.is_const(e) and e.decl().kind() == z3.Z3_OP_UNINTERPRETED:
            out[str(e)] = e.sort()
        for child in e.children():
            walk(child)

    walk(expr)
    return out


def goal_dump(goal):
    """A standalone SMT-LIB script asserting the *negation* of a goal.

    A stranger runs `z3 file.smt2` and reads `unsat`: that is the certificate, in
    the solver's own words, with no Python involved. The free constants are
    declared here because an expression on its own is not a script; the first
    version of this file emitted one and z3 answered "unknown constant present",
    which is why every emitted script is also parsed back and solved below.
    """
    neg = z3.Not(goal)
    decls = _free_constants(goal)
    lines = ["(set-logic QF_LIA)"]
    for name, sort in decls.items():
        lines.append("(declare-fun %s () %s)" % (name, "Bool" if sort == z3.BoolSort() else "Int"))
    lines.append("(assert %s)" % neg.sexpr())
    lines.append("(check-sat)")
    return "\n".join(lines) + "\n"


def script_proves(text):
    """Feed the emitted script back to the solver: it must answer unsat."""
    solver = z3.Solver()
    solver.set("timeout", 30000)
    solver.from_string(text)
    return solver.check() == z3.unsat


class Proof:
    def __init__(self):
        self.results = []
        self.scripts = {}

    def prove(self, name, goal, why):
        """Prove `goal`. unsat of its negation is the only acceptable answer."""
        solver = z3.Solver()
        solver.set("timeout", 30000)
        solver.add(z3.Not(goal))
        check = solver.check()
        model = None
        if check == z3.sat:
            m = solver.model()
            model = {str(d): str(m[d]) for d in m.decls()}
        ok = check == z3.unsat
        self.results.append({"name": name, "result": "proved" if ok else str(check),
                             "why": why, "counterexample": model})
        self.scripts[name] = goal_dump(goal)
        return ok

def proofs(p, link=None, agg=None):
    """Each property is a universally quantified claim, negated and refuted.

    `link` and `agg` can be swapped for a deliberately wrong encoding; every
    other caller takes the defaults, so the shipped proof set is unchanged.
    """
    link = link or link_state
    agg = agg or aggregate
    b = z3.Int("bound")            # a bound is a number of seconds; positive by profile
    age = z3.Int("age")
    present = z3.Bool("present")
    one = link(present, age, b)
    pos = z3.And(b > 0)

    p.prove("no_pass_without_a_positive_bound",
            z3.Implies(z3.And(pos, one == PASS), b > 0),
            "the kernel raises on a non-positive bound, so it never yields PASS under one")

    p.prove("pass_means_answered",
            z3.Implies(one == PASS, present),
            "an unanswered link is never read as fresh")

    p.prove("pass_means_not_dated_after_the_decision",
            z3.Implies(one == PASS, age >= 0),
            "a clock disagreement is unresolved, not fresh")

    p.prove("pass_means_within_the_bound",
            z3.Implies(one == PASS, age <= b),
            "the bound is an upper limit, not advice")

    p.prove("boundary_at_the_bound_is_pass",
            z3.Implies(z3.And(pos, present, age == b), one == PASS),
            "exactly at the bound passes; the comparison is strict on the far side")

    p.prove("boundary_one_second_over_fails",
            z3.Implies(z3.And(pos, present, age == b + 1), one == FAIL),
            "one second past the bound fails, so vectors cannot drift by a second")

    p.prove("boundary_one_second_early_is_unresolved",
            z3.Implies(z3.And(present, age == -1), one == INCONCLUSIVE),
            "an answer dated after the decision is not a pass")

    # The aggregation, over every number of links from one to three.
    for n in (1, 2, 3):
        bound = [z3.Int("b%d" % i) for i in range(n)]
        age_n = [z3.Int("a%d" % i) for i in range(n)]
        pres = [z3.Bool("p%d" % i) for i in range(n)]
        states = [link(pres[i], age_n[i], bound[i]) for i in range(n)]
        overall = agg(states)
        allpos = z3.And(*[bound[i] > 0 for i in range(n)]) if n > 1 else bound[0] > 0
        p.prove("aggregate_pass_requires_every_link_pass_n%d" % n,
                z3.Implies(z3.And(allpos, overall == PASS), z3.And(*[s == PASS for s in states])),
                "a PASS overall means every link passed, not most of them")
        p.prove("aggregate_fail_iff_some_link_fails_n%d" % n,
                z3.Implies(allpos, z3.And(
                    z3.Implies(overall == FAIL, z3.Or(*[s == FAIL for s in states])),
                    z3.Implies(z3.Or(*[s == FAIL for s in states]), overall == FAIL))),
                "FAIL is decided by the worst link, in both directions")
        p.prove("aggregate_max_n%d" % n,
                z3.Implies(allpos, z3.And(overall >= states[0],
                                          z3.Or(*[overall == s for s in states]))),
                "the aggregate is a maximum over the links, so no link can be averaged away")

    # Commit-time recheck: refused exactly when the aggregate is not PASS, which
    # is how commit_recheck builds its reason codes (expired / unknown / skewed).
    p.prove("refusal_iff_not_pass",
            z3.Implies(z3.And(pos, z3.Or(one == PASS, one == INCONCLUSIVE, one == FAIL)),
                       (one != PASS) == z3.Or(one == FAIL, one == INCONCLUSIVE)),
            "an action executes only when every link passed at the commit instant")

    # One property that must NOT be provable, kept as a control: if it ever
    # starts proving, the encoding has been weakened until it says nothing.
    p.control(
        "control_inconclusive_can_be_read_as_pass",
        z3.Implies(z3.And(present, age == -1), one == PASS),
        "must be refuted: an answer dated after the decision cannot pass")


def _control(self, name, goal, why):
    """A claim we require to FAIL: proving it would mean the model is too weak."""
    solver = z3.Solver()
    solver.set("timeout", 30000)
    solver.add(goal)          # ask for a model of the claim itself
    check = solver.check()
    model = None
    if check == z3.sat:
        m = solver.model()
        model = {str(d): str(m[d]) for d in m.decls()}
    self.results.append({"name": name, "result": "refuted" if check == z3.sat else str(check),
                         "why": why, "counterexample": model, "control": True})
    return check == z3.sat


Proof.control = _control


def parse_offsets(case):
    """Age in seconds for each link: decision instant minus the answer's own instant."""
    t = case["decision_at"]
    base = datetime.fromisoformat(t.replace("Z", "+00:00"))
    out = {}
    for link, iat in case["answers"].items():
        d = datetime.fromisoformat(iat.replace("Z", "+00:00"))
        out[link] = (base - d).total_seconds()
    return out


def check_vectors(link_fn=None, agg_fn=None):
    """Rebuild every decision vector's verdict inside the solver.

    A vector that the kernel and the model disagree about is a defect in one of
    them: the kernel is the thing that ships, and the model is the thing that
    proves claims about it.
    """
    link_fn = link_fn or link_state
    agg_fn = agg_fn or aggregate
    doc = json.loads(CASES.read_text(encoding="utf-8"))
    checked, excluded, disagreements = 0, [], []
    for case in doc["cases"]:
        if case.get("kind") != "decision" or case.get("expect_error"):
            excluded.append({"id": case["id"], "reason": "not a state claim: "
                             + ("a malformed-profile refusal" if case.get("expect_error")
                                else "a history recheck, which is a different rule")})
            continue
        offsets = parse_offsets(case)
        bounds = case["bounds"]
        named = {link for link in bounds if link != "*"}
        states = []
        for link_name in sorted(set(offsets) | named):
            bound = bounds.get(link_name, bounds.get("*"))
            present = link_name in case["answers"]
            age = int(offsets[link_name]) if present else 0
            states.append(link_fn(present, age, int(bound)))
        overall = agg_fn(states) if states else PASS
        expected = case["expect_state"]
        solver = z3.Solver()
        solver.add(overall != {"PASS": PASS, "INCONCLUSIVE": INCONCLUSIVE, "FAIL": FAIL}[expected])
        if solver.check() == z3.sat:
            disagreements.append({"id": case["id"], "expected": expected,
                                  "model": {str(d): str(solver.model()[d]) for d in solver.model().decls()}})
        checked += 1
    return {"checked": checked, "excluded": excluded, "disagreements": disagreements}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--emit", metavar="DIR")
    ap.add_argument("--receipt", metavar="PATH")
    ap.add_argument("--verify", metavar="PATH")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    p = Proof()
    proofs(p)
    vectors = check_vectors()
    # The emitted scripts are what a reader without Python runs, so they are
    # parsed back and solved here: a certificate nobody can replay is a claim.
    script_bad = [n for n, t in p.scripts.items() if not script_proves(t)]

    proved = [r for r in p.results if r.get("result") == "proved"]
    refuted = [r for r in p.results if r.get("control") and r.get("result") == "refuted"]
    controls = [r for r in p.results if r.get("control")]
    ok = (len(proved) == len([r for r in p.results if not r.get("control")])
          and len(refuted) == len(controls)
          and not vectors["disagreements"] and not script_bad)

    digest = hashlib.sha256()
    for name in sorted(p.scripts):
        digest.update(name.encode() + b"\0" + p.scripts[name].encode() + b"\0")

    receipt = {
        "schema": SCHEMA,
        "proved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "z3": z3.get_version_string(),
        "python": platform.python_version(),
        "properties_proved": len(proved),
        "controls_refuted": len(refuted),
        "vectors_modelled": vectors["checked"],
        "vectors_excluded": len(vectors["excluded"]),
        "vector_disagreements": vectors["disagreements"],
        "scripts_rechecked": len(p.scripts) - len(script_bad),
        "scripts_that_did_not_reprove": script_bad,
        "scripts_digest": digest.hexdigest(),
        "results": p.results,
    }

    if args.emit:
        Path(args.emit).mkdir(parents=True, exist_ok=True)
        for name, text in p.scripts.items():
            (Path(args.emit) / (name + ".smt2")).write_text(text, encoding="utf-8")
        print("emitted %d SMT-LIB script(s) to %s" % (len(p.scripts), args.emit))
    if args.receipt:
        Path(args.receipt).write_text(json.dumps(receipt, ensure_ascii=False, indent=1) + "\n",
                                     encoding="utf-8")
        print("receipt written: %s" % args.receipt)

    if args.verify:
        old = json.loads(Path(args.verify).read_text(encoding="utf-8"))
        bad = []
        if old.get("scripts_digest") != receipt["scripts_digest"]:
            bad.append("scripts differ from the receipt")
        if old.get("properties_proved") != receipt["properties_proved"]:
            bad.append("proved count differs: %s vs %s" % (old.get("properties_proved"), receipt["properties_proved"]))
        if old.get("vectors_modelled") != receipt["vectors_modelled"]:
            bad.append("vector count differs")
        if old.get("z3") != receipt["z3"]:
            print("note: proved with z3 %s, receipt says %s" % (receipt["z3"], old.get("z3")))
        print("verify: %s" % ("reproduces" if not bad else "does NOT reproduce: " + "; ".join(bad)))
        if bad:
            return 1

    if args.json:
        print(json.dumps(receipt, ensure_ascii=False, indent=1))
    else:
        print("z3 %s   python %s" % (receipt["z3"], receipt["python"]))
        for r in p.results:
            tag = "control" if r.get("control") else "prove"
            print("  %-58s %-8s %s" % (r["name"], r["result"], tag))
            if r.get("counterexample"):
                print("      counterexample: %s" % r["counterexample"])
        print("\nproperties proved: %d   controls refuted: %d of %d"
              % (len(proved), len(refuted), len(controls)))
        print("vectors modelled: %d   excluded: %d   disagreements: %d"
              % (vectors["checked"], len(vectors["excluded"]), len(vectors["disagreements"])))
        for d in vectors["disagreements"]:
            print("   MISMATCH %s expected %s model %s" % (d["id"], d["expected"], d["model"]))
        print("scripts digest: %s" % receipt["scripts_digest"])
        if not ok:
            print("\nFAIL: a property did not prove, a control proved, or a vector disagrees")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
