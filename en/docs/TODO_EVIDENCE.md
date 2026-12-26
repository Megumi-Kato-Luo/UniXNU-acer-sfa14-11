# Pending Collection Checklist

Each entry gives the executor, required permission, the runnable command, and the fields to fill back. Commands are split between Windows PowerShell and on-device Linux.
This workspace does not run these commands. Results are filled into the matching block of `docs/HARDWARE_FACTS.md` and into `evidence/`.

## A. Windows side, administrator read-only

| # | Item | Command | Fields to fill |
| --- | --- | --- | --- |
| A1 | Secure Boot state | `Confirm-SecureBootUEFI` | **closed (2026-12-25)**: measured **False** in an administrator window, matching the prior "disabled" record; the unsigned Shell boots without touching firmware settings |
| A2 | ESP contents | `Get-ChildItem -Path '\\?\Volume{ESP_GUID}\EFI' -Recurse` (get the GUID first with `Get-Partition -DiskNumber 0`) | Boot entry list, whether a third-party loader exists |
| A3 | Full panel EDID | `Get-CimInstance -Namespace root\WMI -ClassName WmiMonitorDescriptorMethods`, or the raw EDID bytes from `WmiMonitorID` | Detailed timing, 120 Hz capability, backlight type |
| A4 | ACPI tables and DSDT | Rerouted to W1 (elevated Windows kernel32 direct fetch) | **closed (2026-12-25)**: all 15 tables plus DSDT obtained and parsed, see `docs/ACPI_TABLES.md` §1–6 |

## B. Windows side, executed with no result (negative results, see NEGATIVE_RESULTS.md)

| # | Item | Command | Result |
| --- | --- | --- | --- |
| B1 | HID parent bus | `Parent` field of `Get-CimInstance Win32_PnPEntity` | Empty for `ACPI\QTEC0001` and `ACPI\QTEC0002` |
| B2 | Device tree | `pnputil /enum-devicetree` | No output |

## C. On-device Linux or a bootable environment (**confirmed not possible**, 2026-12-24 third pass)

The owner confirmed: this machine has no usable Linux and no self-made bootable media will be produced. Every item in
this group is replaced by group W (Windows, administrator) and group D (XNU on device). The group is kept only in case
a bootable ARM64 Linux medium appears later. Note that WSL2 does not count: WSL2 runs inside a lightweight virtual
machine, so `/sys/firmware/acpi/tables` describes the VM's own ACPI, not the host firmware tables, and collecting
evidence through it would contaminate the record (not tested; this is a route judgement).

| # | Item | Command | Fields to fill |
| --- | --- | --- | --- |
| C1 | I2C bus assignment | `ls /sys/bus/i2c/devices/` and `i2cdetect -l`; then `i2cdetect -y <bus>` per bus | Actual bus number and 7-bit address of keyboard and touchpad |
| C2 | GPIO and interrupts | `cat /sys/kernel/debug/gpio`; `cat /proc/interrupts` | Reset pin, INT pin, GPIO controller number, interrupt number |
| C3 | Audio control bus | `ls /sys/bus/slimbus/devices/`; `ls /sys/bus/multi-devices-*` (SoundWire); `dmesg | grep -iE 'soundwire|slimbus|lpass|pinctrl'` | Actual bus type, LPASS clock state |
| C4 | GPU and SMMU | `ls /sys/class/devfreq/`; `dmesg | grep -iE 'adreno|gmu|smmu'` | `chip-id`, SMMU base, GPU and GMU interrupts |
| C5 | Network module | `lspci -nn` and `dmesg | grep -i wifi` | Actual PCI device ID, firmware file actually loaded |

## W. Windows with administrator rights (new this round, replaces the Linux route for group C and G8)

| # | Item | Command (administrator PowerShell, read-only) | Fields to fill | Status |
| --- | --- | --- | --- | --- |
| W1 | Export every ACPI firmware table (IORT, DSDT, MADT, SRAT) | **Do not use `Get-CimInstance Win32_ACPITable` — this machine has no such class, see negative result entry 15.** Use kernel32: `EnumSystemFirmwareTables('ACPI')` to list names, then `GetSystemFirmwareTable('ACPI', <id>)` per table, through PowerShell `Add-Type` P/Invoke (elevated). Ready-made script: `tools/dump_acpi_windows.ps1`. Known limit: for tables sharing one name (several SSDTs) only the first is returned | `evidence/acpi/` (new directory, hashes recorded in `evidence/provenance.csv`); closes A4 and G8 together | **closed (2026-12-25)**: 14 tables exported, archived and hashed; MSDM is a credential, its copy deleted. The first run's `ENUM_FAILED err=1` was the provider byte-order bug (fixed). Decoding in `docs/ACPI_TABLES.md`. **Addendum (settled the same day)**: the enumeration listed 15 signatures and DSDT was not among them (consistent with the inference that the XSDT omits DSDT, which FACP references). After the script began fetching DSDT unconditionally, the rerun wrote `DSDT.bin` (226,864 B, header closed, checksum zero). An MSDM leftover in the rerun folder (old-script artifact) was deleted unread again. A4 is closed; see the F4 row |
| W2 | Parse IORT (SMMUv3 nodes, root complex, ID mappings, stream IDs) | On the Mac: `python3 tools/iort_dump.py evidence/acpi/IORT.bin`; the script only lists nodes and heuristic ID mappings, and every field is then verified against the ACPI specification by hand | block 2 and the `pcie` area of `porting.toml` | **partially closed (2026-12-25)**: manual-walk parsing done (the first tool misread the node header; rewrite pending); conclusions in `docs/ACPI_TABLES.md` |
| W3 | Secure Boot and ESP content (former A1, A2) | `Confirm-SecureBootUEFI`; then `Get-Partition -DiskNumber 0` and a read-only listing of `EFI` by volume GUID | block 8 | **half closed (2026-12-25)**: Secure Boot measured False; the ESP listing still awaits an elevated run |
| W4 | Panel EDID (former A3) | `Get-CimInstance -Namespace root\WMI -ClassName WmiMonitorDescriptorMethods`, or the raw EDID bytes from `WmiMonitorID` | block 3 | waiting for an elevated window |

## D. On-device XNU (from Stage 1, Mac-side artifacts validated on the target machine)

| # | Item | Observation point | Fields to fill |
| --- | --- | --- | --- |
| D1 | Display lit | First frame of `GopFramebuffer` and `CTL_FLUSH` frame rate | Whether lit, whether brightness control works |
| D2 | I2C-HID | XNU side I2C controller enumeration and HID descriptor address | Actual bus, `hid-descr-addr`, descriptor length |
| D3 | Storage root volume | Mount and write on the internal NVMe as the root volume | Root volume device and filesystem |
| D4 | GPU acceleration | `NativeMetal` PM4 path on `0x43050c01` | Whether lit, whether a GOP fallback is needed |
| D5 | Sleep | Whether core sleep can be registered | Whether registration is possible |

## E. Baseline comparison (source review, Mac side)

| # | Item | Source | Fields to fill | Status |
| --- | --- | --- | --- | --- |
| E1 | Baseline `dts/yoga_slim7x.dts` nodes `i2c0 keyboard@5`, `touchpad@2c`, `hid-descr-addr 0x20` | `ccmd16/UniXNU-yoga-slim7x` HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5` | Per-node difference table against this board | **Executed, premise overturned**: the baseline DTS has no I2C or HID nodes; the diff table is rewritten in `board/i2c-map.md`, `keyboard@5` has no source |
| E2 | Origin of the "acer DTS is a copy of T14s" judgement | mainline commit `7bde0047368525887368ddf112ab590d2da6ea45` (2026-12-04) | Source link and re-judgement | **Closed**: the file exists and the overlap is quantified at 89.7% (`docs/NEGATIVE_RESULTS.md` items 3 and 7) |
| E3 | GPU and SMMU fields against mainline `hamoa.dtsi` | `torvalds/linux` `204d9a62039b78714199e4e77b03d07618af1f3e` | Field status in `board.toml` | **Executed**: bases, sizes, SPI 300 and sids 0/1/5 match; `hfi-spi` and `gmu-spi` have no comparable value |

## F. Newly open after this round (no hardware needed, the Mac side can continue)

| # | Item | Method | Fields to fill | Status |
| --- | --- | --- | --- | --- |
| F1 | Time base: 19.2 MHz or 24 MHz | Check which path actually takes effect (`timebase-frequency` vs `timebase-hz`) on a pinned UniXNU and the baseline build report | `board.toml`, block 1 | **Closed**: two different paths. The DTS and the `tools/pack-stage1-esp.py` default are 19.2 MHz (hardware value); the baseline's 24 MHz with `timebase-user=1` is a measured performance choice on its own board (run `49096094217`, 143 s to 24.0 s). This board records 19.2 MHz and tests 24 MHz only as an A/B |
| F2 | Whether the SMP patch supports 12 cores in 3 clusters | Read the CPU topology part of `device:patches/xnu/hamoa-series` | `board.toml`, block 1 | **Closed**: `hamoa-oryon-smp.patch` changes `MAX_CPUS` 8/2 to 12/3, adds `HAS_CLUSTER 1` and `NO_CPU_OVRD 1`, maps CPU_ID from Aff1 and CLUSTER_ID from Aff2; `hamoa-12-cpu.patch` sizes ArmCpu to 12 slots with mask `0xff00ffffff` |
| F3 | Whether the `NativeMetal` hybrid page table and SMMU contract (16 KiB CPU pages plus 4 KiB SMMU pages) applies to the A7xx path | Read the three `native-metal` documents | `porting.toml` gpu area | **Partially closed**: 4 KiB CPU + 4 KiB GPU is the documented option mode and applies to this board; but the driver page targets Adreno 740 (SM8550, `0x43050a01`) while the repository README says 740/750, so the X1-85 chip constants (GMEM, UBWC, bank bit, swizzle, DPU version) must be re-derived |
| F4 | Mapping between the Windows `_UID` enumeration (no bus device 0) and `&i2c0` | DSDT `_STR` (`QUP_x_SE_y`) + MMIO + GSIV all interlock with mainline `x1e80100.dtsi` `v6.17` via GSIV = SPI + 32 | `board/i2c-map.md`, block 4 | **closed (2026-12-25, firmware-table level)**: `_UID` = global SE + 1 = mainline label + 1; TCPD/ECKB sit on I2C1 = `i2c0`, addresses 0x2C/0x3A cross-validate the DTS. Remaining sub-item: the GpioInt pin encoding (`0x0380`/`0x0180`) awaits the first device round |
| F5 | Kit and catalog choice, board archive naming | Read the component catalog and this board's build script naming convention | `board.toml`, `feeds.toml` | **Partially closed, with one blocker**: the storage capability has no PCIe NVMe implementation (`ShengUfs` serves the baseline's UFS; this board is M.2 NVMe), so the storage gate has no maintained driver path. Input uses `ShengHidInput` with `GeniI2c`, brightness uses `ShengBacklight` with `DisplayTimingProbe`, network uses `Ath12kWifi` and `QcaBluetooth`; `AdrenoMetal` is deprecated and this board writes `NativeMetal`. Archive naming and the kit still need confirming |

## G. Storage and PCIe collection (2026-12-24 third pass; the plan is in `docs/NVME_PCIE_PLAN.md`)

| # | Item | Owner and permission | Command / method | Fill back into | Status |
| --- | --- | --- | --- | --- | --- |
| G1 | Does the stock UEFI publish `EFI_BLOCK_IO` for the internal NVMe | Owner, removable UEFI Shell (read-only). **Materials ready**: `tools/g1_uefi/shellaa64.efi` (hash verified, archived) + the `startup.nsh` auto-probe; steps in `docs/G1_RUNBOOK.md`. Closes A1 (`Confirm-SecureBootUEFI`) on the way | 11 logs under `\g1\`: whether `NvmExpressDxe` is loaded, the full BlockIo handle set, devtree paths to interlock with G7 seg6/dev0fn0, `memmap` for staging planning | `docs/HARDWARE_FACTS.md` block 8; whether the S2b route exists (D4 fixed the loader stage) | **partially closed (2026-12-25 first run)**: a script bug (negative result 16) meant the 11 logs were never written, but the shell's own startup banner put the main answer on screen — **the firmware publishes `EFI_BLOCK_IO` for the internal NVMe** (`PcieRoot(0x6)/Pci(0x0,0x0)/Pci(0x0,0x0)/NVMe(0x1,<EUI64 redacted>)/HD1|HD3|HD4`, LBAs byte-exact against `evidence/partitions.csv`); transcription in `evidence/g1/00_screen_transcription_2026-12-25.txt`. **The second run (same day) completed the banner picture**: the whole-disk handle BLK2 exists, all six LBA fields are byte-exact, and BLKx alias numbering proved unstable across boots (the contract now matches by device path/GUID). The v2 script still failed (`version` should be `ver`; a failed redirect is fatal), the v2/v3 scripts kept surfacing dialect bugs (`ver`, fatal redirects, `set` spacing, bare `%VAR%`, the lone `-` echo flag; three addenda now in negative result 16); **v4** uses no variables, per-volume absolute paths, and gates every write on `startup.nsh`'s presence. A further run only owes: driver name, the HD2/BLK1/BLK4 identities, devtree, memmap | **fully closed (2026-12-25 fourth run, v4 succeeded first try)**: `NvmExpressDxe`, the whole-disk handle (BlockIo2/DiskIO2/DiskInfo, model string = KINGSTON OM8PGP41024Q-A0), the HD2/ESP handle, devtree and memmap (30 GiB contiguous block) all captured; the firmware Wi-Fi stack and the VenHw family are secondary observations. Redacted digest in `evidence/g1/01_run4_findings.txt`, originals in `evidence/g1/run4/` |
| G2 | Which DWC3 instance the external boot port is on | Owner hot-plug on device, or a bootable Linux | hot-plug and watch `dmesg`; Linux `ls /sys/bus/platform/devices/` | `board.toml` (stream ID `0x1420`/`0x1460`/`0x14a0`) | open |
| G3 | Does the UniXNU framework GIC implement ITS | Mac-side source review | read platform/intc in upstream `UniXNU/UniXNU` | `porting.toml` pcie area | **downgraded to optional**: the baseline uses the DWC controller's own iMSI plus doorbell SPI, without ITS |
| G4 | Actual link speed and width of the internal NVMe | Bootable Linux or the first device round | `lspci -vvv` LnkSta; or a read-only DBI readback | block 2 | open |
| G5 | NVMe identify parameters | First device round | `CAP`, Identify Controller/Namespace | `porting.toml` storage area | open |
| G6 | Whether PCIe DMA is already identity-mapped by the firmware | First device round (read-only) | the P1 probe in `docs/NVME_PCIE_PLAN.md` §5 | evidence level of the B3 adopted item | open (blocks the storage route) |
| G7 | PCI identity and ACPI path of this board's NVMe endpoint | Owner, read-only Windows | **Do not filter with `FriendlyName -like '*NVMe*'`** (the controller is usually named `Standard NVM Express Controller`, with a space, so the filter returns null). Correct method: take `PNPDeviceID` (form `PCI\VEN_xxxx&DEV_yyyy&SUBSYS_…`) from `Get-CimInstance Win32_DiskDrive` for the row whose `Model` contains `KINGSTON`, then walk up with `Get-PnpDeviceProperty -InstanceId <id> -KeyName DEVPKEY_Device_Parent` to the root port, and record `DEVPKEY_Device_Address` and `DEVPKEY_Device_PhysicalDeviceLocation` | block 2; DTS segment/bus/dev/fn and RID | **collected, partially closed (2026-12-24)**: `2646:501b` (dev0 fn0) → root port `17cb:0111` → `ACPI\PNP0A08\6` (instance 6, matching `pcie6a`'s domain 6). `PhysicalDeviceLocation` returned Empty and the bus number was not shown; see `evidence/pci_topology.csv` |
| G8 | SMMUv3 node and storage stream ID in this board's ACPI IORT | ~~Linux `acpidump`~~ (confirmed not possible), ~~`Get-CimInstance Win32_ACPITable`~~ (no such class on this machine) → use **W1 + W2**: run `tools/dump_acpi_windows.ps1` in elevated PowerShell (kernel32 `EnumSystemFirmwareTables` / `GetSystemFirmwareTable`) to export `IORT.bin`, then `python3 tools/iort_dump.py` on the Mac | block 2; `porting.toml` pcie area | **closed (2026-12-25)**: 14 tables exported and parsed. SID=(segment<<16)|RID, storage SID=`0x60100`, `pcie_smmu=0x15400000` exposed as a named component (OS-owned in the ACPI view). See `docs/ACPI_TABLES.md`; the behaviour closure still needs the P1 probe |
| G9 | Whether this board's UEFI already trained `pcie6a` and set a config-type ATU region | First device round (read-only readback) | record every step of the B5 validation sequence; refuse on failure and write nothing | whether B5 takes the takeover or the full power-on path | open |
