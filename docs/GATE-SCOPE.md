# 门看见的是提案，还是落地的那一笔

`tools/check_workflow_scope.py` 回答一个问题：**这个工作流会不会自动在 main 变成的那棵树上跑？**

## 为什么问这个

2026-12-10 的实测：`.github/workflows/dco.yml` 只听 `pull_request`。#850 合并时被 squash 成一条新提交、新消息，`Signed-off-by:` 一条都没留下，而 PR 上 28 项检查全绿。随后用仓库自己的判器量已发布的历史：

```
python3 tools/check_dco.py b1aabd9d..1061b3ab
DCO: 2 commit(s) checked, 1 signed, 1 unsigned
```

判器没错，红的是「谁在什么时候跑它」。提案通过不等于落地通过：squash 会重写提交与消息，任何只在提案上跑的规则都可能被合并本身弄坏，而没有任何东西回头再判一次。

## 规则（写在工具里，不写在人脑里）

- **看得见落地**：有 `push` 且分支过滤覆盖默认分支（完全不带 `branches` 也算覆盖），或有 `schedule`（它跑在默认分支的尖端，可能晚一天，但判的是落地的东西）。
- **需要别的东西先发生**：只 `pull_request`（判提案）、只 `workflow_dispatch`（等人按按钮）、只 `workflow_call` / `workflow_run`。
- **读不懂就是没看见**：触发块解析失败的文件归为 unreadable，算红——一个被跳过的文件是一个没人判的文件。

`workflow_dispatch` 不算的理由要单说：它确实会在 main 上跑，但只在有人按的时候跑；任何一次合并都不触发它，所以合并这一笔仍然没人判。

## 例外必须写下来

`docs/workflow-scope-dispositions.json` 里每条 `keep` 写明：这个工作流为什么不需要自己看见落地。理由过期（该工作流现在也看落地了）与没有理由一样是红的（退出码 8）。当前两条：

| 文件 | 为什么它可以不看落地 |
|---|---|
| `trusted-verify.yml` | 判器是 base 树的代码，必须拿 PR 声称的 base 去装；push 上没有「另一侧」可独立取出，改成在落地提交上跑就是让它给自己打分 |
| `one-click.yml` | 手动演示按钮，不是门；让它自动跑会把「某人点了按钮」伪装成「main 上这一版通过」 |

## 当前读数

```
21 workflows: 19 see what lands on main, 2 need something else first
SCOPE OK: every workflow that does not see the landing says why (2 keep, reasons set 2026-12-10)
```

19 与 2 都在这里，没有把「没有被漏掉的门」和「没有门需要解释」印成同一句话。

## 它不做什么

它不问这个工作流**判得对不对**，也不问它是不是必需检查。它只问：main 变成的那棵树，有没有东西自动去判。`lint` 与 `dco` 至今不在四个必需 contexts 里，红了拦不住合并——那是分支保护设置的事，不是这个工具的事。
