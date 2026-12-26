# UniXNU Acer Swift Go Pro AI SFA14-11 前置工作区

本目录是开发前的数据与工作准备，不是板级仓库，不含可构建代码。
产物分两类：`docs/` 按 `UniXNU/LLM-Docs` 文件职责命名，可直接搬进 LLM-Docs；`board/` 按板级仓库占位，供 Mac 端导入建仓。

Language: 简体中文 | [English](en/README.md)

## 设备

Acer Swift Go Pro AI SFA14-11-QWU1，Snapdragon X Elite X1E-78-100（Windows 侧设备名 `X1E78100`），Adreno X1-85，32 GB 内存，1 TB NVMe，BOE0A92 面板。

## 文件职责

| 文件 | 职责 |
| --- | --- |
| `docs/HARDWARE_FACTS.md` | 按功能块的事实表，每块下挂逐节点待核子表，逐条标证据等级 |
| `docs/TODO_EVIDENCE.md` | 待采清单，含可直接执行的命令与所需权限 |
| `docs/NEGATIVE_RESULTS.md` | 已确认负结果与推翻的旧结论 |
| `docs/NVME_PCIE_PLAN.md` | 内部 NVMe 根卷与 X1E PCIe 的决策树、门槛分解（S2a/S2b/S2c）、待采项与实机探针 |
| `docs/ACPI_TABLES.md` | 本板 ACPI 固件表解析（IORT/MCFG/MADT/GTDT/PPTT/DSDT 等），存储 SID、ECAM、12 核与 ITS 的固件级证据；§6 为 DSDT（HID-over-I2C、QUP SE 映射） |
| `docs/G1_RUNBOOK.md` | G1 运行手册：UEFI Shell 对位内部 NVMe 的 `EFI_BLOCK_IO`（S2b/loader 前置）；2026-12-25 四跑全量收口 |
| `docs/S2B_RUNBOOK.md` | S2b 实机运行手册：机制轮 R1-A（通道 A）/R1-B（通道 B），stageonly 版 S2bStage.efi，只读红线与核对链 |
| `docs/R2_XNU_BUILD.md` | R2 XNU 构建路径评估：kit 实解析通过、xnu-12377 源 + macOS 27.3 IPSW/prelink 链、宿主三选一、本板设备仓缺口清单 |
| `docs/S2B_RAMBLOCK_INTERFACE.md` | S2b loader↔内核 RamBlock 交接接口草案（D4 合同落地；Draft，设计推断为主） |
| `tools/g1_uefi/` | ARM64 UEFI Shell 二进制（哈希见 provenance）与进壳自动执行的只读探针 `startup.nsh` |
| `s2b_proto/` | S2b 一级暂存原型：无依赖双模逻辑层（DBRDISK1 打包/校验、seedIdentity、GPT、定位规则；主机侧单测全过，构建单测级）+ `uefi/` 薄层（通道 A 全链路；已全量 edk2 真建出 `S2bStage.efi`，编译/链接级，未上机） |
| `tools/s2b_pack/` | 打包期 ADT 槽预置工具（`adt_slots.py`：FDT→ADT、place/check/fill 16B 零槽；镜像 DarwinBoot 原地补丁与配对存在规则，构建单测级） |
| `evidence/build/` | 构建产物归档（`s2bstage/`：S2bStage.efi + map + PROVENANCE） |
| `evidence/acpi/`、`evidence/dsdt/` | 15 张 ACPI 固件表原始 `.bin` 与 DSDT 反编译 `.dsl`（MSDM 属凭据不入库） |
| `evidence/g1/` | G1（UEFI Shell）观测转写：固件为内部 NVMe 按 GPT 分区发布 `EFI_BLOCK_IO`（EUI64 已脱敏） |
| `docs/FIRMWARE_MANIFEST.md` | 固件清单与哈希，二进制不入本工作区 |
| `docs/HANDOFF_TO_MAC.md` | Mac 端开工前检索与交接说明 |
| `board.toml` | 板级配置占位，字段结构照 `ccmd16/UniXNU-yoga-slim7x` Format 2 |
| `configs/acer_sfa14_11_macos_defconfig` | defconfig 占位 |
| `dts/acer_sfa14_11.dts` | 板级 DTS 占位骨架 |
| `board/i2c-map.md` | ACPI I2C 节点与 HID 设备映射；2026-12-25 由 DSDT 收口 `_UID`＝SE+1＝mainline 标签+1 |
| `porting.toml` | 移植记录占位，9 个 `[[area]]`（含新增 `pcie`），字段语义照基线 |
| `tools/iort_dump.py` | 离线解析目标机导出的 ACPI IORT（节点列表 + ID mapping 启发式扫描），供 G8/W2 回填 |
| `tools/dump_acpi_windows.ps1` | 在目标机管理员 PowerShell 上用 kernel32 `EnumSystemFirmwareTables`/`GetSystemFirmwareTable` 导出全部 ACPI 表（W1）。不用 WMI，见负结果第 15 条 |
| `feeds.toml` | 上游 pin 占位（sm8750 与 Sm8550Platform），照基线 |
| `evidence/` | 本轮 Windows 侧原始采集快照（脱敏） |
| `evidence/baseline/` | 基线文件快照（DTS、defconfig、board.toml、feeds.toml）+ 组件钉定源码（`ramblock/`、`darwinboot/`、`unixnu-app/`，哈希见 provenance） |
| `evidence/upstream/` | mainline 文件快照与 `provenance.csv`（仓库、相对路径、完整 SHA、字节数、SHA-256、抓取日期） |

## 证据分级

沿用 `UniXNU/LLM-Docs` CONTRIBUTING 的五级：设计推断、源码审查、构建单测、单轮实机、A/B 交错或完整实机回归。

本轮所有条目只有两类：源码审查，以及"单轮实机（Windows 侧观测）"。Windows 侧观测不等于 XNU 实机通过，不得写成实机通过。

外部引用以完整抓取为前提：核对 HTTP 状态、字节数与 SHA-256，限流错误页或重定向不能当作文件内容。快照与清单在 `evidence/upstream/`。

## 脱敏

本工作区文件内不含本机绝对路径、设备序列号、个人用户名、凭据与无关工具标识。路径一律用仓库相对路径。`evidence/` 快照中的卷 GUID 已省略。

## 硬门槛与软目标

硬门槛：内部 NVMe 作根卷，显示点亮含亮度控制，I2C-HID 输入可用，网络可用。
软目标：GPU 加速；GPU 无法点亮时接受 GOP 无加速桌面；内置音频；睡眠。
放弃：NPU、Continuity、内置摄像头。
