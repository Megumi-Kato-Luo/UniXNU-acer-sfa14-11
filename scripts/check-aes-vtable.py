#!/usr/bin/env python3
"""Same-family gate for the AES binder: __ZTV9NativeAES's IOAESAccelerator-class slots in the
built kernel must line up slot-for-slot with the pinned 27.3 binary __ZTV16IOAESAccelerator,
and NO slot may hold a raw (unsigned/non-chained) address - that is the root cause (5) shape
the host audit of 2026-12-29 found in slots 277..284 (fixed by thunking every function pin).

usage: check-aes-vtable.py KERNEL.MACHO
"""
import struct
import sys

sys.path.insert(0, '/Users/luowenhao/WorkBuddy/UniXNU/kits/XnuPrelink')
from kc_image import Image  # noqa: E402

ORIG_KC = '/Users/luowenhao/WorkBuddy/UniXNU/out/ipsw/26C5035r/kernelcache.decompressed'
ORIG_SHA = 'd1003b5143ffd88439b4d45b6017f587171cfe6855660bed05370a2ea5db9fe9'
FIRST, LAST = 272, 284  # IOAESAccelerator-class slot indices (offsets = 16 + 8*i)


def sha256(path):
    import hashlib
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()


def names(image):
    out = {}
    for a, ns in image.symbols().items():
        for n in ns:
            out.setdefault(a, list(ns)[0])
    return out


def method(n):
    import re
    m = re.match(r'__ZNK?\d+(IOAESAccelerator|NativeAES)(.*)', n)
    return m.group(2) if m else n


def main():
    if sha256(ORIG_KC) != ORIG_SHA:
        raise SystemExit(f'{ORIG_KC} no longer matches the pinned kernelcache')
    kd = open(ORIG_KC, 'rb').read()
    ko = Image(kd, 0)
    _, fo = ko.entries['com.apple.iokit.IOCryptoAcceleratorFamily']
    kx = Image(kd, fo)
    kn = names(kx)
    for eid, (_a, efo) in ko.entries.items():
        try:
            for a, n in names(Image(kd, efo)).items():
                kn.setdefault(a, n)
        except Exception:
            pass
    dev_ztv = next(a for a, n in names(kx).items() if n == '__ZTV16IOAESAccelerator')

    bd = open(sys.argv[1], 'rb').read()
    ob = Image(bd, 0)
    fix = ob.fixups()
    bn = {}
    for _eid, (_a, efo) in ob.entries.items():
        try:
            for va, ns in Image(bd, efo).symbols().items():
                for n in ns:
                    bn.setdefault(va, list(ns)[0])
        except Exception:
            pass
    nrb = next(a for a, n in bn.items() if n == '__ZTV9NativeAES')

    FO = 0xfffffff007004000
    bad = 0
    for i in range(FIRST, LAST + 1):
        off = 16 + i * 8
        v, = struct.unpack_from('<Q', kd, kx.offset(dev_ztv + off, 8))
        real = kn.get((v & 0xFFFFFFFF) + 0xfffffe0007004000, '?')
        entry = fix.get(nrb + off)
        if entry is None:
            raw, = struct.unpack_from('<Q', bd, (nrb + off) - FO)
            print(f'FAIL slot{i}: raw unsigned qword {raw:016x} in __ZTV9NativeAES '
                  f'(root cause 5 shape - pin not thunked)')
            bad += 1
            continue
        got = bn.get(entry[0], '?')
        if got == real:
            continue  # binding pin/thunk onto the identical base method
        if got.startswith('__ZN9NativeAES') and method(got) == method(real):
            continue  # our override of the same-named base method
        print(f'FAIL slot{i}: kext={real} ours={got}')
        bad += 1
    if bad:
        raise SystemExit(f'{bad} AES vtable slot(s) drift or raw-pin regression')
    print(f'PASS: __ZTV9NativeAES matches the 27.3 IOAESAccelerator vtable across slots '
          f'{FIRST}..{LAST}, every slot chained/signed (no raw pins)')


if __name__ == '__main__':
    main()
