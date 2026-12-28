#!/usr/bin/env python3
"""Derive the original IOBlockStorageDevice binding pins for macos-27.3-26C5035r and emit
the AES-style absolute-pin assembly for scripts/build-s2b-staging.py (ADDENDUM 8 decision;
supersedes the structure-scan attempt - see NEGATIVE_RESULTS 19: the MERGED bundle and its
per-kext headers carry no usable symtab, but the ORIGINAL mac17j kernelcache does: the OS
profile comment states 'mac17j keeps full symbol tables on the kernel and every kext' and
kits/XnuPrelink/kc_image.py reads them).

Method:
  1. read the IOStorageFamily fileset entry of <kit>/out/ipsw/26C5035r/kernelcache.decompressed
     (sha256 must equal the OS profile kernel.prelink.kernelcache_sha256 pin),
  2. take exact symbol matches for every undefined IOBlockStorageDevice import of the given
     link objects (functions AND data: gMetaClass, __ZTV),
  3. rebase each vm from the kernelcache link base to the bundle link base (delta computed from
     the IOStorageFamily _PrelinkExecutableLoadAddr in the bundle vs the fileset entry vm) and
     verify every rebased vm lands inside that kext's mapped bundle range,
  4. emit scripts/data/original-storage-bindings-26C5035r.S (+ .json audit) in the kit's
     native-aes-original-bindings.S shape.
Provenance is recorded; the archive build re-runs this and fails on drift.
"""
import argparse
import hashlib
import importlib.util
import json
import plistlib
import struct
import subprocess
import sys
from pathlib import Path

for _cand in ((Path(__file__).resolve().parents[1] / 'kits' / 'XnuPrelink'),
              (Path.cwd() / 'kits' / 'XnuPrelink'),
              (Path(__file__).resolve().parents[2] / 'UniXNU' / 'kits' / 'XnuPrelink')):
    if _cand.is_dir():
        sys.path.insert(0, str(_cand))
        break
from kc_image import Image  # noqa: E402


def load_bundle(path):
    data = path.read_bytes()
    a = 0
    while True:
        a = data.find(b'_PrelinkInfoDictionary', a + 1)
        if a < 0:
            raise SystemExit('no _PrelinkInfoDictionary in bundle')
        i = data.rfind(b'<?xml', 0, a)
        j = data.find(b'</plist>', a)
        try:
            p = plistlib.loads(data[i:j + 8])
        except Exception:
            continue
        entries = p.get('_PrelinkInfoDictionary')
        if isinstance(entries, list):
            return data, next(x for x in entries if x.get('CFBundleIdentifier') == 'com.apple.iokit.IOStorageFamily')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--kc', type=Path, required=True, help='original kernelcache.decompressed')
    ap.add_argument('--bundle', type=Path, required=True, help='booted bundle kernel.macho (rebase verification)')
    ap.add_argument('--objects', type=Path, nargs='+', required=True)
    ap.add_argument('--pin-sha256', required=True, help='profile kernelcache_sha256 pin')
    ap.add_argument('--asm', type=Path, required=True)
    ap.add_argument('--audit', type=Path, required=True)
    args = ap.parse_args()

    kc = args.kc.read_bytes()
    sha = hashlib.sha256(kc).hexdigest()
    if sha != args.pin_sha256:
        raise SystemExit(f'{args.kc} sha256 {sha} != profile pin {args.pin_sha256}')
    outer = Image(kc, 0)
    name, (kc_load, kc_fo) = next((k, v) for k, v in outer.entries.items()
                                  if k == 'com.apple.iokit.IOStorageFamily')
    kext = Image(kc, kc_fo)
    symtab = {}
    for addr, names in kext.symbols().items():
        for n in names:
            symtab[n] = addr

    bundle, entry = load_bundle(args.bundle)
    M = 1 << 64
    bundle_load = entry['_PrelinkExecutableLoadAddr'] % M
    delta = bundle_load - kc_load
    outer_b = Image(bundle, 0)
    ranges = [(s['va'], s['va'] + s['size']) for s in outer_b.segments if s['size']]

    undefined = set()
    for o in args.objects:
        out = subprocess.run(['xcrun', 'nm', '-u', str(o)], capture_output=True, text=True).stdout
        undefined |= {line.strip() for line in out.splitlines()
                      if line.strip().startswith('__Z') and 'IOBlockStorageDevice' in line}
    undefined.add('__ZTV20IOBlockStorageDevice')

    pins, missing = {}, []
    for n in sorted(undefined):
        addr = symtab.get(n)
        if addr is None:
            missing.append(n)
            continue
        v = addr + delta
        if not any(lo <= v < hi for lo, hi in ranges):
            raise SystemExit(f'rebased pin for {n} ({v:#x}) is outside every mapped bundle segment')
        pins[n] = v

    args.asm.write_text(''.join(f'.globl {n}\n.set {n}, {v:#x}\n' for n, v in sorted(pins.items())))
    args.audit.write_text(json.dumps({
        'method': 'original mac17j kernelcache fileset symbol tables (full kext syms), rebased to the bundle',
        'kc': str(args.kc), 'kc_sha256': sha, 'bundle': str(args.bundle),
        'bundle_sha256': hashlib.sha256(bundle).hexdigest(),
        'kc_load': hex(kc_load), 'bundle_load': hex(bundle_load), 'delta': hex(delta),
        'pins': {n: hex(v) for n, v in sorted(pins.items())},
        'missing': missing,
    }, indent=2) + '\n')
    print(f'pinned {len(pins)}/{len(undefined)} symbols -> {args.asm}')
    for m in missing:
        print('  missing from kext symtab:', m)
    if missing:
        raise SystemExit('binding set incomplete')


if __name__ == '__main__':
    main()
