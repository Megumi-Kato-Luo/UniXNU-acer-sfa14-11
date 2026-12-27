# 本板 ACPI 固件表分析（2026-12-25）

来源：目标机（BIOS 1.00，`QCOM - 8380`）经 `tools/dump_acpi_windows.ps1`（kernel32 `GetSystemFirmwareTable`，provider `'ACPI'`）
导出的表，归档在 `evidence/acpi/`（首跑 14 张；2026-12-25 补充直取 DSDT 后共 15 张），逐文件字节数与 SHA-256 见 `evidence/provenance.csv`。
MSDM 是许可证凭据表，导出副本已删除、内容未读取、不重新导入。

证据等级：这是对**本板固件真实下发数据**的解析（单轮导出 + 离线解码），比 mainline DT 参考值高一档；
但"XNU 实机行为"仍未发生，所有结论仍以 P1 探针为最终判定。

## 1. IORT（29 个节点，creator `QCOM QCOMEDK2`）

节点遍历布局（本板实测）：表头 36 字节 + `node_count`(u32)@36 + 12 字节（首节点偏移=48）；
节点头 16 字节：type u8@0、length u24@1、revision u8@4、保留@5..7、id u64@8；ID mapping 记录 20 字节。
`tools/iort_dump.py` 的初版把节点头读成三个 u32，是错的；本次人工遍历才是下面结论的基础（工具待修）。

| 节点 | 内容 | 解读 |
| --- | --- | --- |
| node0 @48 | 传统 SMMU 节点（type 3），base `0x15000000`，span `0x100000`，model `3` | 即 `apps_smmu`；节点很长（844 B，含 context 中断数组），服务 USB/SPI/UART 等片上外设 |
| node1 @892 | 传统 SMMU 节点，base `0x3da0000` | 即 `adreno_smmu`。与 mainline `gpu@3d00000`/`adreno_smmu@3da0000` 一致——**GPU SMMU 基址现在有了本板固件级证据**（不再是 DT 参考值） |
| node2..9 @1168..1615 | 8 个 PCI root complex（type 2），每段一个，字段里有 segment 0..7 | 本板 PCIe 控制器在 ACPI 里的全集；MCFG 的 8 个 ECAM 段与之对应 |
| node10..26 | 14 个 ITS group（type 1），大小 81..941 字节不等 | 其中一个含 ASCII `\_SB.GPU0` 路径——GPU 的 MSI/ITS 描述。与 mainline `gic_its@17040000` 的存在性一致 |
| node27 @5173 | named component（type 4），token `0x15400000` | **`pcie_smmu` 以 named component 形式下发给操作系统**：ACPI 视角它归 OS 驱动所有，不是 mainline DT 里 `status="reserved"`（Gunyah）那种表述 |
| node28 @5261 | type 0，len 24 的最小节点 | 残桩，未解读 |

**RC → SMMU 的 ID mapping（本板存储 SID 的关键）**：每个 RC 节点在 `node+40` 起有一组映射记录：
覆盖 RID 空间 `0xffff`、目标引用 `0x1435`（= node27 named component，token `0x15400000` = `pcie_smmu`）、
输出基值 `segment << 16`（segment 5 → `0x50000`，segment 6 → `0x60100` 的段基 `0x60000`）。
即 **SID = (segment << 16) | RID**。记录是 16 字节的厂商用布局，不是 ACPI 规范的 20 字节字段序——
语义由 8 个节点互相一致 + 与基线 IORT 研究值独立吻合推出，标注为"固件表解析 + 一致性推断"。

对上 G7：NVMe 在根复合体实例 6（segment 6）下 dev 0 fn 0，若 bus=1，则 RID=`0x100`，
**本板 storage SID = `0x60100`——与基线 Yoga 的 IORT 研究值完全一致**（此前是猜想，现在升到固件表级证据，
仍待 P1 探针做行为闭环）。

## 2. MCFG（8 个 ECAM 段）

| segment | ECAM base | bus 范围 | 对应 |
| --- | --- | --- | --- |
| 0 | `0x400000000` | 0-255 | |
| 1 | `0x500000000` | 0-255 | |
| 2 | `0x6000000000` | 0-255 | |
| 3 | `0x740000000` | 0-1 | |
| 4 | `0x7c000000` | 0-1 | Wi-Fi（WCN7850，`17cb:1107`） |
| 5 | `0x7e000000` | 0-1 | |
| 6 | `0x70000000` | 0-1 | **NVMe（`2646:501b`）** |
| 7 | `0x74000000` | 0-1 | |

segment 6 bus 1 device 0 function 0 的 ECAM 地址 = `0x70000000 + (1 << 20)` = **`0x70100000`**，
与 mainline `hamoa.dtsi` 的 config 窗口数值一致；DT 侧 `dbi=0x70000000` 与 ACPI 侧 segment 6 ECAM 起点同址不矛盾
（DT 描述 iATU 资源区，ACPI 描述 ECAM；同一物理地址窗口，用途随启动路径定义）。
PCIe 接管层的第一次 config 读应走 MCFG 的 ECAM 基址，而不是照抄 DT 的资源表。

## 3. MADT / APIC（rev 5）

- 12 × GICC（cpuif 0..11）——**12 核的固件级证据**（与 `hamoa-oryon-smp.patch` 的 12 槽一致）。
- GICD @ `0x17000000`，version 4，ITS GSIV 字段为 0。
- **1 个 GITS（ITS）@ `0x17040000`**——与 mainline `gic_its@17040000` 地址一致：本板固件的 ACPI 模型里 ITS 是存在的，
  B4 的"最终走 ITS+MSI-X"有固件基础；门槛阶段顺序（轮询 → iMSI+doorbell → ITS）不变。
- **没有 GICR 条目**：XNU 侧 GIC 初始化需要的 redistributor 区间（`0x17080000 + 0x300000`，12 个 stride `0x40000`）
  在 ACPI 里拿不到，必须从板级 DTS/ADT 自带——本板 DTS 已按基线写了，保持。

## 4. GTDT / SPCR / DBG2 / PPTT / SDEV / TPM2

- GTDT：4 个通用定时器帧（GSIV `0x1a/0x1b/0x1d/0x1e`，flags 4）；watchdog 帧全零（固件未配通用看门狗）。
  CntFreqBase=`0xFFFFFFFF`（未指定）。**实机判定（2026-12-27，S2bStage round-35 直导）：CNTFRQ_EL0 = 19,200,000 Hz**
  （`evidence/raw/S2B_R35_CNTFRQ_DIRECT_2026-12-27.jpg`，sha256 ba48ca30ebd8e5dffbcec9fccddea9a9525ce163d8cadddcb75f3314871cf8a4）。
  本板硬件时基=19.2 MHz 坐实；boot-arg `timebase-hz=24000000` 是基线同 SoC 的实测性能覆盖，二者关系见 F1 定案。
- SPCR：控制台描述存在；具体 GAS 留到控制台工作再解。
- DBG2：7 个调试设备，第一个命名 `\_SB.UARD`（UART）——后续 kernel 日志通道候选。
- PPTT（rev 1）：结构上可辨 3 个 cluster 级节点 + 12 个处理器节点（含 cache 引用），与 12 核 3 簇一致；
  逐字段解码留待调度调优阶段。**F2 的又一佐证**。
- SDEV：安全设备 `\_SB.SISP` + `QCOM0CCC`，内存 `0xa0cca0` size `0x40`——与 SIPP 安全处理有关，
  与启动/存储门槛间接相关，先登记。
- TPM2：存在（84 B 描述符）。

## 5. 未解与待办

- CSRT（47 KB，微软私有布局）、BGRT、FPDT、UEFI、FACP：本轮不解。
- IORT 的 14 个 ITS group 与 8 个 RC 的精确对应（每段 doorbell SPI 列表）：解到能用即可，
  B4 先按"轮询 + iMSI"走，不阻塞。
- `iort_dump.py` 需要按 §1 的正确节点头布局重写输出（本轮用一次性脚本人工遍历）。
- P1 探针（DMA identity 判定）仍是 B3 的行为闭环，未变。
- ~~DSDT 缺失~~ **已收口（同日补充轮）**：枚举清单确实不含 DSDT（与"XSDT 不列 DSDT、由 FACP 引用"的 spec 推断一致），
  但脚本改直取后 `GetSystemFirmwareTable('ACPI','DSDT')` 成功落盘 226,864 B。解析见 §6；A4 收口，F4 见 §6 与 `board/i2c-map.md`。

## 6. DSDT（2026-12-25 直取成功，A4/F4 的主数据源）

`evidence/acpi/DSDT.bin`：rev 2，226,864 B（头部长度域闭合、checksum 归零），OEM `QCOMM` / `SDM8380` / rev 3，
Creator `MSFT` 0x05000000——高通 EDK2 固件、微软 ASL 工具链生成。反编译：`evidence/dsdt/dsdt.dsl`
（iasl 20261217，本机源码构建），237 个 Scope/Device 块、`_SB` 下 154 个直接子设备、183 个 `_HID`。

**与既有证据的互锁**：

- `PCI0..PCI7`：`_HID EisaId("PNP0A08")`、`_UID 0..7`——与 G7 的 `ACPI\PNP0A08\6`（NVMe 所在根复合体实例 6）和 MCFG 8 段一一对上。
- `GPU0`（无 `_HID`、`_UID 0`、带中断子项）——即 IORT ITS group 里的 `\_SB.GPU0` 路径名。
- `UARD`（`QCOM0C16`、`_UID 0x16`、GSIV `0x34d`）——与 SPCR/DBG2 控制台 `\_SB.UARD` 对上；`UR15` 同型 `_UID 0x0F`。
- I2C 控制器 7 个（`QCOM0C10`，`_UID` 1/2/4/5/6/8/9）：`_STR` 直接给出 QUP 层级（`QUP_0_SE_0..SE_7`、`QUP_1_SE_0`），
  MMIO `0xb80000+SE*0x4000`（QuP1 为 `0xa80000`）。与 mainline `x1e80100.dtsi`（`v6.17`＝`6063257da111c7639d020c5f15bfb37fb839d8b6`）
  的 `i2c0..i2c23` 标签按 **GSIV=SPI+32** 全部对位 ⇒ **Windows `_UID` = 全局 SE + 1 = mainline 标签 + 1**，
  "没有 0 号总线"由此解释（编号起点差异，非硬件差异）。缺的 UID 3/7 恰是固件未下发的 SE2/SE6。完整表在 `board/i2c-map.md`。
- 输入侧 HID：`TCPD`（`QTEC0002`，**`_CID PNP0C50`**＝HID-over-I2C）@I2C1 **0x2C**、`ECKB`（`QTEC0001`、PNP0C50）@I2C1 **0x3A**，
  均带 `GpioInt (Edge, ActiveLow, ExclusiveAndWake, PullUp)`→`GIO0`，引脚列表 `0x0380`/`0x0180`（**编码规则未定**，见 i2c-map）。
  与 acer 社区 DTS 的 `&i2c0 touchpad@2c / keyboard@3a`、400 kHz 完全一致——两套独立来源互证。
- GPIO：`GIO0`（`QCOM0C0C`，MMIO `0xf100000`＝TLMM）、`QGP0/1/2`（`QCOM0C88`，`0xb04000`/`0xa04000`/`0x804000`）。
- S2a（外置 USB 根）相关：`URS0/1/2`（`QCOM0C8B/0C8C/0D07`）、`USB3/USB4`（`QCOM0D08/0D09`）；
  其他：`LID0`（`PNP0C0D` 盖开关）、`WPSS`（GSIV `0x37d`，Wi-Fi 子系统）、`SISP`（`QCOM0CCC`，与 SDEV 对上）、
  `NSPM`（QCOM0D0A）在 I2C6 上有 0x76 消费者、`SAR1/2`@I2C6 0x28/0x2C、`UCS0` 0x08@I2C2/4/8、
  PMIC 走 `ABD`（`QCOM0427`）与 `IC12` 虚拟总线。`UFS0`（`QCOM24A5`）存在但本板无 UFS 盘——固件通用性使然，不影响存储门槛。

证据等级 **[F] 固件表解析**；DTS 中断脚归属（tlmm 3/67 为社区取值）与 GpioInt 编码仍待第一轮实机。
补充轮的 MSDM 残留（10:01 mtime，旧脚本产物）同样已删、未读；14 张旧表与重跑清单逐字节一致（哈希见 provenance）。
