# R2 XNU 构建路径评估（2026-12-26）

状态：**已评估**。证据等级=主机验证级（真实跑了 kit 解析与网络探测，**未做编译**）。
目的：为 R2（DarwinBoot + 内核 + RamBlock 挂载，即 D4 两侧哈希对比轮）确定构建链形态、
宿主选型、资源预算与本板设备仓缺口。

## 0. 结论速览

- 构建链**可行且已被官方文档+本机 kit 解析双重确认**。唯一本机硬缺口：**未装完整 Xcode**
  （kernel step 在 macOS 上要 Xcode + `iphoneos` SDK；本机只有 CommandLineTools）。
- 建议顺序：先跑 R1-A/R1-B 机制轮（与内核无关，见 `docs/S2B_RUNBOOK.md`）；同期机主选定
  构建宿主；然后按 §4 建本板设备仓骨架；`defconfig + status + porting-record check` 通过
  即 configuration area 收口。

## 1. 评估中实测确认的链路（主机验证级）

- 主仓浅克隆 HEAD `ef97191f9624513d043f72de91f778d8e3f4f3d3`；`profiles/os/` 含
  **`macos-27.3-26C5035r`**（`arch=arm64e`、`target=macosx`、`ios_version=27.0`；
  页表默认 16 KiB CPU、可选 4 KiB——本板走 Yoga 同款 EL1 4 KiB 路线）。
- **XNU 源 = `github.com/apple-oss-distributions/xnu.git`**，tag `xnu-12377.121.6`
  （commit `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`）。profile 自注：Darwin 26 源码未发布，
  Apple 该版实际内核是 xnu-13432.60.57，由 `patches/xnu/series` 补 macOS syscall/KPI/machine
  config——**官方其他板子已在同一 profile 上真机跑通 macOS 27.3**（主仓 device-records）。
- kernelcache 来源：os profile `[ipsw]` 内嵌 `UniversalMac_27.3_26C5035r_Restore.ipsw`
  （Mac17,11，k114cap）；本机 HEAD 探测 **HTTP 200，27,206,093,542 B**；`fetch` 清单含
  KernelCache/DeviceTree/StaticTrustCache/System/App trustcache；prelink 对解压后
  kernelcache 有 `kernelcache_sha256` 指纹 pin（`d1003b51…`），prelink 工具=组件 `XnuPrelink`。
- 用 Yoga 基线快照作 `-D` 实跑 `./unixnu defconfig yoga_slim7x_macos_defconfig` +
  `./unixnu status`：16 组件、四段 patch series 顺序全部解析成功；
  `python3 scripts/porting-record.py check` 对基线快照 **14 areas 通过**。
- 嵌入式组件机制（我们的适配类将走的路）：`[kernel] archives` +
  `kernel.embedded_components`（如 `RamBlock ← build-yoga-usb-storage.py`）——用锚定式
  源码变换脚本把上游组件源码注入 XNU 源树、随内核一次编译；补丁面另按
  `patch_series = [arch, soc, os, device]` 四级。
- boot-args 密封在打包步（主仓 `scripts/seal-source-crypto-kernel.py --kernel-args`）；
  ADT 槽配对断言在设备仓 `tools/pack-stage1-esp.py`——与本仓 `tools/s2b_pack/adt_slots.py`
  机制已对齐（第十八/二十二轮）。

## 2. 构建宿主三选一

| 方案 | 前置 | 成本/风险 | 备注 |
| --- | --- | --- | --- |
| **A 本机本地构建**（推荐，若接受装 Xcode） | 装完整 Xcode 26.x（Apple ID 浏览器下载，≈40 GB）；`brew install cmake ninja llvm dtc mtools unifdef`（本机已有 brew） | 一次性安装；xnu 全量编译本机 16 核 x86_64 估 1-3 h/次 | 迭代最快；产物全程不出本机 |
| **B GitHub macOS runner** | fork 主仓跑 `macOS build` workflow（`macos-26` 镜像自带 Xcode 26.6）；本板设备仓需上 GitHub（私有仓需 `UNIXNU_DEVICE_TOKEN`） | 官方定位 build-check：只发布脱敏文本日志——**kernel.macho 要自己在 fork 里加 artifact 步骤**；macOS 分钟数按 10x 计费，全量编译 2-4 h | 零本机安装；可先做链路 smoke |
| **C Linux 工具链** | 另一台 glibc Linux（本机无 docker/podman/VM）；`scripts/linux/setup-toolchain.py` 一次性构建无 Xcode 工具链（自研 clang+xnu builtins、ld64、mig、lzfse…，编译 clang 本身占大头） | VM 在 Intel mac 上跑 Linux 性能差；外部机器则数据要搬运 | 官方完整支持的路径，适合没有 Mac 的团队 |

Rust 1.98 只有 Metal bridge（Stage 3 GPU）需要，R2 跳过。`--skip-setup`/Data seed 扩容要
macOS 镜像工具（本机 A 方案原生支持；B 方案在 runner 上）。

## 3. 资源预算（本地路径）

| 项 | 量 | 现状 |
| --- | --- | --- |
| Xcode | ≈40 GB | 未装（决策点） |
| IPSW（一次性） | 27.2 GB | CDN 可达 200 |
| kit tree + build + out | 估 25-40 GB | — |
| 合计 | ≈100 GB | 本机可用 261 GB ✓ |

## 4. 本板设备仓缺口清单（working name `UniXNU-acer-sfa14-11`）

1. 仓骨架：本工作区 `board/` 升级为 Format 2 设备仓（board.toml/configs/dts/tools/patches）。
2. `board.toml`：`soc_source = "sm8750"`（X1E 与基线同 feed）；`os_profile = "macos-27.3-26C5035r"`;
   `[components]` **去掉 ShengUfs**（本板无 UFS），保留 RamBlock/VerifiedRoot/DarwinBoot/
   GopFramebuffer/ArmCpu/ArmDTPlatform/XnuPrelink；`archives` 挂本板
   `build-s2b-staging.py`；`kernel.embedded_components` 指向它。
3. `configs/sfa14_11_macos_defconfig`。
4. `dts/sfa14_11.dts`：stage-1 最小集（12×Oryon 三簇、GICv3、19.2 MHz timer、内存图、
   GOP 面板）——取值全部用现有证据（社区 DTS 参考 + ACPI/DSDT 收口项），未验证项按
   惯例标注证据等级。
5. `patches/xnu/series`（device 层）：复用 yoga 板级诊断/console 类补丁 + 本板自有。
6. `tools/`：打包移植（`pack-stage1-esp.py` 流程 + 我们的 `adt_slots.py` 槽预置接线）+
   S2B manifest 生成器（分区 GUID 读自 partitions/BlockIo 观测）。
7. **`build-s2b-staging.py`**：锚定式把 `RamBlock@847e7207` 上游源 + 我们的通道 B 适配类
   （`rbwin` 逻辑核 + 骨架 O1-O4 接线）注入源树——这是 S2b 在内核侧的正式落点。
8. `unique_chip_id`：本板平台种子自定（十六进制，记入档案）。

## 5. 风险与开放项

- **Xcode 具体版本**：runner 默认 26.6；本地按主仓 CI 矩阵对齐（装完记版本入 provenance）。
- IPSW 为 2026FallSeed beta 通道，URL 可能轮换——下载即记 sha256，勿依赖 URL 长存。
- prelink 基座是 Mac17,11（Apple Silicon）kernelcache：对本板无影响（Yoga 同 profile 已真机证明）。
- GitHub runner 发布物默认无镜像；fork 侧自加 artifact 属我们自己维护。
- arm64e/PAC：X1E-78-100 与 Yoga 同 SoC，Oryon v1 有 FEAT_PAuth（device-records 佐证）。
- 内核**无 NVMe 驱动**在 R2 是预期状态（S2c 才补），R2 根=RamBlock RAM 根，与规划一致。

## 6. 建议执行顺序

1. **R1-A/R1-B 机制轮**（runbook 就绪；先验证 loader 链，完全不等内核）。
2. 宿主决策（推荐 A；若想零安装先验证链路，先跑一次 B 做 smoke）。
3. 设备仓骨架（§4）→ `defconfig + status + porting-record check` 通过 = configuration 收口。
4. `./unixnu build kernel` 首 smoke（预期 1-3 h）→ 适配类接线（O1-O4）→ R2 实机。

## 7. Provenance（本轮外部获取）

| 项 | 值 |
| --- | --- |
| 主仓 clone | `UniXNU/UniXNU` @ `ef97191f9624513d043f72de91f778d8e3f4f3d3`（shallow，本仓外 scratch） |
| org 仓库清单 | `evidence/upstream/unixnu-org-repos.json`（HTTP 200，304,132 B，sha256 `bc4df748487aa0c1ddb00666f1130cf311e6d442fb42e899e940339a247d1258`） |
| 主仓 README | `evidence/upstream/unixnu-main-README.md`（HTTP 200，3,113 B，sha256 `626bb03e…309c3`） |
| IPSW HEAD | `updates.cdn-apple.com/2026FallSeed/…/UniversalMac_27.3_26C5035r_Restore.ipsw` → 200，content-length 27,206,093,542 |
| 站点文档 | unixnu.com `/building`、`/guide/requirements`（2026-12-26 抓取） |
| kit 实跑 | `defconfig`+`status`+`porting-record check`（对基线快照，全过） |

## 8. 设备仓骨架落地（2026-12-27，configuration 收口进行中）

- **布局**：工作区根目录即 Format 2 设备仓（`board.toml / feeds.toml / configs/ / dts/ / patches/ / porting.toml` 提升到根；`board/` 仅保留 `edk2/`（S2b 模块 DSC）与 `i2c-map.md`）。kit 完整浅克隆放在仓外同级：`../UniXNU`（HEAD `ef97191f9624513d043f72de91f778d8e3f4f3d3`，与评估轮一致；此位置对应 `board.toml [package] unixnu = "../UniXNU"` 的兄弟目录约定）。这样 `porting-record check` 要求的"evidence 引用必须是仓内存在文件"天然满足（`evidence/`、`docs/`、`s2b_proto/` 都在仓内）。
- **§4 缺口逐项状态**：1 仓骨架=完成（含文档 60 处路径同步）；2 `board.toml`=完成（去 ShengUfs/Adreno740/NativeMetal，加 VerifiedRoot；`archives` + `[kernel.embedded_components] RamBlock = build-s2b-staging.py`；`[payload.adt]/[payload.runtime]` 补齐，`unique_chip_id = "53464131"`（"SFA1"，本板种子在此留档）；3 defconfig=完成（force_load 改本板归档名、GPU/SOURCE_STORAGE 关）；4 DTS=已存在（证据标注版，待 G2/W4/HID 实机值回填）；5 `patches/xnu/{series,hamoa-series}`=完成（同 SoC 基线复用 + 来源与取舍注记，`hamoa-oryon-smp` 覆盖 12 核 3 簇——此前对 sm8750 feed 的 8 核 2 簇担忧对本板不适用）；6 `tools/`=完成（`gen-s2b-manifest.py` 可用；`pack-stage1-esp.py` 等价物待 kernel 出来后接线）；7 `build-s2b-staging.py`=骨架（响亮拒绝直至 O1-O4 接线）+ `build-acer-sfa14-11-stage1-stubs.py`=骨架；8 unique_chip_id=完成（见上）。
- **三连检状态**：`./unixnu defconfig acer_sfa14_11_macos_defconfig -D ../Macos` **过**；`./unixnu status -D ../Macos` **过**（186 补丁、全部 refs 钉死：xnu `ac9718fb1af6`、edk2 `cfb93724a06f`、sm8750 `feaa135df476`）；`scripts/porting-record.py check --device ../Macos` = porting.toml 已按 kit schema 重构（14 区、host/device 证据带 command+40hex revision、状态迁移出 `blocked-needs-device` 私有值），当前**只差仓的初始 git 提交**（revision 占位 `__C1__` 待换成初始提交哈希；git 身份待机主确认）。
- **三连检全绿（2026-12-27 03:0x）**：porting-record check 输出 `acer-sfa14-11: 14 structured areas checked`。修复过程中 check 抓到三类真实问题：TOML 未转义反斜杠（13+ 处）、evidence 引用指向仓外或上游路径（20 处，已重映射到仓内快照文件）、私有状态词不在 kit 五值集。仓已发布并推送：Megumi-Kato-Luo/UniXNU-acer-sfa14-11（main 收口于本轮提交；历史 = 快照 C1 f7b4c8f4 + 绑定提交 + 收口提交；edk2/工具链大快照与中转件已 gitignore）。configuration 区收口完成。
- **宿主已定=方案 A（2026-12-27）**：Xcode 26.5（17F42）+ iPhoneOS26.5 SDK；python 3.13.12。Homebrew 6.0.22 对本 Intel 机仍不可用（`manifest_sha256` bottle bug，官方已弃 Intel）→ cmake 3.31.6（universal 官方包）与 ninja 1.12.1（官方 zip）安装到仓外 `WorkBuddy/tools-bin` 并在 kit 命令 PATH 上注入；dtc/mtools 推迟到实际需要的步骤；内核步骤若要求上游 LLVM/lld 用 `--clang-bin` 指官方 release。fetch 已在跑（kit `ef97191f…`，设备仓 `../Macos`）。
- 附带收获：GTDT `CntFreqBase = 0xFFFFFFFF`（本板固件不指定时间基，CNTFRQ_EL0 为准）——时间基判定改挂到 S2bStage round-35 的 `cntfrq_el0` 打印上。
