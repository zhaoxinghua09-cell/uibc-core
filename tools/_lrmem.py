"""Measure peak Python allocations while verifying one package.

Usage: python -c ... path stage
Prints PEAK_BYTES <n>
"""
import os
import sys
import tracemalloc

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pkg = sys.argv[1]
mode = sys.argv[2] if len(sys.argv) > 2 else "verify"

tracemalloc.start()
if mode == "verify":
    from uibc_core.verify import verify
    verify(pkg)
else:
    from uibc_core.cli import main
    sys.argv = ["uibc", "verify-dir", pkg]
    try:
        main()
    except SystemExit:
        pass
peak = tracemalloc.get_traced_memory()[1]
print("PEAK_BYTES", peak)