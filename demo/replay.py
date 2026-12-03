#!/usr/bin/env python3
"""Replay a captured run (timestamp<TAB>line) at its real pacing, compressed.

usage: replay.py run.log [max_gap_seconds] [speed]
Gaps are divided by `speed` and capped at `max_gap_seconds`, so a 5 minute run
plays in about 40 seconds while keeping the order and relative rhythm.
"""
import sys, time
path = sys.argv[1]
cap = float(sys.argv[2]) if len(sys.argv) > 2 else 2.5
speed = float(sys.argv[3]) if len(sys.argv) > 3 else 8.0
prev = 0.0
for raw in open(path):
    ts, _, line = raw.partition("\t")
    t = float(ts)
    time.sleep(min((t - prev) / speed, cap))
    prev = t
    sys.stdout.write(line)
    sys.stdout.flush()
