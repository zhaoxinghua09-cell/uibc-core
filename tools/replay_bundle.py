#!/usr/bin/env python3
"""外人复跑机 —— 让一个"没有我们任何凭据、只有这个目录"的人，用一条命令把证据包跑一遍并自查。

它不问网络、不要 token，只做四件事：
  1. 核 SHA256SUMS：每一件的字节是不是清单里写的那样（清单本身不许自证）。
  2. 跑五道门各自的 --selftest：判据是不是真的会红（投毒必须被拦）。
  3. 在包内重跑参与门：读数是不是和归档时一致（verdict、阻塞项、逐条判定都要对上）。
  4. 交叉对账：链接回执、匿名取件回执、推送回执内部自洽（数量、状态、sha 位置）。

输出：receipts/复跑回执.json + 终端摘要；全 PASS 才 exit 0。

*它证明的是"这包东西现在还能被陌生人复现"，不是"外人实测过"* —— 发起人仍是我们，
  所以回执里 operator_class 只能写 same_operator_dry_run。
"""
import tempfile, argparse, hashlib, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def step_manifest():
    su = ROOT / "SHA256SUMS"
    if not su.exists():
        return False, ["SHA256SUMS 不存在"]
    bad = []
    n = 0
    for line in su.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        h, _, name = line.partition("  ")
        n += 1
        f = ROOT / name
        if not f.exists():
            bad.append(f"缺件 {name}")
        elif sha256(f) != h:
            bad.append(f"哈希不符 {name}")
    return (not bad), [f"{n} 件逐一核过" if not bad else f"{len(bad)} 件有问题"] + bad


def step_selftests():
    gates = ["absence_gate.py", "claim_gates.py", "participation_gate.py", "link_probe.py", "outsider_fetch.py"]
    rows, ok = [], True
    for g in gates:
        f = ROOT / g
        if not f.exists():  # 归档包里可能只带部分门
            rows.append({"gate": g, "skipped": True, "why": "本包未带此门"})
            continue
        r = subprocess.run([sys.executable, str(f), "--selftest"], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(ROOT), timeout=600)
        tail = (r.stdout or "").strip().splitlines()[-1:] or [""]
        passed = r.returncode == 0
        ok &= passed
        rows.append({"gate": g, "exit": r.returncode, "line": tail[0][:120], "passed": passed})
        print(f"  {'PASS' if passed else 'FAIL'} {g}: {tail[0][:90]}")
    return ok, rows


def step_gate():
    rec_path = ROOT / "参与门_20261201.json"
    if not (ROOT / "participation_gate.py").exists():
        return True, "跳过（本包未带门）", None
    before = json.loads(rec_path.read_text(encoding="utf-8")) if rec_path.exists() else None
    # 临时文件走系统临时目录：写死 /tmp 在 Windows 上等于写进不存在的路径
    tmp_out = Path(tempfile.gettempdir()) / "_replay_gate.json"
    subprocess.run([sys.executable, "participation_gate.py", "--out", str(tmp_out)],
                   capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(ROOT), timeout=300)
    after = json.loads(tmp_out.read_text(encoding="utf-8"))
    if before is None:
        return False, "包内没有归档回执，无法比对", after
    v_same = before.get("verdict") == after.get("verdict")
    b_same = before.get("blocking") == after.get("blocking")
    rows = [(x["id"], x["verdict"]) for x in before.get("rows", [])]
    rows2 = [(x["id"], x["verdict"]) for x in after.get("rows", [])]
    same = v_same and b_same and rows == rows2
    return same, f"verdict {after.get('verdict')} / blocking {after.get('blocking')} / 逐条一致={rows == rows2}", after


def step_cross():
    notes, ok = [], True
    lf = ROOT / "全面扫描_链接补正_20261201.json"
    if lf.exists():
        d = json.loads(lf.read_text(encoding="utf-8"))
        if d.get("unresolved"):
            ok = False; notes.append(f"链接补正仍有 {len(d['unresolved'])} 条未落地")
        else:
            notes.append(f"链接补正 {d.get('fixed')}/{len(d.get('items', []))} 全落地")
    of = ROOT / "outsider_fetch_20261201.json"
    if of.exists():
        d = json.loads(of.read_text(encoding="utf-8"))
        bad = [i for i in d.get("items", []) if i.get("status") != 200 or not i.get("bytes_identical")]
        ok &= not bad
        notes.append(f"匿名取件 {len(d.get('items', []))} 件，异常 {len(bad)} 件")
    pv = ROOT / "push_verified_20261201.json"
    if pv.exists():
        d = json.loads(pv.read_text(encoding="utf-8"))
        ok &= bool(d.get("all_ok"))
        notes.append(f"推送核验 {len(d.get('items', []))} 条，all_ok={d.get('all_ok')}，写入数={d.get('writes_performed')}")
    return ok, notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "复跑回执.json"))
    a = ap.parse_args()

    res = {}
    print("[1/4] 核 SHA256SUMS")
    ok1, n1 = step_manifest(); res["manifest"] = {"ok": ok1, "notes": n1}
    print("  " + ("PASS " + n1[0] if ok1 else "FAIL"))

    print("[2/4] 跑五道门 selftest")
    ok2, rows = step_selftests(); res["selftest"] = {"ok": ok2, "rows": rows}

    print("[3/4] 包内重跑参与门并与归档回执比对")
    ok3, note, gate = step_gate(); res["gate"] = {"ok": ok3, "note": note}
    print(f"  {'PASS' if ok3 else 'FAIL'} {note}")

    print("[4/4] 回执交叉对账")
    ok4, notes = step_cross(); res["cross"] = {"ok": ok4, "notes": notes}
    for n in notes:
        print("  " + n)

    all_ok = ok1 and ok2 and ok3 and ok4
    payload = {"kind": "replay", "built_at": "2026-12-01",
               "bundle": str(ROOT), "file_count": len(list(ROOT.glob("*"))),
               "steps": res, "all_ok": all_ok,
               "operator_class": "same_operator_dry_run", "third_party": False,
               "note": "复跑证明包可被陌生人重现；发起人仍是本操作者，不构成第三方实测。"}
    Path(a.out).write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nREPLAY: {'PASS' if all_ok else 'FAIL'} -> {a.out}")
    sys.exit(0 if all_ok else 2)


if __name__ == "__main__":
    main()
