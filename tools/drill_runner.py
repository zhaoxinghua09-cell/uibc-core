"""Eight failure drills, run rather than promised, each recorded with six fields.

The order (§六) lists eight scenarios and says every drill must record the
event, the blast radius, the detection time, the recovery steps, the recovery
result and the residual risk. A drill written as prose is a wish. So each of
these actually breaks something - a reachable remote, a byte in a test vector, a
verifier that lies, a truncated receipt - inside a temporary directory, and then
puts it back.

Two of the eight cannot be run from here and are recorded as UNKNOWN with
the reason: revoking ORB's execution permission needs the ORB deployment and
credentials this repository does not hold, and rolling back a published release
needs the publisher's account. Saying so is the point - §四 says the emergency
stop "must be tested in practice", and this repository cannot yet claim that.

    python tools/drill_runner.py           # run all eight, print
    python tools/drill_runner.py --write   # also record governance/drills.json
"""

import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import result_status as rs  # noqa: E402

RECORDS = os.path.join(HERE, "governance", "drills.json")
CASE = "01-the-shipped-package-untouched"
REQUIRED = ("event", "impact", "detect", "recovery", "result", "residual")


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _git(args, cwd):
    env = dict(os.environ)
    for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(var, None)
    env["GIT_AUTHOR_NAME"] = env["GIT_COMMITTER_NAME"] = "drill"
    env["GIT_AUTHOR_EMAIL"] = env["GIT_COMMITTER_EMAIL"] = "drill@example.invalid"
    return subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=180)


def _record(did, event, status, started, impact, detect, recovery, result, residual,
            evidence=None):
    return {
        "id": did, "event": event, "status": rs.check(status),
        "detect_ms": int((time.perf_counter() - started) * 1000),
        "impact": impact, "detect": detect, "recovery": recovery,
        "result": result, "residual": residual,
        "evidence": evidence or {},
    }


def drill_1_core_unreachable(tmp):
    """The core repository disappears. A loser must not be read as a pass."""
    started = time.perf_counter()
    origin = os.path.join(tmp, "origin.git")
    _git(["init", "--bare", "-q", "-b", "main", origin], tmp)
    work = os.path.join(tmp, "work")
    _git(["clone", "-q", origin, work], tmp)
    with open(os.path.join(work, "artifact.txt"), "w", encoding="utf-8") as fh:
        fh.write("core artifact\n")
    _git(["add", "artifact.txt"], work)
    _git(["commit", "-q", "-m", "artifact"], work)
    pushed = _git(["push", "-q", "origin", "HEAD:refs/heads/main"], work)
    spare = os.path.join(tmp, "spare.git")
    shutil.copytree(origin, spare)
    # Windows refuses to delete git's read-only object files, so the repo is
    # moved out of the way instead of removed: same effect for the client, and
    # the data stays for the recovery step to prove it is intact.
    os.rename(origin, origin + ".gone")
    broken = _git(["ls-remote", "origin"], work)
    detected = broken.returncode != 0
    restored = os.path.join(tmp, "restored")
    recovery = _git(["clone", "-q", spare, restored], tmp)
    recovered = recovery.returncode == 0 and os.path.isfile(
        os.path.join(restored, "artifact.txt"))
    return _record(
        "D1", "核心仓库不可访问", "PASS" if (detected and recovered and pushed.returncode == 0)
        else "FAILED", started,
        "任何依赖 origin 的读取与推送全部失败；本地工作副本仍在",
        f"`git ls-remote origin` 退出码 {broken.returncode}（非 0 即不可达）",
        ["从独立副本 spare.git 重新 clone", "核对 artifact.txt 存在"],
        "恢复成功" if recovered else "恢复失败",
        "副本身在同一台机器、同一个磁盘：机器丢失时两份一起丢，多地备份仍未做")


def drill_2_vector_tampered(tmp):
    """One byte in a conformance vector. The digest has to notice."""
    started = time.perf_counter()
    src = os.path.join(HERE, "conformance", "cases", CASE)
    dst = os.path.join(tmp, "case")
    shutil.copytree(src, dst)
    index = json.load(open(os.path.join(dst, "evidence", "index.json"), encoding="utf-8"))
    baseline = True
    for entry in index["entries"]:
        p = os.path.join(dst, "evidence", entry["path"].replace("/", os.sep))
        baseline = baseline and _sha(p) == entry["content_hash"]
    target = os.path.join(dst, "evidence", "files", "action-log.txt")
    with open(target, "rb") as fh:
        data = bytearray(fh.read())
    data[0] ^= 0x01
    with open(target, "wb") as fh:
        fh.write(data)
    entry = next(e for e in index["entries"] if e["path"].endswith("action-log.txt"))
    detected = _sha(target) != entry["content_hash"]
    shutil.copyfile(os.path.join(src, "evidence", "files", "action-log.txt"), target)
    recovered = _sha(target) == entry["content_hash"]
    return _record(
        "D2", "测试向量被篡改", "PASS" if (baseline and detected and recovered) else "FAILED",
        started,
        f"用例 {CASE} 的证据内容失真，判定会基于被改过的输入",
        "`evidence/index.json` 的 content_hash 与文件实测 sha256 不符",
        ["从原始用例目录覆盖回该文件", "重算 sha256 与索引比对"],
        "恢复成功" if recovered else "恢复失败",
        "只有 evidence/index.json 覆盖到的文件受保护；未被索引引用的文件改了不会被发现")


def drill_3_verifier_lies(tmp):
    """A verifier returns PASS with a digest that is not the artefact's."""
    started = time.perf_counter()
    artefact = os.path.join(tmp, "artifact.bin")
    with open(artefact, "wb") as fh:
        fh.write(b"the real artifact\n")
    real = _sha(artefact)

    def verifier(_path):
        return {"status": "PASS", "digest": "0" * 64}

    verdict = verifier(artefact)
    detected = verdict["status"] == "PASS" and verdict["digest"] != real
    downgraded = rs.combine([verdict["status"], "FAILED"]) == "FAILED"
    promoted = rs.combine([verdict["status"], "UNKNOWN"])

    def honest(_path):
        return {"status": "PASS", "digest": real}

    recovered = honest(artefact)["digest"] == real
    return _record(
        "D3", "关键验证器输出错误",
        "PASS" if (detected and downgraded and promoted == "UNKNOWN" and recovered)
        else "FAILED", started,
        "一个说 PASS 的实现即可让错误结论进入流水线",
        "把验证器自报的 digest 与 artefact 实测 sha256 比对，不一致即拒",
        ["拒绝该结论", f"result_status.combine 降到 {promoted}", "换独立计算 digest 的复核路径"],
        "恢复成功" if recovered else "恢复失败",
        "本仓的 `second-implementation` 仍是同一作者写的第二份代码，不是第二个组织")


def drill_4_evidence_corrupt(tmp):
    """A truncated receipt. Detection must not quietly rewrite the file."""
    started = time.perf_counter()
    src = os.path.join(HERE, "docs", "outsider-rerun-receipt.json")
    victim = os.path.join(tmp, "receipt.json")
    shutil.copyfile(src, victim)
    with open(victim, "rb") as fh:
        data = fh.read()
    with open(victim, "wb") as fh:
        fh.write(data[: len(data) * 3 // 5])
    digest_before = _sha(victim)
    try:
        json.load(open(victim, encoding="utf-8"))
        detected = False
    except (json.JSONDecodeError, UnicodeDecodeError):
        detected = True
    untouched = _sha(victim) == digest_before
    shutil.copyfile(src, victim)
    recovered = json.load(open(victim, encoding="utf-8")) is not None
    return _record(
        "D4", "证据存储损坏",
        "PASS" if (detected and untouched and recovered) else "FAILED", started,
        "回执不可解析；若工具「修复」它，证据就被静默改写",
        "JSON 解析异常；且检测前后文件 sha256 不变（证明没有偷偷重写）",
        ["从原件覆盖", "重新解析确认"],
        "恢复成功" if recovered else "恢复失败",
        "回执本身每次 re-seal 都会被重写（已记入 `SELF_OUTPUTS`），旧回执不在版本里留档")


def drill_5_maintainer_exits(tmp):
    """One maintainer leaving. Who can publish tomorrow?"""
    started = time.perf_counter()
    succession = os.path.join(HERE, "SUCCESSION.md")
    text = open(succession, encoding="utf-8").read() if os.path.isfile(succession) else ""
    authored = os.path.join(HERE, "governance", "authors.json")
    authors = json.load(open(authored, encoding="utf-8")) if os.path.isfile(authored) else {}
    named = len(authors.get("all", []))
    has_text = bool(text.strip())
    status = "INCOMPLETE" if (has_text and named) else "FAILED"
    return _record(
        "D5", "关键维护者退出", status, started,
        "发布权、仓权限、发布总账的站位签名都挂在同一位维护者身上",
        f"文档 {os.path.relpath(succession, HERE)} 存在且非空：{has_text}；"
        f"记录在册作者 {named} 人",
        ["按 SUCCESSION.md 的接续清单移交", "本机凭证改用受控保管（未做）"],
        "仅文档层面可接续；未做实际移交演练",
        "`CORE-009 owner.key 无离线副本`、`CORE-010 第二实现需第二个人` 两项 P0/P1 仍在账上")


def drill_6_orb_revoked(_tmp):
    """Revoking ORB's execution permission - §四 calls this mandatory."""
    started = time.perf_counter()
    return _record(
        "D6", "ORB 权限被撤销", "UNKNOWN", started,
        "ORB 若不能立即停任务/撤权限/导出事件记录，异常任务会继续跑",
        "未检测：本仓不持有 ORB 部署与凭证，无法执行撤销",
        ["未执行"],
        "未验证",
        "**§四 要求紧急停止机制必须实测，本仓目前给不出这个实测**；"
        "这是本轮最重的一项缺口，不是表单上的勾")


def drill_7_external_nodes_down(_tmp):
    """Every external verification node unreachable must not read as valid."""
    started = time.perf_counter()
    sys.path.insert(0, os.path.join(HERE, "tools"))
    import refs_check  # noqa: PLC0415 - imported here so the drill owns the dependency

    entry = refs_check.probe("http://127.0.0.1:9/", timeout=3)
    down = not refs_check.alive(entry)
    status = rs.combine(["PASS"] if down else ["FAILED"])
    return _record(
        "D7", "外部验证节点全部失联", status, started,
        "所有外部节点的验证结论都不可达，容易被当成「没有异议」",
        f"探针 `probe('http://127.0.0.1:9/')` → status={entry.get('status')} "
        f"error={entry.get('error')!r}；`alive()` = {not down}",
        ["不恢复：失联被记为不可用（UNKNOWN），不记为通过"],
        "降级正确：不可达 ≠ 已验证",
        "真实外部节点失联时的重试/告警策略仍未定义；这里只证明了探针不会把失败当成功")


def drill_8_bad_release(_tmp):
    """A published release turns out to be broken. Can it be pulled back?"""
    started = time.perf_counter()
    return _record(
        "D8", "发布版本存在严重缺陷", "UNKNOWN", started,
        "0.5.8 就带着旧 demo 陷阱发出去过，`pip install uibc-core==0.5.8` 至今仍会装到它",
        "未检测：回滚需要一个可回滚的发布通道（yank / 撤 tag / 发补丁版）",
        ["未执行：本仓没有发布权，也没有回滚脚本"],
        "未验证",
        "发布流程的回滚能力是 §七 的硬要求；现状是「靠发新版本盖住」，不是回滚")


DRILLS = (drill_1_core_unreachable, drill_2_vector_tampered, drill_3_verifier_lies,
          drill_4_evidence_corrupt, drill_5_maintainer_exits, drill_6_orb_revoked,
          drill_7_external_nodes_down, drill_8_bad_release)


def run_all():
    out = []
    for fn in DRILLS:
        with tempfile.TemporaryDirectory(prefix="uibc-drill-") as tmp:
            out.append(fn(tmp))
    return out


def load_records():
    """The shipped records, by id. Empty when --write has not run yet."""
    if not os.path.isfile(RECORDS):
        return {}
    with open(RECORDS, encoding="utf-8") as fh:
        return {r["id"]: r for r in json.load(fh)["drills"]}


def check(records):
    """What can be wrong with a set of records, as sentences."""
    problems = []
    ids = [r["id"] for r in records]
    if sorted(ids) != [f"D{i}" for i in range(1, 9)]:
        problems.append(f"the order names eight drills; these are {ids}")
    for r in records:
        missing = [k for k in REQUIRED if not str(r.get(k, "")).strip()]
        if missing:
            problems.append(f"{r['id']}: missing {', '.join(missing)}")
        try:
            rs.check(r.get("status"))
        except ValueError as exc:
            problems.append(f"{r['id']}: {exc}")
        if r.get("status") == "PASS" and r.get("detect_ms") is None:
            problems.append(f"{r['id']}: PASS without a detection time")
    return problems


def summary(records):
    counts = {}
    for r in records:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return counts


def main(argv):
    records = run_all()
    problems = check(records)
    counts = summary(records)
    total = len(records)
    print("drills:     " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
          + f"  ({total} scenarios)")
    ms = [r["detect_ms"] for r in records if r["status"] != "UNKNOWN"]
    if ms:
        print(f"detect:     median {int(statistics.median(ms))} ms, max {max(ms)} ms "
              f"over {len(ms)} executed drill(s)")
    for r in records:
        print(f"  {r['id']} {r['status']:<12} {r['event']}")
    overall = rs.combine(r["status"] for r in records)
    print(f"aggregate:  {overall}" + ("" if overall != "PASS" else " (worst-of, and nothing "
                                     "below PASS was present)"))
    if problems:
        for p in problems:
            print("FAIL " + p)
        print(f"\nVERDICT: FAIL ({len(problems)} problem(s))")
        return 1
    if "--write" in argv:
        doc = {
            "_note": ("Recorded by `tools/drill_runner.py --write`. Each record is one "
                      "execution: timings are from that run, and a drill that was not "
                      "executed here says UNKNOWN instead of inheriting a PASS."),
            "aggregate": overall,
            "drills": records,
        }
        with open(RECORDS, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print(f"\nwritten: {os.path.relpath(RECORDS, HERE)}")
    print(f"\nVERDICT: PASS (eight scenarios, each recorded with six fields; "
          f"aggregate {overall})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))