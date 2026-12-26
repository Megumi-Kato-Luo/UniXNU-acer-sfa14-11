# Internal NVMe root and the X1E PCIe plan

This round (2026-12-24, second pass) breaks the "internal NVMe as the root volume" hard gate into an executable
decision tree and records the outcome of every branch. The branches came out of a grill-me style interview; the
instruction for this round was "reference Yoga for NVMe, keep moving", so every **adopted** item below is marked
`design inference` and stands until the owner vetoes it or the device disproves it. The facts underneath are
labelled with their own evidence level.

Evidence levels follow the five tiers in `README.md`: design inference / source review / build and unit test /
single device round / interleaved A-B or full regression.

---

## 1. The six branches and the adopted conclusions

| # | Branch | Adopted conclusion | Nature |
| --- | --- | --- | --- |
| B1 | Root route | Three steps: S2a external USB root → S2b firmware block I/O staging internal NVMe content into RAM (volatile root) → S2c in-kernel PCIe plus NVMe driver | **owner-confirmed** (2026-12-24 third pass: S2b stays a regular stage, not a fallback) |
| B2 | Who writes the PCIe host layer | Board repository first as a board-level implementation, then a shared component once it is proven (Draft PR) | design inference |
| B3 | DMA and SMMU | PCIe endpoint DMA goes through an SMMUv3 (baseline IORT study: Wi-Fi SID `0x40100`, **storage SID `0x60100`**); the first step is to decide whether the firmware already configured it as identity, and only then whether we program a context bank | fact (source review, two conflicting pieces of evidence) + design inference |
| B4 | Interrupt model | Order is polling only → the DWC controller's own iMSI plus controller doorbell SPI → ITS/MSI-X; the gate stage does not use ITS | fact (MSI already delivered on device in a baseline branch) + design inference |
| B5 | Clocks, resets, supplies, power-on order | **Take over**: "Firmware owns reset, rails and clocks" — validate read-only, then program ATU and the enable bits; mainline's seven GCC clocks, two BCRs, two GDSCs, the QMP PHY and gpio152/153/154/18 are only the fallback path | fact (baseline branch `YogaWifiPcie.inc` plus mainline DT) + design inference |
| B6 | Order against the network gate | Storage before network; the PCIe host layer is the shared prerequisite and only `pcie6a` is enabled first | design inference |

### B1 Root route

- **S2a external USB root**: this is exactly how the baseline reached launchd and the desktop
  (`ccmd16/UniXNU-yoga-slim7x` README: Stage 2 is "`QcomDwc3` external USB root first, followed by PCIe NVMe").
  That route is at single-device level on the baseline's own board. This board keeps it, but which DWC3 instance
  the external port sits on is unknown and needs a device observation (§4 G2).
  The DSDT (2026-12-25) supplies the firmware-side candidate set: `USB3` (`QCOM0D08`) and `USB4` (`QCOM0D09`) with their
  own GpioIo resources, plus three controller nodes `URS0/1/2` (`QCOM0C8B/0C8C/0D07`); G2's device observation can now
  map the external port onto one of these six (firmware-table-level candidates; G2 stays a device question).
- **S2b firmware block I/O staging**: this board boots with the stock ARM64 UEFI. If the firmware drives the
  internal NVMe, it publishes an `EFI_BLOCK_IO` handle; before ExitBootServices, read the System / App / OS APFS
  windows and the Data seed into RAM, then use `RamBlock` plus `VerifiedRoot`. No in-house PCIe code at all, and it
  validates the mount and userland chain with content that really comes from the internal NVMe. The root is
  volatile and Data is not persistent, so it does **not** satisfy the hard gate. ~~precondition unverified~~
  **precondition verified (2026-12-25, G1 first run)**: the firmware carries an NVMe driver and publishes
  `EFI_BLOCK_IO` per GPT partition (`PcieRoot(0x6)/…/NVMe(0x1,…)/HD1|HD3|HD4`, namespace ID = 1, LBAs byte-exact
  against `evidence/partitions.csv`) — the loader can address staging ranges by partition GUID directly;
  **a whole-disk handle is published too** (arbitrary LBA ranges, so the "three APFS windows + Data seed" plan works).
  Note **BLKx alias numbering is unstable across boots** (HD4 appeared as BLK7, then BLK6); loader matching must key
  on the device path (`PcieRoot(0x6)/…/NVMe`) and GPT partition GUIDs only.
  **Decided this round (owner-confirmed)**: S2b is a regular stage between S2a and S2c, not a fallback that only
  activates if the P1 probe fails. G1 is therefore promoted to a prerequisite of S2b and moves to the second batch.
  **D4 (2026-12-25) fixes S2b's read in the loader stage** (not the kernel): the loader enumerates `EFI_BLOCK_IO`
  handles, matches the internal NVMe by device path (PCI instance 6 root complex, dev 0 fn 0 per G7/MCFG seg 6),
  stages only the byte ranges the boot needs into a contiguous RAM buffer allocated as `EfiRuntimeServicesData`
  (surviving `ExitBootServices`), and hands the kernel a RamBlock (base/size/block size); the kernel carries no
  storage duty before S2c. Full contract in §7 D4 and `porting.toml` storage findings.
- **S2c in-kernel PCIe plus NVMe**: the gate itself. The catalog has no implementation
  (`docs/NEGATIVE_RESULTS.md` entry 11), so a new PCIe host layer plus an NVMe namespace driver is required.

### B2 Who writes the PCIe host layer

- Fact: the "hardware sequence" table at `https://unixnu.com/porting/drivers` labels capability 2 as
  **"UFS and block/root integration"**, with only `ShengUfs`, `RamBlock`, `VirtioMmioBlock` and `VerifiedRoot`
  (snapshot `evidence/upstream/site-porting-drivers.txt`). In the component catalog navigation, the official and
  community driver lists contain block storage only as UFS (`ShengUfs`, community `NativeUfs (alioth)` /
  `NativeUfs (myron)` / `unixnu-nativeufs`) and eMMC (`NativeEmmc`, `NativeMsdc`) — **no PCIe NVMe entry at all**
  (snapshot `evidence/upstream/site-reference-components.txt`).
- Fact: the `ShengUfs` page pins its hardware scope to **SM8550 UFS host, PHY, clocks and SMMU resources**, runtime
  class `NativeUfs`, config switch `CONFIG_XNU_NATIVE_UFS` (snapshot `evidence/upstream/site-drivers-sheng-ufs.txt`).
  It does not apply to this board's M.2 NVMe.
- Fact: the baseline network area says
  `procedure = ["Bring up X1E PCIe + SMMU, then integrate Ath12kWifi and QcaBluetooth."]`, i.e. the baseline treats
  PCIe as a prerequisite that is **not done yet**, and no shared PCIe component exists to reuse
  (source review, `porting.toml` network area).
- Adopted: implement inside the board repository first, keeping the baseline's board-level shape
  (`scripts/build-*-storage.py` pulls upstream component sources and patches them, board C++ lives in `package/`).
  After it works and has several device rounds, propose a shared component following the `UniXNU/LLM-Docs`
  evidence rules; the PR stays Draft.

### B3 DMA and SMMU

New facts found this round (all from `arch/arm64/boot/dts/qcom/hamoa.dtsi` at `torvalds/linux`
`204d9a62039b78714199e4e77b03d07618af1f3e`, snapshot in `evidence/upstream/hamoa.dtsi`):

- `pcie6a: pcie@1bf8000` has **no `iommus` property** and does have `dma-coherent`. Same for `pcie3`, `pcie4`, `pcie5`.
- There is a separate `pcie_smmu: iommu@15400000` (`arm,smmu-v3`, `dma-coherent`) whose status is
  `status = "reserved"; /* Controlled by Gunyah. */`, and **no node in the whole DTSI references it**.
- For contrast: `ufs` sits behind `apps_smmu` stream ID `0x1a0`; the three USB DWC3 controllers sit behind
  `apps_smmu` `0x1420` (`usb_1_ss0`), `0x1460` (`usb_1_ss1`) and `0x14a0` (`usb_1_ss2`), all `dma-coherent`.

Evidence B — the baseline's ACPI/IORT study (`ccmd16/UniXNU-yoga-slim7x` branch
`feat/yoga83ed-tlmm-dpu-smmu`, commit `30d22317dbf32214f923440cdd8494c687544c38`, file `docs/yoga-wifi-pci.md`,
snapshot `evidence/baseline/branch-pcie/yoga-wifi-pci.md`):

> "Prove a dedicated DMA domain and mapping lifetime. The earlier IORT study assigns Wi-Fi SID 0x40100 and
> storage SID 0x60100 to the same SMMUv3. Coherency alone does not establish identity DMA. The component
> defaults to a 32-bit DMA mask. Require a bounded `map_phys` callback."

Adopted (replacing the earlier inference in this round): **evidence B wins**. This board boots through UEFI plus
ACPI, and Linux on the same firmware also uses ACPI/IORT, whereas evidence A describes the bindings for a
devicetree boot. So PCIe endpoint DMA on X1E is translated by an SMMUv3 and each endpoint has its own stream ID:
Wi-Fi is `0x40100` and **storage (NVMe) is `0x60100`**. The mainline "no `iommus` + `dma-coherent`" combination
cannot be used to claim this board needs no SMMU; the earlier conclusion that "PRP entries may hold physical
addresses and no SMMU programming is needed" is void — see `docs/NEGATIVE_RESULTS.md` entry 13.

The NVMe DMA model follows the shape the baseline already uses for USB and GPU: the device nub carries ADT fields
with the SMMU base, stream ID, IOVA and arena size (the baseline records "The SS0 nub carries the APPS SMMU base,
SID 0x1420, IOVA and arena size", branch `porting.toml`), plus a dedicated DMA arena and a bounded `map_phys`,
and per the baseline's "Reserve one aligned 32 to 128 MiB PCIe4 pool only after high-bank selection and all three
MDSS reservations" a reserved aligned pool for PCIe (this board uses `pcie6a`; the pool size and placement must be
recomputed for this board's MDSS reservations). This board's own storage SID and SMMU description must come from
**this** board's ACPI IORT table — the baseline's `0x60100` cannot be copied (see §4 G8).

A testable guess (design inference, waiting on G8): those two baseline SIDs look like
`(root port number << 16) | requester_id` — Wi-Fi on `pcie4` with requester ID `0x100` (bus 1 dev 0 fn 0) gives
`0x40100`, storage on `pcie6a` gives `0x60100`. If this board's NVMe also sits on `pcie6a` with the same endpoint
address (G7's `DEVPKEY_Device_PhysicalDeviceLocation` yields the measured `PCIROOT(…)…` path), the storage SID here
is plausibly also `0x60100`. That is only a pattern fitted to two data points and **must not** be treated as proven:
it has to be checked against the ID mapping of the root complex node in this board's IORT (input handle = requester
ID, output base = SID) before it goes into `porting.toml` or the DTS. The G7 measurement of 2026-12-24 brings
this closer: root complex `ACPI\PNP0A08\6` (instance 6) plus endpoint dev 0 fn 0 is consistent with
`(6 << 16) | 0x100 = 0x60100`; one gap remains — whether the bus number is 1, and the ID mapping itself, both need IORT.
**Closed by the IORT parse of 2026-12-25** (`docs/ACPI_TABLES.md`): all 8 PCI RC nodes map the full RID space (`0xffff`) to the named component with token `0x15400000` (= `pcie_smmu`) with output base `segment<<16`, hence **SID=(segment<<16)|RID and this board's storage SID is `0x60100`, identical to the baseline value — the guess is now firmware-table evidence** (the records use a 16-byte vendor encoding; semantics rest on cross-node consistency). The only remaining item is the P1 probe: whether the firmware already maps that SMMU as identity, plus the bus-1/RID-`0x100` behaviour closure.

Risks and counters:

1. `pcie_smmu` (base `0x15400000` per mainline) is marked `reserved` there, held by Gunyah. Whether XNU can program
   it is **unverified**. If it cannot, we can only rely on a mapping the firmware already established (most likely
   identity), and that must be settled by the §5 P1 probe. If the probe fails and we cannot program it, fall back to
   §1 B1 S2b (firmware block I/O) rather than routing around it through another SMMU.
2. PRP page alignment with 4 KiB pages: this board builds 4 KiB, so PRP Lists map naturally. Keep the per-command
   transfer at ≤1 MiB initially, taken from the implementation limit recorded on the `ShengUfs` page,
   "zero-copy DMA of up to 1 MiB per command" (source review, snapshot `evidence/upstream/site-drivers-sheng-ufs.txt`).
3. 32-bit DMA mask: the baseline states Ath12kWifi defaults to a 32-bit DMA mask and requires a bounded `map_phys`;
   its MSI target is also forced to `msi ≤ 0xfffff000` and 4 KiB aligned (`YogaWifiPcie.inc`). NVMe PRPs allow
   64-bit, but the first version still allocates inside a 32-bit-addressable window to reduce variables
   (design inference).
3. Memory attributes: DMA targets must be Normal Write-Back with no stale CPU cache content. The baseline hit Oryon
   v1 Device-GRE and snoop semantics on the GPU path (`porting.toml` gpu area, run `49285145324`); the storage side
   should use an already validated plain DRAM allocation.

### B4 Interrupt model

- Fact (baseline branch `feat/yoga83ed-tlmm-dpu-smmu`, file `package/yoga-wifi/YogaWifiPcie.inc`, snapshot
  `evidence/baseline/branch-pcie/YogaWifiPcie.inc`): the baseline uses the Synopsys DWC controller's own **iMSI**,
  i.e. DBI registers `0x820`/`0x824` (MSI target address low/high), `0x828` (written with `UINT32_MAX`),
  `0x82c`/`0x830` (written with `UINT32_MAX`). The MSI target comes from `pDmaAlloc (4096, &msi)` with
  `msi ≤ 0xfffff000` and 4 KiB alignment, and is verified by reading back `gDbi.r32 (0x820) == gMsiAddr`.
  **No GIC ITS is used.**
- Fact (baseline branch `porting.toml`, network findings): run #151 records "mask 31, **MSI 98**, zero completed
  scans", so this MSI path already delivered to the controller on that board; runs 152-160 report scans with
  20-25 BSS entries, meaning the PCIe configuration, BAR, DMA and firmware-loading chain has been proven on X1E
  (device level, but recorded under network, not storage).
- Fact: mainline `hamoa.dtsi` also gives `msi-map = <0x0 &gic_its 0xe0000 0x10000>` (ITS at `0x17040000`),
  controller doorbell SPI 773/774/837–842 plus global SPI 672, and a legacy `interrupt-map`
  (INTA→SPI 843, INTB→SPI 844, INTC→SPI 845, INTD→SPI 772). The baseline PCI note adds
  "Hamoa lists both ITS mapping and controller MSI interrupts … The donor's SPI and the IORT-derived ITS ID
  `0xc0100` are distinct", i.e. ITS and doorbell SPI are two different things and must not be conflated.
- Fact: the baseline `dts/yoga_slim7x.dts` `intc` has **no ITS child** (snapshot `evidence/baseline/yoga_slim7x.dts`).
- Fact (firmware-table parse, 2026-12-25): the MADT carries **one GITS @ `0x17040000`** (same address as mainline `gic_its`) and the IORT has 14 ITS group nodes (one contains `\_SB.GPU0`). The ITS exists in this firmware's ACPI model, so the later ITS plus MSI-X route has a firmware basis; the MADT has no GICR entry, so the redistributor range must come from the board DTS.
- Adopted: the gate stage does not depend on ITS. Order is pure polling (poll the completion queue head for both the
  admin and I/O queues) → iMSI plus controller doorbell SPI (for this board's `pcie6a` the candidates are
  SPI 773/774/837–842 and global SPI 672; which one actually fires needs a device check) → only then ITS plus MSI-X
  for multi-queue throughput. The NVMe spec allows INTx and single-vector MSI, so the risk is contained
  (design inference).

### B5 Clocks, resets, supplies and power-on order

The biggest gain this round: **the baseline has already brought up a PCIe endpoint on X1E**
(branch `feat/yoga83ed-tlmm-dpu-smmu`, for WCN7850 on `pcie4`) and left behind a reusable
"take over a firmware-initialised port" implementation. State the boundary clearly: that is a PCIe4 Wi-Fi endpoint,
**not** the internal NVMe as a root volume — in the baseline that is still "never touch the internal NVMe".

The takeover structure from `YogaWifiPcie.inc` (source review; that document states "Hardware: NOT RUN" for the PCI
helper itself, while its network area carries several device rounds; snapshot
`evidence/baseline/branch-pcie/YogaWifiPcie.inc`):

- The first comment line is the policy: "**PCIe4 only. Firmware owns reset, rails and clocks.** Validate the live
  outbound region before any endpoint read, then validate the … identity." Clocks, resets, GDSCs and rails are never
  written, only checked.
- Clock/power validation: map `0x16b000` (4 KiB), check bit31 of offset `4`, bit0 of offset `0`, and bit31 of
  `0x1c|0x28|0x34|0x38`; refuse on failure instead of trying to turn anything on.
- Control windows: `PARF` is opened by physical address (`pcie4` is `0x01c08000`+`0x2000`; this board's `pcie6a` is
  `0x01bf8000`+`0x3000`), plus `DBI`, `ATU` and `CONFIG` (the baseline uses `kDbiPhys`, `kAtuPhys`, `kCfgPhys`).
  After opening, check bit29 of DBI offset `0x80` (link training complete).
- Validate the firmware's **config-type ATU region**: each ATU region is `0x200` bytes; low 5 bits of `+0` are the
  type (4 = config, 0 = mem), bit31 of `+4` is the enable, `+8/+12` base, `+16` limit, `+20/+24` destination;
  a config region must translate to bus address `0x01000000`. The code scans the first `0x800` (4 regions).
- Configuration header: read 256 bytes (`gCfg.r32 (0..0xfc)`) into a snapshot, then walk the capability list
  (rejecting missing, duplicate, bad pointers, loops, overlap with consumed fields and unsupported endpoint types)
  and verify identity (the baseline checks `gCfg.r32 (0) == 0x110717cb`).
- BAR validation: BAR0 must be 64-bit (`snap[4]&1`), inside an enabled MEM32 outbound window and aligned to the
  window length; a MEM32 outbound region is only programmed into a free ATU slot (`+8/+12` base, `+16` limit,
  `+20/+24` destination, `+0` type 0, bit31 of `+4` enable), then polled for up to 100 × 1 µs and rolled back on
  failure.
- Access enable: `gCfg.w32 (4, (snap[1]&0xffff)|6)`, i.e. Memory Space Enable (bit1) plus Bus Master Enable (bit2),
  with readback.
- Teardown `disarm()` runs in reverse: clear DBI `0x828` → restore the command register → clear MSI enable
  (bit16 of the MSI control) → restore DBI `0x820..0x82c` → disable only the ATU region it opened.
- Endpoint coordinates: the baseline uses segment 4, bus 1 device 0 function 0, **requester ID `0x100`**
  (from its own board study `tools/wcn7850/topology.md` on branch `codex/yoga-connectivity-lab` at
  `3e645b1ae01dfe1748d686f8cd5c21cee9c6cdd6`; that branch is not in the current remote ref list, it is local history).
  This board's NVMe segment/bus/dev/fn/RID must be measured (§4 G7). **G7 measured (single device round, Windows
  side, 2026-12-24, `evidence/pci_topology.csv`)**: controller
  `PCI\VEN_2646&DEV_501B&SUBSYS_501B2646&REV_00\4&3606b996&0&0000` ("Standard NVM Express Controller"; 0x2646 is
  Kingston Technology, and external Linux probes of the same model also report `2646:501b`); up to root port
  `PCI\VEN_17CB&DEV_0111`, then `ACPI\PNP0A08\6` — **root complex instance 6**, structurally matching mainline's
  `linux,pci-domain = <6>` (`pcie6a`); this is supporting evidence that this board's NVMe hangs on `pcie6a`, not an
  IORT fact. The instance tail `0&0000` means device 0 function 0; Windows does not show the bus number (inferred 1,
  IORT still needed), so the RID is inferred as `0x100`. Only two root ports are enumerated (both `17cb:0111`); the
  other hosts Wi-Fi `PCI\VEN_17CB&DEV_1107`, which confirms the baseline device ID `17cb:1107` at device level
  (closing half of C5's "actual PCI device ID").

Measured from this board's firmware tables (2026-12-25, [F], `docs/ACPI_TABLES.md`): MCFG gives segment 6 **ECAM=`0x70000000` bus0-1**, so bus1 dev0 fn0 config space sits at `0x70100000` — the first config read should use the MCFG base, not a copied DT resource list; ATU outbound/config regions are decided at runtime with an `enabledRegion()`-style scan (firmware ATU layout under an ACPI boot may differ from DT).

Values to recompute for this board's `pcie6a` (mainline reference, [S]):

- Six `reg` windows: PARF `0x01bf8000`+`0x3000`, DBI `0x70000000`+`0xf20`, ELBI `0x70000f40`+`0xa8`,
  ATU `0x70001000`+`0x1000`, CONFIG (ECAM) `0x70100000`+`0x100000`, MHI `0x01bfb000`+`0x1000`.
- `ranges`: IO `0x70200000`+`0x100000`, MEM32 `0x70300000`+`0x3d00000`; `bus-range = <0x00 0xff>`,
  `linux,pci-domain = <6>`, `num-lanes = <4>`.
- Seven clocks: `GCC_PCIE_6A_AUX_CLK` (`assigned-clock-rates = <19200000>`), `_CFG_AHB_CLK`, `_MSTR_AXI_CLK`,
  `_SLV_AXI_CLK`, `_SLV_Q2A_AXI_CLK`, `GCC_CFG_NOC_PCIE_ANOC_SOUTH_AHB_CLK`, `GCC_CNOC_PCIE_SOUTH_SF_AXI_CLK`.
- Resets: `GCC_PCIE_6A_BCR` (`pci`), `GCC_PCIE_6A_LINK_DOWN_BCR` (`link_down`).
- Power domains: `GCC_PCIE_6A_GDSC`; the PHY has `GCC_PCIE_6_PHY_GDSC` separately.
- PHY: `pcie6a_phy: phy@1bfc000`, `qcom,x1e80100-qmp-gen4x4-pcie-phy`, register blocks `0x01bfc000`+`0x2000` and
  `0x01bfe000`+`0x2000`; `assigned-clock-rates = <100000000>` (RCHNG); `qcom,4ln-config-sel = <&tcsr 0x1a000 0>`;
  resets `GCC_PCIE_6A_PHY_BCR` and `GCC_PCIE_6A_NOCSR_COM_PHY_BCR`; supplies `vreg_l1d_0p8` (vdda-phy) and
  `vreg_l2j_1p2` (vdda-pll).
- Endpoint side: `vddpe-3v3-supply = <&vreg_nvme>`; `vreg_nvme` is a fixed 3.3 V regulator enabled through gpio18
  (`nvme_reg_en`, `regulator-boot-on`); `&pcie6a_port0` has `reset-gpios = <&tlmm 152 GPIO_ACTIVE_LOW>` (PERST#) and
  `wake-gpios = <&tlmm 154 GPIO_ACTIVE_LOW>` (WAKE#); in pinctrl `pcie6a_default`, gpio153 is
  `function = "pcie6a_clk"` (CLKREQ#) while gpio152 and gpio154 use the gpio function.

Adopted fallback path (design inference): the default is to **take over**, not to re-power. Only when read-only
readback shows `pcie6a` is not link-trained (bit29 of DBI `0x80` clear), or the config-type ATU region is missing, or
the clock/power validation fails, do we run the full power-on order: enable `vreg_nvme` → configure tlmm pinctrl
(152 output low, 153 CLKREQ, 154 pull-up input) → GDSC on → enable the seven clocks → PHY init with RCHNG at
100 MHz → release PERST# (wait ≥100 ms, then read the DBI link status) → program the ATU → ECAM enumeration →
NVMe `CC.EN=1` → read back `CAP` and the identify page. The first device round does not run this path, keeping the
number of variables minimal.

### B6 Order against the network gate

Adopted: storage before network. Reasons (design inference): one PCIe host layer is the prerequisite for both;
the NVMe device on `pcie6a` needs no firmware blob authentication while WCN7850 on `pcie4` needs a firmware file
name plus a harder DMA and interrupt model; and storage is the root gate while network is not. Prove the host layer
on `pcie6a` first, then reuse it on `pcie4` (`docs/HARDWARE_FACTS.md` block 5 keeps the `pcie4` GPIO and supply
references).

Two network-related facts found this round (source review):

- The official capability table writes the Wi-Fi row as `Ath12kWifi`, `WifiProbe`, `WifiNet` and **`MHI`**
  (snapshot `evidence/upstream/site-porting-drivers.txt`). `pcie6a` also has its own `mhi` register window
  (`0x01bfb000`+`0x1000`). So WCN7850 uses a PCIe MHI bus interface in addition to its MMIO BAR, which is heavier
  than the NVMe queue model and further supports doing storage first.
- The `ShengUfs` page records that the Wi-Fi DMA window is provided by it: 128 MiB at IOVA `0x10000000`, 64 blocks of
  2 MiB, in its own SMMU context bank, with the board fixture `scripts/check-wifi-dma.py`
  (snapshot `evidence/upstream/site-drivers-sheng-ufs.txt`). Note that this fixture does **not** exist in the Yoga
  baseline repository snapshot this board references (`evidence/baseline/repo/scripts/` contains only
  `build-yoga-adreno.py`, `build-yoga-display.py`, `build-yoga-stage1-stubs.py`, `build-yoga-usb-storage.py` and
  `package.sh`); it belongs to the reference board for `ShengUfs`, not to this board or to Yoga.

---

## 2. Gate breakdown and acceptance signals

| Stage | Goal | Success signal (observable) | What it proves | What it does not prove |
| --- | --- | --- | --- | --- |
| S2a | External USB root | An `IOBlockStorageDevice` in the kernel; SystemOS / App / Data mounted; PID 1 | USB transport plus storage family plus APFS plus userland | Any part of the internal NVMe or PCIe |
| S2b | Internal NVMe content into a RAM root | In the loader stage the SHA of the three APFS windows read from EFI `EFI_BLOCK_IO` matches the upstream digests; mounts succeed | Content from the internal NVMe is usable; the root chain works | The in-kernel PCIe path; Data persistence |
| S2c-1 | Take over the PCIe link | Read-only DBI link status reports link up at 4 lanes; ECAM reads a vendor/device ID that is not `0xffff` under `pcie6a` | The PCIe host layer and the link are reachable | Data movement is correct |
| S2c-2 | NVMe controller handshake | `CAP` reads sane; after `CC.EN=1`, `CSTS.RDY=1`; identify-controller DMA read-back verifies | Queue setup plus correct DMA (includes the B3 probe) | The filesystem layer |
| S2c-3 | Internal NVMe as root plus persistent Data | The internal NVMe System/AP/OS windows mount; a Data write survives a reboot and reads back identically | The hard gate | Long-run stability, performance |

Every failure is recorded in the `docs/NEGATIVE_RESULTS.md` format: target and baseline / method and conditions /
observation / conclusion boundary / re-test conditions.

---

## 3. What transfers from Yoga and what does not

Transfers (source review, snapshot `evidence/baseline/`):

- Storage family publication shape: `NativeUfsBlock : public IOBlockStorageDevice`; `scripts/build-yoga-usb-storage.py`
  locates it with `anchor = 'class NativeUfsBlock : public IOBlockStorageDevice {'` and adapts the upstream source.
  The NVMe driver should publish the same `IOBlockStorageDevice` subclass so the layers above
  (`VerifiedRoot`, APFS, mounts) do not change.
- A reusable shape for a native block device: the `ShengUfs` page records its implementation limits as ≤32 concurrent
  commands (one per command slot), the request list on its own write-combined page, completion through the controller
  interrupt with hybrid polling (poll 200 µs, then sleep), and page-aligned buffers moved by zero-copy DMA up to 1 MiB
  per command. The NVMe queue model differs, but the way those three knobs (concurrency cap, per-command cap,
  polling/interrupt mix) are organised transfers directly (source review, snapshot
  `evidence/upstream/site-drivers-sheng-ufs.txt`).
- The `NativeRamBlock::gate` serialisation model: `package/yoga-usb/YogaDataOverlay.h` notes
  "Serialized by NativeRamBlock::gate".
- Capacity lessons for the write path (baseline device-level evidence, usable as starting parameters): a 1 GiB Data
  journal was exhausted at 219.2 s by a single 10.7 MiB write (run `49200152208`); at 4 GiB it ran 14 minutes with
  zero failures (run `49217737439`); a 512 MiB overlay limit produced an `0xe00002bd` storm (run `49110227082`) and
  only 1024 MiB / 2048 MiB were clean (run `49184719601`).
- `patches/xnu/defer-early-media-publication.patch`: asynchronous media publication timing is likely to reappear on NVMe.
- **The PCIe takeover layer itself**: the `hwSetup()` / `disarm()` structure in
  `package/yoga-wifi/YogaWifiPcie.inc`, the ATU region-table walk, the DBI link-bit check, the 256-byte configuration
  header snapshot plus capability walk (with loop, overlap and duplicate rejection), BAR-in-window validation,
  the command-register `|6` with readback, and iMSI programming with readback. None of that depends on whether the
  endpoint is Wi-Fi or NVMe, so it is the starting point for this board's PCIe host layer
  (source review, snapshot `evidence/baseline/branch-pcie/`).
- Host-test shape: `tests/yoga-wifi-pci.py` compiles the upstream `src/nw_pci.c` plus `include/nw_abi.h` pair against
  a RAM fixture of configuration space, covering real PCI registration, capability offset translation, Device Control
  translation, MSI programming and malformed-input rejection. The NVMe side should get an equivalent fixture
  (CAP/CC/AQA/PRP parsing) to reach build-and-unit-test level first.

Does not transfer:

- The `ShengUfs` host controller, command queues, the `apps_smmu` stream ID `0x1a0` and UFS ICE — different hardware.
- The USB 512-byte logical sector assumption; NVMe LBADS must come from the identify data (the measured value for
  this board's Kingston OM8PGP41024Q-A0 is still to be collected).
- The `ShengUfs` hybrid polling parameters (poll 200 µs then sleep) — NVMe completion latency behaves differently and
  must be retuned.

---

## 4. New collection items (fill back into this file and `docs/HARDWARE_FACTS.md`)

| # | Item | Method | Which branch it affects |
| --- | --- | --- | --- |
| G1 | Does the stock UEFI publish `EFI_BLOCK_IO` for the internal NVMe | UEFI Shell `devices`, `dh`, `map -r` (read-only, needs a removable UEFI Shell) | **fully closed (2026-12-25 fourth run)**: yes. `NvmExpressDxe`; the whole disk (BlockIo2/DiskIO2/DiskInfo, model string confirms Kingston OM8PGP41024Q-A0) plus all of HD1..HD4; SimpleFileSystem only on the ESP — APFS content goes through raw BlockIo; memmap shows a 30 GiB contiguous block. See `evidence/g1/` |
| G2 | Which DWC3 instance the external boot port is on | Hot-plug observation on device, or Linux `ls /sys/bus/platform/devices/` and `dmesg \| grep -i dwc3` | S2a in B1 (stream ID `0x1420` / `0x1460` / `0x14a0`) |
| G3 | ~~Does the UniXNU framework GIC driver implement ITS~~ (no longer needed) | The baseline uses the DWC controller's own iMSI plus doorbell SPI, without ITS (see B4). Reopen only for multi-queue MSI-X | B4 |
| G4 | Actual link speed and width of the internal NVMe | Device `lspci -vvv` (LnkSta) or a read-only DBI readback | The link assumption in B5 |
| G5 | NVMe identify parameters | NSID, `nn`, LBA count, LBADS, MQES, NCQR, MSI-X support | S2c-2 and S2c-3 parameters |
| G6 | Whether `pcie_smmu` is already identity-mapped by the firmware | The §5 P1 probe (does a DMA to a chosen physical address hit) | Whether B3 holds |
| G7 | PCI identity and ACPI path of this board's NVMe endpoint | **Collected (2026-12-24, single device round)**: `Win32_DiskDrive` reverse lookup of `PNPDeviceID` plus the `DEVPKEY_Device_Parent` chain (the `*NVMe*` name filter does not work). Results in `evidence/pci_topology.csv` | segment/bus/dev/fn/RID and identity check in B5: identity, root port and root complex instance 6 obtained; bus number still needs IORT |
| G8 | SMMUv3 description and storage stream ID in this board's ACPI IORT | ~~Linux `acpidump`~~ (owner confirmed not possible), ~~WMI `Win32_ACPITable`~~ (no such class here, negative result entry 15) → run `tools/dump_acpi_windows.ps1` in elevated PowerShell (kernel32 `EnumSystemFirmwareTables` + `GetSystemFirmwareTable`) to export `IORT.bin`, parse with `python3 tools/iort_dump.py` on the Mac and verify field by field against the specification. The first run's `ENUM_FAILED err=1` was traced to a provider endianness bug in the script (fixed; see the addendum to negative result entry 15); **exported and parsed on 2026-12-25** | **Closed (2026-12-25)**: SID=(segment<<16)|RID, storage SID=`0x60100`; `pcie_smmu=0x15400000` exposed as a named component (OS-owned in the ACPI view). See `docs/ACPI_TABLES.md`; behaviour closure still needs the P1 probe |
| G9 | Whether this board's UEFI already trained `pcie6a` and set up a config-type ATU region | First device round: read-only readback, recording each step of the B5 validation sequence (refuse on failure, write nothing) | Whether B5 takes the takeover or the full power-on path |

## 5. The probe to run in the first device round (P1)

Preconditions: the read-only validation sequence in §1 B5 confirmed a takeover is possible (clock/power checks pass,
bit29 of DBI `0x80` is set, the config-type ATU region exists), the device is enumerated, and `CC.EN=1` succeeded
(the first half of S2c-2).

1. In low physical DRAM (< 4 GiB), take one 4 KiB buffer from the already validated plain allocation path and fill it
   with a repeated `0xA5` pattern plus a trailing counter.
2. Build an NVMe Read (LBA 0) command whose PRP1 holds this **physical address**, then poll the completion queue.
3. Completion status 0, the buffer content changed and matches the LBA 0 boot or partition signature → the firmware
   already maps PCIe DMA as identity; the B3 adopted item rises to single-device level and the first version needs no
   in-house SMMU mapping.
4. Completed but content unchanged, or an internal error → `pcie_smmu` is translating, or the endpoint is isolated.
   Then read `pcie_smmu` (base `0x15400000` per mainline) **read-only**: GR0, IDR, GFSR and context bank state,
   recording whether access is possible and whether fault events appear. If accessible, program one context bank in
   the `ArmSmmu4K` shape (stream ID from the G8 measurement, not the baseline's `0x60100`) and re-run the probe.
   If not accessible, stop, fall back to §1 B1 S2b, and record the observation as a negative result.

## 6. Data-safety boundary (needs separate owner authorisation)

- The baseline rule is "never operate on the internal NVMe, Disk 0 raw devices, partitions or the Windows boot
  entries" (`evidence/baseline/repo/AGENTS.md`). This board's hard gate requires the internal NVMe as the root
  volume, so the two conflict.
- Therefore S2c-1, S2c-2 and the P1 probe are all designed **read-only** (read LBA 0, read identify, never write).
  The mount stage starts read-only. Before any partition change, format, or root write, explicit owner authorisation
  for the specific partitions and operation types is required, with a full backup first.
- Without that authorisation, the S2c write path can only be validated at build/unit-test and QEMU/host-emulation level.

---

## 7. Decisions and execution order (2026-12-24 third pass, owner-confirmed)

| # | Decision | Content | Nature |
| --- | --- | --- | --- |
| D1 | Evidence collection comes before code | First batch: G7 (PCI identity and ACPI root-port path of the NVMe) plus G8 (this board's ACPI IORT SMMUv3 node and storage stream ID). Reason: they decide the `pcie6a` segment/bus/dev/fn/RID and the PRP/DMA model, so writing code first means hard-coding unknowns and redoing it later | owner-confirmed |
| D2 | S2b stays a regular stage | All three steps run: S2a → S2b → S2c. S2b is not a fallback gated on the P1 probe failing. Consequently G1 (whether the UEFI publishes `EFI_BLOCK_IO`) is promoted to a prerequisite of S2b and moves to the second batch | owner-confirmed (differs from the assistant's recommendation, recorded as chosen) |
| D3 | Evidence collection switches to the elevated Windows route | The owner confirmed: this machine has no usable Linux and no self-made bootable media. Group C and the "Linux `acpidump`" route are void. The first replacement (WMI `Win32_ACPITable`) failed when actually run on the machine (invalid class, `0x80041010`), so it is replaced by kernel32 `EnumSystemFirmwareTables` + `GetSystemFirmwareTable` via `tools/dump_acpi_windows.ps1`, parsed offline with `tools/iort_dump.py`. WSL2 is rejected: it runs inside a lightweight VM, so `/sys/firmware/acpi/tables` is the VM's own ACPI rather than the host firmware tables (not tested; a route judgement). See negative result entry 15 | owner-confirmed (environment constraint) + method corrected |
| D4 | S2b's `EFI_BLOCK_IO` read runs in the **loader stage** (2026-12-25) | Answers the open question left on 2026-12-24. Loader-side contract (**G1's prerequisite verified 2026-12-25** — the firmware publishes BlockIo per GPT partition, NSID = 1; of the mechanics below, handle enumeration and path matching are now firmware-observation level, the rest stays design inference): enumerate handles supporting `EFI_BLOCK_IO`, match the internal NVMe by device path or partition GUID (root complex instance 6, dev 0 fn 0 per G7/MCFG seg 6/DSDT PCI6), stage only the byte ranges the boot needs from the partitions in `evidence/partitions.csv`, copy them into a contiguous RAM buffer allocated as `EfiRuntimeServicesData` (survives `ExitBootServices`), and hand the kernel a RamBlock description (base/size/block size); the kernel carries no storage duty before S2c. Acceptance: kernel mounts the RAM root and the staged ranges hash SHA-256 identical on both sides. Full wording in `porting.toml` storage findings. **Interface draft written (2026-12-25)**: `docs/S2B_RAMBLOCK_INTERFACE.md` (Draft; hard device-identification rules, the ADT `/chosen/memory-map` slot handoff, the RbHeader/RbDescriptor structures, FULL/PARTIAL staging modes, buffer strategy and the acceptance table). **Settled to A/B channels the same day via component source review (`UniXNU/RamBlock` @ `847e7207…`)**: A = the native `PackedRAMDisk` slot + DBRDISK1 packed blob (≤256 MiB, zero new kernel code, directly usable for the Data seed, acceptance hook `native_ram_block_seed_sha256`); B = the custom window handoff block (for root volumes beyond the cap; needs a board-side adapter class, still design inference). **Round-4 supplementary inputs (firmware-observation level)**: the whole-disk handle supports BlockIo2/DiskIO2 (64-bit/aligned IO); `SimpleFileSystem` is published only for the ESP — APFS/NTFS content must use raw BlockIo; memmap shows a 30 GiB contiguous block (high range) and a 445 MiB low block, so staging buffers should try contiguous ranges at or below 4 GiB first (design inference); `StorageSecurityCommand` (erase-class) is red-lined and must never be touched | owner-confirmed |

Second batch: G1 (removable UEFI Shell `devices` / `dh` / `map -r`). Third batch: G2, G9 and the P1 probe (first device round).
Write authorisation for the internal NVMe (the S2c mount write and Data persistence) still needs separate explicit approval with a
backup taken first; the read-only stages do not need it.
