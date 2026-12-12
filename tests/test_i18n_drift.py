"""The drift table has to be able to say "no": a page stating a number the tree
does not support must come out as a mismatch, not as a rounded-off 100%."""

import json

from uibc_core import i18n_drift


def _tree(tmp_path, en_headings, zh_headings, stated, nature="summary",
          en_body="", zh_body=""):
    src = tmp_path / "SRC.md"
    src.write_text("# t\n" + "".join("## %s\n" % h for h in en_headings)
                   + en_body, encoding="utf-8")
    page = tmp_path / "P.zh-CN.md"
    body = "# p\n"
    if stated is not None:
        body += "> 结构覆盖：%d%%\n\n" % stated
    body += "".join("## %s\n" % h for h in zh_headings) + zh_body
    page.write_text(body, encoding="utf-8")
    (tmp_path / "governance" / "i18n").mkdir(parents=True)
    (tmp_path / "governance" / "i18n" / "pages.json").write_text(json.dumps({
        "pages": [
            {"path": "SRC.md", "lang": "en"},
            {"path": "P.zh-CN.md", "source": "SRC.md", "lang": "zh",
             "nature": nature},
        ]}), encoding="utf-8")
    return str(tmp_path)


def test_coverage_is_recomputed_not_trusted(tmp_path):
    root = _tree(tmp_path, ["a", "b", "c", "d"], ["a", "b"], 90)
    row = i18n_drift.rows(root)[0]
    assert (row["sections_en"], row["sections_zh"]) == (4, 2)
    assert row["coverage"] == 50
    assert row["claimed"] == 90
    assert row["matches"] is False


def test_missing_number_is_missing(tmp_path):
    root = _tree(tmp_path, ["a"], ["a"], None)
    row = i18n_drift.rows(root)[0]
    assert row["claimed"] is None
    assert row["matches"] is False


def test_matching_number_passes(tmp_path):
    root = _tree(tmp_path, ["a", "b", "c"], ["a", "b", "c"], 100)
    row = i18n_drift.rows(root)[0]
    assert row["coverage"] == 100 and row["matches"] is True


def test_unreached_is_positional(tmp_path):
    root = _tree(tmp_path, ["a", "b", "c", "d"], ["a"], 25)
    row = i18n_drift.rows(root)[0]
    # only the tail after the last section the page reaches: a section that
    # moved is not a section that went missing.
    assert row["unreached"] == ["b", "c", "d"]


def test_render_counts_and_marks(tmp_path):
    root = _tree(tmp_path, ["a", "b"], ["a"], 99)
    text = i18n_drift.render(i18n_drift.rows(root))
    assert "P.zh-CN.md" in text
    assert "99% ✗" in text
    assert "Pages stating no number: 0." in text
    assert "does not match the recomputation: 1" in text


def test_protected_tokens_keep_names_and_drop_prose(tmp_path):
    toks = i18n_drift.protected_tokens(
        "see `uibc_core/verify.py`, `evidence_root`, `PASS`, `--expect-head`,"
        " `a sentence in backticks`, `pip install uibc`")
    assert "uibc_core/verify.py" in toks
    assert "evidence_root" in toks
    assert "PASS" in toks
    assert "--expect-head" in toks
    # a backticked sentence and a backticked command-with-spaces are prose
    assert "a sentence in backticks" not in toks
    assert "pip install uibc" not in toks


def test_a_renamed_name_is_reported(tmp_path):
    root = _tree(tmp_path, ["a"], ["a"], 100, nature="translation",
                 en_body="\nRun `verify-dir` and read `evidence_root`.\n",
                 zh_body="\n跑 `verify-dir`，读“证据根”。\n")
    row = i18n_drift.rows(root)[0]
    assert row["names_en"] == 2
    assert row["names_missing"] == ["evidence_root"]


def test_a_chinese_companion_link_is_not_drift(tmp_path):
    root = _tree(tmp_path, ["a"], ["a"], 100, nature="translation",
                 en_body="\nSee `docs/FAQ.md`.\n",
                 zh_body="\n见 `docs/FAQ.zh-CN.md`。\n")
    row = i18n_drift.rows(root)[0]
    assert row["names_missing"] == []


def test_render_says_which_translation_lost_a_name(tmp_path):
    root = _tree(tmp_path, ["a"], ["a"], 100, nature="translation",
                 en_body="\nRead `evidence_root`.\n", zh_body="\n读“证据根”。\n")
    text = i18n_drift.render(i18n_drift.rows(root))
    assert "Names that did not survive" in text
    assert "Translation pages losing at least one name: 1." in text
    assert "`evidence_root`" in text