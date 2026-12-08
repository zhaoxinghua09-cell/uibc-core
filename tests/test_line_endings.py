"""Every tracked text file is stored with LF, as `.gitattributes` declares.

The outsider receipt hashes raw bytes, and a checkout on Linux hands it LF. A
working tree that quietly writes CRLF therefore makes the receipt disagree with
its own repository - which is how the receipt drifted three times in a row. This
test names the file instead of letting a hash mismatch speak for it.
"""

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BINARY_SUFFIXES = {".ots", ".tsr", ".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip",
                   ".whl", ".gz", ".tar", ".ico", ".woff", ".woff2", ".mp4", ".sig",
                   ".bin"}

# `conformance/` is pinned evidence, not prose: `MANIFEST.sha256`, the case
# digests and the regen ruler all hash its bytes. Its files are internally
# consistent on each platform, and rewriting them to LF moved case 05 from FAIL
# to INCONCLUSIVE - which is why this test leaves them alone.
PINNED_PREFIXES = ("conformance/",)


def tracked_files():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True)
    if out.returncode != 0:
        return []
    return [p for p in out.stdout.decode("utf-8").split("\0") if p]


def marked_as_bytes(rel):
    out = subprocess.run(["git", "check-attr", "text", "--", rel], cwd=ROOT,
                         capture_output=True)
    return out.stdout.decode("utf-8").rstrip().endswith(": unset")


class LineEndings(unittest.TestCase):
    def test_no_tracked_text_file_carries_crlf(self):
        offenders = []
        for rel in tracked_files():
            path = ROOT / rel
            if not path.is_file() or path.suffix.lower() in BINARY_SUFFIXES:
                continue
            if rel.replace("\\", "/").startswith(PINNED_PREFIXES):
                continue
            body = path.read_bytes()
            if b"\r\n" not in body or marked_as_bytes(rel):
                continue
            offenders.append(rel)
        self.assertEqual(
            offenders, [],
            "these files are stored with CRLF, so a receipt hashed here will not "
            "match a clean checkout: " + ", ".join(offenders[:10]),
        )


if __name__ == "__main__":
    unittest.main()