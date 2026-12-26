#!/usr/bin/env python3
"""Synthetic GPT fixture + expected DBRDISK1 results for s2b_proto tests.
Geometry scaled down from evidence/partitions.csv semantics (4 partitions, zero holes on purpose)."""
import hashlib, json, struct, sys, zlib

SECT = 512
TOTAL = 131072          # 64 MiB
PAGE = 4096

def gpt_guid_bytes(text):
    h = text.replace('-', '')
    b = bytes.fromhex(h)
    return b[3::-1] + b[5:3:-1] + b[7:5:-1] + b[8:16]

def main(img_path, json_path):
    disk_guid = '11112222-3333-4444-5555-666677778888'
    parts = [
        ('aaaaaaaa-0001-0002-0003-000000000001', 2048, 2048 + 2048 - 1),    # p1 recovery-like
        ('aaaaaaaa-0001-0002-0003-000000000002', 4096, 4096 + 512 - 1),     # p2 esp-like
        ('aaaaaaaa-0001-0002-0003-000000000003', 8192, 8192 + 16384 - 1),   # p3 system-like
        ('aaaaaaaa-0001-0002-0003-000000000004', 24576, 24576 + 32768 - 1), # p4 data-like
    ]
    img = bytearray(TOTAL * SECT)

    # protective MBR (first entry at 446; type byte at +4)
    img[446 + 4] = 0xEE
    struct.pack_into('<I', img, 446 + 8, 1)
    struct.pack_into('<I', img, 446 + 12, TOTAL - 1)
    img[510:512] = b'\x55\xAA'

    # GPT header at LBA1
    hdr = bytearray(512)
    entries_lba, nparts, spe = 2, len(parts), 128
    hdr[0:8] = b'EFI PART'
    struct.pack_into('<I', hdr, 8, 0x00010000)
    struct.pack_into('<I', hdr, 12, 92)
    struct.pack_into('<Q', hdr, 24, 1)
    struct.pack_into('<Q', hdr, 32, TOTAL - 1)
    struct.pack_into('<Q', hdr, 40, 34)
    struct.pack_into('<Q', hdr, 48, TOTAL - 34)
    hdr[56:72] = gpt_guid_bytes(disk_guid)
    struct.pack_into('<Q', hdr, 72, entries_lba)
    struct.pack_into('<I', hdr, 80, nparts)
    struct.pack_into('<I', hdr, 84, spe)
    # entries — UEFI 2.11 GPT entry layout: +0 PartitionTypeGUID,
    # +16 unique PartitionGUID, +32/+40 first/last LBA, +48 attributes.
    # The pre-2026-12-26 fixture wrote the unique GUID at +0 (same wrong
    # assumption as the parser), which masked a real board bug ("manifest
    # part ... not in GPT"). Layout is now isomorphic to real GPT entries.
    ESP_TYPE = 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b'
    BASIC_TYPE = 'ebd0a0a2-b9e5-4433-87c0-68b6b72699c7'
    entries = bytearray(nparts * spe)
    for i, (g, a, b) in enumerate(parts):
        o = i * spe
        entries[o:o + 16] = gpt_guid_bytes(ESP_TYPE if i == 1 else BASIC_TYPE)
        entries[o + 16:o + 32] = gpt_guid_bytes(g)
        struct.pack_into('<Q', entries, o + 32, a)
        struct.pack_into('<Q', entries, o + 40, b)
    struct.pack_into('<I', hdr, 88, zlib.crc32(entries) & 0xFFFFFFFF)
    struct.pack_into('<I', hdr, 16, 0)
    struct.pack_into('<I', hdr, 16, zlib.crc32(bytes(hdr[:92])) & 0xFFFFFFFF)
    img[512:1024] = hdr
    img[entries_lba * SECT:entries_lba * SECT + len(entries)] = entries

    # content patterns (page index is partition-relative)
    def fill(pi, gen):
        a, b = parts[pi][1], parts[pi][2]
        for pg in range((b - a + 1) * SECT // PAGE):
            page = gen(pg)
            if page:
                off = a * SECT + pg * PAGE
                img[off:off + PAGE] = page

    def p3_gen(pg):                     # system-like: holes on every 3rd page
        if pg % 3 == 1:
            return None
        return bytes((pg * 7 + k) & 0xFF for k in range(PAGE))

    def p4_gen(pg):                     # data-seed-like: only a few nonzero pages
        if pg in (5, 6, 100):
            return bytes((pg + k) & 0xFF for k in range(PAGE))
        return None

    fill(2, p3_gen)
    fill(3, p4_gen)

    with open(img_path, 'wb') as f:
        f.write(img)

    # expectations (partition-relative, whole-partition window)
    def expect(pi):
        a, b = parts[pi][1], parts[pi][2]
        pages = (b - a + 1) * SECT // PAGE
        nonzero, ext, prev = [], 0, None
        for pg in range(pages):
            off = a * SECT + pg * PAGE
            if any(img[off:off + PAGE]):
                nonzero.append(pg)
                if prev is None or pg != prev + 1:
                    ext += 1
                prev = pg
        # seedIdentity (<=2GiB rule): hash every expanded page in order
        h = hashlib.sha256()
        nz = set(nonzero)
        for pg in range(pages):
            off = a * SECT + pg * PAGE
            h.update(bytes(img[off:off + PAGE]) if pg in nz else bytes(PAGE))
        return {
            'logical_bytes': pages * PAGE,
            'nonzero_pages': len(nonzero),
            'extents': ext,
            'blob_bytes': 32 + ext * 16 + len(nonzero) * PAGE,
            'seed_identity': h.hexdigest(),
        }

    json.dump({
        'disk_guid': disk_guid,
        'partitions': [{'guid': g, 'first_lba': a, 'last_lba': b} for g, a, b in parts],
        'expect_p3_whole': expect(2),
        'expect_p4_whole': expect(3),
    }, open(json_path, 'w'), indent=1)
    print('fixture written')

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
