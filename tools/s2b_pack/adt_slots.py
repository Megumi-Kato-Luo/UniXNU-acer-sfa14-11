#!/usr/bin/env python3
"""Pack-stage ADT slot pre-placement for the S2b handoff (board-side).

Why this exists (DarwinBoot 980cb3c6 source review, 2026-12-25 round 18):
  - Boot() reads "<KernelPath>.adt" from the boot volume itself and REJECTS
    Request->DeviceTree (must be NULL); the ADT is never resized.
  - AdtNode() only finds existing properties; the loader fills slots with
    in-place 16-byte writes (phys, len). Symmetric rule: if an input is
    present its slot must exist and be zero, if absent the slot must be
    absent. So the pack step MUST pre-place exact-size zero slots.
  - Baseline precedent: pack-stage1-esp.py check_trust_mapping() asserts the
    generated ADT carries exactly one empty 16-byte /chosen/memory-map
    TrustCache (and optional GpuAddon) placeholder. This tool is the same
    mechanism extended with our S2b slots.

Slots (all under /chosen/memory-map):
  PackedRAMDisk    16B zeros  channel A: DBRDISK1 blob (also sets KeepPacked)
  TrustCache       16B zeros  VerifiedRoot chain (baseline precedent)
  RamBlockWindows  16B zeros  channel B: pointer to the RbHeader handoff block

Formats: input may be a plain FDT/DTB (converted to Apple-style ADT, the same
nested format pack-stage1-esp.py walks: node = u32 nprops + u32 nchildren,
prop = 32B name + u32 length(low 24 bits) + 4-aligned data; every node has a
`name` property) or an already-generated ADT blob.

Subcommands:
  fdt2adt   IN: dtb file           OUT: adt file
  place     IN: adt file           OUT: adt with zero slots pre-placed
  check     IN: adt file           verify required slots exist, zero, unique
  fill      IN: adt file           in-place same-length patch of a slot to
                                   (phys, len) u64 pair (mirrors the
                                   WriteUnaligned64 contract; used by the
                                   runtime step that rewrites the .adt on the
                                   boot ESP before starting DarwinBoot)
  selftest  synthetic FDT + ADT round-trips and adversarial cases

Evidence level: build and unit test (host). Nothing here has run against a
real board ADT or device yet.
"""
import argparse
import struct
import sys

# FDT (dtc) constants
FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9

# ADT walk helpers (same layout the baseline check_trust_mapping() parses)
def adt_parse(blob):
    """Parse an ADT blob into a tree (name, {prop: bytes}, [order], [children])
    and verify it consumes the buffer exactly. Mirrors the baseline visit()
    rules: duplicate or truncated properties are errors."""

    def node(p):
        nprops, nchildren = struct.unpack_from('<II', blob, p)
        p += 8
        props = {}
        order = []
        for _ in range(nprops):
            name, length = struct.unpack_from('<32sI', blob, p)
            p += 36
            name = name.rstrip(b'\0')
            length &= 0xFFFFFF
            if name in props or length > len(blob) - p:
                raise ValueError('duplicate or truncated ADT property')
            props[name] = blob[p:p + length]
            order.append(name)
            p += (length + 3) & ~3
        if b'name' not in props:
            raise ValueError('ADT node without name property')
        kids = []
        for _ in range(nchildren):
            p, k = node(p)
            kids.append(k)
        return p, (props[b'name'].rstrip(b'\0'), props, order, kids)

    end, tree = node(0)
    if end != len(blob):
        raise ValueError(f'ADT trailing bytes: consumed {end} of {len(blob)}')
    return tree

def adt_emit(tree):
    name, props, order, kids = tree
    out = struct.pack('<II', len(order), len(kids))
    for nm in order:
        data = props[nm]
        out += nm.ljust(32, b'\0')[:32] + struct.pack('<I', len(data)) + data
        out += b'\0' * ((-len(data)) & 3)
    for k in kids:
        out += adt_emit(k)
    return out

# ---------------------------------------------------------------- FDT -> ADT
def fdt2adt(fdt):
    hdr = struct.unpack_from('>10I', fdt, 0)
    (magic, totalsize, off_struct, off_strings, off_rsvmap, version,
     last_comp_version, boot_cpuid_phys, size_strings, size_struct) = hdr
    if magic != FDT_MAGIC or version < 16:
        raise ValueError('not an FDT blob (magic/version)')
    if totalsize != len(fdt):
        raise ValueError('FDT totalsize mismatch')
    strings = fdt[off_strings:off_strings + size_strings]
    buf = fdt[off_struct:off_struct + size_struct]

    def cstr(b, i):
        j = b.index(b'\0', i)
        return b[i:j]

    def prop(sname, val):
        return sname, val

    def parse_node():
        # current token must be BEGIN_NODE
        tok, = struct.unpack_from('>I', buf, p[0]); p[0] += 4
        if tok != FDT_BEGIN_NODE:
            raise ValueError('expected BEGIN_NODE')
        name = cstr(buf, p[0]); p[0] += len(name) + 1; p[0] = (p[0] + 3) & ~3
        props = [(b'name', name)]
        kids = []
        while True:
            tok, = struct.unpack_from('>I', buf, p[0]); p[0] += 4
            if tok == FDT_PROP:
                plen, nameoff = struct.unpack_from('>II', buf, p[0]); p[0] += 8
                val = buf[p[0]:p[0] + plen]; p[0] = (p[0] + plen + 3) & ~3
                props.append((cstr(strings, nameoff), val))
            elif tok == FDT_BEGIN_NODE:
                p[0] -= 4
                kids.append(parse_node())
            elif tok == FDT_END_NODE:
                break
            elif tok == FDT_NOP:
                continue
            else:
                raise ValueError(f'unexpected token {tok} in node {name!r}')
        return (name, props, kids)

    p = [0]
    root = parse_node()
    tok, = struct.unpack_from('>I', buf, p[0])
    while tok == FDT_NOP:
        p[0] += 4
        tok, = struct.unpack_from('>I', buf, p[0])
    if tok != FDT_END:
        raise ValueError('expected FDT_END after root')

    def conv(node):
        name, props, kids = node
        order, pd = [], {}
        for sn, val in props:
            if sn in pd:
                raise ValueError(f'duplicate FDT property {sn!r} in {name!r}')
            pd[sn] = val
            order.append(sn)
        return (name, pd, order, [conv(k) for k in kids])

    return conv(root)

# ------------------------------------------------------- slot placement (ADT)
MEMORY_MAP = b'memory-map'
CHOSEN = b'chosen'

def find_child(tree, name):
    for k in tree[3]:
        if k[0] == name:
            return k
    return None

def ensure_node(parent, name):
    kid = find_child(parent, name)
    if kid is None:
        kid = (name, {b'name': name}, [b'name'], [])
        parent[3].append(kid)
    return kid

def mm_node(adt_root, create=True):
    chosen = find_child(adt_root, CHOSEN)
    if chosen is None:
        if not create:
            return None
        chosen = ensure_node(adt_root, CHOSEN)
    mm = find_child(chosen, MEMORY_MAP)
    if mm is None:
        if not create:
            return None
        mm = ensure_node(chosen, MEMORY_MAP)
    return mm

REQUIRED_SLOTS = {b'PackedRAMDisk': 16}
OPTIONAL_SLOTS = {b'RamBlockWindows': 16}
# DarwinBoot pairing rule (980cb3c6 Boot(), ~lines 1100-1117): a TrustCache
# slot may only exist when <KernelPath>.trustcache ships on the volume, and
# the RAMDisk/PackedRAMDisk slot only when Request->Ramdisk is non-NULL.
# Slot present without its input (or vice versa) => EFI_UNSUPPORTED.
TRUST_SLOT = b'TrustCache'

def place(adt_root, with_windows=True, with_trust=True, with_packed=True):
    mm = mm_node(adt_root, create=True)
    want = {}
    if with_packed:
        want.update(REQUIRED_SLOTS)
    if with_trust:
        want[TRUST_SLOT] = 16
    if with_windows:
        want.update(OPTIONAL_SLOTS)
    changed = []
    for pn, size in sorted(want.items()):
        if pn in mm[1]:
            if mm[1][pn] != bytes(size):
                raise ValueError(f'slot {pn.decode()} exists with non-zero value; refusing')
        else:
            mm[1][pn] = bytes(size)
            mm[2].append(pn)
            changed.append(pn.decode())
    return changed

def check(adt_root, expect_windows=True, expect_trust=True, expect_packed=True):
    mm = mm_node(adt_root, create=False)
    if mm is None:
        raise ValueError('no /chosen/memory-map node')
    want = {}
    if expect_packed:
        want.update(REQUIRED_SLOTS)
    if expect_trust:
        want[TRUST_SLOT] = 16
    if expect_windows:
        want.update(OPTIONAL_SLOTS)
    for pn, size in want.items():
        if pn not in mm[1]:
            raise ValueError(f'missing slot {pn.decode()}')
        if len(mm[1][pn]) != size:
            raise ValueError(f'slot {pn.decode()} has length {len(mm[1][pn])}, want {size}')
    # negative expectations: a slot that must NOT exist (DarwinBoot rejects
    # input-less RAMDisk/PackedRAMDisk slots; channel B packs omit them)
    if not expect_packed:
        for pn in REQUIRED_SLOTS:
            if pn in mm[1]:
                raise ValueError(f'slot {pn.decode()} present but must be absent for this pack')
    if not expect_windows and b'RamBlockWindows' in mm[1]:
        raise ValueError('slot RamBlockWindows present but must be absent for this pack')
        # zero == pre-placed; non-zero == already filled (allowed, reported)
    present = set(mm[1]) - {b'name'} - set(want) - set(REQUIRED_SLOTS) - set(OPTIONAL_SLOTS) - {TRUST_SLOT}
    extra = present - {b'RAMDisk', b'GpuAddon', b'RootPolicies'}  # baseline-known others
    if extra:
        raise ValueError(f'unknown memory-map properties: {sorted(extra)}')
    return {pn.decode(): mm[1][pn] for pn in sorted(mm[1]) if pn != b'name'}

def fill(adt_root, prop, phys, length):
    mm = mm_node(adt_root, create=False)
    if mm is None or prop.encode() not in mm[1]:
        raise ValueError(f'slot {prop} not pre-placed; pack step must place it first')
    data = mm[1][prop.encode()]
    if len(data) != 16:
        raise ValueError(f'fill only supports 16-byte (phys,len) slots, {prop} is {len(data)}')
    mm[1][prop.encode()] = struct.pack('<QQ', phys, length)

def walk_find(adt_root, prop):
    """offset/length of property payload inside the serialized ADT (for the
    byte-level in-place patch contract test)."""
    blob = adt_emit(adt_root)

    def node(p):
        nprops, nchildren = struct.unpack_from('<II', blob, p)
        p += 8
        for _ in range(nprops):
            name, length = struct.unpack_from('<32sI', blob, p)
            p += 36
            name = name.rstrip(b'\0')
            length &= 0xFFFFFF
            if name == prop.encode():
                return p, length
            p += (length + 3) & ~3
        for _ in range(nchildren):
            r = node(p)
            if r:
                return r
            p = skip(p)
        return None

    def skip(p):
        nprops, nchildren = struct.unpack_from('<II', blob, p)
        p += 8
        for _ in range(nprops):
            _, length = struct.unpack_from('<32sI', blob, p)
            p += 36 + ((length & 0xFFFFFF) + 3) & ~3
        for _ in range(nchildren):
            p = skip(p)
        return p

    return node(0)

# ------------------------------------------------------------------ commands
def cmd_fdt2adt(a):
    tree = fdt2adt(open(a.infile, 'rb').read())
    open(a.outfile, 'wb').write(adt_emit(tree))
    print(f'fdt2adt: {a.infile} -> {a.outfile}')

def cmd_place(a):
    blob = open(a.infile, 'rb').read()
    tree = adt_parse(blob)
    changed = place(tree, with_windows=not a.no_windows, with_trust=not a.no_trustcache,
                    with_packed=not a.no_packedramdisk)
    out = adt_emit(tree)
    open(a.outfile, 'wb').write(out)
    print(f'place: added {changed or "none"}; {len(blob)} -> {len(out)} bytes')

def cmd_check(a):
    tree = adt_parse(open(a.infile, 'rb').read())
    state = check(tree, expect_windows=not a.no_windows, expect_trust=not a.no_trustcache,
                  expect_packed=not a.no_packedramdisk)
    for k, v in state.items():
        print(f'  {k}: {v.hex()}')
    print('check: OK')

def cmd_fill(a):
    blob = bytearray(open(a.infile, 'rb').read())
    tree = adt_parse(bytes(blob))
    at = walk_find(tree, a.prop)
    if not at:
        raise SystemExit(f'fill: slot {a.prop} not found in serialized ADT')
    off, ln = at
    if ln != 16:
        raise SystemExit(f'fill: {a.prop} is {ln} bytes, want 16')
    struct.pack_into('<QQ', blob, off, a.phys, a.length)
    open(a.outfile, 'wb').write(blob)
    print(f'fill: {a.prop} at byte offset {off} <- phys=0x{a.phys:x} len=0x{a.length:x} (same length, in place)')

# ----------------------------------------------------------------- selftest
def build_minifdt():
    """root -> {chosen -> {memory-map (empty)}, device_type-ish props} plus a
    second node to exercise children."""
    strs = b'name\0device_type\0compatible\0'
    def sofs(s):
        return strs.index(s.encode() + b'\0')
    nodes = bytearray()
    def pad(b):
        b += b'\0' * ((-len(b)) & 3)
        return b
    def be(v):
        return struct.pack('>I', v)
    nodes += be(FDT_BEGIN_NODE) + pad(b'\0')  # root: NUL-terminated empty name
    nodes += be(FDT_PROP) + be(9) + be(sofs('compatible')) + pad(b'qcom,x1e\0')
    nodes += be(FDT_BEGIN_NODE) + pad(b'chosen\0')
    nodes += be(FDT_BEGIN_NODE) + pad(b'memory-map\0')
    nodes += be(FDT_END_NODE)
    nodes += be(FDT_END_NODE)
    nodes += be(FDT_BEGIN_NODE) + pad(b'soc\0')
    nodes += be(FDT_PROP) + be(0) + be(sofs('device_type')) + b''
    nodes += be(FDT_END_NODE)   # soc
    nodes += be(FDT_END_NODE)   # root
    nodes += be(FDT_END)
    body = bytes(nodes)
    strings = strs + b'\0'
    hdr = struct.pack('>10I', FDT_MAGIC, 0, 40, 0, 0, 17, 16, 0, 0, 0)
    # layout: header | struct | strings
    struct_off = 40
    strings_off = struct_off + len(body)
    hdr = struct.pack('>10I', FDT_MAGIC, strings_off + len(strings), struct_off,
                      strings_off, 0, 17, 16, 0, len(strings), len(body))
    return hdr + body + strings

def selftest():
    fdt = build_minifdt()
    tree = fdt2adt(fdt)
    assert tree[0] == b'', 'root name empty'
    assert find_child(tree, b'chosen') and find_child(find_child(tree, b'chosen'), b'memory-map')
    assert find_child(tree, b'soc'), 'second child lost'

    blob = adt_emit(tree)
    assert adt_emit(adt_parse(blob)) == blob, 'adt roundtrip'

    changed = place(tree)
    assert sorted(changed) == ['PackedRAMDisk', 'RamBlockWindows', 'TrustCache'], changed
    st = check(tree)
    assert st['PackedRAMDisk'] == bytes(16) and st['TrustCache'] == bytes(16)

    # idempotent
    assert place(tree) == [], 'place not idempotent'

    # channel-B pack: windows+trust only, and the check must REJECT an ADT
    # that still carries PackedRAMDisk (DarwinBoot refuses input-less slots)
    tree_b = fdt2adt(fdt)
    chb = place(tree_b, with_packed=False)
    assert sorted(chb) == ['RamBlockWindows', 'TrustCache'], chb
    stb = check(tree_b, expect_packed=False)
    assert 'PackedRAMDisk' not in stb and 'RamBlockWindows' in stb
    try:
        check(tree, expect_packed=False)
        raise AssertionError('channel-B check accepted a PackedRAMDisk slot')
    except ValueError:
        pass

    # fill is exact 16B in-place
    fill(tree, 'PackedRAMDisk', 0x880000000, 0x1000)
    st = check(tree)
    assert struct.unpack('<QQ', st['PackedRAMDisk']) == (0x880000000, 0x1000)
    blob2 = adt_emit(tree)
    at = walk_find(tree, 'PackedRAMDisk')
    assert at and at[1] == 16
    assert struct.unpack_from('<QQ', blob2, at[0]) == (0x880000000, 0x1000)

    # refuse to place over a filled slot
    try:
        place(tree)
        raise AssertionError('place should refuse over-filled slot')
    except ValueError:
        pass

    # check rejects missing slot
    tree2 = fdt2adt(fdt)
    place(tree2, with_windows=True)
    mm = mm_node(tree2)
    mm[1].pop(b'TrustCache'); mm[2].remove(b'TrustCache')
    try:
        check(tree2)
        raise AssertionError('check should fail on missing TrustCache')
    except ValueError:
        pass

    # fill before place must fail
    tree3 = fdt2adt(fdt)
    try:
        fill(tree3, 'RamBlockWindows', 1, 1)
        raise AssertionError('fill without placement must fail')
    except ValueError:
        pass

    # parse must reject trailing junk (mirror baseline Offset==Size rule)
    try:
        adt_parse(blob2 + b'\0')
        raise AssertionError('trailing bytes accepted')
    except ValueError:
        pass

    # duplicate property rejected
    bad = struct.pack('<II', 2, 0) + b'name'.ljust(32, b'\0') + struct.pack('<I', 4) + b'abcd' \
          + b'name'.ljust(32, b'\0') + struct.pack('<I', 4) + b'efgh'
    try:
        adt_parse(bad)
        raise AssertionError('duplicate property accepted')
    except ValueError:
        pass

    print('SELFTEST PASS (fdt2adt, place/check/fill, idempotency, 6 adversarial cases)')

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)
    f = sub.add_parser('fdt2adt'); f.add_argument('infile'); f.add_argument('outfile')
    f.set_defaults(fn=cmd_fdt2adt)
    p = sub.add_parser('place'); p.add_argument('infile'); p.add_argument('outfile')
    p.add_argument('--no-windows', action='store_true')
    p.add_argument('--no-trustcache', action='store_true')
    p.add_argument('--no-packedramdisk', action='store_true')
    p.set_defaults(fn=cmd_place)
    c = sub.add_parser('check'); c.add_argument('infile'); c.add_argument('--no-windows', action='store_true')
    c.add_argument('--no-trustcache', action='store_true')
    c.add_argument('--no-packedramdisk', action='store_true')
    c.set_defaults(fn=cmd_check)
    i = sub.add_parser('fill'); i.add_argument('infile'); i.add_argument('outfile')
    i.add_argument('--prop', required=True); i.add_argument('--phys', required=True, type=lambda x: int(x, 0))
    i.add_argument('--length', required=True, type=lambda x: int(x, 0))
    i.set_defaults(fn=cmd_fill)
    s = sub.add_parser('selftest'); s.set_defaults(fn=lambda a: selftest())
    a = ap.parse_args()
    a.fn(a)

if __name__ == '__main__':
    main()
