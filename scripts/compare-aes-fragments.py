#!/usr/bin/env python3
"""Byte-compare the IOCryptoAcceleratorFamily fragment windows between the
original kernelcache and a rebuilt/prelinked fileset image."""
import struct
import sys

ENTRY = "com.apple.iokit.IOCryptoAcceleratorFamily"


def aes_frags(path):
    data = open(path, "rb").read()
    (magic, _ct, _cst, filetype, ncmds, sizeofcmds, _fl) = struct.unpack_from("<IiiIIII", data, 0)[:7]
    print(f"{path.split('/')[-1]} filetype {filetype:#x} ncmds {ncmds} len {len(data):#x}")
    off = 32
    entry = None
    while off < 32 + sizeofcmds:
        cmd, cmdsize = struct.unpack_from("<II", data, off)
        if cmd == 0x80000035:
            raw = data[off + 16 : off + cmdsize]
            eid = None
            j = 0
            while j < len(raw):
                if 0x20 <= raw[j] < 0x7F:
                    k = j
                    while k < len(raw) and (raw[k] == 0x2E or 0x20 <= raw[k] < 0x7F):
                        k += 1
                    cand = raw[j:k].split(b"\0", 1)[0].decode()
                    if len(cand) >= 4 and "." in cand:
                        eid = cand
                        break
                j += 1
            if eid == ENTRY:
                entry = struct.unpack_from("<Q", data, off + 8)[0]
                break
        off += cmdsize
    assert entry is not None, "no AES entry"

    def ok(pos):
        return 0 <= pos < len(data) - 4 and struct.unpack_from("<I", data, pos)[0] == 0xFEEDFACF

    stub = entry if ok(entry) else None
    if stub is None:
        outer = []
        off = 32
        while off < 32 + sizeofcmds:
            cmd, cmdsize = struct.unpack_from("<II", data, off)
            if cmd == 0x19:
                vmaddr, vmsize, fileoff, _fs = struct.unpack_from("<QQQQ", data, off + 24)
                outer.append((vmaddr, vmsize, fileoff))
            off += cmdsize
        for vmaddr, vmsize, fileoff in outer:
            if vmaddr <= entry < vmaddr + vmsize and ok(fileoff + (entry - vmaddr)):
                stub = fileoff + (entry - vmaddr)
                break
    print(f"AES entry raw {entry:#x} stub fileoff {stub:#x}")
    subcmdsize = struct.unpack_from("<I", data, stub + 20)[0]
    segs = {}
    off = stub + 32
    while off < stub + 32 + subcmdsize:
        cmd, cmdsize = struct.unpack_from("<II", data, off)
        if cmd == 0x19:
            name = data[off + 8 : off + 24].split(b"\0", 1)[0].decode()
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<QQQQ", data, off + 24)
            if name != "__LINKEDIT":
                segs[name] = (vmaddr, vmsize, fileoff, filesize)
        off += cmdsize
    return data, segs


def main():
    orig_path, cand_path = sys.argv[1], sys.argv[2]
    odata, osegs = aes_frags(orig_path)
    cdata, csegs = aes_frags(cand_path)
    allsame = True
    for name in sorted(set(osegs) | set(csegs)):
        ov, oversz, ofo, ofz = osegs[name]
        cv, cvrsz, cfo, cfz = csegs[name]
        same = ofz == cfz and odata[ofo:ofo + ofz] == cdata[cfo:cfo + cfz]
        allsame = allsame and same
        print(f"{name:<14} orig vm {ov:#x} fo {ofo:#x} fsz {ofz:#x} | "
              f"cand vm {cv:#x} fo {cfo:#x} fsz {cfz:#x} | "
              f"vm delta {cv - ov:#x} bytes {'IDENTICAL' if same else 'DIFFER'}")
    print("fragments:", "ALL IDENTICAL" if allsame else "MISMATCH")
    sys.exit(0 if allsame else 2)


if __name__ == "__main__":
    main()
