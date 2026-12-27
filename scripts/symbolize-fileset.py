#!/usr/bin/env python3
"""Symbolize addresses inside a MH_FILESET kernel image (kit or Apple layout).

usage: symbolize-fileset.py IMAGE 0xADDR [0xADDR ...]
Collects every defined nlist from every fileset-entry LC_SYMTAB, sorts, and
reports the containing symbol (+offset) for each requested address."""
import bisect
import struct
import sys

LC_SYMTAB = 2
LC_FILESET_ENTRY = 0x80000035


def main():
    data = open(sys.argv[1], "rb").read()
    ncmds = struct.unpack_from("<I", data, 16)[0]
    sizeofcmds = struct.unpack_from("<I", data, 20)[0]

    outer = []
    entries = []
    off = 32
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", data, off)
        if cmd == 0x19:
            vmaddr, vmsize, fileoff, _fs = struct.unpack_from("<QQQQ", data, off + 24)
            outer.append((vmaddr, vmsize, fileoff))
        elif cmd == LC_FILESET_ENTRY:
            raw = struct.unpack_from("<Q", data, off + 8)[0]
            rb = data[off + 16 : off + cmdsize]
            eid = None
            for j in range(len(rb)):
                if 0x20 <= rb[j] < 0x7F:
                    k = j
                    while k < len(rb) and (rb[k] == 0x2E or 0x20 <= rb[k] < 0x7F):
                        k += 1
                    c = rb[j:k].split(b"\0", 1)[0].decode()
                    if len(c) >= 4 and "." in c:
                        eid = c
                        break
            entries.append((eid, raw))
        off += cmdsize

    def ok(pos):
        return 0 <= pos < len(data) - 4 and struct.unpack_from("<I", data, pos)[0] == 0xFEEDFACF

    syms = []
    for eid, raw in entries:
        cands = [raw]
        cands += [fo + (raw - vm) for vm, vs, fo in outer if vm <= raw < vm + vs]
        stub = next((c for c in cands if ok(c)), None)
        if stub is None:
            continue
        _h = struct.unpack_from("<IiiIIII", data, stub)
        sc = _h[5]
        off = stub + 32
        while off < stub + 32 + sc:
            cmd, cmdsize = struct.unpack_from("<II", data, off)
            if cmd == LC_SYMTAB:
                symoff, nsym, stroff, strsize = struct.unpack_from("<IIII", data, off + 8)
                if symoff + nsym * 16 <= len(data) and stroff + strsize <= len(data):
                    strtop = stroff + strsize
                    for i in range(nsym):
                        sx, nt, _ns, _nd, nv = struct.unpack_from("<IBBHQ", data, symoff + i * 16)
                        if nv == 0 or (nt & 0xE0) or (nt & 0x0F) == 0 or sx >= strsize:
                            continue
                        start = stroff + sx
                        end = data.find(b"\0", start, min(start + 260, strtop))
                        if end < 0:
                            end = min(start + 260, strtop)
                        nm = data[start:end].decode("utf-8", "replace")
                        syms.append((nv, nm, eid))
            off += cmdsize
    syms.sort()
    print(f"defined symbols collected: {len(syms)}")
    vals = [s[0] for s in syms]
    for arg in sys.argv[2:]:
        t = int(arg, 16)
        j = bisect.bisect_right(vals, t) - 1
        if j < 0:
            print(f"{arg} -> below all symbols")
            continue
        print(f"{arg} -> [{syms[j][0]:#x}] {syms[j][1]} (+{t - syms[j][0]:#x}) entry={syms[j][2]}")
        for j2 in range(j + 1, min(j + 3, len(syms))):
            print(f"      next: {syms[j2][1]} @ {syms[j2][0]:#x}")


if __name__ == "__main__":
    main()
