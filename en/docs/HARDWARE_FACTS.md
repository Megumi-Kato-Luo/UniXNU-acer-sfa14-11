# Hardware Facts (By Functional Block)

Collected 2026-12-23 (single-round Windows-side observation) and re-checked 2026-12-24 (Mac-side source review). Windows-side observation is not an XNU on-device pass; source review is not an on-device pass.
Baseline reference: `ccmd16/UniXNU-yoga-slim7x` main HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5` (2026-12-18), used for structure comparison only, not as a source of facts for this board.
External citations use `org/repo` plus the full SHA and repository-relative path; snapshots and hashes are in `evidence/provenance.csv`.

## 1. SoC and CPU

| Item | Fact | Evidence type | Source |
| --- | --- | --- | --- |
| SoC | Snapdragon X Elite X1E-78-100, Windows device name `Snapdragon(R) X Elite - X1E78100 - Qualcomm(R) Oryon(TM) CPU` | Single-round on-device (Windows side) | `evidence/devices.csv` |
| Memory | 31.3 GiB available (32 GB nominal) | Single-round on-device (Windows side) | `evidence/devices.csv` |
| Baseline fit | Baseline board uses `soc_source = "sm8750"`, `chip-id = 0x43050c01` | Source review | `ccmd16/UniXNU-yoga-slim7x` board.toml (HEAD above) |
| GPU field check | `gpu-base 0x03d00000` / `size 0x40000`, `gmu-base 0x03d6a000`, `smmu-base 0x03da0000`, `gpucc-base 0x03d90000` match `gpu@3d00000`, `gmu@3d6a000`, `adreno_smmu@3da0000` and `gpucc@3d90000` in mainline `hamoa.dtsi`; `gpu-spi = 300` matches `interrupts = <GIC_SPI 300 ...>`; the three `sid` values (0, 1, 5) match `iommus` `<&adreno_smmu 0 0x0>`, `<&adreno_smmu 1 0x0>` and the GMU `<&adreno_smmu 5 0x0>` | Source review (mainline, not this board on-device) | `torvalds/linux` `204d9a62039b78714199e4e77b03d07618af1f3e`, `arch/arm64/boot/dts/qcom/hamoa.dtsi` (snapshot `evidence/upstream/hamoa.dtsi`) |
| `hfi-spi` and `gmu-spi` | Baseline values 304 and 305. Mainline `hamoa.dtsi` gives only `interrupt-names = "hfi", "gmu"` for the GMU node, with no comparable SPI numbers | Design inference, unverified | `ccmd16/UniXNU-yoga-slim7x` board.toml; `evidence/upstream/hamoa.dtsi` |
| Time base | Mainline bindings and the baseline README state a 19.2 MHz ARM generic timer (baseline DTS `timebase-frequency = <19200000>`), while the baseline `board.toml` `kernel_args` passes `timebase-hz=24000000` | Source review (the two disagree, needs a decision) | `ccmd16/UniXNU-yoga-slim7x` `dts/yoga_slim7x.dts` and `board.toml` |
| CPU topology | Baseline DTS is 12 cores in 3 clusters (`reg` prefixes `0x0`, `0x10000`, `0x20000`). The baseline patch `patches/xnu/hamoa-oryon-smp.patch` changes `MAX_CPUS` 8/2 to 12/3, adds `HAS_CLUSTER 1` and `NO_CPU_OVRD 1`, and maps CPU_ID from Aff1 and CLUSTER_ID from Aff2; `patches/armcpu/hamoa-12-cpu.patch` sizes ArmCpu to 12 slots and keeps the full MPIDR affinity mask `0xff00ffffff`. The reused sm8750 feed is 8 cores in 2 clusters, but this board goes through the hamoa patch, so F2 is closed | Source review (full patch read) | `ccmd16/UniXNU-yoga-slim7x` `patches/xnu/hamoa-oryon-smp.patch`, `patches/armcpu/hamoa-12-cpu.patch` (snapshot `evidence/baseline/repo/`) |
| CPU topology and GIC (firmware-table corroboration, 2026-12-25) | MADT: 12 × GICC (cpuif 0..11), GICD `0x17000000` (version 4), **one ITS @ `0x17040000`**, no GICR node (the redistributor range must come from the board DTS); PPTT: 3 cluster nodes plus 12 processor nodes | Firmware-table parse | `evidence/acpi/APIC.bin`, `evidence/acpi/PPTT.bin`, `docs/ACPI_TABLES.md` sections 3-4 |
| Time base (F1 closed) | Mainline and the baseline README state 19.2 MHz (baseline DTS `timebase-frequency = <19200000>`, `tools/pack-stage1-esp.py` default `timebase-hz=19200000`). The baseline separately added `timebase-hz=24000000` with `timebase-user=1`, which is a measured performance choice on its own board (run `49096094217`: launchd to WindowServer 143 s down to 24.0 s), not a hardware value. Two different paths, not a contradiction. This board records 19.2 MHz and enables 24 MHz only in a controlled A/B retest | Source review (with baseline device evidence) | `ccmd16/UniXNU-yoga-slim7x` `tools/pack-stage1-esp.py`, `porting.toml` |
| GPU page table modes (F3) | `NativeMetal` documents two modes: 16 KiB CPU + 4 KiB GPU hybrid (sheng default) and a 4 KiB CPU + 4 KiB GPU option. This board builds 4 KiB, so the option mode applies and no 16 KiB expansion is involved | Source review | `https://unixnu.com/drivers/native-metal` |
| GPU scope (F3) | The `NativeMetal` driver page lists the target GPU as Adreno 740 (`chip_id 0x43050a01`, SM8550), while the repository README says 740/750. This board is X1-85 (`0x43050c01`); the baseline targets the A7xx as `Adreno740` and embeds gen70500 GMU and SQE firmware bytes. The chip constants in the LLM-Docs hardware contract (GMEM 3 MiB at `0x1000000`, `ubwc_version 4`, `highest_bank_bit 16`, `ubwc_swizzle 6`, `macrotile_mode 1`, linear alignment 256 B / 512 B, DPU 9.0) are SM8550 measurements and must be re-derived for X1-85 | Source review, not on-device | `https://unixnu.com/drivers/native-metal`; `native-metal/README.md`; baseline `porting.toml` |
| Storage implementation gap (F5) | The storage and root capability in the catalog lists `ShengUfs`, `RamBlock`, `VirtioMmioBlock` and `VerifiedRoot`, with **no PCIe NVMe implementation**. `ShengUfs` serves the baseline board's UFS; this board is M.2 PCIe NVMe, so the internal-NVMe root gate has no maintained driver path | Source review (catalog search returned nothing) | `https://unixnu.com/porting/drivers` |
| Input and brightness implementations (F5) | Input is served by `ShengHidInput` with `GeniI2c`; brightness by `GeniI2c` with `ShengBacklight` (DSE or ADM) and `DisplayTimingProbe`. The baseline records external USB HID working through prelinked `AppleUSBXHCI` and `IOUSBHostHIDDevice` once `QcomDwc3` is active (Stage 2), with I2C-HID in Stage 4 | Source review | `https://unixnu.com/porting/drivers`; baseline `porting.toml` input area |

Pending per node: the actual SPI numbers for `hfi-spi` and `gmu-spi`, and whether this board uses the same `gpu`, `gmu` and `smmu` windows as `hamoa.dtsi`. Currently source review (matches mainline) plus no on-device run.

## 2. Storage and partitions

| Item | Fact | Evidence type | Source |
| --- | --- | --- | --- |
| Disk | Kingston OM8PGP41024Q-A0, 1024209543168 bytes, 4 partitions | Single-round on-device (Windows side) | `evidence/partitions.csv` |
| Partition 1 | Recovery, 1073741824 bytes, offset 1048576, hidden | Single-round on-device (Windows side) | `evidence/partitions.csv` |
| Partition 2 | System (ESP), 272629760 bytes, hidden | Single-round on-device (Windows side) | `evidence/partitions.csv` |
| Partition 3 | Basic, 808113405952 bytes | Single-round on-device (Windows side) | `evidence/partitions.csv` |
| Partition 4 | Basic, 214747316224 bytes, data volume | Single-round on-device (Windows side) | `evidence/partitions.csv` |
| NVMe controller assignment | The mainline acer file places NVMe on `&pcie6a` with `vddpe-3v3-supply = <&vreg_nvme>`; `pcie6a_port0` reset GPIO 152 and wake GPIO 154; `nvme_reg_en` uses gpio18 | Source review (community derivative file, not on-device) | `torvalds/linux` `7bde0047368525887368ddf112ab590d2da6ea45`, `arch/arm64/boot/dts/qcom/x1e78100-acer-sfa14-11.dts` (snapshot `evidence/upstream/x1e78100-acer-sfa14-11.dts`) |
| `pcie6a` host windows | `reg`: PARF `0x01bf8000`+`0x3000`, DBI `0x70000000`+`0xf20`, ELBI `0x70000f40`+`0xa8`, ATU `0x70001000`+`0x1000`, CONFIG `0x70100000`+`0x100000`, MHI `0x01bfb000`+`0x1000`; `ranges`: IO `0x70200000`+`0x100000`, MEM32 `0x70300000`+`0x3d00000`; `linux,pci-domain 6`, `num-lanes 4`, `status = "disabled"` | Source review (mainline, not this board on-device) | `torvalds/linux` `204d9a62039b78714199e4e77b03d07618af1f3e`, `arch/arm64/boot/dts/qcom/hamoa.dtsi` from line 3430 (snapshot `evidence/upstream/hamoa.dtsi`) |
| PCIe clocks and power | Seven GCC clocks (`aux`/`cfg`/`bus_master`/`bus_slave`/`slave_q2a`/`noc_aggr`/`cnoc_sf_axi`, `assigned-clock-rates = <19200000>`); resets `GCC_PCIE_6A_BCR` and `GCC_PCIE_6A_LINK_DOWN_BCR`; power domain `GCC_PCIE_6A_GDSC`; PHY `phy@1bfc000` (`qcom,x1e80100-qmp-gen4x4-pcie-phy`, needs `GCC_PCIE_6_PHY_GDSC`, RCHNG 100 MHz, `qcom,4ln-config-sel = <&tcsr 0x1a000 0>`, supplies `vreg_l1d_0p8`/`vreg_l2j_1p2`) | Source review | same file, `pcie6a` and `pcie6a_phy` nodes |
| PCIe DMA and SMMU (conflicting evidence) | Mainline DT: `pcie6a` has no `iommus` and has `dma-coherent`; `pcie_smmu: iommu@15400000` is `status = "reserved" /* Controlled by Gunyah */` and unreferenced. Baseline IORT: Wi-Fi SID `0x40100` and storage SID `0x60100` on the same SMMUv3, "Coherency alone does not establish identity DMA", default 32-bit DMA mask. This board boots UEFI plus ACPI, so it is planned against the latter | Source review (two conflicting sources, see negative result entry 13) | `evidence/upstream/hamoa.dtsi`; `ccmd16/UniXNU-yoga-slim7x` branch `feat/yoga83ed-tlmm-dpu-smmu` `30d22317dbf32214f923440cdd8494c687544c38`, `docs/yoga-wifi-pci.md` (snapshot `evidence/baseline/branch-pcie/`) |
| This board's IORT (measured, 2026-12-25) | 29 nodes: 8 PCI RCs (segments 0..7), each mapping the full RID space (`0xffff`) to the named component with token `0x15400000` (= `pcie_smmu`) with output base `segment<<16`, hence **SID=(segment<<16)|RID and the NVMe (seg6, dev0 fn0, bus inferred 1) SID is `0x60100`**, matching the baseline study; two legacy SMMU nodes (base `0x15000000`/span `0x100000`/model 3; base `0x3da0000`) and 14 ITS groups. Mapping records use a 16-byte vendor encoding, not the spec's 20-byte order; semantics inferred from cross-node consistency | Firmware-table parse (single export round, offline decode) | `evidence/acpi/IORT.bin`, `docs/ACPI_TABLES.md` section 1 |
| This board's MCFG (measured, 2026-12-25) | 8 ECAM segments; segment 6 = `0x70000000` bus0-1, so the NVMe (bus1 dev0 fn0) config space sits at **`0x70100000`**; segment 4 = `0x7c000000` (Wi-Fi) | Firmware-table parse | `evidence/acpi/MCFG.bin`, `docs/ACPI_TABLES.md` section 2 |
| PCIe interrupts (this board's `pcie6a`) | `msi-map = <0x0 &gic_its 0xe0000 0x10000>` with the ITS at `0x17040000`; controller doorbell SPI 773/774/837–842 and global SPI 672; legacy `interrupt-map` INTA-D = SPI 843/844/845/772. The baseline actually delivers through the DWC iMSI (DBI `0x820`/`0x824`/`0x828`/`0x82c`/`0x830`), without ITS, and received MSI on its own board (run #151 "mask 31, MSI 98") | Source review | same as above |
| Contrast: other DMA users | `ufs` on `apps_smmu` sid `0x1a0`; the three USB DWC3 controllers on `apps_smmu` sid `0x1420` (`usb_1_ss0`), `0x1460` (`usb_1_ss1`), `0x14a0` (`usb_1_ss2`), all `dma-coherent`. The baseline USB nub carries "APPS SMMU base, SID 0x1420, IOVA and arena size" | Source review | `evidence/upstream/hamoa.dtsi`; baseline branch `porting.toml` |
| Internal NVMe support state | Neither main nor any of the 35 refs of the baseline contains an NVMe block-device implementation; the three NVMe mentions in main all mean "do not modify the internal NVMe". The baseline's PCIe code is on an unmerged branch and targets WCN7850 on `pcie4` | Source review (see negative result entry 14) | `ccmd16/UniXNU-yoga-slim7x` main `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5` and branch `feat/yoga83ed-tlmm-dpu-smmu` |
| NVMe endpoint identity (G7, measured here) | Controller `PCI\VEN_2646&DEV_501B&SUBSYS_501B2646&REV_00` ("Standard NVM Express Controller"; 0x2646 is Kingston Technology, external Linux probes of the same model also report `2646:501b`); instance tail `0&0000` (device 0 function 0) | Single device round (Windows-side observation, 2026-12-24) | `evidence/pci_topology.csv` (derived from `evidence/raw/G7.rtf`, serials redacted) |
| PCIe topology on this board (G7) | Exactly two root ports (both `PCI\VEN_17CB&DEV_0111`): one hosts the NVMe, the other hosts Wi-Fi `PCI\VEN_17CB&DEV_1107`. The NVMe chain reaches `ACPI\PNP0A08\6` — root complex instance 6, matching mainline's `linux,pci-domain = <6>` (`pcie6a`); supporting signal, not an IORT fact. `DEVPKEY_Device_PhysicalDeviceLocation` returned Empty; Windows does not show the bus number (inferred 1) | Single device round (Windows-side observation, 2026-12-24) | same as above |

The plan and gate breakdown are in `docs/NVME_PCIE_PLAN.md` (`en/docs/NVME_PCIE_PLAN.md`).

Missing: partition contents. ESP read denied (administrator required). Partitions 3 and 4 are kept during Stage 1-2. Using the internal NVMe as the root volume needs on-device confirmation of PCIe enumeration and reset timing.

## 3. Display

| Item | Fact | Evidence type | Source |
| --- | --- | --- | --- |
| Panel | Vendor BOE, model 0A92, ACPI instance path `DISPLAY\BOE0A92` | Single-round on-device (Windows side) | WMI `WmiMonitorID` |
| Physical size | 30 cm x 19 cm | Single-round on-device (Windows side) | WMI `WmiMonitorBasicDisplayParams` |
| Resolution and refresh | 2560x1600 @ 120 Hz | Prior record, not verified this round | Historical project record, pending verification on current version |
| Display link | The mainline acer file uses `&mdss_dp3` with `edp-panel` (no model), `backlight` as `pwm-backlight` with `pwms = <&pm8550_pwm 3 500000>`, `enable-gpios = <&pmc8380_3_gpios 4>`, backlight supply `VBL9` at 3.6 V (`pmc8380_3_gpios 10`), panel supply `vreg_edp_3p3` | Source review (community derivative file, not on-device) | `torvalds/linux` `7bde0047368525887368ddf112ab590d2da6ea45` |
| Difference from the T14s | The T14s backlight uses `&pmk8550_pwm` channel 0, the acer file uses `&pm8550_pwm` channel 3. This is one of the acer-specific differences and one landing point of "copied then modified" | Source review | line-by-line comparison of `evidence/upstream/x1e78100-lenovo-thinkpad-t14s.dtsi` and the acer file |

Pending per node: DPU layers, panel init sequence, the actual PWM controller and channel, 120 Hz cadence, full EDID. Design inference, unverified.

## 4. Input (I2C-HID)

| Item | Fact | Evidence type | Source |
| --- | --- | --- | --- |
| Keyboard | ACPI node `QTEC0001`, _UID 3, COL01 is HID Keyboard Device | Single-round on-device (Windows side) | `evidence/i2c_hid.csv` |
| Touchpad | ACPI node `QTEC0002`, _UID 3, COL01 HID mouse, COL02 touchpad | Single-round on-device (Windows side) | `evidence/i2c_hid.csv` |
| I2C bus nodes | `ACPI\QCOM0C10` enumerated with _UID 1, 2, 4, 5, 6, 8, 9, seven entries | Single-round on-device (Windows side) | `evidence/i2c_hid.csv` |
| Register parameters | Same for both nodes: `CommandRegister = 34`, `DeviceResetNotificationEnabled = 1`, `EnhancedPowerManagementEnabled = 1`, `FirmwareIdentified = 1`, `LegacyTouchScaling = 0` | Single-round on-device (Windows side) | Registry `Device Parameters` |
| Vendor device IDs | Keyboard `048D:8987`, touchpad `36B6:C001` | Prior record, not verified this round | Historical record; the Windows side only shows ACPI `_HID` as `QTEC`, not the I2C address or vendor ID |
| Bus and addresses (reference values) | Mainline acer file: `&i2c0`, `clock-frequency = <400000>`, `touchpad@2c` (`hid-descr-addr = <0x20>`, `interrupts-extended = <&tlmm 3>`), `keyboard@3a` (`hid-descr-addr = <0x01>`, `interrupts-extended = <&tlmm 67>`) | Source review (inherited from the T14s DTSI, not on-device) | `torvalds/linux` `7bde0047368525887368ddf112ab590d2da6ea45` |
| Origin of the reference values | The T14s DTSI lists several candidate models in the same block (`ELAN06E2/E3`, `SYNA8022/8024`, `ELAN06F1/SYNA06F2`); the acer file keeps `@2c` and `@3a` and drops the model comments | Source review | `evidence/upstream/x1e78100-lenovo-thinkpad-t14s.dtsi`, lines 981-1035 block |
| Pinctrl groups | `tpad_default` = gpio3, `kybd_default` = gpio67, matching the two interrupt lines above | Source review (not on-device) | Same acer file, pinctrl block |
| DSDT emission (2026-12-25, firmware-table parse) | `TCPD`=`QTEC0002`+`_CID PNP0C50` (HID-over-I2C) @**I2C1** addr **0x2C**; `ECKB`=`QTEC0001`+PNP0C50 @**I2C1** addr **0x3A**; both 400 kHz, `GpioInt Edge/ActiveLow/ExclusiveAndWake/PullUp`→`GIO0` (pins `0x0380`/`0x0180`, encoding undecided). Controller `_STR` gives the QUP position: `I2C1..I2C9`=`QUP_0_SE_0..7`/`QUP_1_SE_0`, **`_UID`=global SE+1=mainline `i2c` label+1** (GSIV=SPI+32 fully aligned, mainline `x1e80100.dtsi` `v6.17`=`6063257da111c7639d020c5f15bfb37fb839d8b6`) | Firmware-table parse | `evidence/acpi/DSDT.bin`, `evidence/dsdt/dsdt.dsl`, `board/i2c-map.md` |

Missing (narrowed): the two HID devices' bus assignment is now closed by the DSDT (I2C1 = mainline `i2c0`); what remains is **on-device behavioural** confirmation (XNU enumeration and interrupt counts) and the `GpioInt` pin encoding. Windows cannot show the parent bus (`Win32_PnPEntity.Parent` empty, `pnputil /enum-devicetree` produced no output) — superseded by the DSDT static structure. The historical "both on `i2c-1`" and `keyboard@5` stay invalid (negative result entry 9).

## 5. Network

| Item | Fact | Evidence type | Source |
| --- | --- | --- | --- |
| Wi-Fi | Qualcomm FastConnect 7800 Wi-Fi 7 HBS (WCN7850) | Single-round on-device (Windows side) | `evidence/devices.csv` |
| Bluetooth | FastConnect 7800 Dual Bluetooth over UART (`Bluetooth UART Transport Driver`) | Single-round on-device (Windows side) | `evidence/devices.csv` |
| Firmware | `wlanfw20.mbn` (hmt package, 6053952 bytes) plus `wlanfw.mbn` and `wlanfw20.mbn` (hsp package, 4851488 and 4882432 bytes); both driver packages present | Single-round on-device (Windows side) | `docs/FIRMWARE_MANIFEST.md` |
| PCI device ID | The mainline acer file attaches the module to `wifi@0` under `&pcie4_port0` with `compatible = "pci17cb,1107"`, matching `17cb:1107` in the baseline README | Source review | `torvalds/linux` `7bde0047368525887368ddf112ab590d2da6ea45`; `ccmd16/UniXNU-yoga-slim7x` README |
| Windows measurement (G7 round) | Wi-Fi endpoint `PCI\VEN_17CB&DEV_1107`: device ID `17cb:1107` matches the baseline README (half of C5 closed); it hangs under the second `17cb:0111` root port | Single device round (Windows-side observation, 2026-12-24) | `evidence/pci_topology.csv` |
| Firmware WLAN stack (G1 round-4 side finding) | `QCA UEFI WLAN Controller` (UEFI device handle 0x162, X-flagged in the driver list) plus device paths `PcieRoot(0x4)/Pci(0x0,0x0)/Pci(0x0,0x0)/MAC(00-D6-CB-XX-XX-XX)/Wi-Fi()/IPv4()/IPv6()` and `VenHw(9FB1A1F3-…)` — **the firmware carries a Wi-Fi SNP/network stack**, interlocking with MCFG seg4 and Wi-Fi SID `0x40100`. Unused by the current route; recorded as a debugging-time candidate capability (the theoretical prerequisite for shell `tftp`/`http` tools); the burned-in MAC's last three octets are redacted | Single device round (UEFI Shell) | `evidence/g1/01_run4_findings.txt` §3 |
| Module supplies and GPIO | `wcn7850-pmu` (`vreg_wcn_0p95`, `vreg_wcn_1p9`, `vreg_wcn_3p3`), `wlan-enable-gpios` = gpio117, `bt-enable-gpios` = gpio116; `pcie4_port0` reset GPIO 146 and wake GPIO 148 | Source review (not on-device) | Same acer file |

Missing: which firmware the device actually loads, hmt or hsp, and the XNU WCN7850 driver dependency on PCIe interrupt and power domain. Design inference, unverified.

## 6. Audio

| Item | Fact | Evidence type | Source |
| --- | --- | --- | --- |
| Windows control path | Aqstic ACX through ADSP; `Qualcomm(R) Slimbus Device` (`ADSP\VEN_QCOM&DEV_0C0F`) present, no SoundWire device node seen | Single-round on-device (Windows side) | `evidence/devices.csv` |
| ADSP | `Audio DSP Subsystem Device` (`ACPI\QCOM0C1B\2`) and `Aqstic Audio DSP and Calibration Manager` (SUBSYS_180B1025) present | Single-round on-device (Windows side) | `evidence/devices.csv` |
| Prior blocking record | SoundWire blocked by LPASS pinctrl clock failure | Prior record, not verified this round | Historical project record, pending verification on current version |
| Source side description | The mainline acer file is written for SoundWire: `wcd9385-codec` (reset gpio191) through `&swr1` and `&swr2` to `lpass_rxmacro` and `lpass_txmacro`; speakers through `&swr0` and `&swr3` to `lpass_wsamacro` and `lpass_wsa2macro`; card `model = "X1E78100-ACER-Swift-Go-SFA14-11"`; DMIC on `MIC BIAS3` | Source review (community derivative file, not on-device) | `torvalds/linux` `7bde0047368525887368ddf112ab590d2da6ea45` |

Pending: whether the SFA14-11 audio control bus is Slimbus or SoundWire. The Windows side shows only Slimbus, which coexists with the prior SoundWire record; the relation is unresolved.

## 7. Power and sleep

| Item | Fact | Evidence type | Source |
| --- | --- | --- | --- |
| Battery and PMIC | PMIC Apps, PMIC, GLink and Battery Miniclass devices present on the Windows side | Single-round on-device (Windows side) | `evidence/devices.csv` |
| XNU sleep | Baseline uses `sleep-disabled = 1` (no core sleep registration on Yoga) | Source review | `ccmd16/UniXNU-yoga-slim7x` board.toml |
| Board inputs on the source side | Lid switch on gpio92 with `wakeup-source`; charge limit uses nvmem cells `charge_limit_en`, `charge_limit_end`, `charge_limit_delta` | Source review (not on-device) | `torvalds/linux` `7bde0047368525887368ddf112ab590d2da6ea45` |

Missing: whether SFA14-11 can register core sleep. Design inference, unverified.

## 8. Boot and firmware

| Item | Fact | Evidence type | Source |
| --- | --- | --- | --- |
| Firmware version | BIOS 1.00, identifier `QCOM   - 8380`, released 2024-06-07; self-reported under the UEFI Shell as **UEFI 2.90 (INSYDE Corp.)** — the Acer firmware house, nailed directly for the first time | Single-round on-device (Windows side + UEFI Shell ver) | `evidence/devices.csv`, `evidence/g1/run4/00_ver.txt` |
| Secure Boot | **measured False (2026-12-25, administrator `Confirm-SecureBootUEFI`)**, matching the prior "disabled" record; an unsigned UEFI Shell boots directly | Single device round (Windows side) | Closes A1; verified on the G1 first run |
| Stock UEFI storage stack (G1 fully closed, fourth run 2026-12-25) | Driver `NvmExpressDxe` ("NVM Express Driver"); whole-disk handle protocol set **BlockIo2/BlockIO/DiskIO2/DiskIO/DiskInfo/StorageSecurityCommand** (the erase-class protocol is red-lined), DiskInfo string `"<serial redacted>-KINGSTON OM8PGP41024Q-A0"` = firmware-level confirmation of the recorded model. Path `PcieRoot(0x6)/Pci(0x0,0x0)/Pci(0x0,0x0)/NVMe(0x1,<EUI64 redacted>)/HD1..HD4`, quadruple interlock (PNP0A08\6/MCFG seg6/DSDT PCI6); NSID = 1; six LBA fields byte-exact against `evidence/partitions.csv`; **SimpleFileSystem only on HD2/ESP (FS4)** — APFS/NTFS content must go through raw BlockIo. Text-version GPT partition GUIDs: HD1 `8E0F70BA-…-6376ACC7EC64`, HD2 `874BF997-…`, HD3 `083781B3-…`, HD4 `C73B8CBB-…` (correcting OCR in the first two rounds). BLKx aliases are unstable across boots; match by path/GUID only. A `VenHw(7CCE9C94-…)` family (~77 LBA-scale virtual block partitions, identity unresolved) is excluded by the matching rules. | Single device round ×4 (UEFI Shell) | `evidence/g1/01_run4_findings.txt`, `evidence/g1/run4/` (originals carry sensitive identifiers) |
| Memory layout (S2b input, 2026-12-25 memmap) | Available 31.02 GiB; largest contiguous block `0x880000000-0xfffffffff` = **30 GiB** (high-address range); largest below 4 GiB is ~445 MiB (`0xa8000000-0xc3d3bfff`). Design inference: allocate staging buffers from low blocks first, then relax (the firmware driver's behavior for high-address DMA is untested) | Single device round (UEFI Shell memmap) | same, `11_memmap.txt` |
| Firmware binaries | 18 `.mbn` files in `DriverStore/FileRepository`, extractable without flashing | Single-round on-device (Windows side) | `docs/FIRMWARE_MANIFEST.md` |
| Baseline workflow | The external USB ESP is built by `.github/workflows/stage1-kernel.yml`; `scripts/package.sh` runs `unixnu release` and produces an Android boot image, not the Yoga USB ESP | Source review | `ccmd16/UniXNU-yoga-slim7x` porting.toml findings |
| ACPI firmware-side facts (2026-12-25) | SPCR/DBG2 carry console descriptors (first device `\_SB.UARD`, 7 debug devices); GTDT has four timer frames (GSIV 26/27/29/30) and an unset generic watchdog; TPM2 present; SDEV describes `\_SB.SISP`/`QCOM0CCC` (memory `0xa0cca0` size `0x40`); MSDM is a credential table, its exported copy was deleted unread | Firmware-table parse | `evidence/acpi/`, `docs/ACPI_TABLES.md` section 4 |
| DSDT (2026-12-25, direct fetch) | The enumeration omits DSDT (consistent with the XSDT/FACP spec structure), but the direct `GetSystemFirmwareTable` fetch succeeded: rev 2, 226,864 B, OEM `QCOMM/SDM8380`, Creator `MSFT`. 237 blocks / 154 direct `_SB` children; `PCI0..7` = PNP0A08 `_UID 0..7` interlocking with G7/MCFG; `GPU0` = IORT's `\_SB.GPU0`; two UARTs `UARD`/`UR15`; `LID0` = PNP0C0D; `URS0-2`/`USB3-4` USB controllers (S2a-relevant); `UFS0` present although this board has no UFS disk | Firmware-table parse | `evidence/acpi/DSDT.bin`, `evidence/dsdt/dsdt.dsl`, `docs/ACPI_TABLES.md` §6 |

## 9. DTS source trust

| Item | Fact | Evidence type | Source |
| --- | --- | --- | --- |
| Mainline binding | `qcom.yaml` contains `acer,swift-go-sfa14-11 - medion,sprchrgd14s1 - tuxedo,elite14gen1 - const: qcom,x1e78100` (line 1296) | Source review | `torvalds/linux` `204d9a62039b78714199e4e77b03d07618af1f3e`, `Documentation/devicetree/bindings/arm/qcom.yaml` |
| Mainline board dts | `arch/arm64/boot/dts/qcom/x1e78100-acer-sfa14-11.dts` exists, 31902 bytes and 1566 lines, single-commit history `7bde0047368525887368ddf112ab590d2da6ea45` (2026-12-04); Makefile lines 544-545 build it. The previous "does not exist" judgement is void, see `docs/NEGATIVE_RESULTS.md` entry 3 | Source review (complete fetch, SHA-256 recorded) | `evidence/upstream/x1e78100-acer-sfa14-11.dts`, `evidence/upstream/Makefile` |
| Copy of T14s judgement | Quantitatively supported: 1405 of 1566 lines are identical to `x1e78100-lenovo-thinkpad-t14s.dtsi` (89.7%). Differences concentrate in backlight, SoundWire and WSA routing, WLAN supplies, PCIe GPIO and `chosen` | Source review | `docs/NEGATIVE_RESULTS.md` entry 7, line-by-line comparison of the two snapshots |
| Baseline DTS structure | The baseline `dts/yoga_slim7x.dts` is a standalone minimal tree (`cpus`, `psci`, `memory`, `soc` plus `intc`), includes no dtsi, and marks `intc` with `unixnu,adt-name`. This board DTS follows the same style and does not use Linux `&label` overrides | Source review | `evidence/baseline/yoga_slim7x.dts` |

Conclusion: derive the board DTS from the baseline `dts/yoga_slim7x.dts` structure as the skeleton, take node values from the mainline acer file as reference values with per-entry evidence levels, and do not treat that file as a source of facts.

## 10. Upstream source snapshots

The cited sources are kept as verifiable snapshots: `evidence/baseline/` (baseline files) and `evidence/upstream/` (mainline files), listed in `evidence/provenance.csv` with `org/repo`, repository-relative path, full SHA, byte count, SHA-256 and fetch date. External file citations must check HTTP status and byte count (see `docs/NEGATIVE_RESULTS.md` entry 8).
