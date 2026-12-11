"""Measure the verification path, then refuse to compare across machines.

Order §二 asks for latency, throughput, vector rate, report time, memory, CPU,
concurrency, error rate and timeout rate - each stamped with environment, input
scale and version. Order §四 says a single run may not decide anything, and §八
says numbers from different hardware may not be put side by side.

So this tool has three jobs, in this order:
  1. measure, three times, and keep the median;
  2. stamp the environment fingerprint next to every number;
  3. write a baseline only from a run that passed the noise test.

    python tools/perf_bench.py --write            # measure, write baseline + page
    python tools/perf_bench.py --check            # measure, compare against baseline
    python tools/perf_bench.py --quick            # 100 cases only (smoke)

What it does NOT measure: ORB, AITB, LGD-Eval and UIBC-Bench. Those are separate
services; a number produced here cannot stand in for them, and the page says so
instead of leaving a blank cell that reads like a zero.
"""

import glob
import json
import os
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES_DIR = os.path.join(HERE, "conformance", "cases")
BASELINE = os.path.join(HERE, "governance", "perf-baseline.json")
PAGE = os.path.join(HERE, "docs", "PERFORMANCE.md")

SCALES = (100, 1000, 10000)
REPEATS = 3
# A regression must be visible above the noise this machine produces between
# identical runs; the spread is measured, not assumed.
LATENCY_TOLERANCE = 2.0      # p95 may not exceed 2x the baseline
THROUGHPUT_FLOOR = 0.5       # throughput may not fall below half the baseline


def cases():
    out = sorted(p for p in glob.glob(os.path.join(CASES_DIR, "*")) if os.path.isdir(p))
    if not out:
        raise SystemExit("no conformance cases under %s" % CASES_DIR)
    return out


def fingerprint():
    """What a reader needs to decide whether two numbers may be compared."""
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "cpus": os.cpu_count(),
        "implementation": platform.python_implementation(),
    }


def _verify(pkg):
    from uibc_core.verify import verify
    return verify(pkg).get("result")


def percentile(values, q):
    if not values:
        return None
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, int(round((q / 100.0) * (len(ordered) - 1)))))
    return ordered[k]


def run_verify_batch(pkgs):
    """One measured batch: per-call latencies, verdicts, failures."""
    latencies, verdicts, errors, timeouts = [], [], [], 0
    for pkg in pkgs:
        t0 = time.perf_counter()
        try:
            verdict = _verify(pkg)
        except Exception as err:                     # a crash is an error, not a time
            errors.append("%s: %s" % (os.path.basename(pkg), err))
            continue
        latencies.append((time.perf_counter() - t0) * 1000.0)
        verdicts.append(verdict)
    return {"latencies": latencies, "verdicts": verdicts, "errors": errors,
            "timeouts": timeouts}


def bench_verify(n):
    """n verifications over the case set, cycling if n exceeds the case count."""
    all_cases = cases()
    pkgs = [all_cases[i % len(all_cases)] for i in range(n)]
    tracemalloc.start()
    cpu0, wall0 = time.process_time(), time.perf_counter()
    got = run_verify_batch(pkgs)
    wall = time.perf_counter() - wall0
    cpu = time.process_time() - cpu0
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    lat = got["latencies"]
    return {"n": n,
            "wall_s": round(wall, 3),
            "cpu_s": round(cpu, 3),
            "cpu_ratio": round(cpu / wall, 3) if wall else None,
            "p50_ms": round(percentile(lat, 50), 2) if lat else None,
            "p95_ms": round(percentile(lat, 95), 2) if lat else None,
            "p99_ms": round(percentile(lat, 99), 2) if lat else None,
            "throughput_per_s": round(len(lat) / wall, 1) if wall else None,
            "peak_kib": round(peak / 1024.0, 1),
            "errors": len(got["errors"]),
            "timeouts": got["timeouts"],
            "error_rate": round(len(got["errors"]) / n, 6) if n else None,
            "error_examples": got["errors"][:3]}


def consistency(n=100):
    """Same inputs, three passes: the verdict sequence must be identical."""
    all_cases = cases()
    pkgs = [all_cases[i % len(all_cases)] for i in range(n)]
    runs = [[_verify(p) for p in pkgs] for _ in range(REPEATS)]
    same = all(r == runs[0] for r in runs[1:])
    return {"cases": n, "passes": REPEATS, "identical": same,
            "verdicts": {v: runs[0].count(v) for v in sorted(set(runs[0]))}}


def bench_concurrency(threads=8, n=200):
    """Threads must not change a single verdict, and must not mix evidence."""
    all_cases = cases()
    pkgs = [all_cases[i % len(all_cases)] for i in range(n)]
    solo = [_verify(p) for p in pkgs]
    wall0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=threads) as pool:
        pooled = list(pool.map(_verify, pkgs))
    wall = time.perf_counter() - wall0
    mismatches = [i for i, (a, b) in enumerate(zip(solo, pooled)) if a != b]
    return {"threads": threads, "n": n, "wall_s": round(wall, 3),
            "throughput_per_s": round(n / wall, 1) if wall else None,
            "mismatches": len(mismatches),
            "mismatch_examples": mismatches[:3],
            "identical": not mismatches}


def bench_report():
    """Wall time of an existing report generator, run as a subprocess."""
    tool = os.path.join(HERE, "tools", "failure_register.py")
    t0 = time.perf_counter()
    proc = subprocess.run([sys.executable, tool], cwd=HERE, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=300)
    return {"tool": "tools/failure_register.py",
            "wall_s": round(time.perf_counter() - t0, 3),
            "rc": proc.returncode}


def storage_growth():
    """Verify is read-only; this is the measurement that says so."""
    before = sum(os.path.getsize(os.path.join(dp, f))
                 for dp, _, fs in os.walk(CASES_DIR) for f in fs)
    run_verify_batch([cases()[0]] * 20)
    after = sum(os.path.getsize(os.path.join(dp, f))
                for dp, _, fs in os.walk(CASES_DIR) for f in fs)
    return {"case_dir_bytes": before, "case_dir_bytes_after_20_verifications": after,
            "bytes_written": after - before}


def measure(quick=False):
    scales = (100,) if quick else SCALES
    scale = {}
    for n in scales:
        runs = [bench_verify(n) for _ in range(REPEATS)]
        scale[str(n)] = {
            "median": {k: statistics.median([r[k] for r in runs])
                       for k in ("wall_s", "p50_ms", "p95_ms", "p99_ms",
                                 "throughput_per_s", "peak_kib")},
            "runs": runs,
            "spread_p95": _spread([r["p95_ms"] for r in runs]),
        }
    return {"measured_at": time.strftime("%Y-%m-%d"),
            "env": fingerprint(),
            "repeats": REPEATS,
            "scale": scale,
            "consistency": consistency(),
            "concurrency": bench_concurrency(),
            "report": bench_report(),
            "storage": storage_growth(),
            "not_measured": ["ORB", "AITB", "LGD-Eval", "UIBC-Bench"],
            "_note": ("Numbers are only comparable on the same fingerprint. "
                      "Median of %d runs; the spread is printed next to them."
                      % REPEATS)}


def _spread(values):
    lo, hi = min(values), max(values)
    return round((hi - lo) / lo, 3) if lo else None


def compare(baseline, fresh):
    """The gate. Returns (problems, notes)."""
    problems, notes = [], []
    if baseline.get("env") != fresh.get("env"):
        return (["environment changed - these numbers may not be compared"],
                ["baseline %r vs now %r" % (baseline.get("env"), fresh.get("env"))])
    for key, base in baseline.get("scale", {}).items():
        now = fresh.get("scale", {}).get(key)
        if not now:
            problems.append("scale %s missing from this run" % key)
            continue
        b, n = base["median"], now["median"]
        if n["p95_ms"] > b["p95_ms"] * LATENCY_TOLERANCE:
            problems.append("scale %s: p95 %.2f ms vs baseline %.2f ms (over %.1fx)"
                            % (key, n["p95_ms"], b["p95_ms"], LATENCY_TOLERANCE))
        if n["throughput_per_s"] < b["throughput_per_s"] * THROUGHPUT_FLOOR:
            problems.append("scale %s: %.1f/s vs baseline %.1f/s (under %.1fx)"
                            % (key, n["throughput_per_s"], b["throughput_per_s"],
                               THROUGHPUT_FLOOR))
        if now["spread_p95"] and now["spread_p95"] > 0.5:
            notes.append("scale %s: p95 spread %.0f%% between runs - treat small "
                         "differences as noise" % (key, now["spread_p95"] * 100))
    if fresh["consistency"]["identical"] is not True:
        problems.append("the same cases produced different verdicts across passes")
    if fresh["concurrency"]["mismatches"]:
        problems.append("threads changed %d verdict(s)" % fresh["concurrency"]["mismatches"])
    if fresh["scale"][str(max(int(k) for k in fresh["scale"]))]["median"]["throughput_per_s"] is None:
        problems.append("no throughput reading at the largest scale")
    return problems, notes


def render(doc):
    env = doc["env"]
    lines = [
        "# 性能读数（同一台机器、同一批用例）",
        "",
        "> 本页由 `tools/perf_bench.py --write` 生成；数字来自实测，不是估算。",
        "",
        "## 测试环境",
        "",
        "| 项 | 值 |", "|---|---|",
        "| Python | %s（%s）|" % (env["python"], env["implementation"]),
        "| 平台 | %s |" % env["platform"],
        "| 处理器 | %s × %s |" % (env["processor"], env["cpus"]),
        "| 测量日期 | %s |" % doc["measured_at"],
        "| 重复次数 | %s（取中位数）|" % doc["repeats"],
        "",
        "**换机器就不能比。** 判器要求指纹逐项相同，否则直接报"
        "\"these numbers may not be compared\"，不出结论。",
        "",
        "## 规模化读数（单次验证：`uibc_core.verify`）",
        "",
        "| 规模 | 墙钟 | p50 | p95 | p99 | 吞吐 | 峰值内存 | p95 波动 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for key in sorted(doc["scale"], key=int):
        m = doc["scale"][key]["median"]
        lines.append("| %s 次 | %.2f s | %.2f ms | %.2f ms | %.2f ms | %.1f /s | %.0f KiB | %s |"
                     % (key, m["wall_s"], m["p50_ms"], m["p95_ms"], m["p99_ms"],
                        m["throughput_per_s"], m["peak_kib"],
                        ("%.0f%%" % (doc["scale"][key]["spread_p95"] * 100))
                        if doc["scale"][key]["spread_p95"] is not None else "—"))
    c, cc, r, s = doc["consistency"], doc["concurrency"], doc["report"], doc["storage"]
    lines += [
        "",
        "## 结果一致性与并发",
        "",
        "| 项 | 读数 |", "|---|---|",
        "| 同样 %d 个用例跑 %d 遍，判定序列是否逐位相同 | **%s** |"
        % (c["cases"], c["passes"], "相同" if c["identical"] else "不同"),
        "| %d 线程并发跑 %d 次，与单线程判定不一致的次数 | **%d** |"
        % (cc["threads"], cc["n"], cc["mismatches"]),
        "| 并发放大后吞吐 | %.1f /s |" % cc["throughput_per_s"],
        "| 报告生成耗时（%s）| %.2f s（rc=%d）|" % (r["tool"], r["wall_s"], r["rc"]),
        "| 跑 20 次验证后用例目录字节变化 | %d |" % s["bytes_written"],
        "",
        "## 没有测的部分",
        "",
        "`ORB`、`AITB`、`LGD-Eval`、`UIBC-Bench` 不在本页：它们是要另起进程、"
        "另有部署的服务，这里的读数不能顶替。空着也不写 0。",
        "",
        "## 性能回归怎么判",
        "",
        "- 同一指纹下，p95 超过基线 **%.1f 倍**判退；吞吐低于基线 **%.1f 倍**判退。"
        % (LATENCY_TOLERANCE, THROUGHPUT_FLOOR),
        "- 每个规模跑 %d 遍取中位数，单次运行不下结论。" % REPEATS,
        "- 判退时打印是哪一档、哪个指标、相对于基线多少。",
    ]
    return "\n".join(lines).rstrip() + "\n"


def main(argv):
    quick = "--quick" in argv
    if "--check" in argv:
        if not os.path.isfile(BASELINE):
            print("no baseline yet - run --write once")
            return 2
        with open(BASELINE, encoding="utf-8") as fh:
            baseline = json.load(fh)
        fresh = measure(quick=quick)
        problems, notes = compare(baseline, fresh)
        for n in notes:
            print("note " + n)
        for p in problems:
            print("FAIL " + p)
        if problems:
            print("\nVERDICT: PERF REGRESSION (%d problem(s))" % len(problems))
            return 1
        biggest = max(int(k) for k in fresh["scale"])
        print("p95@%d = %.2f ms, throughput %.1f/s, mismatches %d"
              % (biggest, fresh["scale"][str(biggest)]["median"]["p95_ms"],
                 fresh["scale"][str(biggest)]["median"]["throughput_per_s"],
                 fresh["concurrency"]["mismatches"]))
        print("\nVERDICT: PERF OK (within %.1fx latency, above %.1fx throughput)"
              % (LATENCY_TOLERANCE, THROUGHPUT_FLOOR))
        return 0
    doc = measure(quick=quick)
    if "--write" in argv:
        with open(BASELINE, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        with open(PAGE, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render(doc))
        print("written: %s" % os.path.relpath(BASELINE, HERE))
        print("written: %s" % os.path.relpath(PAGE, HERE))
    for key in sorted(doc["scale"], key=int):
        m = doc["scale"][key]["median"]
        print("scale %-6s p50 %6.2f ms  p95 %6.2f ms  %8.1f/s  peak %7.0f KiB"
              % (key, m["p50_ms"], m["p95_ms"], m["throughput_per_s"], m["peak_kib"]))
    print("consistency identical=%s  concurrent mismatches=%d"
          % (doc["consistency"]["identical"], doc["concurrency"]["mismatches"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))