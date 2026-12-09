# 队列与取消：一个 run 的颜色，和它里面发生了什么

这一页只回答两个问题：**平台为什么把整个 run 涂成红**，以及**我们凭什么替一条没跑起来的腿说话**。

## 两个问题，两个答案

GitHub 给 run 的 `conclusion` 只取它最弱的一环：一个作业被取消，整个 run 就是 `failure`，即使没有任何作业 `failure`、没有任何步骤失败。第 70 轮的 run `48333622025` 就是这样：24 个作业里 20 success、3 skipped、1 cancelled（`test-macos`），载荷里那条腿的 `steps` 是空数组、`runner_name` 是空串，从入队到取消 914 秒。

所以我们不让一个词干两件事：

- **run 的颜色**是平台的读数，记在 `run` 段里，写清 `conclusion`、`red_jobs`、`not_judged_jobs`，以及二者是否一致（`agree` / `disagree` / `platform-only` / `unknown`）。
- **作业的判定**由 `tools/job_verdicts.py` 做，只分四种：green / declared-skip / not-judged / red。

`platform-only` 是这一轮新增的那一格：run 不是绿的，但一个作业都没红——颜色来自没跑起来的腿。把这一格说出来，比把 `failure` 和「有作业失败」混为一谈要好。

## 凭什么说「没跑起来」而不是「回归」

一条被取消、又从未分配过 runner 的作业，只对队列说话。判定它需要一个时间阈值：在窗口内取消，记 `not-judged`；超过窗口仍没有 runner，记 `red`。

这个阈值现在写在 `docs/queue-window.json`：

```json
{"schema": "uibc-queue-window/1", "window_seconds": 3600, "why": "...", "measured": [...]}
```

- `window_seconds` 必须同时被 `tools/job_verdicts.py` 读到，并与工具里那个回退常量对齐，否则 `tests/test_job_verdicts_run.py` 变红。
- `measured` 里的每一次实测都必须落在窗口内，否则说明这个数字比实测宽，却没说明为什么。
- 两次实测：`48158889935` 排队 900 秒、`48333622025` 排队 914 秒，均被取消且 `runner_name` 为空。

窗口是可以传的参数，不是世界的属性：同一条 914 秒的记录，`window=800` 时判红、`window=1000` 时判「判不了」。这条差别本身有测试，所以「改阈值会改判定」不再是口头的。

## 这一页不管什么

- 不管**日志**。作业日志要跨域授权，至今没有一次直读成功；本页只用 `/actions/runs/<id>/jobs` 的作业表。
- 不管**并发取消造成的自我打断**。本仓没有 `concurrency` 块，也就没有 `cancel-in-progress`；别处的这种做法会让一次 run 的颜色在代码没变时改变，本页不评价它，只把它记进竞品读数。
- 不管**步骤级超时**。`timeout-minutes` 只在两个作业上有值，队列时长与步骤时长不是一件事。

## 怎么核对

```
python tools/job_verdicts.py <jobs.json> --declare-from docs/volatile-jobs.json \
    --ignore verdict --run-conclusion failure
```

退出码不因 `--run-conclusion` 改变：0 全绿、3 判不了、1 有红。run 的结论只是一句话，不参与定价，因为平台的红色和作业的红色本来就不同价。
