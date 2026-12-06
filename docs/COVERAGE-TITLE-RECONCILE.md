# 覆盖表标题对账（Coverage Title Reconcile）

**一句话**：覆盖表每行的 S 编号必须回连 `docs/EVIDENCE-INDEX.md` 对应索引行；标题必须与索引一致；除显式排除项外，索引中的每个检查都必须在覆盖表中有行。

## 为什么要有这一件

证据索引是 S 编号和人类可读标题的词汇表；覆盖表把这些检查转成“每项检查挂哪些案例”的视图。既有审计已经比较覆盖行与清单声明、runner 发出码、oracle grounds 和派生副本，但没有把覆盖行重新回连到索引行。

这样可能留下编号/标题漂移：覆盖行保留了索引已删除的 S 编号，显示旧标题，或漏掉一个未排除的索引检查；剩下的每一行彼此看起来仍然一致。

## 检查

| 检查 | 断言 |
|---|---|
| `rows:ids-join-index` | 覆盖表检查 id 都能在索引中找到 |
| `rows:titles-agree-index` | 覆盖表标题与索引标题逐字一致 |
| `index:non-excluded-rows-joined` | 除排除项外，每个索引检查都有覆盖行 |
| `excluded:ids-join-index` | 排除清单中的 id 也能在索引中找到 |

## 对照

合成索引/覆盖表上：陌生覆盖 id、标题漂移、漏掉未排除索引行、陌生排除 id，四类缺陷都必须被点名。

## 它做不到什么

- **不判断案例是否属于该检查**：成员集合与清单归属由既有覆盖对账模块负责。
- **不验证 oracle 案例是否真的触发该检查**：那是 oracle grounds 与运行回放线的职责。
- **不校验排除理由文本是否充分**：理由完整性属于另一项证据门禁。

## 复现

```bash
python tools/audit_coverage_title_reconcile.py       # 四条，末行 READY
python -m pytest tests/test_coverage_title_reconcile.py -q
```
