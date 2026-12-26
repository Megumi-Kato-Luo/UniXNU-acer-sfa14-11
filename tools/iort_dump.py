#!/usr/bin/env python3
"""Dump an ACPI IORT table captured from the target machine.

Input: the raw table bytes exported by tools/dump_acpi_windows.ps1 on Windows
(GetSystemFirmwareTable, provider ACPI), e.g. evidence/acpi/IORT.bin.

Layout used (verified against the captured X1E table by a full walk: node
lengths sum to the table size and the walked count matches node_count):
  table: 36-byte standard header, node_count u32 at 36, then 12 bytes,
  first node at 48.
  node header (16 bytes): type u8 @0, length u24 @1, revision u8 @4,
  reserved @5..7, id u64 @8.
  id mapping record (20 bytes): input_handle u32, id_count u32,
  output_reference u32 (byte offset of the target node), output_base u32,
  flags u32.

The listing is meant to be read by a human and re-checked against the ACPI
specification before any value is used in code.

Usage: python3 tools/iort_dump.py <path-to-IORT.bin>
"""

import struct
import sys

NODE_TYPES = {
    0: "SMMUv3",
    1: "ITS group",
    2: "PCI root complex",
    3: "SMMU (legacy)",
    4: "Named component",
    6: "ISO service",
}

HEADER = 36
FIRST_NODE = 48

MAPPER_FLAGS = {0: "single", 1: "masked", 2: "alias", 4: "sparse", 8: "ide"}


def u8(d, o): return d[o]
def u24(d, o): return d[o] | d[o + 1] << 8 | d[o + 2] << 16
def u32(d, o): return struct.unpack_from("<I", d, o)[0]
def u64(d, o): return struct.unpack_from("<Q", d, o)[0]


def walk(data):
    nodes = []
    pos = FIRST_NODE
    while pos < len(data):
        ntype = u8(data, pos)
        nlen = u24(data, pos + 1)
        if nlen < 16 or pos + nlen > len(data):
            raise SystemExit(f"bad node at {pos}: len {nlen}")
        nodes.append((pos, ntype, nlen))
        pos += nlen
    if pos != len(data):
        raise SystemExit(f"walk ends at {pos}, table is {len(data)}")
    return nodes


def id_mappings(data, node_off, nlen, node_offsets):
    out = []
    for off in range(node_off, min(node_off + nlen, len(data)) - 19):
        handle, count, ref, base, flags = struct.unpack_from("<IIIII", data, off)
        if ref not in node_offsets or off + 20 > node_off + nlen:
            continue
        if count == 0 or count > 0x1000000 or flags > 8:
            continue
        out.append((off, handle, count, ref, base, flags))
    return out


def printable_name(data, off, limit=96):
    raw = data[off:off + limit]
    end = raw.find(b"\x00")
    raw = raw[:end if end >= 0 else limit]
    if raw and all(32 <= b < 127 for b in raw):
        return raw.decode()
    return None


def main(path):
    data = open(path, "rb").read()
    if len(data) < HEADER:
        raise SystemExit(f"too short: {len(data)} bytes")
    sig, length, rev = struct.unpack_from("<4sIB", data, 0)
    oem, oemtid, oemrev, crid, crrev = struct.unpack_from("<6s8sI4sI", data, 10)
    print(f"signature={sig.decode(errors='replace')} length={length} table_bytes={len(data)} revision={rev}")
    print(f"oem={oem.decode(errors='replace')} oem_table_id={oemtid.decode(errors='replace')} "
          f"oem_rev={oemrev:#x} creator={crid.decode(errors='replace')} creator_rev={crrev:#x}")
    if sig != b"IORT":
        raise SystemExit("not an IORT table")
    node_count = u32(data, 36)
    nodes = walk(data)
    offsets = [n[0] for n in nodes]
    print(f"node_count field={node_count} walked={len(nodes)} first_node={FIRST_NODE}\n")

    for index, (pos, ntype, nlen) in enumerate(nodes):
        label = NODE_TYPES.get(ntype, f"type {ntype}")
        ident = u64(data, pos + 8)
        print(f"--- node {index}: off={pos} type={ntype} ({label}) len={nlen} rev={u8(data, pos + 4)} id={ident:#x}")
        if ntype in (0, 2, 3):
            u64a = u64(data, pos + 16)
            print(f"    first u64 at +16 = {u64a:#x}")
            if ntype == 2:
                fields = " ".join(f"+{o} u32={u32(data, pos + 16 + o):#x}" for o in range(8, min(nlen - 16, 48), 4))
                print(f"    {fields}")
        if ntype == 4:
            name = None
            for probe in range(pos + 16, min(pos + nlen, len(data))):
                cand = printable_name(data, probe)
                if cand and len(cand) >= 2 and cand[0] in "\\_$@!^":
                    name = cand
                    break
            token = u32(data, pos + 16)
            print(f"    token(u32 +16)={token:#x} first printable={name!r}")
        if ntype == 1:
            cnt = u32(data, pos + 16)
            gsiv = [u32(data, pos + 20 + 4 * i) for i in range(min(cnt, 32))]
            print(f"    its_count={cnt} doorbell GSIVs={[hex(g) for g in gsiv]}")
        for off, handle, count, ref, base, flags in id_mappings(data, pos, nlen, offsets):
            target = NODE_TYPES.get(nodes[offsets.index(ref)][1], "?")
            print(f"    map@{off}: input_handle={handle:#06x} count={count} "
                  f"-> node@{ref}({target}) output_base={base:#x} flags={MAPPER_FLAGS.get(flags, flags)}")
        print()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
