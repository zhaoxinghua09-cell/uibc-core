# 证据包：参与门（2026-12-01）

这个目录放的是**判据装置与不同判语的回执**，不是结论宣传。它回答一个问题：我们说"八条要求都过门了"，谁能自己核一遍？

## 里面是什么

- `scripts/` —— 判器本体（`participation_gate.py` 八条 REQ；`outsider_fetch.py` 匿名取件；`link_probe.py` 链接实测；`verify_pushed.py` 推送可核；`replay_bundle.py` 复跑机；`repro_axis.py` 可复跑性四项；另带 `absence_gate.py`/`claim_gates.py`/`fix_scan_urls.py`/`make_board_participation.py`）。
- `receipts/` —— 它们的输出（8 条判定、匿名取件 12 件、链接 15 条补正、推送核验 2 条、投毒自测、可复跑性 10 对象）。
- `参与门_20261201.md` —— 读法（六节）。
- `看板_参与门_20261201.html` —— 可视化（自包含，0 外链）。
- `外人复跑说明.md` —— 五条命令，5 分钟内跑完。
- `SHA256SUMS` —— 22 行清单（清单本身也是本包的被核对象之一）。

## 现在的判定（不要改写它）

**6 PASS / 2 NOT_YET → verdict = REFUSE。**
NOT_YET 两条：REQ-1 专家签字（0 件）、REQ-4 第三方回执（0 件）。这两条补不出来，除非真有外部的人跑。

## 自己核一遍

```bash
cd evidence/participation-gate-20261201
python scripts/replay_bundle.py      # 期望 REPLAY: PASS（核清单、跑五门自测、重跑参与门、对账）
python scripts/repro_axis.py --selftest   # 期望 selftest 4/4
```

判器都带 `--selftest`：先证明它会红，再谈它会不会绿。一次就绿的门不算门。

## 边界（写在前面，省得误会）

- 全部回执的 `operator_class` 都是 `same_operator_dry_run`、`third_party=false`。**匿名通道不等于外人**：通道是匿名，发起人是我们。
- 可复跑性四项（CI / 语料 / 根级入口 / 哈希清单）是自建轴，不入 22/30，也不声称对手认可；我方 uibc-core 读数 **3/4**，与 emilia-protocol、minority-prophet 同分。
- 本分支只放证据，**不改主流程、不合并**。根级 `repro.sh` 与 aikr 的 CI 工作流属于改行为，另待批准。
