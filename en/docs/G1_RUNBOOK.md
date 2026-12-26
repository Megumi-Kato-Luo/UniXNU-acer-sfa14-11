# G1 runbook: mapping the internal NVMe's `EFI_BLOCK_IO` with a UEFI Shell

Goal: decide whether the **stock UEFI publishes `EFI_BLOCK_IO` for the internal NVMe** (§4 G1, the prerequisite of the S2b/loader route), and tie the handles and device paths to G7's `2646:501b` (root complex instance 6, dev 0 fn 0). Everything is read-only; not one byte is written to the NVMe.

Materials (already prepared in this workspace):

| File | Purpose | Verification |
| --- | --- | --- |
| `tools/g1_uefi/shellaa64.efi` | ARM64 UEFI Shell (pbatard/UEFI-Shell 26H2, built from edk2-stable202608, signed release by the author) | SHA-256 `ce22900f22bce4e31edc26adc7bdb7608ece852d24370a9cf4095e4a2be5aa9e` (matches the published value; HTTP 200, 1,105,920 B, recorded in provenance) |
| `tools/g1_uefi/startup.nsh` | Read-only probe that runs automatically in the shell and writes logs to `\g1\` on the stick | local tool |

You also need an **8 GB+ USB stick** (it will be reformatted; move anything off it first).

## Step 0 (Windows side, closes A1 on the way)

In an administrator PowerShell:

```powershell
Confirm-SecureBootUEFI
Get-FileHash -Algorithm SHA256 <the two files after you copy them over>
```

Report the True/False and one hash back to me. If Secure Boot is True and the stick is refused at boot, Secure Boot has to be turned off **temporarily** in the firmware settings (reversible; the owner decides, and the change gets recorded in the archive).

## Step 1: build the stick (on the target machine's Windows)

```powershell
diskpart
list disk                 # identify the USB disk number; do NOT pick the wrong one below
select disk N
clean
convert mbr
create partition primary size=512
format quick fs=fat32 label=G1
assign
exit
```

Then in Explorer:

1. Create `\EFI\BOOT\`, copy `shellaa64.efi` there and **rename it to `BOOTAA64.EFI`**.
2. Copy `startup.nsh` to the stick's **root**.

## Step 2: boot the shell

Reboot the target and open the boot menu (Acer usually: tap **F12** at power-on; if that fails use Settings → System → Recovery → Advanced startup → Use a device → the USB). Pick the stick (it may show as `UEFI: <stick name>`). The shell runs `startup.nsh` automatically (about a minute); if it sits at the prompt instead, type `startup.nsh` and press Enter.

When you see `G1 done.`, power off and pull the stick.

## Step 3: bring it back

Paste the whole **`\g1\` folder** from the stick into the chat (same as the ACPI folder last time).

## How the logs are read (I parse them; the criteria here)

| File | Answers |
| --- | --- |
| `02_devices.txt` / `03_drivers.txt` | whether an NVMe driver like `NvmExpressDxe` is loaded in the firmware |
| `04_dh_blockio.txt` | the full set of `EFI_BLOCK_IO` handles — the direct answer for the S2b loader's field of view |
| `08_map.txt` / `09_devtree.txt` | which device path each BlockIo hangs off (PCI segment/root bus/dev.fn), interlocking with G7 |
| `06_dh_fs.txt` | whether the firmware also publishes file systems (even less loader work) |
| `10_memmap.txt` | contiguous free RAM overview for staging-buffer planning (S2b) |
| `00/01` | shell version and alias environment (debugging) |

**Negative-result plan**: if there is no NVMe driver / BlockIo handle, G1 is archived in the negative-result format (the firmware I/O prerequisite for S2b fails), the loader route falls back to "USB root first, then straight to S2c", and `docs/NVME_PCIE_PLAN.md` §4/§7 are updated with the conclusion.

## Red lines

Nothing beyond the above: no `load`, no `store`, no `dmem` with write semantics, no `format`, no `mv`-type commands; touch no firmware setting except the temporary Secure Boot toggle; leave the boot order alone (pulling the stick restores everything).

## First-run record and rerun guide (2026-12-25)

- **The first run already answered G1's main question: YES.** The stick booted, and the shell's own startup banner
  showed the firmware publishing `EFI_BLOCK_IO` per GPT partition for the internal NVMe
  (`PcieRoot(0x6)/…/NVMe(0x1,…)/HD1|HD3|HD4`, NSID = 1; LBAs byte-exact against the partition table). Transcription
  and criteria are in `evidence/g1/00_screen_transcription_2026-12-25.txt`.
- Secure Boot measured **False** (A1 closed): the unsigned Shell booted directly — **no firmware setting changes needed**.
- Script bug: an `if` without `then` aborted line 3, so the 11 logs were never written (negative result 16).
  `tools/g1_uefi/startup.nsh` is fixed.
- **Rerun (all that remains)**: replace `startup.nsh` at the stick root with the fixed version (nothing else changes),
  boot once more, wait for `G1 done.`, and bring back the `\g1\` folder. What it completes: driver name and version,
  the whole-disk handle, HD2/hidden partitions, the full devtree, and memmap (staging-buffer planning).
- The probe deliberately **excludes `smview`**: SMBIOS carries serial numbers, which conflicts with the standing
  redaction rules; don't collect what isn't needed.

## Second-run record and third-run guide (v3)

- Second run (18:59): **the banner delivered the complete picture** (whole-disk BLK2, all six LBA fields exact, and the
  alias-instability lesson), but the v2 script still aborted — `version` is called `ver` in Shell 2.x, and after
  `mkdir g1` failed, redirecting was fatal (the default current volume is not necessarily the stick's fs).
  See the negative-result 16 addendum.
- **Third-run guide (v3)**: replace `startup.nsh` at the stick root with v3 (nothing else changes) and boot. v3 first
  finds the volume holding `startup.nsh` across `FS0:..FS3:`, switches to it explicitly, and only writes once `g1\`
  is confirmed; if directory creation fails it prints a diagnostic and halts (writing to no volume, internal disk included).
  If it still fails, just photograph the screen — the banner already answers most of G1; the logs only owe the driver
  name, HD2 identities, devtree and memmap.

## Third-run record and fourth-run guide (v4)

- Third run (19:20): the script ran to completion this time without aborting, but v3's three dialect errors
  (`set` spacing, the failed bare-`%VAR%` drive switch, the lone `-` echo flag) still left no logs written
  (negative result 16, further addendum). The banner matches round 2 verbatim (BLK2/3/5/6/0); G1's verdict stands.
- **One thing to check**: run2/run3's `mkdir g1` ran against the "shell's current volume", whichever that was.
  Back in Windows, glance at the stick's root: if a `g1` folder exists (possibly created in round 2, maybe with
  partial files), just delete it; if it is not there, **do not go probe the internal disk yourself** — tell me and
  I will give read-only steps. This is exactly why v4 gates every write on `startup.nsh`'s presence: from now on
  nothing gets created or written on any other volume.
- **Fourth-run guide (v4)**: replace `startup.nsh` at the stick root with v4 (nothing else changes) and boot. v4 uses
  no variables and per-volume absolute paths; on success it prints `G1 wrote logs to FSx:\g1` (which also tells me the
  stick's FS letter) → power off and bring back the `\g1\` folder. If that line never appears, type `map` at the
  `Shell>` prompt, press Enter, and photograph the screen.

## Fourth-run success record (2026-12-25 19:44)

v4 passed first try: `G1 wrote logs to FS3:\g1` (also pinning the stick as FS3 and closing the run2/3 mkdir question — it was the stick all along).
All 11 logs came back and are archived in `evidence/g1/run4/` (UTF-16LE, per-file hashes; originals carry EUI64/serial/MAC — redact before publishing).
**G1 is now fully closed**: `NvmExpressDxe`, the whole-disk handle (BlockIo2/DiskIO2/DiskInfo), HD2/ESP, devtree and memmap (30 GiB contiguous block) all captured;
side findings: a firmware Wi-Fi SNP stack (QCA UEFI WLAN Controller), the `VenHw(7CCE9C94-…)` virtual block family (unresolved), and INSYDE UEFI 2.90.
Redacted digest: `evidence/g1/01_run4_findings.txt`.
