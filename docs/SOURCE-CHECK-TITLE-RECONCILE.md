# 源码检查项标题对账（Source Check Title Reconcile）

**一句话**：`verify.py` 中声明的检查编号和名称，必须与 `docs/EVIDENCE-INDEX.md` 的证据索引逐编号、逐标题对齐。

## 为什么要有这一件

既有覆盖表对账已经核对覆盖行与证据索引的标题，依据表也分类了每个检查；但它们没有把 `verify.py` 里解析出的检查声明再回连到索引。源码里可能残留旧标题、漏掉索引仍列出的检查，或加入索引尚未命名的检查，而覆盖表各行仍能自洽。本件在源码声明与发布索引之间补一条双向编号/标题对账轴。

## 检查

| 检查 | 断言 |
|---|---|
| `source:ids-join-index` | 每个源码声明的检查编号都在证据索引中有行 |
| `index:source-joined` | 证据索引每行都能回连到源码声明 |
| `source:titles-agree-index` | 同源编号在源码和索引中的标题逐字一致 |

## 对照

合成源码/索引上：源码多出陌生编号、索引缺少源码编号、两边标题不一致，均须被点名。

## 它做不到什么

- **不验证检查是否被出厂包实际走到**：可达性由覆盖与回放测试负责。
- **不判断检查语义是否正确**：本件只对账编号和名称。
- **不复核红队攻击或测试计数**：那些由证据索引生成器与对应审计负责。

## 复现

```bash
python tools/audit_source_check_title_reconcile.py
python -m pytest tests/test_source_check_title_reconcile.py -q
```
