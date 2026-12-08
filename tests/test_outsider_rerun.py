"""The outsider receipt has to be a witness, not a souvenir.

Contracts:

1. the tree digest is stable and excludes the two files the tool writes;
2. the environment handed to the steps carries no credentials;
3. the receipt validates against the current tree;
4. a single edited byte anywhere in the tree breaks the match - the digest is
   not decorative;
5. the copy the steps run in has no `.git`, so nothing can be resolved from the
   author's history.
6. the receipt answers *why* a tree moved: a rename changes the strict digest
   but not the content digest, and `--check` then says `NAMES-ONLY` instead of
   blaming the repository for an extractor's mojibake.
"""

import importlib.util
import json
import os
import pathlib
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FULL_TREE_MARKERS = ("CHANGELOG.md", "docs/COMPETITOR-GATE-PARITY.md", "tools/mutation_gate.py")


def _require_full_tree():
    """A receipt describes the source tree, not an sdist.

    The packaging job runs these tests inside an extracted sdist, which carries
    less than a clone. There the receipt can never match by design, so say so
    instead of reporting a broken tree.
    """
    missing = [m for m in FULL_TREE_MARKERS if not os.path.exists(os.path.join(ROOT, m))]
    if missing:
        import pytest as _pytest
        _pytest.skip("not the full source tree, missing " + ", ".join(missing))


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location(
        "outsider_rerun", os.path.join(ROOT, "tools", "outsider_rerun.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_digest_is_stable_and_ignores_its_own_output(tool):
    _require_full_tree()
    a = tool.tree_digest(ROOT)
    b = tool.tree_digest(ROOT)
    assert a == b
    assert a[1] > 1000            # a real tree, not an empty walk
    for rel in tool.GENERATED:
        assert rel.startswith("docs/")


def test_clean_environment_carries_no_credentials(tool):
    env = tool.clean_env()
    banned = {"GPAT", "GH_TOKEN", "GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY"}
    assert not (banned & set(env))
    for key in env:
        assert key in tool.ENV_KEEP or key in tool.PINNED, key


def test_clean_environment_pins_the_nondeterministic_knobs(tool):
    env = tool.clean_env()
    # Every key that is set rather than inherited must be pinned to a stated value,
    # otherwise the same tree can pass on one machine and fail on the next.
    assert env["PYTHONHASHSEED"] == "0"
    assert env["PYTHONNOUSERSITE"] == "1"
    assert env["PYTHONPATH"] == ""
    assert env["PYTHONUTF8"] == "1"
    assert set(tool.PINNED) == {"PYTHONUTF8", "PYTHONHASHSEED", "PYTHONNOUSERSITE", "PYTHONPATH"}


def test_receipt_matches_this_tree(tool):
    _require_full_tree()
    assert tool.check() == 0


def test_one_edited_byte_breaks_the_match(tool, tmp_path):
    _require_full_tree()
    receipt = json.load(open(tool.RECEIPT, encoding="utf-8"))
    copy = tmp_path / "repo"
    tool.copy_tree(str(copy))
    victim = copy / "CHANGELOG.md"
    text = victim.read_text(encoding="utf-8")
    victim.write_text(text + "\n<!-- one extra line -->\n", encoding="utf-8")
    digest, _ = tool.tree_digest(str(copy))
    assert digest != receipt["tree_sha256"]


def test_copy_has_no_history(tool, tmp_path):
    _require_full_tree()
    copy = tmp_path / "repo"
    tool.copy_tree(str(copy))
    assert not (copy / ".git").exists()
    assert (copy / "tools" / "mutation_gate.py").exists()
    assert not (copy / "__pycache__").exists()


def test_content_digest_ignores_names(tool, tmp_path):
    """A rename must move the strict digest and leave the content digest alone.

    Built on a synthetic tree on purpose. Copying the real tree is not a safe
    way to test this: a suite run leaves untracked files behind, the source is
    read through `git ls-files` while a copy is read by walking, so the two
    listings can legitimately differ and the assertion would test the runner's
    leftovers rather than the digest.
    """
    t = tmp_path / "t"
    (t / "a").mkdir(parents=True)
    (t / "a" / "one.txt").write_text("one\n", encoding="utf-8")
    (t / "a" / "two.md").write_text("two\n", encoding="utf-8")

    tree1, n1 = tool.tree_digest(str(t))
    content1, c1 = tool.content_digest(str(t))
    (t / "a" / "one.txt").rename(t / "a" / "one-renamed.txt")
    tree2, n2 = tool.tree_digest(str(t))
    content2, c2 = tool.content_digest(str(t))

    assert (tree1, n1) != (tree2, n2)
    assert (content1, c1) == (content2, c2)


def test_names_only_mismatch_is_named_as_such(tool, tmp_path, monkeypatch, capsys):
    """A receipt whose strict digest is stale but whose bytes match says NAMES-ONLY.

    Built on a synthetic tree, like the rename test beside it: the assertion is
    about the order the checker asks its questions in, not about this checkout.

    The real tree cannot answer it honestly. A receipt sealed from the commit
    carries the stored blobs; a clone carries the checkout, and `.gitattributes`
    (`* text=auto eol=lf`) rewrites every text blob that was stored with CRLF.
    So a clone's `content_sha256` differs from the receipt's while
    `content_lf_sha256` agrees - the checker reaches DELIVERY on the folded axis
    before it ever compares bytes, and the verdict is 0. That is the correct
    verdict for a clone (the bytes are the same file, delivered another way), and
    the old version of this test asserted 2 on that same tree and went red on
    main for exactly this reason (CI 47878030982).
    """
    t = tmp_path / "t"
    (t / "a").mkdir(parents=True)
    (t / "a" / "one.txt").write_text("one\n", encoding="utf-8")
    content, _ = tool.content_digest(str(t))
    lf, _ = tool.content_lf_digest(str(t))
    forged = {
        "tree_sha256": "0" * 64,
        "content_sha256": content,
        "content_lf_sha256": lf,
        "delivery": "commit",
        # This test came from main (#761), where a receipt could say its channel was
        # `commit` and name no commit. This branch added the rule that such a receipt is
        # refused before any digest is compared, so the fixture names a commit the
        # synthetic tree cannot resolve - which the checker reports as "not judgeable"
        # rather than "wrong". Without the field the test would measure the newer
        # refusal, not the ladder it was written for.
        "commit": {"sha": "0" * 40, "tree": "0" * 40},
        "files_hashed": 1,
    }
    path = tmp_path / "receipt.json"
    path.write_text(json.dumps(forged), encoding="utf-8")
    monkeypatch.setattr(tool, "HERE", str(t))
    monkeypatch.setattr(tool, "RECEIPT", str(path))
    rc = tool.check()
    out = capsys.readouterr().out
    assert rc == 2, rc
    assert "NAMES-ONLY" in out
    assert "HOW TO FIX" in out


def test_a_real_byte_move_is_not_excused_as_names(tool, tmp_path, monkeypatch, capsys):
    """Editing a file must degrade to CONTENT, never be waved through as NAMES-ONLY."""
    _require_full_tree()
    receipt = json.load(open(tool.RECEIPT, encoding="utf-8"))
    copy = tmp_path / "repo"
    tool.copy_tree(str(copy))
    victim = copy / "CHANGELOG.md"
    victim.write_text(victim.read_text(encoding="utf-8") + "\n<!-- edited -->\n", encoding="utf-8")
    monkeypatch.setattr(tool, "HERE", str(copy))
    rc = tool.check()
    out = capsys.readouterr().out
    assert rc == 1, rc
    assert "CONTENT" in out
    assert "NAMES-ONLY" not in out
    assert receipt["content_sha256"] != tool.content_digest(str(copy))[0]


def test_line_endings_are_their_own_condition(tool, tmp_path):
    """CRLF and LF of the same text: content digest moves, the folded one does not."""
    t = tmp_path / "t"
    (t / "a").mkdir(parents=True)
    (t / "a" / "one.txt").write_bytes(b"one\r\ntwo\r\n")
    content_crlf, _ = tool.content_digest(str(t))
    lf_crlf, _ = tool.content_lf_digest(str(t))
    (t / "a" / "one.txt").write_bytes(b"one\ntwo\n")
    content_lf, _ = tool.content_digest(str(t))
    lf_lf, _ = tool.content_lf_digest(str(t))
    assert content_crlf != content_lf          # a byte moved
    assert lf_crlf == lf_lf                     # but only line endings moved


def test_a_delivery_difference_is_named_and_not_called_a_blood_edit(tool, tmp_path, monkeypatch, capsys):
    """Archive bytes vs checkout bytes: same commit, two channels.

    This repository stores some blobs with CRLF while `.gitattributes` says
    `text=auto eol=lf`, so a tarball and a clone hand you different bytes for the
    same commit. A tree that differs only that way must be reported as DELIVERY
    MATCH, not as an edit - and the strict digest must still not match.
    """
    _require_full_tree()
    receipt = json.load(open(tool.RECEIPT, encoding="utf-8"))
    copy = tmp_path / "repo"
    tool.copy_tree(str(copy))
    # Search the tree for a stored blob that still carries CRLF instead of naming
    # three files and hoping. Measured 2026-12-07: on a tarball of main neither
    # CHANGELOG.md nor README.md carries CRLF in its first 4 KiB, so the list
    # always skipped and the assertion below never ran anywhere -- a test that
    # names a condition and then never reaches it.
    victim = None
    for root, dirs, names in os.walk(str(copy)):
        dirs[:] = sorted(d for d in dirs if d not in (".git", "__pycache__", ".pytest_cache"))
        for name in sorted(names):
            cand = pathlib.Path(root) / name
            try:
                head = cand.read_bytes()[:4096]
            except OSError:
                continue
            if b"\r\n" in head:
                victim = cand
                break
        if victim is not None:
            break
    if victim is None:
        pytest.skip("no CRLF blob in this extraction; nothing to fold")
    victim.write_bytes(victim.read_bytes().replace(b"\r\n", b"\n"))
    monkeypatch.setattr(tool, "HERE", str(copy))
    rc = tool.check()
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "DELIVERY MATCH" in out
    assert receipt["tree_sha256"] != tool.tree_digest(str(copy))[0]


def test_without_git_the_commit_view_is_absent(tool, tmp_path):
    """No `.git`: the tool must say so and fall back, not guess."""
    t = tmp_path / "t"
    (t / "a").mkdir(parents=True)
    (t / "a" / "one.txt").write_text("one\n", encoding="utf-8")
    assert tool.commit_blobs(str(t)) is None
    views = tool.all_digests(str(t))
    assert [v[0] for v in views] == ["disk"]
    assert views[0][1][3] == 1

def test_a_stale_receipt_is_named_not_compared(tool, tmp_path, monkeypatch, capsys):
    """A receipt from an older release carries the strict digest only.

    It cannot answer for line endings or for the channel it came from, so it
    must be refused by name instead of being compared and quietly accepted.
    """
    legacy = {"tree_sha256": "0" * 64, "files_hashed": 1, "generated_at": "2026-01-01T00:00:00Z",
              "steps": [], "ok": True}
    path = tmp_path / "receipt.json"
    path.write_text(json.dumps(legacy), encoding="utf-8")
    monkeypatch.setattr(tool, "RECEIPT", str(path))
    assert tool.check() == 1
    out = capsys.readouterr().out
    assert "STALE RECEIPT" in out
    assert "content_lf_sha256" in out and "delivery" in out


def test_scratch_outside_the_inventory_does_not_move_the_digest(tool, tmp_path):
    """A test run materialises `benchmark/corpus/`; the receipt must not notice.

    The membership comes from the published inventory, not from whatever happens
    to be on this disk, so a scratch directory a clone would never hold cannot
    change the number a stranger computes.
    """
    root = tmp_path / "tree"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "TRACKED-FILES.txt").write_text("a.txt\ndocs/TRACKED-FILES.txt\n",
                                                    encoding="utf-8")
    (root / "a.txt").write_text("one\n", encoding="utf-8")
    before = tool.tree_digest(str(root))
    (root / "benchmark" / "corpus" / "cases" / "M01").mkdir(parents=True)
    (root / "benchmark" / "corpus" / "cases" / "M01" / "manifest.json").write_text(
        "{}", encoding="utf-8")
    after = tool.tree_digest(str(root))
    assert before == after
    assert before[1] == 2                     # a.txt plus the inventory itself, nothing else


def test_a_listed_path_that_is_gone_is_named(tool, tmp_path, monkeypatch, capsys):
    """The inventory is a claim about a tree; a gap must be reported, not ignored."""
    root = tmp_path / "tree"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "TRACKED-FILES.txt").write_text("gone.txt\n", encoding="utf-8")
    monkeypatch.setattr(tool, "HERE", str(root))
    assert tool.check_inventory() == 1
    out = capsys.readouterr().out
    assert "listed but absent: gone.txt" in out

def test_receipt_carries_a_per_file_manifest(tool):
    """Each file's hash is in the receipt, so a mismatch can name the file."""
    _require_full_tree()
    receipt = json.load(open(tool.RECEIPT, encoding="utf-8"))
    entries, sha = tool.read_manifest(tool.HERE)
    assert entries is not None
    ref = receipt["files_manifest"]
    assert len(entries) == receipt["files_hashed"] == ref["entries"]
    assert sha == ref["sha256"]
    assert ref["path"] == tool.MANIFEST
    bad = [k for k, v in entries.items() if len(v) != 64 or v.lower() != v]
    assert not bad, bad[:3]
    for rel in tool.GENERATED:
        assert rel not in entries


def test_one_moved_byte_is_named(tool, tmp_path, monkeypatch, capsys):
    """The receipt says wwwich file, not just "something moved"."""
    root = tmp_path / "tree"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "TRACKED-FILES.txt").write_text(
        "a.txt\nb.txt\ndocs/TRACKED-FILES.txt\n", encoding="utf-8")
    (root / "a.txt").write_text("one\n", encoding="utf-8")
    (root / "b.txt").write_text("two\n", encoding="utf-8")
    monkeypatch.setattr(tool, "HERE", str(root))
    monkeypatch.setattr(tool, "RECEIPT", str(root / "receipt.json"))
    monkeypatch.setattr(tool, "PAGE", str(root / "page.md"))
    digest = tool.tree_digest(str(root))
    content = tool.content_digest(str(root))
    steps = [{"step": n, "cmd": " ".join(a), "rc": 0, "ok": True, "seconds": 0.0}
             for n, a, _expect in tool.STEPS]
    tool.write_receipt(digest[0], digest[1], steps, content=content[0],
                       content_files=content[1],
                       content_lf=tool.content_lf_digest(str(root))[0],
                       delivery="archive", files_manifest=tool.file_manifest(str(root)))
    capsys.readouterr()
    (root / "a.txt").write_text("one!\n", encoding="utf-8")
    assert tool.check() == 1
    out = capsys.readouterr().out
    assert "DRIFT a.txt" in out
    assert "DRIFT b.txt" not in out

def test_an_edited_manifest_file_is_caught(tool, tmp_path, monkeypatch, capsys):
    """The manifest is a witness too: editing it must not pass."""
    root = tmp_path / "tree"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "TRACKED-FILES.txt").write_text("a.txt\ndocs/TRACKED-FILES.txt\n",
                                                    encoding="utf-8")
    (root / "a.txt").write_text("one\n", encoding="utf-8")
    monkeypatch.setattr(tool, "HERE", str(root))
    monkeypatch.setattr(tool, "RECEIPT", str(root / "receipt.json"))
    monkeypatch.setattr(tool, "PAGE", str(root / "page.md"))
    digest = tool.tree_digest(str(root))
    content = tool.content_digest(str(root))
    steps = [{"step": n, "cmd": " ".join(a), "rc": 0, "ok": True, "seconds": 0.0}
             for n, a, _expect in tool.STEPS]
    tool.write_receipt(digest[0], digest[1], steps, content=content[0],
                       content_files=content[1],
                       content_lf=tool.content_lf_digest(str(root))[0],
                       delivery="archive", files_manifest=tool.file_manifest(str(root)))
    capsys.readouterr()
    path = root / "docs" / "OUTSIDER-FILES.txt"
    path.write_text(path.read_text(encoding="utf-8").replace("a.txt", "b.txt"),
                    encoding="utf-8")
    assert tool.check() == 1
    out = capsys.readouterr().out
    assert "MANIFEST FILE" in out and "was edited" in out

def test_the_clock_is_removed_before_the_digest(tool):
    a = tool.stable_stdout("41 passed in 5.32s\n")
    b = tool.stable_stdout("41 passed in 9.99s\n")
    assert a == b == "41 passed"
    assert tool.stable_stdout("GATE OK\n0 failed\n") == "GATE OK\n0 failed"


def test_the_package_list_digest_is_full_length_and_order_independent(tool):
    one = tool.distributions_digest(["Flask==3.1.3", "pytest==8.4.2"])
    two = tool.distributions_digest(["Flask==3.1.3", "pytest==8.4.2"])
    assert one == two and len(one) == 64
    assert tool.distributions_digest(["pytest==8.4.2", "Flask==3.1.3"]) != one


def test_receipt_states_an_output_digest_per_step(tool):
    _require_full_tree()
    receipt = json.load(open(tool.RECEIPT, encoding="utf-8"))
    steps = [s["step"] for s in receipt["steps"]]
    assert steps == [s[0] for s in tool.STEPS]
    for step in receipt["steps"]:
        assert len(step.get("stdout_sha256") or "") == 64, step["step"]
    env = receipt["environment"]
    assert len(env.get("distributions_sha256") or "") == 64
    assert env["distributions_sha256"] == tool.distributions_digest(env["distributions"])


def _git_repo(path, name="x"):
    """A throw-away repo with one commit, so a commit sha exists to lie about."""
    import shutil
    import subprocess
    if not shutil.which("git"):
        pytest.skip("git is not installed here")
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=str(path), check=True)
    (pathlib.Path(path) / f"{name}.txt").write_text(name, encoding="utf-8")
    for key, value in (("user.name", "t"), ("user.email", "t@t")):
        subprocess.run(["git", "config", key, value], cwd=str(path), check=True)
    subprocess.run(["git", "add", "-A"], cwd=str(path), check=True)
    subprocess.run(["git", "commit", "-qm", "one"], cwd=str(path), check=True)
    out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(path), capture_output=True,
                         text=True, encoding="utf-8")
    return out.stdout.strip()


def test_the_receipt_names_the_commit_it_hashed(tool):
    """A receipt sealed on a clone must say which commit, and pass that check.

    Before 2026-12-07 it did not, and after a merge the receipt described the
    pre-merge tree while `--check` still said current.
    """
    _require_full_tree()
    receipt = json.load(open(os.path.join(ROOT, "docs", "outsider-rerun-receipt.json"),
                             encoding="utf-8"))
    named = (receipt.get("commit") or {}).get("sha")
    if receipt.get("delivery") != "commit":
        pytest.skip("this receipt was sealed on an extracted tree")
    assert named and len(named) == 40, "the receipt does not name the commit it hashed"
    assert (receipt.get("commit") or {}).get("tree"), "the receipt names no tree"
    assert tool.check_commit(receipt) == 0


def test_a_receipt_from_another_history_is_refused(tool, tmp_path, monkeypatch, capsys):
    other = _git_repo(tmp_path / "other", "other")
    here = tmp_path / "here"
    here.mkdir()
    _git_repo(here, "here")
    monkeypatch.setattr(tool, "HERE", str(here))
    rc = tool.check_commit({"delivery": "commit", "commit": {"sha": other, "tree": None}})
    out = capsys.readouterr().out
    assert rc == 1
    assert "not in this history" in out
    assert other[:12] in out


def test_a_commit_receipt_that_names_no_commit_is_refused(tool, tmp_path, monkeypatch, capsys):
    here = tmp_path / "here2"
    here.mkdir()
    _git_repo(here, "here2")
    monkeypatch.setattr(tool, "HERE", str(here))
    rc = tool.check_commit({"delivery": "commit", "commit": {"sha": None}})
    out = capsys.readouterr().out
    assert rc == 1
    assert "names no commit" in out


def _seal_repo(path):
    """A repo with three commits, so HEAD, HEAD^ and HEAD~2 all exist."""
    import subprocess
    import shutil
    if not shutil.which("git"):
        pytest.skip("git is not installed here")
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=str(path), check=True)
    for key, value in (("user.name", "t"), ("user.email", "t@t")):
        subprocess.run(["git", "config", key, value], cwd=str(path), check=True)
    shas = []
    for i in range(3):
        (pathlib.Path(path) / "f.txt").write_text(str(i), encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=str(path), check=True)
        subprocess.run(["git", "commit", "-qm", f"c{i}"], cwd=str(path), check=True)
        shas.append(subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(path),
                                   capture_output=True, text=True, encoding="utf-8").stdout.strip())
    return shas


def _write_receipt_naming(root, sha):
    docs = pathlib.Path(root) / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "outsider-rerun-receipt.json").write_text(
        json.dumps({"delivery": "commit", "commit": {"sha": sha, "tree": None}}), encoding="utf-8")


def test_seal_lag_passes_at_head_and_at_head_parent(tool, tmp_path, monkeypatch, capsys):
    shas = _seal_repo(tmp_path / "seal1")
    monkeypatch.setattr(tool, "HERE", str(tmp_path / "seal1"))
    _write_receipt_naming(tmp_path / "seal1", shas[2])
    assert tool.check_seal_lag() == 0
    _write_receipt_naming(tmp_path / "seal1", shas[1])
    assert tool.check_seal_lag() == 0
    capsys.readouterr()


def test_seal_lag_refuses_a_receipt_two_commits_behind(tool, tmp_path, monkeypatch, capsys):
    shas = _seal_repo(tmp_path / "seal2")
    monkeypatch.setattr(tool, "HERE", str(tmp_path / "seal2"))
    _write_receipt_naming(tmp_path / "seal2", shas[0])
    rc = tool.check_seal_lag()
    out = capsys.readouterr().out
    assert rc == 1
    assert "SEAL LAG" in out and shas[0][:12] in out


def test_seal_lag_is_absent_not_wrong_without_history(tool, tmp_path, monkeypatch, capsys):
    here = tmp_path / "norepo"
    here.mkdir()
    _write_receipt_naming(here, "a" * 40)
    monkeypatch.setattr(tool, "HERE", str(here))
    assert tool.check_seal_lag() == 0
    assert "no history" in capsys.readouterr().out


def test_seal_lag_judges_the_branch_tip_inside_a_forge_merge(tool, tmp_path, monkeypatch, capsys):
    """A pull_request checkout is a synthetic merge commit, not the branch tip.

    Measured on 2026-12-07: CI checked out 01e42f89 (parents b406e42e base, and the
    pull request head), the receipt named the head branch's tip 44794c85, and the
    check called that a lag although nothing had been edited after the seal. The
    tips a merge commit carries are the tips that have to be judged.
    """
    import subprocess
    import shutil
    if not shutil.which("git"):
        pytest.skip("git is not installed here")
    root = tmp_path / "sealmerge"
    root.mkdir()
    run = lambda *a: subprocess.run(list(a), cwd=str(root), check=True, capture_output=True,
                                    text=True, encoding="utf-8")
    run("git", "init", "-q")
    run("git", "config", "user.name", "t")
    run("git", "config", "user.email", "t@t")
    (root / "f.txt").write_text("base", encoding="utf-8")
    run("git", "add", "-A")
    run("git", "commit", "-qm", "base")
    base = run("git", "rev-parse", "HEAD").stdout.strip()
    run("git", "checkout", "-q", "-b", "feat")
    (root / "g.txt").write_text("head", encoding="utf-8")
    run("git", "add", "-A")
    run("git", "commit", "-qm", "head")
    head_tip = run("git", "rev-parse", "HEAD").stdout.strip()
    run("git", "checkout", "-q", "master")
    run("git", "merge", "-q", "--no-ff", "-m", "synthetic merge", "feat")
    merge = run("git", "rev-parse", "HEAD").stdout.strip()

    monkeypatch.setattr(tool, "HERE", str(root))
    _write_receipt_naming(root, head_tip)
    assert tool.check_seal_lag() == 0
    out = capsys.readouterr().out
    assert "sealed before its carrier existed" in out or "one commit before tip" in out

    _write_receipt_naming(root, merge)
    assert tool.check_seal_lag() == 0
    capsys.readouterr()

    _write_receipt_naming(root, base)
    assert tool.check_seal_lag() == 0
    capsys.readouterr()


def test_seal_time_takes_source_date_epoch_when_it_is_set(tool, monkeypatch):
    """A pinned epoch is the whole point: same seconds in, same stamp out."""
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    stamp, source = tool.seal_time()
    assert (stamp, source) == ("2023-11-14T22:13:20Z", "SOURCE_DATE_EPOCH")


def test_seal_time_follows_the_last_commit_that_touched_a_hashed_path(tool):
    """The stamp must name content, not HEAD: a receipt cannot outrun its own commit."""
    head = tool.head_commit()
    if head is None:
        pytest.skip("this tree has no history; the fallback to the clock is the other path")
    stamp, source = tool.seal_time()
    assert source == "last-commit-touching-hashed-paths"
    assert stamp.endswith("Z") and len(stamp) == 20


def test_committing_only_generated_files_does_not_move_the_stamp(tool, tmp_path, monkeypatch):
    """Measured failure this fixes: on 2026-12-08 one reseal cost five commits.

    Every commit of the receipt moved the stamp, so the next run called the tree stale
    and the reseal chased itself. Here a real two-commit repository proves the property:
    commit a hashed file, take the stamp, commit only a GENERATED file, take it again.
    """
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    root = tmp_path / "repo"
    root.mkdir()
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@e", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@e", "GIT_AUTHOR_DATE": "2024-01-01T00:00:00Z",
           "GIT_COMMITTER_DATE": "2024-01-01T00:00:00Z", "PATH": os.environ.get("PATH", "")}
    sub = root / "src"
    sub.mkdir()
    (sub / "a.py").write_text("x = 1\n", encoding="utf-8")
    proc = subprocess.run(["git", "init", "-q"], cwd=root, env=env, capture_output=True)
    if proc.returncode != 0:
        pytest.skip("git is not available here")
    subprocess.run(["git", "add", "-A"], cwd=root, env=env, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "content"], cwd=root, env=env, check=True)
    monkeypatch.setattr(tool, "HERE", str(root))
    monkeypatch.setattr(tool, "GENERATED", {"docs/rerun.json"})
    first = tool.seal_time()
    (root / "docs").mkdir()
    (root / "docs" / "rerun.json").write_text("{}", encoding="utf-8")
    env2 = dict(env, GIT_AUTHOR_DATE="2024-06-06T00:00:00Z", GIT_COMMITTER_DATE="2024-06-06T00:00:00Z")
    subprocess.run(["git", "add", "-A"], cwd=root, env=env2, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seal"], cwd=root, env=env2, check=True)
    second = tool.seal_time()
    assert first == ("2024-01-01T00:00:00Z", "last-commit-touching-hashed-paths")
    assert second == first, "the commit carrying the receipt moved the stamp it carries"


def test_seal_time_says_clock_when_it_has_no_better_source(tool, tmp_path, monkeypatch):
    """No epoch and no history: it may use the clock, but it must say so."""
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    monkeypatch.setattr(tool, "HERE", str(tmp_path))
    stamp, source = tool.seal_time()
    assert source == "clock"
    assert stamp.endswith("Z")


def test_seconds_are_reported_as_a_bucket_and_the_bucket_is_stable(tool):
    """Exact seconds in the receipt moved on every run for no reason worth keeping."""
    assert [tool.seconds_bucket(s) for s in (0.3, 2, 10, 60)] == ["lt1", "1-5", "5-30", "ge30"]
    assert tool.seconds_bucket(0.3) == tool.seconds_bucket(0.9)
    assert tool.seconds_bucket(None) == "unknown"
