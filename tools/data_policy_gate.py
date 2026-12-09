"""Gate the data-class policy table: blanks, lies and dangling code pointers.

The order asks for a classification scheme with different access, storage,
export and verification rules per class. A table is easy to write and easy to
leave half filled, so this gate refuses three things:

* a class missing any of the six policy fields;
* a rule that contradicts the order (D3 exported without approval, D4 exported
  at all, key material logged in a readable form, an official cloud required for
  verification);
* an `enforced_by` pointer naming a file or a symbol that does not exist - the
  AST is parsed, so a symbol that was renamed or never written fails the gate.

Exit 0 = POLICY OK. Exit 1 = something the order forbids, or a claim with no
code behind it.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from uibc_core.privacy import CLASSES, POLICY_KEYS, policy_gaps  # noqa: E402

TABLE = "governance/data-classes.json"
PAGE = "docs/PRIVACY.md"


def _symbols(path: str) -> set[str]:
    with open(path, "r", encoding="utf-8") as handle:
        tree = ast.parse(handle.read(), filename=path)
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
    return names


def dangling_pointers(table: dict, root: str) -> list[str]:
    problems: list[str] = []
    for klass in CLASSES:
        for entry in table.get("classes", {}).get(klass, {}).get("enforced_by", []):
            if not isinstance(entry, (list, tuple)) or len(entry) != 2:
                problems.append(f"{klass}.enforced_by: {entry!r} is not [path, symbol]")
                continue
            rel, symbol = entry
            full = os.path.join(root, rel)
            if not os.path.exists(full):
                problems.append(f"{klass}.enforced_by: no such file {rel}")
                continue
            if symbol not in _symbols(full):
                problems.append(f"{klass}.enforced_by: {rel} has no symbol {symbol}")
    return problems


def page_rows(page: str) -> int:
    """Rows of the class table on the page, i.e. lines that start with a class id."""
    if not os.path.exists(page):
        return 0
    with open(page, "r", encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    return sum(1 for line in lines if any(line.startswith(f"| {klass} |") for klass in CLASSES))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", default=TABLE)
    parser.add_argument("--page", default=PAGE)
    parser.add_argument("--root", default=".")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    with open(args.table, "r", encoding="utf-8") as handle:
        table = json.load(handle)

    gaps = policy_gaps(table)
    dangling = dangling_pointers(table, args.root)
    rows = page_rows(args.page)
    # five class rows plus the header and its separator
    page_ok = rows == len(CLASSES)

    result = {
        "classes": list(table.get("classes", {})),
        "policy_gaps": gaps,
        "dangling_pointers": dangling,
        "page_rows": rows,
        "page_matches": page_ok,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"classes        {', '.join(result['classes']) or 'none'}")
        print(f"policy gaps    {len(gaps)}")
        for gap in gaps:
            print(f"  - {gap}")
        print(f"dangling       {len(dangling)}")
        for item in dangling:
            print(f"  - {item}")
        print(f"page rows      {rows} (expected {len(CLASSES)})")

    if gaps or dangling or not page_ok:
        print("POLICY REFUSED: the table claims more than the code does")
        return 1
    print(f"POLICY OK: {len(CLASSES)} classes, {len(CLASSES) * len(POLICY_KEYS)} rules, every pointer resolves")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())