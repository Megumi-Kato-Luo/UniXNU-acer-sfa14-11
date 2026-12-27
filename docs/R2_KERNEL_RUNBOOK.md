# R2 内核上板轮（bring-up）操作规程

状态级别：本规程的所有工件均为主机构建级（as-built 哈希见下），**尚无实机观测**。
证据规则沿用全局约定：照片→回传→哈希入 `evidence/raw/`；两侧哈希必须**同 boot 闭环**
（固件每次 boot 重写 ESP 上的 `PersistentInfo.bin`，跨 boot 内容哈希必变）。

## 0. 工件（主机已产出并验证）

| 文件 | 大小 | sha256 |
| --- | --- | --- |
| `esp/EFI/BOOT/BOOTAA64.EFI` | 126,976 | `1d52560f5e86288955e485c4c6a468b0f400fe5e3ee92608141a70e8470d1519` |
| `esp/EFI/UniXNU/Payloads/DarwinBoot.efi` | 61,440 | `d6149308c1fcdd71282eb3185efb75ff9096cae6c423f5bff9d877623c8a70bd` |
| `esp/EFI/UniXNU/Payloads/kernel.plain.macho` | 142,655,488 | `29fae5121de6afffd97e78905940f24003558d9ba72f6fdd958642ac9f5ed752` |
| `esp/EFI/UniXNU/Payloads/kernel.plain.macho.adt` | 16,548 | `bac0cb03d7470bce7afe87bbc0a07c0567b320e7d7b8797178567745d8e05957` |
| `esp/EFI/UniXNU/Payloads/kernel.macho` | 142,655,488 | `29fae5121de6afffd97e78905940f24003558d9ba72f6fdd958642ac9f5ed752` |
| `esp/EFI/UniXNU/Payloads/kernel.macho.adt` | 16,640 | `20b85dd772dea1bc5ab94649a369df5fecba1e7579ef8dfadcf26b12ede15b18` |
| `esp/EFI/UniXNU/Payloads/scratch-data.img` | 29,556,912 | `7faf0a89f56c0f3885dfdab2032f46b0c2aba4936c688e33809bbe831d112493` |
| `esp/EFI/UniXNU/unixnu.toml` | 1,106 | `14c490e5b73ce86b60c801e5066ea0b842a31b4caf775f0c5a09f4d484b386ca` |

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
  --output-dir <…>/UniXNU/out/acer-sfa14-11/esp-2026-12-27 \
  --dtc <…>/WorkBuddy/tools-bin/dtc
# 种子闭环变体再带： --initrd <回传目录>/staged.dbr
```

内核两个变体都在 kit 工作目录：完整 prelink（上面这份，推荐首跑）与
native-only（`…/kernel.macho` 早先备份的 24.7 MB 版，sha `5b470c3a…`，作为回退）。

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

## 3. 本轮验收（R2 bring-up 最小闭环）

- A1：屏幕出现内核文本（DarwinBoot→XNU 交接 + 控制台通路成立）。默认条目 `xnu [plain]`
  不带 initrd、ADT 无 PackedRAMDisk 槽——把"存储驱动是否惹祸"从内核启动里隔离出来。
- A2（选 `seed` 条目时）：内核打印 `native_ram_block_seed_sha256`（或等价 NativeRamBlock
  身份行）——与主机对捆绑内 `scratch-data.img` 算出的
  `7028d78a…9dd43ab`（本 bundle 同世代，见 §0）逐字符一致 ⇒ D4 的"两侧同 boot 闭环"完成。
  注意跨 boot 规则：换任何一轮开机都必须连同新写的 staged.dbr 重新打包，旧 blob 哈希不可复用。
- 若卡在 A1 之前（无内核文本）：先回退 native-only 变体重跑（替换 `kernel.macho` 即可，
  ADT 不变）；仍黑屏则用 `S2BSTAGE.EFI` 链回 S2b 轮并拍照记录最后状态。

## 4. 已知风险与解释预案

- 完整 prelink 把 Apple 原始 kext 并入内核；AMFI/trust-cache 与 owner 链未配置，
  mountroot 阶段预期失败/panic——**在 A1/A2 之后发生即算预期内**。
- `unique-chip-id=0x53464131` 与 `owned_memory_size=6 GiB` 是占位合同值（档案在
  board.toml 注释）；本轮不改。
- ADT 的 `RamBlockWindows` 槽保持全零（通道 B 适配类只编译进、不实例化——O1 未接线），
  DarwinBoot 配对规则允许零槽存在（源码审查级，round 18）。
- 时间基 `timebase-hz=24000000`：round-35 的 `cntfrq_el0=` 打印仍未取——顺带在下一次
  S2b 链开机时跑一张照片补上（判定 F1 挂账）。
