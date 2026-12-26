# s2b_proto — S2b 一级暂存原型（host 逻辑层 + UEFI 薄层）

清单 2（接口文档 §4A-4）的板端一级扩展原型。共享逻辑层经 `s2b_std.h` **无依赖双模**：
主机侧 `sh test/run.sh` 单测；edk2 侧（`-DS2B_UEFI`）与 `uefi/S2bStage.c` 一起编为 UEFI 应用。

运行 / run:

```sh
sh test/run.sh          # 主机侧：构建 + selftest + 打包/校验/seedIdentity 对照 + 对抗用例
```

覆盖 / coverage:

- `sha256.c`、`crc32.c`：自实现原语，测试对 shasum 与 RFC 定义值（K 表按立方根定义程序化生成）。
- `gpt.c`：保护性 MBR + GPT 头/条目解析，双 CRC32 校验（512B 扇区）。
- `identify.c`：接口文档 §3 定位规则（seg6/dev0fn0/ns1 前缀，EUI64 通配，排除清单；文本谓词，
  设备端由 `uefi/S2bStage.c` 用 `ConvertDevicePathToText` 喂入）。
- `dbrdisk1.c`：DBRDISK1 打包（4 KiB 页零抑制、extent 合并）+ 校验器
  （逐条镜像 DarwinBoot `RamdiskLayout()` 与内核 `ramPackedLayout()`）+ `seedIdentity`
  （镜像 `SeedDisk.h`；两条路径都有独立 Python 参考比对——第十九轮大种子比对抓到并修复了
  "extent 内部零页上游不驻留不哈希"的真 bug，见 `test/make_bigseed.py`）。
- `rbdesc.h/.c`：通道 B 交接块（`URB1`）主机逻辑层——序列化 + 结构自洽校验 + 访问器；
  selftest 含正反映射与 10 项单点损坏全部拒绝。内核适配类未实现（本文件只是它的输入格式合同）。
- `adt.h/.c`：Apple ADT 走查器（边界+尾账全检查）；与 `tools/s2b_pack/adt_slots.py` 做双向
  偏移对拍（`ADTWALK PASS`），`probe adtfind/adtpatch` 可在主机侧演练 `.adt` 原地补丁。
- `rbwin.h/.c`：通道 B 内核适配**纯逻辑核**（构建单测级）——setup（map/存活闸门、统一
  blockSize、绝对 LBA 排序、重叠拒绝）/ read（两遍契约，窗口外 EIO 不动目标缓冲）/
  verify（逐窗 SHA-256 重算，通道 B 的 D4 钩子）。
- `kernel/rbwin_xnu_skeleton.cpp`：XNU 侧 `IOBlockStorageDevice` 骨架（**设计推断级文本，
  本仓不编译**；模式逐段引用上游 NativeRamBlock 行号；TODO O1-O4：服务匹配、存活性门、
  窗口归还排除、只读合同）。
- `uefi/S2bStage.c` 通道 B 写路径（第二十轮）：`winb` manifest 键 → 逐窗独立
  `EfiRuntimeServicesData` 缓冲 + SHA-256 → `URB1` 块（自洽校验）→ 引导卷
  `<KernelPath>.adt` 的 `RamBlockWindows` 槽 16 字节原地补丁（缺槽即报错并给出打包命令）；
  通道 A 原样保留，Request 按通道分支（B：`Ramdisk=NULL`）。
- `test/make_fixture.py`：合成 GPT 磁盘（四分区、含零洞/稀疏模式），期望值独立计算。
- `test/run.sh`：`-Wall -Wextra -Werror` 构建 + selftest + 正反向用例（6 个对抗性损坏 blob 全部拒绝）。

UEFI 薄层（`uefi/`，通道 A 全链路）：

- `S2bStage.c` + `S2bStage.inf`（UEFI_APPLICATION）：ESP ASCII manifest → §3 规则定位内部整盘
  BlockIo（BLKx 别名/EUI64/串号一律不用；含 `/HD(` 的分区视图过滤）→ GPT → 分区 GUID →
  DBRDISK1 打包 → `EfiRuntimeServicesData` 运行时副本 → `seedIdentity` 上屏（D4 验收钩子）→
  可选 ESP 诊断落盘（唯一写入对象；内部盘只读，从不 WriteBlocks/Sanitize）→
  LoadImage/StartImage `DarwinBoot.efi` → 定位 loader 协议 → `Request->Ramdisk` 交接。
  协议结构/GUID 逐字复制自 `evidence/baseline/unixnu-app/UniXNULoader.h`
  （`ccmd16/UniXNU` @ `0ae5817064e64896e2bdb1b73ec5bbce6d7d68ff`），本地 STATIC 声明不依赖上游 .dec。
- `manifest.example.txt`：manifest 键位样例（`part` 用分区 GUID 文本，绝无串号/EUI64）。
- 真机构建（2026-12-25 第十八轮，**已通过**）：`../board/edk2/S2bStage.dsc`（module-only DSC）+
  本包 `S2bProto.dec`，edk2 `ad79787acf3995160bfb2656b2dfccc1658b52cb`（完整树）+ Arm GNU
  Toolchain 13.2.rel1（aarch64-none-elf），`build -a AARCH64 -t GCCNOLTO -b RELEASE` →
  `S2bStage.efi` 61,440 B（PE32+ AArch64，subsystem 10）；产物与 provenance 见
  `../evidence/build/s2bstage/`。上游漂移处理：GCC5 已移除；`BaseCpuLib`→`CpuLib`；
  新增 `StackCheckLib`/`StackCheckFailureHookLib`；GCC13 下 BasePrintLib 发真 `memcpy` 调用
  且本树无 ArmPkg CompilerIntrinsicsLib——本包自带 `uefi/IntrinsicsLib` shim，
  BaseMemoryLib 实例用 `BaseMemoryLibOptDxe`（AArch64 汇编）。

已知简化（真机版必须处理）：`blockSize` 固定 512（须改运行时读 `Media.LogicalBlockSize` 并处理 IoAlign）；
不校验备份 GPT；DTB 供给未接（`Request->DeviceTree` 留 NULL——这正好符合 DarwinBoot 合同，见接口文档 §4A-6）；
窗口末未对齐时 floor 到页并打印告警。

证据等级：主机侧 **构建单测级**（2026-12-25 全过：extent 数/blob 尺寸/seedIdentity 与独立参考逐字节一致）；
UEFI 层 **编译/链接级**（真实 edk2 工作区完整构建通过，产出 EFI 二进制；从未上机）。尚未触及任何真实设备或固件。

---
EN: Prototype of the S2b first-stage extension (interface doc §4A item 4). The shared logic builds
dependency-free in dual mode via `s2b_std.h`: host unit tests (`sh test/run.sh`, `-Werror`, packer /
validator / seedIdentity parity — both the ≤2 GiB and the big-seed paths — against an independent
Python reference (the big-seed comparison caught and fixed a real interior-zero-page semantics bug,
see `test/make_bigseed.py`), channel-B `rbdesc` round-trip plus 10 single-byte corruptions all
rejected, and 6 adversarial DBRDISK1 corruptions rejected) and edk2 (with `-DS2B_UEFI`).
Channel B end-to-end shape is now real code (round 20): `winb` manifest windows → per-window
EfiRuntimeServicesData buffers + SHA-256 → URB1 handoff block → in-place `RamBlockWindows` patch of
`<KernelPath>.adt` on the boot volume via the shared `adt.{h,c}` walker (offset-pinned against
`tools/s2b_pack/adt_slots.py` in the host suite). Channel A remains the default path.
The kernel-side adapter exists as (a) a unit-tested pure-logic core, `rbwin.{h,c}` (setup with a
map/liveness callback, two-pass windowed reads with EIO-on-gap, per-window SHA-256 verification —
the channel-B D4 hook), and (b) a design-inference XNU skeleton,
`kernel/rbwin_xnu_skeleton.cpp` (IOBlockStorageDevice subclass following upstream patterns,
read-only, TODOs O1-O4; never compiled here). `uefi/S2bStage.c` + `S2bStage.inf` are the thin UEFI layer:
manifest → §3-based internal whole-disk BlockIo location (device path only, never aliases/EUI64/
serials) → GPT → DBRDISK1 pack → EfiRuntimeServicesData copy → seedIdentity printed (D4 hook) →
optional diagnostic blob on the ESP (the only volume written; internal disk read-only) →
DarwinBoot handoff via the UniXNU loader protocol (struct/GUID copied verbatim from the pinned
snapshot). Evidence levels: host = build and unit test; UEFI layer = compile/link — a full edk2 workspace
build passes (edk2 `ad79787` + Arm GNU 13.2.rel1, `board/edk2/S2bStage.dsc`, `-t GCCNOLTO`,
output `S2bStage.efi` 61,440 bytes PE32+ AArch64 under `../evidence/build/s2bstage/` with
provenance; upstream drift handled via `uefi/IntrinsicsLib` shim and BaseMemoryLibOptDxe).
Earlier header-only syntax checks also stayed green. Not yet: big-seed reference parity, DTB
provisioning (DeviceTree=NULL matches the DarwinBoot contract), channel-B adapter, anything on
the target device.
