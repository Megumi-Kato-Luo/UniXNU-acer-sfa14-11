# UniXNU Acer Swift Go Pro AI SFA14-11 Pre-work Workspace

This folder is pre-development data and preparation. It is not the board repository and contains no buildable code.
Deliverables are of two kinds: `docs/` named per `UniXNU/LLM-Docs` file responsibilities so they can be moved into LLM-Docs, and `board/` as board repository placeholders for the Mac side to import.

Language: [简体中文](../README.md) | English

## Device

Acer Swift Go Pro AI SFA14-11-QWU1, Snapdragon X Elite X1E-78-100 (Windows device name `X1E78100`), Adreno X1-85, 32 GB memory, 1 TB NVMe, BOE0A92 panel.

## File responsibilities

| File | Responsibility |
| --- | --- |
| `docs/HARDWARE_FACTS.md` | Facts by functional block, each with a per-node pending-check table and evidence level |
| `docs/TODO_EVIDENCE.md` | Collection checklist with runnable commands and required permissions |
| `docs/NEGATIVE_RESULTS.md` | Confirmed negative results and superseded conclusions |
| `docs/NVME_PCIE_PLAN.md` | Decision tree for the internal NVMe root and X1E PCIe, the gate breakdown (S2a/S2b/S2c), collection items and the on-device probe |
| `docs/ACPI_TABLES.md` | Parsing of this board's ACPI firmware tables (IORT/MCFG/MADT/GTDT/PPTT/DSDT, etc.): firmware-level evidence for the storage SID, ECAM, 12 cores and the ITS; §6 covers the DSDT (HID-over-I2C, QUP SE mapping) |
| `docs/G1_RUNBOOK.md` | G1 runbook: mapping the internal NVMe's `EFI_BLOCK_IO` with a UEFI Shell (the S2b/loader prerequisite); fully closed on 2026-12-25 fourth run |
| `docs/S2B_RUNBOOK.md` | S2b device runbook: mechanism rounds R1-A (channel A) / R1-B (channel B) on the stageonly S2bStage.efi, read-only red lines and the cross-check chain |
| `docs/R2_XNU_BUILD.md` | R2 XNU build path assessment: kit resolution passed on real runs, the xnu-12377 + macOS 27.3 IPSW/prelink chain, three host options, and the board device-repo gap list |
| `docs/S2B_RAMBLOCK_INTERFACE.md` | S2b loader↔kernel RamBlock handoff interface draft (lands the D4 contract; Draft, mostly design inference) |
| `tools/g1_uefi/` | ARM64 UEFI Shell binary (hash in provenance) plus the read-only `startup.nsh` probe that auto-runs in the shell |
| `s2b_proto/` | S2b staging prototype: dependency-free dual-mode logic layer (DBRDISK1 pack/validate, seedIdentity, GPT, identification rules; host-side suite green — build-and-unit-test level) + `uefi/` thin layer (full channel-A path; now fully built in a real edk2 workspace into `S2bStage.efi` — compile/link level, not on device) |
| `tools/s2b_pack/` | Pack-time ADT slot reservation tool (`adt_slots.py`: FDT→ADT, place/check/fill 16-byte zero slots; mirrors DarwinBoot's in-place patch and pairing-presence rules; build-and-unit-test level) |
| `evidence/build/` | Build artifact archive (`s2bstage/`: S2bStage.efi + map + PROVENANCE) |
| `evidence/acpi/`, `evidence/dsdt/` | 15 raw ACPI table `.bin` files and the disassembled DSDT `.dsl` (MSDM excluded as a credential) |
| `evidence/g1/` | G1 (UEFI Shell) observation transcription: the firmware publishes `EFI_BLOCK_IO` per GPT partition for the internal NVMe (EUI64 redacted) |
| `docs/FIRMWARE_MANIFEST.md` | Firmware manifest and hashes; binaries stay out of this workspace |
| `docs/HANDOFF_TO_MAC.md` | Mac-side pre-work search and handoff notes |
| `board.toml` | Board config placeholder, field structure copied from `ccmd16/UniXNU-yoga-slim7x` Format 2 |
| `configs/acer_sfa14_11_macos_defconfig` | defconfig placeholder |
| `dts/acer_sfa14_11.dts` | Board DTS placeholder skeleton |
| `board/i2c-map.md` | ACPI I2C node and HID device mapping; closed 2026-12-25 by the DSDT (`_UID` = SE+1 = mainline label+1) |
| `porting.toml` | Porting record placeholder, 9 `[[area]]` entries (including the new `pcie`), field semantics per the baseline |
| `tools/iort_dump.py` | Offline parser for the ACPI IORT exported from the target machine (node listing plus a heuristic ID-mapping scan), used by G8/W2 |
| `tools/dump_acpi_windows.ps1` | Exports every ACPI table on the target machine through kernel32 `EnumSystemFirmwareTables` / `GetSystemFirmwareTable` in elevated PowerShell (W1). Not WMI — see negative result entry 15 |
| `feeds.toml` | Upstream pin placeholder (sm8750 and Sm8550Platform), per the baseline |
| `evidence/` | Raw snapshots from this Windows-side collection pass, de-identified |
| `evidence/baseline/` | Baseline file snapshots (DTS, defconfig, board.toml, feeds.toml) + pinned component sources (`ramblock/`, `darwinboot/`, `unixnu-app/`; hashes in provenance) |
| `evidence/upstream/` | Mainline file snapshots plus `provenance.csv` (repo, repo-relative path, full SHA, byte count, SHA256, fetch date) |

## Evidence levels

Five levels per `UniXNU/LLM-Docs` CONTRIBUTING: design inference, source review, build/unit test, single-round on-device, A/B interleaved or full on-device regression.

This pass only produced two levels: source review, and single-round on-device (Windows-side observation). Windows-side observation is not an XNU on-device pass and must not be recorded as one.

External citations require a complete fetch: check HTTP status, byte count and SHA256; a rate-limit error page or a redirect is not file content. Snapshots and the list are in `evidence/upstream/`.

## De-identification

Workspace files contain no local absolute paths, device serial numbers, personal usernames, credentials, or unrelated tool identifiers. Paths use repository-relative form. Volume GUIDs in `evidence/` snapshots are omitted.

## Hard gates and soft goals

Hard gates: internal NVMe as the root volume, display lit with brightness control, I2C-HID input working, network working.
Soft goals: GPU acceleration; GOP unaccelerated desktop accepted when GPU cannot be lit; internal audio; sleep.
Dropped: NPU, Continuity, internal camera.
