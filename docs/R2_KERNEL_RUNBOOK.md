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

## 0. 工件（主机已产出并验证；当前=v13 目录 `out/acer-sfa14-11/esp-2026-12-29d/`）

本节工件为 **v13**=AES 同族地雷拆除轮，**已实跑两轮回归干净（2026-12-29，ADDENDUM 15：[seed] 挂根循环/NRB 行逐段与 v12 相同、零 panic；[plain] 与 v11/v12 相同）**（ADDENDUM 14：主机审计在 v12 镜像的 `__ZTV9NativeAES`
槽 277..284 发现 8 个**裸 .set 引脚**（根因⑤同形，等待被虚分派引爆）；修复=AES 绑定器全部
函数引脚改内核内垫片（21/22，仅 gMetaClass 保持 .set）。新增永久闸门
`scripts/check-aes-vtable.py`（对 v12 基线正确 FAIL、对 v13 PASS），连同
`check-nrb-vtable.py` 双双 PASS）。v12=esp-2026-12-29c 已实跑通过（root 路径端到端证明，
ADDENDUM 13）；v13 判定点=[seed] 与 v12 行为一致（挂根被拒终态照旧）、[plain] 与 v11/v12
一致零 panic；storage/NRB 行为不受影响（toml 未变，kernel 仅 AES 绑定段变化）。

| 文件 | 大小 | sha256 |
| --- | --- | --- |
| `esp/EFI/BOOT/BOOTAA64.EFI` | 126,976 | `1d52560f5e86288955e485c4c6a468b0f400fe5e3ee92608141a70e8470d1519`（不变） |
| `esp/EFI/UniXNU/Payloads/DarwinBoot.efi` | 61,440 | `d6149308c1fcdd71282eb3185efb75ff9096cae6c423f5bff9d877623c8a70bd`（不变） |
| `esp/EFI/UniXNU/Payloads/kernel.plain.macho` | 142,655,488 | `2c5cd0527ccb4590468adecfe68135961d1187ddde999659d08e28620d5e6a76`（=kernel.macho） |
| `esp/EFI/UniXNU/Payloads/kernel.plain.macho.adt` | 16,508 | `b30856dca67e1b365ebd624996a4f7b5b7e082712de76b015afb9bd3e33008af`（random-seed 轮换） |
| `esp/EFI/UniXNU/Payloads/kernel.macho` | 142,655,488 | `2c5cd0527ccb4590468adecfe68135961d1187ddde999659d08e28620d5e6a76` |
| `esp/EFI/UniXNU/Payloads/kernel.macho.adt` | 16,600 | `7628c2a670db77a5fe9f9e3b6446b7cf3898b0eaedc2b7ffa6d5009705122854`（random-seed 轮换） |
| `esp/EFI/UniXNU/Payloads/scratch-data.img` | 29,556,912 | `7faf0a89f56c0f3885dfdab2032f46b0c2aba4936c688e33809bbe831d112493`（不变） |
| `esp/EFI/UniXNU/unixnu.toml` | 1,130 | `24ced2219bc12cfd5f9b02198c50cc4ad0856b8d053dc6d16baf9881c5e1f970`（与 v12 相同：seed 含 `rd=disk0`） |


