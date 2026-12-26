# Negative Results and Known Boundaries

Collected 2026-12-23. Each entry covers target and applicable baseline, method and conditions, observation, conclusion boundary, and retest conditions.

## 1. "nvme0n1p4 is the only source of .mbn" is superseded

- Target and baseline: firmware source decision for SFA14-11, prior project record.
- Method and conditions: read-only Windows disk partition enumeration plus a driver store scan.
- Observation: the disk has only 4 partitions and partition 4 is a 214747316224 byte data volume, not a firmware partition. The driver store contains 18 `.mbn` files covering ADSP, CDSP, VSS, EVA, WLAN and HDCP, readable without flashing firmware.
- Conclusion boundary: DriverStore covers what the XNU side may need for remoteproc and WLAN. If a specific blob exists only in an OEM partition, partition-side confirmation is still required.
- Retest conditions: retest when the XNU side needs a blob absent from DriverStore, or needs an OEM variant with a different signature or version.

## 2. The Windows side cannot resolve the parent I2C bus of the HID devices

- Target and baseline: the actual I2C bus number of keyboard and touchpad, against the `i2c0` description in `ccmd16/UniXNU-yoga-slim7x` HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5`.
- Method and conditions: `Get-CimInstance Win32_PnPEntity` reading the `Parent` field, and `pnputil /enum-devicetree`.
- Observation: `Parent` is empty for `ACPI\QTEC0001` and `ACPI\QTEC0002`; `pnputil /enum-devicetree` produced no output. The registry only exposes ACPI `_HID` and `Device Parameters`, no bus number or I2C address.
- Conclusion boundary: the prior record values `048D:8987` and `36B6:C001` and the "both on i2c-1" claim remain source-review level and cannot be recorded as an on-device pass.
- Retest conditions: retest on any bootable Linux or XNU environment by enumerating I2C buses and device addresses.

## 3. "No acer x1e board DTS exists in mainline" is void (corrected 2026-12-24)

- Target and baseline: locating the origin of the judgement "mainline acer DTS is a copy of T14s".
- Method and conditions: reading `Documentation/devicetree/bindings/arm/qcom.yaml` and `arch/arm64/boot/dts/qcom/Makefile`.
- Observation (2026-12-24 recheck, snapshots in `evidence/upstream/`): the bindings contain `acer,swift-go-sfa14-11 - medion,sprchrgd14s1 - tuxedo,elite14gen1 - const: qcom,x1e78100` (line 1296, unchanged from the previous round). The Makefile lines 544-545 build `x1e78100-acer-sfa14-11.dtb` and `x1e78100-acer-sfa14-11-el2.dtbo`, and the file `arch/arm64/boot/dts/qcom/x1e78100-acer-sfa14-11.dts` exists: 31902 bytes, 1566 lines, single-commit history, commit `7bde0047368525887368ddf112ab590d2da6ea45` (2026-12-04), GitHub author `Bins94`.
- Cause of the conflict with the previous record: the previous Makefile snapshot was a 313 byte HTTP 429 rate limit error page, not file content. That half of the conclusion is void; see entry 8.
- Conclusion boundary: the "copy of T14s" judgement now rests on the quantified result in entry 7 and its origin is located. The acer DTS is still not a source of facts for this board, only a source-review reference.
- Retest conditions: overwrite its concrete values with on-device results once the I2C addresses, panel model and audio control bus are measured.

## 4. Only Slimbus is visible on the Windows side, no SoundWire node

- Target and baseline: the audio control bus type for SFA14-11; the prior record is SoundWire blocked by an LPASS pinctrl clock failure.
- Method and conditions: read-only Windows device enumeration.
- Observation: `Qualcomm(R) Slimbus Device` (`ADSP\VEN_QCOM&DEV_0C0F`) and `Aqstic Audio DSP and Calibration Manager` (`SUBSYS_180B1025`) are present; no SoundWire device node was seen.
- Conclusion boundary: the Windows driver stack uses an ADSP-side path, which does not disprove the XNU side SoundWire dependency. Both records coexist and the relation is unresolved.
- Retest conditions: retest on-device under Linux by checking the `slimbus` and `soundwire` bus directories and the LPASS pinctrl clock state.

## 5. This machine cannot host Linux-side collection

- Target and baseline: performing Linux-side enumeration on this machine, which is the target hardware itself.
- Method and conditions: checking for a bootable Linux or WSL.
- Observation: no bootable Linux exists. The `wsl` command was rejected by the command safety policy, so the WSL state could not be confirmed.
- Conclusion boundary: all Linux-side items (bus, GPIO, interrupt, SMMU, remoteproc, PCI) can only be verified after a Mac-side artifact runs on the target hardware, or under an external bootable environment.
- Retest conditions: retest when a bootable Linux environment is available (external USB or a bootable image in CI).
- Updated 2026-12-24 third pass: the owner confirmed **this machine has no usable Linux and no self-made bootable media will be produced**, so group C and the "Linux `acpidump` for IORT" route are closed. Replacement route: on elevated Windows use kernel32 `EnumSystemFirmwareTables` plus `GetSystemFirmwareTable` with provider `'ACPI'` to export every table, parsed offline with `tools/iort_dump.py`; device topology and identity move to `Get-PnpDevice` / `Get-PnpDeviceProperty`. The originally written `Get-CimInstance Win32_ACPITable` does not work, see entry 15. WSL2 is not used: it runs inside a lightweight VM, so its `/sys/firmware/acpi/tables` is the VM's ACPI and not the host firmware (not tested; a route judgement).

## 6. Administrator-scoped items were unreadable this round

- Target and baseline: Secure Boot state and ESP contents.
- Method and conditions: `Confirm-SecureBootUEFI` and a read-only volume path listing.
- Observation: both returned access denied.
- Conclusion boundary: "Secure Boot disabled" carries over from the prior record and is unverified this round. ESP contents are unknown.
- Retest conditions: retest by running the same commands as administrator.

## 7. Overlap between the acer board DTS and the T14s DTSI (quantified, supports the copy judgement)

- Target and baseline: how far the file cited in entry 3 is a fact about this board.
- Method and conditions: line by line comparison of `evidence/upstream/x1e78100-acer-sfa14-11.dts` (1566 lines) with `evidence/upstream/x1e78100-lenovo-thinkpad-t14s.dtsi` (1985 lines), counting identical non-empty lines; snapshots and hashes in `evidence/provenance.csv`.
- Observation: 1405 of 1566 non-empty lines are identical (89.7%); `diff` output is 1412 lines. The acer differences concentrate in `model` and `compatible`, the backlight (`&pm8550_pwm` channel 3, where the T14s uses `&pmk8550_pwm` channel 0), `chosen.stdout-path = "serial0:115200n8"` (`serial0 = &uart21`), the SoundWire and WSA macro speaker routing and DMIC assignment, `wcn7850-pmu` and the `vreg_wcn_*` supplies, and the `pcie4` and `pcie6a` reset and wake GPIO. The I2C-HID block is copied from the T14s with the model name comments removed.
- Conclusion boundary: this is a community authored derivative file, not a measurement of this board. The identical part inherits T14s assumptions; only the differing part is board specific, and it is equally unverified on device. Usable as a source-review reference, not as a source of facts.
- Retest conditions: overwrite node by node after on-device enumeration of the I2C bus and addresses, EDID readout, and confirmation of the audio control bus.

## 8. Method defect in the previous Makefile judgement (fetch integrity)

- Target and baseline: verifiability of external source citations.
- Method and conditions: the previous round fetched `arch/arm64/boot/dts/qcom/Makefile` over HTTP; this round refetched and checked byte count and HTTP status.
- Observation: the previous snapshot was 313 bytes containing `429: This request was rate-limited ...`. The complete fetch this round is 32976 bytes (SHA-256 `fd6539939bcd22787726134090fd8f31e1dec1cc7c577645cadabd58b9ce4882`).
- Conclusion boundary: any conclusion of "file does not exist" or "no such entry" must rest on a complete fetch, with byte count and hash recorded in the snapshot. Rate limits, redirects or error pages cannot be treated as file content.
- Retest conditions: on every external file citation, check HTTP status, byte count and SHA-256; refetch and rejudge whenever a snapshot looks abnormal.

## 9. "Baseline `dts/yoga_slim7x.dts` contains `i2c0 keyboard@5`, `touchpad@2c`, `hid-descr-addr 0x20`" does not hold at HEAD

- Target and baseline: the premise of the diff table in `docs/MAC_CONFIRM_LIST.md` M5 and `board/i2c-map.md`.
- Method and conditions: complete fetch of `dts/yoga_slim7x.dts` at baseline HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5` (3689 bytes), read in full; full repository search for `i2c`, `hid-descr`, `keyboard` and `touchpad`.
- Observation: the baseline DTS contains only `model` and `compatible`, `cpus` (12 Oryon nodes), `psci`, `memory@80000000`, `soc` and `intc` (GICv3, `unixnu,adt-name = "intc"`). It has no I2C or HID nodes. In the baseline repository `i2c` appears only in `porting.toml` (Stage 4 plan) and `package/yoga-cdc/qcom-dwc3.c`. No `keyboard@5` anywhere.
- Conclusion boundary: the "baseline value" column in M5 cannot be taken from the baseline DTS. I2C-HID on the baseline is a planned stage, not a landed board description. `touchpad@2c` and `hid-descr-addr 0x20` actually come from the Linux mainline T14s and Acer files (entry 7). `keyboard@5` has no source support and is void.
- Retest conditions: write the values into this board DTS after on-device enumeration of I2C and the HID descriptor address; the corresponding nodes in `dts/acer_sfa14_11.dts` then move from reference values to on-device values.

## 10. `soc_source = "sm8750"` must be read separately from this board's GPU path

- Target and baseline: `board.toml` `soc_source` carries over from the baseline, whose value was reused from the Xiaomi Pad 8 Pro port (baseline porting.toml findings).
- Method and conditions: read the description of `IssacL04/UniXNU-sm8750-common` at the commit pinned in `feeds.toml`, `feaa135df4763e3c19a155402e6b17b124a12e13`.
- Observation: that common repository describes SM8750 (Adreno 830, Gen8 GMU) GICv3, 19.2 MHz timer, UFS, GCC and SMMU resources; its DTSI GPU nodes are an A830 backend with `chip-id` `0x44050001` and its CPU topology is 8 cores in 2 clusters (Aff1 core, Aff2 cluster). This board is an A7xx Adreno X1-85 using `Adreno740` and `NativeMetal`, and the baseline DTS is 12 cores in 3 clusters.
- Conclusion boundary: `soc_source = "sm8750"` covers only the reused shared resources; it cannot be used to infer this board's GPU nodes, SMMU behavior or cluster count. GPU fields need separate confirmation against `NativeMetal` and on-device readings; the SMP cluster count and patch series (baseline uses `device:patches/xnu/hamoa-series`) need confirmation for 12 cores in 3 clusters.
- Retest conditions: rejudge after checking the nodes and symbols actually used by this board against the pinned sm8750 feed and the `NativeMetal` documentation.

## 11. "A catalog component can be used directly for this board's storage gate" is overturned

- Target and baseline: feasibility of the internal NVMe root gate, against the storage capability row of `https://unixnu.com/porting/drivers` and the baseline `ShengUfs` selection.
- Method and conditions: search the component catalog and the driver repository list (storage and root capability, official drivers, community drivers).
- Observation: the storage and root implementations listed are `ShengUfs`, `RamBlock`, `VirtioMmioBlock` and `VerifiedRoot`; the official driver list has no PCIe NVMe driver, and the community list has only UFS and eMMC forks. `ShengUfs` serves the baseline board's UFS, while this board is M.2 PCIe NVMe.
- Conclusion boundary: this board's storage gate has no maintained driver path. Possible routes: an external USB root first through `QcomDwc3` (implemented, and the baseline reached root that way), then a new PCIe host plus NVMe namespace driver, or a firmware block I/O route. This is a capability gap, not a failed test.
- Retest conditions: rejudge when a PCIe NVMe implementation appears in the catalog, or when this board completes one full read request through firmware block I/O or a new driver.

## 12. The baseline `AdrenoMetal` selection is not the name this board should carry

- Target and baseline: `board.toml` `[components] include` carried from the baseline, which contains `AdrenoMetal`.
- Method and conditions: search `https://unixnu.com/drivers/repositories` and the component catalog notes.
- Observation: `AdrenoMetal` (`metal2vulkan` + Turnip) is marked deprecated and not recommended for new ports; `NativeMetal` is the mainline frontend. The baseline findings also record that its CI switched to standalone `UniXNU/NativeMetal` (`NativeAdrenoMetalV2`, zero `metal2vulkan`, Vulkan or Turnip).
- Conclusion boundary: this board selects `NativeMetal`. This is a naming and route-level fact and does not change the fact that the GPU path has not run on this board.
- Retest conditions: if this board ends up using another frontend, re-select by canonical catalog ID and write back.

## 13. "The mainline PCIe nodes have no `iommus`, so this board's NVMe needs no SMMU" — void (2026-12-24)

- Target and baseline: whether DMA for an X1E PCIe endpoint (the internal NVMe) requires SMMU translation. The baseline was `evidence/upstream/hamoa.dtsi`, where `pcie6a` has no `iommus` and has `dma-coherent`, and `pcie_smmu: iommu@15400000` carries `status = "reserved"` (held by Gunyah) with no node referencing it.
- Method and conditions: the inference "IOVA == PA, no SMMU programming needed" was drawn from mainline first. Then `git ls-remote` listed all 35 refs of the baseline repository, `git fetch --depth 1 --filter=blob:none` pulled every branch tip, and each ref was scanned by file name and in `porting.toml`. This located `docs/yoga-wifi-pci.md` on branch `feat/yoga83ed-tlmm-dpu-smmu` (commit `30d22317dbf32214f923440cdd8494c687544c38`, 2026-12-24 12:58 +0800), snapshot `evidence/baseline/branch-pcie/yoga-wifi-pci.md`.
- Observation: that file states "The earlier IORT study assigns Wi-Fi SID 0x40100 and storage SID 0x60100 to the same SMMUv3. Coherency alone does not establish identity DMA. The component defaults to a 32-bit DMA mask. Require a bounded `map_phys` callback." The same branch's `package/yoga-wifi/YogaWifiPcie.inc` allocates through `pDmaAlloc` and caps the MSI target at `≤ 0xfffff000`; its network findings record "mask 31, MSI 98" (device level).
- Conclusion boundary: the mainline devicetree wording describes a devicetree boot path and cannot be used to infer that PCIe DMA is identity on a UEFI plus ACPI boot (this board's path). The two pieces of evidence coexist and constrain each other: no `iommus` in DT, an SMMUv3 with per-endpoint stream IDs in ACPI/IORT. This entry voids only the "no SMMU needed" half; it does not overturn the fact that mainline marks `pcie_smmu` as Gunyah-owned. Whether it is identity can only be settled by the P1 probe in `docs/NVME_PCIE_PLAN.md` §5.
- Retest conditions: rejudge after reading this board's ACPI IORT (G8) and running the P1 probe (G6); if the probe hits on a physical address, the B3 adopted item rises to single-device level.

## 14. "The baseline repository contains no PCIe implementation" is inaccurate, and "the baseline already supports the internal NVMe" does not hold (2026-12-24)

- Target and baseline: the PCIe and NVMe state of `ccmd16/UniXNU-yoga-slim7x`. The baseline was main at `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5`, whose `porting.toml` network area says `procedure = ["Bring up X1E PCIe + SMMU, …"]`, plus the README Stage 2 wording.
- Method and conditions: `git ls-remote origin` listed every ref (35); `git fetch --depth 1 --filter=blob:none origin '+refs/heads/*:refs/remotes/origin/*'` pulled all branch tips; each ref was scanned by file name (`nvme|pcie|pci`) and by keyword counts in `porting.toml`; hit files were copied to `evidence/baseline/branch-pcie/` with hashes recorded.
- Observation: main contains only three NVMe mentions, all meaning "do not modify the internal NVMe". **No branch** contains an NVMe block-device implementation (zero file-name hits). Branch `feat/yoga83ed-tlmm-dpu-smmu` does add `docs/yoga-wifi-pci.md`, `package/yoga-wifi/YogaWifiPci.{c,h}`, `package/yoga-wifi/YogaWifiPcie.inc` and `tests/yoga-wifi-pci.{c,py}`, i.e. a PCIe takeover implementation for `pcie4`, with device-level evidence in its network area (run #151 "mask 31, MSI 98"; runs 152-160 report scans with 20-25 BSS entries).
- Conclusion boundary: the baseline's PCIe work lives on an **unmerged branch** and targets WCN7850 on `pcie4`, not an internal-NVMe root volume. What is reusable is the takeover shape of the PCIe host layer, not a finished component; citations must name the branch and the full commit rather than describing main. The claim "Yoga already supports NVMe" is not supported by any of the collected evidence.
- Retest conditions: rejudge when that branch (or an equivalent implementation) lands on main, or when an NVMe block-device file name or catalog entry appears.

## 15. Two collection commands were wrong in themselves (2026-12-24 fourth pass, exposed by running them)

- Target and baseline: exporting ACPI firmware tables on Windows (G8/W1) and locating the NVMe endpoint identity (G7). The baseline was the two commands I wrote into `docs/TODO_EVIDENCE.md` in the previous pass.
- Method and conditions: the owner ran them in PowerShell on the target machine.
  - `Get-CimInstance Win32_ACPITable` -> `Get-CimInstance : Invalid class`, `HRESULT 0x80041010` (no such class in `root\cimv2`).
  - `Get-PnpDevice | Where-Object { $_.FriendlyName -like '*NVMe*' }` -> returned nothing, so the following `Get-PnpDeviceProperty -InstanceId` received null and failed parameter validation.
- Observation and attribution:
  - The class name `Win32_ACPITable` came from a second-hand blog post in search aggregations; I wrote it into the checklist without verifying its existence or namespace. The documented channel is kernel32 `EnumSystemFirmwareTables` plus `GetSystemFirmwareTable` with provider `'ACPI'`; for tables sharing a name (several SSDTs) it returns only the first, so capturing all of them needs a different channel.
  - `*NVMe*` does not match the controller: the common Windows name is `Standard NVM Express Controller`, with a space. The correct method is to look up `PNPDeviceID` from `Win32_DiskDrive` (`PCI\VEN_xxxx&DEV_yyyy&SUBSYS_…`) and then walk `DEVPKEY_Device_Parent`.
- Conclusion boundary: these are **method-level** errors and establish no hardware fact; neither failure says anything about "no IORT" or "no NVMe device". The corrected commands are written back into W1 and G7 of `docs/TODO_EVIDENCE.md`.
- Retest conditions: rerun with the corrected commands. If the kernel32 route returns `Access is denied` (missing `SeSystemEnvironmentPrivilege`), record the error code and ask for an elevated window. If the enumerated table list genuinely has no `IORT`, that is real firmware evidence and B3 must be re-judged under G8.
- 2026-12-25 addendum (a third method-level error of the same kind, found by self-review): the first `tools/dump_acpi_windows.ps1` built the provider four-character code little-endian (`'ACPI'` -> `0x49504341`), and `EnumSystemFirmwareTables` returned 0 with `GetLastError=1` (`ERROR_INVALID_FUNCTION`). The provider must be big-endian (`0x41435049`, same pattern as the common `'RSMB'` = `0x52534D42`); only **table IDs** use the documented little-endian "reverse the characters" form (`FACP` -> `0x50434146`), and that half was already right. The script is fixed (the provider now uses `Be()`) and prints `Elevated=`, separating err=1 (bad provider) from err=5 (not elevated). `err=1` alone does not prove this machine forbids firmware table access.

## 16. The G1 probe `startup.nsh` had a syntax error and produced zero logs (2026-12-25 fifth pass, exposed by the owner running it)

- Goal and baseline: G1 was to collect 11 read-only logs (full BlockIo handle set, driver list, devtree, memmap, etc.).
- Method and conditions: UEFI Shell 2.2-26H2 auto-runs `startup.nsh` from the stick root.
- Observation: `No matching 'then' for 'if' statement found. Line: 3` → `Script Error Status: Aborted (line number 3)`. Line 3 was my `if exist \g1\ else` — the UEFI Shell requires `then` to close an `if` condition (`if <cond> then`), and I wrote it from generic shell habit; the script aborted at line 3 before any redirect ran, so none of the 11 logs were written.
- Conclusion boundary: a pure script bug, firmware-independent; it is **not** a negative result for G1. Ironically the shell's own startup map banner put the answer to G1's main question on screen (NVMe BlockIo handles exist — see `evidence/g1/00_screen_transcription_2026-12-25.txt`), so G1 was not knocked back, only left to complete the full logs. Same lesson as the PowerShell here-string: **syntax for an external script language must be written to that language's spec before delivery, not by shell intuition**.
- Retest conditions: replaced with an unconditional `mkdir \g1` (an "already exists" complaint is non-fatal and the script continues) and added a plain `map` log. One rerun completes the 11 files.
- 2026-12-25 addendum (second run the same day exposed two more errors of the same family): v2 fixed `if/then` but still aborted — (a) `version` is an EFI Shell 1.x command; Shell 2.x uses `ver`, and I assumed "it's a shell command" without checking the 2.x built-in list; (b) after `mkdir g1` failed (the default current volume is not necessarily the fs on the stick — it can land on another mapped volume), redirecting into a missing directory aborts the script with `Invalid Parameter` — a failed redirect in the UEFI Shell is **fatal**, not a warning. v3 now: picks the volume explicitly by checking `FS0:..FS3:` for `startup.nsh`, uses `ver`, writes files only after confirming the directory exists, and otherwise prints a diagnostic and halts without writing to any volume. Combined lesson: **when scripting for an external shell, verify command names and failure semantics against that shell's spec**. Separately, the two banners show BLKx alias numbering is unstable across boots (HD4 was BLK7, then BLK6); the loader contract now matches by device path and GPT partition GUID.
- 2026-12-25 further addendum (a third run exposed three more dialect issues; this time the script ran to completion without aborting): (1) `set G1FS = FS0:` → `too many arguments` — edk2's Set.c rejects >= 3 raw parameters, so spaces around `=` are fatal (correct: `set NAME=VALUE`); (2) a bare `%G1FS%` line failed to switch drives — when the variable was never set, a line-leading `%VAR%` is *not* expanded and errors verbatim as "not recognized" (while the same name inside an echo argument *did* expand to empty — two behaviors in one script, a dialect trap); (3) a lone `-` token inside an echo string is parsed as a flag (`Unknown flag '-'`). Two semantics learned as well: `mkdir`-type errors are **non-fatal** (script continues), in contrast with fatal failed redirects; and `set: too many arguments` appearing exactly twice (init + one hit) proves exactly one of the four candidate volumes held `startup.nsh` — the volume-selection idea was right, only its syntax was wrong. v4 therefore **drops variables entirely**: per FS0..FS3 it runs `if exist FSx:\startup.nsh then mkdir FSx:\g1` plus all redirects with absolute paths, using `startup.nsh`'s presence as the write gate — it exists only on the boot stick, physically excluding any directory/file write to the internal disk.
- 2026-12-25 final note: the v4 pattern (no variables, per-volume absolute paths, `startup.nsh` existence as the write gate) **passed first try** — the six dialect bugs across three rounds are now zeroed out; this pattern is the standard way to write UEFI Shell probes in this project.
- 2026-12-26 addendum (the S2b E2 relay script v5 fell into the same class of trap again, exposed by the owner running it): I **compressed** the device-verified v4 pattern into single-line `if exist X then CMD` — this shell only accepts multi-line `if` blocks (`if <cond> then`, statements on their own lines, closed by `endif`); the single-line form errored `No matching 'endif' for 'if' … Line: 3` and the script aborted at line 3 — the app never ran. Also `@echo off` was taken literally (one extra `off` line on screen); the correct flag is `@echo -off` (as v4 already had). Both fixed in v6: multi-line `if` blocks + `@echo -off`, everything else unchanged. **Lesson upgraded: when reusing a device-verified script pattern, copy the pattern verbatim (line breaks and flag spellings included) — never "equivalent-compress" it.**

## 17. Host-side QEMU dry run blocked by a Homebrew formula API failure (2026-12-26, round 24)

- Goal and baseline: before the on-device R1-A/R1-B rounds, dry-run `S2bStage.efi` at runtime on the host using qemu-system-aarch64 + AAVF (edk2-aarch64-code.fd) + an emulated-NVMe fake disk. Preparation was already in place: an `S2B_TEST_ANY_NVME` compile-time macro in `identify.c` and a test module `S2bStageTest.efi`; the fake-disk script was planned.
- Method and conditions: `brew install qemu mtools` on this x86_64 macOS machine (Homebrew 6.0.22; `brew update` ran first).
- Observation: `Error: mtools: mtools: undefined method 'manifest_sha256' for an instance of BottleSpecification` (same shape for qemu); neither `qemu-system-aarch64` nor `mformat` exists — brew's own API is incompatible with the formula metadata and installation never reached the download step.
- Boundary: a purely local toolchain failure; nothing about S2b code or the firmware. **No host-side runtime dry run this round**: the device R1 round becomes the first runtime validation (G1 precedent: one real device round carries the most information). Code-side mitigations already done: the whole logic layer is unit-tested on the host (rbdesc/rbwin/adt/gpt/dbr/identify), both production and test modules compile clean under edk2, and the identify macro passes syntax checks with and without it.
- Retest condition: retry once brew is fixed (upgrade past the API break), or use another machine with qemu; not fixing it does not block the device rounds.
