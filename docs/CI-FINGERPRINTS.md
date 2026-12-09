# 这条指纹链覆盖到哪里，覆盖不到哪里

`.github/workflows/ci.yml` 里「这一步到底做了什么」现在有一串可复算的指纹，写在
`tests/fixtures/jobs/ci-workflow-digests.json`（schema `uibc-ci-steps/4`），由
`tools/jobs_fixture_sidecar.py --digests` 从工作流推导，由
`tests/test_job_verdicts_fixtures.py` 与工作流的**现状**逐字段比对。

这一页存在的理由是：**边界要写下来，不能靠读代码猜。** 一张说「都钉住了」的表，比一张说清
「钉到哪、没钉到哪」的表更容易骗人。

## 记了什么

| 记的 | 怎么算 | 动了会怎样 |
|---|---|---|
| 步骤名（有名字的 `run:` 步） | 名字本身 | 改名红 |
| 步骤正文 | `run:` 正文，去缩进、统一换行、去尾空行后 sha256[:8] | 换命令红 |
| 动作引用 | `uses:` 的 `owner/repo` 与 ref | 换动作红 |
| 动作版本 | ref 必须是 40 位 hex，否则红 | 写成 `@v4` 红 |
| 动作参数 | `with:` 块，按 `key=value` 规范化、按键排序、去注释后 sha256[:8] | 换参数值红，换注释不红 |
| 矩阵值 | `strategy.matrix` 块，去注释、排序后 sha256[:8] | 增删一个解释器红 |
| 作业设置 | 作业级 `env:` / `if:` / `continue-on-error:`，去注释、排序后 sha256[:8] | `if: always()` 改掉红 |

读数（2026-12-09，第 70 轮）：18 个作业、124 行、87 个我们真跑的步、37 个动作步（37 个全钉
40 位 sha）、29 个 `with:` 块、2 个矩阵块（`test`、`trust-chain`）、4 个作业带设置。

## 没记什么，以及为什么

- **只覆盖 `ci.yml`。** 仓里还有 `pin-recompute`、`chase-nightly` 等工作流文件，它们的步、
  参数、矩阵**没有任何摘要**。不是忘了，是本轮选择先把一个文件的每一层做穿；扩到别的文件
  是另一件事，写在 `docs/` 里而不是含糊过去。
- **`runs-on:` 没进摘要。** 它换了机器就换了平台，属于「在哪跑」；当前的设置摘要是
  `env` / `if` / `continue-on-error` 三项，加 `runs-on` 是下一轮候选。
- **`needs:` 的图没进摘要。** 它与作业数量绑定，由 `tests/test_ci_verdict_job.py` 判
  （`verdict` 必须覆盖其它全部作业），不走这张表。
- **步骤内部的 `env:`、`working-directory:`、`timeout-minutes:` 没进摘要。** 它们属于步骤，
  但不在 `with:` / 正文里，所以现在只有名字与顺序。
- **注释不进摘要，这是刻意的。** 注释不是 CI 跑的东西；改注释动摘要属于噪声。第 70 轮把这件
  事统一成一个 `_strip_comment()`，并有一条测试专门改注释、要求所有摘要不动。
- **`with:` 里引用的 `${{ }}` 表达式只按文本记。** 表达式求出来的值（比如
  `needs` 里某个作业的结论）不在摘要里，也不该在——它每次 run 都可能不同。

## 怎么核对这一页

```
python tools/jobs_fixture_sidecar.py --check        # 8 份 jobs 载荷与各自的 sidecar 相符
python -m pytest tests/test_job_verdicts_fixtures.py -q   # 96 条
```

前者不联网：夹具在仓里，旁注写明它是哪个 run、多少字节、哪个 sha256。后者比对的是
「今天的工作流」与「载荷被取进来那天的工作流」——红的时候会指名第几步、哪个字段、两个值。
