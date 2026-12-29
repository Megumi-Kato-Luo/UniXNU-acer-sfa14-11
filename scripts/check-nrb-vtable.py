#!/usr/bin/env python3
"""Root-cause-6 gate: the built kernel's __ZTV14NativeRamBlock vtable must line up,
slot for slot, with the 27.3 binary IOBlockStorageDevice vtable in the pinned
kernelcache (our overrides replace the same-named base method; every other slot
must name the identical IOBlockStorageDevice/IOService base method via a binding pin).

usage: check-nrb-vtable.py KERNEL.MACHO
"""
import re
import struct
import subprocess
import sys

sys.path.insert(0, '/Users/luowenhao/WorkBuddy/UniXNU/kits/XnuPrelink')
from kc_image import Image  # noqa: E402

ORIG_KC = '/Users/luowenhao/WorkBuddy/UniXNU/out/ipsw/26C5035r/kernelcache.decompressed'
ORIG_SHA = 'd1003b5143ffd88439b4d45b6017f587171cfe6855660bed05370a2ea5db9fe9'
FIRST, LAST = 0x890, 0xa18  # IOBlockStorageDevice-class slot range, byte offsets from vptr


def sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 22), b''):
            h.update(chunk)
    return h.hexdigest()


def method(n):
    """Strip the class prefix of an _ZN<len><class><method> mangled name."""
    m = re.match(r'__ZN\d+(IOBlockStorageDevice|NativeRamBlock)(.*)', n)
    return m.group(2) if m else n


def main():
    if sha256(ORIG_KC) != ORIG_SHA:
        raise SystemExit(f'{ORIG_KC} no longer matches the pinned kernelcache')
    kd = open(ORIG_KC, 'rb').read()
    kouter = Image(kd, 0)
    _, fo = kouter.entries['com.apple.iokit.IOStorageFamily']
    kext = Image(kd, fo)
    knames = {}
    for _eid, (_a, efo) in kouter.entries.items():
        try:
            for a, ns in Image(kd, efo).symbols().items():
                knames.setdefault(a, list(ns)[0])
        except Exception:
            pass
    dev_ztv = next(a for a, ns in kext.symbols().items()
                   if '__ZTV20IOBlockStorageDevice' in ns)

    bd = open(sys.argv[1], 'rb').read()
    bouter = Image(bd, 0)
    fix = bouter.fixups()
    bnames = {}
    for _eid, (a, efo) in bouter.entries.items():
        try:
            for va, ns in Image(bd, efo).symbols().items():
                bnames.setdefault(va, list(ns)[0])
        except Exception:
            pass
    nrb_ztv = next(a for a, ns in bnames.items() if ns == '__ZTV14NativeRamBlock')

    bad = 0
    for off in range(FIRST, LAST + 8, 8):
        v, = struct.unpack_from('<Q', kd, kext.offset(dev_ztv + off, 8))
        real = knames.get((v & 0xFFFFFFFF) + 0xfffffe0007004000, '?')
        entry = fix.get(nrb_ztv + off)
        got = bnames.get(entry[0], '?') if entry else None
        if got is None:
            ok = real in ('?', '___cxa_pure_virtual')
        elif real == '___cxa_pure_virtual':
            ok = True  # a pure base slot: any implementation we place is fine
        elif got == real:
            ok = True  # base method (binding pin/thunk) or shared IOService method
        elif got.startswith('__ZN14NativeRamBlock') and real.startswith('__ZN20IOBlockStorageDevice') \
                and method(got) == method(real):
            ok = True  # our override of the same-named base method
        else:
            ok = False
        if not ok:
            bad += 1
            print(f'MISMATCH vptr+{off:#05x}: kext={subprocess.run(["xcrun", "c++filt"], input=real, text=True, capture_output=True).stdout.strip()}')
            print(f'                      ours={subprocess.run(["xcrun", "c++filt"], input=got or "(unfixed)", text=True, capture_output=True).stdout.strip()}')
    if bad:
        raise SystemExit(f'{bad} vtable slot(s) drift against the 27.3 binary (root cause 6 regression)')
    print(f'PASS: __ZTV14NativeRamBlock matches the 27.3 IOBlockStorageDevice vtable '
          f'across vptr+{FIRST:#x}..{LAST:#x} ({(LAST - FIRST) // 8 + 1} slots)')


if __name__ == '__main__':
    main()
