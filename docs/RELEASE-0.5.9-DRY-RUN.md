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

## 五、Windows 上再装一次（并在这里逮到一个真缺陷）

同一套字节转到 Windows 10（10.0.19045）重来一遍：

- 下载的轮子 sha256 前 16 位仍是 `1849229d26f3c3e6`、311,883 字节——传输没有改动字节。
- `py -3.12 -m venv` + `pip install --no-deps --no-index <wheel>`，venv 里除了 `pip` 只有 `uibc-core 0.5.9`；`import uibc_core` 的路径落在 `site-packages`（第一次读成仓库目录里的同名包，是因为 shell 还停在检出目录——重跑改到 `C:\` 才作数）。
- 用这个装好的 `uibc.exe` 当核验器，语料用归档解出来的 58 例：**strict 58/58**（`--strict-verdict --require-all-checks`）。

**但回执写错了来源。** 那份回执的 `command` 字段明明记的是 `D:/tmp/winvenv/Scripts/uibc.exe`，`verifier_source` 却写「bundled with the archive」，`verifier_version` 写「not the reference verifier (version not probed)」。原因两条：回执问的是"归档里有没有核验器"，而不是"这一跑用的是哪个命令"；版本探测找的是带空格的 `uibc `，`uibc.exe` 对不上。

这条错的性质值得说清楚——它不是格式不整齐，而是**把"箱子里装着核验器"记成了"这一跑用的是箱子里的那个"**，两份回执并排看会读成"不需要安装"的证据。已改：`tools/conformance_bundle_run.py` 新增 `names_the_archive` / `verifier_source` / `_names_our_verifier`，回执按实际命令记来源，版本直接问命令本身（`uibc.exe --version`）；配套测试在 `tests/test_run_receipt_names_the_verifier_used.py`，另有旧测试里一句本来就不成立的断言（把一个临时目录里的桩说成"装在这个 Python 里"）一并改成实际措辞。

**没改的**：`conformance/uibc-conformance-0.5.9.zip` 里带的那份 `run.py` 仍是修前的字节。那份归档有 pin（`75744012…`，469,868 字节），pin 一旦立起来就不该被重写；新的 runner 走下一个归档版本。

## 六、不夸张的地方

- 安装与 58 例已在 **Linux / Python 3.12** 与 **Windows 10 / Python 3.12.10** 上各验一次；macOS 未验（CI 里的 `test-macos` 跑的是源码树，不是装轮子）。
- 竞品轴这一轮**没有新读数**（昨天刚重读过，AAC 三源字节未变、四个上下文同行已记录）。
- 全量 pytest 仍未重跑；本轮只跑了 `check_release_readiness`、`twine check`、58 例一致性、封签自检与改动相关的 7 条测试。
