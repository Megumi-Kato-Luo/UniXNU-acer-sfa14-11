#!/bin/sh
# s2b_proto build + unit tests (evidence level: build and unit test; no device involved).
set -e
cd "$(dirname "$0")/.."
CC=${CC:-cc}
T=$(mktemp -d)
echo "== build =="
$CC -std=c11 -Wall -Wextra -Werror -o "$T/probe" probe.c sha256.c crc32.c gpt.c identify.c dbrdisk1.c rbdesc.c rbwin.c adt.c
echo BUILD PASS

"$T/probe" selftest

echo "== fixture =="
python3 test/make_fixture.py "$T/fixture.img" "$T/expected.json"
"$T/probe" gpt "$T/fixture.img" > "$T/gpt.out"
head -6 "$T/gpt.out"

echo "== pack p3 whole (system-like, zero holes) =="
"$T/probe" pack "$T/fixture.img" --part 3 --win 0,16384 --out "$T/p3.blob" > "$T/p3.out"
cat "$T/p3.out"
echo "== pack p4 whole (data-seed-like, sparse) =="
"$T/probe" pack "$T/fixture.img" --part 4 --win 0,32768 --out "$T/p4.blob" > "$T/p4.out"
cat "$T/p4.out"

echo "== validate =="
"$T/probe" validate "$T/p3.blob"
"$T/probe" validate "$T/p4.blob"

echo "== compare against python expectations =="
python3 - "$T" <<'PY'
import json, re, sys, os
T = sys.argv[1]
exp = json.load(open(f'{T}/expected.json'))
def parse(p):
    txt = open(p).read()
    m = re.search(r'blob=(\d+) extents=(\d+) logical=(\d+)', txt)
    i = re.search(r'seed_identity ([0-9a-f]{64})', txt)
    return dict(blob=int(m.group(1)), extents=int(m.group(2)), logical=int(m.group(3)), identity=i.group(1))
for part, key in ((3, 'expect_p3_whole'), (4, 'expect_p4_whole')):
    got = parse(f'{T}/p{part}.out'); want = exp[key]
    assert got['logical'] == want['logical_bytes'], (part, 'logical')
    assert got['extents'] == want['extents'], (part, 'extents', got['extents'], want['extents'])
    assert got['blob'] == want['blob_bytes'], (part, 'blob', got['blob'], want['blob_bytes'])
    assert got['identity'] == want['seed_identity'], (part, 'identity mismatch')
print('EXPECT PASS (extent counts, blob sizes, seedIdentity all match python reference)')
# GUID parity: the C parser must surface the unique PartitionGUID (entry +16)
# in canonical 8-4-4-4-12 text, never the PartitionTypeGUID (+0). Added after
# the 2026-12-26 device failure ("manifest part ... not in GPT"): the parser
# read +0 and the old fixture stored unique GUIDs there too, so no host test
# could catch it.
lines = open(f'{T}/gpt.out').read().splitlines()
assert lines[0] == 'disk 11112222-3333-4444-5555-666677778888 usable 34-131038', lines[0]
gotp = []
for l in lines[1:]:
    m = re.match(r'p\d+ ([0-9a-f-]{36}) lba (\d+)\.\.(\d+)', l)
    assert m, l
    gotp.append((m.group(1), int(m.group(2)), int(m.group(3))))
wantp = [(p['guid'], p['first_lba'], p['last_lba']) for p in exp['partitions']]
assert gotp == wantp, ('GPT GUID parity', gotp, wantp)
assert wantp[1][0] != 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b', 'fixture layout degenerated'
print('GPT GUID PARITY PASS (unique PartitionGUID surfaced in canonical text, type-GUID slot exercised)')
PY

echo "== adversarial: corrupted blobs must be rejected =="
python3 - "$T" <<'PY'
import os, struct, subprocess, sys
T = sys.argv[1]
blob = open(f'{T}/p3.blob', 'rb').read()
def bad(name, data):
    p = f'{T}/bad_{name}.bin'
    open(p, 'wb').write(data)
    r = subprocess.run([f'{T}/probe', 'validate', p], capture_output=True, text=True)
    assert r.returncode != 0 and 'REJECT' in r.stdout, (name, r.stdout)
v = bytearray(blob); struct.pack_into('<I', v, 8, 2);        bad('version', bytes(v))
v = bytearray(blob); struct.pack_into('<I', v, 12, 512);     bad('pagesize', bytes(v))
v = bytearray(blob); struct.pack_into('<Q', v, 24, 999);     bad('count', bytes(v))
v = bytearray(blob) + b'\x00' * 4096;                        bad('trailing', bytes(v))
v = bytearray(blob); lg = struct.unpack_from('<Q', v, 16)[0]; struct.pack_into('<Q', v, 16, lg | 512); bad('unaligned_logical', bytes(v))
v = bytearray(blob[:100]);                                   bad('truncated', bytes(v))
print('ADVERSARIAL PASS (6/6 rejected)')
PY

echo "== big-seed identity (logical > 2 GiB) vs independent reference =="
python3 test/make_bigseed.py "$T" > "$T/big.expected"
"$T/probe" validate "$T/big1.blob"
"$T/probe" validate "$T/big2.blob"
"$T/probe" identity "$T/big1.blob" > "$T/big1.out"
"$T/probe" identity "$T/big2.blob" > "$T/big2.out"
"$T/probe" identity "$T/small3.blob" > "$T/small3.out"
python3 - "$T" <<'PY'
import sys
T = sys.argv[1]
small_want, big_want = open(f'{T}/big.expected').read().split()
def ident(p):
    line = open(p).read().split()
    assert line[0] == 'identity', line
    return line[1]
i1, i2, i3 = ident(f'{T}/big1.out'), ident(f'{T}/big2.out'), ident(f'{T}/small3.out')
assert i1 == big_want, ('big1', i1, big_want)
assert i2 == big_want, ('big2 zero-page-inside-extent', i2, big_want)
assert i3 == small_want, ('small3 interior hole parity', i3, small_want)
print('BIGSEED PASS (big path == python reference incl. skipped interior zero pages; small path hole parity too)')
PY

echo "== ADT slot walker parity vs tools/s2b_pack/adt_slots.py =="
A=../tools/s2b_pack/adt_slots.py
python3 - "$T" <<'PY'
import sys, os
sys.path.insert(0, os.path.join('..', 'tools', 's2b_pack'))
import adt_slots as A
T = sys.argv[1]
open(f'{T}/mini.dtb', 'wb').write(A.build_minifdt())
PY
python3 "$A" fdt2adt "$T/mini.dtb" "$T/adt0.bin"
python3 "$A" place "$T/adt0.bin" "$T/adt1.bin"
"$T/probe" adtfind "$T/adt1.bin" chosen/memory-map/RamBlockWindows
"$T/probe" adtfind "$T/adt1.bin" chosen/memory-map/PackedRAMDisk
"$T/probe" adtpatch "$T/adt1.bin" "$T/adt2.bin" chosen/memory-map/RamBlockWindows 0x880000000 640
if "$T/probe" adtfind "$T/adt1.bin" chosen/memory-map/NoSuchProp; then echo "ADT missing-prop accepted"; exit 1; fi
python3 - "$T" <<'PY' "$A"
import struct, subprocess, sys, os
T, A = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join('..', 'tools', 's2b_pack'))
import adt_slots as Mod
b1 = open(f'{T}/adt1.bin', 'rb').read()
t1 = Mod.adt_parse(b1)
off, ln = Mod.walk_find(t1, 'RamBlockWindows')
assert ln == 16, ln
# C adtpatch wrote the pair at the SAME offset python computes:
b2 = open(f'{T}/adt2.bin', 'rb').read()
assert len(b2) == len(b1), 'length changed'
assert struct.unpack_from('<QQ', b2, off) == (0x880000000, 640), 'C/python offset parity'
assert b2[:off] == b1[:off] and b2[off+16:] == b1[off+16:], 'C touched more than 16B'
st = Mod.check(Mod.adt_parse(b2))
assert struct.unpack('<QQ', st['RamBlockWindows']) == (0x880000000, 640)
# truncated blob must be rejected by the C walker (Offset==Size rule)
open(f'{T}/trunc.adt', 'wb').write(b1[:-4])
print('ADTWALK PASS (C found+patched at exactly the python-computed offset; 16B-only touch verified)')
PY
if "$T/probe" adtfind "$T/trunc.adt" chosen/memory-map/PackedRAMDisk; then echo "ADT truncated accepted"; exit 1; fi
if "$T/probe" adtfind "$T/adt1.bin" chosen/nope/RamBlockWindows; then echo "ADT bad-node accepted"; exit 1; fi
echo "ADT adversarial PASS (truncated + bad node path rejected)"

echo "ALL PASS ($T)"
