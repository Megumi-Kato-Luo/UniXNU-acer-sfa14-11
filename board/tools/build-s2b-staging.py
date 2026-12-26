#!/usr/bin/env python3
"""build-s2b-staging.py - device archive script (kernel-side landing point for S2b channel B).

Wiring contract (docs/R2_XNU_BUILD.md section 4 item 7; pattern = baseline's
"RamBlock <- build-yoga-usb-storage.py" anchored source transform):

  1. Take the pinned component:RamBlock upstream sources (UniXNU/RamBlock
     @ 847e7207, already fetched by the kit under the component cache).
  2. Anchor-inject OUR channel-B adapter on top of the XNU source tree:
       - s2b_proto/rbwin.{h,c}      (pure logic core, unit-tested)
       - s2b_proto/kernel/rbwin_xnu_skeleton.cpp -> class RamBlockWindows
         (IOBlockStorageDevice following NativeRamBlock.cpp patterns)
     with the four open items O1-O4 (service matching, liveness gate,
     DarwinBoot window-return exclusion, read-only contract) closed out
     during R2 wiring.
  3. Emit the static archive referenced by the kernel link (and the
     defconfig force_load entry in configs/acer_sfa14_11_macos_defconfig).

STATUS: skeleton at configuration-close stage (evidence level: design
inference + host unit tests of the logic core; build AND device levels are
open). This script intentionally refuses to run until the anchor inputs are
wired, so a build attempt fails loudly instead of silently producing a
kernel without the adapter.
"""
import sys

TODO = [
    "anchor list against RamBlock@847e7207 NativeRamBlock.cpp (line-annotated in s2b_proto/kernel/rbwin_xnu_skeleton.cpp)",
    "O1 service matching (probe/match keys for the RAM root)",
    "O2 liveness gate (EFI-stub mapping device test)",
    "O3 exclusion from DarwinBoot window-return",
    "O4 read-only enforcement (reportWriteProtection already true)",
    "force_load archive name must match configs/acer_sfa14_11_macos_defconfig",
]

def main() -> int:
    print("build-s2b-staging.py: NOT WIRED YET (R2 skeleton). Pending:")
    for t in TODO:
        print("  -", t)
    print("Do not enable CONFIG_XNU_NATIVE_RAM_BLOCK root flows until this lands;")
    print("see docs/S2B_RAMBLOCK_INTERFACE.md (wire contract) and docs/R2_XNU_BUILD.md.")
    return 1

if __name__ == "__main__":
    sys.exit(main())
