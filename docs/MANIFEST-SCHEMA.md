# 清单自身的形态（Manifest Schema）

**一句话**：在清单决定"判什么"之前，清单本身必须是可读的——id 唯一、路径唯一且在 `cases/` 下且真实存在、`expected_result` 不出三值、预期检查码必须在 `coverage.json` 声明内、摘要形状是 64 位小写十六进制。

## 为什么要有这一件

#673 证明了清单压过目录：没登记的包不判，登记了却不在就中止。这条只有在清单本身形态合法时才成立。此前没有任何东西校验清单：两个案例可以共用一个 id，两条路径可以撞车，`expected_result` 可以是一个既不是 `PASS` 也不是 `FAIL` 的笔误，预期检查码可以是验证器从不发出的码，或者案例摘要宽度不对。下游审计读到这些坏数据，照样会对它报一个判词。

## 十条检查

| 检查 | 断言 |
|---|---|
| `cases:present` | 清单至少声明一个案例 |
| `ids:unique` | id 不重复，重复者点名 |
| `ids:nonempty` | 每个案例有 id，缺者按序号点名 |
| `ids:well-formed` | id 符合普通令牌形状（字母数字起头，可含 `._-`） |
| `paths:unique` | 路径不重复 |
| `paths:under-cases` | 路径以 `cases/` 起头、非绝对、不含 `..` |
| `paths:exist` | 每个声明的案例目录在磁盘上存在 |
| `verdicts:allowed` | `expected_result` ∈ `PASS` / `FAIL` / `INCONCLUSIVE` |
| `checks:known` | 每个 `expected_checks` 码都在 `conformance/coverage.json` 声明内 |
| `digest:shape` | 摘要存在时为 64 字符小写十六进制 |

## 两条对照

- 复制一个案例、令其 id 与另一例相同：`ids:unique` 必须失败并点出该 id。
- 把 `expected_result` 改成 `MAYBE`：`verdicts:allowed` 必须失败并点出案例。

另在测试里覆盖：路径指向不存在目录、路径逃出 `cases/`、预期码 `S77` 未声明、摘要宽度错误，四类都必须被点名。

## 它做不到什么

- **不判断包对不对**：只校验清单这一层；包内部是否成立由各检查线负责。
- **不校验清单与包内容的一致**：摘要 `sha256` 目前只查形状（宽度与字符集），没有逐字节重算目录内容；要做后者需要先定义"一个包的目录摘要如何计算"，那是另一件事。
- **检查码集合取自 `coverage.json`**：若覆盖表漏声明了一个合法码，这条会跟着表一起错；与表一致不等于与规范一致，这与 #672 的边界相同。

## 复现

```bash
python tools/audit_manifest_schema.py        # 十条，末行 READY
python -m pytest tests/test_manifest_schema.py -q   # 9 passed
```
