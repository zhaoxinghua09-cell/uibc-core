"""Write text with LF endings on every platform.

`Path.write_text` runs Python's universal-newline translation in text mode, which
turns `\\n` into `\\r\\n` on Windows. That is harmless until a digest is taken over
the bytes: the archive hash recorded on a Windows machine then disagrees with the
same build on Linux, and a CI job that rebuilds from an LF checkout calls the
committed reading stale. This repository already lost a round to exactly that
(`.gitattributes`, archive SS32); this module is the write-side half of the rule.

Anything whose bytes are hashed, compared between machines, or shipped inside an
archive goes through here. Human-facing text is unaffected either way.
"""

from pathlib import Path


def write_lf(path, text: str) -> None:
    Path(path).write_bytes(text.replace("\r\n", "\n").encode("utf-8"))
