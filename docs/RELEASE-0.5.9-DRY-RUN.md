# 0.5.9 发行件干跑（2026-12-04）：把"要发的东西"真的做出来、真的装进去、真的跑一遍

这一轮做的不是再读一遍竞品，而是把 04 那条红唯一的正解往前推一步：**把 0.5.9 的发行件做出来，装进一个干净环境，用它跑完 58 个 conformance 案例**。没有发布——发布是对外且不可逆的动作，要你点头。这里记的是"它已经就绪"。

## 一、仓库自己的门禁先过

```
python tools/check_release_readiness.py --version 0.5.9
READY: 0.5.9 - version strings agree, archive present, tag matches
```

这一条查的是 2026-11-24/25 连炸三次的那个坑：tag 切在代码与归档之前。现在 `pyproject.toml`、`uibc_core/__init__.py`、`server.json` 三处版本串一致，`conformance/uibc-conformance-0.5.9.zip` 在位。

## 二、构建 + twine 校验

```
python -m build --outdir /tmp/rel
twine check uibc_core-0.5.9-py3-none-any.whl uibc_core-0.5.9.tar.gz
```

| 文件 | 字节 | sha256（前 16） | twine |
|---|---|---|---|
| `uibc_core-0.5.9-py3-none-any.whl` | 311,883 | `1849229d26f3c3e6` | PASSED |
| `uibc_core-0.5.9.tar.gz` | 6,049,622 | `e3485365af8031c4` | PASSED |

轮内 65 个文件，**不带 `.github/`**（这也解释了 sdist 自检里那条 skip：打包不带 workflow 不是失败），也**不带 `conformance/manifest.json`**——语料是单独的归档（`conformance/uibc-conformance-0.5.9.zip`），随 release asset 走。

## 三、装进干净环境，用它跑完 58 例

```
python -m venv /tmp/relvenv
/tmp/relvenv/bin/pip install --no-deps uibc_core-0.5.9-py3-none-any.whl
```

- `import uibc_core` → `0.5.9`；`--no-deps` 能装能跑，说明**核验器在 import 期不依赖标准库之外的任何东西**。
- 用这个装好的轮子当核验器、用仓库里的语料当案例（这正是陌生人的形状：pip install + 解压语料）跑 `conformance/manifest.json` 的 **58 例**：**0 mismatches**。

这条读数的意义：不是"我们的核验器能跑自己的语料"（那当然），而是**从 0.5.9 的字节装出来的核验器，对同一套 58 例给出的判定与语料声明的判定逐条一致**——而且是在一个除了它自己什么都没有的环境里。

## 四、这对那条红意味着什么

04 的红是"0.5.8 读不了按 0.5.9 范围切的字节"。上面这件事说明：**0.5.9 的字节是齐的、装得上、跑得对**，所以"发布 0.5.9 让地板升到 0.5.9"这条路是可执行的，而不是一句愿望。

但它**仍然没被发布**：PyPI 上还是 0.5.8。所以现在状态是：

- 已经就绪：发行件 + 校验 + 干净环境实测（本文件）；
- 还没做：`gh release create v0.5.9` / `twine upload` / tag —— 这三步是对外动作，等你一句话。

## 五、不夸张的地方

- 我只在 **Linux / Python 3.12** 上验过安装与 58 例；Windows 与 macOS 的安装路径没测（CI 里有 `sdist-self-check`、`test-macos` 在管，但那是装源码树，不是装轮子）。
- 竞品轴这一轮**没有新读数**（昨天刚重读过，AAC 三源字节未变、四个上下文同行已记录）。
- 全量 pytest 仍未重跑；本轮只跑了 `check_release_readiness`、`twine check`、58 例一致性、以及封签自检。
