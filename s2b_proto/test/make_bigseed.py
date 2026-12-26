#!/usr/bin/env python3
"""Big-seed (logical > 2 GiB) DBRDISK1 fixtures + independent seedIdentity reference.

Semantics copied line-for-line from the pinned upstream source
evidence/baseline/ramblock/SeedDisk.h (UniXNU/RamBlock @ 847e7207...):
  - seedImportSparse: pages inside extents that are all-zero are NOT resident
    (skipped, 'if (!any) continue'), so they do not enter the identity stream.
  - seedIdentity (d.bytes > 0x80000000): SHA-256 over
      'SHNGSEED2' (9 bytes) + u64le(d.bytes)
      + for each resident page in ascending index order: u64le(pageIdx) + page(4096)

Two fixtures are emitted:
  big1.blob  - clean big blob, no zero pages inside extents
  big2.blob  - same content but one extent contains an interior ALL-ZERO page
               (legal under ramPackedLayout; upstream must skip it)
Invariant: identity(big1) == identity(big2) == expected, mirroring the
upstream skip rule. A packer-identity that hashed interior zero pages would
diverge here -- this fixture exists to catch exactly that.
"""
import hashlib
import struct
import sys

PG = 4096
LOGICAL = 3 * 1024 * 1024 * 1024  # 3 GiB > 0x80000000 -> big-seed path


def page(pat):
    return bytes(((i * 7 + pat) & 0xFF) | 0x01 for i in range(PG)) if pat else bytes(PG)


def build(extents):
    """extents: list of (at, [(data page bytes), ...]) data may contain zeros."""
    table, data, = b'', b''
    for at, pages in extents:
        table += struct.pack('<QQ', at, len(pages) * PG)
        data += b''.join(pages)
    blob = struct.pack('<8sIIQQ', b'DBRDISK1', 1, PG, LOGICAL, len(extents)) + table + data
    assert len(blob) <= 0x10000000, 'blob cap'
    return blob


def expected_identity(blob):
    magic, ver, pg, logical, count = struct.unpack_from('<8sIIQQ', blob, 0)
    assert (magic, ver, pg) == (b'DBRDISK1', 1, PG)
    cursor = 32 + count * 16
    h = hashlib.sha256()
    assert logical > 0x80000000, 'fixture must hit the big path'
    h.update(b'SHNGSEED2' + struct.pack('<Q', logical))
    for i in range(count):
        at, ln = struct.unpack_from('<QQ', blob, 32 + i * 16)
        for j in range(0, ln, PG):
            src = blob[cursor + j: cursor + j + PG]
            if not any(src):
                continue  # seedImportSparse: zero pages are not resident
            h.update(struct.pack('<Q', (at + j) // PG))
            h.update(src)
        cursor += ln
    assert cursor == len(blob), 'tail accounting'
    return h.hexdigest()


def expected_small(blob):
    """small path reference: hash EVERY logical page in order (zeros included),
    mirroring SeedDisk.h d.bytes <= 0x80000000 branch applied to a SeedDisk
    imported from this blob."""
    magic, ver, pg, logical, count = struct.unpack_from('<8sIIQQ', blob, 0)
    assert (magic, ver, pg) == (b'DBRDISK1', 1, PG)
    assert logical <= 0x80000000
    h = hashlib.sha256()
    img = [bytes(PG)] * (logical // PG)
    cursor = 32 + count * 16
    for i in range(count):
        at, ln = struct.unpack_from('<QQ', blob, 32 + i * 16)
        for j in range(0, ln, PG):
            img[(at + j) // PG] = blob[cursor + j: cursor + j + PG]
        cursor += ln
    assert cursor == len(blob)
    for p in img:
        h.update(p)
    return h.hexdigest()


def main():
    out = sys.argv[1]
    p1, p2, p3 = page(1), page(2), page(3)
    # extents: ascending, disjoint, 4KiB aligned, within LOGICAL
    ext1 = [(0 * PG, [p1, p2]),                       # 2 resident pages at idx 0,1
            (10 * PG, [p3]),                          # idx 10
            ((LOGICAL // PG - 1) * PG, [p2])]         # last page of the disk
    blob1 = build(ext1)

    # big2: same resident content, but extent at 10*PG gains an interior zero page
    ext2 = [(0 * PG, [p1, p2]),
            (10 * PG, [p3, bytes(PG)]),               # interior zero page at idx 11
            ((LOGICAL // PG - 1) * PG, [p2])]
    blob2 = build(ext2)

    open(f'{out}/big1.blob', 'wb').write(blob1)
    open(f'{out}/big2.blob', 'wb').write(blob2)
    e1 = expected_identity(blob1)
    e2 = expected_identity(blob2)
    assert e1 == e2, 'reference violates its own skip rule'

    # small3: logical 16 MiB (small path) with an interior zero page in an extent;
    # the small path hashes every page in order, so this pins the gap+hole parity.
    ext3 = [(0 * PG, [p1, bytes(PG), p2]), (5 * PG, [p3])]
    blob3 = struct.pack('<8sIIQQ', b'DBRDISK1', 1, PG, 16 * PG, len(ext3)) + \
        b''.join(struct.pack('<QQ', at, len(ps) * PG) for at, ps in ext3) + \
        b''.join(b''.join(ps) for _, ps in ext3)
    open(f'{out}/small3.blob', 'wb').write(blob3)
    print(expected_small(blob3))
    print(e1)


if __name__ == '__main__':
    main()
