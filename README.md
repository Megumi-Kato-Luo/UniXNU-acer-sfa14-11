# UniXNU 设备仓：Acer Swift Go Pro AI SFA14-11（macOS 27.3 移植）

本仓是 UniXNU 路线下的**板级设备仓**（Format 2，字段结构照基线
`ccmd16/UniXNU-yoga-slim7x`）：板配置、defconfig、DTS、补丁 series、打包/绑定脚本、
证据档案与移植记录。内核构建经由同级 kit 仓（`../UniXNU` @ `9ebfd838…`，
https://github.com/UniXNU/UniXNU ）完成；方法见 https://unixnu.com/zh/ 。

**当前状态（2026-12-29）**：**R2 内核上板轮全线收官**（v2→v13，六轮上板闭环）。六个根因全部
定案并实机修复：①AES 钉死绑定悬空→本仓绑定器（v4）；②DTS intc 惯例属性→删除（v5，首达
`04 MAC policy init`）；③ADT 缺 `crypto-hash-method`→注入（v6，首达 `09 BSD entry`）；
④ veneer 岛被 `__LINKEDIT` 吞→绑定器跳转垫片（v7，首达 root 等待窗口）；⑤ vtable 槽放
extern-absolute `.set` 裸地址→arm64e IA 认证炸→**全部函数引脚改内核内垫片**（v10 实机验证，
同轮坐实级联消失）；⑥ feed 公共存储头 `#if TARGET_OS_OSX` 门控虚拟在 iOS-triple 编译下缺席
→vtable 与 27.3 二进制逐槽漂移→**prepare-storage-headers 二进制-ABI 资格化**（v11 实机验证）。
实机里程碑：**A2/D4 闭环**（v8）；**存储/介质链闭环**（v11：IOBlockStorageDriver 对
NativeRamBlock attach+start，屏幕 NRB 发布行 `seed_sha256=7028…ab … released=0` 与主机恒等
逐字符一致）；**root 语义端到端**（v12 `rd=disk0`：`Got boot device = IOService:/IOResources/
NativeRamBlock/IOBlockStorageDriver/Native Owned RAM block storage Media`，HFS errno 22/APFS
errno 2/ENODEV 19=设计内 FAT32 被拒，init 失败收尾）；**AES 同族雷拆除**（v13：8 个裸槽→
垫片，两轮回归干净）。永久闸门：`scripts/check-nrb-vtable.py`（50 槽）+
`scripts/check-aes-vtable.py`（13 槽），对当前工件双 PASS。当前工件=**bundle v13**
`<kit>/out/acer-sfa14-11/esp-2026-12-29d/`（kernel `2c5cd052…`，runbook §0 哈希表）。
下一步候选（owner 选路）：R2b display fork / S2a USB（QcomDwc3）/ S2c 真 root 前置 / 上游回报包。
**换机/换 agent 从 `docs/HANDOVER.md` 入场**（状态快照、迁移清单、命令、队列、开场提示词）。

Language: 简体中文 | [English](en/README.md)（早期文档镜像，内容落后于 zh）

## 设备

Acer Swift Go Pro AI SFA14-11-QWU1：Snapdragon X Elite X1E-78-100（Windows 设备名
`X1E78100`），Adreno X1-85，32 GB RAM，Kingston 1 TB NVMe，BOE0A92 面板，WCN7850
Wi-Fi/蓝牙。OS profile：macos-27.3-26C5035r（arm64e，xnu-12377.121.6 源码 + 原始
kernelcache 预链接合并；4 KiB 页）。

## 文件职责（当前布局）

| 路径 | 职责 |
| --- | --- |
| `docs/HANDOVER.md` | **交接单一入口**（本文档之上的详细版） |
| `docs/R2_KERNEL_RUNBOOK.md` | R2 上板轮操作规程：工件哈希表 §0、上盘/拍照/验收序列、解释预案 |
| `evidence/build/r2-plain-panic-analysis-2026-12-27.md` | panic 取证主档案（ADDENDUM 1-15=六根因全链+实机证明，含 v11-v13 里程碑） |
| `docs/HARDWARE_FACTS.md` / `docs/TODO_EVIDENCE.md` / `docs/NEGATIVE_RESULTS.md` | 事实表（逐条标证据等级）/ 待采清单 / 负结果归档 |
| `docs/S2B_RUNBOOK.md` / `docs/G1_RUNBOOK.md` / `docs/S2B_RAMBLOCK_INTERFACE.md` | RamBlock 机制轮 runbook 与 loader↔内核接口合同（D4） |
| `docs/ACPI_TABLES.md` / `docs/NVME_PCIE_PLAN.md` / `docs/FIRMWARE_MANIFEST.md` / `docs/MAC_CONFIRM_LIST.md` | 固件表解析、NVMe/PCIe 规划（S2a/S2b/S2c）、固件清单、待确认清单 |
| `docs/R2_XNU_BUILD.md` / `docs/HANDOFF_TO_MAC.md` | R2 构建路径评估、早期（Windows 采集阶段）交接说明 |
| `board.toml` / `configs/` / `dts/` / `patches/xnu/` / `feeds.toml` / `unixnu.lock` | 板定义与 ADT 合同、defconfig（含决策注释）、设备树（含来源标注）、XNU 补丁 series（SMP/仪表化/守卫）、上游 pin |
| `scripts/` | 设备侧脚本：ESP 打包、RamBlock staging+存储 bindings derive（build-s2b-staging.py）、stage1 stubs、**AES 绑定器**（每轮从 profile 钉死原始 kc derive 绑定+交叉核对）、fileset 取证三件套（analyze-aes-fileset-symbols / compare-aes-fragments / symbolize-fileset）、**vtable 永久闸门**（check-nrb-vtable.py / check-aes-vtable.py：逐槽对齐 27.3 二进制并禁裸引脚） |
| `porting.toml` | 移植记录（14 个 `[[area]]`，证据行 revision=完整 40 位 SHA；用 kit 仓 `scripts/porting-record.py check --device <本仓>` 做提交门禁） |
| `evidence/raw/` | 全部设备照片（逐张 sha256）；回传件（staged*.dbr/handoff.bin）不入库只记哈希 |
| `evidence/build/` | 构建产物归档：`stage1apps/`（UniXNU.efi+DarwinBoot.efi=打包输入）、`s2bstage/`、内核/panic 分析档案 |
| `evidence/s2b/` / `evidence/g1/` / `evidence/acpi/` / `evidence/dsdt/` / `evidence/baseline/` / `evidence/upstream/` | 机制轮核对链、UEFI Shell 观测、ACPI 原始表与 DSDT、基线快照、mainline 快照+provenance.csv |
| `s2b_proto/` / `tools/` / `board/` | S2b 双模原型（含 edk2 真建的 S2bStage.efi 源码）、G1 探针与 s2b_pack 工具、stage1 应用 dsc 与 i2c-map |

## 证据分级与红线

沿用 `UniXNU/LLM-Docs` CONTRIBUTING 的五级：设计推断、源码审查、构建单测、单轮实机、
A/B 交错或完整实机回归。**Windows 侧观测不等于 XNU 实机通过**；`[S]`（外部源码审查）
不等于本板事实。外部引用以完整抓取为前提（HTTP 状态、字节数、SHA-256 核对，
快照在 `evidence/upstream/`）。照片/回传转写必须主机侧比对后才可入档；负结果按
目标/方法/观测/边界/重测 入 `docs/NEGATIVE_RESULTS.md`。

脱敏：仓库文件内不含本机绝对路径、设备序列号、个人用户名、凭据；路径一律仓库相对；
卷 GUID/EUI64/MAC 已脱敏；MSDM 类凭据不入库。

硬门槛：内部 NVMe 作根卷，显示点亮含亮度控制，I2C-HID 输入可用，网络可用。
软目标：GPU 加速（GOP 兜底）、内置音频、睡眠。放弃：NPU、Continuity、内置摄像头。
