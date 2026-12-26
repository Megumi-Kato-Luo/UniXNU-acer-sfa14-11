#!/usr/bin/env python3
"""gen-s2b-manifest.py - emit the S2B staging manifest for a device round.

Writes a \\S2B\\manifest.txt body (ASCII, LF) for the s2b_proto UEFI loader.
Channel A (packed DBRDISK1 blob) and channel B (URB1 window table) are
mutually exclusive per run (the loader keys on presence of `winb`).

Partition identity: the ESP GUID below is the canonical 8-4-4-4-12 text form
as published by the stock UEFI device paths (G1 run4 map -
evidence/g1/run4/09_map_r.txt); the loader matches it against the unique
PartitionGUID at GPT entry +16 (board-proven, docs/S2B_RUNBOOK.md rounds
30-31). Never use BLKx aliases or partition indices.

Usage:
  gen-s2b-manifest.py a            -> channel A (stageonly, ESP first 32 MiB)
  gen-s2b-manifest.py b            -> channel B (stageonly, ESP first 16 MiB)
"""
import sys

ESP_GUID = "874bf997-8ef2-488b-bd4d-eaf80234aa18"  # HD2 System/ESP (G1 run4)

A = [
    "stageonly  1",
    "part       " + ESP_GUID,
    "win        0 65535",          # LBAs, inclusive -> 32 MiB
    "out        \\S2B\\staged.dbr",
]
B = [
    "stageonly  1",
    "winb       " + ESP_GUID + " 0 32768",   # partition-relative LBA count -> 16 MiB
]

def main() -> int:
    kind = sys.argv[1] if len(sys.argv) > 1 else "a"
    body = A if kind == "a" else B
    if kind not in ("a", "b"):
        print("usage: gen-s2b-manifest.py a|b", file=sys.stderr)
        return 2
    print("\n".join(body))
    return 0

if __name__ == "__main__":
    sys.exit(main())
