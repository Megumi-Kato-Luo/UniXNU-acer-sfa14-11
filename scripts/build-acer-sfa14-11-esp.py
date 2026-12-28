#!/usr/bin/env python3
"""Assemble the acer-sfa14-11 Stage-1 ESP bundle (kernel bring-up variant).

Forked from the baseline pack-stage1-esp.py
(ccmd16/UniXNU-yoga-slim7x @ 2ad5ffd9, snapshot evidence/baseline/repo/tools/),
reduced to what this board's R2 round needs and extended with our own slot
step:

  inputs   : UniXNU.efi + DarwinBoot.efi (built by board/edk2/Stage1Apps.dsc),
             kernel.macho (the kit kernel step output: full-prelink MH_FILESET
             or --skip-prelink native-only), dts/acer_sfa14_11.dts, board.toml
  ADT      : kit devicetree.generate (FDT -> ADT + [adt] overrides + PackedRAMDisk
             zero slot via data=True + random-seed/nvram proxy) followed by
             tools/s2b_pack/adt_slots.py place/check, which adds OUR channel-B
             RamBlockWindows slot and asserts the pairing DarwinBoot expects
             (one 16B zero PackedRAMDisk, one 16B zero RamBlockWindows, no
             TrustCache slot while no .trustcache file is shipped).
  bundle   : esp/EFI/BOOT/BOOTAA64.EFI (= UniXNU.efi menu),
             esp/EFI/UniXNU/unixnu.toml, esp/EFI/UniXNU/Payloads/{DarwinBoot.efi,
             kernel.macho, kernel.macho.adt[, scratch-data.img initrd]}
  manifest : files + sizes + sha256 + boot_args + source revisions (as-built).

No trust cache / root policies / data seed here: those belong to the USB-root
(owner-chain) variant of the baseline and to our R3+ plans. Optional
--initrd takes a packed DBRDISK1 blob (the S2b staged window) so the SAME
channel-A seed the loader packed can boot the kernel for the in-boot
two-side seed closure round.

Deploy is manual on purpose (same USB stick as the S2b rounds): copy the esp/
tree onto the ESP, keep the previous S2BSTAGE.EFI for rollback; see
docs/S2B_RUNBOOK.md.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

DEVICE = Path(__file__).resolve().parents[1]


def sha(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def git_rev(repo: Path) -> str:
    return subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--kit-root', required=True, type=Path, help='UniXNU kit checkout (provides scripts/unixnu/devicetree.py)')
    ap.add_argument('--kernel', required=True, type=Path, help='kernel.macho from the kit kernel step (fileset or native-only)')
    ap.add_argument('--unixnu-efi', type=Path, default=DEVICE / 'evidence/build/stage1apps/UniXNU.efi')
    ap.add_argument('--darwinboot-efi', type=Path, default=DEVICE / 'evidence/build/stage1apps/DarwinBoot.efi')
    ap.add_argument('--initrd', type=Path, help='optional packed DBRDISK1 blob (channel-A seed window) as the entry initrd')
    ap.add_argument('--output-dir', required=True, type=Path)
    ap.add_argument('--dtc', default='dtc', help='device tree compiler (tools-bin)')
    args = ap.parse_args()
    kit = args.kit_root.resolve()
    out = args.output_dir.resolve()
    esp = out / 'esp'
    if esp.exists():
        shutil.rmtree(esp)
    (esp / 'EFI/BOOT').mkdir(parents=True)
    payloads = esp / 'EFI/UniXNU/Payloads'
    payloads.mkdir(parents=True)

    board = tomllib.loads((DEVICE / 'board.toml').read_text())
    adt_opts = board.get('payload', {}).get('adt', {})

    dtb = out / 'acer_sfa14_11.dtb'
    dts = DEVICE / 'dts/acer_sfa14_11.dts'
    subprocess.run([args.dtc, '-q', '-I', 'dts', '-O', 'dtb', '-i', str(dts.parent), '-o', str(dtb), str(dts)], check=True)

    sys.path.insert(0, str(kit / 'scripts'))
    from unixnu import devicetree  # noqa: E402

    slots = str(DEVICE / 'tools/s2b_pack/adt_slots.py')

    # Two ADTs, one per entry (DarwinBoot pairs a zero PackedRAMDisk slot with
    # the entry's Ramdisk input, so the plain entry must carry an ADT WITHOUT
    # that slot). Both carry our RamBlockWindows zero slot (channel-B property;
    # nothing validates it at boot while the adapter stays un-instantiated).
    def build_adt(dest: Path, packed: bool) -> None:
        blob = devicetree.generate(
            dtb, board, unique_chip_id=str(adt_opts.get('unique_chip_id', '')), data=packed)
        gen = out / (dest.stem + '.gen.adt')
        gen.write_bytes(blob)
        place_args = [sys.executable, slots, 'place', str(gen), str(dest)]
        if not packed:
            place_args += ['--no-packedramdisk']
        place_args += ['--no-trustcache']
        subprocess.run(place_args, check=True)
        check_args = [sys.executable, slots, 'check', str(dest)]
        if not packed:
            check_args += ['--no-packedramdisk']
        check_args += ['--no-trustcache']
        subprocess.run(check_args, check=True)

    build_adt(out / 'kernel.plain.macho.adt', packed=False)
    build_adt(out / 'kernel.macho.adt', packed=True)

    shutil.copy2(args.unixnu_efi, esp / 'EFI/BOOT/BOOTAA64.EFI')
    shutil.copy2(args.darwinboot_efi, payloads / 'DarwinBoot.efi')
    shutil.copy2(args.kernel, payloads / 'kernel.plain.macho')
    shutil.copy2(out / 'kernel.plain.macho.adt', payloads / 'kernel.plain.macho.adt')
    shutil.copy2(args.kernel, payloads / 'kernel.macho')
    shutil.copy2(out / 'kernel.macho.adt', payloads / 'kernel.macho.adt')
    if args.initrd is not None:
        shutil.copy2(args.initrd, payloads / 'scratch-data.img')

    kernel_args = ' '.join(str(x) for x in board.get('payload', {}).get('kernel_args', []))
    title = board.get('payload', {}).get('title', 'UniXNU macOS 27.3 (Acer Swift Go Pro AI SFA14-11)')
    # Default entry: plain bring-up (no initrd, ADT without the packed slot) -
    # isolates kernel/console faults from the storage driver. With --initrd a
    # second entry boots the same image WITH the channel-A seed window (A2).
    entries = [
        '[[entry]]\n'
        'id = "xnu"\n'
        f'title = {json.dumps(title + " [plain]")}\n'
        'type = "xnu"\n'
        'path = "Payloads/kernel.plain.macho"\n'
        f'args = {json.dumps(kernel_args)}\n'
    ]
    if args.initrd is not None:
        seed_args = (kernel_args + ' ' + str(board.get('payload', {}).get('seed_extra_args', ''))).strip()
        entries.append(
            '[[entry]]\n'
            'id = "seed"\n'
            f'title = {json.dumps(title + " [channel-A seed]")}\n'
            'type = "xnu"\n'
            'path = "Payloads/kernel.macho"\n'
            'initrd = "Payloads/scratch-data.img"\n'
            f'args = {json.dumps(seed_args)}\n'
        )
    entries.append(
        '[[entry]]\n'
        'id = "reset"\n'
        'title = "Restart"\n'
        'type = "action"\n'
        'action = "reset"\n'
    )
    (esp / 'EFI/UniXNU/unixnu.toml').write_text(
        'version = 1\n'
        '[boot]\n'
        'timeout = 3\n'
        'default = "xnu"\n'
        '[kits]\n'
        'autoload = false\n'
        '[[driver]]\n'
        'path = "Payloads/DarwinBoot.efi"\n'
        + ''.join(entries)
    )

    files = sorted(p for p in esp.rglob('*') if p.is_file())
    manifest = {
        'boot_args': kernel_args,
        'unique_chip_id': str(adt_opts.get('unique_chip_id', '')),
        'initrd': args.initrd is not None,
        'revisions': {
            'kit': git_rev(kit),
            'device_repo': git_rev(DEVICE),
            'darwinboot_repo': git_rev(kit / 'drivers/DarwinBoot'),
        },
        'files': {p.relative_to(out).as_posix(): p.stat().st_size for p in files},
        'sha256': {p.relative_to(out).as_posix(): sha(p) for p in files},
    }
    manifest_path = out / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')

    zip_path = out / 'acer-sfa14-11-stage1-esp.zip'
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(manifest_path, 'manifest.json')
        for path in files:
            zf.write(path, path.relative_to(out).as_posix())
    with zipfile.ZipFile(zip_path) as zf:
        for name, expected in manifest['sha256'].items():
            with zf.open(name) as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
                    raise SystemExit(f'ESP archive hash mismatch: {name}')
        if zf.read('manifest.json') != manifest_path.read_bytes():
            raise SystemExit('ESP archive manifest mismatch')
    print(f'Verified {len(files)} files in {zip_path.name} ({zip_path.stat().st_size} bytes)')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
