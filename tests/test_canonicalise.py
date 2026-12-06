import io
import json
import pathlib
import sys
import tarfile
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import canonicalise as can  # noqa: E402


def wheel(path, crlf=True, mode_field=0):
    nl = b"\r\n" if crlf else b"\n"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("x-1.0.dist-info/METADATA", b"Name: x" + nl + b"Version: 1" + nl)
        z.writestr("x-1.0.dist-info/RECORD", b"x-1.0.dist-info/METADATA,sha256=dead,14\n")


def sdist(path, mtime):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as t:
        for name, data in {"x-1.0/PKG-INFO": b"Name: x\r\n", "x-1.0/m.py": b"a = 1\n"}.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = mtime
            t.addfile(info, io.BytesIO(data))
    import gzip
    path.write_bytes(gzip.compress(buf.getvalue(), mtime=mtime))


class Canonicalise(unittest.TestCase):
    def test_a_dirty_wheel_is_changed_and_then_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            wheel(d / "x-1.0-py3-none-any.whl")
            first = can.canonicalise(d, write=True)
            self.assertTrue(first["rows"][0]["changed"])
            self.assertTrue(first["rows"][0]["idempotent"])
            second = can.canonicalise(d, write=True)
            self.assertFalse(second["rows"][0]["changed"])

    def test_report_only_leaves_the_file_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            p = d / "x-1.0-py3-none-any.whl"
            wheel(p)
            before = can.sha(p)
            r = can.canonicalise(d, write=False)
            self.assertEqual(can.sha(p), before)
            self.assertTrue(r["rows"][0]["changed"])

    def test_two_sdists_built_minutes_apart_canonicalise_to_one_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = pathlib.Path(tmp) / "a", pathlib.Path(tmp) / "b"
            for d in (a, b):
                d.mkdir()
            sdist(a / "x-1.0.tar.gz", 1600000000)
            sdist(b / "x-1.0.tar.gz", 1700000000)
            ra = can.canonicalise(a, write=True)
            rb = can.canonicalise(b, write=True)
            self.assertEqual(ra["rows"][0]["sha256_after"], rb["rows"][0]["sha256_after"])

    def test_a_step_that_keeps_changing_is_reported_as_not_idempotent(self):
        original = can.canonicalise_one

        def flaky(path):
            path.write_bytes(path.read_bytes() + b"\x00")
            return True

        can.canonicalise_one = flaky
        try:
            with tempfile.TemporaryDirectory() as tmp:
                d = pathlib.Path(tmp)
                wheel(d / "x-1.0-py3-none-any.whl")
                r = can.canonicalise(d, write=True)
                self.assertFalse(r["all_idempotent"])
        finally:
            can.canonicalise_one = original

    def test_a_non_artefact_is_not_touched(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            (d / "NOTES.txt").write_text("keep me")
            r = can.canonicalise(d, write=True)
            self.assertEqual(r["rows"], [])
            self.assertEqual((d / "NOTES.txt").read_text(), "keep me")


class PublishGate(unittest.TestCase):
    def test_an_uncanonicalised_dist_blocks_the_plan(self):
        import publish_plan
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            wheel(d / "uibc_core-0.5.9-py3-none-any.whl")
            sdist(d / "uibc_core-0.5.9.tar.gz", 1600000000)
            p = publish_plan.plan(d, "v0.5.9", "0.5.9", require_canonical=True)
            self.assertFalse(p["ready"])
            self.assertTrue(any("not canonical yet" in b for b in p["blockers"]))

    def test_a_canonicalised_dist_passes(self):
        import publish_plan
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            wheel(d / "uibc_core-0.5.9-py3-none-any.whl")
            sdist(d / "uibc_core-0.5.9.tar.gz", 1600000000)
            can.canonicalise(d, write=True)
            p = publish_plan.plan(d, "v0.5.9", "0.5.9", require_canonical=True)
            self.assertTrue(p["ready"], p["blockers"])


if __name__ == "__main__":
    unittest.main()
