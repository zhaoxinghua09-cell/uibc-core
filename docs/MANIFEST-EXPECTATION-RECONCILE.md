# 清单预期说明对账（Manifest Expectation Reconcile）

**一句话**：清单里给人看的 `expectation` 必须和机器可读的接受/拒绝阵营一致；接受案例不能写成 `FAIL`，破损包不能写成“must be accepted”。

## 为什么要有这一件

既有对账已经检查 `expect`、`expected_checks`、`expected_result` 三处机器可读声明是否一致，也检查行内判词、发出码、备注是否按事实重算。但 `expectation` 这行说明文字此前只要求非空，没有和阵营对账。读者看到的说明若与 runner 分支相反，摘要和人工复核会先被误导。

## 两条检查

| 检查 | 断言 |
|---|---|
| `manifest:expectation-nonempty` | 每例 `expectation` 均为非空文本 |
| `manifest:expectation-direction` | 接受案例使用接受标签；拒绝案例使用 `FAIL` / `NOT_PASS` 这类拒绝标签 |

## 对照

合成清单上：接受案例 `01` 写成 `FAIL`、拒绝案例 `07` 写成 `must be accepted`、说明留空、拒绝案例写成未列入词汇的 `must be rejected`，四类都必须被点名。

## 它做不到什么

- **不判断说明文字是否准确描述包内攻击**：场景准确性仍属于覆盖与 oracle 线。
- **不重新分类接受/拒绝案例**：阵营以机器可读的 `expect` 为准，本件只核对 prose 标签是否跟随该阵营。
- **不翻译自然语言理由**：拒绝标签只认当前清单记录的受控词汇。

## 复现

```bash
python tools/audit_manifest_expectation_reconcile.py              # 两条，末行 READY
python -m pytest tests/test_manifest_expectation_reconcile.py -q # 7 passed
```
