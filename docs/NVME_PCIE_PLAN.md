# 内部 NVMe 根卷与 X1E PCIe 方案

本轮（2026-12-24 第二轮）把"内部 NVMe 作根卷"这一硬门槛拆成可执行的决策树，并把每个分支的结论写在这里。
分支由 grill-me 式逐条追问得出；用户当轮的指令是"NVMe 参考 Yoga，先继续推进"，因此以下**采纳项**标注为
`设计推断`，等机主否决或实机推翻；支撑它们的**事实**另标证据等级。

证据等级沿用 `README.md` 的五级：设计推断 / 源码审查 / 构建单测 / 单轮实机 / A-B 交错或完整回归。

---

## 1. 六个分支与采纳结论

| # | 分支 | 采纳结论 | 性质 |
| --- | --- | --- | --- |
| B1 | 根卷路线 | 三步走：S2a 外置 USB 根 → S2b 固件块 I/O 把内部 NVMe 内容读进 RAM 的易失根 → S2c 内核内 PCIe + NVMe 驱动 | **已由机主确认**（2026-12-24 第三轮：S2b 保留为常规台阶，不是失败备选） |
| B2 | PCIe 主机层归谁写 | 本板仓库先落地板级实现，验证后按贡献规则提公共组件（Draft PR） | 设计推断 |
| B3 | DMA 与 SMMU | PCIe 端点 DMA 经一个 SMMUv3（基线 IORT 研究：Wi-Fi SID `0x40100`、**storage SID `0x60100`**）；第一步是判定固件是否已把它配成 identity，再决定要不要自配 context bank | 事实（源码审查，两条冲突证据）+ 设计推断 |
| B4 | 中断模型 | 顺序是 纯轮询 → DWC 自带 iMSI + 控制器 doorbell SPI → ITS/MSI-X；门槛阶段不用 ITS | 事实（基线分支已实机投递 MSI）+ 设计推断 |
| B5 | 时钟 / 复位 / 供电 / 上电顺序 | **接管优先**："Firmware owns reset, rails and clocks"，只读校验后配 ATU 与使能位；mainline 的 7 个 GCC 时钟、两个 BCR、两个 GDSC、QMP PHY、gpio152/153/154/18 只作为降级路径 | 事实（基线分支 `YogaWifiPcie.inc` + mainline DT）+ 设计推断 |
| B6 | 与网络门槛的顺序 | 存储先于网络；PCIe 主机层是两者共用前置，先只点亮 `pcie6a` | 设计推断 |

### B1 根卷路线

- **S2a 外置 USB 根**：基线正是这条路走到 launchd 与桌面的（`ccmd16/UniXNU-yoga-slim7x` README：Stage 2 是
  "`QcomDwc3` external USB root first, followed by PCIe NVMe"）。这条路已被基线在**它自己那块板**上做到单轮实机级。
  本板沿用，但外置口挂在哪一个 DWC3 实例未知，需实机确认（见 §4 G2）。
  DSDT（2026-12-25）给出固件侧候选全集：`USB3`（`QCOM0D08`）、`USB4`（`QCOM0D09`）带 GpioIo 独立资源，另有
  `URS0/1/2`（`QCOM0C8B/0C8C/0D07`）三个控制器节点；G2 的实机观测可以先把外置口对到这六个节点之一上（固件表级候选，不改变 G2 的实机性质）。
- **S2b 固件块 I/O 暂存**：本板用原厂 ARM64 UEFI 启动。若固件带内部 NVMe 的驱动，EFI 会发布
  `EFI_BLOCK_IO` 句柄；在退出 boot services 之前把 System / App / OS 三个 APFS 窗口和 Data 种子读进 RAM，
  再走 `RamBlock` + `VerifiedRoot`。这不需要任何自研 PCIe 代码，就能验证"内容来自内部 NVMe"的挂载与用户态链条，
  但根是易失的、Data 不持久，**不满足硬门槛**。~~前提未验证~~ **前提已验证（2026-12-25 G1 首跑）**：
  固件自带 NVMe 驱动并按 GPT 分区发布 `EFI_BLOCK_IO`（`PcieRoot(0x6)/…/NVMe(0x1,…)/HD1|HD3|HD4`，
  命名空间 ID=1，LBA 与 `evidence/partitions.csv` 字节级吻合）——loader 可按分区 GUID 直接寻址暂存区间；
  **整盘句柄也已发布**（任意 LBA 区间的"三 APFS 窗+Data 种子"方案可行）。注意 **BLKx 别名跨启动不稳定**
  （两轮观测 HD4 为 BLK7→BLK6），loader 匹配只认设备路径（`PcieRoot(0x6)/…/NVMe`）与 GPT 分区 GUID。
  **本轮决定（机主确认）**：S2b 是 S2a 与 S2c 之间的常规台阶，不是只在 P1 探针失败时才启用的退路。
  因此 G1（UEFI 是否发布 `EFI_BLOCK_IO`）从"可选"升为 S2b 的**前置**，排在 G7/G8 之后的第二批。
  **D4（2026-12-25）确定 S2b 的读取放在 loader 阶段**（不是内核）：loader 枚举 `EFI_BLOCK_IO` 句柄、按设备路径匹配内部
  NVMe（PCI 实例 6 根复合体、dev0 fn0，见 G7/MCFG seg6），只暂存启动所需字节区间到 `EfiRuntimeServicesData` 连续 RAM
  缓冲（跨 `ExitBootServices` 存活），再以 RamBlock（base/size/block size）交给内核；内核在 S2c 前无存储职责。完整合同见 §7 D4 与 `porting.toml` storage findings。
- **S2c 内核内 PCIe + NVMe**：硬门槛本体。目录无现成实现（`docs/NEGATIVE_RESULTS.md` 第 11 条），需要新的
  PCIe 主机层 + NVMe 命名空间驱动。

### B2 PCIe 主机层归谁写

- 事实：`https://unixnu.com/porting/drivers` 的"硬件顺序"表把能力 2 写成 **"UFS and block/root integration"**，
  实现只有 `ShengUfs`、`RamBlock`、`VirtioMmioBlock`、`VerifiedRoot`（快照 `evidence/upstream/site-porting-drivers.txt`）。
  组件目录导航里的官方与社区驱动清单中，块存储只有 UFS（`ShengUfs`、社区 `NativeUfs (alioth)`/`NativeUfs (myron)`/
  `unixnu-nativeufs`）与 eMMC（`NativeEmmc`、`NativeMsdc`），**没有任何 PCIe NVMe 条目**
  （快照 `evidence/upstream/site-reference-components.txt`）。
- 事实：`ShengUfs` 页把硬件范围写死为 **SM8550 UFS host、PHY、clocks、SMMU resources**，运行时类 `NativeUfs`，
  配置开关 `CONFIG_XNU_NATIVE_UFS`（快照 `evidence/upstream/site-drivers-sheng-ufs.txt`）。它不适用于本板的 M.2 NVMe。
- 事实：基线网络区写的 `procedure = ["Bring up X1E PCIe + SMMU, then integrate Ath12kWifi and QcaBluetooth."]`
  说明基线把 PCIe 当**尚未完成**的前置，没有可复用的公共 PCIe 组件（源码审查，`porting.toml` 网络区）。
- 采纳：先在本板仓库内实现（沿用基线的板级形态：`scripts/build-*-storage.py` 把上游组件源码取下来做补丁式适配，
  板级 C++ 放 `package/`）。跑通并有多轮实机证据后，再按 `UniXNU/LLM-Docs` 的证据分级规则提公共组件 PR，PR 保持 Draft。

### B3 DMA 与 SMMU

本轮新查到的事实（全部来自 `torvalds/linux` `204d9a62039b78714199e4e77b03d07618af1f3e` 的
`arch/arm64/boot/dts/qcom/hamoa.dtsi`，快照在 `evidence/upstream/hamoa.dtsi`）：

- `pcie6a: pcie@1bf8000` **没有 `iommus` 属性**，且带 `dma-coherent`。`pcie3`、`pcie4`、`pcie5` 同样。
- SoC 里有一个独立的 `pcie_smmu: iommu@15400000`（`arm,smmu-v3`，`dma-coherent`），
  状态是 `status = "reserved"; /* Controlled by Gunyah. */`，且**全 DTSI 没有任何节点引用它**。
- 对照组：`ufs` 在 `apps_smmu` 的 stream ID `0x1a0`；三个 USB DWC3 控制器分别在 `apps_smmu` 的
  `0x1420`（`usb_1_ss0`）、`0x1460`（`usb_1_ss1`）、`0x14a0`（`usb_1_ss2`），都带 `dma-coherent`。

证据 B —— 基线的 ACPI/IORT 研究（`ccmd16/UniXNU-yoga-slim7x` 分支 `feat/yoga83ed-tlmm-dpu-smmu`，
提交 `30d22317dbf32214f923440cdd8494c687544c38`，文件 `docs/yoga-wifi-pci.md`，快照
`evidence/baseline/branch-pcie/yoga-wifi-pci.md`）：

> "Prove a dedicated DMA domain and mapping lifetime. The earlier IORT study assigns Wi-Fi SID 0x40100 and
> storage SID 0x60100 to the same SMMUv3. Coherency alone does not establish identity DMA. The component
> defaults to a 32-bit DMA mask. Require a bounded `map_phys` callback."

采纳（取代本轮早先的推断）：**以证据 B 为准**。本板走 UEFI + ACPI 启动，同等固件下 Linux 用的也是 ACPI/IORT，
而证据 A 描述的是 DT 启动路径的绑定写法。所以 X1E 的 PCIe 端点 DMA 经过一个 SMMUv3，端点各有 stream ID：
Wi-Fi 是 `0x40100`，**存储（NVMe）是 `0x60100`**。mainline DT 的"无 `iommus` + `dma-coherent`"不能用来断定
"本板不需要 SMMU"；本轮早先据此得出的"PRP 可直接写物理地址、不必编程 SMMU"作废，
见 `docs/NEGATIVE_RESULTS.md` 第 13 条。

NVMe 的 DMA 模型按基线 USB/GPU 已用的形态做：设备 nub 的 ADT 字段携带 SMMU 基址、stream ID、IOVA 与 arena 大小
（基线记录 "The SS0 nub carries the APPS SMMU base, SID 0x1420, IOVA and arena size"，分支 `porting.toml`），
配专用 DMA arena 与有界 `map_phys`，并按基线的 "Reserve one aligned 32 to 128 MiB PCIe4 pool only after
high-bank selection and all three MDSS reservations" 为 PCIe 预留对齐池（本板是 `pcie6a`，池子大小与位置要按
本板的 MDSS 预留情况重算）。本板自己的 storage SID 与 SMMU 描述必须从本板的 ACPI IORT 表读，不能直接抄基线的
`0x60100`（§4 G8）。

一个可检验的猜想（设计推断，等 G8 证实）：基线那两个 SID 像是 `(根端口号 << 16) | requester_id`——
Wi-Fi 在 `pcie4`、requester ID `0x100`（bus 1 dev 0 fn 0）得 `0x40100`，storage 在 `pcie6a` 得 `0x60100`。
若本板 NVMe 同样落在 `pcie6a` 且端点也是 bus 1 dev 0 fn 0（G7 的 `DEVPKEY_Device_PhysicalDeviceLocation`
会给出 `PCIROOT(…)…` 的实测路径），本板的 storage SID 很可能就是 `0x60100`。
这只是两个数据点拟合出的规律，**不能**当已证实：必须用本板 IORT 里 root complex 节点的 ID mapping
（input handle = requester ID，output base = SID）核对后才写进 `porting.toml` 与 DTS。
2026-12-24 的 G7 实测让这个猜想更近了一步：根复合体 `ACPI\PNP0A08\6`（实例 6）+ 端点 dev 0 fn 0，
与 `(6 << 16) | 0x100 = 0x60100` 一致。
**2026-12-25 IORT 解析收口**（`docs/ACPI_TABLES.md`）：8 个 PCI RC 节点每个都把整段 RID（`0xffff`）映射到 named component token `0x15400000`（=`pcie_smmu`），输出基值 `segment<<16` ⇒ **SID=(segment<<16)|RID，本板 storage SID=`0x60100` 与基线值一致，猜想升级为固件表级证据**（映射记录是 16 字节厂商布局，语义由 8 节点互证）。唯一剩余项：P1 探针确认固件是否已把该 SMMU 配成 identity，以及 bus 1/RID `0x100` 的行为闭环。

风险与对策：

1. `pcie_smmu`（基址按 mainline 是 `0x15400000`）在 mainline 里标 `reserved`、由 Gunyah 持有。
   XNU 能否编程它是**未验证**的。若不可编程，只能依赖固件已建立的映射（很可能是 identity），
   这必须由 §5 P1 探针判定。探针失败且无法编程时退到 §1 B1 的 S2b（固件 block I/O），
   不要绕道去写别的 SMMU。
2. NVMe 的 PRP 页对齐与 4 KiB 页：本板是 4 KiB 页表，PRP List 天然按页；单命令传输上限先按 ≤1 MiB 保守设，
   起点取自 `ShengUfs` 页记录的实现约束"zero-copy DMA of up to 1 MiB per command"
   （源码审查，快照 `evidence/upstream/site-drivers-sheng-ufs.txt`）。
3. 32 位 DMA 掩码：基线明确 Ath12kWifi 默认 32 位 DMA 掩码并要求有界 `map_phys`；它的 MSI 目标地址也强制
   `msi ≤ 0xfffff000` 且 4 KiB 对齐（`YogaWifiPcie.inc`）。NVMe 的 PRP 允许 64 位，但第一版仍按 32 位可寻址
   区间分配，减少变量（设计推断）。
3. 内存映射属性：DMA 目标必须是 Normal Write-Back 且 CPU 侧不再缓存旧数据。基线在 GPU 路径上踩过
   Oryon v1 的 Device-GRE 与 snoop 语义坑（`porting.toml` gpu 区，run `49285145324`），存储侧要用已验证的普通 DRAM 分配。

### B4 中断模型

- 事实（基线分支 `feat/yoga83ed-tlmm-dpu-smmu` 的 `package/yoga-wifi/YogaWifiPcie.inc`，快照
  `evidence/baseline/branch-pcie/YogaWifiPcie.inc`）：基线用 Synopsys DWC 控制器自带的 **iMSI**，
  即 DBI 寄存器 `0x820`/`0x824`（MSI 目标地址低/高）、`0x828`（写入 `UINT32_MAX`）、`0x82c`/`0x830`
  （写入 `UINT32_MAX`），MSI 目标地址来自 `pDmaAlloc (4096, &msi)`，要求 `msi ≤ 0xfffff000` 且 4 KiB 对齐，
  写完回读 `gDbi.r32 (0x820) == gMsiAddr` 校验。**没有用 GIC ITS。**
- 事实（基线分支 `porting.toml` network 区 findings）：run #151 记录 "mask 31, **MSI 98**, zero completed scans"，
  说明这条 MSI 路径在它自己的板上已实机投递到控制器；后续 run 152-160 有 20~25 个 BSS 的扫描结果，
  即 PCIe 配置、BAR、DMA、固件加载整条链在 X1E 上已经跑通过（device 级，但属于网络区不是存储区）。
- 事实：mainline `hamoa.dtsi` 同时给了 `msi-map = <0x0 &gic_its 0xe0000 0x10000>`（ITS 在 `0x17040000`）、
  控制器 doorbell SPI 773/774/837–842 与 global SPI 672，以及 legacy `interrupt-map`
  （INTA→SPI 843、INTB→SPI 844、INTC→SPI 845、INTD→SPI 772）。基线 PCI 文档还提醒
  "Hamoa lists both ITS mapping and controller MSI interrupts … The donor's SPI and the IORT-derived ITS ID
  `0xc0100` are distinct"，即 ITS 与 doorbell SPI 是两套东西，不能混。
- 事实：基线 `dts/yoga_slim7x.dts` 的 `intc` **没有 ITS 子节点**（快照 `evidence/baseline/yoga_slim7x.dts`）。
- 事实（固件表解析，2026-12-25）：MADT 有 **一个 GITS @ `0x17040000`**（与 mainline `gic_its` 同址），IORT 有 14 个 ITS group 节点（其一含 `\_SB.GPU0`）。本板固件的 ACPI 模型里 ITS 存在，后期的 ITS+MSI-X 路线有固件基础；MADT 无 GICR 条目，redistributor 区间由本板 DTS 自带。
- 采纳：门槛阶段不依赖 ITS。顺序是 纯轮询（admin 与 I/O 队列都轮询完成队列头）→ iMSI + 控制器 doorbell SPI
  （本板 `pcie6a` 的 doorbell 候选是 SPI 773/774/837–842、global SPI 672，需实机确认哪一个在响）→ 最后才考虑
  ITS + MSI-X 做多队列。NVMe 规范允许 INTx 与单 vector MSI，风险可控（设计推断）。

### B5 时钟、复位、供电与上电顺序

本轮最大收获：**基线已经在 X1E 上把 PCIe 端点跑起来了**（分支 `feat/yoga83ed-tlmm-dpu-smmu`，
针对 `pcie4` 上的 WCN7850），并留下一套"接管固件已初始化端口"的可照搬代码。
要说清界限：它适配的是 PCIe4 上的 Wi-Fi 端点，**不是**内部 NVMe 作根卷——那在基线里仍是
"never touch the internal NVMe"。

来自 `YogaWifiPcie.inc` 的接管结构（源码审查；该文档对自己写明 "Hardware: NOT RUN"，
但其网络区有多轮 device 证据，快照 `evidence/baseline/branch-pcie/YogaWifiPcie.inc`）：

- 文件首行注释即策略："**PCIe4 only. Firmware owns reset, rails and clocks.** Validate the live outbound
  region before any endpoint read, then validate the … identity."。全程不写时钟、复位、GDSC、供电，只读校验。
- 校验时钟/电源：映射 `0x16b000`（4 KiB），检查偏移 `4` 的 bit31、偏移 `0` 的 bit0，
  以及 `0x1c|0x28|0x34|0x38` 的 bit31；不满足就拒绝，不尝试打开。
- 映射控制窗口：`PARF` 直接按物理地址开（`pcie4` 是 `0x01c08000`+`0x2000`；本板 `pcie6a` 是
  `0x01bf8000`+`0x3000`），另有 `DBI`、`ATU`、`CONFIG` 三个窗口（基线用常量 `kDbiPhys`、`kAtuPhys`、`kCfgPhys`）。
  打开后先校验 DBI 偏移 `0x80` 的 bit29（链路训练完成位）。
- 校验固件已建立的 **config 类型 ATU 区间**：ATU 每区间 `0x200` 字节；`+0` 低 5 位是类型（4 = config、0 = mem），
  `+4` 的 bit31 是使能，`+8/+12` 是基址、`+16` 是 limit、`+20/+24` 是目标地址；
  config 类型的目标总线地址必须是 `0x01000000`。代码扫描前 `0x800`（4 个区间）。
- 读配置头：`gCfg.r32 (0..0xfc)` 取 256 字节快照，再解析 capability 链（拒绝缺失、重复、坏指针、环、
  与已用字段重叠、不支持的端点类型），并校验身份（基线是 `gCfg.r32 (0) == 0x110717cb`）。
- BAR 校验：BAR0 必须 64 位（`snap[4]&1`）、落在已启用的 MEM32 出站窗口内并按窗口长度对齐；
  只有发现空闲 ATU 区间才配 MEM32 出站（`+8/+12` 基址、`+16` limit、`+20/+24` 目标、`+0` 类型 0、`+4` bit31 使能），
  然后 ≤100 次 ×1 µs 轮询生效，失败即关闭回退。
- 使能访问：`gCfg.w32 (4, (snap[1]&0xffff)|6)`，即 Memory Space Enable(bit1) + Bus Master Enable(bit2)，回读确认。
- 撤销路径 `disarm()` 逆序：清 DBI `0x828` → 恢复 command → 关 MSI enable（MSI control 的 bit16）→
  恢复 DBI `0x820..0x82c` → 只关掉自己打开的 ATU 区间。
- 端点坐标：基线是 segment 4、bus 1 device 0 function 0、**requester ID `0x100`**
  （出自它自己板子的研究 `tools/wcn7850/topology.md`，分支 `codex/yoga-connectivity-lab`
  `3e645b1ae01dfe1748d686f8cd5c21cee9c6cdd6`；该分支不在当前远端 ref 列表里，属它本地历史）。
  本板 NVMe 的 segment/bus/dev/fn/RID 必须实测（§4 G7）。**G7 已实测（单轮实机，Windows 侧，2026-12-24，
  `evidence/pci_topology.csv`）**：控制器 `PCI\VEN_2646&DEV_501B&SUBSYS_501B2646&REV_00\4&3606b996&0&0000`
  （"Standard NVM Express Controller"；0x2646 是 Kingston Technology，外部 Linux 探针同款型号也报 `2646:501b`）；
  上溯根端口 `PCI\VEN_17CB&DEV_0111`，再上 `ACPI\PNP0A08\6`——**根复合体实例号 6**，与 mainline
  `linux,pci-domain = <6>`（`pcie6a`）结构吻合，这是本板 NVMe 挂在 `pcie6a` 的佐证（非 IORT 事实）。
  实例尾 `0&0000` 即 dev 0 fn 0；bus 号 Windows 不直接给出（推断为 1，待 IORT 证实），故 RID 推断 `0x100`。
  本板只枚举出两个根端口（都是 `17cb:0111`），另一个挂 Wi-Fi `PCI\VEN_17CB&DEV_1107`——`17cb:1107`
  就此在实机侧确认（C5 的"实际 PCI 设备 ID"半边收口）。

本板固件表实测（2026-12-25，[F]，`docs/ACPI_TABLES.md`）：MCFG 给 segment 6 的 **ECAM=`0x70000000` bus0-1**，bus1 dev0 fn0 的 config 空间在 `0x70100000`——第一次 config 读按 MCFG 基址走，不照抄 DT 资源表；ATU 出站/配置区间以运行时 `enabledRegion()` 式扫描现场判定（ACPI 启动下固件的 ATU 布置可能与 DT 不同）。

本板要按 `pcie6a` 重算的值（mainline 参考，[S]）：

- `reg` 六个窗口：PARF `0x01bf8000`+`0x3000`、DBI `0x70000000`+`0xf20`、ELBI `0x70000f40`+`0xa8`、
  ATU `0x70001000`+`0x1000`、CONFIG（ECAM）`0x70100000`+`0x100000`、MHI `0x01bfb000`+`0x1000`。
- `ranges`：IO `0x70200000`+`0x100000`，MEM32 `0x70300000`+`0x3d00000`；`bus-range = <0x00 0xff>`，
  `linux,pci-domain = <6>`，`num-lanes = <4>`。
- 时钟七个：`GCC_PCIE_6A_AUX_CLK`（`assigned-clock-rates = <19200000>`）、`_CFG_AHB_CLK`、`_MSTR_AXI_CLK`、
  `_SLV_AXI_CLK`、`_SLV_Q2A_AXI_CLK`、`GCC_CFG_NOC_PCIE_ANOC_SOUTH_AHB_CLK`、`GCC_CNOC_PCIE_SOUTH_SF_AXI_CLK`。
- 复位：`GCC_PCIE_6A_BCR`（`pci`）、`GCC_PCIE_6A_LINK_DOWN_BCR`（`link_down`）。
- 电源域：`GCC_PCIE_6A_GDSC`；PHY 另有 `GCC_PCIE_6_PHY_GDSC`。
- PHY：`pcie6a_phy: phy@1bfc000`，`qcom,x1e80100-qmp-gen4x4-pcie-phy`，寄存器 `0x01bfc000`+`0x2000` 与
  `0x01bfe000`+`0x2000`；`assigned-clock-rates = <100000000>`（RCHNG）；`qcom,4ln-config-sel = <&tcsr 0x1a000 0>`；
  复位 `GCC_PCIE_6A_PHY_BCR`、`GCC_PCIE_6A_NOCSR_COM_PHY_BCR`；供电 `vreg_l1d_0p8`（vdda-phy）、`vreg_l2j_1p2`（vdda-pll）。
- 端点侧：`vddpe-3v3-supply = <&vreg_nvme>`，`vreg_nvme` 是 fixed 3.3 V regulator，使能脚 gpio18
  （`nvme_reg_en`，`regulator-boot-on`）；`&pcie6a_port0` 的 `reset-gpios = <&tlmm 152 GPIO_ACTIVE_LOW>`（PERST#）、
  `wake-gpios = <&tlmm 154 GPIO_ACTIVE_LOW>`（WAKE#）；pinctrl `pcie6a_default` 里 gpio153 是
  `function = "pcie6a_clk"`（CLKREQ#）、gpio152 与 gpio154 是 gpio 功能。

采纳的降级路径（设计推断）：默认**接管**，不重新上电。只有当只读回读显示 `pcie6a` 链路未训练
（DBI `0x80` bit29 为 0）、或 config 类型 ATU 区间不存在、或时钟/电源校验不过时，才自己走完整上电顺序：
`vreg_nvme` 使能 → tlmm pinctrl 配置（152 输出低、153 CLKREQ、154 上拉输入）→ GDSC on → 七个时钟使能 →
PHY init + RCHNG 100 MHz → 释放 PERST#（保持 ≥100 ms 后读 DBI 链路状态）→ 配 ATU → ECAM 枚举 →
`CC.EN=1` → `CAP`/识别页读回。第一轮实机不做这条路径，把变量数压到最低。

### B6 与网络门槛的顺序

采纳：存储先于网络。理由（设计推断）：同一套 PCIe 主机层是两者前置；`pcie6a` 的 NVMe 不需要固件 blob 认证，
`pcie4` 的 WCN7850 需要固件文件名与更复杂的 DMA/中断模型；而且存储是根门槛，网络不是。
先把 PCIe 主机层在 `pcie6a` 上验证，再在 `pcie4` 上复用（`docs/HARDWARE_FACTS.md` 第 5 块有 `pcie4` 的 GPIO/供电参考）。

两条与网络门槛相关的事实（本轮新增，源码审查）：

- 官方能力表把 Wi-Fi 行的实现写成 `Ath12kWifi`、`WifiProbe`、`WifiNet`、**`MHI`**
  （快照 `evidence/upstream/site-porting-drivers.txt`）。`pcie6a` 的 `reg` 里也有独立的 `mhi` 窗口
  （`0x01bfb000`+`0x1000`）。也就是说 WCN7850 除 MMIO BAR 之外还用到 PCIe MHI 总线接口，
  这一层比 NVMe 的队列模型更重，进一步支持"存储先做"。
- `ShengUfs` 页记录 Wi-Fi 的 DMA 窗口由它提供：128 MiB @ IOVA `0x10000000`，64 × 2 MiB，独立 SMMU context bank，
  板级夹具 `scripts/check-wifi-dma.py`（快照 `evidence/upstream/site-drivers-sheng-ufs.txt`）。
  注意：该夹具在本板参照的 Yoga 基线仓库快照里**不存在**（`evidence/baseline/repo/scripts/` 只有
  `build-yoga-adreno.py`、`build-yoga-display.py`、`build-yoga-stage1-stubs.py`、`build-yoga-usb-storage.py`、
  `package.sh`），它属于 `ShengUfs` 的参考板，不是本板或 Yoga 的现成资产。

---

## 2. 门槛分解与验收信号

| 阶段 | 目标 | 成功判据（可观测） | 证明了什么 | 没证明什么 |
| --- | --- | --- | --- | --- |
| S2a | 外置 USB 根 | 内核里出现 `IOBlockStorageDevice`；SystemOS / App / Data 挂载；PID 1 | USB 传输 + 存储族 + APFS + 用户态 | 内部 NVMe、PCIe 任何部分 |
| S2b | 内部 NVMe 内容 → RAM 根 | boot loader 阶段从 EFI `EFI_BLOCK_IO` 读出三个 APFS 窗口的 SHA 与上游摘要一致；挂载成功 | 内部 NVMe 的**内容**可用、根卷链条可用 | 内核内 PCIe 通路；Data 持久化 |
| S2c-1 | PCIe link 接管 | 只读 DBI 链路状态寄存器返回 link up 且宽度 4 lane；ECAM 读 `pcie6a` 下挂设备的 vendor/device 非 `0xffff` | PCIe 主机层与链路可达 | 数据搬运正确 |
| S2c-2 | NVMe 控制器握手 | `CAP` 读回合理；`CC.EN=1` 后 `CSTS.RDY=1`；Identify Controller 数据 DMA 回读校验通过 | 队列建立 + DMA 正确（含 B3 探针） | 文件系统层 |
| S2c-3 | 内部 NVMe 作根 + Data 持久 | 内部 NVMe 的 System/AP/OS 窗口挂载；Data 写入跨重启回读一致 | 硬门槛 | 长时间稳定性、性能 |

每阶段的失败都要按 `docs/NEGATIVE_RESULTS.md` 的格式记：目标与基线 / 方法与条件 / 观测 / 结论边界 / 复测条件。

---

## 3. 从 Yoga 迁移什么、不迁移什么

可迁移（源码审查，快照 `evidence/baseline/`）：

- 存储族发布形态：`NativeUfsBlock : public IOBlockStorageDevice`，脚本 `scripts/build-yoga-usb-storage.py` 用
  `anchor = 'class NativeUfsBlock : public IOBlockStorageDevice {'` 定位并适配上游源码。NVMe 驱动应输出同样的
  `IOBlockStorageDevice` 子类，这样上层（`VerifiedRoot`、APFS、挂载）不用改。
- 一套可复用的"原生块设备"结构：`ShengUfs` 页描述的实现约束是 ≤32 条并发命令（每命令槽一条）、请求表独占一个
  write-combined 页、完成走控制器中断 + hybrid polling（先轮询 200 µs 再睡眠）、页对齐缓冲零拷贝 DMA 每命令 ≤1 MiB。
  NVMe 的队列模型不同，但"并发上限 + 单命令上限 + 轮询/中断混合"这三个参数的组织方式可直接套用
  （源码审查，快照 `evidence/upstream/site-drivers-sheng-ufs.txt`）。
- `NativeRamBlock::gate` 串行化模型：`package/yoga-usb/YogaDataOverlay.h` 注明"Serialized by NativeRamBlock::gate"。
- 写路径的容量教训（基线 device 级证据，可当参数起点）：Data journal 1 GiB 会在 219.2 s 被一次 10.7 MiB 写打穿
  （run `49200152208`），扩到 4 GiB 后 14 分钟 0 失败（run `49217737439`）；overlay 上限 512 MiB 会触发
  `0xe00002bd` 风暴（run `49110227082`），提到 1024 MiB / 2048 MiB 才干净（run `49184719601`）。
- `patches/xnu/defer-early-media-publication.patch`：媒体异步发布的时序问题在 NVMe 上很可能重现。
- **PCIe 接管层本身**：`package/yoga-wifi/YogaWifiPcie.inc` 的 `hwSetup()` / `disarm()` 结构、ATU 区间表遍历、
  DBI 链路位校验、256 字节配置头快照 + capability 链解析（含环/重叠/重复拒绝）、BAR 落窗校验、
  command 寄存器 `|6` 与回读、iMSI 编程与回读。这套结构与端点是 Wi-Fi 还是 NVMe 无关，是本板 PCIe 主机层的起点
  （源码审查，快照 `evidence/baseline/branch-pcie/`）。
- 主机测试形态：`tests/yoga-wifi-pci.py` 用 RAM 里的配置空间夹具编译上游 `src/nw_pci.c` + `include/nw_abi.h`，
  覆盖真实 PCI 注册、capability 位移、Device Control 翻译、MSI 编程与畸形输入拒绝。NVMe 侧应写对应的
  主机夹具（CAP/CC/AQA/PRP 解析），先拿到构建单测级证据。

不可迁移：

- `ShengUfs` 的 host controller、命令队列、`apps_smmu` stream ID `0x1a0` 与 UFS 的 ICE —— 完全不同的硬件。
- USB 的 512 字节逻辑扇区假设；NVMe 的 LBADS 要从 Identify 读（本板 Kingston OM8PGP41024Q-A0 的实测值待采）。
- `ShengUfs` 的 hybrid polling 参数（先轮询 200 µs 再睡眠）—— NVMe 的完成延迟特征不同，需重新调。

---

## 4. 新增待采项（回填到本文件与 `docs/HARDWARE_FACTS.md`）

| # | 项 | 方法 | 影响哪个分支 |
| --- | --- | --- | --- |
| G1 | 原厂 UEFI 是否为内部 NVMe 发布 `EFI_BLOCK_IO` | UEFI Shell `devices`、`dh`、`map -r`（需可移动 UEFI Shell，只读） | **已全量收口（2026-12-25 四跑）**：是。`NvmExpressDxe`；整盘（BlockIo2/DiskIO2/DiskInfo，型号串确认 Kingston OM8PGP41024Q-A0）+ HD1..HD4 全部句柄；SimpleFileSystem 仅 ESP——APFS 内容走 raw BlockIo；memmap 30 GiB 连续块。见 `evidence/g1/` |
| G2 | 外置启动口挂在哪个 DWC3 实例 | 实机插拔观察，或 Linux 下 `ls /sys/bus/platform/devices/` 与 `dmesg | grep -i dwc3` | B1 的 S2a（stream ID `0x1420`/`0x1460`/`0x14a0` 三选一） |
| G3 | ~~UniXNU 框架 GIC 驱动是否有 ITS~~（已不需要） | 基线用 DWC 自带 iMSI + 控制器 doorbell SPI，未经 ITS（见 B4）。仅在做多队列 MSI-X 时重开 | B4 |
| G4 | 内部 NVMe 的链路实际速率与宽度 | 实机 `lspci -vvv`（LnkSta）或 DBI 只读回读 | B5 的链路假设 |
| G5 | NVMe 识别参数 | NSID、`nn`、LBA 数、LBADS、MQES、NCQR、是否支持 MSI-X | S2c-2/S2c-3 参数 |
| G6 | `pcie_smmu` 是否已被固件配成 identity | §5 P1 探针（先看 DMA 是否按物理地址命中） | B3 是否成立 |
| G7 | 本板 NVMe 端点的 PCI 身份与 ACPI 路径 | **已采集（2026-12-24，单轮实机）**：`Win32_DiskDrive` 反查 `PNPDeviceID` + `DEVPKEY_Device_Parent` 父链（不能用 `*NVMe*` 名称过滤）。结果在 `evidence/pci_topology.csv` | B5 的 segment/bus/dev/fn/RID 与身份校验：身份、根端口、根复合体实例 6 已得；bus 号待 IORT |
| G8 | 本板 ACPI IORT 里的 SMMUv3 描述与存储 stream ID | ~~Linux `acpidump`~~（机主确认不可行）、~~WMI `Win32_ACPITable`~~（本机无此类，负结果第 15 条）→ 管理员 PowerShell 运行 `tools/dump_acpi_windows.ps1`（kernel32 `EnumSystemFirmwareTables` + `GetSystemFirmwareTable`）导出 `IORT.bin`，Mac 端 `python3 tools/iort_dump.py` 解析后按规范逐字段复核。首跑 `ENUM_FAILED err=1` 已定位为脚本 provider 字节序拼错（已修，见负结果第 15 条补充）；**2026-12-25 已导出并解析** | **已收口（2026-12-25）**：SID=(segment<<16)|RID，storage SID=`0x60100`；`pcie_smmu=0x15400000` 以 named component 下发（OS 视角归 OS）。见 `docs/ACPI_TABLES.md`；行为闭环仍待 P1 探针 |
| G9 | 本板 UEFI 是否已把 `pcie6a` 训练好并配了 config 类型 ATU | 第一轮实机只读回读：按 B5 的校验序列逐项记录（不过就拒绝，不写） | B5 走接管还是走完整上电 |

## 5. 第一轮实机要跑的探针（P1）

前提：已按 §1 B5 的只读校验序列确认可以接管（时钟/电源校验过、DBI `0x80` bit29 置位、config 类型 ATU 区间存在），
枚举到设备，`CC.EN=1` 成功（S2c-2 的前半）。

1. 在低端物理 DRAM（< 4 GiB）里用已验证的普通分配路径取一个 4 KiB 缓冲，填 `0xA5` 重复加尾部计数器。
2. 构造一个 NVMe Read（LBA 0）命令，PRP1 直接写这个**物理地址**，轮询完成队列。
3. 完成状态 = 0 且 CPU 回读缓冲区内容变化且与 LBA 0 的引导/分区签名一致 → 固件已把 PCIe DMA 配成 identity，
   B3 采纳项升到单轮实机，第一版不需要自研 SMMU 映射。
4. 完成但内容不变 / 报内部错误 → `pcie_smmu` 在翻译或端点被隔离。此时**只读** `pcie_smmu`（按 mainline 基址
   `0x15400000`）的 GR0 / IDR / GFSR 与 context bank 状态，记录能否访问、有无 fault 事件；
   可访问则按 `ArmSmmu4K` 的形态配一个 context bank（stream ID 取 G8 的实测值，不照抄 `0x60100`）后重跑探针；
   不可访问则停止，退回 §1 B1 的 S2b，并把这次观测按负结果格式记录。

## 6. 数据安全边界（必须机主单独授权）

- 基线约定"禁止操作内部 NVMe、Disk 0 的原始设备、分区和 Windows 引导项"（`evidence/baseline/repo/AGENTS.md`）。
  本板硬门槛恰恰要求内部 NVMe 作根卷，二者冲突。
- 因此：S2c-1、S2c-2 与 P1 探针全部按**只读**设计（读 LBA 0、读 Identify，不写盘）。
  挂载阶段先只读挂载。任何分区改动、格式化、写根卷之前，需要机主对具体分区与操作类型的显式授权，并先有完整备份。
- 未授权前，S2c 的写路径只能在构建单测与 QEMU/主机仿真层面验证。

---

## 7. 本轮决定与执行顺序（2026-12-24 第三轮，机主确认）

| # | 决定 | 内容 | 性质 |
| --- | --- | --- | --- |
| D1 | 下一轮先做取证，不先写代码 | 第一批 G7（NVMe 的 PCI 身份与 ACPI 根端口路径）+ G8（本板 ACPI IORT 的 SMMUv3 与存储 stream ID）。理由：这两项决定 `pcie6a` 的 segment/bus/dev/fn/RID 与 PRP/DMA 模型，先写代码等于把未定值写死再返工 | 已由机主确认 |
| D2 | S2b 保留为常规台阶 | S2a → S2b → S2c 三步都执行；S2b 不是仅在 P1 探针失败时启用的退路。连带把 G1（UEFI 是否发布 `EFI_BLOCK_IO`）升为 S2b 前置，排第二批 | 已由机主确认（与本助手建议不同，按机主选择记录） |
| D3 | 取证路线改走 Windows 管理员侧 | 机主确认：本设备没有可用 Linux，也不做自制可启动介质。C 组与"Linux `acpidump`"路线全部作废。首版替代方案（WMI `Win32_ACPITable`）在本机实跑失败（无效类，`0x80041010`），已改为 kernel32 `EnumSystemFirmwareTables` + `GetSystemFirmwareTable`，脚本 `tools/dump_acpi_windows.ps1`，Mac 端用 `tools/iort_dump.py` 离线解析。WSL2 不采用：它运行在轻量虚拟机里，`/sys/firmware/acpi/tables` 是虚拟机自身的 ACPI 而非宿主机固件表（未实测，属路线判断）。见负结果第 15 条 | 已由机主确认（环境约束）+ 方法已更正 |
| D4 | S2b 的 `EFI_BLOCK_IO` 读取放在 **loader 阶段**（2026-12-25） | 回答 2026-12-24 遗留的开放问题。loader 侧合同（**G1 前提已于 2026-12-25 验证**——固件按 GPT 分区发布 BlockIo、NSID=1；以下机制中"枚举句柄/设备路径匹配"已属固件观测级，其余仍为设计推断）：枚举支持 `EFI_BLOCK_IO` 的句柄→按设备路径或分区 GUID 匹配内部 NVMe（根复合体实例 6、dev0 fn0，见 G7/MCFG seg6/DSDT PCI6）→按 `evidence/partitions.csv` 只暂存启动所需字节区间→拷入 `EfiRuntimeServicesData` 连续 RAM 缓冲（跨 `ExitBootServices` 存活）→以 RamBlock 描述（base/size/block size）交给内核；内核在 S2c 前不承担存储职责。验收：内核挂载该 RAM 根，暂存区间两侧 SHA-256 一致。完整表述见 `porting.toml` storage findings。**接口草案已起草（2026-12-25）**：`docs/S2B_RAMBLOCK_INTERFACE.md`（Draft；含设备定位硬规则、ADT `/chosen/memory-map` 槽交接、RbHeader/RbDescriptor 结构、FULL/PARTIAL 暂存模式、缓冲策略与验收表）。**同日经组件源码审查（`UniXNU/RamBlock` @ `847e7207…`）定稿 A/B 双通道**：A=原生 `PackedRAMDisk` 槽 + DBRDISK1 packed blob（≤256 MiB，零新增内核代码，Data 种子直接可用，验收钩子 `native_ram_block_seed_sha256`）；B=自定义窗口交接块（根卷超上限时；需本板适配类，仍属设计推断）。**四跑补充输入（固件观测级）**：整盘句柄支持 BlockIo2/DiskIO2（64 位/对齐 IO）；`SimpleFileSystem` 仅 ESP 发布——APFS/NTFS 内容必须 raw BlockIo；memmap 有 30 GiB 连续块（高地址段）与 445 MiB 低地址块，暂存缓冲按设计推断先试 ≤4 GiB 连续块；`StorageSecurityCommand`（擦除类）列红线绝不触碰 | 已由机主确认 |

第二批：G1（可移动 UEFI Shell 的 `devices`/`dh`/`map -r`）。第三批：G2、G9 与 P1 探针（第一轮实机）。
对内部 NVMe 的写授权（S2c 的挂载写与 Data 持久化）仍需单独、显式的批准并先完成备份；只读阶段不需要。
