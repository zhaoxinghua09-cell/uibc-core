# 语料案例目录对账（Corpus Case Directory Reconcile）

**一句话**：`conformance/manifest.json` 登记的 58 个合成包必须与 `conformance/cases/` 磁盘目录双向对齐；清单不能指向缺失或重复的目录，磁盘上也不能留有未登记的游离包。

## 为什么要有这一件

既有路径前缀审计只把清单行的 id 连到目录名前缀，摘要审计只从清单行重算包字节；两者都不遍历磁盘目录去点名一个没有清单行的包，也不标记两行指向同一目录。一个构建残留的游离包可以放在封存语料旁边不被登记，而清单、覆盖表和摘要仍只引用已登记行，看起来自洽。

## 检查

| 检查 | 断言 |
|---|---|
| `cases:ids-unique` | 语料案例编号唯一 |
| `cases:paths-unique` | 语料案例路径唯一 |
| `cases:directories-exist` | 每个声明的案例目录存在 |
| `dirs:manifest-registered` | 每个磁盘案例目录都回连到清单记录 |

## 对照

合成清单/目录集合上：重复编号、重复路径、声明目录缺失、磁盘目录未登记，均须被点名；一致集合必须通过。

## 它做不到什么

- **不重算包字节或摘要**：那是 `case_digest` 的职责。
- **不判定判词是否正确**：那是回放与运行器审计的职责。
- **不证明运行器会忽略未登记包**：那是 `manifest_scope` 运行时行为测试的职责。

## 复现

```bash
python tools/audit_corpus_case_directory_reconcile.py
python -m pytest tests/test_corpus_case_directory_reconcile.py -q
```
