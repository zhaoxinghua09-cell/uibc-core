# 答案工件自身的形态（Answer Schema）

**一句话**：清单侧有了 #674 的形态预检，管道另一头是 runner 吐出的 JSON 工件；它自己也必须形态合法、内部自洽——信封字段齐全、行 id 唯一且恰好覆盖清单、判词不出三值、发出码已声明、`refused` 计数等于 `FAIL` 行数、每行字段完整。

## 为什么要有这一件

#674 校验了判定之前的清单。管道另一端是 `tools/run_conformance.py --json` 吐出的结果；此前同样没有东西校验它。信封可以漏掉一个案例、重复一个 id、点一个验证器从不发出的码、`refused` 计数与行数对不上，或者某行缺了判词字段。下游报告会把这个工件里的任何不一致原样重复出去。

## 八条检查

| 检查 | 断言 |
|---|---|
| `envelope:keys` | 信封带 `cases` / `passed` / `refused` / `rows` / `ok` |
| `rows:ids-unique` | 行 id 不重复，重复者点名 |
| `rows:cover-manifest` | 行 id 集合与清单 id 集合完全相等：不多、不少 |
| `rows:verdict-vocabulary` | 判词 ∈ `PASS` / `FAIL` / `INCONCLUSIVE` |
| `rows:reported-declared` | 每个发出码都在 `coverage.json` 声明内 |
| `counts:refused-agrees` | `refused` 等于 `FAIL` 行数 |
| `counts:passed-agrees` | `cases` / `passed` 与行数一致（产出计数，不是"全通过"） |
| `row:fields` | 每行带判词、`reported`/`expected` 列表、`note`、`ok` |

## 对照

在合成信封上：重复 id、陌生人 id、越界判词、`refused` 计数与行不符、未声明码 `S77`、删掉一行，六类都必须被点名。

## 它做不到什么

- **不判断判词对不对**：只校验工件的形状与计数；某例该不该 `FAIL` 是 oracle 线的事。
- **不核对 `expected` 与清单**：`expected` 列表目前只查是列表，不逐码对账（那是 #674 清单侧与 #672 覆盖线的边界）。
- **`ok` 字段在此语义是"行已产出"**，不是"全通过"；`counts:passed-agrees` 因此按产出计数解释，不把 `ok` 与判词挂钩。
- **发出码集合取自 `coverage.json`**：表漏声明会跟着一起错，与表一致不等于与规范一致。

## 复现

```bash
python tools/audit_answer_schema.py        # 八条，末行 READY
python -m pytest tests/test_answer_schema.py -q   # 9 passed
```
