#!/usr/bin/env python3
"""Read the whole suite somewhere other than the machine that wrote it, one module at a time.

Round 95. Round 94 ran a single module on the second machine (DESKTOP-IGJBTUB, Windows,
Python 3.12.10) and that single module was enough to expose a false abstention: a linked
worktree's `.git` is a file, so `os.path.isdir(ROOT/".git")` read a full clone as a source
archive and skipped the ancestry check. One module found it. 508 others had never been read
anywhere but the Linux box.

The obvious way to fix that is `pytest tests`. It was tried on this repository for four
rounds and never finished: the process is one process, so when it is killed at 70% it
reports nothing at all - not which module was slow, not which one hung, not which one was
about to fail. This tool runs one module per process for two reasons that are the same
reason:

  - a kill costs the last module, not the run; the JSON is rewritten after every module,
    so an interrupted reading is still a reading;
  - a slow or hanging module is named by its own row instead of being inferred from where
    the output stopped.

The counts are parsed from pytest's own summary line, not from the exit code: exit code 1
means "some test failed", and so does 2, and neither says how many passed. A module that
times out is recorded as `timed_out`, which is neither green nor red - the same distinction
`tools/ci_step_audit.py` draws, for the same reason.

What this tool does NOT claim: that a module passing here matches CI. Different Python,
different filesystem, different clock. It claims only that the suite was executed, in
full, on this machine, on this commit, and that every module produced a row.

Usage:
  python tools/second_machine_suite.py --out /tmp/second-machine.json \\
      [--tests tests] [--timeout 600] [--limit N] [--resume] [--retry-bucket timed_out]
      [--markdown PATH]
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

SCHEMA = "uibc-second-machine-suite/1"

_COUNT = re.compile(r"(\d+) (passed|failed|skipped|error|errors|xfailed|xpassed|deselected)")
_MISSING = re.compile(r"No module named ['\"]([A-Za-z0-9_.]+)['\"]")
# A missing *command* is the same kind of gap as a missing module: round 95 found four
# `test_ci_step_body` failures on a Windows box whose only problem was that there is no
# `bash` there. The two spellings below are how that surfaces.
_NO_BINARY = re.compile(r"FileNotFoundError: \[WinError 2\]|No such file or directory")


def counts_from_summary(text):
    """Read the counts out of pytest's last summary line.

    Deliberately tolerant: any of the five words may be absent, and the line may be the
    "no tests ran" variant. Absent means zero, which is a claim the summary line makes by
    leaving the word out - it is not a guess.
    """
    out = {"passed": 0, "failed": 0, "skipped": 0, "errors": 0, "xfailed": 0, "xpassed": 0}
    for number, word in _COUNT.findall(text):
        word = "errors" if word == "error" else word
        out[word] = out.get(word, 0) + int(number)
    return out


def failure_lines(text, cap=6):
    """The `FAILED ...` / `ERROR ...` lines, which name what broke.

    Tracebacks are long and are not carried: a reading that lists six names is re-checkable
    in one command, a reading that carries six tracebacks is not read at all.
    """
    lines = [ln.strip() for ln in text.splitlines()
             if ln.startswith("FAILED ") or ln.startswith("ERROR ")]
    return lines[:cap]


def missing_modules(text):
    """The imports that were absent, top-level names only.

    A module that fails solely because a dependency is not installed on *this* machine is
    `env_gap`, not `red`: it is the same distinction `tools/ci_step_audit.py` draws as
    `red_local`, and for the same reason - calling it red would report a defect that lives
    in the interpreter, not in the repository.
    """
    found = sorted({name.split(".")[0] for name in _MISSING.findall(text)})
    return found


def missing_binaries(text):
    """True when the output carries an operating system saying a command is absent."""
    return bool(_NO_BINARY.search(text))


def bucket_for(text, counts, timed_out, gaps, gap_binary=False):
    """One word per module, and the words are not interchangeable.

    green     nothing failed and nothing timed out
    env_gap   every failure carries an import that this interpreter lacks
    red       something failed and no missing import explains it
    timed_out the budget ended first, which says nothing about the tests

    The test for `env_gap` is counting, not guessing: the number of import errors in the
    output must be at least the number of failed tests. One missing module and one unrelated
    failure gives `red`, which is the direction an abstention should err in.
    """
    if timed_out:
        return "timed_out"
    if not counts["failed"] and not counts["errors"]:
        return "green"
    if not gaps and not gap_binary:
        return "red"
    explained = text.count("ModuleNotFoundError") + text.count("ImportError")
    if gap_binary:
        explained += text.count("FileNotFoundError") + text.count("No such file or directory")
    return "env_gap" if explained >= counts["failed"] + counts["errors"] else "red"


def _kill_tree(pid, whole_group=True):
    """Kill the module's process AND whatever it started.

    Round 96 lost two rows to this: a `--only` run was killed by a shell timeout, the
    pytest parent died, and four grandchildren it had spawned kept running - later runs
    then contended with them. A reading you cannot trust the machine to finish is not a
    reading, so a timed-out module now takes its whole process group with it.
    """
    try:
        if os.name == "posix":
            import signal
            if whole_group:
                os.killpg(os.getpgid(pid), signal.SIGKILL)
            else:
                os.kill(pid, signal.SIGKILL)
        else:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                           capture_output=True)
    except (OSError, ProcessLookupError):
        pass


def one_module(python, path, timeout):
    started = time.time()
    kwargs = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True}
    if os.name == "posix":
        kwargs["start_new_session"] = True
    proc = subprocess.Popen([python, "-m", "pytest", path, "-q", "--tb=line",
                             "-p", "no:cacheprovider"], **kwargs)
    try:
        text, _err = proc.communicate(timeout=timeout)
        text = text or ""
        timed_out = False
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        _kill_tree(proc.pid)
        try:
            text, _err = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            text = ""
        text = text or ""
        timed_out, rc = True, None
    row = {
        "module": os.path.basename(path),
        "seconds": round(time.time() - started, 1),
        "returncode": rc,
        "timed_out": timed_out,
    }
    row.update(counts_from_summary(text))
    gaps = missing_modules(text)
    if gaps:
        row["missing_modules"] = gaps
    gap_binary = missing_binaries(text)
    if gap_binary:
        row["missing_binary"] = True
    row["bucket"] = bucket_for(text, row, timed_out, gaps, gap_binary)
    if row["bucket"] in ("red", "env_gap", "timed_out") or (rc not in (0, None) and
                                                            not (row["passed"] or row["skipped"])):
        row["names"] = failure_lines(text)
        row["tail"] = text.strip().splitlines()[-1][:200] if text.strip() else ""
    return row


def collect(tests_dir):
    names = sorted(n for n in os.listdir(tests_dir) if n.startswith("test_") and n.endswith(".py"))
    return [os.path.join(tests_dir, n) for n in names]


def summarise(rows):
    def total(key):
        return sum(r.get(key, 0) for r in rows)
    failing = [r["module"] for r in rows if r.get("bucket") == "red"]
    gaps = [r["module"] for r in rows if r.get("bucket") == "env_gap"]
    green = [r["module"] for r in rows if r.get("bucket") == "green"]
    timing = [r for r in rows if r.get("timed_out")]
    return {
        "modules": len(rows),
        "passed": total("passed"),
        "failed": total("failed"),
        "skipped": total("skipped"),
        "errors": total("errors"),
        "xfailed": total("xfailed"),
        "timed_out": len(timing),
        "buckets": {"green": len(green), "red": len(failing), "env_gap": len(gaps),
                    "timed_out": len(timing)},
        "failing_modules": failing,
        "env_gap_modules": gaps,
        "missing_modules": sorted({m for r in rows for m in r.get("missing_modules", [])}),
        "missing_binary_modules": [r["module"] for r in rows if r.get("missing_binary")],
        "timed_out_modules": [r["module"] for r in timing],
        "seconds": round(sum(r.get("seconds", 0) for r in rows), 1),
        "slowest": [{"module": r["module"], "seconds": r["seconds"]}
                    for r in sorted(rows, key=lambda r: -r.get("seconds", 0))[:5]],
    }


def write_json(path, payload):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def write_markdown(path, reading, where, total=None):
    lines = ["# The whole suite, read on a second machine", "",
             "Generated by `tools/second_machine_suite.py`. One process per module; the counts",
             "come from pytest's summary line, not from the exit code.", "",
             "| | |", "|---|---|",
             "| machine | %s |" % where,
             "| modules | %d |" % reading["modules"],
             "| modules not attempted | %d |" % (total - reading["modules"] if total else 0),
             "| passed / failed / skipped / errors | %d / %d / %d / %d |"
             % (reading["passed"], reading["failed"], reading["skipped"], reading["errors"]),
             "| green / red / env_gap / timed out | %d / %d / %d / %d |"
             % (reading["buckets"]["green"], reading["buckets"]["red"],
                reading["buckets"]["env_gap"], reading["buckets"]["timed_out"]),
             "| wall clock | %.1f s |" % reading["seconds"], ""]
    if reading["failing_modules"]:
        lines += ["## Modules with a failure", ""]
        for name in reading["failing_modules"]:
            lines.append("- `%s`" % name)
        lines.append("")
    if reading["env_gap_modules"]:
        lines += ["## Modules that only needed a dependency this machine lacks", "",
                  "Absent: " + ", ".join("`%s`" % m for m in reading["missing_modules"]) or "", ""]
        for name in reading["env_gap_modules"]:
            lines.append("- `%s`" % name)
        lines.append("")
        lines.append("These are not counted as red: the repository did not fail, the interpreter")
        lines.append("was incomplete. Installing the extra and re-running is the check.")
        lines.append("")
    if reading["timed_out_modules"]:
        lines += ["## Modules that did not finish", ""]
        for name in reading["timed_out_modules"]:
            lines.append("- `%s`" % name)
        lines.append("")
    lines += ["## Slowest modules", "", "| module | seconds |", "|---|---|"]
    for row in reading["slowest"]:
        lines.append("| `%s` | %.1f |" % (row["module"], row["seconds"]))
    lines += ["", "A module marked timed out is neither green nor red: the budget ended before",
              "the tests did. A module missing from this table was never run, which is also",
              "neither.", ""]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tests", default="tests")
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=600,
                    help="seconds per module; expiry is recorded, not counted as a failure")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--markdown", default="")
    ap.add_argument("--report-only", action="store_true",
                    help="write the reading and the markdown from what is already there")
    ap.add_argument("--only", default="", help="substring filter on module names")
    ap.add_argument("--retry-bucket", default="",
                    help="re-run modules whose last reading landed in this bucket "
                         "(comma separated, e.g. timed_out,env_gap)")
    ap.add_argument("--force", action="store_true", help="re-run modules already in the file")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--where", default="")
    args = ap.parse_args(argv)

    paths = collect(args.tests)
    if args.only:
        paths = [p for p in paths if args.only in p]
    suite_size = len(paths)
    rows = []
    if (args.resume or args.report_only) and os.path.exists(args.out):
        with open(args.out, encoding="utf-8") as fh:
            rows = json.load(fh).get("rows", [])

    # Round 96: `--limit` has to count the modules this run actually starts, not the head of
    # the list it was handed. `--resume --limit 80` used to truncate to the first 80 and then
    # skip all 80 as already read - so the second segment of a 509-module sweep ran nothing
    # and printed nothing, which looks exactly like a finished run.
    retry = {b.strip() for b in args.retry_bucket.split(",") if b.strip()}
    todo = []
    for path in paths:
        name = os.path.basename(path)
        last = [r for r in rows if r["module"] == name]
        if last and last[0].get("bucket") in retry:
            rows = [r for r in rows if r["module"] != name]
            todo.append(path)
            continue
        if not last and retry and not args.force:
            # Round 96, second shape of the same misreading: a retry run is a retry, not a
            # sweep. Asking to re-run `timed_out` in a 160-module file with 353 unread
            # modules queued all 353 of them behind the three, and the first one alone
            # took four minutes. `--retry-bucket` therefore does not start unread modules.
            continue
        if last and not args.force:
            continue
        if last and args.force:
            rows = [r for r in rows if r["module"] != name]
        todo.append(path)
    if args.limit:
        todo = todo[:args.limit]

    for index, path in enumerate([] if args.report_only else todo, 1):
        name = os.path.basename(path)
        row = one_module(args.python, path, args.timeout)
        rows.append(row)
        print("%3d/%d %-52s %5.1fs p%d f%d s%d%s"
              % (index, len(todo), name[:52], row["seconds"], row["passed"], row["failed"],
                 row["skipped"], " TIMEOUT" if row["timed_out"] else ""), flush=True)
        write_json(args.out, {"schema": SCHEMA, "where": args.where, "rows": rows,
                              "reading": summarise(rows)})

    reading = summarise(rows)
    if not args.report_only:
        write_json(args.out, {"schema": SCHEMA, "where": args.where, "rows": rows,
                              "reading": reading})
    if args.markdown:
        write_markdown(args.markdown, reading, args.where or "unstated", total=suite_size)
    print("---")
    print("modules=%d passed=%d failed=%d skipped=%d errors=%d timed_out=%d in %.1fs"
          % (reading["modules"], reading["passed"], reading["failed"], reading["skipped"],
             reading["errors"], reading["timed_out"], reading["seconds"]))
    if reading["failing_modules"]:
        print("failing: " + ", ".join(reading["failing_modules"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
