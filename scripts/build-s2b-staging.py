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
  * original-storage-bindings.S/.o - NOT an embedded copy any more (changed 2026-12-28
    after rounds 63/64): the pristine base class compiled here made IOStorageFamily's
    kmod start fail on device with kOSMetaClassDuplicateClass (0xdc00400a); OSMetaClass
    rolled back the kext's whole class list (OSX target logs instead of panicking), so
    IOMedia/IOBlockStorageDriver/partition schemes/IOMediaBSDClient never registered and
    the mountroot wait could never match (ADDENDUM 6/8). The canonical kit route
    (build-virtio-mmio-bindings.py for RamBlock, proven on dizi-rchen14b) keeps the
    imports undefined and pins them to the ORIGINAL class inside the prelinked
    IOStorageFamily. Pins are re-derived every build from the profile-pinned original
    mac17j kernelcache fileset symtab (it keeps full kext symbol tables; sha256 checked
    against the OS profile), rebased to the last prelinked layout image and verified:
    every function pin must match Apple's own bytes in BOTH images, and every pin must
    land in the kext's mapped bundle extent. EVERY function pin is emitted as a
    self-contained jump thunk (root cause 4: ld64 veneers extern-absolute BRANCH26 calls
    and the prelink merge eats them; root cause 5 device 2026-12-29 v9: raw absolute
    kext addresses in our vtable slots fail arm64e IA authentication -
    IOService::probeCandidates+0xaa0 braa -> IOBlockStorageDevice::init, esr 0x72000000);
    data pins referenced only as addresses
    (gMetaClass, the vtable) stay absolute .set, exactly like the AES binder.

Open items unchanged (see the skeleton header): O1 service matching,
O2 liveness gate hardening, O3 DarwinBoot window-return exclusion,
O4 read-only contract (enforced in the skeleton: kIODirectionIn only,
reportWriteProtection true).

Evidence level after this wiring: build level for the archive (objects
audited); device level remains open until the R2 board round boots and the
in-boot two-side seed comparison closes.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from kernel_target import TRIPLE, check_object

TREE = Path(__file__).resolve().parents[1]
DEVICE = Path(os.environ['UNIXNU_DEVICE'])
SP = DEVICE / 's2b_proto'
OUT = TREE / 'build/ram-block'
ARCHIVE = OUT / 'libRamBlock.a'
RECIPE = TREE / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json'
ORIGINAL_KC_SHA256 = 'd1003b5143ffd88439b4d45b6017f587171cfe6855660bed05370a2ea5db9fe9'


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_original_kc():
    env = os.environ.get('UNIXNU_KERNELCACHE')
    if env:
        return Path(env)
    node = TREE
    for _ in range(6):
        node = node.parent
        cand = node / 'ipsw'
        if cand.is_dir():
            for build in sorted(cand.iterdir()):
                kc = build / 'kernelcache.decompressed'
                if kc.is_file():
                    return kc
    raise SystemExit('original kernelcache not found under an out/ipsw directory')


def find_layout_image():
    work = TREE.parent
    macho = work / 'kernel/kernel.macho'
    record = work / 'kernel/kernel.json'
    if macho.is_file() and record.is_file():
        try:
            data = json.loads(record.read_text())
            if not data.get('prelink_skipped') and data.get('candidate_sha256') == sha256(macho):
                return macho
        except (json.JSONDecodeError, KeyError):
            pass
    bundles = []
    node = work
    for _ in range(5):
        node = node.parent
        bundles += list(node.glob('*/esp-*/esp/EFI/UniXNU/Payloads/kernel.macho'))
        bundles += list(node.glob('acer-sfa14-11/esp-*/esp/EFI/UniXNU/Payloads/kernel.macho'))
    bundles = sorted(set(bundles), key=lambda p: p.stat().st_mtime, reverse=True)
    if not bundles:
        raise SystemExit('no prelinked fileset image found to derive the storage binding layout from')
    return bundles[0]


def bundle_storage_entry(data):
    import plistlib
    at = 0
    while True:
        at = data.find(b'_PrelinkInfoDictionary', at + 1)
        if at < 0:
            raise SystemExit('layout image has no _PrelinkInfoDictionary')
        i = data.rfind(b'<?xml', 0, at)
        j = data.find(b'</plist>', at)
        try:
            p = plistlib.loads(data[i:j + 8])
        except Exception:
            continue
        entries = p.get('_PrelinkInfoDictionary')
        if isinstance(entries, list):
            return p, next(x for x in entries if x.get('CFBundleIdentifier') == 'com.apple.iokit.IOStorageFamily')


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

    # 3. Original IOBlockStorageDevice bindings (ADDENDUM 8; replaces the embedded base
    #    class copy that made IOStorageFamily fail to start on device). Collect every
    #    undefined base import of the objects above, resolve each name in the ORIGINAL
    #    mac17j kernelcache's IOStorageFamily fileset symtab (profile sha pinned),
    #    rebase onto the last prelinked layout image, verify extent and Apple's own
    #    function bytes at every code pin, then emit absolute pins (.set) for address
    #    references and jump thunks for branch references (root-cause-4 lesson).
    imports = set()
    for o in objects:
        out = subprocess.run(['xcrun', 'nm', '-u', str(o)], capture_output=True, text=True).stdout
        imports |= {line.strip() for line in out.splitlines()
                    if line.strip().startswith('__Z') and 'IOBlockStorageDevice' in line}
    imports.add('__ZTV20IOBlockStorageDevice')
    sys.path.insert(0, str(TREE / 'kits/XnuPrelink'))
    from kc_image import Image
    kc_path = find_original_kc()
    if sha256(kc_path) != ORIGINAL_KC_SHA256:
        raise SystemExit(f'{kc_path} does not match the OS profile kernelcache pin')
    layout_path = find_layout_image()
    layout = layout_path.read_bytes()
    kc_outer = Image(kc_path.read_bytes(), 0)
    kc_load, kc_fo = kc_outer.entries['com.apple.iokit.IOStorageFamily']
    kc_kext = Image(kc_outer.data, kc_fo)
    kext_syms = {n: a for a, names in kc_kext.symbols().items() for n in names}
    kext_exec = next(s for s in kc_kext.segments if s['name'] == '__TEXT_EXEC')
    bundle, entry = bundle_storage_entry(layout)
    delta = (entry['_PrelinkExecutableLoadAddr'] % (1 << 64)) - kc_load
    outer_b = Image(layout, 0)
    ranges = [(s['va'], s['va'] + s['size']) for s in outer_b.segments if s['size']]
    pins = {}
    for name in sorted(imports):
        at = kext_syms.get(name)
        if at is None:
            raise SystemExit(f'original IOStorageFamily symtab has no {name}')
        want = at + delta
        if not any(lo <= want < hi for lo, hi in ranges):
            raise SystemExit(f'rebased pin {want:#x} for {name} outside every mapped segment')
        is_code = kext_exec['va'] <= at < kext_exec['va'] + kext_exec['size']
        if is_code:
            a = kc_kext.offset(at, 64)
            b = outer_b.offset(want, 64)
            if kc_outer.data[a:a + 64] != layout[b:b + 64]:
                raise SystemExit(f'code at pin {want:#x} for {name} is not byte-identical to the original')
        pins[name] = (want, is_code)
    # EVERY function pin becomes a kernel-local jump thunk. Two device-proven reasons:
    # 1) ld64 routes BRANCH26 calls to extern-absolute symbols through veneers the kit's
    #    prelink merge later overwrites (root cause 4, ADDENDUM 5);
    # 2) vtable slots filled with raw absolute kext addresses fail arm64e IA authentication
    #    when IOKit dispatches virtual calls (root cause 5, device 2026-12-29 v9:
    #    IOService::probeCandidates+0xaa0 braa -> IOBlockStorageDevice::init x8 with
    #    x9=0x80000001, esr 0x72000000; 35 of NativeRamBlock's vtable slots point at pins).
    # A thunk is a real in-image function, so ld64 emits proper AUTH entries for both
    # branches and vtable slots. Data pins (gMetaClass, the vtable) keep absolute .set.
    thunked = {n for n, (_, code) in pins.items() if code}
    pieces = ['.section __TEXT_EXEC,__text\n.p2align 2\n']
    for name, (address, _code) in sorted(pins.items()):
        if name in thunked:
            pieces.append(f'.globl {name}\n{name}:\n'
                          f'\tmovz x16, #0x{address & 0xFFFF:x}\n'
                          f'\tmovk x16, #0x{(address >> 16) & 0xFFFF:x}, lsl #16\n'
                          f'\tmovk x16, #0x{(address >> 32) & 0xFFFF:x}, lsl #32\n'
                          f'\tmovk x16, #0x{(address >> 48) & 0xFFFF:x}, lsl #48\n'
                          f'\tbr x16\n')
        else:
            pieces.append(f'.globl {name}\n.set {name}, {address:#x}\n')
    bindings_source = OUT / 'original-storage-bindings.S'
    bindings_source.write_text(''.join(pieces))
    bindings_o = OUT / 'original-storage-bindings.o'
    subprocess.run(['xcrun', 'clang', '-target', TRIPLE, '-Werror', '-Wno-incompatible-sysroot',
                    '-c', str(bindings_source), '-o', str(bindings_o)], check=True)
    objects.append(bindings_o)
    (OUT / 'storage-bindings.json').write_text(json.dumps({
        'original_kernelcache': str(kc_path), 'original_sha256': sha256(kc_path),
        'layout_image': str(layout_path), 'layout_sha256': hashlib.sha256(layout).hexdigest(),
        'rebase_delta': hex(delta), 'thunked_pins': sorted(thunked),
        'pins': {n: hex(v) for n, (v, _c) in sorted(pins.items())},
        'original_code_modified': False,
    }, indent=2) + '\n')

    ARCHIVE.unlink(missing_ok=True)
    subprocess.run(['xcrun', 'ar', 'rcs', str(ARCHIVE), *[str(o) for o in objects]], check=True)
    subprocess.run(['xcrun', 'nm', '-g', str(ARCHIVE)], check=True)
    print(f's2b-staging: built {ARCHIVE} ({TRIPLE}) with {len(objects)} objects '
          f'(NativeRamBlock unmodified + RamBlockWindows skeleton + rbwin/rbdesc/sha256 cores '
          f'+ original IOBlockStorageDevice import thunks/pins, no embedded class copy)')


if __name__ == '__main__':
    main()
