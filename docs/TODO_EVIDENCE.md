# 待采清单

每条给执行方、所需权限、可直接执行的命令、回填字段。命令按 Windows PowerShell 与 Linux 实机分列。
本工作区不执行这些命令；采集结果回填到 `docs/HARDWARE_FACTS.md` 对应功能块与 `evidence/`。

## A. Windows 侧，管理员只读

| # | 项 | 命令 | 回填字段 |
| --- | --- | --- | --- |
| A1 | Secure Boot 状态 | `Confirm-SecureBootUEFI` | **已收口（2026-12-25）**：管理员实测 **False**，与既有"已关闭"记录一致；未签名 Shell 可直接引导，无需改固件 |
| A2 | ESP 内容 | `Get-ChildItem -Path '\\?\Volume{ESP_GUID}\EFI' -Recurse`（先 `Get-Partition -DiskNumber 0` 取 GUID） | 启动项清单，是否存在第三方 loader |
| A3 | 面板 EDID 全量 | `Get-CimInstance -Namespace root\WMI -ClassName WmiMonitorDescriptorMethods` 或 `WmiMonitorID` 的 EDID 原始字节 | 详细时序、120 Hz 能力、背光灯类型 |
| A4 | ACPI 表与 DSDT | 已改走 W1（Windows 管理员侧 kernel32 直取） | **已收口（2026-12-25）**：15 表+DSDT 全部到手并解析，见 `docs/ACPI_TABLES.md` §1–6 |

## B. Windows 侧，已执行且无结果（负结果，见 NEGATIVE_RESULTS.md）

| # | 项 | 命令 | 结果 |
| --- | --- | --- | --- |
| B1 | HID 设备父总线 | `Get-CimInstance Win32_PnPEntity` 的 `Parent` 字段 | 对 `ACPI\QTEC0001`、`ACPI\QTEC0002` 为空 |
| B2 | 设备树 | `pnputil /enum-devicetree` | 无输出 |

## C. 实机 Linux 或可启动环境（**已确认不可行**，2026-12-24 第三轮）

机主确认：这台设备没有可用的 Linux，也不做自制可启动介质。本组全部项目改由 W 组（Windows 管理员侧）与 D 组（XNU 实机）替代。
保留本组条目只在未来出现可启动 ARM64 Linux 介质时启用。注意 WSL2 不算：WSL2 运行在轻量虚拟机里，
`/sys/firmware/acpi/tables` 描述的是虚拟机自身的 ACPI，不是宿主机固件表，用它取证会污染证据（未实测，属路线判断）。

| # | 项 | 命令 | 回填字段 |
| --- | --- | --- | --- |
| C1 | I2C 总线归属 | `ls /sys/bus/i2c/devices/` 与 `i2cdetect -l`；逐个 `i2cdetect -y <bus>` | 键盘与触控板实际总线号与 7 位地址 |
| C2 | GPIO 与中断 | `cat /sys/kernel/debug/gpio`；`cat /proc/interrupts` | 复位脚、INT 脚、GPIO 控制器号、中断号 |
| C3 | 音频控制总线 | `ls /sys/bus/slimbus/devices/`；`ls /sys/bus/multi-devices-*`（SoundWire）；`dmesg | grep -iE 'soundwire|slimbus|lpass|pinctrl'` | 实际总线类型，LPASS clock 状态 |
| C4 | GPU 与 SMMU | `ls /sys/class/devfreq/`；`dmesg | grep -iE 'adreno|gmu|smmu'` | `chip-id`、SMMU 基址、GPU 与 GMU 中断 |
| C5 | 网络模组 | `lspci -nn` 与 `dmesg | grep -i wifi` | 实际 PCI 设备 ID、加载的固件文件名 |

## W. Windows 管理员侧（本轮新增，替代 C 组与 G8 的 Linux 路线）

| # | 项 | 命令（管理员 PowerShell，只读） | 回填字段 | 状态 |
| --- | --- | --- | --- | --- |
| W1 | 导出全部 ACPI 固件表（含 IORT、DSDT、MADT、SRAT） | **不要用 `Get-CimInstance Win32_ACPITable`（本机无此类，见负结果第 15 条）**。用 kernel32：`EnumSystemFirmwareTables('ACPI')` 列表名，再 `GetSystemFirmwareTable('ACPI', <id>)` 逐张取字节（PowerShell `Add-Type` P/Invoke，需管理员）。已知限制：同名多张表（如 SSDT）只返回第一张 | `evidence/acpi/`（新目录，按 `evidence/provenance.csv` 记哈希）；A4 与 G8 同时收口 | **已收口（2026-12-25）**：14 张表导出归档并记哈希；MSDM 属凭据，副本已删除。首跑 `ENUM_FAILED err=1`＝provider 字节序拼错（已修）。解析见 `docs/ACPI_TABLES.md`。**补充（同日已判定）**：枚举清单 15 个签名里没有 DSDT（与"XSDT 不含 DSDT，由 FACP 引用"的推断一致）；脚本改为无条件直取后，重跑落盘 `DSDT.bin`（226,864 B，头闭合校验归零）。重跑文件夹里出现的 MSDM 残留（旧脚本产物）再次删除未读。A4 收口，F4 见其行 |
| W2 | IORT 解析（SMMUv3 节点、root complex、ID mapping、stream ID） | Mac 端执行 `python3 tools/iort_dump.py evidence/acpi/IORT.bin`；脚本只列节点与启发式 ID mapping，结论按 ACPI 规范逐字段复核 | 第 2 块与 `porting.toml` 的 `pcie` 区域 | **部分收口（2026-12-25）**：人工遍历解析完成（初版工具节点头读错，待重写）；结论在 `docs/ACPI_TABLES.md` |
| W3 | Secure Boot 与 ESP 内容（原 A1、A2） | `Confirm-SecureBootUEFI`；`Get-Partition -DiskNumber 0` 后按卷 GUID 只读列举 `EFI` | 第 8 块 | **一半收口（2026-12-25）**：Secure Boot＝False 实测确认；ESP 列举仍待管理员跑 |
| W4 | 面板 EDID（原 A3） | `Get-CimInstance -Namespace root\WMI -ClassName WmiMonitorDescriptorMethods` 或读 `WmiMonitorID` 的 EDID 原始字节 | 第 3 块 | 等管理员窗口 |

## D. 实机 XNU（Stage 1 起，Mac 端产物在目标机验证）

| # | 项 | 观测点 | 回填字段 |
| --- | --- | --- | --- |
| D1 | 显示点亮 | `GopFramebuffer` 首帧与 `CTL_FLUSH` 帧率 | 是否点亮、亮度控制是否可用 |
| D2 | I2C-HID | XNU 侧 I2C 控制器枚举与 HID 描述符地址 | 实际总线、`hid-descr-addr`、描述符长度 |
| D3 | 存储根卷 | 内部 NVMe 作为根卷的挂载与写入 | 根卷设备与文件系统 |
| D4 | GPU 加速 | `NativeMetal` 在 `0x43050c01` 的 PM4 路径 | 是否点亮、是否需回退 GOP |
| D5 | 睡眠 | core sleep 注册与否 | 是否可注册 |

## E. 基线对照（源码审查，Mac 端）

| # | 项 | 来源 | 回填字段 | 状态 |
| --- | --- | --- | --- | --- |
| E1 | 基线 `dts/yoga_slim7x.dts` 的 `i2c0 keyboard@5`、`touchpad@2c`、`hid-descr-addr 0x20` | `ccmd16/UniXNU-yoga-slim7x` HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5` | 与本板逐节点差异表 | **已执行，前提被推翻**：基线 DTS 无 I2C/HID 节点；差异表已重写（`board/i2c-map.md`），`keyboard@5` 无来源 |
| E2 | "acer DTS 复制 T14s" 判定的出处 | mainline commit `7bde0047368525887368ddf112ab590d2da6ea45`（2026-12-04） | 出处链接与重新判定 | **已收口**：文件存在且量化重合度 89.7%（`docs/NEGATIVE_RESULTS.md` 第 3、7 条） |
| E3 | GPU 与 SMMU 字段与 mainline `hamoa.dtsi` 的对照 | `torvalds/linux` `204d9a62039b78714199e4e77b03d07618af1f3e` | `board.toml` 各字段状态 | **已执行**：基址、尺寸、SPI 300、sid 0/1/5 一致；`hfi-spi`、`gmu-spi` 无对照值 |

## F. 本轮新增待判（不需要实机，Mac 端可继续）

| # | 项 | 方法 | 回填字段 | 状态 |
| --- | --- | --- | --- | --- |
| F1 | 时间基准取 19.2 MHz 还是 24 MHz | 在固定版本的 UniXNU 与基线构建报告里核对 `timebase-frequency` 与 `timebase-hz` 的实际生效路径 | `board.toml`、第 1 块 | **已收口**：两条路径不同。DTS 与 `tools/pack-stage1-esp.py` 默认是 19.2 MHz（硬件值）；基线的 24 MHz + `timebase-user=1` 是它自己板上的实测性能选择（run `49096094217`，143 s→24.0 s）。本板按 19.2 MHz 记，24 MHz 只做 A/B |
| F2 | SMP 补丁是否支持 12 核 3 簇 | 读 `device:patches/xnu/hamoa-series` 的 CPU 拓扑部分 | `board.toml`、第 1 块 | **已收口**：`hamoa-oryon-smp.patch` 把 `MAX_CPUS` 8/2 改为 12/3，加 `HAS_CLUSTER 1`、`NO_CPU_OVRD 1`，CPU_ID 取 Aff1、CLUSTER_ID 取 Aff2；`hamoa-12-cpu.patch` 按 12 槽 sizing，掩码 `0xff00ffffff` |
| F3 | `NativeMetal` 的混合页表与 SMMU 合同（16 KiB CPU 页 + 4 KiB SMMU 页）是否适用于 A7xx 路径 | 读 `native-metal` 文档三份 | `porting.toml` gpu area | **部分收口**：4 KiB CPU + 4 KiB GPU 是文档列出的可选模式，适用本板；但驱动页目标 GPU 写 Adreno 740（SM8550，`0x43050a01`），仓库 README 写 740/750，X1-85 的芯片常量（GMEM、UBWC、bank bit、swizzle、DPU 版本）需重新推导 |
| F4 | Windows `_UID` 枚举（无 0 号总线）与 mainline `&i2c0` 的映射 | DSDT `_STR`（`QUP_x_SE_y`）+ MMIO + GSIV 与 mainline `x1e80100.dtsi` `v6.17` 按 GSIV=SPI+32 全对位 | `board/i2c-map.md`、第 4 块 | **已收口（2026-12-25，固件表级）**：`_UID`＝全局 SE+1＝mainline 标签+1；TCPD/ECKB 落 I2C1＝`i2c0`，地址 0x2C/0x3A 与 DTS 互证。残留子项：GpioInt 引脚编码（`0x0380`/`0x0180`）待第一轮实机 |
| F5 | kit 与 catalog 选择、本板归档命名 | 读组件目录与本板构建脚本命名约定 | `board.toml`、`feeds.toml` | **部分收口，含一条阻塞**：目录存储能力无 PCIe NVMe 实现（`ShengUfs` 对应基线的 UFS，本板是 M.2 NVMe），存储硬门槛无现成驱动路径；输入用 `ShengHidInput`+`GeniI2c`，亮度用 `ShengBacklight`+`DisplayTimingProbe`，网络用 `Ath12kWifi`+`QcaBluetooth`；`AdrenoMetal` 为废弃名，本板写 `NativeMetal`。归档名与 kit 仍需确认 |

## G. 存储与 PCIe 待采（2026-12-24 第三轮，方案在 `docs/NVME_PCIE_PLAN.md`）

| # | 项 | 执行方与权限 | 命令 / 方法 | 回填字段 | 状态 |
| --- | --- | --- | --- | --- | --- |
| G1 | 原厂 UEFI 是否为内部 NVMe 发布 `EFI_BLOCK_IO` | 机主，可移动 UEFI Shell（只读）。**物料已备**：`tools/g1_uefi/shellaa64.efi`（哈希已验证入档）+ `startup.nsh` 自动探针；步骤见 `docs/G1_RUNBOOK.md`。顺带收口 A1（`Confirm-SecureBootUEFI`） | `\g1\` 11 份日志：驱动有无 `NvmExpressDxe`、BlockIo 句柄全集、devtree 设备路径对位 G7 seg6/dev0fn0、`memmap` 暂存规划 | `docs/HARDWARE_FACTS.md` 第 8 块；S2b 路线是否可用（D4 已定 loader 阶段） | **部分收口（2026-12-25 首跑）**：脚本 bug（负结果 16）致 11 份日志未落盘，但 Shell 启动 banner 已把主答案打在屏幕上——**固件为内部 NVMe 发布 `EFI_BLOCK_IO`**（`PcieRoot(0x6)/Pci(0x0,0x0)/Pci(0x0,0x0)/NVMe(0x1,<EUI64 已脱敏>)/HD1|HD3|HD4`，LBA 与 `evidence/partitions.csv` 字节级吻合），转写 `evidence/g1/00_screen_transcription_2026-12-25.txt`。**二跑（同日）banner 再补全**：整盘句柄 BLK2 存在、六项 LBA 全部字节级精确吻合、并发现 BLKx 别名跨启动不稳定（合同已改按路径/GUID 匹配）。v2 脚本仍失败（`version`→应为 `ver`；失败重定向致命），v2/v3 脚本接连暴露方言 bug（`ver`、致命重定向、`set` 空格、裸 `%VAR%`、echo 独立 `-`；负结果 16 三条补充全部入档），**v4** 无变量、逐卷绝对路径、以 `startup.nsh` 存在性作写入门禁。再跑只欠：驱动名、HD2/BLK1/BLK4 身份、devtree、memmap | **已全量收口（2026-12-25 四跑，v4 一次成功）**：`NvmExpressDxe`、整盘 handle（BlockIo2/DiskIO2/DiskInfo，型号串=KINGSTON OM8PGP41024Q-A0）、HD2/ESP 句柄、devtree、memmap（30 GiB 连续块）全部到手；Wi-Fi 固件栈与 VenHw 家族为副观察。脱敏摘要 `evidence/g1/01_run4_findings.txt`，原件 `evidence/g1/run4/` |
| G2 | 外置启动口挂在哪个 DWC3 实例 | 机主实机插拔，或可启动 Linux | 插拔看 `dmesg`；Linux 下 `ls /sys/bus/platform/devices/` | `board.toml`（sid `0x1420`/`0x1460`/`0x14a0` 三选一） | 未决 |
| G3 | UniXNU 框架 GIC 是否有 ITS | Mac 端源码审查 | 读上游 `UniXNU/UniXNU` 的 platform/intc | `porting.toml` pcie area | **已降级为可选**：基线用 DWC 自带 iMSI + doorbell SPI，不经 ITS |
| G4 | 内部 NVMe 链路速率与宽度 | 可启动 Linux 或第一轮实机 | `lspci -vvv` 的 LnkSta；或 DBI 只读回读 | 第 2 块 | 未决 |
| G5 | NVMe 识别参数 | 第一轮实机 | `CAP`、Identify Controller/Namespace | `porting.toml` storage area | 未决 |
| G6 | PCIe DMA 是否已被固件配成 identity | 第一轮实机（只读） | `docs/NVME_PCIE_PLAN.md` §5 的 P1 探针 | B3 采纳项的证据等级 | 未决（阻塞存储路线） |
| G7 | NVMe 端点的 PCI 身份与 ACPI 路径 | 机主，Windows 只读 | **不能用 `FriendlyName -like '*NVMe*'` 过滤**（控制器名常是 `Standard NVM Express Controller`，带空格匹配不到，返回 null）。正确做法：`Get-CimInstance Win32_DiskDrive` 取 `Model` 含 `KINGSTON` 那条的 `PNPDeviceID`（形如 `PCI\VEN_xxxx&DEV_yyyy&SUBSYS_…`），再用 `Get-PnpDeviceProperty -InstanceId <id> -KeyName DEVPKEY_Device_Parent` 逐级向上到根端口，并记 `DEVPKEY_Device_Address` 与 `DEVPKEY_Device_PhysicalDeviceLocation` | 第 2 块；DTS 的 segment/bus/dev/fn 与 RID | **已采集，部分收口（2026-12-24）**：`2646:501b`（dev0 fn0）→ 根端口 `17cb:0111` → `ACPI\PNP0A08\6`（实例 6，与 `pcie6a` 的 domain 6 吻合）。`PhysicalDeviceLocation` 返回 Empty、bus 号未给出，见 `evidence/pci_topology.csv` |
| G8 | 本板 ACPI IORT 的 SMMUv3 节点与存储 stream ID | ~~Linux `acpidump`~~（已确认不可行）、~~`Get-CimInstance Win32_ACPITable`~~（本机无此类）→ 走 **W1 + W2**：管理员 PowerShell 运行 `tools/dump_acpi_windows.ps1`（kernel32 `EnumSystemFirmwareTables`/`GetSystemFirmwareTable`）导出 `IORT.bin`，Mac 端 `python3 tools/iort_dump.py` 解析 | 第 2 块；`porting.toml` pcie area | **已收口（2026-12-25）**：14 表已导出并解析。SID=(segment<<16)|RID，本板 storage SID=`0x60100`，`pcie_smmu=0x15400000` 以 named component 下发（OS 视角归 OS）。见 `docs/ACPI_TABLES.md`；行为闭环仍待 P1 探针 |
| G9 | 本板 UEFI 是否已训练 `pcie6a` 并配好 config 类型 ATU | 第一轮实机（只读回读） | 按 B5 校验序列逐项记录，不过即拒绝、不写 | B5 走接管还是完整上电 | 未决 |
