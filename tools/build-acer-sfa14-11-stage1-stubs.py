#!/usr/bin/env python3
"""build-acer-sfa14-11-stage1-stubs.py - device archive script (stage1 stub library).

Provides libAcerSfa1411Stage1Stubs.a linked via -force_load (see
configs/acer_sfa14_11_macos_defconfig CONFIG_XNU_EXTRA_LD_ARCHIVES). Mirrors
the baseline role (build-yoga-stage1-stubs.py on the Yoga board): minimal
no-op/marker symbols that the reused arm-init-markers / early-boot-log patch
series expect at link time.

STATUS: skeleton (configuration-close stage). The exact symbol list must be
derived by running the reused patch series against the fetched XNU tree once
and resolving undefined symbols; hardcoding a guess would silently change
kernel behavior. Until then this script fails loudly.
"""
import sys

def main() -> int:
    print("build-acer-sfa14-11-stage1-stubs.py: NOT WIRED YET (R2 skeleton).")
    print("Derive the symbol set from the first real `./unixnu build kernel` pass")
    print("(undefined symbols from the reused device patch series), then implement.")
    return 1

if __name__ == "__main__":
    sys.exit(main())
