# 交接文档（换机 / 换 agent，2026-12-28）

本文是给**新机器上的下一个 agent（或人类）**的单一入口：项目状态快照、迁移清单、
复现与验证锚点、工作队列、证据纪律、已知坑。开工前请通读本文件 +
`docs/R2_KERNEL_RUNBOOK.md` + `evidence/build/r2-plain-panic-analysis-2026-12-27.md`，
并按 §7 的提示词开场。

## 1. 项目一句话

按 https://unixnu.com/zh/ 的方法把 macOS 27.3（build 26C5035r）移植到
**Acer Swift Go Pro AI SFA14-11-QWU1**（Snapdragon X Elite X1E-78-100，Adreno X1-85，
32 GB RAM，Kingston NVMe，BOE0A92 面板，WCN7850 Wi-Fi），走"EL1 4 KiB + 标准 UEFI
引导链 + 源码重建 XNU + 原始 kernelcache 预链接合并"路线。

## 2. 当前状态（R2 内核上板轮，进度以此为准）
> **当前状态（2026-12-29）：R2 kernel-on-board 全部目标收官**（内核起+存储/介质链+seed 恒等+
> root 语义端到端，v11-v13 实机证据链见 ADDENDUM 12/13/15；两枚同族 vtable 雷除净，
> 双闸门 `check-nrb-vtable.py`/`check-aes-vtable.py` 常绿）。**休整轮：两仓待推送**
> （设备仓 HEAD `f7ac1c7`，ahead 18；kit `9ebfd838`，ahead 1）。开工先跑双闸门自检。


- 引导链已实机走通：USB ESP → F12 启动菜单 → UniXNU 菜单 → DarwinBoot → 内核 vc-text
  控制台（A1 语义部分达成）。
- 已解决根因①：kit 回退 AES 绑定钉死他板地址 → 本仓绑定器每轮从 profile 钉死原始 kc
  重 derive（证据 ADDENDUM 1/2；v4 实机确认旧 panic 站点消失）。
- 已解决根因②：DTS intc 节点带 Linux 惯例 `interrupts` 属性 → XNU IODT NULL parent
  空指针（ADDENDUM 3；v4 实机触发，v5 修复，**v5 实机确认站点消失**）。
- 已解决根因③：ADT `/chosen` 缺 `crypto-hash-method` → image4r 在 `04 MAC policy init`
  直接 panic（ADDENDUM 4；v5 实机触发；v6 board.toml `[adt.chosen.string]` 注入
  sha2-384，**v6 实机确认站点消失**）。
- 已解决根因④：ld64 给 extern-absolute 引脚生成的 **branch veneer
  岛被 prelink 合并器扩 `__LINKEDIT` 时吞掉** → NativeAES 构造 bl 悬在 __LINKEDIT
  （esr 0x8600000f；ADDENDUM 5；v6 实机触发于 `09 BSD entry`）。本仓绑定器改发真函数垫片
  （BRANCH26 引脚=真 thunk；地址类引脚保持 .set）；**v7 [plain] 实机确认站点消失**：全程
  无 panic，终态=预期内 mountroot 等待风暴（ADDENDUM 6）。
- **A2/D4 已实机闭环**（bundle v8 seed 轮，2026-12-28）：末屏 `NRB
  seed_sha256=7028d78a01fcd65ac4b7d22e18313136be67d2d2914ef3e7f7565ed6e9dd43ab
  bytes=33554432 sparse=1 resident=29556736` 与主机对 bundle 内 blob 的身份 64/64 全等
  （ADDENDUM 7）。v8 两变体哈希表见 runbook §0（kernel `ada63a90…`；ADT
  `8505138f…`/`99192093…`；toml `ceac3981…`）。
- 存储级联根因已主机定案（ADDENDUM 8）：`0xdc00400a=kOSMetaClassDuplicateClass`——**撞的是
  我们自己**：provider 把 refer/ 的 `IOBlockStorageDevice.cpp` 编进 `libRamBlock.a`（force_load
  入 `__kernel__`），与 prelinked IOStorageFamily 同名类互斥；OSX 分支=记日志+回滚该 kext 全部
  类表（不 panic）→ IOStorage/IOMedia/IOBlockStorageDriver/scheme/BSDClient 全部缺席 → 无介质
  发布 → root-wait 永不可满足。规范修法=kit 自己的 RamBlock bindings（import 引脚指向原类，
  归档不再内嵌类副本）。
- v9（bindings 轮）已实跑两轮：**duplicate-class 级联实机消失**（AppleARMPlatform/CoreAnalytics
  等 start 成功、无任何连坐行）；两轮同站点新 panic=**根因⑤**：arm64e PAC 认证失败
  （`IOService::probeCandidates+0xaa0` 经 NativeRamBlock vtable `braa` 到未签名裸引脚
  x8=`IOBlockStorageDevice::init` 引脚值，esr 0x72000000）——vtable 槽不能放 extern-absolute
  `.set` 地址（根因④同族扩展；照片 sha 见 ADDENDUM 10）。
 - v10（根因⑤修复轮=全函数引脚垫片）已实跑两轮：**根因⑤修复实机生效**——[plain] 无 panic
   且达最深终态（CredentialManager/CoreAnalyticsHub/dli_init 后停），IOKit 甚至**attach+start
   了 IOBlockStorageDriver**；[seed] 新 panic=**根因⑥**：`IOBlockStorageDriver::handleStart+0x180`
   blraa 到 vptr+0x8f8（二进制该槽=reportRemovability）取到我们漂移槽的 setWriteCacheState
   签名指针（x8 base=0xc32ce48 精确对上）→PAC 炸；根因=feed 头 `#if TARGET_OS_OSX` 门控的
   4 个虚拟在 iOS triple 编译下缺席，我们类 vtable 比二进制类少 4 槽逐段漂移（逐槽审计+
   照片转写见 ADDENDUM 11；两张 v10 照片 sha 同文）。
 - **v11 已实跑两轮全部通过（2026-12-29）：两屏零 `XNU PANIC`**（照片先哈希入仓：SEED
   `0b339f24…`、PLAIN `4195cd2e…`）。根因⑥修复实机坐实：IOBlockStorageDriver 对 NativeRamBlock
   完成 attach+start（handleStart 认证通过），[seed] 出现完整 NRB 发布行（seed_sha256=7028d78a…
   bytes=33554432 sparse=1 resident=29556736 released=0，与主机恒等逐字符一致），root-wait dict
   打印=Apple_HFS/IOMedia。**R2 存储/介质链里程碑（owner 选项 A）就此实机闭环**（ADDENDUM 12）。
 - **v13 已实跑两轮回归干净（2026-12-29，ADDENDUM 15）**：AES 函数引脚全垫片（主机闸门
   `check-aes-vtable.py` 13 槽+无裸 qword PASS，对 v12 基线正确 FAIL；`check-nrb-vtable.py`
   50 槽 PASS）；板上 [seed] 挂根循环/NRB 行/零 panic 与 v12 逐段相同，[plain] 与 v11/v12
   相同。**两枚同族雷（storage+AES vtable）全部实机除雷**；R2 收官，下一步待 owner 选路（§6）。
   `.set` 引脚改内核内垫片+vtable 审计闸门），或转 R2b display fork / S2a USB（见 §6）。
- 记录体系：`porting.toml` 14 区（`porting-record.py check` 全绿）；`patches/xnu/series`
  含仪表化补丁（yoga-boot-diagnostics、native-panic-live-esr 等）；日志在
  `.workbuddy/memory/`（逐日 append-only，2026-12-28 第六十二轮止）。

## 3. 两仓布局与版本锚点

```
<工作区>/
├── UniXNU/          # kit 主仓（github.com/UniXNU/UniXNU）@ 9ebfd838ed3a307118fb1c6e9d38371716dae4b6
│   └── out/
│       ├── ipsw/26C5035r/kernelcache.decompressed      # sha256 d1003b51…（profile 钉死）
│       └── acer-sfa14-11/esp-2026-12-27{,b,c,d}/       # bundle v2..v5（v5=上盘件）
└── Macos/           # 设备仓（github.com/Megumi-Kato-Luo/UniXNU-acer-sfa14-11）
```

- `board.toml [package] unixnu = "../UniXNU"`：**相对位置必须保持**。
- 源码 pin 全在 `unixnu.lock`（xnu ac9718fb…、edk2 cfb93724…、sm8750 feaa135d… 等）。
- 设备仓 HEAD 即最新状态；开工先 `git pull` 确认拿到 `d1007a0` 及以后。

## 4. 换机迁移清单

必须带走（git 已含）：设备仓全部（含 `evidence/build/stage1apps/{UniXNU,DarwinBoot}.efi`
= 打包输入、全部照片哈希、日志、补丁、脚本）。

git 之外，按序：

1. **kit 克隆**：`git clone https://github.com/UniXNU/UniXNU.git && git checkout 9ebfd838…`
   放到设备仓同级 `../UniXNU`。
2. **原始 kernelcache**（124,518,400 B，sha256 `d1003b5143ffd88439b4d45b6017f587171cfe6855660bed05370a2ea5db9fe9`）：
   直接拷 `<kit>/out/ipsw/26C5035r/kernelcache.decompressed` 到新机同路径
   （重新 fetch 要拉 27 GB IPSW，避免）。
3. **bundle v5**（约 397 MB）：拷 `<kit>/out/acer-sfa14-11/esp-2026-12-27d/` 到新机同路径。
   双重作用：① 上盘件；② **首轮 `build kernel` 的绑定器布局输入**——
   `scripts/build-acer-sfa14-11-software-aes-bindings.py` 需要"上一已预链接镜像"做
   交叉核对（优先 `<work>/kernel/kernel.macho`，否则 glob `*/esp-*/…/kernel.macho`）；
   若不带任何 bundle 又从零构建，绑定器会找不到布局源而中止。
4. **工具链**：Xcode 26.5（iPhoneOS26.5 SDK；kernel 必需）；python3 ≥3.11（porting-record 与 kit 构建链脚本依赖 tomllib，系统自带 3.9 不够；
   现机 2026-12-28 起为 brew python@3.12，`~/.zprofile`/`~/.zshrc` 已把 libexec/bin 置 PATH 前）；unifdef；
   dtc（打包必需；本机 `tools-bin/` 里的 dtc/cmake/ninja 是 **x86_64** 二进制，Apple
   Silicon 新机建议重新获取 arm64 版而不是拷二进制）。edk2 全套（Arm GNU 13.2）仅在
   重建 stage1 应用时需要——`evidence/build/stage1apps/` 两个 .efi 已入库，常规开发不必。
5. 磁盘：kit 完整构建工作树 + out 约 20 GB 量级，预留。

## 5. 关键命令（全部从 `<kit>` 目录跑，`-D` 指设备仓）

```
./unixnu defconfig acer_sfa14_11_macos_defconfig -D ../Macos
./unixnu build kernel -D ../Macos                     # 增量；含本仓 AES 绑定器 + prelink
./unixnu build kernel --skip-prelink -D ../Macos      # native-only 对照件（会被覆盖，随用随出）
python3 ../Macos/scripts/build-acer-sfa14-11-esp.py \
  --kit-root . --kernel out/acer-sfa14-11/macos-27.3-26C5035r/acer_sfa14_11_macos/kernel/kernel.macho \
  --initrd out/acer-sfa14-11/esp-2026-12-27d/esp/EFI/UniXNU/Payloads/scratch-data.img \
  --output-dir out/acer-sfa14-11/esp-<新标记> --dtc <dtc 路径>
python3 scripts/porting-record.py check --device ../Macos   # 提交前必跑，14 区要绿
```

诊断工具（设备仓内）：`scripts/symbolize-fileset.py`（fileset 全符号定位：
pc/lr→符号+偏移）、`scripts/analyze-aes-fileset-symbols.py`、
`scripts/compare-aes-fragments.py`。上盘与验收流程一律照 `docs/R2_KERNEL_RUNBOOK.md`。

（WorkBuddy 沙箱环境注意：若 python 被注入 sitecustomize，构建用 `env -u PYTHONPATH`
干净环境；原生终端不需要。）

## 6. 工作队列（优先级从上到下）

 1. **介质链+root 语义收官：均已达成（v11 两轮零 panic+NRB 发布行；v12 `rd=disk0`
    挂根路径端到端：root device 经我们栈解析、HFS/APFS 显式挂载被 FAT32 内容拒、
    init 失败收尾=选项 A 判据全闭。见 ADDENDUM 12/13）**。

 2. **root 语义（owner 已定=选项 A）**：介质链在实机坐实后，下一版给 seed 条目加 `root=` 类
    boot-arg 做显式挂根尝试（当前 seed=FAT32 Windows-ESP 窗口，预期"FAT 被拒"=端到端证据）；
    真 root（APFS/内盘 NVMe）归 S2c 时代。A2/D4 与"内核起+seed 对比"两项已闭环（v8）。
 3. **O1-O4**：通道 B 适配类现降级为备选（v10 实机已证原类 IOBlockStorageDriver 对
    NativeRamBlock attach+start——匹配问题已解决）；O2 窗口存活仍待 handleStart 通过轮确认。
4. **R2b display fork**（LEGACY 翻 y 的归档脚本 fork）与 S2a USB（QcomDwc3）。
5. **owner 家族复活**（source-storage provider 或 full verified probe）→ S2c。
6. **R3+ 上游回报包**：kit 回退 AES 绑定按 profile 失配（本仓绑定器=可贴参考实现）；
   prelinked OSKext prng define 不对称（vermeer 同判，本板用 stage1-stubs glue）；
   prelinked 无 `__fips_hmacs` 创建步骤（本板 `-sectcreate` 预留）；RamBlock×非
   source-storage 强制 AES 闭包门（baseline.sh:223-226）判别轮无法关 AES；
   prelink 合并扩张 `__LINKEDIT` 覆盖链接器 veneer 岛（ADDENDUM 5；本仓绑定器发真函数
   thunk=不依赖 veneer 的参考做法；同镜像 Libm 片段内部 7 点同族）；
   合并 bundle 的 per-kext Mach-O 头/symtab 与原始 fileset 不同源不可用（NEGATIVE_RESULTS 19），
   且 26C5035r 的 IOBlockStorageDevice 二进制已偏离 Darwin-23 公共源（43 个函数体仅 1 个逐字节
   相同）⇒ refer/ 源不可当类实现、kit 审计链钉 24A446；本仓 provider 的"原始 fileset symtab
   引脚+rebase+逐字节校验"做法可贴参考（ADDENDUM 9）。
7. 硬件证据队列：见 `docs/TODO_EVIDENCE.md`（Wi-Fi/蓝牙、I2C-HID、显示、USB）。

## 7. 给下一个 agent 的开场提示词（直接粘贴）

```
接手 UniXNU Acer SFA14-11 macOS 移植项目（设备仓=当前工作区，kit 在同级 ../UniXNU
@ ef97191f）。开工顺序：
1) 通读 docs/HANDOVER.md（状态、迁移锚点、队列都在里面），再读
   docs/R2_KERNEL_RUNBOOK.md 和 evidence/build/r2-plain-panic-analysis-2026-12-27.md
   （ADDENDUM 1/2/3=两轮根因链）；需要更早历史就看 .workbuddy/memory/ 逐日日志。
2) 校验本机状态与锚点：git log 顶部含 d1007a0；porting-record check 14 区绿；
   ../UniXNU/out/ipsw/26C5035r/kernelcache.decompressed sha256 以 d1003b51 开头；
   ../UniXNU/out/acer-sfa14-11/esp-2026-12-27d manifest 与 runbook §0 一致。
   任一不符先停下报告，不要猜。
3) 当前动作=v5 bundle 上盘轮的"等待实拍→解码→修复"循环（HANDOVER §6 第 1 条），
   之后按 §6 队列推进。所有照片转写（哈希/地址类）必须主机侧比对后才可入档；
   负结果按 目标/方法/观测/边界/重测 入 NEGATIVE_RESULTS；porting.toml 证据行的
   revision 用完整 40 位 commit SHA；每轮收尾跑 porting-record check + git 提交，
   推送由用户执行。
```

## 8. 证据纪律（项目级硬规则）

- 五级证据等级（源码审查 [S]/基线沿用 [B]/主机 [H]/设备 [W]/…）逐条标注；
  `[S]` 不等于本板事实。
- 一切设备观测以照片/回传件哈希为准：`evidence/raw/R2_<轮>_<内容>_2026-12-27.jpg`，
  转写必过主机比对（本项目已三次栽在 0↔8、I↔0、丢位 OCR）。
- `porting.toml` 的 limits/next_action/findings 与证据行是跨轮交接的唯一权威状态；
  每轮更新 + `porting-record.py check` 全绿后才提交。
- 文档不写个人路径/凭据；磁盘/分区原始导出含序列号类信息一律脱敏后入库。

## 9. 已知坑速查

| 坑 | 一句话 |
| --- | --- |
| fileset entry 字段 | Apple kc 与 kit 镜像里都存 **vm**（减 0xfffffff007004000=文件偏移）；entry_id 位置 kc=cmd+32、kit=cmd+24 |
| nlist type | 内层 kext symtab 多为 n_type=0xf，过滤只排 UNDF/stab，别要求 N_SECT |
| OSReturn 子域 | `err_system(0x37)=0xdc000000`，`err_sub(x)=x<<14`（不是 <<16）：metaclass 类错=0xdc004xxx、kext 类错=0xdc008xxx（OSReturn.h/OSKextLib.h/err_libkern.sub；ADDENDUM 8 码表） |
| merged 镜像 symtab | bundle 里 per-kext LC_SYMTAB 的 symoff/stroff 基址在三种解释下都是垃圾、外层无 LC_SYMTAB ⇒ 取原类地址不能走符号表，只有 kit 审计 JSON 或结构扫描（NEGATIVE_RESULTS 19） |
| lr/x8 形态 | arm64e 签名指针：只信低位，去 PAC 后再符号化 |
| RamBlock×AES | baseline.sh:223-226 强制 AES 闭包，`NATIVE_AES=n` 判别轮在 RamBlock 下不可行 |
| prng glue | prelinked 下 OSKext 引用悬空，本板 stage1-stubs 提供 original()=NULL glue |
| __fips_hmacs | prelinked 模式无人创建，本板 `-sectcreate` 预留 32B 字段（scripts/data/fips-post-field.bin） |
| timebase | 硬件 19.2 MHz 实机坐实；boot-args 24 MHz 是基线性能覆盖项，不是硬件值 |
| ESP 漂移 | 固件每次 boot 重写 PersistentInfo.bin → 两侧哈希必须同 boot 闭环 |
| 绑定器前置 | 首轮 build 前必须有上一轮 prelinked 镜像或 esp bundle 在位（§4 第 3 条） |
| tools-bin | x86_64 二进制；现机（2026-12-28 换机后）为 Intel x86_64，原生可用；Apple Silicon 新机需重取 arm64 |
| ADT random-seed | kit 每次生成 ADT 注入 `os.urandom(256)` 到 `/chosen/random-seed`（kit `scripts/unixnu/devicetree.py:343`）⇒ ADT sha256 **跨打包不可复现**（同输入亦然）；打包/上盘比对锚点=尺寸+非-ADT 文件哈希+`cmp -l` 差异块定位（预期仅 256 B 种子块） |
| veneer 岛被吞 | ld64 对 extern-absolute 引脚（`.set` 远地址）的 BRANCH26 调用会生成 branch veneer 岛；kit prelink 合并扩张 `__LINKEDIT` 会**覆盖**这类岛 ⇒ bl 悬进不可执行段（esr 0x8600000f，far=pc；ADDENDUM 5）。本仓绑定器已改发真函数 thunk；扫描法=遍历 __TEXT_EXEC 的 B/BL 解码目标落在非 X 段。Apple 原始片段（Libm）内部同族点无法 board 侧修，属上游 |
| vtable 槽要 AUTH | arm64e IOKit 虚分派用 IA 认证（`braa x8,x9`）：vtable 槽放 extern-absolute `.set` 裸地址=PAC panic（esr 0x72000000；v9 实机）。函数引脚必须发内核内垫片（ld64 才发 AUTH 条目），仅数据引脚可 .set（ADDENDUM 10；根因④同族） |
| 头要按二进制目标资格化 | feed 公共 storage 头的 `#if TARGET_OS_OSX` 虚拟门控在 iOS-triple 内核配方下关闭，而 27.3 IOStorageFamily 二进制=macOS 构建（4 槽在场）→类 vtable 逐槽漂移、PAC 签名多样性按错槽失配（根因⑥，v10 实机）。prepare-storage-headers.py 已资格化；换 feed/triple/OS 后必跑 `scripts/check-nrb-vtable.py`（ADDENDUM 11/NEGATIVE_RESULTS 20） |
