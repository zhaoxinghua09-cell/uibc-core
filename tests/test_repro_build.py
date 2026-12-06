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

import repro_build as rb  # noqa: E402


def make_zip(path, members, date=(2020, 1, 1, 0, 0, 0)):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in members.items():
            info = zipfile.ZipInfo(name, date)
            z.writestr(info, data)


def make_tar(path, members, mtime):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as t:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = mtime
            t.addfile(info, io.BytesIO(data))
    import gzip
    path.write_bytes(gzip.compress(buf.getvalue(), mtime=mtime))


class Compare(unittest.TestCase):
    def test_two_identical_dirs_are_reproducible(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = pathlib.Path(tmp) / "a", pathlib.Path(tmp) / "b"
            for d in (a, b):
                d.mkdir()
                make_zip(d / "x-1.0.whl", {"pkg/m.py": b"print(1)\n"})
            r = rb.compare([a, b])
            self.assertEqual(r["verdict"], "REPRODUCIBLE")

    def test_zip_clock_only_is_named_as_wrapper(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = pathlib.Path(tmp) / "a", pathlib.Path(tmp) / "b"
            for d, day in ((a, 1), (b, 2)):
                d.mkdir()
                make_zip(d / "x-1.0.whl", {"pkg/m.py": b"print(1)\n"}, date=(2020, 1, day, 0, 0, 0))
            r = rb.compare([a, b])
            self.assertEqual(r["verdict"], "NOT_REPRODUCIBLE")
            self.assertEqual(r["rows"][0]["cause"], "zip-metadata-only")

    def test_changed_file_inside_is_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = pathlib.Path(tmp) / "a", pathlib.Path(tmp) / "b"
            for d in (a, b):
                d.mkdir()
            make_zip(a / "x-1.0.whl", {"pkg/m.py": b"print(1)\n"})
            make_zip(b / "x-1.0.whl", {"pkg/m.py": b"print(2)\n"})
            r = rb.compare([a, b])
            self.assertEqual(r["rows"][0]["cause"], "member-content-differs")
            self.assertIn("pkg/m.py", r["rows"][0]["detail"])

    def test_sdist_timestamps_are_called_out_as_member_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = pathlib.Path(tmp) / "a", pathlib.Path(tmp) / "b"
            for d, when in ((a, 1600000000), (b, 1700000000)):
                d.mkdir()
                make_tar(d / "x-1.0.tar.gz", {"x-1.0/PKG-INFO": b"Name: x\n"}, when)
            r = rb.compare([a, b])
            self.assertEqual(r["rows"][0]["cause"], "tar-member-metadata")

    def test_pinning_clocks_makes_two_builds_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = pathlib.Path(tmp) / "a", pathlib.Path(tmp) / "b"
            for d, when in ((a, 1600000000), (b, 1700000000)):
                d.mkdir()
                make_tar(d / "x-1.0.tar.gz", {"x-1.0/PKG-INFO": b"Name: x\n"}, when)
            for d in (a, b):
                rb.normalize_sdist(d / "x-1.0.tar.gz")
            r = rb.compare([a, b])
            self.assertEqual(r["verdict"], "REPRODUCIBLE")

    def test_normalising_keeps_the_member_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "x-1.0.tar.gz"
            make_tar(p, {"x-1.0/a.py": b"a = 1\n"}, 1600000000)
            before, _ = rb._members(p)
            rb.normalize_sdist(p)
            after, _ = rb._members(p)
            self.assertEqual(before, after)

    def test_a_missing_directory_is_a_refusal_not_a_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc = rb.main(["--compare", tmp + "/nope", "--reading", tmp + "/r.json",
                          "--page", tmp + "/p.md"])
            self.assertEqual(rc, 3)


if __name__ == "__main__":
    unittest.main()
