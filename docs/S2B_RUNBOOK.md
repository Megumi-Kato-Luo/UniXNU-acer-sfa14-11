# S2b 运行手册：内部 NVMe 固件暂存机制轮（loader 单独可跑）

目标：在真机上验证 **S2b loader 段全链路**——按接口文档 §3 硬规则定位内部盘、读 GPT、
按 manifest 暂存窗口、产出 DBRDISK1 blob / URB1 交接块、上屏哈希、诊断文件落 U 盘。
本轮是**机制轮**（`stageonly`），不需要 XNU 内核、不挂载根、不启动 DarwinBoot；
内核交接轮（R2，seed→RAM 根）等 kit 决策与内核构建后另行发布 runbook。

进度分层：
| 轮 | 内容 | 依赖 |
| --- | --- | --- |
| **R1-A** | 通道 A 机制轮（打包 blob + seedIdentity 上屏 + `staged.dbr` 回传） | 本手册 |
| **R1-B** | 通道 B 机制轮（URB1 表 + 逐窗 SHA-256 上屏 + `handoff.bin` 回传） | 改一行 manifest 再跑一次 |
| R2 | DarwinBoot + 内核 + `NativeRamBlock` 挂载，D4 两侧哈希对比 | XNU 构建（kit 决策） |
| R3 | 通道 B 内核适配类消费 `handoff` | R2 + 骨架接线（O1-O4） |

物料：

| 文件 | 用途 | 校验 |
| --- | --- | --- |
| `evidence/build/s2bstage/S2bStage.efi` | 一级暂存应用（round-35 增 cntfrq_el0 打印；其余与 round-34 一致） | SHA-256 `c7173633d126e81724c4e079baddc12b5b9166dc575fbd157222a0979c6b4465`（126,976 B；PROVENANCE 有各轮哈希） |
| `tools/s2b_uefi/r1a/manifest.txt` | R1-A 即用 manifest | 拷成 U 盘 `\S2B\manifest.txt` |
| `tools/s2b_uefi/r1b/manifest.txt` | R1-B 即用 manifest | 跑 A 之后换成它再跑一轮 |
| G1 用过的 U 盘 | 直接复用（FAT32 ESP 已就绪），或按 G1 手册重做 | — |

> 说明：主机侧 QEMU 干跑因本机 brew 故障未能进行（负结果 17）——实机 R1 就是第一次运行时
> 验证，逻辑层已有完整主机单测兜底。`S2bStageTest.efi` 是干跑用的放宽匹配测试版，
> **实机一律用 `S2bStage.efi`**。

## 第 1 步：改 U 盘（任意一台电脑）

在 U 盘 ESP 上：

1. 把现有 `\EFI\BOOT\BOOTAA64.EFI`（G1 的 shell）**改名备份**为 `BOOTAA64.SHELL`（留着以后调试）。
2. 把 `S2bStage.efi` 拷入 `\EFI\BOOT\` 并**改名为 `BOOTAA64.EFI`**。
3. 新建目录 `\S2B\`，把下面的 `manifest.txt` 原样存进去。

R1-A（通道 A，先跑这个）`\S2B\manifest.txt`：

```
stageonly  1
part       874bf997-8ef2-488b-bd4d-eaf80234aa18
win        0 65535
out        \S2B\staged.dbr
```

（`part` 是 HD2——260 MB System/ESP 分区的 GPT GUID 文本版；窗口取该分区前 32 MB。
HD2 是固件里唯一发布过 SimpleFileSystem 的分区，内容为系统引导文件，敏感度高的小分区
一律不选。**禁止**改成 HD3/HD4——那是 Windows 数据区。）

## 第 2 步：跑

重启目标机 → 启动菜单（F12）→ 选 U 盘（`UEFI: <U盘名>`）。S2bStage 自动开始，
屏幕逐行输出，最后停在 `STAGEONLY complete; halting in Boot Services` —— 看到这就成功，
**长按电源关机、拔盘**。预计十几秒到一两分钟（读 32 MB + 打包）。

成功判据（屏幕应出现，顺序固定）：

```
S2B stage v0.1 (channel A, read-only against internal NVMe)
S2B: cntfrq_el0=<Hz>                                ← round-35 起出现；判时间基（24 MHz 还是 19.2 MHz）
S2B: internal whole-disk #1 LastBlock=0x... IoAlign=0x... MediaId=0x...
                                                    ← round-32 起附带对齐/介质号；有且仅有一条整盘行
S2B: GPT disk <guid> parts=4 usable ...
S2B: source partition 874bf997-8ef2-488b-bd4d-eaf80234aa18 lba 0x200800-0x2827ff
                                                    ← 可与 run4 map 的 HD2 行独立对拍
S2B: packed blob=<N> extents=<N> logical=33554432
S2B: seed_identity=<64位hex>                       ← 拍照！与回传文件核对用
S2B: stream_hash1=<64位hex>                        ← round-34 探针（同 boot 直读流式哈希×2）
S2B: stream_hash2=<64位hex>
S2B: determinism: stream1 == stream2 ; blob == stream1   ← 预期两个 ==；出现 != 即关键线索，整屏拍照
S2B: wrote \S2B\staged.dbr (<N> bytes)
S2B: STAGEONLY complete; halting in Boot Services
```

## 第 3 步：回传与核对（我来做核对，你只需回传）

1. 拍照屏幕（至少含 `seed_identity` 行）。
2. 把 U 盘 `\S2B\` 文件夹（`staged.dbr`）贴进对话。

Mac 侧核对链（证明"loader 产出的 blob 可被独立校验、哈希可复现"）：

```sh
cd s2b_proto && sh test/run.sh            # 先确认 probe 是最新（ALL PASS）
./../s2b_proto 下: cc ... （或直接）
probe validate <staged.dbr>               # 应 VALIDATE OK
probe identity   <staged.dbr>             # 应等于屏幕 seed_identity
```

R1-B（通道 B）：关机后把 manifest 换成下面内容，再跑一遍第 2 步（成功行含
`channel B`、每窗 `win sha256=`、`handoff block ... at 0x...`、
`wrote \S2B\handoff.bin`）：

```
stageonly  1
winb       874bf997-8ef2-488b-bd4d-eaf80234aa18 0 32768
```

`handoff.bin`（248 B 表）回传后，Mac 侧用 rbdesc 校验器解析并与屏幕逐窗比对。

## 中止条件与故障预案

| 屏幕现象 | 含义 | 处置 |
| --- | --- | --- |
| `FAIL open manifest` | `\S2B\manifest.txt` 缺失/路径错 | 核对第 1 步第 3 条 |
| `found N internal whole-disk handles (need exactly 1)` | 定位规则异常（§3） | 拍照全文入负结果档案 |
| `FAIL gpt parse/CRC` | GPT 与固件视图不一致 | 拍照 + 该机不要再用它引导，等分析 |
| `S2B: pack failed why=...` | why=2：媒体读失败（行内带失败页号/绝对 LBA/状态码；已自动重试一次）；why=4：窗口太满（>打包上限） | why=2 整屏拍照回传，按状态码定位；why=4 把 `win` 改小到 `0 32767` 重跑 |
| 无任何 S2B 输出（黑屏/直接进 Windows） | U 盘未引导 | 确认改名 BOOTAA64.EFI；F12 选择正确项 |

同一故障**最多重试两次**，之后按负结果格式入档（目标/方法/观察/边界/复测条件）。
若怀疑引导链被固件记了启动项变化：固件里只允许删本 U 盘相关条目，其它一律不动。

## 红线（与 porting.toml / 接口文档一致）

- 对内部 NVMe **只读**：代码本身只发 `ReadBlocks`；任何写/擦除类操作都不存在，也不得"帮忙"补。
- U 盘上只做本手册的动作；`staged.dbr` 是磁盘内容——**不入仓库**，只回传给会话做核对，
  归档默认只存哈希与 probe 输出（`evidence/s2b/`）。
- 固件设置零改动（Secure Boot 实测已为 False）；不动启动顺序（拔盘即恢复）。
- 屏幕/文件不脱敏前不外传：`handoff.bin` 含物理地址与分区 GUID（GUID 已在仓库，可留），
  本应用不读也不打印任何串号/EUI64（设计使然）。

## 每轮记录模板（跑完贴给我即可）

```
轮次: R1-A / R1-B
日期:
屏幕: <照片>
关键行: seed_identity=... / win sha256=...
回传: staged.dbr <SHA-256> / handoff.bin <SHA-256>
异常: 无 / <原文抄录>
```

## 排障：`EFI USB Device boot failed.`（2026-12-26 实跑观测）

现场：F12 选 U 盘、`BOOTAA64.EFI`=我们的 S2bStage 时报该弹窗（Secure Boot=False；文件哈希核对一致；同一 U 盘换回 G1 shell 正常启动）。PE 目录级对差显示我们的镜像与 shell 结构一致（且 shell 其实也无签名表）——根因待定，用两步二分：

**E1 对照（5 分钟）**：把 `evidence/build/s2bstage/S2bHello.efi`（20,480 B，sha256 `24b1da2b369c77e532478933633cdb7a294c1bb3ae1452a670d1f5a7f7a108ec`）改名为 `BOOTAA64.EFI` 启动一次。
- 屏幕出现 `S2BHELLO: this image was booted...` → 我们工具链的产物固件认，问题在 S2bStage 本身（下一步拿 Test 版/缩小法）。
- 仍 `boot failed` → 本固件直接引导拒收我们工具链的未签名产物（继续 E2，同时到固件 Boot/Security 页找 `Other OS`/`Boot Option Filters` 一类开关并拍照）。

**E2 中转跑法（不依赖根因，即可拿 R1 数据）**：把 U 盘恢复成"G1 形态 + S2B 目录"：
1. `\EFI\BOOT\BOOTAA64.EFI` 换回 G1 shell（`BOOTAA64.SHELL` 改回名）。
2. 把 `S2bStage.efi` 拷到 U 盘 `\S2B\S2BSTAGE.EFI`（8.3 名）。
3. `\S2B\manifest.txt` 保持 R1-A 内容不变。
4. U 盘根目录的 `startup.nsh` 替换为 `tools/s2b_uefi/relay/startup.nsh`（**v6**：shell 自动执行 `\S2B\S2BSTAGE.EFI`；v5 的单行 `if` 写法被本 shell 拒收、已按 NEG16 补注改回多行块 + `@echo -off`）。
5. F12 启动进 shell：应看到 shell banner 后自动跑 S2bStage，输出行与判据完全同前（`seed_identity=` 拍照）；stageonly 会停在 Boot Services，长按电源关机。
6. 之后按第 3 步照常回传 `\S2B\`（staged.dbr 等）。

R1-B 同理（manifest 换 r1b 内容）。中转模式下 shell 是签名产物、`LoadImage` 由 Boot Services 执行（SB 关闭时不拒未签名 PE），可绕过 boot manager 层的可能过滤。

**E1 结果（2026-12-26 晚）**：`S2bHello.efi` 直接引导**成功**（屏幕出现 S2BHELLO 行）——固件接受我们工具链的产物，嫌疑收敛到 S2bStage 运行时早期崩溃（首要怀疑：`s2b_gpt_parse` 局部缓冲约 17.5 KB，叠加调用方 `s2b_gpt` 5.3 KB，超过固件给 app 的栈）。已出 **round-24 栈缩减版**（大缓冲区全部移到文件级；102,400 B，sha256 `235c9131…`）：先拿它替换 `BOOTAA64.EFI` 直接引导重试 R1-A；若仍失败再走 E2 中转（shell 下崩溃会显示异常转储，信息量大）。

**E1b 结果（2026-12-26 深夜）**：round-24 栈缩减版替换 `BOOTAA64.EFI` 直接引导**仍是同一弹窗**——栈溢出假说未被证实（单变量改动无效果）。体积也不是 boot manager 的过滤条件：同一 U 盘同一 `\EFI\BOOT\BOOTAA64.EFI` 路径下 **1,105,920 B 的 G1 shell 可直接引导**（此前诊断第 3 步已验证）。剩余首要假设：**S2bStage 在 StartImage 内早期崩溃或返回错误，弹窗把控制台文字顶掉了**（应用一进入就打印 `S2B stage v0.1...`，但失败屏幕上看不到任何痕迹）。**下一步直接走上面的 E2 中转六步**：中转成功=当场拿到 R1 数据、问题定性为直接引导路径特有；中转失败=屏幕会留下面包屑之后的现场（`S2B: FAIL <阶段>: <码>` 行或异常转储），**逐屏拍照**发我即可精确定位。直接引导路径（对后续 UniXNU.efi 同样重要）等 E2 定性后再收口。

**E2 首试（2026-12-26 23:00）**：relay v5 脚本被 shell 报 `No matching 'endif' for 'if'`、第 3 行中止——我的单行 `if` 写法违反本 shell 方言（NEG16 补注），**应用尚未执行**。shell 本身正常（BLK 映射、`Press ESC...startup.nsh` 均在）。已出 **v6**（多行 `if` 块 + `@echo -off`）：U 盘只需替换根目录 `startup.nsh` 这一个文件，其余不动，重跑六步的第 5 步。

**E2 二试＝根因定位（2026-12-26 23:14）**：v6 中转下应用**完整运行**——面包屑 `S2B stage v0.1`、内部整盘定位、GPT 解析（parts=4、头 CRC32 通过）全部成功，随后报 `manifest part 874bf997-... not in GPT` → `FAIL partition lookup: Not Found` 并回到 shell 提示符。根因是**我们自己代码的 GUID 文本形 bug**：`s2b_hextext` 第 4 个 `-` 落在第 12 字节（输出分组 8-4-4-8-8），不是规范的 8-4-4-4-12；于是 GPT 侧渲染出的 GUID 永远不等于 manifest 里的规范文本（run4 设备路径抄来的）。屏幕上打印的磁盘 GUID 恰好暴露了错误分组（照片已归档 `evidence/raw/S2B_E2_relay_guidfail_2026-12-26.jpg`）。**这个 bug 同时解释了此前所有直接引导"失败"**：应用每次都跑了，撞上同一个查找失败、从 StartImage 返回错误 → boot manager 弹 `EFI USB Device boot failed.` 并重绘屏幕顶掉面包屑。不是固件过滤，也不是栈溢出——两个假说出局。**round-29 已修**（dash 位 `i==10`；selftest 新增规范 GUID 形断言，夹具=run4 HD2 真实字节）：主机套件 ALL PASS；`S2bStage.efi` 102,400 B sha256 `974de510…`、Test 版 `21065665…`（仍禁上实机）。**下一步：拿 round-29 文件替换 `BOOTAA64.EFI` 直接引导重试 R1-A（预期一次过）**；不放心也可直接用 relay v6 跑（物料换 round-29 的 `\S2B\S2BSTAGE.EFI`）。

**E2 三试（2026-12-26 23:44，round-29 中转）**：仍停在 `FAIL partition lookup: Not Found`，但**屏幕磁盘 GUID 已是规范 8-4-4-4-12 分组**——格式化修复实机验证生效；剩下的断点是**第二个 bug**：`gpt.c` 把 GPT 条目**偏移 0**（分区**类型** GUID，ESP=C12A7328-…、Basic=EBD0A0A2-…）当成了分区身份，而设备路径显示的**唯一 GUID 在条目 +16**。主机夹具犯的是同一个想当然（测试 GUID 写在 +0）——两侧同构错误，套件永远抓不住，这条已写成夹具教训。**round-30 已修**：解析读 `e+16`（空条目判定仍按 +0 全零类型 GUID，符合 UEFI 2.11）；夹具重写为真 GPT 同构（类型 GUID 与唯一 GUID 分槽）；run.sh 新增 **GPT GUID PARITY** 对拍段（解析器文本输出必须等于夹具唯一 GUID 的规范形）。主机 ALL PASS；`S2bStage.efi` 102,400 B sha256 `2ba99ccc…`、Test 版 `ad671d30…`；照片证据 `evidence/raw/S2B_E2_relay29_guidfail_2026-12-26.jpg`（283,606 B，sha256 `229294b2…`）。**下一次预期**：换 round-30（直接引导或 relay 皆可）应出现 `source partition ... lba 0x200800-0x2827ff`（与 run4 HD2 行可对拍），随后 packed blob / seed_identity / staged.dbr / STAGEONLY 一次到底。

**E2 四试（2026-12-27 00:02，round-30 中转）——锚点行出现**：屏幕如期出现 `S2B: source partition 874bf997-... lba 0x200800-0x2827ff`，与 run4 HD2 逐位一致——**§3 整盘定位 + GPT 解析 + 唯一 GUID 身份匹配升级到单轮实机级**。再往下一站 `dbr pack` 报 `pack failed (media read error, or blob > cap 33685536)`（照片 OCR 成 33885536；公式核验=32+8192×16+32MiB=33685536）。三个失败分支里 win/extents/cap 数学上不可达，唯一可触发的是两趟读页中某次 `ReadBlocks` 失败——旧消息区分不了。**round-31**：`s2b_dbr_pack` 新增 `why/whyPage`（1=win 2=read 3=extents 4=cap + 页号）、UEFI 读页记录**失败绝对 LBA 与状态码并自动重试一次**、channel B 整窗读合同样重试、selftest 断言 why=READ 场景；主机 ALL PASS；物料换 `S2bStage.efi` sha256 `86d26f98…`。照片证据 `evidence/raw/S2B_E2_round30_packfail_2026-12-27.jpg`（286,812 B，sha256 `09152d55…`）。**下一次预期**：重试若吃掉瞬态错误则一次到底；仍失败则新行直接给出 `why/page/lba/status`，按状态码定位（真坏块则换窗口绕开）。

**E2 五试（2026-12-27 00:25，round-31 中转）——诊断行自报答案**：`pack failed why=2 page=0x0 lba=0x200800 status=Invalid Parameter`。第一页就失败、**参数错而非设备错**、重试后依旧——指向 edk2 BlockIo 的缓冲区对齐门槛：库存 `NvmExpressDxe` 的 `Media->IoAlign=0xFFF`（要求 4 KiB 对齐），未对齐目标缓冲直接 `EFI_INVALID_PARAMETER`。GPT 读之所以没事，是那组静态缓冲碰巧落在页对齐地址；`pack_page` 普通静态数组只有 16B 对齐。通道 B 的 `AllocatePool`（只保证 8B）同病。**round-32 修复**：`s2b_std.h` 新增 `S2B_ALIGN`(4096)，所有 ReadBlocks 目标缓冲显式对齐；通道 B 改为**直读页对齐 RSD 缓冲**（顺带去掉双拷贝）；重试前加 200ms 等待；整盘发现行新增打印 `IoAlign/MediaId`（下屏即可坐实数值）。主机 ALL PASS；物料换 `S2bStage.efi` 118,784 B sha256 `15883c49…`（对齐垫大了一档）。照片证据 `evidence/raw/S2B_E2_round31_packwhy2_2026-12-27.jpg`（258,216 B，sha256 `9795b487…`）。**下一次预期**：读到 `packed blob= / seed_identity= / wrote staged.dbr / STAGEONLY`；屏幕上 `IoAlign=0xfff` 出现即为该假设的实机确认。

**R1-A 结果（2026-12-27 00:41，round-32 中转）：通过。** 全阶梯一次到底：`source partition ...` → `packed blob=29556912 extents=9 logical=33554432` → `seed_identity=efbcfc9c83aa751df899a9fac8bfbf9cff47b97b6e7bdd88ae9beddd20171a5b` → `runtime blob at 0x2100000 (7217 pages)` → `wrote \S2B\staged.dbr (29556912 bytes)` → `STAGEONLY complete`。Mac 侧独立核对：`probe validate` OK、`probe identity` 与屏幕 seed_identity **逐字符一致**，blob 哈希/大小与屏幕行一致（29,556,912 = 32 + 9×16 + 7216×4096，页账自洽）。完整记录在 `evidence/s2b/R1A_CROSSCHECK.md`（红线：blob 本体不入仓，只存哈希与 probe 输出；工作区根目录的 `staged.dbr` 是中转副本，核对后可删）。成功屏幕 `evidence/raw/S2B_R1A_success_2026-12-27.jpg`（264,695 B，sha256 `b3f57f98…`）。**下一轮：R1-B**——同一 round-32 二进制不动，manifest 换 `tools/s2b_uefi/r1b/manifest.txt` 内容（`winb ... 0 32768`），跑完带回 `\S2B\handoff.bin`，我用 rbdesc/rbwin 校验器 + 逐窗 sha256 对屏核对。

**R1-B 结果（2026-12-27 00:51，round-32 中转）：阶梯全通、结构全过，但跨轮内容核对有一个待决异常。** 屏幕：`channel B, 1 window(s)` → `win ... cnt=0x8000 bytes=0x1000000 cov=PARTIAL` → `handoff block 144 bytes` → `wrote \S2B\handoff.bin (144 bytes)` → `STAGEONLY complete`。主机侧 `probe handoff`（新子命令）：URB1 结构校验 PASS，144 B=40+104，desc 各字段与 manifest/GPT/run4 完全一致（sha256 记录见 `evidence/s2b/R1B_CROSSCHECK.md`）。**异常**：把 R1-A blob 展开成逻辑 32 MiB（展开正确性由"全展开哈希==seed_identity"钉死）后取前 16 MiB 哈希 = `40428491…57d21`，而 R1-B desc 摘要 = `aa4d2e1d…16515b`——**不相等**。两个候选解释：H1 两次跑之间内部 ESP 变了（例如中间启动过 Windows——待机主确认）；H2 单次 16 MiB 巨型 ReadBlocks 与逐页读返回的字节不同（OEM 驱动大块传输怪癖；本次是板上唯一的巨型读）。**round-33** 已把通道 B 读改为 1 MiB 分块（A 路径不变），判别协议与 2×2 判读表在 `evidence/s2b/R1B_CROSSCHECK.md`：**连续两 boot（R1-B round-33、R1-A）之间绝不在目标机上做任何东西**（manifest 只在 Mac 上换），四个哈希一比即知是谁。照片 `evidence/raw/S2B_R1B_success_2026-12-27.jpg`（247,552 B，sha256 `84a25a1e…`）。

**四哈希会审（2026-12-27 01:15，round-33 背靠背两 boot；机主确认全程从未启动任何 OS）**：A-new seed `699a0562…` ≠ A-old `efbcfc9c…`（blob 大小相同、**9 个 extent 位置完全一致**、内部字节变了）；B-new desc `f308f9c2…` ≠ B-old；A-new 展开前 16 MiB ≠ B-new——**四个哈希两两不同**。2×2 落入"different/same as neither"：要么 **ESP 每次 boot 之间被写**（固件维护写），要么 **读路径不稳定**（驱动 DMA/cache 一致性返回不一致字节）；extent 模式更像小元数据原地改写。判别探针已入 **round-34**：通道 A 打包后对逻辑窗口**同一 boot 内直读流式哈希两遍**，屏幕打 `stream_hash1/stream_hash2/determinism` 行——**同 boot 内相等而跨 boot 不等 ⇒ ESP 被写**；**同 boot 内就不等 ⇒ 读路径不稳**（对 S2b 是大事，需双读一致才可信）。下一协议（详见 `evidence/s2b/R1B_CROSSCHECK.md` 追加节）：①round-34 上盘、manifest 保持 r1a，boot 一次**整屏拍照**（含三行哈希），关机；②同配置再 boot 再拍照；③若确认跨 boot 漂移：再跑并**每 boot 把 staged.dbr 在 Mac 上存成不同名字**（staged_boot1.dbr…）做字节级 diff 定位写入者。教训入档：上一对 blob 被同名覆盖，字节 diff 机会已失。

**确定性判词（2026-12-27 01:36，round-34 连续两 boot，直接引导）**：两 boot 均**直接以 BOOTAA64.EFI 启动、全程无弹窗**（固件过滤假说彻底死亡——历史 boot failed 全是我们应用自己返回错误的副产品）。boot1：`seed==stream1==stream2=6a0a964af183f3a8e09cb3b8e5c80f5b9afdc24e56e660a5fb16b65a3a77f316`；boot2：三值一致=`704f9fb7f1088c931a07aec3d2278136dc8fbdee4ded695358bca01bee11ae82`。**同 boot 内读完全稳定；ESP 前 32 MiB 在 boot 之间被写 ⇒ H1 坐实**。新事实：`IoAlign=0x8 MediaId=0x0`（此前从照片 OCR 猜的 0xFFF 有误——round-31 那次 INVALID_PARAMETER 的根因重新开放，4 KiB 对齐作防御保留；教训：行为变化≠假设被确认）。方法学后果：D4 的两侧哈希验收**必须在同一 boot 内闭环**（loader 打 seed、内核复算比对——机制已这样设计）；跨 boot 的任何 blob 对比只当线索不作证据。照片 `evidence/raw/S2B_R34_boot{1,2}_2026-12-27.jpg`（sha256 `30955de6…`/`c10c2050…`）。**下一步（定位写入者）**：连续两个 boot（物料不动），每 boot 后在 Mac 上把 U 盘 `\S2B\staged.dbr` 另存为 `staged_b1.dbr`/`staged_b2.dbr`，两个都回传，我做字节级 diff 点名被写结构。

**写入者点名（2026-12-27 01:51，背靠背两 boot 字节级 diff）：结案。** 两份 blob 的 extent 表全同，整个 32 MiB 只有 **1 页里的 2 个字节**不同——位置是 ESP 根目录中 `\PersistentInfo.bin`（LFN 完整名；**大小约 70 MiB**，数据簇在窗口之外）目录条目的 **DOS 写时间**，解码为 `17:47:46 UTC → 17:48:58 UTC`，正是两次开机（本地 01:47/01:49，间隔 72 秒）。**板级事实：该机固件每次 boot 都写内部 ESP 的这个持久日志文件**（文件内容本身大概率也在变，只是在窗口外）。由此：r32 的最初 A/B 失配、四哈希两两不同、新 pair 不等——**全部由跨 boot 漂移统一解释**，H2/巨型读理论完全出局；同 boot 内确定性依旧成立。对移植的含义：任何 ESP 内容取证必须**同 boot 闭环 + 记录 boot 编号**；未来 macOS 的 ESP 上会看到这份 70 MiB 遗留文件（无害但要计入容量与变更预期）。完整数据在 `evidence/s2b/R1B_CROSSCHECK.md` "the writer named" 节。**S2b 机制轮 R1-A/R1-B 至此全部收口**；下一站按路线图走 R2（设备仓骨架 + XNU 构建宿主决策 + 适配类接线）。
