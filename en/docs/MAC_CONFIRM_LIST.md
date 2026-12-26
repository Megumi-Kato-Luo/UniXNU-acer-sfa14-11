# Items to Confirm on the Mac Side (Acer Swift Go Pro AI SFA14-11)

Source: single-round Windows-side observation on the target machine, collected 2026-12-23. Unless marked "confirmed", every item below is at **source-review** or **single-round live observation (Windows side)** level — none constitutes a verified XNU result. After confirmation, write back into the matching block of `docs/HARDWARE_FACTS.md` and `evidence/`.

Baseline reference: `ccmd16/UniXNU-yoga-slim7x` main HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5` (2026-12-18), used for structural comparison only, not as a fact source for this board.

---

## P0 Hard gates (confirm these four first; everything else waits on them)

| # | To confirm | Current state | How to confirm | Write back to |
| --- | --- | --- | --- | --- |
| M1 | Whether the internal NVMe can be mounted and written as the root volume | Model and 4-partition layout confirmed (`evidence/partitions.csv`); contents unknown | Stage 1 on real hardware | `docs/HARDWARE_FACTS.md` block 2 |
| M2 | Whether the display comes up and whether brightness control works | Panel vendor/model confirmed (`BOE0A92`, physical 30x19 cm); 2560x1600 @ 120 Hz and backlight path unverified | `GopFramebuffer` first frame + `CTL_FLUSH` frame rate; DSE/ADM backlight path | block 3 |
| M3 | Actual I2C bus number and 7-bit addresses for keyboard and touchpad, and `hid-descr-addr` | Windows cannot give the parent bus (`Parent` empty, `pnputil /enum-devicetree` no output); "both on `i2c-1`" conflicts with the baseline `i2c0` and is still source-review level | `i2cdetect -l` / `i2cdetect -y <bus>`, or XNU-side I2C enumeration | block 4, `board/i2c-map.md` |
| M4 | Whether networking works; which WLAN firmware is actually loaded, hmt or hsp | FastConnect 7800 (WCN7850) Wi-Fi 7 and dual Bluetooth (UART transport) confirmed; both firmware packages are present | `lspci -nn` + `dmesg \| grep -i wifi`; XNU-side PCIe interrupt and power domain | block 5 |

## P1 Source review (no hardware needed)

| # | To confirm | Current state | How to confirm | Write back to |
| --- | --- | --- | --- | --- |
| M5 | Per-node diff between `dts/yoga_slim7x.dts` and this board (`i2c0 keyboard@5`, `touchpad@2c`, `hid-descr-addr 0x20`) | **Partially closed, premise overturned**: at HEAD the baseline DTS has only `cpus`/`psci`/`memory`/`soc`+`intc`, no I2C or HID nodes; `keyboard@5` has no source support and is void. `touchpad@2c` and `hid-descr-addr 0x20` come from the mainline T14s/Acer files. Diff table rewritten with `[W]/[S]/[B]` levels | Source review done; the "this board" column still needs on-device enumeration | `board/i2c-map.md`, `dts/acer_sfa14_11.dts`, `docs/NEGATIVE_RESULTS.md` item 9 |
| M6 | Provenance of the "mainline acer DTS is a copy of the T14s" judgement | **Closed**: the file exists, commit `7bde0047368525887368ddf112ab590d2da6ea45` (2026-12-04), 31902 bytes and 1566 lines, single-commit history; 1405 lines identical to `x1e78100-lenovo-thinkpad-t14s.dtsi` (89.7%). The "copy" judgement stands, the "not in mainline" judgement is void (the previous round read a 429 error page) | Done; the file remains a reference source, not a fact source for this board | `docs/NEGATIVE_RESULTS.md` items 3, 7, 8, block 9 |
| M7 | Pending `board.toml` fields | **Partially closed**: `gpu-base`/`gpu-size`/`gmu-base`/`smmu-base`/`gpucc-base`, `gpu-spi = 300` and the three `sid` values (0/1/5) match mainline `hamoa.dtsi` at source-review level; `hfi-spi` and `gmu-spi` have no comparable external values; `soc_source` meaning, kit/catalog choice, `kern.maxvnodes` and the time base (19.2 MHz vs 24 MHz conflict) remain open | Check against `NativeMetal` docs and live enumeration, field by field | `board.toml`, block 1 |
| M8 | `defconfig` and the `[[area]]` split in `porting.toml` | **Filled (fill level)**: defconfig keeps the baseline symbols with board-specific values as TBD (data volume UUID, archive names); `porting.toml` has 8 areas (configuration, firmware, storage, display, input, network, gpu, power), all `blocked-needs-device` except configuration, with no device-level evidence | Run `./unixnu defconfig` and `porting-record.py check` on a pinned UniXNU checkout to count as a build + unit test | `board/`, `porting.toml`, `feeds.toml` |

## P2 Needs a bootable environment (no Linux on this machine; `wsl` was blocked by the command safety policy)

| # | To confirm | Current state | How to confirm | Write back to |
| --- | --- | --- | --- | --- |
| M9 | GPIO reset pin / INT pin / GPIO controller number / interrupt numbers | **Partially covered at source-review level (reference values, not this board)**: the mainline acer file gives touchpad INT gpio3, keyboard INT gpio67, codec reset gpio191, WLAN enable gpio117, BT enable gpio116, module reset gpio146 and wake gpio148, NVMe reset gpio152 and wake gpio154, lid switch gpio92, `nvme_reg_en` gpio18; controller is QUPV3 Wrap0 SE0 (`i2c@b80000`, GIC_SPI 373). 89.7% of that file is identical to the T14s DTSI, so reference values are not measurements | `cat /sys/kernel/debug/gpio`, `/proc/interrupts` | block 4 per-node table |
| M10 | Whether the audio control bus is Slimbus or SoundWire; whether the LPASS pinctrl clock still fails | Windows shows only `Qualcomm(R) Slimbus Device` (`ADSP\VEN_QCOM&DEV_0C0F`), no SoundWire node; this coexists with the existing "SoundWire blocked by LPASS clock" record, relationship unconfirmed | `ls /sys/bus/slimbus/devices/`, the SoundWire bus directory, `dmesg \| grep -iE 'soundwire\|slimbus\|lpass\|pinctrl'` | block 6, `docs/NEGATIVE_RESULTS.md` item 4 |
| M11 | Whether SFA14-11 can register core sleep | Baseline `sleep-disabled = 1` (source review); this board unknown | core sleep registration observation | block 7 |
| M12 | Whether GPU acceleration (`NativeMetal` PM4 path) comes up, or whether a GOP fallback is required | Soft target; GPU model confirmed (`Adreno X1-85`), base addresses and SMMU behaviour unverified | `ls /sys/class/devfreq/`, `dmesg \| grep -iE 'adreno\|gmu\|smmu'`; XNU-side PM4 | blocks 1 and 3 |

## Items that do not need the Mac (re-run as administrator on the target machine)

Secure Boot state, ESP partition contents, raw EDID bytes, ACPI/DSDT tables — refused on this machine in the 2026-12-23 round (administrator required). **ACPI/DSDT was closed on 2026-12-25 via the elevated Windows route (W1, kernel32 direct fetch)**, see `docs/ACPI_TABLES.md`; Secure Boot / ESP / EDID (A1/A2/A3) still await an elevated rerun. Commands and required privileges are in group A of `docs/TODO_EVIDENCE.md`; the Mac does not need to handle them.

---

## Inputs already confirmed, safe to reuse (do not redo)

- 18 firmware blobs with filename, source package, byte size, SHA256 and reproducible extraction commands: `docs/FIRMWARE_MANIFEST.md` (`nvme0n1p4` downgraded to a secondary source, see negative result item 1)
- Partition layout and sizes: `evidence/partitions.csv`
- Device enumeration (SoC, GPU, memory, Wi-Fi/Bluetooth, audio, NPU, BIOS 1.00 / `QCOM - 8380` / 2024-06-07): `evidence/devices.csv`
- The two I2C-HID ACPI nodes and registry parameters (`CommandRegister = 34` etc.): `evidence/i2c_hid.csv`, `board/i2c-map.md`

## Closed this round (2026-12-24, Mac-side source review)

- M6 closed: provenance is commit `7bde0047368525887368ddf112ab590d2da6ea45` (2026-12-04, single commit), 31902 bytes and 1566 lines; 1405 lines overlap with the T14s DTSI (89.7%). The "copy" judgement stands and the "not in mainline" judgement is void.
- M5 premise overturned: the baseline DTS has no I2C or HID nodes and `keyboard@5` has no source. The diff table is rewritten at `[W]/[S]/[B]` levels.
- M7 partially closed: GPU and SMMU bases, sizes, SPI 300 and the three sids match mainline `hamoa.dtsi`; `hfi-spi` and `gmu-spi` have no comparable value.
- M8 filled: defconfig, board.toml, porting.toml and feeds.toml written per baseline field semantics, with board-specific values marked TBD.
- M9 gained source-review reference values (GPIO and the QUP SE instance), still to be overwritten on device.
- Group F results: F1 (time base, two different paths, this board records 19.2 MHz), F2 (12 cores in 3 clusters, patch confirmed), F3 (the 4 KiB page table mode applies, but the X1-85 chip constants must be re-derived) and F5 (catalog choice) are partially closed; F4 was closed on 2026-12-25 by the DSDT (`_UID` = SE + 1 = mainline label + 1; only the GpioInt pin encoding awaits the device). F5 carries one blocker: **the catalog has no PCIe NVMe implementation** (`ShengUfs` serves the baseline's UFS; this board is M.2 NVMe), so the storage gate has no maintained driver path.
- Still open: the Windows `_UID` enumeration has no bus device 0 while `&i2c0` carries both HID devices; `hfi-spi` and `gmu-spi` have no comparable value; the kit and this board's archive names are undecided; `AdrenoMetal` was replaced by `NativeMetal` as the deprecated name.

## Closed this round (2026-12-24, third pass: storage and PCIe)

- The storage hard gate is split into S2a/S2b/S2c, with acceptance signals and failure criteria in `docs/NVME_PCIE_PLAN.md` (`en/docs/NVME_PCIE_PLAN.md`).
- Baseline PCIe state verified: neither main nor any of the 35 refs contains an NVMe block-device implementation; branch `feat/yoga83ed-tlmm-dpu-smmu` (`30d22317dbf32214f923440cdd8494c687544c38`, 2026-12-24 12:58) carries a `pcie4` takeover implementation with device-level MSI delivery (run #151 "mask 31, MSI 98"). "Yoga already supports NVMe" does not hold — see negative result entry 14.
- DMA/SMMU conclusion corrected: mainline DT's "no `iommus` plus `dma-coherent`" cannot imply this board needs no SMMU; the baseline IORT study gives Wi-Fi SID `0x40100` and storage SID `0x60100` on one SMMUv3. See negative result entry 13 and the `pcie` area of `porting.toml`.
- Interrupt route closed for the gate stage: no ITS; use the DWC iMSI (DBI `0x820`/`0x824`/`0x828`/`0x82c`/`0x830`) plus controller doorbell SPI, with `pcie6a` candidates SPI 773/774/837–842 and global 672.
- Power-on policy closed: take over by default ("Firmware owns reset, rails and clocks"); the full power-on sequence is only the fallback.
- New collection items G1–G9 (group G in `docs/TODO_EVIDENCE.md`). **G7** (read-only Windows `DeviceID` plus the ACPI root-port path for the NVMe) and **G8** (this board's ACPI IORT SMMUv3 node and storage stream ID) need no device boot and no new privileges — they are the two highest-value next actions.
- Fetch-integrity gate applied: the pages `https://unixnu.com/porting/drivers`, `/drivers/sheng-ufs` and `/reference/components` were fetched in full and archived (HTTP 200, byte counts and SHA-256 in `evidence/provenance.csv`), confirming that the official storage row itself reads **UFS and block/root integration**.

## Write-back and gates

- Five evidence levels (design inference / source review / build + unit test / single-round live / A-B interleaved or full regression); a passing build must never be written as a passing live test.
- Negative results must be recorded, with the applicable baseline, method and conditions, conclusion boundaries, and re-test conditions.
- External citations must check HTTP status, byte count and SHA256; a rate-limit error page or a redirect is not file content (see `docs/NEGATIVE_RESULTS.md` item 8). Snapshots are in `evidence/upstream/`, listed in `evidence/provenance.csv`.
- Chinese and `en/` mirrors kept in sync; citations use `org/repo` + full SHA + repo-relative path; no personal usernames, local absolute paths, serial numbers, or credentials.
- Code PRs that have not passed the author's own testing stay Draft; code PRs and LLM-Docs PRs cross-link.
