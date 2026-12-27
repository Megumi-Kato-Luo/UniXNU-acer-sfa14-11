#!/usr/bin/env python3
"""build-s2b-staging.py - RamBlock provider archive for acer-sfa14-11.

Contract (kit kernel.py archive_plan + build-xnu-4k-baseline.sh link):
  board.toml maps kernel.embedded_components RamBlock -> this script, so we
  must emit the catalog output build/ram-block/libRamBlock.a. With
  NATIVE_RAM_BLOCK=1 and SOURCE_STORAGE!=1 the kernel links that archive
  with -force_load (build-xnu-4k-baseline.sh:755-784) - fully board-owned.

Contents of one archive, all objects audited for the exact kernel target
(arm64e + deployment, via kernel_target.check_object like upstream):
  * NativeRamBlock.cpp - UNMODIFIED from the pinned component snapshot
    drivers/RamBlock @ 847e7207 (channel A consumer: PackedRAMDisk slot,
    DBRDISK1 parse, native_ram_block_seed_sha256).
  * RamBlockWindows.cpp (from s2b_proto/kernel/rbwin_xnu_skeleton.cpp) -
    our channel B adapter. Compiled-in but deliberately NOT instantiated
    until O1 (service matching) lands: nothing matches it, and its
    doAsyncReadWrite returns kIOReturnUnsupported loudly. This keeps the
    R2 critical path = channel A only, with the adapter type and the host-
    tested logic cores present at link (interface doc sections 4/7).
  * rbwin.c + rbdesc.c + sha256.c - host unit-tested pure logic cores
    (s2b_proto/test/run.sh ALL PASS), compiled unmodified.
  * IOBlockStorageDevice.cpp - UNMODIFIED original base class from the
    kit-pinned refer/IOStorageFamily (named by the first real link: 45
    undefined base members; see step 3 in main()). The IOAESAccelerator
    side is NOT compiled here: it is closed-source, and the kit ships a
    recorded original-kernelcache binding script
    (build-software-aes-bindings.py + scripts/data/native-aes-original-
    bindings.S) which board.toml runs after component:SoftwareAES.

Open items unchanged (see the skeleton header): O1 service matching,
O2 liveness gate hardening, O3 DarwinBoot window-return exclusion,
O4 read-only contract (enforced in the skeleton: kIODirectionIn only,
reportWriteProtection true).

Evidence level after this wiring: build level for the archive (objects
audited); device level remains open until the R2 board round boots and the
in-boot two-side seed comparison closes.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from kernel_target import TRIPLE, check_object

TREE = Path(__file__).resolve().parents[1]
DEVICE = Path(os.environ['UNIXNU_DEVICE'])
SP = DEVICE / 's2b_proto'
OUT = TREE / 'build/ram-block'
ARCHIVE = OUT / 'libRamBlock.a'
RECIPE = TREE / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json'


def compile_args(source, destination, c_language=False):
    record = json.loads(RECIPE.read_text().strip().rstrip(','))
    arguments = record['arguments']
    command = []
    index = 0
    while index < len(arguments):
        value = arguments[index]
        if value == record['file']:
            if c_language:
                command.extend(['-x', 'c'])
            command.append(str(source))
        elif c_language and (value.startswith('-std=') or value.startswith('-stdlib=')):
            pass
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
    command.extend(['-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter',
                    '-Wno-c99-designator', '-Wno-reorder-init-list',
                    '-Wno-deprecated-enum-enum-conversion', '-Wno-unnecessary-virtual-specifier',
                    '-I', str(TREE / '.cache/xnu-work/osfmk')])
    return command, record['directory']


def compile_one(name, source, extra_includes=(), c_language=False, extra_flags=()):
    destination = OUT / (name + '.o')
    command, directory = compile_args(source, destination, c_language)
    for inc in extra_includes:
        command += ['-I', str(inc)]
    command += list(extra_flags)
    (OUT / (name + '-compile-command.json')).write_text(json.dumps(command, indent=2) + '\n')
    result = subprocess.run(command, cwd=directory, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    (OUT / (name + '-compile.log')).write_text(result.stdout)
    if result.returncode:
        raise SystemExit(f'{name} compile failed:\n' + result.stdout[-3500:])
    check_object(destination.read_bytes(), name)
    return destination


def main():
    if not RECIPE.is_file():
        raise SystemExit(f'Missing XNU compile recipe: {RECIPE}')
    OUT.mkdir(parents=True, exist_ok=True)

    objects = []

    # 1. Upstream NativeRamBlock.cpp, unmodified (channel A consumer).
    upstream = TREE / 'drivers/RamBlock/NativeRamBlock.cpp'
    objects.append(compile_one('NativeRamBlock', upstream,
                               extra_includes=[TREE / 'build/storage-abi/include']))

    # 2. Our logic cores + adapter, staged into OUT so headers sit together.
    stage = OUT / 's2b-src'
    stage.mkdir(exist_ok=True)
    for f in ('s2b_std.h', 'sha256.h', 'rbdesc.h', 'rbwin.h'):
        shutil.copyfile(SP / f, stage / f)
    for f in ('sha256.c', 'rbdesc.c', 'rbwin.c'):
        shutil.copyfile(SP / f, stage / f)
    adapter = stage / 'RamBlockWindows.cpp'
    shutil.copyfile(SP / 'kernel/rbwin_xnu_skeleton.cpp', adapter)
    # The adapter needs the same generated storage ABI headers the upstream
    # NativeRamBlock.cpp compiles against (prepare-storage-headers.py).
    abi = TREE / 'build/storage-abi/include'
    for name, src, is_c in (('sha256', stage / 'sha256.c', True),
                            ('rbdesc', stage / 'rbdesc.c', True),
                            ('rbwin', stage / 'rbwin.c', True),
                            ('RamBlockWindows', adapter, False)):
        objects.append(compile_one(name, src,
                                   extra_includes=[stage] + ([abi] if not is_c else []),
                                   c_language=is_c))

    # 3. Original IOBlockStorageDevice base implementation, unmodified from the
    #    kit-pinned open-source family (refer/IOStorageFamily, validated clean
    #    and pinned by the storage-headers step this same run). The first real
    #    kernel link named 45 undefined base members (gMetaClass, the virtual
    #    family, the _RESERVED slot implementations, vtable) imported by
    #    NativeRamBlock/RamBlockWindows/NativeAES-side code: a prelinked kernel
    #    links every force_load member statically, so the base classes must
    #    live in a linked archive. The kit's own Sheng recipe compiles the
    #    same file (with a late-renamed metaclass to coexist with the original
    #    class in the Apple collection); we link the pristine original for the
    #    smoke and keep the late-rename as a recorded R2b item in case boot
    #    shows duplicate-class effects. Same header set and TargetConditionals
    #    as the objects above, so vtable layouts agree inside this archive.
    # The family source intentionally implements its own deprecated entry
    # (IOBlockStorageDevice.cpp:209 calls doSynchronizeCache, marked
    # deprecated in its own header) - Apple builds it with that diagnostic
    # off, so we do the same for this one object.
    family = TREE / 'refer/IOStorageFamily/IOBlockStorageDevice.cpp'
    objects.append(compile_one('IOBlockStorageDevice', family,
                               extra_includes=[TREE / 'build/storage-abi/include'],
                               extra_flags=['-Wno-deprecated-declarations']))

    ARCHIVE.unlink(missing_ok=True)
    subprocess.run(['xcrun', 'ar', 'rcs', str(ARCHIVE), *[str(o) for o in objects]], check=True)
    subprocess.run(['xcrun', 'nm', '-g', str(ARCHIVE)], check=True)
    print(f's2b-staging: built {ARCHIVE} ({TRIPLE}) with {len(objects)} objects '
          f'(NativeRamBlock unmodified + RamBlockWindows skeleton + rbwin/rbdesc/sha256 cores '
          f'+ IOBlockStorageDevice base from the pinned family source)')


if __name__ == '__main__':
    main()
