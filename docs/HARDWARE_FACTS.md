# 硬件事实（按功能块）

采集时间 2026-12-23（Windows 侧单轮观测）与 2026-12-24（Mac 端源码复核）。Windows 侧观测不等于 XNU 实机通过；源码审查不等于实机通过。
基线引用：`ccmd16/UniXNU-yoga-slim7x` main HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5`（2026-12-18），用于结构对照，不作为本板事实来源。
上游外部引用一律用 `组织/仓库` + 完整 SHA + 仓库相对路径；快照与哈希见 `evidence/provenance.csv`。

## 1. SoC 与 CPU

| 项 | 事实 | 证据类型 | 来源 |
| --- | --- | --- | --- |
| SoC | Snapdragon X Elite X1E-78-100，Windows 设备名 `Snapdragon(R) X Elite - X1E78100 - Qualcomm(R) Oryon(TM) CPU` | 单轮实机（Windows 侧观测） | `evidence/devices.csv` |
| 内存 | 31.3 GiB 可用（标称 32 GB） | 单轮实机（Windows 侧观测） | `evidence/devices.csv` |
| 基线适配 | 基线板 `soc_source = "sm8750"`，`chip-id = 0x43050c01` | 源码审查 | `ccmd16/UniXNU-yoga-slim7x` board.toml（上方 HEAD） |
| GPU 字段核对 | `gpu-base 0x03d00000` / `size 0x40000`、`gmu-base 0x03d6a000`、`smmu-base 0x03da0000`、`gpucc-base 0x03d90000` 与 mainline `hamoa.dtsi` 的 `gpu@3d00000`、`gmu@3d6a000`、`adreno_smmu@3da0000`、`gpucc@3d90000` 一致；`gpu-spi = 300` 与 `interrupts = <GIC_SPI 300 ...>` 一致；三个 `sid`（0 / 1 / 5）与 `iommus` 的 `<&adreno_smmu 0 0x0>`、`<&adreno_smmu 1 0x0>`、GMU 的 `<&adreno_smmu 5 0x0>` 一致 | 源码审查（mainline，非本板实机） | `torvalds/linux` `204d9a62039b78714199e4e77b03d07618af1f3e`，`arch/arm64/boot/dts/qcom/hamoa.dtsi`（快照 `evidence/upstream/hamoa.dtsi`） |
| `hfi-spi` 与 `gmu-spi` | 基线值 304 / 305。mainline `hamoa.dtsi` 的 GMU 节点只给 `interrupt-names = "hfi", "gmu"`，未给出可用于对照的具体 SPI 号 | 设计推断，未验证 | `ccmd16/UniXNU-yoga-slim7x` board.toml；`evidence/upstream/hamoa.dtsi` |
| 时间基准 | mainline `qcom.yaml` 与基线 README 记 19.2 MHz ARM Generic Timer（基线 DTS `timebase-frequency = <19200000>`），但基线 `board.toml` 的 `kernel_args` 传 `timebase-hz=24000000` | 源码审查（二者不一致，需判定） | `ccmd16/UniXNU-yoga-slim7x` `dts/yoga_slim7x.dts` 与 `board.toml` |
| CPU 拓扑 | 基线 DTS 为 12 核 3 簇（`reg` 前缀 `0x0` / `0x10000` / `0x20000`）。基线补丁 `patches/xnu/hamoa-oryon-smp.patch` 把 `MAX_CPUS` 8/2 改为 12/3，加 `HAS_CLUSTER 1` 与 `NO_CPU_OVRD 1`，CPU_ID 取 Aff1、CLUSTER_ID 取 Aff2；`patches/armcpu/hamoa-12-cpu.patch` 把 ArmCpu 按 12 槽 sizing 并保留完整 MPIDR 亲和掩码 `0xff00ffffff`。被复用的 sm8750 feed 按 8 核 2 簇，但本板走 hamoa 补丁，F2 收口 | 源码审查（基线补丁全文读取） | `ccmd16/UniXNU-yoga-slim7x` `patches/xnu/hamoa-oryon-smp.patch`、`patches/armcpu/hamoa-12-cpu.patch`（快照 `evidence/baseline/repo/`） |
| CPU 拓扑与 GIC（固件表佐证，2026-12-25） | MADT：12 × GICC（cpuif 0..11）、GICD `0x17000000`（version 4）、**一个 ITS @ `0x17040000`**、无 GICR 条目（redistributor 区间须板级 DTS 自带）；PPTT：3 个 cluster 节点 + 12 个处理器节点 | 固件表解析 | `evidence/acpi/APIC.bin`、`evidence/acpi/PPTT.bin`、`docs/ACPI_TABLES.md` §3-4 |
| 时间基准（F1 收口） | mainline 与基线 README 记 19.2 MHz（基线 DTS `timebase-frequency = <19200000>`，`tools/pack-stage1-esp.py` 默认传 `timebase-hz=19200000`）；基线另加 `timebase-hz=24000000` + `timebase-user=1`，是它自己板上的实测性能选择（run `49096094217`：launchd→WindowServer 由 143 s 降到 24.0 s），不是硬件值。两条路径不同，不构成矛盾。本板按 19.2 MHz 记，24 MHz 仅在 A/B 复测时启用 | 源码审查（含基线实机证据） | `ccmd16/UniXNU-yoga-slim7x` `tools/pack-stage1-esp.py`、`porting.toml` |
| GPU 页表模式（F3） | `NativeMetal` 文档列两种模式：16 KiB CPU + 4 KiB GPU 混合（`sheng` 默认）与 4 KiB CPU + 4 KiB GPU 可选。本板是 4 KiB，落在可选模式，不涉及 16 KiB 展开 | 源码审查 | `https://unixnu.com/drivers/native-metal` |
| GPU 适用范围（F3） | `NativeMetal` 驱动页把目标 GPU 写为 Adreno 740（`chip_id 0x43050a01`，SM8550）；仓库 README 写 "740/750"。本板是 X1-85（`0x43050c01`），基线按 A7xx 走 `Adreno740` 并嵌入 gen70500 GMU/SQE 固件字节。LLM-Docs 硬件契约的芯片常量（GMEM 3 MiB @ `0x1000000`、`ubwc_version 4`、`highest_bank_bit 16`、`ubwc_swizzle 6`、`macrotile_mode 1`、线性对齐 256 B / 512 B、DPU 9.0）均为 SM8550 实测值，需为 X1-85 重新推导 | 源码审查，未实机 | `https://unixnu.com/drivers/native-metal`；`native-metal/README.md`；基线 `porting.toml` |
| 存储实现缺口（F5） | 目录中"存储与根"能力的实现是 `ShengUfs`、`RamBlock`、`VirtioMmioBlock`、`VerifiedRoot`，**没有 PCIe NVMe 实现**。`ShengUfs` 对应基线板的 UFS，本板是 M.2 PCIe NVMe，硬门槛（内部 NVMe 作根卷）没有现成驱动路径 | 源码审查（目录检索无结果） | `https://unixnu.com/porting/drivers` |
| 输入与亮度实现（F5） | 输入能力由 `ShengHidInput` + `GeniI2c` 提供；亮度能力由 `GeniI2c` + `ShengBacklight`（DSE/ADM）与 `DisplayTimingProbe` 提供。基线记录外部 USB HID 在 `QcomDwc3` 激活后经 `AppleUSBXHCI`/`IOUSBHostHIDDevice` 可用（Stage 2），I2C-HID 排在 Stage 4 | 源码审查 | `https://unixnu.com/porting/drivers`；基线 `porting.toml` input area |

逐节点待核：`hfi-spi`、`gmu-spi` 的实际 SPI 号，以及本板是否使用与 `hamoa.dtsi` 相同的 `gpu`/`gmu`/`smmu` 窗口。当前为源码审查（mainline 一致）+ 未实机。

## 2. 存储与分区

| 项 | 事实 | 证据类型 | 来源 |
| --- | --- | --- | --- |
| 盘 | Kingston OM8PGP41024Q-A0，1024209543168 字节，4 分区 | 单轮实机（Windows 侧观测） | `evidence/partitions.csv` |
| 分区 1 | Recovery，1073741824 字节，偏移 1048576，隐藏 | 单轮实机（Windows 侧观测） | `evidence/partitions.csv` |
| 分区 2 | System（ESP），272629760 字节，隐藏 | 单轮实机（Windows 侧观测） | `evidence/partitions.csv` |
| 分区 3 | Basic，808113405952 字节 | 单轮实机（Windows 侧观测） | `evidence/partitions.csv` |
| 分区 4 | Basic，214747316224 字节，数据卷 | 单轮实机（Windows 侧观测） | `evidence/partitions.csv` |
| NVMe 控制器归属 | mainline acer 文件把 NVMe 挂在 `&pcie6a`，`vddpe-3v3-supply = <&vreg_nvme>`，`pcie6a_port0` 复位 GPIO 152、唤醒 GPIO 154；`nvme_reg_en` 用 gpio18 | 源码审查（社区派生文件，未实机） | `torvalds/linux` `7bde0047368525887368ddf112ab590d2da6ea45`，`arch/arm64/boot/dts/qcom/x1e78100-acer-sfa14-11.dts`（快照 `evidence/upstream/x1e78100-acer-sfa14-11.dts`） |
| `pcie6a` 主机窗口 | `reg`：PARF `0x01bf8000`+`0x3000`、DBI `0x70000000`+`0xf20`、ELBI `0x70000f40`+`0xa8`、ATU `0x70001000`+`0x1000`、CONFIG `0x70100000`+`0x100000`、MHI `0x01bfb000`+`0x1000`；`ranges`：IO `0x70200000`+`0x100000`、MEM32 `0x70300000`+`0x3d00000`；`linux,pci-domain 6`、`num-lanes 4`、`status = "disabled"` | 源码审查（mainline，非本板实机） | `torvalds/linux` `204d9a62039b78714199e4e77b03d07618af1f3e`，`arch/arm64/boot/dts/qcom/hamoa.dtsi` 第 3430 行起（快照 `evidence/upstream/hamoa.dtsi`） |
| PCIe 时钟与电源 | 七个 GCC 时钟（`aux`/`cfg`/`bus_master`/`bus_slave`/`slave_q2a`/`noc_aggr`/`cnoc_sf_axi`，`assigned-clock-rates = <19200000>`）；复位 `GCC_PCIE_6A_BCR`、`GCC_PCIE_6A_LINK_DOWN_BCR`；电源域 `GCC_PCIE_6A_GDSC`；PHY `phy@1bfc000`（`qcom,x1e80100-qmp-gen4x4-pcie-phy`，另需 `GCC_PCIE_6_PHY_GDSC`，RCHNG 100 MHz，`qcom,4ln-config-sel = <&tcsr 0x1a000 0>`，供电 `vreg_l1d_0p8`/`vreg_l2j_1p2`） | 源码审查 | 同上，`pcie6a` 与 `pcie6a_phy` 节点 |
| PCIe DMA 与 SMMU（冲突证据） | mainline DT 侧：`pcie6a` 无 `iommus` 且 `dma-coherent`；`pcie_smmu: iommu@15400000` 标 `status = "reserved" /* Controlled by Gunyah */` 且无引用。基线 IORT 侧：Wi-Fi SID `0x40100` 与 storage SID `0x60100` 挂在同一个 SMMUv3，"Coherency alone does not establish identity DMA"，默认 32 位 DMA 掩码。本板走 UEFI+ACPI，按后者规划 | 源码审查（两条互相冲突，见负结果第 13 条） | `evidence/upstream/hamoa.dtsi`；`ccmd16/UniXNU-yoga-slim7x` 分支 `feat/yoga83ed-tlmm-dpu-smmu` `30d22317dbf32214f923440cdd8494c687544c38`，`docs/yoga-wifi-pci.md`（快照 `evidence/baseline/branch-pcie/`） |
| 本板 IORT 实测（2026-12-25） | 29 节点：8 个 PCI RC（segment 0..7），每个 RC 的 ID mapping 把整段 RID（`0xffff`）映射到 named component（token `0x15400000` = `pcie_smmu`），输出基值 `segment<<16` ⇒ **SID=(segment<<16)|RID，NVMe（seg6，dev0fn0，bus 推 1）SID=`0x60100`**，与基线研究值一致；另有 2 个传统 SMMU 节点（base `0x15000000`/span `0x100000`/model 3；base `0x3da0000`）与 14 个 ITS group。映射记录是 16 字节厂商布局（非规范 20 字节），语义由 8 节点互证 | 固件表解析（单轮导出，离线解码） | `evidence/acpi/IORT.bin`、`docs/ACPI_TABLES.md` §1 |
| 本板 MCFG 实测（2026-12-25） | 8 个 ECAM 段；segment 6 = `0x70000000` bus0-1 ⇒ NVMe(bus1 dev0 fn0) config 空间在 **`0x70100000`**；segment 4 = `0x7c000000`（Wi-Fi） | 固件表解析 | `evidence/acpi/MCFG.bin`、`docs/ACPI_TABLES.md` §2 |
| PCIe 中断（本板 `pcie6a`） | `msi-map = <0x0 &gic_its 0xe0000 0x10000>`，ITS 在 `0x17040000`；控制器 doorbell SPI 773/774/837–842 与 global SPI 672；legacy `interrupt-map` INTA-D = SPI 843/844/845/772。基线的实际投递走 DWC iMSI（DBI `0x820`/`0x824`/`0x828`/`0x82c`/`0x830`），不用 ITS，且其板上实机收到过 MSI（run #151 "mask 31, MSI 98"） | 源码审查 | 同上 |
| 对照：其他 DMA 用户 | `ufs` 在 `apps_smmu` sid `0x1a0`；USB DWC3 三实例在 `apps_smmu` sid `0x1420`（`usb_1_ss0`）、`0x1460`（`usb_1_ss1`）、`0x14a0`（`usb_1_ss2`），都 `dma-coherent`。基线 USB 的 nub 已携带 "APPS SMMU base, SID 0x1420, IOVA and arena size" | 源码审查 | `evidence/upstream/hamoa.dtsi`；基线分支 `porting.toml` |
| 内部 NVMe 适配状态 | 基线 main 与全部 35 个 ref 都没有 NVMe 块设备实现；main 里三处 NVMe 文本语义都是"不要改动内部 NVMe"。基线的 PCIe 代码在未合并分支上，针对 `pcie4` 的 WCN7850 | 源码审查（见负结果第 14 条） | `ccmd16/UniXNU-yoga-slim7x` main `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5` 与分支 `feat/yoga83ed-tlmm-dpu-smmu` |
| NVMe 端点身份（G7，本板实测） | 控制器 `PCI\VEN_2646&DEV_501B&SUBSYS_501B2646&REV_00`（"Standard NVM Express Controller"；0x2646 = Kingston Technology，外部 Linux 探针同款型号也报 `2646:501b`），实例尾 `0&0000`（device 0 function 0） | 单轮实机（Windows 侧观测，2026-12-24） | `evidence/pci_topology.csv`（派生自 `evidence/raw/G7.rtf`，序列号已脱敏） |
| 本板 PCIe 拓扑（G7） | 恰好两个根端口（都 `PCI\VEN_17CB&DEV_0111`）：一个挂 NVMe，另一个挂 Wi-Fi `PCI\VEN_17CB&DEV_1107`。NVMe 链上溯 `ACPI\PNP0A08\6`——根复合体实例号 6，与 mainline `linux,pci-domain = <6>`（`pcie6a`）吻合，属佐证非 IORT 事实。`DEVPKEY_Device_PhysicalDeviceLocation` 返回 Empty；bus 号 Windows 不给出（推断 1） | 单轮实机（Windows 侧观测，2026-12-24） | 同上 |

方案与门槛分解在 `docs/NVME_PCIE_PLAN.md`。

缺失：各分区内容未知。ESP 内容读取被拒（需管理员）。Stage 1-2 期间保留分区 3 与 4。根卷走内部 NVMe 需要实机确认 PCIe 枚举与复位时序。

## 3. 显示

| 项 | 事实 | 证据类型 | 来源 |
| --- | --- | --- | --- |
| 面板 | 厂商 BOE，型号 0A92，ACPI 实例路径 `DISPLAY\BOE0A92` | 单轮实机（Windows 侧观测） | WMI `WmiMonitorID` |
| 物理尺寸 | 30 cm x 19 cm | 单轮实机（Windows 侧观测） | WMI `WmiMonitorBasicDisplayParams` |
| 分辨率与刷新率 | 2560x1600 @ 120 Hz | 既有记录，本轮未验证 | 历史项目记录，当前版本待验证 |
| 显示链路 | mainline acer 文件走 `&mdss_dp3` + `edp-panel`（无型号），`backlight` 为 `pwm-backlight`，`pwms = <&pm8550_pwm 3 500000>`，`enable-gpios = <&pmc8380_3_gpios 4>`，背光供电 `VBL9` 3.6 V（`pmc8380_3_gpios 10`），面板供电 `vreg_edp_3p3` | 源码审查（社区派生文件，未实机） | `torvalds/linux` `7bde0047368525887368ddf112ab590d2da6ea45` |
| 与 T14s 的差异 | T14s 的背光用 `&pmk8550_pwm` 通道 0；acer 文件用 `&pm8550_pwm` 通道 3。这是 acer 文件的专属差异之一，也是"复制后改动"的落点 | 源码审查 | `evidence/upstream/x1e78100-lenovo-thinkpad-t14s.dtsi` 与 acer 文件逐行比对 |

逐节点待核：DPU 层与面板初始化序列、实际 PWM 控制器与通道、120 Hz 节拍、EDID 全量。当前为设计推断，未验证。

## 4. 输入（I2C-HID）

| 项 | 事实 | 证据类型 | 来源 |
| --- | --- | --- | --- |
| 键盘 | ACPI 节点 `QTEC0001`，_UID 3，COL01 为 HID Keyboard Device | 单轮实机（Windows 侧观测） | `evidence/i2c_hid.csv` |
| 触控板 | ACPI 节点 `QTEC0002`，_UID 3，COL01 HID 鼠标，COL02 触摸板 | 单轮实机（Windows 侧观测） | `evidence/i2c_hid.csv` |
| I2C 总线节点 | `ACPI\QCOM0C10` 枚举出 _UID 1, 2, 4, 5, 6, 8, 9，共 7 条 | 单轮实机（Windows 侧观测） | `evidence/i2c_hid.csv` |
| 寄存器参数 | 两个节点相同：`CommandRegister = 34`、`DeviceResetNotificationEnabled = 1`、`EnhancedPowerManagementEnabled = 1`、`FirmwareIdentified = 1`、`LegacyTouchScaling = 0` | 单轮实机（Windows 侧观测） | 注册表 `Device Parameters` |
| 厂商设备 ID | 键盘 `048D:8987`、触控板 `36B6:C001` | 既有记录，本轮未验证 | 历史项目记录；Windows 侧只看得到 ACPI `_HID` 为 `QTEC`，看不到 I2C 地址与厂商 ID |
| 总线与地址（参考值） | mainline acer 文件：`&i2c0`，`clock-frequency = <400000>`，`touchpad@2c`（`hid-descr-addr = <0x20>`，`interrupts-extended = <&tlmm 3>`），`keyboard@3a`（`hid-descr-addr = <0x01>`，`interrupts-extended = <&tlmm 67>`） | 源码审查（继承自 T14s DTSI，未实机） | `torvalds/linux` `7bde0047368525887368ddf112ab590d2da6ea45` |
| 参考值的来历 | T14s DTSI 在同一段列出多个候选型号（`ELAN06E2/E3`、`SYNA8022/8024`、`ELAN06F1/SYNA06F2`）；acer 文件保留 `@2c` 与 `@3a` 并删去型号注释 | 源码审查 | `evidence/upstream/x1e78100-lenovo-thinkpad-t14s.dtsi` 第 981-1035 行段 |
| GPIO 组 | `tpad_default` = gpio3，`kybd_default` = gpio67（与上面两条中断一致） | 源码审查（未实机） | 同上，acer 文件 pinctrl 段 |

| DSDT 下发（2026-12-25，固件表解析） | `TCPD`=`QTEC0002`+`_CID PNP0C50`（HID-over-I2C）@**I2C1** 地址 **0x2C**；`ECKB`=`QTEC0001`+PNP0C50@**I2C1** 地址 **0x3A**；均 400 kHz、`GpioInt Edge/ActiveLow/ExclusiveAndWake/PullUp`→`GIO0`（引脚 `0x0380`/`0x0180`，编码规则未定）。I2C 控制器 `_STR` 给出 QUP 位置：`I2C1..I2C9`＝`QUP_0_SE_0..7`/`QUP_1_SE_0`，**`_UID`＝全局 SE+1＝mainline `i2c` 标签+1**（GSIV=SPI+32 全对位，mainline `x1e80100.dtsi` `v6.17`＝`6063257da111c7639d020c5f15bfb37fb839d8b6`） | 固件表解析 | `evidence/acpi/DSDT.bin`、`evidence/dsdt/dsdt.dsl`、`board/i2c-map.md` |

缺失（收窄后）：两个 HID 设备的总线归属已由 DSDT 收口（I2C1＝mainline `i2c0`）；仍缺的是**实机行为级**确认（XNU 枚举与中断计数）与 `GpioInt` 引脚编码。Windows 无法给出父总线（`Win32_PnPEntity.Parent` 为空，`pnputil /enum-devicetree` 无输出）——已由 DSDT 静态结构替代。历史"都在 `i2c-1`"与 `keyboard@5` 依旧无效（负结果第 9 条）。

## 5. 网络

| 项 | 事实 | 证据类型 | 来源 |
| --- | --- | --- | --- |
| Wi-Fi | Qualcomm FastConnect 7800 Wi-Fi 7 HBS（即 WCN7850） | 单轮实机（Windows 侧观测） | `evidence/devices.csv` |
| 蓝牙 | FastConnect 7800 Dual Bluetooth，走 UART 传输（`Bluetooth UART Transport Driver`） | 单轮实机（Windows 侧观测） | `evidence/devices.csv` |
| 固件 | `wlanfw20.mbn`（hmt 包，6053952 字节）与 `wlanfw.mbn`、`wlanfw20.mbn`（hsp 包，4851488 与 4882432 字节）并存，两个驱动包都在场 | 单轮实机（Windows 侧观测） | `docs/FIRMWARE_MANIFEST.md` |
| PCI 设备 ID | mainline acer 文件把模组挂在 `&pcie4_port0` 的 `wifi@0`，`compatible = "pci17cb,1107"`，与基线 README 的 `17cb:1107` 一致 | 源码审查 | `torvalds/linux` `7bde0047368525887368ddf112ab590d2da6ea45`；`ccmd16/UniXNU-yoga-slim7x` README |
| Windows 实测（G7 轮） | Wi-Fi 端点 `PCI\VEN_17CB&DEV_1107`：设备 ID `17cb:1107` 与基线 README 一致（C5 的"实际 PCI 设备 ID"半边收口）；挂在第二个 `17cb:0111` 根端口下 | 单轮实机（Windows 侧观测，2026-12-24） | `evidence/pci_topology.csv` |
| 固件 WLAN 栈（G1 四跑副收获） | `QCA UEFI WLAN Controller`（UEFI 设备 handle 0x162，驱动表带 X 标志）+ 设备路径 `PcieRoot(0x4)/Pci(0x0,0x0)/Pci(0x0,0x0)/MAC(00-D6-CB-XX-XX-XX)/Wi-Fi()/IPv4()/IPv6()` 与 `VenHw(9FB1A1F3-…)`——**固件自带 Wi-Fi SNP/网络栈**，与 MCFG seg4、Wi-Fi SID `0x40100` 互锁。当前路线不用它，记为调试期候选能力（Shell `tftp`/`http` 类工具的理论前提）；MAC 烧录地址后三段已脱敏 | 单轮实机（UEFI Shell） | `evidence/g1/01_run4_findings.txt` §3 |
| 模组供电与 GPIO | `wcn7850-pmu`（`vreg_wcn_0p95` / `vreg_wcn_1p9` / `vreg_wcn_3p3`），`wlan-enable-gpios` = gpio117，`bt-enable-gpios` = gpio116；`pcie4_port0` 复位 GPIO 146、唤醒 GPIO 148 | 源码审查（未实机） | 同上 |

缺失：本机实际加载的是 hmt 还是 hsp 固件；XNU 侧 `WCN7850` 驱动对 PCIe 中断与电源域的依赖。当前为设计推断，未验证。

## 6. 音频

| 项 | 事实 | 证据类型 | 来源 |
| --- | --- | --- | --- |
| Windows 控制路径 | Aqstic ACX，经 ADSP；存在 `Qualcomm(R) Slimbus Device`（`ADSP\VEN_QCOM&DEV_0C0F`），未见 SoundWire 设备节点 | 单轮实机（Windows 侧观测） | `evidence/devices.csv` |
| ADSP | `Audio DSP Subsystem Device`（`ACPI\QCOM0C1B\2`）与 `Aqstic Audio DSP and Calibration Manager`（SUBSYS_180B1025）在场 | 单轮实机（Windows 侧观测） | `evidence/devices.csv` |
| 既有阻塞记录 | LPASS pinctrl clock 失败导致 SoundWire 阻塞 | 既有记录，本轮未验证 | 历史项目记录，当前版本待验证 |
| 源码侧描述 | mainline acer 文件按 SoundWire 写：`wcd9385-codec`（复位 gpio191）经 `&swr1`/`&swr2` 连 `lpass_rxmacro`/`lpass_txmacro`，扬声器经 `&swr0`/`&swr3` 连 `lpass_wsamacro`/`lpass_wsa2macro`，卡片 `model = "X1E78100-ACER-Swift-Go-SFA14-11"`，DMIC 走 `MIC BIAS3` | 源码审查（社区派生文件，未实机） | `torvalds/linux` `7bde0047368525887368ddf112ab590d2da6ea45` |

待核：SFA14-11 的音频控制总线是 Slimbus 还是 SoundWire。Windows 侧只看到 Slimbus，与源码侧的 SoundWire 描述并存，二者关系未确认。

## 7. 电源与睡眠

| 项 | 事实 | 证据类型 | 来源 |
| --- | --- | --- | --- |
| 电池与 PMIC | Windows 侧有 PMIC Apps/PMIC/GLink 与 Battery Miniclass 设备 | 单轮实机（Windows 侧观测） | `evidence/devices.csv` |
| XNU 睡眠 | 基线 `sleep-disabled = 1`（Yoga 无 core sleep 注册） | 源码审查 | `ccmd16/UniXNU-yoga-slim7x` board.toml |
| 源码侧的板级输入 | lid switch 走 gpio92（`wakeup-source`）；充电限制用 nvmem cell `charge_limit_en` / `charge_limit_end` / `charge_limit_delta` | 源码审查（未实机） | `torvalds/linux` `7bde0047368525887368ddf112ab590d2da6ea45` |

缺失：SFA14-11 是否可注册 core sleep。当前为设计推断，未验证。

## 8. 引导与固件

| 项 | 事实 | 证据类型 | 来源 |
| --- | --- | --- | --- |
| 固件版本 | BIOS 版本 1.00，标识 `QCOM   - 8380`，发布 2024-06-07；UEFI Shell 下自报 **UEFI 2.90（INSYDE Corp.）**——Acer 固件厂首次直接实锤 | 单轮实机（Windows 侧观测 + UEFI Shell ver） | `evidence/devices.csv`、`evidence/g1/run4/00_ver.txt` |
| Secure Boot | **实测 False（2026-12-25，管理员 `Confirm-SecureBootUEFI`）**，与既有"已关闭"记录一致；未签名 UEFI Shell 可直接引导 | 单轮实机（Windows 侧） | A1 收口；G1 首跑顺带验证 |
| 原厂 UEFI 存储栈（G1 四跑全量收口 2026-12-25） | 驱动 `NvmExpressDxe`（"NVM Express Driver"）；整盘 handle 协议集 **BlockIo2/BlockIO/DiskIO2/DiskIO/DiskInfo/StorageSecurityCommand**（擦除类列入红线），DiskInfo 串 `"<serial redacted>-KINGSTON OM8PGP41024Q-A0"`＝既有型号记录的固件级确认。路径 `PcieRoot(0x6)/Pci(0x0,0x0)/Pci(0x0,0x0)/NVMe(0x1,<EUI64 脱敏>)/HD1..HD4`，四重互锁（PNP0A08\6/MCFG seg6/DSDT PCI6）；NSID=1；六项 LBA 与 `evidence/partitions.csv` 字节级精确；**SimpleFileSystem 仅 HD2/ESP（FS4）**——APFS/NTFS 内容必须 raw BlockIo。GPT 分区 GUID 文本版：HD1 `8E0F70BA-…-6376ACC7EC64`、HD2 `874BF997-…`、HD3 `083781B3-…`、HD4 `C73B8CBB-…`（修正前两轮 OCR）。BLKx 别名跨启动不稳定，匹配只认路径/GUID。另有 `VenHw(7CCE9C94-…)` 家族（约 77 个 LBA 级小分区的虚拟块设备，身份待查，已被匹配条件排除） | 单轮实机×4（UEFI Shell） | `evidence/g1/01_run4_findings.txt`、`evidence/g1/run4/`（原件含敏感标识） |
| 内存布局（S2b 输入，2026-12-25 memmap） | Available 31.02 GiB；最大连续块 `0x880000000-0xfffffffff`＝**30 GiB**（高地址段）；4 GiB 以下最大约 445 MiB（`0xa8000000-0xc3d3bfff`）。设计推断：暂存缓冲先试低地址块再放宽（固件 DMA 对高地址行为未测） | 单轮实机（UEFI Shell memmap） | 同上 `11_memmap.txt` |
| 固件二进制 | `DriverStore/FileRepository` 内 18 个 `.mbn`，可免刷写提取 | 单轮实机（Windows 侧观测） | `docs/FIRMWARE_MANIFEST.md` |
| 基线工作流 | 外部 USB ESP 由 `.github/workflows/stage1-kernel.yml` 构建；`scripts/package.sh` 走 `unixnu release` 产出 Android boot image，不是 Yoga USB ESP | 源码审查 | `ccmd16/UniXNU-yoga-slim7x` porting.toml findings |
| ACPI 固件侧事实（2026-12-25） | SPCR/DBG2 有控制台描述（首个设备 `\_SB.UARD`，共 7 个调试设备）；GTDT 4 个定时器帧（GSIV 26/27/29/30）且通用看门狗未配；TPM2 存在；SDEV 描述 `\_SB.SISP`/`QCOM0CCC`（内存 `0xa0cca0` size `0x40`）；MSDM 属凭据，导出副本已删除、未读取 | 固件表解析 | `evidence/acpi/`、`docs/ACPI_TABLES.md` §4 |
| DSDT（2026-12-25 直取） | 枚举清单不含 DSDT（与 XSDT/FACP 的 spec 结构一致），但 `GetSystemFirmwareTable` 直取成功：rev 2、226,864 B、OEM `QCOMM/SDM8380`、Creator `MSFT`。237 块/154 个 `_SB` 直接子设备；`PCI0..7`＝PNP0A08 `_UID 0..7` 与 G7/MCFG 互锁；`GPU0`＝IORT 的 `\_SB.GPU0`；`UARD`/`UR15` 两个 UART；`LID0`＝PNP0C0D；`URS0-2`/`USB3-4` USB 控制器（S2a 相关）；`UFS0` 存在但本板无 UFS 盘 | 固件表解析 | `evidence/acpi/DSDT.bin`、`evidence/dsdt/dsdt.dsl`、`docs/ACPI_TABLES.md` §6 |

## 9. DTS 来源可信度

| 项 | 事实 | 证据类型 | 来源 |
| --- | --- | --- | --- |
| mainline 绑定 | `qcom.yaml` 含 `acer,swift-go-sfa14-11 - medion,sprchrgd14s1 - tuxedo,elite14gen1 - const: qcom,x1e78100` | 源码审查 | `torvalds/linux` `204d9a62039b78714199e4e77b03d07618af1f3e`，`Documentation/devicetree/bindings/arm/qcom.yaml` |
| mainline 板级 dts | 存在 `arch/arm64/boot/dts/qcom/x1e78100-acer-sfa14-11.dts`，31902 字节、1566 行，单提交历史 `7bde0047368525887368ddf112ab590d2da6ea45`（2026-12-04），`Makefile` 第 544-545 行参与构建。上一轮"不存在"的判定作废，见 `docs/NEGATIVE_RESULTS.md` 第 3 条 | 源码审查（完整抓取，SHA-256 已记录） | `evidence/upstream/x1e78100-acer-sfa14-11.dts`、`evidence/upstream/Makefile` |
| "复制 T14s" 判定 | 量化支持：1566 行中 1405 行与 `x1e78100-lenovo-thinkpad-t14s.dtsi` 完全一致（89.7%）。差异集中在背光、SoundWire/WSA 路由、WLAN 供电、PCIe GPIO、`chosen` | 源码审查 | `docs/NEGATIVE_RESULTS.md` 第 7 条，两份快照逐行比对 |
| 基线 DTS 结构 | 基线 `dts/yoga_slim7x.dts` 是独立最小树（`cpus`、`psci`、`memory`、`soc` + `intc`），不 include 任何 dtsi；`intc` 带 `unixnu,adt-name`。本板 DTS 按同一风格写，不采用 Linux 的 `&label` 覆盖方式 | 源码审查 | `evidence/baseline/yoga_slim7x.dts` |

结论：板级 DTS 以基线 `dts/yoga_slim7x.dts` 的结构为骨架，节点取值取 mainline acer 文件的参考值并逐条标注证据等级，不把该文件当作事实来源。

## 10. 上游来源快照

本轮把引用来源落为可复核快照：`evidence/baseline/`（基线文件）与 `evidence/upstream/`（mainline 文件），清单在 `evidence/provenance.csv`，含 `组织/仓库`、仓库相对路径、完整 SHA、字节数、SHA-256、抓取日期。引用外部文件时必须核对 HTTP 状态与字节数（见 `docs/NEGATIVE_RESULTS.md` 第 8 条）。
