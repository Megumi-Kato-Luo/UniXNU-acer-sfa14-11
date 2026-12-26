# S2b loader ↔ 内核 RamBlock 交接接口（草案，2026-12-25）

状态：**Draft**。除明确标注"固件观测级/单轮实机"的行外，本文全部为**设计推断**，待第一轮实机（G9/P1 所在批次之后的 S2b 轮）判定。
目的：落实 D4 决定（S2b 的 `EFI_BLOCK_IO` 读取放 **loader 阶段**，见 `docs/NVME_PCIE_PLAN.md` §7 D4）的接口合同：
loader 在 `ExitBootServices` 前把内部 NVMe 的**指定字节区间**暂存进 RAM，把清单与缓冲以可发现的方式交给内核；
内核用 UniXNU 目录既有组件（`RamBlock`/`NativeRamBlock`，见基线 `drivers/RamBlock/`）挂载 RAM 根。**内核在 S2c 前不承担存储驱动职责。**

## 1. 输入事实（本轮已收口，等级标注）

| 输入 | 值 | 等级 |
| --- | --- | --- |
| 整盘句柄 | `PcieRoot(0x6)/Pci(0x0,0x0)/Pci(0x0,0x0)/NVMe(0x1,<EUI64>)/`，协议集 BlockIo/BlockIo2/DiskIO/DiskIO2/DiskInfo/StorageSecurityCommand | 单轮实机（UEFI Shell，run4） |
| 分区表 | GPT，HD1..HD4 全部有分区句柄；LBA 与 `evidence/partitions.csv` 字节级吻合；分区 GUID 见 `evidence/g1/01_run4_findings.txt` | 单轮实机 |
| 文件系统可见性 | `SimpleFileSystem` 仅 ESP（HD2）。NTFS/APFS 对固件不可见 ⇒ **暂存必须走 raw BlockIo 按 LBA 读** | 单轮实机 |
| 内存 | Available 31.02 GiB；`0x880000000` 起 30 GiB 连续块；≤4 GiB 段最大约 445 MiB（**2026-12-25 快照**） | 单轮实机（memmap） |
| 别名警示 | BLKx/FSx 别名跨启动漂移 | 单轮实机 |
| 干扰项 | `VenHw(7CCE9C94-…)` 虚拟块家族（约 77 个小分区）；U 盘自身 `Pci(0x83,0x0)/USB(…)` | 单轮实机 |
| 基线交接先例 | `pack-stage1-esp.py`：打包的 ADT 在 `/chosen/memory-map` 留**恰一个 16 字节空槽**（TrustCache；可加 GpuAddon），boot 时由 loader 填地址 | 源码审查（`evidence/baseline/repo/tools/pack-stage1-esp.py`） |
| 内核侧组件 | `NativeRamBlock` + `YogaDataOverlay`（稀疏页树、种子 `transfer(Seed&, …)`、journal 串行化 `gate`） | 源码审查（`evidence/baseline/repo/scripts/build-yoga-usb-storage.py`、`package/yoga-usb/YogaDataOverlay.h`） |

**缺口已收口（2026-12-25 源码审查，钉定快照 `evidence/baseline/ramblock/`）**：目录（`evidence/upstream/components-unixnu-main.toml`，
`UniXNU/UniXNU` main `ccd2dc1b…`）把 `RamBlock` 组件钉在 **`UniXNU/RamBlock` @ `847e7207056bd9d2b93543b43cc272fdf6ebf57d`**，
`os_abi` 含 `macos-27.3-26C5035r`（与目标 OS 一致）。原生交接合同（源码审查级）：

- `NativeRamBlock::start` 从 DT `gIODTPlane` 的 **`/chosen/memory-map`** 读属性 **`PackedRAMDisk`** 或 **`RAMDisk`**
  （值均为 16 字节：u64 物理地址 + u64 长度；页对齐；必须落在 XNU 物理窗口 `gPhysBase..gPhysSize` 内；两者同时存在则拒绝 start）。
- packed blob 格式 **"DBRDISK1"**：magic 8B、version u32=1、page u32=4096、逻辑字节 u64（4 KiB 对齐、≤2^40）、
  extent 数 u64（≤65536）、extent 表 {at,len}（4 KiB 对齐、升序不重叠）、数据区紧随且尾账精确闭合；
  **blob 本身 ≤256 MiB**；逻辑 >2 GiB 走 `SeedDisk` 大种子路径（只保留非零页）。
- 导入后内核自行计算种子 SHA-256，导出全局 **`native_ram_block_seed_sha256`**——D4"两侧哈希一致"验收直接有这个钩子
  （loader 侧按 `SeedDisk.h` 的 `seedIdentity` 规则算：≤2 GiB 全字节哈希；更大用 `SHNGSEED2` 头+非零页哈希）。
- 相关 boot-args：`data-fua`（写直达）、`data-reset`、`boot-payload-release`（打包种子导入后归还 loader 内存）。

## 2. 角色与生命周期

```
[loader（UEFI Boot Services 阶段）]                [内核（XNU，ExitBootServices 之后）]
定位整盘句柄（§3 匹配规则）                         RamBlock 以交接清单为"种子源"呈现虚拟块设备
读取 GPT → 校验 CRC32 → 匹配分区 GUID               挂载 RAM 根（只读；窗口外读返回 EIO）
按 manifest 逐区间 BlockIo.ReadBlocks               逐区间重算 SHA-256，与清单一致才放行挂载
分配 EfiRuntimeServicesData 缓冲 + 计算 SHA-256     VerifiedRoot 链按既有流程校验
写交接块（§4）→ 填 ADT chosen 槽 → ExitBootServices  不访问任何 BlockIo/DiskIO 协议
```

暂存缓冲一律 `EfiRuntimeServicesData`（跨 `ExitBootServices` 存活）。**不申请 `EfiPersistentMemory`，不触碰 UEFI 变量。**

## 3. 设备定位规则（硬合同）

1. 枚举所有安装 `EFI_BLOCK_IO_PROTOCOL` 的 handle；按**设备路径**过滤：必须以
   `PcieRoot(0x6)/Pci(0x0,0x0)/Pci(0x0,0x0)/NVMe(0x1,*)` 开头——**`NVMe()` 内的 EUI64 一律通配**，
   禁止把 EUI64/串号写进代码、manifest 或日志（脱敏规则）。
2. 交叉校验（可警告不可硬失败）：DiskInfo 型号串包含 `KINGSTON OM8PGP41024Q-A0`（固件观测级；换盘/换批次会变）。
3. **排除清单**：`VenHw(7CCE9C94-…)` 家族、`Pci(0x83,0x0)/USB(…)`（U 盘自身）、一切 `MemoryMapped(...)`/`Fv(...)`/`F0:` 类固件卷。
4. **禁止**用 BLKx/FSx 别名寻盘（跨启动不稳定，负结果 16 附带发现）。
5. **红线**：任何路径不得打开/调用 `EFI_STORAGE_SECURITY_COMMAND_PROTOCOL`（Sanitize/Erase 类）；不得对内部 NVMe 发起写请求
   （S2b 全阶段只读；写路径属 S2c，需机主单独授权+备份）。

## 4. 交接通道（loader → 内核；§1 收口后定为 A/B 两条）

**通道 A（原生，零新增内核代码）**：属性名与槽格式已由源码定死——打包期在 ADT `/chosen/memory-map`
按 `pack-stage1-esp.py` 的空槽机制新增 **`PackedRAMDisk`** 16 字节槽（u64 物理地址 + u64 长度），
boot 期 loader 填地址；指向一个 loader 生成的 **DBRDISK1 packed blob**（extent 表 + 零抑制数据区；
blob ≤256 MiB、物理连续、页对齐、`EfiRuntimeServicesData`）。`NativeRamBlock` 直接把它呈现为块设备。
适用：Data 种子、以及一切打包后 ≤256 MiB 的暂存镜像。

**通道 B（扩展，需本板内核适配）**：APFS System 几乎全为非零页，打包 blob 必超 256 MiB（设计推断；
实测待 macOS 安装后定），因此根卷窗口暂存走自定义交接块——发现方式沿用同一节点：新增属性
`RamBlockWindows`（16 字节指向交接块）。交接块（物理连续，≤64 KiB，同样 `EfiRuntimeServicesData`）：

```c
struct RbHeader {            // loader 填；内核先验 magic/version/长度自洽
  uint32_t magic;            // 'URB1'（UniXNU RamBlock v1）
  uint32_t version;          // 1
  uint32_t descCount;
  uint32_t flags;            // bit0: 完整分区模式为默认语义
  uint8_t  diskGuid[16];     // 整盘 GPT disk GUID（读自暂存的 GPT 头）
  uint64_t wholeDiskLbaCount;
};
struct RbDescriptor {        // 每暂存区间一条
  uint8_t  partGuid[16];     // 所属分区 GPT GUID（公共标识，允许入库）
  uint64_t partLbaStart;     // 分区起点（LBA，来自暂存 GPT）
  uint64_t windowLbaOff;     // 窗口在分区内的 LBA 偏移（整分区模式为 0）
  uint64_t windowLbaCount;   // 窗口长度（LBA）
  uint64_t bufferPhys;       // 暂存缓冲物理地址（页对齐）
  uint64_t bufferBytes;      // = windowLbaCount * blockSize
  uint32_t blockSize;        // 读自 Media.LogicalBlockSize（本板观测=512，仍须运行时取值）
  uint32_t mediaId;          // Media.MediaId（区分同盘句柄）
  uint8_t  sha256[32];       // loader 对缓冲内容计算
  uint32_t coverage;         // FULL=1 / PARTIAL=2
  uint32_t reserved;
};
```

通道 B 是本文档新加的扩展机制（源码里没有对应消费方）：内核侧需要一个"窗口 descriptor → 块设备"的适配类
（或给 `NativeRamBlock` 增加窗口种子源）。在它落地并通过单测前，通道 B 全部按设计推断对待。
选择规则：打包 blob ≤256 MiB 的内容**一律优先走通道 A**（原生、有并发测试套件 `Test/*.cpp` 背书）；
只有超出上限的根卷窗口暂存才走通道 B。

### 4A 引导链归属（2026-12-25 DarwinBoot 与工具链源码审查；快照 `evidence/baseline/darwinboot/`、`evidence/baseline/unixnu-app/`）

```
原厂 UEFI → EFI\BOOT\BOOTAA64.EFI = UniXNU.efi（一级应用，读 EFI\UniXNU\unixnu.toml）
          → 装载 Payloads\DarwinBoot.efi（UEFI_DRIVER，产出 gUniXNULoaderProtocolGuid）
          → UNIXNU_LOADER_BOOT_REQUEST{Volume, KernelPath, Ramdisk+RamdiskSize, BootArgs}
          → DarwinBoot：RamdiskLayout 校验 DBRDISK1（与内核侧同一约束）→ 放置内核/Ramdisk
            → 填 ADT /chosen/memory-map 槽（RAMDisk xor PackedRAMDisk、TrustCache、GpuAddon、
              RootPolicies、darwinboot-memory-size/floor/excluded、darwinboot-loader-inputs）
          → ExitBootServices → XNU
```

要点（源码审查级）：

1. **槽由打包期预置、DarwinBoot 在 boot 时填**：`AdtNode()` 扫描记录属性偏移并逐一写入物理地址；
   `PackedRAMDisk` 置 KeepPacked（blob 不展开，原样交给 `NativeRamBlock` 大种子路径）。
2. **Data 种子零新代码**：`unixnu.toml` 的 `[[entry]] initrd = "Payloads/<seed>.img"` 就是基线既有通道
   （Yoga 的 `scratch-data.img`；其 `.github/workflows/macos-data-seed.yml` 给出完整离线配方：
   取 macOS IPSW → `ipsw fw aea` → 构建 APFS Data 种子 → 打包）。本板复用即可，前提是在自己的
   ADT/打包里**预置 `PackedRAMDisk` 空槽**（`pack-stage1-esp.py` 机制）。
   版本注意：该 workflow 钉 DarwinBoot `59fcf5d`，组件目录钉 `847e7207`——以目录钉版为准，
   首次实构建时对种子格式做一次校验。
3. **一级应用现有输入面**：`initrd` 只支持"引导卷上的文件"（Config.c 拼路径读入 pool buffer）；
   `[[block_slice]]`（`UniXNUBlockSlice.h`：分区路径 + 厂商设备路径节点，携带 StartingLba/NumberOfBlocks，
   `writable` 默认 false 与红线一致）能把分区切片发布为**只读固件 BlockIo 视图**，但它不复制进 RAM、
   也不直接传给内核。
4. 结论：**"从内部 NVMe 读窗口暂存"必须板端扩展**（符合 B2"板仓先行"）：给一级应用加新入口
   （按 §3 规则定位内部盘 → 读 GPT/窗口 → 产 DBRDISK1 blob（≤256 MiB 时走通道 A）或通道 B 清单），
   落点=UniXNU.efi 的板端分叉；证明后可向目录组件提 Draft PR。原 §8-2"填槽代码在哪"就此收口：
   **填槽的是 DarwinBoot（现成），要新写的是喂给它的板端一级扩展**。
5. DarwinBoot 内存窗口机制（`MemoryWindow.h`；README 称支持至 16 GiB 高银行窗口）会把"已验证且整个
   落在窗口内"的输入归还为 XNU 可用内存（`darwinboot-loader-inputs` + excluded 表联动）——
   通道 B 的暂存缓冲被内核适配器持续引用，适配类必须让其保持 excluded 状态，勿被归还。
6. **ADT 槽填充=严格原地补丁（第十八轮源码审查补充）**：`Boot()` 自己从卷上读 `<KernelPath>.adt`
   （≤16 MiB），并且 **`Request->DeviceTree` 非 NULL 直接 `EFI_UNSUPPORTED`**（Kexts 非空同样拒绝；
   还要求 `DarwinCurrentEl()==4` 的运行环境前提，实机顺带核验）。`AdtNode()` 只**寻找既有属性**记录
   payload 偏移，填值是 `WriteUnaligned64` 成对改写 16 字节（phys,len），ADT 结构从不扩缩——所以
   **一切槽必须在打包期以正确长度（16B 零值）预置**。`S2bStage.c` 传 `DeviceTree=NULL` 与此合同一致。
7. **配对存在规则（同上）**：`Request->Ramdisk != NULL` ⇔ ADT 里必须有零值 `RAMDisk`/`PackedRAMDisk` 槽
   （槽在而输入缺、或输入在而槽缺/非零，一律拒绝）；`TrustCache` 槽 ⇔ 卷上有 `<KernelPath>.trustcache`
   文件（基线 `check_trust_mapping` 断言的正是这个对称性）。属性名用 `PackedRAMDisk` 会同时置
   KeepPacked，blob 必须是 DBRDISK1 packed 格式——与我们通道 A 的输出正好一致。
8. **本板打包期预置工具已落地**：`tools/s2b_pack/adt_slots.py`（纯 Python，无 UniXNU 依赖）：
   FDT→ADT 转换器 + `place`（预置 `PackedRAMDisk`/可选 `TrustCache`(配对开关)/`RamBlockWindows`
   16B 零槽）+ `check`（镜像基线断言）+ `fill`（同长原地补丁，镜像 `WriteUnaligned64` 合同）。
   selftest+端到端全过（构建单测级）。通道 B 的 `RamBlockWindows` **运行期填法**由此定形：
   loader 分配交接块后把 (phys,len) `fill` 进 ESP 上的 `.adt`（启动卷写入，红线只保护内部盘），
   再 StartImage DarwinBoot（它每次 Boot 重新读文件）——残留旧地址由内核适配类的
   magic/自洽/内存图校验兜底。此路径属设计推断，待实机验证。

## 5. 暂存 manifest（读什么）

manifest 是 loader 的输入清单（打包期生成、存 ESP，与 loader 同盘），**不含**任何盘串号/EUI64：

- **MUST**：GPT 主+备头与分区数组（内核校验用）。
- **MUST**：macOS 根卷窗口（S2b 验收对象）。两种模式：
  - **FULL**：整分区暂存。容量前提：卷字节数 ≤ 可用连续块。本轮 memmap 快照下 30 GiB 连续块可覆盖 ≤~28 GiB 的
    APFS System 卷（设计推断；实装时按运行时 memory map 判定，**不硬编码 `0x880000000`**——那是快照不是合同）。
  - **PARTIAL**：窗口列表（如 APFS superblock + 元数据根 + 启动必需的 B-tree 区间）。窗口外读返回 EIO。
    哪些窗口"够用"属 S2b 实测课题，先按 FULL 走。
  - 通道选择（§4）：这两模式都超 packed blob 256 MiB 上限时走通道 B；实测 System 打包后 ≤256 MiB 则改走通道 A。
- **MUST**：Data 种子——**直接生成 DBRDISK1 packed blob 走通道 A**（这正是原生设计对象：数百 GiB 磁盘只存非零页，
  extent ≤65536、逻辑 ≤2^40；`NativeRamBlock` 大种子路径原生支持）。仅用于挂载可见性与 overlay 语义；
  Data 持久化仍是 S2c 验收。
- **OPTIONAL**：System 之外的卷窗口（App/OS 若独立卷）。

内核侧适配（按 §1 源码收口后的事实）：通道 A **无需适配**——`NativeRamBlock::start` 原生消费
`PackedRAMDisk` 槽；`YogaDataOverlay` 稀疏页树/journal 语义保留（RAM 上的写进 overlay，S2b 不回放）。
通道 B 需要本板新增适配类（窗口 descriptor → `Seed`/页视图），实现前维持设计推断标注。

## 6. 缓冲分配策略

1. loader 运行时取 `GetMemoryMap`，只消费 `EfiConventionalMemory`；
2. 优先 ≤4 GiB 内连续块（固件 NVMe 驱动 DMA 对高地址行为未测，保守设计推断），不够再用高地址大块；
3. 单区间失败 → 整体失败：**不得** `ExitBootServices`，屏幕打印错误码与最后阶段后停住（对齐"负结果按实跑记录"的流程）；
4. 内存预算：manifest 生成器输出预估字节总和；loader 加上 GPT/交接块开销后与 memory map 比对，超预算直接失败。

## 7. 校验与验收（D4 验收条款的接口化）

| 层 | 动作 | 失败处置 |
| --- | --- | --- |
| loader | GPT 头 CRC32；分区 GUID 与 manifest 匹配；ReadBlocks 全区间返回成功；对缓冲重读并算 SHA-256 | 停，不进入 OS |
| 内核 | 通道 A：`NativeRamBlock::start` 自带校验（magic/版本/extent 尾账/物理窗口），并算出 `native_ram_block_seed_sha256`——与 loader 按 `seedIdentity` 规则预计算的哈希对比，就是 D4"两侧一致"的验收钩子。通道 B：交接块 magic/version/自洽；逐 descriptor 重算 SHA-256 | start 失败即无根设备，按负结果入档；哈希不符 panic 前打印 descriptor 索引与差异（脱敏，无串号） |
| 挂载 | RAM 根挂载成功 + `VerifiedRoot` 链与上游摘要一致 | 记录为 S2b 未达标，按负结果格式入档 |
| 边界 | PARTIAL 窗口外读=EIO；对内部盘的写请求数=0（审计点：loader 与内核都不得发 WriteBlocks/Sanitize） | 视为红线违规，立即停止该轮 |

## 8. 开放项（先注册，后收口）

1. ~~`NativeRamBlock` 的 `Seed`/`Descriptor` 精确签名~~ **已收口（2026-12-25 源码审查，§1）**。新开放项：
   macOS 安装后实测 System 卷的 DBRDISK1 打包尺寸（决定根卷走通道 A 还是 B）；通道 B 适配类：
   主机逻辑核 `s2b_proto/rbdesc.*`+`rbwin.*` 已有单测（2026-12-26），XNU 骨架
   `s2b_proto/kernel/rbwin_xnu_skeleton.cpp` 已成文（**设计推断级、不可编译**，含 O1-O4 待办）；
   待内核内真实编译/接线与实机验证。
2. ~~填 ADT 槽的 loader 代码落点~~ **已收口（2026-12-25 源码审查，§4A）**：填槽方=DarwinBoot（现成，
   `AdtNode()`+`RamdiskLayout()`）；待新写的=板端一级应用扩展（向 `UNIXNU_LOADER_BOOT_REQUEST.Ramdisk`
   喂 blob/清单）。`RamBlockWindows` 槽的打包期预置沿用 `pack-stage1-esp.py` 机制（需扩展到本板打包）。
   **2026-12-25 第十八轮**：本板预置/校验/原地 fill 工具已落地 `tools/s2b_pack/adt_slots.py`
   （构建单测级；机制细节见 §4A 第 6-8 条）。
3. XNU EFI stub 是否原样保留 `EfiRuntimeServicesData` 区域映射——基线 patch 快照里未见反证，实机验证。
4. `Media.IoAlign/BlockSize` 运行时确认（本板观测 512；`hdinfo` 未采，若下批实机顺带补采）。
5. W3 ESP 文件列举仍是 manifest 生成器的输入之一（管理员侧顺带项）。

6. boot-args 面：`boot-payload-release=1` 可让打包种子导入后归还 loader 内存（省 32 GiB 机上的常驻占用），
   但基线记录"corecrypto POST seal 禁止随意改 boot-args"——新增该参数需按基线流程走验证。

## 10. 原型状态（2026-12-25，构建单测级 + UEFI 编译级）

`S2b 清单 2` 的纯逻辑层原型已落地并通过主机侧单测：`s2b_proto/`（构建 `-Wall -Wextra -Werror`；
DBRDISK1 打包/校验逐条镜像两侧上游实现；`seedIdentity`（≤2 GiB 路径）与独立 Python/hashlib 参考
逐字节一致；extent 数与 blob 尺寸匹配；6 个对抗性损坏 blob 全部拒绝；定位规则 §3 通过 accept/reject 用例）。
共享逻辑层经 `s2b_std.h` 改为**无依赖双模**（主机 / edk2 同一套源码）。

UEFI 薄层已写就：`s2b_proto/uefi/S2bStage.c` + `S2bStage.inf`（UEFI_APPLICATION）——通道 A 全链路：
ESP 上 ASCII manifest（§5 键位，样例 `uefi/manifest.example.txt`）→ 按 §3 设备路径规则定位内部整盘
（BLKx 别名/EUI64/串号一律不用；含 `/HD(` 的分区视图过滤）→ GPT 解析 → 分区 GUID 匹配 →
DBRDISK1 打包 → `EfiRuntimeServicesData` 运行时副本 → `seedIdentity` 上屏（D4 验收钩子）→
可选 ESP 诊断落盘（唯一写入对象，内部盘只读）→ LoadImage/StartImage `DarwinBoot.efi` →
`gUniXNULoaderProtocolGuid` 定位 → `Request->Ramdisk` 交接。协议结构与 GUID 逐字复制自钉死快照
`evidence/baseline/unixnu-app/UniXNULoader.h`（本地 STATIC 声明，不依赖上游 .dec）。
全部 6 个源文件在**真实 edk2 头文件**下通过 `-Wall -Werror` 语法检查
（MdePkg AArch64 include、`-fshort-wchar`；edk2 `ad79787acf3995160bfb2656b2dfccc1658b52cb`
稀疏检出，快照 `evidence/upstream/edk2-inc/`）。检查中抓出并修复 3 个真实 API 错误
（`OpenVolume`→`EFI_FILE_PROTOCOL->Open` 链、edk2 `Open` 参数顺序以头文件为准、`FAIL` 宏无条件返回缺陷）。

**真实 edk2 工作区构建已通过（同日第十八轮）**：`board/edk2/S2bStage.dsc`（module-only DSC）+
`s2b_proto/S2bProto.dec`，edk2 `ad79787` + Arm GNU Toolchain 13.2.rel1（aarch64-none-elf 交叉前缀），
`build -a AARCH64 -t GCCNOLTO -b RELEASE` 产出 `S2bStage.efi`（61,440 B，PE32+ AArch64、
subsystem 10，`file` + 头字段双验证），产物/map/provenance 在 `evidence/build/s2bstage/`。
构建撞出的上游漂移（打包链复用需知）：新版 edk2 已移除 GCC5（用 GCCNOLTO +
`GCCNOLTO_AARCH64_PREFIX`）；类名 `BaseCpuLib`→`CpuLib`；新增 `StackCheckLib`+
`StackCheckFailureHookLib` 依赖；GCC13 下 MdePkg BasePrintLib 发出真 `memcpy` 调用而此树无
ArmPkg CompilerIntrinsicsLib——板端自带 `s2b_proto/uefi/IntrinsicsLib` shim，且 BaseMemoryLib
实例改用 `BaseMemoryLibOptDxe`（AArch64 汇编）。这仍是**编译/链接级**证据；从未上机。

**大种子 seedIdentity 参考比对已收口（同日第十九轮）**：新增 `test/make_bigseed.py` 独立
Python 参考（逐行镜像 `SeedDisk.h`：`seedImportSparse` 的 extent 内全零页驻留跳过 +
`seedIdentity` 大路径 `SHNGSEED2`+u64(size)+逐驻留页 (idx,page) 流；另有小路径洞奇偶夹具）。
比对**立刻抓出一个真 bug**：我们的 C 版大路径此前把 extent 内部的零页也哈希了，而上游
不驻留、不哈希——已修（`dbrdisk1.c` 增加 any-check 跳过；`s2b_dbr_pack` 产物本就无此类页，
所以通道 A 自产 blob 不受影响，但外部 blob 必须按上游语义）。3 GiB 逻辑盘夹具 +
含内部零页变体 + 小路径洞夹具全部与参考逐字节一致（`BIGSEED PASS`）。

**通道 B 交接块主机逻辑层已落地（同轮）**：`rbdesc.h/.c`——`URB1` 头的序列化/结构自洽校验
（magic/version/长度=count 尾账/blockSize 枚举/bytes=cnt×bs/phys 4 KiB 对齐/窗口∈盘内
减法防溢出/coverage 枚举/FULL⇔off=0/reserved=0）+ 访问器；probe selftest 含正反映射与
10 项单点损坏必须拒绝。内核适配类（descriptor→块设备）仍未实现——§8-1 仍开放。
证据等级不变：主机侧到构建单测级，UEFI 层到编译/链接级；设备可行仍待实机轮。

**通道 B 写路径已接入 S2bStage（同日第二十轮，编译/链接级）**：manifest 新增
`winb <partGuid> <lbaOff> <lbaCount>`（≥1 条即选通道 B）；loader 逐窗 ReadBlocks →
SHA-256 → 每窗独立 `EfiRuntimeServicesData` 缓冲 → 组 `URB1` 交接块（打包后自洽校验）→
**原地补丁**引导卷上的 `<KernelPath>.adt`：新共享模块 `adt.h/.c`（Apple ADT 走查，
边界+尾账全检查）定位 `chosen/memory-map/RamBlockWindows` 槽、写 (phys,len) 16 字节、
同长回写；槽缺失即失败并提示打包命令（`place --no-packedramdisk`——B 打包**不得**预置
`PackedRAMDisk`，否则 DarwinBoot 因"槽在无输入"直接 `EFI_UNSUPPORTED`；`adt_slots.py`
已加该开关与负断言，selftest 覆盖）。通道 A 段原样保留（`part`+`win`），Request 按通道
分支（B：`Ramdisk=NULL`）。C 走查器与 `adt_slots.py` 做**双向偏移对拍**（`ADTWALK PASS`：
同一 ADT 上 C 找到的偏移与 Python 计算完全一致，且补丁只动 16 字节；截断/坏路径拒绝）。
真实 edk2 工作区重构建通过：新 `S2bStage.efi` 69,632 B（归档+PROVENANCE 已更新，
sha256 `a5fa7327…`）；构建抓到两处新坑：GCC13 `-Wmaybe-uninitialized`（A/B 流程互斥证明
不到，A 变量声明处初始化）与 `gEfiFileInfoGuid` 必须在 INF `[Guids]` 声明才会链入定义。

**通道 B 内核适配类骨架已落地（同日晚些，第二十一轮）**：分两层——
① **纯逻辑核 `rbwin.h/.c`（构建单测级）**：`s2b_rb_setup`（复用 rbdesc 校验 +
`map` 回调做物理→可读地址与存活性闸门（内核接线时=`gPhysBase/gPhysSize` 门 +
`ml_static_ptovirt`）+ 统一 blockSize 强制 + 绝对 LBA 排序 + **窗口重叠拒绝**）、
`s2b_rb_read`（虚拟盘=整盘 LBA 空间；**两遍契约**：先验全覆盖再拷贝，窗口外/跨界/
越盘一律 EIO 且不碰目标缓冲）、`s2b_rb_verify`（逐窗重算 SHA-256 对比 descriptor——
通道 B 的 D4 验收钩子，失败只报窗口索引）。probe selftest 覆盖：邻接双窗跨窗读、
gap/跨界/越盘 EIO+缓冲不动、重叠拒绝、map 拒绝、篡改定位到窗、恢复后通过——全过。
② **XNU 骨架 `kernel/rbwin_xnu_skeleton.cpp`（设计推断级，本仓不编译）**：
`class RamBlockWindows : public IOBlockStorageDevice`，start() 按上游模式逐段标注
（`/chosen/memory-map` 取 `RamBlockWindows` 16B→范围门→`ml_static_ptovirt`→
setup/verify→诊断全局量→`registerService()`），`doAsyncReadWrite` 只接
`kIODirectionIn`（写=红线拒绝），`reportWriteProtection=true`，未接线处返回
`kIOReturnUnsupported` 故意响亮。四个显式 TODO：**O1** 服务匹配/attach 顺序、
**O2** 存活性门在 EFI stub 映射实机确认（§8-3）前只有 gPhysBase 硬门、
**O3** 缓冲不得被 DarwinBoot 窗口归还回收（§4A-5）、**O4** 只读合同。
配套：`rbdesc.h`/`rbwin.h` 加 `extern "C"` 守卫、`s2b_std.h` 助手加显式 cast
（C++ 下 `void*` 不隐式转换——真抓到的兼容 bug，三向验证：主机套件/UEFI 语法/
`c++ -fsyntax-only` 全绿）。

尚未实现/尚未验证（其余历史"尚未"项已由上面第十九/二十段收口）：
DTB 供给（`Request->DeviceTree` 目前留 NULL）、通道 B **内核侧**适配类。证据等级到"编译级"为止；
任何"设备可行"的声明仍待实机轮。

## 11. 引用

`docs/NVME_PCIE_PLAN.md` §1 B1/§4 G1/§7 D4；`docs/ACPI_TABLES.md` §1/§2/§6；`evidence/g1/01_run4_findings.txt`；
`evidence/partitions.csv`；`porting.toml` storage/pcie area；基线快照 `evidence/baseline/repo/tools/pack-stage1-esp.py`、
`evidence/baseline/repo/scripts/build-yoga-usb-storage.py`、`evidence/baseline/repo/package/yoga-usb/YogaDataOverlay.h`
（`ccmd16/UniXNU-yoga-slim7x` main `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5`）；
RamBlock 组件钉定源码快照 `evidence/baseline/ramblock/`（`UniXNU/RamBlock` @ `847e7207056bd9d2b93543b43cc272fdf6ebf57d`：
`NativeRamBlock.cpp`、`SeedDisk.h`、`SparseDisk.h`、`DirectDisk.h`、`PersistOverlay.h`、`README.md`）；
目录 `evidence/upstream/components-unixnu-main.toml`（`UniXNU/UniXNU` main `ccd2dc1b4e25d518e007812f39ce375164c8cebe`）；
组件页快照 `evidence/upstream/site-drivers-ram-block.html`（https://unixnu.com/drivers/ram-block）；
一级链快照 `evidence/baseline/darwinboot/`（`UniXNU/DarwinBoot` @ `980cb3c640e5e3945384a42aef4b3e5173acbd07`：
`DarwinBoot.c`、`PackedRamdisk.h`、`MemoryWindow` 引用、`LoaderInputs.h` 等 8 文件）与
`evidence/baseline/unixnu-app/`（`ccmd16/UniXNU` @ `0ae5817064e64896e2bdb1b73ec5bbce6d7d68ff`：
`UniXNU.c`、`UniXNUBlockSlice.h`、`UniXNULoader.h`、`UniXNURamDiskDxe.c`、`Boot.c`、`Config.c`）；
Data 种子先例 `evidence/baseline/repo/.github/workflows/macos-data-seed.yml`。
