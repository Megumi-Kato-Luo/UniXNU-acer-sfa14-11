#!/usr/bin/env python3
"""Compile minimal kernel link stubs required for SFA14-11 Stage 1 bring-up.

Pattern: ccmd16/UniXNU-yoga-slim7x scripts/build-yoga-stage1-stubs.py
(snapshot evidence/baseline/repo/scripts/, same SoC board). The archive name
must match CONFIG_XNU_EXTRA_LD_ARCHIVES force_load in
configs/acer_sfa14_11_macos_defconfig:
  {tree}/build/acer_sfa14_11_stage1_stubs/libAcerSfa1411Stage1Stubs.a

Symbol set derived from the FIRST real build pass 2026-12-27 (not guessed):
  * arm64_platform_sleep_hook  - referenced by drivers/ArmCpu/ArmCpu.cpp:72
    (weak_import; assigned when boot-arg sleep=1 at ArmCpu.cpp:730-732).
    Stage 1 provides the global slot; sleep is disabled anyway
    ([adt.defaults] sleep-disabled=1 until core sleep is proven on device).
  * native_exit_trace          - referenced from bsd/kern/kern_exit.c after
    the os-profile patch macos-droidvm-k27-parity.patch applies in our chain
    (verified present in the prepared xnu worktree).

Both symbols are the exact set the current series requires; anything that
surfaces at the final kernel link gets added here with provenance.
"""
import json
import subprocess
from pathlib import Path

from kernel_target import TRIPLE, check_object

ROOT = Path(__file__).resolve().parents[1]
RECIPE = ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json'
OUT = ROOT / 'build/acer_sfa14_11_stage1_stubs'

STUB_SOURCE = """#include <stdint.h>

extern "C" {

/* ArmCpu writes &arm64_platform_sleep_hook when sleep=1; Stage 1 provides
   the global slot (ArmCpu.cpp:72 weak_import; boolean_t is int). */
void (*arm64_platform_sleep_hook)(int boot_cpu) = 0;

/* macos-droidvm-k27-parity.patch (os profile) checks native_exit_trace
   non-null on exit(); kept as an empty hook until a real tracer lands. */
void native_exit_trace(int pid, const char *name, int status) {
    (void)pid;
    (void)name;
    (void)status;
}

}
"""


def main():
    if not RECIPE.is_file():
        raise SystemExit(f'Missing XNU compile recipe: {RECIPE}')
    record = json.loads(RECIPE.read_text().strip().rstrip(','))
    OUT.mkdir(parents=True, exist_ok=True)
    source = OUT / 'stage1_stubs.cpp'
    destination = OUT / 'stage1_stubs.o'
    source.write_text(STUB_SOURCE)

    arguments = record['arguments']
    command = []
    index = 0
    while index < len(arguments):
        value = arguments[index]
        if value == record['file']:
            command.append(str(source))
        elif value == '-o':
            command.extend(['-o', str(destination)])
            index += 1
        elif value in ('-MF', '-MT'):
            index += 1
        elif value in ('-MMD', '-MD'):
            pass
        elif value == '-Xclang' and index + 1 < len(arguments) and arguments[index + 1].startswith('-W'):
            index += 1
        elif not value.startswith('-W'):
            command.append(value)
        index += 1

    command.extend(['-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter'])
    (OUT / 'compile-command.json').write_text(json.dumps(command, indent=2) + '\n')
    result = subprocess.run(command, cwd=record['directory'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (OUT / 'compile.log').write_text(result.stdout)
    if result.returncode:
        raise SystemExit(result.stdout[-3500:])

    check_object(destination.read_bytes(), 'AcerSfa1411Stage1Stubs')
    archive = OUT / 'libAcerSfa1411Stage1Stubs.a'
    archive.unlink(missing_ok=True)
    subprocess.run(['xcrun', 'ar', 'rcs', str(archive), str(destination)], check=True)
    subprocess.run(['xcrun', 'nm', '-g', str(archive)], check=True)
    print(f'AcerSfa1411Stage1Stubs: built {archive} ({TRIPLE})')


if __name__ == '__main__':
    main()
