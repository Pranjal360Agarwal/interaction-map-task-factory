#!/usr/bin/env python3
"""Pipe stdin through, prefixing each line with elapsed seconds: '<t>\t<line>'."""
import sys, time
t0 = time.time()
for line in sys.stdin:
    sys.stdout.write(f"{time.time() - t0:.2f}\t{line}")
    sys.stdout.flush()
