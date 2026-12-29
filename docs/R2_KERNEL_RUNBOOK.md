# R2 内核上板轮（bring-up）操作规程

状态级别：bundle v2 已实机首跑（菜单→DarwinBoot→内核文本→`PE_init_iokit` 窗口内 panic，
见 `evidence/build/r2-plain-panic-analysis-2026-12-27.md`）；v3 加入 `native-panic-live-esr`
补丁（panic 首两行打印硬件现场 ESR/FAR/SP/SPSR），实跑解码后**根因①=SoftwareAES 钉死绑定悬空**
（ADDENDUM 1/2）；v4=本仓绑定器修复轮，实机确认**旧站点消失**（启动 23 s→59.8 s，根 kext
meta 注册链完整走完），新现场②锁定**根因②=DTS intc 携带 Linux 惯例 `interrupts` 属性 →
IODT NULL parent**（ADDENDUM 3）；v5=esp-2026-12-27d 已实跑：**根因②实机证明消失**，XNU 首次走完
`PE_init_iokit` 到达 bsd_init 的 `04 MAC policy init`，新现场③=image4r 缺 `crypto-hash-method`
直接 panic（ADDENDUM 4）；v6=esp-2026-12-28 已实跑：**根因③实机证明消失**（跨过 04），XNU 首次到达
`09 BSD entry`，新现场④=链接器 veneer 被合并器 `__LINKEDIT` 吞掉致 NativeAES 构造调用悬空
（ADDENDUM 5）。本节工件为 **v7**=根因④修复轮（绑定器发跳转垫片，kernel 重链；哈希表见 §0）。
证据规则沿用全局约定：照片→回传→哈希入 `evidence/raw/`；两侧哈希必须**同 boot 闭环**
（固件每次 boot 重写 ESP 上的 `PersistentInfo.bin`，跨 boot 内容哈希必变）。

## 0. 工件（主机已产出并验证；当前=v11 目录 `out/acer-sfa14-11/esp-2026-12-29b/`）

本节工件为 **v11**=ABI 资格化轮，**已实跑两轮全部通过（2026-12-29，ADDENDUM 12：两屏零 panic，[seed] NRB 行 `released=0` 与主机恒等一致=介质链实机闭环）**（ADDENDUM 11：v10 实机证明根因⑤修复**生效**（[plain] 无 panic、
IOKit 抵达并启动 IOBlockStorageDriver），[seed] 新 panic=**根因⑥**：feed 公共存储头里
`#if TARGET_OS_OSX` 门控的 4 个虚拟（doLockUnlockMedia/reportLockability/reportPollRequirements/
doDiscard）在 iOS triple 编译下缺席，我们类 vtable 与 27.3 二进制类逐槽漂移 −1..−4，
handleStart 在 vptr+0x8f8 要 reportRemovability 拿到漂移槽的 setWriteCacheState 签名指针
→PAC 炸。修复=prepare-storage-headers.py 资格化（4 门强制打开+头 sha 重算）；
永久闸门 `scripts/check-nrb-vtable.py` 在 v11 内核 PASS（50 槽逐一对齐））。
v10=esp-2026-12-29 已实跑两轮（plain 终态无 panic；seed handleStart PAC，两照 sha 见 ADDENDUM 11）。
v11 判定点=[seed] 不再出现 PAC panic（`XNU PANIC` 行消失），介质链走完 attach→start→（handleStart
通过后）root-wait 依旧属预期；[plain] 应保持无 panic 深终态。

| 文件 | 大小 | sha256 |
| --- | --- | --- |
| `esp/EFI/BOOT/BOOTAA64.EFI` | 126,976 | `1d52560f5e86288955e485c4c6a468b0f400fe5e3ee92608141a70e8470d1519`（不变） |
| `esp/EFI/UniXNU/Payloads/DarwinBoot.efi` | 61,440 | `d6149308c1fcdd71282eb3185efb75ff9096cae6c423f5bff9d877623c8a70bd`（不变） |
| `esp/EFI/UniXNU/Payloads/kernel.plain.macho` | 142,655,488 | `8b4f26ef4ca12ce30ef07feb7501c17e5fcab8a40fe181c7340c2152859d4d27`（=kernel.macho） |
| `esp/EFI/UniXNU/Payloads/kernel.plain.macho.adt` | 16,508 | `c96c390e70c3daac5e345774ccd745cdf68743aea38119f4a3c8b184de1340b8` |
| `esp/EFI/UniXNU/Payloads/kernel.macho` | 142,655,488 | `8b4f26ef4ca12ce30ef07feb7501c17e5fcab8a40fe181c7340c2152859d4d27` |
| `esp/EFI/UniXNU/Payloads/kernel.macho.adt` | 16,600 | `6dfca78b2331eef803eaf13d369b35480ffa0eb9f01a70d9ddd1cf0500c5907a` |
| `esp/EFI/UniXNU/Payloads/scratch-data.img` | 29,556,912 | `7faf0a89f56c0f3885dfdab2032f46b0c2aba4936c688e33809bbe831d112493`（不变） |
| `esp/EFI/UniXNU/unixnu.toml` | 1,121 | `ceac3981639e8c4fd6e7c78bb94cb0fac6319a667928172978a77141c282e642`（与 v8/v9/v10 相同） |

历史：v10=esp-2026-12-29（kernel 0fc57a29；根因⑤消失实机坐实+根因⑥暴露）；
v9=esp-2026-12-28d（kernel 2fd54a5a；级联消失实机坐实+根因⑤ PAC panic）；v8=esp-2026-12-28c
（kernel ada63a90 两轮实跑；A2/D4 闭环）；v7=esp-2026-12-28b（根因④消失轮）；v2-v6 见各自 bundle 与 ADDENDUM 1-6。

注意（2026-12-28 换机审计）：ADT 每次打包注入新的 `/chosen/random-seed`（kit devicetree.py:343
`os.urandom(256)`），**ADT sha256 跨打包不可复现**；打包比对锚点=尺寸+非-ADT 件哈希+`cmp -l` 差异块定位。

种子 blob（本板 2026-12-27 round-35 同 boot 回传）：`/…/staged.dbr` 29,556,912 B，
主机 `probe validate` OK（logical=33,554,432）、`probe identity` =
`7028d78a01fcd65ac4b7d22e18313136be67d2d2914ef3e7f7565ed6e9dd43ab`，
与屏幕 `seed_identity/stream_hash1/stream_hash2` 三行逐字符一致（照片曾把 `7565`
误读为 `7505`，以主机计算+复读照片为准）。blob 文件自身 sha256=`7faf0a89…12493`。

打包命令（改动任何输入后重跑，manifest 自动重验）：

```
python3 scripts/build-acer-sfa14-11-esp.py \
  --kit-root <…>/UniXNU \
  --kernel <…>/UniXNU/out/acer-sfa14-11/macos-27.3-26C5035r/acer_sfa14_11_macos/kernel/kernel.macho \
  --output-dir <…>/UniXNU/out/acer-sfa14-11/esp-2026-12-27d \
  --dtc <…>/WorkBuddy/tools-bin/dtc
# 种子闭环变体再带： --initrd <回传目录>/staged.dbr
```

内核两个变体都在 kit 工作目录：完整 prelink（上面这份，推荐首跑）与
native-only（`./unixnu build kernel --skip-prelink -D ../Macos` 随时重出，注意
clean-env 规则 `env -u PYTHONPATH`；上一轮产物会被覆盖）。历史完整镜像在各自
bundle 内保留：v2=esp-2026-12-27、v3=esp-2026-12-27b（0052d3ec…）、v4=esp-2026-12-27c、v5=esp-2026-12-27d、v6=esp-2026-12-28（v4-v6 kernel 同值 86af8ff0…）。

## 1. 上盘（同一根 S2b USB，不覆盖 S2b 轮文件）

在 Mac 上挂载 USB 的 ESP（`diskutil mount diskXs1` 之类），然后：

1. 若 `EFI/BOOT/S2BSTAGE.EFI` 不存在：先把现网 `EFI/BOOT/BOOTAA64.EFI` 复制一份为
   `EFI/BOOT/S2BSTAGE.EFI`（S2b 轮的回退链，relay `startup.nsh` 仍指向它）。
2. 把 bundle 里 `EFI/` 下全部文件复制进 USB ESP（`EFI/BOOT/BOOTAA64.EFI` 覆盖为 UniXNU；
   `EFI/UniXNU/…` 为新增目录）。复制后在 Mac 上 `shasum -a 256` 对照 manifest。
3. 弹出。

## 2. 上板序列

1. F12 一次性启动菜单 → 选 USB（和 S2b 轮完全一样；不改动固件启动项）。
2. 预期第一屏：**UniXNU 菜单**（timeout 3 s，默认 `xnu`）——到这一步说明 stage1 应用在本板
   固件上跑通。按任意键可停在菜单选 `seed` 条目（见 4）。
3. DarwinBoot 日志（同屏文本）：加载 `kernel.macho` + `kernel.macho.adt`、填
   `/chosen/memory-map/PackedRAMDisk`（仅 seed 条目有 initrd 时）与 loader-inputs 记录。
4. 内核文本控制台（`vc-text=1`：XNU 直接在固件交接的 framebuffer 上画文本）：
   - 版本横幅 / `-v` 详细行；
   - `NativeRamBlock` 与 `RamBlockWindows` 类注册行（force_load 归档的静态注册）；
   - 任何 panic 文本（记全行再断电）。
5. 拍照要点：菜单、DarwinBoot 交接、每屏内核文本、panic/最后屏。照片回传后
   `shasum -a 256` 入 `evidence/raw/`（命名 `R2_*_2026-12-27*.jpg`）。
   **v3 起 panic 必读行**：`XNU PANIC` 之下的 abort 行现在占两行，第二行为
   `esr 0x… far 0x… sp 0x… spsr 0x…`（硬件异常现场，非内存态拷贝）——这是本轮的
   判定数据，务必拍到且逐字符转写核对（哈希/地址类转写一律主机侧比对）。

## 3. 本轮验收（R2 bring-up 最小闭环）

- A1：屏幕出现内核文本（DarwinBoot→XNU 交接 + 控制台通路成立）。默认条目 `xnu [plain]`
  不带 initrd、ADT 无 PackedRAMDisk 槽——把"存储驱动是否惹祸"从内核启动里隔离出来。
- A2（选 `seed` 条目时，v8 起有仪表化）：**更正（[S] 级源码闭环，2026-12-28）**：上游
  `NativeRamBlock::start()` 只把身份写进全局量（`native_ram_block_seed_sha256/bytes/sparse/
  resident/released/ready`），**不打印任何屏上行**——早期版本的"A2=看屏身份行"预期误用了
  S2b 轮 staging app 的屏幕合同。v8 起由本板补丁 `patches/xnu/nrb-root-wait-identity.patch`
  在 root-wait 打印 `NRB seed_sha256=<64hex> bytes=… sparse=… resident=… released=…`
  （boot-arg `nrb-identity=1` 门控，仅 seed 条目携带；无 identity 时打印
  `NRB identity absent: ready=0`）。该行打在 root-wait 窗口末端，**断电前停在末屏可拍**
  （v7 实测：root-wait 后滚动即停，OSX-arm64 无周期 "Still waiting"）。屏上与主机对
  bundle 内 `scratch-data.img` 算出的 `7028d78a…9dd43ab`（§0）逐字符一致 ⇒ D4 两侧同
  boot 闭环完成。**v8 seed 轮已实跑达成（2026-12-28，ADDENDUM 7：64/64 全等，
  bytes=33554432/sparse=1/resident=29556736；root 仍未挂上=media publication 问题，归 O1-O4）。**
  跨 boot 规则不变：换任何一轮开机必须连同新回传 staged.dbr 重打包。
- 若卡在 A1 之前（无内核文本）：先回退 native-only 变体重跑（替换 `kernel.macho` 即可，
  ADT 不变）；仍黑屏则用 `S2BSTAGE.EFI` 链回 S2b 轮并拍照记录最后状态。

## 4. 已知风险与解释预案

- 完整 prelink 把 Apple 原始 kext 并入内核；AMFI/trust-cache 与 owner 链未配置，
  mountroot 阶段预期失败/panic——**在 A1/A2 之后发生即算预期内**。
- `unique-chip-id=0x53464131` 与 `owned_memory_size=6 GiB` 是占位合同值（档案在
  board.toml 注释）；本轮不改。
- ADT 的 `RamBlockWindows` 槽保持全零（通道 B 适配类只编译进、不实例化——O1 未接线），
  DarwinBoot 配对规则允许零槽存在（源码审查级，round 18）。
- 时间基 `timebase-hz=24000000`：F1 已闭环（round-35 实机打印 `cntfrq_el0=19200000`，
  见 `evidence/raw/S2B_R35_CNTFRQ_DIRECT_2026-12-27.jpg` 与 docs/ACPI_TABLES.md §4）。
- v2/v3/v4/v5/v6 实跑事实（修正版，详见 evidence ADDENDUM 1-5）：内核文本可达（A1 自 v5 起完整达成）。
  v2/v3 同站点=根因①（AES 钉死绑定悬空，postModLoad 层级2权限异常）；**v4 实机确认该站点
  消失**，启动到 59.85 s：zone_init map/metadata 完成、`VM bootstrap done: 0 maps, 382 entries
  and 12 nodes left`、`standard timeslicing/background quantum`、`Scheduler: Default of cluster`
  ——根 kext 类注册链完整走完。v4 新站点=根因②：intc 节点带 Linux 惯例 `interrupts` →
  IODTFindInterruptParent 对"自身即控制器"返回 NULL → `IODTGetICellCounts(NULL)`
  （pc=+0x34 `ldr x16,[x0]`，x0=0，esr 0x96000005 层级1翻译异常）。v5=DTS 去掉该属性后重打包
  （kernel 不变）已实跑：**根因②站点消失，`PE_init_iokit` 全程通过，XNU 首次进入 bsd_init 的
  `04 MAC policy init`**（OSLog/bank/telemetry/IONVRAM/vm 线程等真行全上屏；ADDENDUM 4）。
  v5 新站点=根因③：AppleImage4 作 MAC 策略加载后 image4r 初始化缺 `/chosen` 的
  `crypto-hash-method` → **直接 panic()**（reason=`non-sensical crypto hash method:`，参数为空；
  **无 abort/esr 行属正常**，live-ESR 行只在异常型 panic 出现）。v6=ADT 注入该属性后重打包
  （kernel 不变）已实跑：**根因③站点消失，跨过 04，XNU 首次到达 `09 BSD entry`**；v6 新站点=根因④：
  NativeAES `MetaClass::alloc+0x34` 的 bl 悬在 **`__LINKEDIT` 内部**（esr 0x8600000f=层级3权限、
  far=pc；ld64 给 extern-absolute 引脚生成的 branch veneer 岛被合并器扩 __LINKEDIT 时吞掉；全镜像扫描
  另有 7 个 Libm 同族点，属 Apple 片段内部，暂未上路径）。v7=绑定器改发**跳转垫片**（BRANCH26 引用的
  引脚变真函数，无 veneer），kernel 重链。
  若再 panic：异常型仍必拍第 2 行 esr/far/sp/spsr；直接 panic 型则拍全 reason 行与前后各屏；
  若走到 mountroot 才失败=A1/A2 之后预期内（见本节第一条）。v7=[plain] 已实跑：**根因④站点消失、
  全程无 panic**；终态=运行时装载 IOStorageFamily 撞内建类（duplicate;kext __kernel__）、
  apfs/AppleARMPlatform/IOUSBHostFamily/IOUSBMassStorageDriver 连坐（0xdc00400a/0xdc000017/0xdc000015）、
  root 等待 `Waiting on <dict IOProviderClass=IOMedia, Content=Apple_HFS…>`——[plain] 无 initrd 时
  即预期内终态（ADDENDUM 6；同轮更正 v6 里 0x8e… 系误读，真码族=0xdc…）。

- v7/v8 后存储语义主机闭环（ADDENDUM 8，无需上板）：错误码族终版解码
  `0xdc00400a=kOSMetaClassDuplicateClass`、`0xdc008015=kOSKextReturnDependencyLoadFailed`、
  `0xdc008017=kOSKextReturnStartStopFailed`（`err_sub(x)=x<<14`；先前"0xdc000015/017"写法系
  子域 nibble 误读）。机制定案=provider 把 refer/ 的 IOBlockStorageDevice.cpp 编入
  `libRamBlock.a`（force_load 进 `__kernel__`），与 prelinked IOStorageFamily 撞名；OSX 分支
  记日志并回滚该 kext 全部类表 → 介质发布链全灭 → root-wait 永不可满足。修法=kit 规范
  RamBlock bindings（`build-virtio-mmio-bindings.py --component RamBlock`：import 引脚指向原类，
  归档不再内嵌类副本；dizi-rchen14b 先例）。v9 前置=26C5035r 原类地址表（kit 审计链钉 24A446，
  bundle 内 per-kext symtab 不可用=NEGATIVE_RESULTS 19；改结构扫描+代码身份匹配，板级 [W]）。
  seed blob 内容事实（[W]）：DBRDISK1 逻辑 32 MiB=FAT32 superfloppy（Windows BOOTMGFW ESP 窗口，
  S2b 轮从内盘采回）=身份材料，**永远不可能满足 Content=Apple_HFS**；R2"RamBlock 根"的
  root-seed 选择属 owner 决策项（见 HANDOVER §6 项 2）。
