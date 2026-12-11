"""Offline is a claim with a test, not a sentence in a README.

Execution order six, section 2, item 2: "断网情况下仍能运行基础验证". Section 13 repeats
it as a maturity indicator. Nothing in this repository tested it -- `docs/ZERO-INSTALL.md`
says the archive needs no network, and that is an argument, not a measurement.

What this file does:

  * writes a `sitecustomize.py` that makes every outbound connection raise, and runs the
    demo in a subprocess with it on `PYTHONPATH`. The demo builds a package, seals it,
    verifies it, forges a copy and catches the forgery. If any step reached the network
    the run would die with the marker.
  * then runs one command that *does* reach the network under the same blocker and
    requires it to fail. Without that control, a blocker that silently did nothing would
    make the first assertion pass for the wrong reason -- the same reason every negative
    control in this repository exists.

The control is the point. A test that only shows "the demo passed" cannot distinguish
"no network was needed" from "the blocker was never installed".
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKER = "OFFLINE-TEST-NETWORK-BLOCKED"

BLOCKER = f'''\
"""Installed only for this test: every outbound connection raises."""
import socket


class _Blocked(OSError):
    pass


def _refuse(*a, **k):
    raise _Blocked("{MARKER}")


socket.socket.connect = _refuse
socket.socket.connect_ex = _refuse
socket.create_connection = _refuse
try:
    socket.getaddrinfo = _refuse
except Exception:  # pragma: no cover - only if the interpreter forbids it
    pass
'''


def _run(args, env_extra):
    env = dict(os.environ)
    env.update(env_extra)
    return subprocess.run(
        [sys.executable] + args,
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        timeout=180,
    )


class TestVerificationNeedsNoNetwork(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="uibc-offline-")
        (Path(cls.tmp) / "sitecustomize.py").write_text(BLOCKER, encoding="utf-8")
        cls.env = {"PYTHONPATH": cls.tmp}

    def test_the_blocker_actually_blocks(self):
        """The control: with the blocker installed, a real fetch must fail with the marker."""
        proc = _run(
            ["-c", "import urllib.request;urllib.request.urlopen('https://example.com',timeout=5)"],
            self.env,
        )
        self.assertNotEqual(proc.returncode, 0, "the network was reachable under the blocker")
        self.assertIn(MARKER, proc.stderr, f"failure was not ours: {proc.stderr[-400:]}")

    def test_the_demo_runs_end_to_end_with_no_network(self):
        proc = _run(["-m", "uibc_core.cli", "demo"], self.env)
        self.assertEqual(
            proc.returncode,
            0,
            f"demo failed offline:\nstdout:{proc.stdout[-800:]}\nstderr:{proc.stderr[-800:]}",
        )
        self.assertNotIn(MARKER, proc.stdout + proc.stderr, "demo tried to reach the network")
        self.assertIn("PASS", proc.stdout)

    def test_a_verification_of_a_package_on_disk_needs_no_network(self):
        """Build a package in the same subprocess, then verify it, all with sockets dead."""
        script = (
            "import subprocess,sys,os,tempfile,json\n"
            "d=tempfile.mkdtemp(prefix='uibc-offline-pkg-')\n"
            "py=[sys.executable,'-m','uibc_core.cli']\n"
            "ev=os.path.join(d,'note.txt'); open(ev,'w').write('offline evidence\\n')\n"
            "steps=[['keygen','--out',os.path.join(d,'owner.key')],\n"
            "       ['init',os.path.join(d,'p.uibc')],\n"
            "       ['register',os.path.join(d,'p.uibc'),'--agent-id','offline-agent','--owner','alice'],\n"
            "       ['event',os.path.join(d,'p.uibc'),'--type','ACTIVATE'],\n"
            "       ['evidence',os.path.join(d,'p.uibc'),'--file',ev,'--type','OUTPUT'],\n"
            "       ['submit',os.path.join(d,'p.uibc'),'--key',os.path.join(d,'owner.key')]]\n"
            "for s in steps:\n"
            "    r=subprocess.run(py+s,capture_output=True,text=True)\n"
            "    if r.returncode!=0: print('STEP FAILED',s[0],r.stderr[-300:]); sys.exit(1)\n"
            "r=subprocess.run(py+['verify',os.path.join(d,'p.uibc'),'--key',os.path.join(d,'owner.key')],capture_output=True,text=True)\n"
            "print('verify rc',r.returncode)\n"
            "sys.exit(0 if r.returncode==0 and '\"result\": \"PASS\"' in r.stdout else 1)\n"
        )
        proc = _run(["-c", script], self.env)
        self.assertEqual(proc.returncode, 0, f"{proc.stdout[-600:]}\n{proc.stderr[-600:]}")
        self.assertNotIn(MARKER, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()