#!/usr/bin/env python3
"""Parse a Mach-O MH_FILESET (kernelcache or rebuilt kernel.macho) and dump the
symtab of one fileset entry (default: com.apple.iokit.IOCryptoAcceleratorFamily).

The inner bundle stored at the entry's fileoff is a stub whose LC_SYMTAB points
into the shared __LINKEDIT. We resolve symoff/stroff as absolute file offsets
(the layout used by both the original Apple prelinked kernelcache and the
source-rebuilt fileset), list nlist entries, and report which of the 11 symbols
NativeAES.o needs are defined, with their vm addresses.

Usage: analyze-aes-fileset-symbols.py <macho-path> [entry-id-substring]
Exit: prints per-symbol status; exits 0 if all 11 resolve, 2 otherwise.
"""
import struct
import subprocess
import sys

MH_FILESET = 0xC
LC_SEGMENT_64 = 0x19
LC_SYMTAB = 0x2
LC_DYSYMTAB = 0xb
LC_FILESET_ENTRY = 0x80000035

WANTED = [
    "__ZN16IOAESAccelerator10gMetaClassE",
    "__ZN16IOAESAccelerator12_completeAESEP23IOAESAcceleratorCommand",
    "__ZN16IOAESAccelerator12_queueLockedEP23IOAESAcceleratorCommand",
    "__ZN16IOAESAccelerator13_startCommandEv",
    "__ZN16IOAESAccelerator17createSpecialKeysEv",
    "__ZN16IOAESAccelerator17performAESQuantumEP23IOAESAcceleratorCommand",
    "__ZN16IOAESAccelerator18completeAESQuantumEP23IOAESAcceleratorCommand",
    "__ZN16IOAESAccelerator18disableHardwareKeyEj",
    "__ZN16IOAESAccelerator19performImmediateAESEP23IOAESAcceleratorCommand",
    "__ZN16IOAESAcceleratorC2EPK11OSMetaClass",
    "__ZN16IOAESAcceleratorD2Ev",
]


def iter_load_commands(data, off, ncmds):
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", data, off)
        yield off, cmd, cmdsize
        off += cmdsize


def parse_header(data, off):
    magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags = struct.unpack_from(
        "<IiiIIII", data, off
    )[:7]
    reserved = struct.unpack_from("<I", data, off + 28)[0]
    return magic, filetype, ncmds, sizeofcmds, flags, reserved


def find_entries(data):
    """Return (file_off_of_header, entries list) for a MH_FILESET."""
    magic, filetype, ncmds, sizeofcmds, flags, reserved = parse_header(data, 0)
    if magic != 0xFEEDFACF:
        raise SystemExit(f"not 64-bit Mach-O magic: {magic:#x}")
    if filetype != MH_FILESET:
        raise SystemExit(f"not MH_FILESET: {filetype:#x}")
    entries = []
    for off, cmd, cmdsize in iter_load_commands(data, 32, ncmds):
        if cmd == LC_FILESET_ENTRY:
            fileoff = struct.unpack_from("<Q", data, off + 8)[0]
            # entry_id position differs between Apple's kernelcache (cmd+32,
            # with an extra u64 at cmd+16) and kit-rebuilt filesets (cmd+24).
            # Scan the tail region for a printable identifier instead.
            raw = data[off + 16 : off + cmdsize]
            eid = None
            j = 0
            while j < len(raw):
                if 0x20 <= raw[j] < 0x7F:
                    k = j
                    while k < len(raw) and (raw[k] == 0x2E or 0x20 <= raw[k] < 0x7F):
                        k += 1
                    cand = raw[j:k].split(b"\0", 1)[0].decode("ascii", "replace")
                    if len(cand) >= 4 and "." in cand:
                        eid = cand
                        break
                j += 1
            if eid is None:
                eid = "<unparsed>"
            entries.append((eid, fileoff, 0))
    return entries


def inner_lcs(data, entry_off):
    magic, filetype, ncmds, sizeofcmds, flags, reserved = parse_header(data, entry_off)
    segs = []
    symtab = None
    dysymtab = None
    for off, cmd, cmdsize in iter_load_commands(data, entry_off + 32, ncmds):
        if cmd == LC_SEGMENT_64:
            segname = data[off + 8 : off + 24].split(b"\0", 1)[0].decode()
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<QQQQ", data, off + 24)
            segs.append((segname, vmaddr, vmsize, fileoff, filesize))
        elif cmd == LC_SYMTAB:
            symoff, nsyms, stroff, strsize = struct.unpack_from("<IIII", data, off + 8)
            symtab = (symoff, nsyms, stroff, strsize)
        elif cmd == LC_DYSYMTAB:
            dysymtab = struct.unpack_from("<24I", data, off + 8)
    return segs, symtab, dysymtab, ncmds


def read_nlists(data, symoff, nsyms, stroff, strsize):
    out = []
    for i in range(nsyms):
        n_strx, n_type, n_sect, n_desc, n_value = struct.unpack_from("<IBBHQ", data, symoff + i * 16)
        name = ""
        if n_strx < strsize:
            raw = data[stroff + n_strx : stroff + strsize]
            name = raw.split(b"\0", 1)[0].decode("utf-8", "replace")
        out.append((name, n_type, n_sect, n_desc, n_value))
    return out


def outer_segments(data):
    magic, filetype, ncmds, sizeofcmds, flags, reserved = parse_header(data, 0)
    segs = []
    for off, cmd, cmdsize in iter_load_commands(data, 32, ncmds):
        if cmd == LC_SEGMENT_64:
            segname = data[off + 8 : off + 24].split(b"\0", 1)[0].decode()
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<QQQQ", data, off + 24)
            segs.append((segname, vmaddr, vmsize, fileoff, filesize))
    return segs


def entry_to_fileoff(data, entry_fo, outer):
    """Apple's kernelcache stores a vm address in the entry; kit's fileset a
    plain file offset. Return a plausible file offset holding a Mach-O header."""
    for cand in (entry_fo,) + tuple(
        seg[3] + (entry_fo - seg[1]) for seg in outer if seg[1] <= entry_fo < seg[1] + seg[2]
    ):
        if 0 <= cand < len(data) - 4 and struct.unpack_from("<I", data, cand)[0] == 0xFEEDFACF:
            return cand
    raise SystemExit(f"cannot map entry pointer {entry_fo:#x} to a Mach-O header")


def main():
    path = sys.argv[1]
    needle = sys.argv[2] if len(sys.argv) > 2 else "IOCryptoAcceleratorFamily"
    data = open(path, "rb").read()
    outer = outer_segments(data)
    entries = find_entries(data)
    print(f"# fileset entries: {len(entries)}")
    matches = [(eid, fo) for eid, fo, _ in entries if needle in eid]
    if not matches:
        raise SystemExit(f"no entry matching {needle!r}; sample ids: "
                         + ", ".join(sorted(eid for eid, _, _ in entries)[:10]))
    for eid, entry_fo0 in matches:
        entry_fo = entry_to_fileoff(data, entry_fo0, outer)
        print(f"\n=== entry {eid} @ raw {entry_fo0:#x} fileoff {entry_fo:#x}")
        segs, symtab, dysymtab, ncmds = inner_lcs(data, entry_fo)
        for s in segs:
            print(f"  seg {s[0]:<16} vm {s[1]:#x} vsz {s[2]:#x} fo {s[3]:#x} fsz {s[4]:#x}")
        if symtab is None:
            print("  (no LC_SYMTAB in inner stub)")
            continue
        symoff, nsyms, stroff, strsize = symtab
        print(f"  symtab: symoff {symoff:#x} nsyms {nsyms} stroff {stroff:#x} strsize {strsize:#x}")
        if symoff + nsyms * 16 > len(data) or stroff + strsize > len(data):
            print("  !! symtab offsets out of range as absolute file offsets")
            continue
        nlists = read_nlists(data, symoff, nsyms, stroff, strsize)
        print(f"  total nlist: {len(nlists)}")
        aes_defs = [(n, t, v) for n, t, _s, _d, v in nlists
                    if "IOAESAccelerator" in n or "IOCryptoAccelerator" in n]
        print(f"  symbols mentioning IOAESAccelerator/IOCryptoAccelerator: {len(aes_defs)}")
        for n, t, v in sorted(aes_defs, key=lambda x: x[2]):
            print(f"    type={t:#02x} value={v:#018x} {n}")
        print("\n  --- the 11 NativeAES.o required symbols ---")
        missing = []
        for w in WANTED:
            hits = [(t, v) for n, t, _s, _d, v in nlists
                    if n == w and (t & 0xE0) == 0 and (t & 0x0F) not in (0x00, 0x0A, 0x0C)]
            if hits:
                for t, v in hits:
                    print(f"    FOUND type={t:#02x} value={v:#018x} {w}")
            else:
                missing.append(w)
                print(f"    MISSING {w}")
        print(f"\n  resolved {len(WANTED) - len(missing)}/{len(WANTED)}")
        sys.exit(0 if not missing else 2)


if __name__ == "__main__":
    main()
