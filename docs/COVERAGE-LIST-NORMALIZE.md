# 覆盖表列表卫生对账（Coverage List Normalize）

**一句话**：覆盖主表 `cases`/`oracle_cases`、`uncovered` 与 `also_covered_by_oracle` 副本里的案例令牌，必须都是非空字符串，且同一列表内不得重复；集合归属、声明词汇和 oracle 接地仍由既有覆盖审计负责。

## 为什么要有这一件

既有审计已经把覆盖表与清单声明、runner 发出码、oracle grounds、未覆盖副本和计数逐项对账。集合对账只看成员集合，不会暴露一个重复案例 id 或空字符串：重复令牌不改集合，空令牌也可能被后续集合比较跳过。这些噪声会让清单和 diff 变胖，甚至在后续增加案例时掩盖真正缺失的成员。

现有代码列表卫生模块已经覆盖清单 `expected_checks` 与 runner 行 `expected`/`reported`；本件把同一前置条件补到覆盖源表的案例列表上。

## 检查

| 检查 | 断言 |
|---|---|
| `main:cases-shape` | 主表每项 `cases` 均为非空字符串，且列表内不重复 |
| `main:oracle-cases-shape` | 主表每项 `oracle_cases` 均为非空字符串，且列表内不重复 |
| `uncovered:oracle-cases-shape` | `uncovered` 每项 `oracle_cases` 均为非空字符串，且列表内不重复 |
| `also:oracle-cases-shape` | `also_covered_by_oracle` 每项 `oracle_cases` 均为非空字符串，且列表内不重复 |

## 对照

合成覆盖表上：主表重复一个语料案例、主表出现空 oracle 令牌、未覆盖副本重复 oracle 案例、oracle 副本出现空白令牌，四类缺陷都必须被点名。

## 它做不到什么

- **不判断案例是否属于该检查**：成员集合与清单归属由既有覆盖对账模块负责。
- **不验证 oracle 案例是否真的触发该检查**：那是 oracle grounds 与运行回放线的职责。
- **不改变证据分层、见证阈值或负向对照结构**：这些仍属待 owner 拍板的结构性改造。

## 复现

```bash
python tools/audit_coverage_list_normalize.py       # 四条，末行 READY
python -m pytest tests/test_coverage_list_normalize.py -q
```
