# Oracle 预期记录对账（Oracle Expected Reconcile）

**一句话**：`conformance/oracle/expected.json` 中的案例编号必须唯一并回连 oracle 案例目录；PASS 案例不得带首败检查，FAIL 案例必须带可在证据索引中找到的首败检查；`grounds.json` 必须是 expected 的子集，且检查编号与 expected 首败逐例一致。

## 为什么要有这一件

既有覆盖表审计已经把 grounds 检查连回覆盖行，并核对 grounds 与覆盖表的 oracle 案例集合；`coverage_totals_reconcile` 也只把 oracle 案例总数对到 `expected.json`。这些线没有复核 expected 记录自身：案例编号是否重复、目录是否存在、PASS/FAIL 与首败检查是否自洽、ground 检查是否和 expected 首败一致。

若不做这一层，可能出现 expected 写下不存在的案例目录、PASS 包却附带 S 首败、FAIL 包漏写首败、ground 指向陌生检查，或 ground 与 expected 首败互相冲突；覆盖表视图本身仍可能显示整齐。

## 检查

| 检查 | 断言 |
|---|---|
| `cases:ids-unique` | expected 案例编号唯一 |
| `cases:ids-exist` | expected 案例编号都能在 oracle 案例目录中找到 |
| `pass:without-first-fail` | PASS 案例不携带 `expected_first_fail` |
| `fail:first-fail-present` | FAIL 案例必须携带非空首败检查 |
| `first-fail:ids-known` | 首败检查编号都能在证据索引中找到 |
| `grounds:subset-expected` | 每条 ground 案例都出现在 expected 中 |
| `grounds:first-fail-agree` | ground 检查编号与 expected 首败一致 |
| `fail:grounds-present` | 每个 FAIL expected 案例都有 ground 记录 |

## 对照

合成 expected/grounds/索引/目录上：重复案例编号、缺失案例目录、PASS 携带首败、FAIL 漏首败或陌生首败、ground 超出 expected、ground 检查不一致、FAIL 缺 ground，八类缺陷都必须被点名。

## 它做不到什么

- **不验证案例包字节是否真的触发该检查**：那是 oracle 回放与外部 runner 线的职责。
- **不评价 ground `basis` 文本是否充分**：理由完整性属于另一项证据门禁。
- **不判断第三语言或真实语料能否复现**：第三方实测与跨解释器一致性仍需无关系第三方出证。

## 复现

```bash
python tools/audit_oracle_expected_reconcile.py       # 八条，末行 READY
python -m pytest tests/test_oracle_expected_reconcile.py -q
```
