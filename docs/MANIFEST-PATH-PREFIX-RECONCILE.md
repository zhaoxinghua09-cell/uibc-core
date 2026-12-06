# 清单路径前缀对账（Manifest Path Prefix Reconcile）

**一句话**：清单里的案例 `id` 必须与 `path` 指向的案例目录名前缀一致；id 是 `07`，目录名不能挂到 `06-...` 或无前缀目录。

## 为什么要有这一件

既有形态检查已确认 id 唯一、路径唯一、目录存在；既有 digest 与判词对账按清单 id 连接答案行和覆盖表。但清单本身没有核对“这个 id 指向的目录是否真的属于这个 id”。一行可以把 `07` 指向另一个案例目录，而答案行、覆盖对、摘要仍引用清单 id，读者会以为判定来自 `07` 案例。

## 检查

| 检查 | 断言 |
|---|---|
| `paths:prefix-matches-id` | 目录 basename 必须以 `<case-id>-` 开头；目录前缀（第一个 `-` 之前）必须等于案例 id |

## 对照

合成清单上：`07` 指向 `06-...` 目录、`07` 指向 `07package` 这种无连字符目录，两类都必须被点名。

## 它做不到什么

- **不重算包摘要**：目录字节是否未改动仍由 `case_digest` 负责。
- **不判断包内容是否符合描述**：场景准确性仍属覆盖与 oracle 线。
- **不重新分类接受/拒绝案例**：本件只核对清单 id 与目录命名连接。

## 复现

```bash
python tools/audit_manifest_path_prefix_reconcile.py       # 一条，末行 READY
python -m pytest tests/test_manifest_path_prefix_reconcile.py -q
```
