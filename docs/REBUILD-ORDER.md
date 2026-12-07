# Eleven documents, one order, and the peers who already had this gate

## The three reds that were the same red

| date | red | the one line that was missing |
|---|---|---|
| 2026-12-06 | `trust-chain` ×4 | the standing page was rebuilt **before** the merge that moved its numbers (`test_functions 3675 → 3682`) |
| 2026-12-07 | `second-implementation` | the file inventory was written **before** the new document was staged |
| 2026-12-07 | `test`, `test-with-extras`, `sdist-self-check` | the corpus ledger was not rebuilt after a document moved the digest it records |

Each was fixed by remembering one more step, and each fix left the next one possible.
The defect is not the three misses: it is that the order lived in prose.

## The command

```
python3 tools/rebuild.py --all      # rebuild all eleven, in order, stop on failure
python3 tools/rebuild.py --check    # assert nothing is stale; exit 1 and name the line
```

Two rules the order encodes, which is why it is not alphabetical:

- the corpus ledger (`foreign_to_product`) runs **after** every other writer, because
  it records a digest of what they wrote;
- the file inventory runs **after** files are staged, because it compares against
  `git ls-files`.

A step that exits 3 is this repository's "cannot judge here" (a missing library, a
host that has one of four interpreters). It is printed as `blocked`, and a blocked
step is not green: a check that could not read the bytes did not find them right.

`--check` names the line, not just the file:

```
stale at line 3: in file '…3692 个用例…', fresh '…3682 个用例…'
```

## What the peers do

Measured 2026-12-07 by fetching every workflow file in each repository's
`.github/workflows` and searching for a job that fails when a build changes tracked
files (`git diff --exit-code`, `git diff-index --quiet`, `git status --porcelain`,
`go generate`/`make generate`/`make codegen` followed by a diff).

| repository | workflows scanned | with such a guard | the line |
|---|---|---|---|
| action-state-group/agent-action-capsule | 19 | **5** | `git status --porcelain` ×4, `git diff --exit-code` ×1 |
| sigstore/rekor | 9 | 2 | `Ensure no files were modified as a result of the build` → `git diff-index --quiet HEAD --` |
| aquasecurity/trivy | 21 | 2 | `git status --porcelain` |
| sigstore/cosign | 17 | 0 | — |
| slsa-framework/slsa-verifier | 14 | 0 | — |
| in-toto/in-toto | 3 | 0 | — |
| **this repository, before today** | 21 | **0** | — |
| **this repository, after today** | 22 | **1** (`generated-in-sync`) | `python tools/rebuild.py --check` |

The nearest peer holds this gate in five workflows; this repository held none, and
three rounds of red are what its absence costs. That is the whole finding.

Two honest qualifications, because a table like this invites overclaiming:

- the peer's `git status --porcelain` is **broader** than ours — it also catches an
  untracked file nobody declared — and **less specific**: it says "something
  changed", never which document, at which line, or which tool owns it. Our gate
  regenerates the eleven documents with the tools that produce them and compares
  content; when it fails it names the line.
- counting workflows is a proxy for a practice, not proof that any particular gate
  has ever fired. What is proven for ours is the step beside it: the job breaks one
  line of `docs/EVIDENCE-INDEX.md`, requires `rebuild.py --check` to fail, restores
  the file and requires it to pass. A gate nobody has seen fail is decoration.

## What this tool does not do

- It does not make the tree green. Three tests remain red on this branch (the two
  version-claim tests and one receipt-ordering test), and `trusted-verify` remains
  red for the reason in `docs/PR-CI-FIRST-READING.md`.
- It does not decide the order for a new document. A twelfth generated file has to
  be added to both `WRITERS` and `CHECKS`, and the order test will then hold it.
- It does not touch the OTS anchor. `--stamp` seals a fresh pending proof; turning
  that into a Bitcoin-attested one is still a separate, daily, network job.

## A rule the fixed order cannot satisfy, learned by watching it fail

Measured 2026-12-07 on the merge of `main@f8d5f726` into this branch. After the merge
`rebuild.py --all` reported OK and `--check` reported OK, and
`tests/test_outsider_rerun.py::test_a_delivery_difference_is_named_and_not_called_a_blood_edit`
failed with `.github/workflows/build-provenance.yml: receipt d6e70d71 now 9e86ec8b`.

The receipt is not built from the working tree. `outsider_rerun --run` archives
**HEAD** and hashes the blobs, because its `delivery` channel is `commit` - so before
the merge commit existed, the receipt described the tree *before* the merge, and every
generated writer that ran afterwards kept describing that older commit. The manifest
then aged into something the checker could still call current, because the checker
compares against the working tree, not against the commit the receipt names.

So the order is not a single pass. `--all` must run, then a commit must exist, then
`--all` again so the receipt describes the commit that will hold it, then that second
state is committed. Found by running the tool, not by reading it.

## Why the rule has three steps and not two, measured again 2026-12-07

The paragraph above says `--all`, commit, `--all`, commit. It is easy to read that as
"two rebuilds around one commit" and commit the content and the receipt together,
which is what happened while moving the ci job: a single `--all`, one commit holding
both the rewritten documents and the receipt, and `--check` answered `stale: receipt`
with `receipt describes tree c601538bf0aa but this tree hashes to e35ecb1fb81e`.

The mechanism is in `commit_blobs()`: `--run` reads every tracked file out of
**HEAD blobs** (`git ls-tree` + `git cat-file`), never off the disk, because a CI
checkout legitimately carries files a developer did not commit. So a receipt stamped
while the regenerated documents are still uncommitted describes the commit *before*
them, by construction. It cannot be fixed by running `--all` twice in a row on the
same HEAD.

The sequence that satisfies it:

1. write: `--all` (the writers change documents on disk);
2. commit the documents, so they exist as blobs in HEAD;
3. stamp: `--all` again, so the receipt hashes those blobs;
4. commit the receipt and the board it renders;
5. `--check` is the proof, and it is allowed to say the receipt names the parent
   commit (that is what step 4 does).

Step 2 is the one that is easy to skip when the run also produces the receipt in a
single pass. Skipping it is not a race and not flakiness: the receipt is *correct*
about the commit it names, and the commit it names is the wrong one.

## The step that only appears when files are added, 2026-12-07 (same day, second lesson)

The five-step sequence above is right and was not enough on the commit that added
`docs/CONTROLS.md`, its test and the `Makefile`. After write → commit → stamp → commit,
`--check` still said `receipt describes tree a3fb2363be91 but this tree hashes to
0a90fb1a178e`, `file count moved: receipt 3793, tree 3798`.

Reason: the receipt's file list is HEAD's file list, and HEAD at stamp time does not
yet hold the five files the receipt writes or will write (the receipt itself, its `.ots`,
the board, and the two files the inventory and ledger steps rewrite). When the tree gains
new paths, the gap is visible as a count; when it does not, the counts happen to agree
and one stamp looks sufficient.

So: **a commit that adds tracked paths needs one extra stamp pass** - stamp, commit,
stamp again, commit. Cheaper than reasoning about it: run `rebuild.py --check` after the
reseal commit, and if it names `file count moved`, stamp once more. Two consecutive
`--check`s that agree is the real finish line, not one.

## If you do not know what to do next

`make reseal-plan` (or `python3 tools/rebuild.py --plan`) prints the three steps, the
head it is planning from, which steps are stale right now, and which artefacts would
change - and writes nothing. It is safe to run on a stale tree, a dirty tree, or a tree
midway through a reseal, which is exactly when it gets used. `tests/test_rebuild_plan.py`
asserts that it stays silent about writing and that it leaves the working tree untouched;
a command you reach for when confused must not change the thing you are confused about.

`--plan --json` is the same plan for a script: `head`, `ok`, `stale`, `blocked`,
`would_change`, the three steps, and `writes: false` stated rather than implied. The two
renderings are held to each other by `tests/test_rebuild_plan_json.py`: `stale` is
non-empty exactly when `--check` is not ok, and the head and stale lists in the text and
in the json must be the same lists. Two renderings of one state is how a project acquires
two truths, and the one that is wrong is always the one you read.

## 合并时的处置：生成件冲突不是冲突

2026-12-07 实测：本分支每轮重封的五个文件，`main` 的 #755 也重封了同样五个，于是 PR 变 `dirty`，`changed_files` 1267，而代码一行分歧都没有。

处置不是手工编辑（那等于手写一份回执，正是回执要防的事），而是：

```
git checkout --theirs -- <冲突的生成件>
git add -A && git commit -m "merge: take the incoming copies, then reseal"
make reseal
make check     # 两遍
```

`tools/conflict_policy.py --check` 把这件事变成判决：**冲突文件全在 `rebuild.py` 的 `WRITERS` 清单里 → 退出 0 并打印 `make reseal`；只要有一个不在 → 退出 1，且明确说「这个要人来定」。** 清单是 `import rebuild` 读的，不是抄的第二份。

本仓有 13 个这样的文件。六家竞品里没有一家用合并驱动（`.gitattributes` 的 `merge=`）保护自己的生成件，也没有一家把生成件排除出版本库——所以这条冲突类别对所有人都是敞开的，只是大多数量小到没撞上。
