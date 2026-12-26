# This board's ACPI firmware tables (2026-12-25)

Source: tables exported from the target machine (BIOS 1.00, `QCOM - 8380`) by `tools/dump_acpi_windows.ps1`
(kernel32 `GetSystemFirmwareTable`, provider `'ACPI'`), archived in `evidence/acpi/` (14 in the first round;
15 after the same-day direct DSDT fetch); per-file byte counts and SHA-256 are in `evidence/provenance.csv`. MSDM is a license credential table: the exported copy was deleted,
its contents were never read, and it will not be re-imported.

Evidence level: this parses **data the firmware of this very machine emits** (single export round plus offline
decode), one tier above mainline DT reference values; XNU on-device behaviour still has not happened, so the P1
probe remains the final arbiter.

## 1. IORT (29 nodes, creator `QCOM QCOMEDK2`)

Node walk layout as captured: 36-byte standard header, `node_count`(u32) at 36, 12 further bytes, first node at 48.
Node header (16 bytes): type u8 @0, length u24 @1, revision u8 @4, reserved @5..7, id u64 @8; ID mapping records
20 bytes. The first `tools/iort_dump.py` read the node header as three u32s, which is wrong; the manual walk below
is the basis (tool to be fixed).

| Node | Content | Reading |
| --- | --- | --- |
| node0 @48 | legacy SMMU node (type 3), base `0x15000000`, span `0x100000`, model `3` | the `apps_smmu`; long node (844 B, context-interrupt array) serving on-SoC peripherals |
| node1 @892 | legacy SMMU node, base `0x3da0000` | the `adreno_smmu`. Matches mainline `adreno_smmu@3da0000` — **the GPU SMMU base now has this-board firmware evidence** |
| node2..9 | 8 PCI root complex nodes (type 2), fields carry segments 0..7 | the full PCIe controller set as ACPI sees it; corresponds to the 8 MCFG segments |
| node10..26 | 14 ITS group nodes (type 1), sizes 81..941 B | one contains ASCII `\_SB.GPU0` — MSI/ITS description for the GPU. Existence matches mainline `gic_its@17040000` |
| node27 @5173 | named component (type 4), token `0x15400000` | **`pcie_smmu` is handed to the OS as a named component**: in the ACPI view it is OS-owned device, not the `status="reserved"` (Gunyah) framing from mainline DT |
| node28 @5261 | type 0 stub, len 24 | uninterpreted |

**RC → SMMU ID mapping (the key for the storage SID)**: each RC node carries a mapping array from `node+40`:
RID space `0xffff`, output reference `0x1435` (= node27, token `0x15400000`, i.e. `pcie_smmu`), output base
`segment << 16` (segment 5 → `0x50000`, segment 6 → segment base `0x60000`). So **SID = (segment << 16) | RID**.
The records are a 16-byte vendor encoding, not the spec's 20-byte field order; the semantics are inferred from
consistency across the 8 nodes plus independent agreement with the baseline's IORT study — recorded as
"firmware-table parse plus consistency inference".

Combined with G7: the NVMe sits under root complex instance 6 (segment 6) at dev 0 fn 0; if bus = 1 the RID is
`0x100` and **this board's storage SID is `0x60100` — identical to the baseline Yoga IORT study value** (previously
a guess, now firmware-table evidence; the P1 probe still closes the behavioural loop).

## 2. MCFG (8 ECAM segments)

| segment | ECAM base | buses | maps to |
| --- | --- | --- | --- |
| 0 | `0x400000000` | 0-255 | |
| 1 | `0x500000000` | 0-255 | |
| 2 | `0x6000000000` | 0-255 | |
| 3 | `0x740000000` | 0-1 | |
| 4 | `0x7c000000` | 0-1 | Wi-Fi (WCN7850, `17cb:1107`) |
| 5 | `0x7e000000` | 0-1 | |
| 6 | `0x70000000` | 0-1 | **NVMe (`2646:501b`)** |
| 7 | `0x74000000` | 0-1 | |

segment 6, bus 1, dev 0, fn 0 ECAM address = `0x70000000 + (1 << 20)` = **`0x70100000`**, numerically identical to
the mainline config window; DT's `dbi=0x70000000` and ACPI's segment-6 ECAM base sharing an address is not a
contradiction (DT describes iATU resources, ACPI describes ECAM; same physical aperture, different meaning per
boot path). The PCIe takeover's first config read should use the MCFG ECAM base, not a copied DT resource list.

## 3. MADT / APIC (rev 5)

- 12 × GICC (cpuif 0..11) — **firmware-level evidence for 12 cores**, consistent with `hamoa-oryon-smp.patch` sizing.
- GICD @ `0x17000000`, version 4, ITS GSIV field 0.
- **One GITS (ITS) @ `0x17040000`** — same address as mainline `gic_its@17040000`: the ITS exists in this firmware's
  ACPI model, so B4's eventual ITS plus MSI-X route has a firmware basis; the gate-stage order
  (polling → iMSI plus doorbell → ITS) is unchanged.
- **No GICR entries**: the redistributor range XNU needs (`0x17080000 + 0x300000`, 12 stride `0x40000`) is not
  obtainable from ACPI here and must come from the board DTS/ADT — our DTS already carries the baseline shape.

## 4. GTDT / SPCR / DBG2 / PPTT / SDEV / TPM2

- GTDT: four generic timer frames (GSIV `0x1a/0x1b/0x1d/0x1e`, flags 4); watchdog frames are all zero.
- SPCR: a console descriptor exists; GAS decode deferred to console work.
- DBG2: seven debug devices, first named `\_SB.UARD` (UART) — a kernel-log channel candidate.
- PPTT (rev 1): structurally 3 cluster-level nodes plus 12 processor nodes with cache references, matching
  12 cores in 3 clusters; field-level decode deferred to scheduler tuning. **Another corroboration of F2.**
- SDEV: security device `\_SB.SISP` plus `QCOM0CCC`, memory `0xa0cca0` size `0x40` — SIPP-related, registered for later.
- TPM2: present (84-byte descriptor).

## 5. Undecided and next items

- CSRT (47 KB proprietary), BGRT, FPDT, UEFI, FACP: not decoded this round.
- Exact pairing of the 14 ITS groups with the 8 RCs (per-segment doorbell SPI lists): decode only as far as needed;
  B4 starts at polling plus iMSI and is not blocked.
- `iort_dump.py` must be rewritten to the correct node-header layout from §1 (this round used a throwaway manual walk).
- The P1 DMA-identity probe remains the behaviour closure for B3.
- ~~DSDT missing~~ **closed (same-day follow-up round)**: the enumeration indeed omits DSDT (matching the spec
  inference that the XSDT lists everything except DSDT/FACS, with DSDT referenced by FACP), but once the script
  fetched it directly, `GetSystemFirmwareTable('ACPI','DSDT')` returned 226,864 bytes. Decode in §6; A4 is
  closed and F4 is settled in §6 plus `board/i2c-map.md`.

## 6. DSDT (direct fetch succeeded 2026-12-25; the primary data source for A4/F4)

`evidence/acpi/DSDT.bin`: revision 2, 226,864 B (header length closed, checksum normalises to zero),
OEM `QCOMM` / `SDM8380` / rev 3, Creator `MSFT` 0x05000000 — a Qualcomm EDK2 firmware table built by the
Microsoft ASL toolchain. Disassembly: `evidence/dsdt/dsdt.dsl` (iasl 20261217, built from source locally):
237 Scope/Device blocks, 154 direct children of `_SB`, 183 `_HID` entries.

**Interlocks with existing evidence**:

- `PCI0..PCI7`: `_HID EisaId("PNP0A08")`, `_UID 0..7` — matching G7's `ACPI\PNP0A08\6` (the root complex instance 6
  hosting the NVMe) and the eight MCFG segments one-to-one.
- `GPU0` (no `_HID`, `_UID 0`, with interrupt children) — the very `\_SB.GPU0` path name in the IORT ITS groups.
- `UARD` (`QCOM0C16`, `_UID 0x16`, GSIV `0x34d`) — matching the SPCR/DBG2 console `\_SB.UARD`; `UR15` is the same
  class at `_UID 0x0F`.
- Seven I2C controllers (`QCOM0C10`, `_UID` 1/2/4/5/6/8/9): `_STR` states the QUP position outright
  (`QUP_0_SE_0..SE_7`, `QUP_1_SE_0`), MMIO `0xb80000 + SE*0x4000` (QuP1: `0xa80000`). Every one lines up with the
  `i2c0..i2c23` labels of mainline `x1e80100.dtsi` (`v6.17` = `6063257da111c7639d020c5f15bfb37fb839d8b6`) via
  **GSIV = SPI + 32** ⇒ **Windows `_UID` = global SE + 1 = mainline label + 1**; the "no bus 0" observation is a
  numbering-base difference, not a hardware difference. The absent UIDs 3/7 are exactly the SE2/SE6 the firmware
  does not publish. Full table in `board/i2c-map.md`.
- Input-side HID devices: `TCPD` (`QTEC0002`, **`_CID PNP0C50`** = HID-over-I2C) @I2C1 **0x2C** and `ECKB`
  (`QTEC0001`, PNP0C50) @I2C1 **0x3A**, each with `GpioInt (Edge, ActiveLow, ExclusiveAndWake, PullUp)` → `GIO0`,
  pin lists `0x0380`/`0x0180` (**encoding rule unresolved**, see i2c-map). They agree completely with the acer
  community DTS (`&i2c0 touchpad@2c / keyboard@3a`, 400 kHz) — two independent sources cross-validate.
- GPIO: `GIO0` (`QCOM0C0C`, MMIO `0xf100000` = TLMM), `QGP0/1/2` (`QCOM0C88` at `0xb04000`/`0xa04000`/`0x804000`).
- Relevant to S2a (external USB root): `URS0/1/2` (`QCOM0C8B/0C8C/0D07`), `USB3/USB4` (`QCOM0D08/0D09`).
  Others: `LID0` (`PNP0C0D` lid switch), `WPSS` (GSIV `0x37d`, Wi-Fi subsystem), `SISP` (`QCOM0CCC`, matching SDEV),
  `NSPM` (QCOM0D0A) as a 0x76 consumer on I2C6, `SAR1/2`@I2C6 0x28/0x2C, `UCS0` 0x08 on I2C2/4/8, and the PMIC side
  on `ABD` (`QCOM0427`) plus the `IC12` virtual bus. `UFS0` (`QCOM24A5`) exists although this board has no UFS disk —
  firmware generality; it does not affect the storage gate.

Evidence level **[F] firmware-table parsing**; the DTS interrupt-pin attribution (tlmm 3/67 are community values)
and the GpioInt encoding still await the first device round. The rerun folder again contained an old MSDM leftover
(mtime 10:01, pre-fix script); it was deleted unread as before. The 14 older tables matched the rerun list
byte-for-byte (hashes in provenance).
