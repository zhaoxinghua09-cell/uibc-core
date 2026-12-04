# 理由必须指到字节

每一条拒绝最后都落成一句"是 X，不是 Y"。这些句子是人写的，人写的东西会漂：写完时是第 12 行，改一次变第 14 行；引用的原话被改了一个词；文件被改名。句子照样读得通，没人再核一遍——这和"只比字符串"的版本检查是同一个失效模式。

所以这里的每条理由带一个**定位器**：仓内相对路径、1 起始的行号、以及必须出现在该行上的那个精确子串。`audit()` 重新读仓，定位不到的条目一律拒绝。

## 判什么

| 情形 | 结果 |
|---|---|
| 文件、行、子串三者都在 | `PASS` |
| 文件不存在 | `FAIL` |
| 行号超出文件行数 | `FAIL` |
| 该行不含子串（含差一行） | `FAIL` |
| 定位器不是仓内相对路径（绝对路径、`..`、盘符） | `FAIL` |
| 行号 < 1、空子串 | `FAIL` |
| 理由的 code 或 message 为空 | `UNKNOWN` |
| code 重复 | `FAIL` |
| 一条理由都没有 | `UNKNOWN`，整体 `BLOCKED` |

任一 `FAIL` → `BLOCKED`；否则任一 `UNKNOWN` → `BLOCKED`；只剩全过 → `READY`。与 `release_gate`、`release_identity` 同一套三值口径和 `Check` 记录。

## 它做不到什么

它判不了理由**对不对**，只判理由**有没有地址**。这与本仓其他门是同一个分工：门管"你说的能被找到"，人管"你找到的那个东西是不是你认为的那个东西"。把两者混为一谈才是真缺陷。

## 用法

```
python tools/audit_reasons.py                       # 读 docs/CLAIM-REASONS.json
python tools/audit_reasons.py --file <path>         # 读别处的一份
```

退出码 1 表示 `BLOCKED`，所以可以直接放进 CI。

## 仓里现有的那份

`docs/CLAIM-REASONS.json` 记着 `docs/RELEASE-GATE.md` 与 `docs/ARCHIVE-GAP.md` 里四条断言的地址：包版本在第 3 行、归档版本在 `CITATION.cff` 第 27 行、"pins the 0.5.5"在第 4 行、归档缺口在 `ARCHIVE-GAP.md` 第 1 行。前两条**故意是两个不同的定位器**——版本的分工是两个文件的两个事实，用一个定位器写就又把它们合成一个了。

`tests/test_reason_locator.py` 每次跑都重读这四条；另有 8 种坏定位器必须被拒（差一行、行超界、无此文件、绝对路径、`..` 穿越、行号 0、空子串、子串不在该行）。
