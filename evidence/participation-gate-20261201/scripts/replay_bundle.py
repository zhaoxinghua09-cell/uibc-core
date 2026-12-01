#!/usr/bin/env python3
"""外人复跑机 —— 让一个"没有我们任何凭据、只有这个目录"的人，用一条命令把证据包跑一遍并自查。

四步：核 SHA256SUMS → 五门 --selftest → 包内重跑参与门并与归档比对 → 回执交叉对账。

**布局自适应（v2）**：证据包有两种形态——
  A. 发布包：所有件平铺在同一目录
  B. 仓内包：json 在 receipts/、py 在 scripts/（推上 GitHub 之后的形态）
清单里的名字先按原名找，找不到再到 receipts/、scripts/、上级目录找；找不到就明说，不猜、不假装通过。

*它证明的是"这包东西现在还能被陌生人复现"，不是"外人实测过"* —— 发起人仍是我们，
  回执里 operator_class 只能写 same_operator_dry_run。
"""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SUBDIRS = ["", "receipts", "scripts", "../receipts", "../scripts", "../evidence"]


def classify():
    if (ROOT / "SHA256SUMS").exists() and (ROOT / "receipts").exists():
        return "repo", ROOT
    if (ROOT / "SHA256SUMS").exists():
        return "flat", ROOT
    for up in (ROOT.parent, ROOT.parent.parent):
        if (up / "SHA256SUMS").exists():
            return "repo", up
    return "unknown", ROOT


def resolve(name, base):
    for sub in SUBDIRS:
        p = (base / sub / name) if sub else (base / name)
        if p.exists() and p.is_file():
            return p
    return None


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def step_manifest(base):
    su = base / "SHA256SUMS"
    if not su.exists():
        return False, ["SHA256SUMS 不存在"]
    bad, n = [], 0
    for line in su.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        h, _, name = line.partition("  ")
        n += 1
        f = resolve(name, base)
        if f is None:
            bad.append(f"缺件 {name}")
        elif sha256(f) != h:
            bad.append(f"哈希不符 {name}")
    return (not bad), [f"{n} 件逐一核过" if not bad else f"{len(bad)} 件有问题"] + bad


def step_selftests(base):
    gates = ["absence_gate.py", "claim_gates.py", "participation_gate.py", "link_probe.py", "outsider_fetch.py"]
    rows, ok = [], True
    for g in gates:
        f = resolve(g, base) or resolve(g, ROOT)
        if f is None:
            rows.append({"gate": g, "skipped": True, "why": "本包未带此门"})
            continue
        r = subprocess.run([sys.executable, str(f), "--selftest"], capture_output=True, text=True, cwd=str(f.parent), timeout=600)
        tail = ((r.stdout or "").strip().splitlines()[-1:] or [""])[0]
        passed = r.returncode == 0
        ok &= passed
        rows.append({"gate": g, "exit": r.returncode, "line": tail[:120], "passed": passed})
        print(f"  {'PASS' if passed else 'FAIL'} {g}: {tail[:90]}")
    return ok, rows


def step_gate(base):
    rec = None
    for sub in SUBDIRS:
        d = (base / sub) if sub else base
        if d.is_dir():
            hit = sorted(d.glob("参与门_*.json"))
            if hit:
                rec = hit[-1]
                break
    gate = resolve("participation_gate.py", base) or resolve("participation_gate.py", ROOT)
    if gate is None:
        return True, "跳过（本包未带门）", None
    before = json.loads(rec.read_text(encoding="utf-8")) if rec else None
    out = Path("/tmp/_replay_gate.json")
    r = subprocess.run([sys.executable, str(gate), "--out", str(out)], capture_output=True, text=True,
                       cwd=str(gate.parent), timeout=300)
    if not out.exists():
        return False, f"门没产出回执：{(r.stderr or '')[-100:]}", None
    after = json.loads(out.read_text(encoding="utf-8"))
    if before is None:
        return False, "包内没有归档回执，无法比对", after
    rows_a = [(x["id"], x["verdict"]) for x in before.get("rows", [])]
    rows_b = [(x["id"], x["verdict"]) for x in after.get("rows", [])]
    same = before.get("verdict") == after.get("verdict") and before.get("blocking") == after.get("blocking") and rows_a == rows_b
    return same, f"verdict {after.get('verdict')} / blocking {after.get('blocking')} / 逐条一致={rows_a == rows_b}", after


def step_cross(base):
    notes, ok = [], True
    f = resolve("全面扫描_链接补正_20261201.json", base)
    if f:
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("unresolved"):
            ok = False
            notes.append(f"链接补正仍有 {len(d['unresolved'])} 条未落地")
        else:
            notes.append(f"链接补正 {d.get('fixed')}/{len(d.get('items', []))} 全落地")
    f = resolve("outsider_fetch_20261201.json", base)
    if f:
        d = json.loads(f.read_text(encoding="utf-8"))
        bad = [i for i in d.get("items", []) if i.get("status") != 200 or not i.get("bytes_identical")]
        ok &= not bad
        notes.append(f"匿名取件 {len(d.get('items', []))} 件，异常 {len(bad)} 件")
    f = resolve("push_verified_20261201.json", base)
    if f:
        d = json.loads(f.read_text(encoding="utf-8"))
        ok &= bool(d.get("all_ok"))
        notes.append(f"推送核验 {len(d.get('items', []))} 条，all_ok={d.get('all_ok')}，写入数={d.get('writes_performed')}")
    return ok, notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "复跑回执.json"))
    a = ap.parse_args()

    layout, base = classify()
    print(f"布局: {layout}（证据根 {base}）")

    res = {}
    print("[1/4] 核 SHA256SUMS")
    ok1, n1 = step_manifest(base)
    res["manifest"] = {"ok": ok1, "notes": n1}
    print("  " + ("PASS " + n1[0] if ok1 else "FAIL " + n1[0]))

    print("[2/4] 跑五道门 selftest")
    ok2, rows = step_selftests(base)
    res["selftest"] = {"ok": ok2, "rows": rows}

    print("[3/4] 包内重跑参与门并与归档回执比对")
    ok3, note, _ = step_gate(base)
    res["gate"] = {"ok": ok3, "note": note}
    print(f"  {'PASS' if ok3 else 'FAIL'} {note}")

    print("[4/4] 回执交叉对账")
    ok4, notes = step_cross(base)
    res["cross"] = {"ok": ok4, "notes": notes}
    for n in notes:
        print("  " + n)

    all_ok = ok1 and ok2 and ok3 and ok4
    payload = {"kind": "replay", "built_at": "2026-12-01", "layout": layout,
               "bundle": str(base), "file_count": len([f for f in base.rglob("*") if f.is_file()]),
               "steps": res, "all_ok": all_ok,
               "operator_class": "same_operator_dry_run", "third_party": False,
               "note": "复跑证明包可被陌生人重现；发起人仍是本操作者，不构成第三方实测。"}
    Path(a.out).write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nREPLAY: {'PASS' if all_ok else 'FAIL'} -> {a.out}")
    sys.exit(0 if all_ok else 2)


__name__ == "__main__" and main()
