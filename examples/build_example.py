"""Build the committed sample package in examples/sample-package/.

Deterministic identity, deliberately INSECURE demo key: the seed is the
byte sequence 00 01 02 ... 1f, published here on purpose so anyone can
rebuild, re-seal, and re-verify the exact sample and get the same
public key. Never use a published seed for anything real.

Deterministic *bytes* too. `created_at` comes from the clock unless
`SOURCE_DATE_EPOCH` says otherwise, so a rebuild used to land a new timestamp
and the tree stopped matching the one in the repository - the example then read
as "this project's own sample does not reproduce". `_pin_clock()` pins the
sample's own story date by default, which is the reproducible-builds convention;
`--epoch` or an existing `SOURCE_DATE_EPOCH` overrides it.

Run from the repository root:

    python examples/build_example.py              # rebuild the committed sample
    python examples/build_example.py --out D:/t   # build somewhere else
"""

import argparse
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

DEMO_SEED = bytes(range(32))  # DEMO ONLY - published, worthless, by design
HERE = os.path.dirname(os.path.abspath(__file__))

# 2026-11-10T08:15:39Z, the date the sample's story happens. Fixed so a rebuild
# produces the same bytes as the copy in the repository.
SAMPLE_EPOCH = "1794298539"


def _pin_clock(epoch=None):
    """Pin both nondeterministic knobs the CLI knows about, and say which clock.

    `SOURCE_DATE_EPOCH` fixes `created_at`; `UIBC_REPRO_SEED` fixes the uuids,
    which are otherwise uuid4. Together they make two runs produce one tree.
    """
    value = epoch or os.environ.get("SOURCE_DATE_EPOCH") or SAMPLE_EPOCH
    os.environ["SOURCE_DATE_EPOCH"] = value
    os.environ.setdefault("UIBC_REPRO_SEED", "examples/sample-package")
    return int(value)


def _a(**kw):
    return type("A", (), kw)()


def build(parent=HERE):
    """Build `sample-package/` under `parent`, with the key material beside it."""
    import uibc_core.cli as ucli
    from uibc_core.signing import ed_public_key
    from uibc_core.verify import verify

    pkg = os.path.join(parent, "sample-package")
    key = os.path.join(parent, "sample-owner.key")
    pub = os.path.join(parent, "sample-owner.pub")
    os.makedirs(parent, exist_ok=True)

    if os.path.isdir(pkg):
        shutil.rmtree(pkg)
    for p in (key, pub):
        if os.path.exists(p):
            os.remove(p)
    with open(key, "w", encoding="ascii", newline="\n") as f:
        f.write("ed25519:" + DEMO_SEED.hex())
    with open(pub, "w", encoding="ascii", newline="\n") as f:
        f.write(ed_public_key(DEMO_SEED).hex())

    ucli.cmd_init(_a(path=pkg))
    ucli.cmd_register(_a(path=pkg, agent_id="sample-support-agent",
                         owner="sample-owner", agent_type="software-agent",
                         version="1.0.0"))
    ucli.cmd_event(_a(path=pkg, type="ACTIVATE", actor="sample-owner"))
    log = os.path.join(parent, "_log.txt")
    with open(log, "w", encoding="utf-8", newline="\n") as f:
        f.write("2026-11-10T08:00:00Z ACTION triage ticket #1042: "
                "classified as billing, routed to queue B\n")
        f.write("2026-11-10T08:04:00Z ACTION reply drafted; "
                "human approval recorded before send\n")
    ucli.cmd_evidence(_a(path=pkg, type="ACTION", file=log,
                         media_type="text/plain",
                         note="sample action log (fictional)"))
    note = os.path.join(parent, "_eval.txt")
    with open(note, "w", encoding="utf-8", newline="\n") as f:
        f.write("Sample evaluation note (fictional): 20 sampled replies, "
                "20 matched the approved template; 0 sent without approval.\n")
    ucli.cmd_evidence(_a(path=pkg, type="EVALUATION", file=note,
                         media_type="text/plain",
                         note="sample evaluation (fictional)"))
    os.remove(log)
    os.remove(note)
    ucli.cmd_submit(_a(path=pkg, key=key))

    return pkg, verify(pkg)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build examples/sample-package/.")
    ap.add_argument("--out", default=HERE,
                    help="directory to build under (default: examples/)")
    ap.add_argument("--epoch", default=None,
                    help="unix timestamp for created_at (default: the sample's "
                         "own story date, so a rebuild matches the repository)")
    args = ap.parse_args(argv)

    epoch = _pin_clock(args.epoch)
    pkg, r = build(os.path.abspath(args.out))
    print(f"sample package built at {pkg} (SOURCE_DATE_EPOCH={epoch})")
    print(f"stranger verification (no key): {r['result']} "
          f"(assurance: {r['assurance']})")
    assert r["result"] == "PASS", "sample package must verify PASS publicly"
    return 0


if __name__ == "__main__":
    sys.exit(main())