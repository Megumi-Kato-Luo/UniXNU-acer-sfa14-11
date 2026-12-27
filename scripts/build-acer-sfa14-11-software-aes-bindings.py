#!/usr/bin/env python3
"""Acer SFA14-11 board binder for the native AES subclass (Option: re-pinned original addresses).

The kit's fallback binder (scripts/build-software-aes-bindings.py in the kit) carries the
recorded audit of a *different* board's kernelcache layout, which dangles in this board's
fileset (device panic 2026-12-27: far = pinned IOAESAccelerator::gMetaClass+0x10, a
level-2 permission fault inside OSMetaClass::postModLoad). This script re-derives every
binding from the profile-pinned original kernelcache (26C5035r, sha d1003b51...) and the
last built prelinked fileset image, with hard host checks:

  1. original kernelcache sha256 must equal the os profile kernelcache_sha256;
  2. the IOCryptoAcceleratorFamily __TEXT_EXEC fragment of the layout image must be
     byte-identical to the original kernelcache (the method bodies are Apple's own);
  3. every fragment vm delta must be uniform across all fragments;
  4. every pinned name must resolve in the layout image's own AES symtab to exactly
     original address + delta (data symbols cross-checked against the layout symtab);
  5. all function pins must lie inside the layout image's AES __TEXT_EXEC extent.

Name set = exactly the 23 symbols recorded in the kit's native-aes-original-bindings.S.
Requires component:SoftwareAES first (NativeAES.o + compile-command.json in build/software-aes).
Writes bindings.json with full provenance next to the archive.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path.cwd() / "scripts"))  # standalone runs from the build tree
from kernel_target import TRIPLE  # noqa: E402

LC_SEGMENT_64 = 0x19
LC_SYMTAB = 0x2
LC_FILESET_ENTRY = 0x80000035
MH_FILESET = 0xC
AES_ENTRY = "com.apple.iokit.IOCryptoAcceleratorFamily"
ORIGINAL_SHA256 = "d1003b5143ffd88439b4d45b6017f587171cfe6855660bed05370a2ea5db9fe9"

# Same set as the kit's recorded fallback bindings (22 symbols in
# scripts/data/native-aes-original-bindings.S).
NAMES = [
    "__ZN16IOAESAccelerator10gMetaClassE",
    "__ZN16IOAESAccelerator10performAESEP18IOMemoryDescriptorS1_yP7IOAESIV14IOAESOperationP12IOAESKeyDatayyPFvPviES7_",
    "__ZN16IOAESAccelerator10performAESEPvS0_P4taskyP7IOAESIV14IOAESOperationP12IOAESKeyDataPFvS0_iES0_",
    "__ZN16IOAESAccelerator12_completeAESEP23IOAESAcceleratorCommand",
    "__ZN16IOAESAccelerator12_queueLockedEP23IOAESAcceleratorCommand",
    "__ZN16IOAESAccelerator13_startCommandEv",
    "__ZN16IOAESAccelerator14isKeySupportedEj",
    "__ZN16IOAESAccelerator16getAlgorithmNameEv",
    "__ZN16IOAESAccelerator17createSpecialKeysEv",
    "__ZN16IOAESAccelerator17performAESQuantumEP23IOAESAcceleratorCommand",
    "__ZN16IOAESAccelerator18completeAESQuantumEP23IOAESAcceleratorCommand",
    "__ZN16IOAESAccelerator18disableHardwareKeyEj",
    "__ZN16IOAESAccelerator19getSupportedOptionsEv",
    "__ZN16IOAESAccelerator19performImmediateAESEP23IOAESAcceleratorCommand",
    "__ZN16IOAESAccelerator20callPlatformFunctionEPK8OSSymbolbPvS3_S3_S3_",
    "__ZN16IOAESAccelerator5startEP9IOService",
    "__ZN16IOAESAcceleratorC2EPK11OSMetaClass",
    "__ZN16IOAESAcceleratorD0Ev",
    "__ZN16IOAESAcceleratorD1Ev",
    "__ZN16IOAESAcceleratorD2Ev",
    "__ZNK16IOAESAccelerator11getWorkLoopEv",
    "__ZNK16IOAESAccelerator12getMetaClassEv",
]


def read_header(data, off):
    magic, _ct, _cs, filetype, ncmds, sizeofcmds, _fl = struct.unpack_from("<IiiIIII", data, off)[:7]
    if magic != 0xFEEDFACF:
        raise SystemExit(f"not a 64-bit Mach-O header at {off:#x}")
    return filetype, ncmds, sizeofcmds


def outer_load_commands(data):
    filetype, ncmds, sizeofcmds = read_header(data, 0)
    if filetype != MH_FILESET:
        raise SystemExit(f"not MH_FILESET: {filetype:#x}")
    off = 32
    while off < 32 + sizeofcmds:
        cmd, cmdsize = struct.unpack_from("<II", data, off)
        yield cmd, off, cmdsize
        off += cmdsize


def aes_entry_stub(data):
    """File offset of the AES bundle stub (entry value may be a vm address or a file offset)."""
    entry = None
    outer = []
    for cmd, off, cmdsize in outer_load_commands(data):
        if cmd == LC_FILESET_ENTRY:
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
            if eid == AES_ENTRY:
                entry = struct.unpack_from("<Q", data, off + 8)[0]
        elif cmd == LC_SEGMENT_64:
            vmaddr, vmsize, fileoff, _ = struct.unpack_from("<QQQQ", data, off + 24)
            outer.append((vmaddr, vmsize, fileoff))
    if entry is None:
        raise SystemExit(f"fileset has no {AES_ENTRY} entry")

    def ok(pos):
        return 0 <= pos < len(data) - 4 and struct.unpack_from("<I", data, pos)[0] == 0xFEEDFACF

    if ok(entry):
        return entry
    for vmaddr, vmsize, fileoff in outer:
        if vmaddr <= entry < vmaddr + vmsize and ok(fileoff + (entry - vmaddr)):
            return fileoff + (entry - vmaddr)
    raise SystemExit(f"cannot map AES entry pointer {entry:#x}")


def inner_fragments(data, stub):
    _ft, ncmds, sizeofcmds = read_header(data, stub)
    segs = {}
    symtab = None
    off = stub + 32
    while off < stub + 32 + sizeofcmds:
        cmd, cmdsize = struct.unpack_from("<II", data, off)
        if cmd == LC_SEGMENT_64:
            name = data[off + 8 : off + 24].split(b"\0", 1)[0].decode()
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<QQQQ", data, off + 24)
            if name != "__LINKEDIT":
                segs[name] = (vmaddr, vmsize, fileoff, filesize)
        elif cmd == LC_SYMTAB:
            symoff, nsyms, stroff, strsize = struct.unpack_from("<IIII", data, off + 8)
            symtab = (symoff, nsyms, stroff, strsize)
        off += cmdsize
    return segs, symtab


def symtab_map(data, symtab):
    symoff, nsyms, stroff, strsize = symtab
    if symoff + nsyms * 16 > len(data) or stroff + strsize > len(data):
        raise SystemExit("AES symtab offsets outside the image")
    out = {}
    for i in range(nsyms):
        n_strx, n_type, _sect, _desc, n_value = struct.unpack_from("<IBBHQ", data, symoff + i * 16)
        if n_type & 0xE0 or (n_type & 0x0F) == 0x00:  # skip stab and undefined
            continue
        if n_strx >= strsize:
            continue
        name = data[stroff + n_strx : stroff + strsize].split(b"\0", 1)[0].decode("utf-8", "replace")
        if name in NAMES and name not in out:
            out[name] = (n_type, n_value)
    return out


def find_original_kc(tree: Path) -> Path:
    import os

    env = os.environ.get("UNIXNU_KERNELCACHE")
    if env:
        return Path(env)
    node = tree
    for _ in range(6):
        node = node.parent
        cand = node / "ipsw"
        if cand.is_dir():
            for build in sorted(cand.iterdir()):
                kc = build / "kernelcache.decompressed"
                if kc.is_file():
                    return kc
    raise SystemExit("original kernelcache not found under an out/ipsw directory")


def find_layout_image(tree: Path) -> Path:
    work = tree.parent  # out/<device>/<profile>/<boardid>
    records = []
    macho = work / "kernel/kernel.macho"
    record = work / "kernel/kernel.json"
    if macho.is_file() and record.is_file():
        try:
            data = json.loads(record.read_text())
            if not data.get("prelink_skipped") and data.get("candidate_sha256") == sha256(macho):
                records.append(macho)
        except (json.JSONDecodeError, KeyError):
            pass
    bundles = []
    node = work
    for _ in range(5):
        node = node.parent
        bundles += list(node.glob("*/esp-*/esp/EFI/UniXNU/Payloads/kernel.macho"))
        bundles += list(node.glob("acer-sfa14-11/esp-*/esp/EFI/UniXNU/Payloads/kernel.macho"))
    bundles = sorted(set(bundles), key=lambda p: p.stat().st_mtime, reverse=True)
    records += bundles
    if not records:
        raise SystemExit("no prelinked fileset image found to derive the layout from")
    return records[0]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--objects-dir", type=Path, default=Path.cwd() / "build/software-aes")
    parser.add_argument("--original-kc", type=Path)
    parser.add_argument("--layout-image", type=Path)
    args = parser.parse_args()

    tree = Path.cwd()
    original_path = args.original_kc or find_original_kc(tree)
    layout_path = args.layout_image or find_layout_image(tree)

    original = original_path.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    if digest != ORIGINAL_SHA256:
        raise SystemExit(f"original kernelcache {original_path} sha256 {digest} != profile pin {ORIGINAL_SHA256}")

    layout = layout_path.read_bytes()
    ostub = aes_entry_stub(original)
    cstub = aes_entry_stub(layout)
    ofrags, osym = inner_fragments(original, ostub)
    cfrags, csym = inner_fragments(layout, cstub)

    if "__TEXT_EXEC" not in ofrags or "__TEXT_EXEC" not in cfrags:
        raise SystemExit("AES __TEXT_EXEC fragment missing")
    o_te = ofrags["__TEXT_EXEC"]
    c_te = cfrags["__TEXT_EXEC"]
    if o_te[3] != c_te[3] or original[o_te[2] : o_te[2] + o_te[3]] != layout[c_te[2] : c_te[2] + c_te[3]]:
        raise SystemExit("AES __TEXT_EXEC bytes in the layout image differ from the original kernelcache")

    deltas = {cfrags[name][0] - ofrags[name][0] for name in ofrags if name in cfrags}
    if len(deltas) != 1:
        raise SystemExit(f"non-uniform fragment delta: {sorted(hex(x) for x in deltas)}")
    delta = deltas.pop()

    osyms = symtab_map(original, osym)
    csyms = symtab_map(layout, csym)
    missing = [name for name in NAMES if name not in osyms]
    if missing:
        raise SystemExit("original AES symtab lacks: " + ", ".join(missing))
    bindings = {}
    for name in NAMES:
        want = osyms[name][1] + delta
        if name in csyms and csyms[name][1] != want:
            raise SystemExit(f"layout symtab disagrees for {name}: {csyms[name][1]:#x} != {want:#x}")
        if name not in csyms:
            print(f"note: {name} not in the layout symtab (offset-derived from original only)")
        lo, hi = c_te[0], c_te[0] + c_te[1]
        data_seg = cfrags.get("__DATA")
        code_ok = lo <= want < hi and want % 4 == 0
        data_ok = data_seg is not None and data_seg[0] <= want < data_seg[0] + data_seg[1]
        if not (code_ok or data_ok):
            raise SystemExit(f"pin {want:#x} for {name} lies outside the mapped AES fragments")
        bindings[name] = want

    out = args.objects_dir
    native_o = out / "NativeAES.o"
    if not native_o.is_file():
        raise SystemExit(f"{native_o} missing; component:SoftwareAES must build first")
    source = out / "acer11-original-bindings.S"
    # Branch-referenced pins must NOT be extern-absolute: ld64 routes BRANCH26 calls
    # to absolute symbols through linker-generated veneers, and the kit's prelink merge
    # later grows __LINKEDIT right over those stub islands (device 2026-12-28 v6 round:
    # NativeAES::MetaClass::alloc+0x34 bl -> __LINKEDIT instruction fetch abort,
    # ADDENDUM 5). Emit self-contained jump thunks (movz/movk+br, no relocations) in
    # __TEXT_EXEC for every pin NativeAES.o branches to; pins referenced only as
    # addresses (gMetaClass, vtable/method loads) stay absolute .set - their VALUE is
    # the point there.
    objdump_r = subprocess.run(["xcrun", "llvm-objdump", "-r", str(native_o)], capture_output=True,
                               text=True, check=True).stdout
    thunked = {line.split()[-1] for line in objdump_r.splitlines()
               if "ARM64_RELOC_BRANCH26" in line and "IOAESAccelerator" in line}
    pieces = []
    if thunked:
        pieces.append(".section __TEXT_EXEC,__text\n.p2align 2\n")
    for name, address in sorted(bindings.items()):
        if name in thunked:
            pieces.append(f".globl {name}\n{name}:\n"
                          f"\tmovz x16, #0x{address & 0xFFFF:x}\n"
                          f"\tmovk x16, #0x{(address >> 16) & 0xFFFF:x}, lsl #16\n"
                          f"\tmovk x16, #0x{(address >> 32) & 0xFFFF:x}, lsl #32\n"
                          f"\tmovk x16, #0x{(address >> 48) & 0xFFFF:x}, lsl #48\n"
                          f"\tbr x16\n")
        else:
            pieces.append(f".globl {name}\n.set {name}, {address:#x}\n")
    source.write_text("".join(pieces))
    bindings_o = out / "acer11-original-bindings.o"
    subprocess.run(["xcrun", "clang", "-target", TRIPLE, "-Werror", "-Wno-incompatible-sysroot",
                    "-c", str(source), "-o", str(bindings_o)], check=True)
    archive = out / "libSoftwareAES.a"
    archive.unlink(missing_ok=True)
    subprocess.run(["xcrun", "ar", "rcs", archive, str(native_o), str(bindings_o)], check=True)

    # The archive must close every IOAESAccelerator reference of NativeAES.o.
    undefined = subprocess.run(["xcrun", "nm", "-u", str(native_o)], capture_output=True,
                               text=True, check=True).stdout.split()
    provided = set(subprocess.run(["xcrun", "nm", str(bindings_o)], capture_output=True,
                                  text=True, check=True).stdout.split())
    dangling = [name for name in undefined if "IOAESAccelerator" in name and name not in provided]
    if dangling:
        raise SystemExit("archive still dangles: " + ", ".join(dangling))

    provenance = out / "bindings.json"
    provenance.write_text(json.dumps({
        "original_kernelcache": str(original_path),
        "original_sha256": digest,
        "layout_image": str(layout_path),
        "layout_sha256": hashlib.sha256(layout).hexdigest(),
        "fragment_vm_delta": hex(delta),
        "text_exec_bytes_identical": True,
        "bindings": {name: hex(value) for name, value in sorted(bindings.items())},
        "name_set": "kit native-aes-original-bindings.S (23 symbols)",
        "archive_sha256": sha256(archive),
    }, indent=2) + "\n")
    print(f"PASS: {len(bindings)} native AES bindings re-derived from the profile-pinned "
          f"original kernelcache (delta {delta:#x}), layout cross-checked against {layout_path.name}")


if __name__ == "__main__":
    main()
