# Spec: a third-language runner, written outside this repository

This repository ships two runners for its own judgment — Python and JavaScript.
A third implementation written in Rust, Java, Go or C# would be worth more than
either, for two reasons: it cannot share our bugs, and its author has no stake
in our claims. That makes it **evidence**, not decoration.

This machine has neither `go`, `cargo`, `rustc`, `java` nor `dotnet`, so the
spec and the acceptance harness come first and the implementation comes second.
`uibc_core/foreign_runner.py` is that harness; it runs today against stand-ins
so that the contract is proven before anyone is asked to satisfy it.

## English (normative)

### The contract, in full

A runner is **any command** that satisfies the following. Nothing else is
assumed about the language, the build system, or the file layout.

1. **Invocation.** The command is called once per vector, in a fresh working
   directory, with exactly one extra argument: the path to a `request.json`.
   A `{request}` placeholder in the command string is replaced by that path.
   Because the working directory is a fresh temporary directory, the command
   must use **absolute** paths for its own files; a relative script path will not
   be found, and that is a defect in the command line, not in the harness.
2. **Input.** `request.json` is a single UTF-8 JSON object. For the mechanics
   vectors it holds `{"a": int, "b": int, "expect": int | null}`.
3. **Rule.** Answer `pass` when `a + b == expect` and `expect` is not null; `fail`
   with reason code `sum-mismatch` when `a + b != expect`; `unknown` with reason
   code `sum-unknown` when `expect` is null. The rule is stated here so a runner
   **computes** it; the harness derives the expected answer independently and
   never reads it out of the vector.
4. **Output.** Exactly **one** JSON line on stdout, and nothing else on stdout:
   `{"verdict": "pass|fail|unknown", "reasons": ["code", ...]}`. Diagnostics go
   to stderr.
5. **Exit code.** 0 on success. Non-zero means the vector failed to run, and
   that is recorded as a defect, not as a verdict.
6. **Determinism.** Two runs on the same request must produce **byte-identical**
   stdout. Timestamps, nonces, key order changes, or map iteration order are
   defects, not style.
7. **Offline and stateless.** No network access, no reading of files outside the
   working directory, no environment variables beyond `PATH`/`LANG`/`LC_ALL`
   (and `SYSTEMROOT` on Windows). The harness scrubs the environment and passes
   nothing else.
8. **Timeout.** Ten seconds per vector. Exceeding it is a defect.
9. **Three values are mandatory.** Collapsing `unknown` into `fail` is the
   single most common wrong answer; a runner that does it is refused even though
   it "mostly works".

### Acceptance, as the harness computes it

| check | meaning |
|---|---|
| `exec:<id>` | the command launched and exited 0 |
| `deterministic:<id>` | the two runs were byte-identical |
| `verdict:<id>` | the verdict matched the rule |
| `reasons:<id>` | the reason codes matched exactly — no extra codes, no prose |

Any `fail` → `BLOCKED`. Any `unknown` (cannot launch, crash, timeout, malformed
line, verdict outside the three values) → `BLOCKED`. All pass → `READY`.

```
python tools/check_foreign_runner.py --command 'cargo run --release -- {request}'
python tools/check_foreign_runner.py --command 'java -jar runner.jar {request}'
```

### What acceptance here does **not** establish

- It does not establish judgment parity against the conformance corpus. That is
  a separate step with real cases and real expected verdicts, and it is not
  claimed by this harness.
- It does not establish that the author is independent. That is a matter of the
  author's written statement and of who else can reproduce the build; the
  harness cannot see it, and pretending otherwise would be the same mistake as
  calling a self-run "outsider evidence".

### What the author must submit

1. the runner source, build instructions and the exact command line;
2. a `RUNNER-NOTES.md` stating the language, version, and every place where the
   implementation departed from this spec and why;
3. one recorded transcript of `tools/check_foreign_runner.py` on their machine,
   with the machine's `uname`/`os-release` output;
4. a statement of independence: who they are, and whether they have read our
   implementation or only this spec.

## 中文

### 为什么要一个别人写的第三语言 runner

本仓已有 Python 与 JavaScript 两个 runner。第三个用 Rust/Java/Go/C# 实现的价值高于前两个：它不会共享我们的缺陷，作者也不在我们的主张里有利益。这样的东西才是**证据**，不是装饰。

本机没有 `go`/`cargo`/`rustc`/`java`/`dotnet`，所以先出规格与验收台，再等人实现。`uibc_core/foreign_runner.py` 就是这个验收台，它今天就能对着替身实现跑，**在要求别人满足契约之前先证明契约本身可判**。

### 契约（九条）

1. **调用**：每个向量调用一次，工作目录是全新的，只多给一个参数——`request.json` 的路径（命令串里的 `{request}` 会被替换）。
2. **输入**：单个 UTF-8 JSON 对象；机制向量里是 `{"a": int, "b": int, "expect": int | null}`。
3. **规则**：`a + b == expect` 且 `expect` 非空 → `pass`；不等 → `fail`，理由码 `sum-mismatch`；`expect` 为空 → `unknown`，理由码 `sum-unknown`。规则写在这里，是要 runner **算**出来；验收台独立推导期望值，**从不从向量里读答案**。
4. **输出**：stdout 上**只有一行** JSON：`{"verdict": "pass|fail|unknown", "reasons": ["code", ...]}`。诊断信息走 stderr。
5. **退出码**：成功为 0；非 0 表示这条向量没跑成，记为缺陷，不是判定。
6. **确定性**：同一请求跑两次，stdout **逐字节相同**。时间戳、随机数、键序变化、map 迭代序，都是缺陷，不是风格。
7. **离线无状态**：不联网、不读工作目录以外的文件、除 `PATH`/`LANG`/`LC_ALL`（Windows 另加 `SYSTEMROOT`）外不读环境变量。验收台会清空环境，别指望拿到别的东西。
8. **超时**：每条向量 10 秒，超出即缺陷。
9. **三值必须保住**：把 `unknown` 塌成 `fail` 是最常见的错答；这样的 runner 即使"大体能用"也被拒。

### 验收怎么算

`exec`（能启动且退出 0）、`deterministic`（两次逐字节相同）、`verdict`（与规则一致）、`reasons`（理由码完全一致，不多不少、不是散文）。任一 `fail` → `BLOCKED`；任一 `unknown`（启动不了、崩溃、超时、多行输出、判定不在三值内）→ `BLOCKED`；全过 → `READY`。

### 这里的验收**不能**证明什么

- **不能**证明与一致性语料的判定对齐。那是另一步，要真用例与真期望值，这台机器不声称。
- **不能**证明作者是独立的。那是作者的书面声明与"还有谁能复现这次构建"的事；验收台看不见，硬说看得见，就等于把自己跑出来的东西叫外人证据——本仓明令禁止的正是这个。

### 提交物

1. runner 源码、构建说明、确切命令行；
2. `RUNNER-NOTES.md`：语言、版本、每一处偏离本规格的地方与原因；
3. 一份在作者机器上跑 `tools/check_foreign_runner.py` 的记录，附该机 `uname`/`os-release` 输出；
4. 独立性声明：作者是谁、读的是本规格还是我们的实现。
