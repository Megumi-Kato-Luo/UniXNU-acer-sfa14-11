# 负结果与已知边界

采集时间 2026-12-23（Windows 侧）与 2026-12-24（Mac 端源码复核）。每条含目标与适用基线、方法与条件、观测、结论边界、重测条件。

## 1. "nvme0n1p4 是 .mbn 的唯一来源"被推翻

- 目标与基线：SFA14-11 固件来源认定，历史项目记录。
- 方法与条件：Windows 只读枚举磁盘分区，并扫描驱动存储目录。
- 观测：该盘只有 4 个分区，第 4 分区是 214747316224 字节的数据卷，不是固件分区。驱动存储内有 18 个 `.mbn`，含 ADSP、CDSP、VSS、EVA、WLAN、HDCP，可在不刷写固件的前提下读取。
- 结论边界：DriverStore 可覆盖 XNU 侧可能需要的 remoteproc 与 WLAN 固件。若某个特定 blob 只在 OEM 分区存在，仍需分区侧确认。
- 重测条件：当 XNU 侧需要某个 DriverStore 中没有的 blob，或需要 OEM 版本（例如带不同签名或版本）时重测。

## 2. Windows 侧无法确定 I2C-HID 设备的父总线

- 目标与基线：确认键盘与触控板的实际 I2C 总线号与 7 位地址，基线为 `ccmd16/UniXNU-yoga-slim7x` HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5` 的 `i2c0` 描述。
- 方法与条件：`Get-CimInstance Win32_PnPEntity` 读 `Parent` 字段；`pnputil /enum-devicetree`。
- 观测：`ACPI\QTEC0001` 与 `ACPI\QTEC0002` 的 `Parent` 为空；`pnputil /enum-devicetree` 无输出。注册表只给出 ACPI `_HID` 与 `Device Parameters`，不含总线号或 I2C 地址。
- 结论边界：历史记录的 `048D:8987`、`36B6:C001` 与"都在 i2c-1"仍是源码审查级，不能写成实机通过。
- 重测条件：在任何可启动 Linux 或 XNU 环境上枚举 `i2c` 总线与设备地址时重测。

## 3. "mainline 不存在 acer 的 x1e 板级 DTS" —— 作废（2026-12-24 更正）

- 目标与基线：核对"mainline acer DTS 判为复制 T14s"这条判定的出处。
- 方法与条件：读取 `Documentation/devicetree/bindings/arm/qcom.yaml` 与 `arch/arm64/boot/dts/qcom/Makefile`。
- 观测（2026-12-24 复核，快照见 `evidence/upstream/`）：
  - `qcom.yaml` 第 1296 行组：`acer,swift-go-sfa14-11`、`medion,sprchrgd14s1`、`tuxedo,elite14gen1` → `const: qcom,x1e78100`、`const: qcom,x1e80100`（与上一轮一致）。
  - `Makefile` 第 544-545 行：`x1e78100-acer-sfa14-11-el2-dtbs := x1e78100-acer-sfa14-11.dtb x1-el2.dtbo`，`dtb-$(CONFIG_ARCH_QCOM) += x1e78100-acer-sfa14-11.dtb x1e78100-acer-sfa14-11-el2.dtbo`。
  - 文件本身存在：`arch/arm64/boot/dts/qcom/x1e78100-acer-sfa14-11.dts`，31902 字节、1566 行，单提交历史，提交 `7bde0047368525887368ddf112ab590d2da6ea45`（2026-12-04），作者 GitHub 账号 `Bins94`。
- 上一轮记录冲突的原因：上一轮读取的 Makefile 快照为 313 字节的 HTTP 429 限流错误页，不是文件内容。该半边结论作废，见第 8 条。
- 结论边界：判定"复制 T14s"本身改由量化结果支持（第 7 条），出处已定位。acer DTS 仍不作为本板事实来源，只作为源码审查参考。
- 重测条件：实机能读出 I2C 地址、面板型号与音频控制总线时，用实机结果覆盖该文件的具体取值。

## 4. Windows 侧只见 Slimbus，未见 SoundWire 节点

- 目标与基线：确认 SFA14-11 音频控制总线类型，历史记录为 SoundWire 被 LPASS pinctrl clock 阻塞。
- 方法与条件：Windows 只读设备枚举。
- 观测：存在 `Qualcomm(R) Slimbus Device`（`ADSP\VEN_QCOM&DEV_0C0F`）与 `Aqstic Audio DSP and Calibration Manager`（`SUBSYS_180B1025`），未见 SoundWire 设备节点。
- 结论边界：Windows 驱动栈走的是 ADSP 侧路径，不能据此否定 XNU 侧的 SoundWire 依赖。两条记录并存，关系未确认。
- 重测条件：在实机 Linux 上查 `slimbus` 与 `soundwire` 总线目录以及 LPASS pinctrl clock 状态时重测。

## 5. 本机无法做 Linux 侧取证

- 目标与基线：在本机（即目标硬件本身）执行 Linux 侧枚举。
- 方法与条件：检查是否存在可启动 Linux 或 WSL。
- 观测：本机无可启动 Linux。`wsl` 命令被命令安全策略拒绝，无法确认 WSL 状态。
- 结论边界：所有 Linux 侧项目（总线、GPIO、中断、SMMU、 remoteproc、PCI）都只能在 Mac 端产物回到目标机后验证，或在外接可启动环境验证。
- 重测条件：当出现可启动 Linux 环境（外接 USB 或 CI 上的可引导镜像）时重测。
- 2026-12-24 第三轮更新：机主确认**这台设备没有可用的 Linux，也不做自制可启动介质**，所以 `C` 组与"Linux `acpidump` 取 IORT"这条路线关闭。替代路线改为 Windows 管理员下的 kernel32 `EnumSystemFirmwareTables` + `GetSystemFirmwareTable`（provider `'ACPI'`）导出全部表，Mac 端用 `tools/iort_dump.py` 解析；设备拓扑与身份改由 `Get-PnpDevice` / `Get-PnpDeviceProperty` 取证。最初写的 `Get-CimInstance Win32_ACPITable` 不可用，见第 15 条。WSL2 不采用：它运行在轻量虚拟机内，`/sys/firmware/acpi/tables` 是虚拟机自身的 ACPI 而非宿主机固件表（未实测，属路线判断）。

## 6. 管理员权限项本轮读不到

- 目标与基线：Secure Boot 状态与 ESP 内容。
- 方法与条件：`Confirm-SecureBootUEFI` 与卷路径只读列举。
- 观测：均返回访问被拒。
- 结论边界：`Secure Boot 已关闭`沿用历史记录，本轮未验证。ESP 内容未知。
- 重测条件：以管理员运行同一命令时重测。

## 7. acer 板级 DTS 与 T14s DTSI 的重合度（量化，支持"复制"判定）

- 目标与基线：判定第 3 条引用的文件在多大程度上是本板事实。
- 方法与条件：逐行比对 `evidence/upstream/x1e78100-acer-sfa14-11.dts`（1566 行）与 `evidence/upstream/x1e78100-lenovo-thinkpad-t14s.dtsi`（1985 行），统计非空行重合数；快照与哈希见 `evidence/provenance.csv`。
- 观测：1405 / 1566 非空行完全一致，重合度 89.7%；`diff` 输出 1412 行。acer 文件的差异集中在：`model`/`compatible`、`backlight` 用 `&pm8550_pwm` 通道 3（T14s 用 `&pmk8550_pwm` 通道 0）、`chosen.stdout-path = "serial0:115200n8"`（`serial0 = &uart21`）、SoundWire 与 WSA 宏卡的扬声器路由与 DMIC 分配、`wcn7850-pmu` 与 `vreg_wcn_*` 供电、`pcie4`/`pcie6a` 的复位与唤醒 GPIO。I2C-HID 段照抄 T14s（含被删掉型号的注释）。
- 结论边界：该文件是社区作者的派生文件，不是本板实测。重合部分继承 T14s 的假设；只有差异部分是本板专属声明，且同样未经实机确认。作为源码审查参考可用，作为事实来源不可用。
- 重测条件：实机枚举 I2C 总线与地址、读取 EDID、确认音频控制总线后逐节点覆盖。

## 8. 上一轮 Makefile 判定的方法缺陷（抓取完整性）

- 目标与基线：外部源码引用的可复核性。
- 方法与条件：上一轮通过 HTTP 抓取 `arch/arm64/boot/dts/qcom/Makefile`；本轮重新抓取并核对字节数与 HTTP 状态。
- 观测：上一轮快照 313 字节，内容是 `429: This request was rate-limited ...` 错误页。本轮完整抓取 32976 字节（SHA-256 `fd6539939bcd22787726134090fd8f31e1dec1cc7c577645cadabd58b9ce4882`）。
- 结论边界：任何"文件不存在"或"无该条目"的结论必须以完整抓取为前提，并在快照中保留字节数与哈希。限流、重定向或错误页不能当作文件内容。
- 重测条件：每次引用外部文件时，核对 HTTP 状态、字节数与 SHA-256；发现快照异常即重抓并重新判定。

## 9. "基线 `dts/yoga_slim7x.dts` 含 `i2c0 keyboard@5`、`touchpad@2c`、`hid-descr-addr 0x20`"不成立于 HEAD

- 目标与基线：`docs/MAC_CONFIRM_LIST.md` M5 与 `board/i2c-map.md` 的差异表前提。
- 方法与条件：完整抓取基线 HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5` 的 `dts/yoga_slim7x.dts`（3689 字节），全文逐行读取；在基线仓库全文检索 `i2c`、`hid-descr`、`keyboard`、`touchpad`。
- 观测：基线 DTS 只有 `model`/`compatible`、`cpus`（12 个 Oryon 节点）、`psci`、`memory@80000000`、`soc` 与 `intc`（GICv3，`unixnu,adt-name = "intc"`）。没有任何 I2C 或 HID 节点。基线仓库内 `i2c` 只出现在 `porting.toml`（Stage 4 计划）与 `package/yoga-cdc/qcom-dwc3.c`。全文检索无 `keyboard@5`。
- 结论边界：M5 中"基线值"一栏不能从基线 DTS 取得。基线的 I2C-HID 是待办阶段，不是已落地的板级描述。`touchpad@2c` 与 `hid-descr-addr 0x20` 的实际出处是 Linux mainline 的 T14s/Acer 文件（见第 7 条）。`keyboard@5` 无来源支撑，作废。
- 重测条件：实机枚举 I2C 与 HID 描述符地址后写入本板 DTS；届时 `dts/acer_sfa14_11.dts` 的对应节点从"参考值"升级为实机值。

## 10. `soc_source = "sm8750"` 与本板 GPU 路径的关系需分开看

- 目标与基线：`board.toml` 的 `soc_source` 沿用基线，基线值来自小米 Pad 8 Pro 的复用（`porting.toml` findings）。
- 方法与条件：读取 `IssacL04/UniXNU-sm8750-common` 在 `feeds.toml` 钉住的提交 `feaa135df4763e3c19a155402e6b17b124a12e13` 的说明。
- 观测：该 common 仓库描述的是 SM8750（Adreno 830、Gen8 GMU）的 GICv3、19.2 MHz timer、UFS/GCC、SMMU 资源；其 DTSI 的 GPU 节点是 A830 后端，`chip-id` 用 `0x44050001`，且 CPU 拓扑为 8 核 2 簇（Aff1 核、Aff2 簇）。本板是 A7xx 的 Adreno X1-85，走 `Adreno740` + `NativeMetal`，基线 DTS 是 12 核 3 簇。
- 结论边界：`soc_source = "sm8750"` 只覆盖被复用的共享资源，不能据此推断本板 GPU 节点、SMMU 行为或 CPU 簇数。GPU 字段需按 `NativeMetal` 与实机单独确认；SMP 簇数与 patch series（基线用 `device:patches/xnu/hamoa-series`）需确认是否支持 12 核 3 簇。
- 重测条件：在固定版本的 sm8750 feed 与 `NativeMetal` 文档上核对本板实际用到的节点与符号后重判。

## 11. "目录里有组件就能直接用于本板存储硬门槛"被推翻

- 目标与基线：内部 NVMe 作根卷这一硬门槛的可实现性，基线为 `https://unixnu.com/porting/drivers` 的存储能力行与基线 `ShengUfs` 选择。
- 方法与条件：检索组件目录与驱动仓库清单（存储与根能力、官方驱动清单、社区驱动清单）。
- 观测：存储与根能力的实现列表是 `ShengUfs`、`RamBlock`、`VirtioMmioBlock`、`VerifiedRoot`；官方驱动清单没有 PCIe NVMe 驱动，社区驱动只有 UFS 与 eMMC 分支。`ShengUfs` 服务的是基线板的 UFS，本板是 M.2 PCIe NVMe。
- 结论边界：本板的存储硬门槛没有现成驱动路径。可走路线：先用外置 USB 根（`QcomDwc3` 有实现，基线用它达到根），再立项 PCIe 主机控制器与 NVMe 命名空间驱动，或改走固件 block I/O。这是能力缺口，不是实机失败。
- 重测条件：目录出现 PCIe NVMe 实现，或本板实机通过固件 block I/O 或新驱动完成一次完整读请求时重判。

## 12. 基线的 `AdrenoMetal` 选择不是本板应沿用的名字

- 目标与基线：`board.toml` 的 `[components] include` 沿用基线，其中含 `AdrenoMetal`。
- 方法与条件：检索 `https://unixnu.com/drivers/repositories` 与组件目录说明。
- 观测：`AdrenoMetal`（`metal2vulkan` + Turnip）被标为 Deprecated、不建议新移植采用；mainline 是 `NativeMetal`。基线 findings 也记录 CI 已改用 standalone `UniXNU/NativeMetal`（`NativeAdrenoMetalV2`，零 `metal2vulkan`/Vulkan/Turnip）。
- 结论边界：本板选择写 `NativeMetal`。这是命名与路线层级的事实，不改变本板 GPU 尚未实机的事实。
- 重测条件：若本板最终采用其他前端，按目录 canonical ID 重新选择并回写。

## 13. "mainline 的 PCIe 节点没有 `iommus`，所以本板 NVMe 不需要 SMMU" —— 作废（2026-12-24）

- 目标与基线：X1E PCIe 端点（内部 NVMe）的 DMA 是否需要 SMMU 翻译。基线是 `evidence/upstream/hamoa.dtsi` 里
  `pcie6a` 无 `iommus` 且 `dma-coherent`、`pcie_smmu: iommu@15400000` 标 `status = "reserved"`（Gunyah 持有）且无节点引用。
- 方法与条件：先由 mainline 设备树得出"IOVA==PA、不必编程 SMMU"的推论；随后 `git ls-remote` 列出基线仓库全部 35 个 ref，
  用 `git fetch --depth 1 --filter=blob:none` 拉取全部分支 tip，逐 ref 扫描文件名与 `porting.toml`，定位到分支
  `feat/yoga83ed-tlmm-dpu-smmu`（提交 `30d22317dbf32214f923440cdd8494c687544c38`，2026-12-24 12:58 +0800）的
  `docs/yoga-wifi-pci.md`（快照 `evidence/baseline/branch-pcie/yoga-wifi-pci.md`）。
- 观测：该文件写 "The earlier IORT study assigns Wi-Fi SID 0x40100 and storage SID 0x60100 to the same SMMUv3.
  Coherency alone does not establish identity DMA. The component defaults to a 32-bit DMA mask. Require a bounded
  `map_phys` callback."。同分支的 `package/yoga-wifi/YogaWifiPcie.inc` 用 `pDmaAlloc` 分配并把 MSI 目标限制在
  `≤ 0xfffff000`；其 network 区 findings 记 "mask 31, MSI 98"（device 级）。
- 结论边界：mainline 设备树的写法描述的是 DT 启动路径，不能推断 UEFI + ACPI 启动（本板路径）下 PCIe DMA 是 identity。
  两条证据并存且互相限制：DT 侧无 `iommus`、ACPI/IORT 侧有 SMMUv3 与逐端点 stream ID。本条只推翻"不需要 SMMU"这半边结论，
  不推翻"`pcie_smmu` 在 mainline 里由 Gunyah 持有"这一事实。是否 identity 只能由 `docs/NVME_PCIE_PLAN.md` §5 的 P1 探针判定。
- 重测条件：读到本板 ACPI IORT（G8）并完成 P1 探针（G6）后重判；探针显示按物理地址命中时，B3 采纳项升为单轮实机。

## 14. "基线仓库里没有任何 PCIe 实现"不准确；"基线已适配内部 NVMe"也不成立（2026-12-24）

- 目标与基线：基线 `ccmd16/UniXNU-yoga-slim7x` 的 PCIe 与 NVMe 状态。基线是 main 分支
  `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5` 的 `porting.toml`（network 区 `procedure = ["Bring up X1E PCIe + SMMU, …"]`）
  与 README 的 Stage 2 表述。
- 方法与条件：`git ls-remote origin` 列全部 ref（35 条）；`git fetch --depth 1 --filter=blob:none origin '+refs/heads/*:refs/remotes/origin/*'`
  拉齐分支 tip；逐 ref 做文件名扫描（`nvme|pcie|pci`）与 `porting.toml` 关键词计数；把命中文件取到
  `evidence/baseline/branch-pcie/` 并记哈希。
- 观测：main 分支只有三处 NVMe 文本，语义都是"不要改动内部 NVMe"。**没有任何分支**含 NVMe 块设备实现（文件名扫描 0 命中）。
  但分支 `feat/yoga83ed-tlmm-dpu-smmu` 比 main 多出 `docs/yoga-wifi-pci.md`、`package/yoga-wifi/YogaWifiPci.{c,h}`、
  `package/yoga-wifi/YogaWifiPcie.inc`、`tests/yoga-wifi-pci.{c,py}`，即 `pcie4` 的 PCIe 接管实现；
  其 network 区有 device 级证据（run #151 "mask 31, MSI 98"；runs 152-160 有 20~25 个 BSS 的扫描结果）。
- 结论边界：基线的 PCIe 工作在**未合并的分支**上、目标是 `pcie4` 上的 WCN7850，不是内部 NVMe 根卷。可复用的是接管形态的
  PCIe 主机层结构，不是现成组件；引用时必须写分支名与完整提交号，不能写成 main 的状态。
  "Yoga 已适配 NVMe"这一表述按现有全部证据不成立。
- 重测条件：该分支或等价实现合并进 main、或出现 NVMe 块设备文件名/目录条目时重判。

## 15. 两条取证方法本身是错的（2026-12-24 第四轮，由机主实跑暴露）

- 目标与基线：在 Windows 侧导出 ACPI 固件表（G8/W1）与定位 NVMe 端点身份（G7）。基线是我上一轮写进 `docs/TODO_EVIDENCE.md` 的两条命令。
- 方法与条件：机主在目标机 PowerShell 实跑。
  - `Get-CimInstance Win32_ACPITable` → `Get-CimInstance : 无效类`，`HRESULT 0x80041010`（`root\cimv2` 里没有这个类）。
  - `Get-PnpDevice | Where-Object { $_.FriendlyName -like '*NVMe*' }` → 返回空，导致后续 `Get-PnpDeviceProperty -InstanceId` 收到 null 并报参数验证错误。
- 观测与归因：
  - `Win32_ACPITable` 这个类名来自一篇二手博客（搜索结果的聚合摘要），我未按门禁核实其存在性与命名空间就写进了清单；该类在本机不存在。有微软文档背书的通道是 kernel32 `EnumSystemFirmwareTables` + `GetSystemFirmwareTable`，provider `'ACPI'`，同名表（如多张 SSDT）只返回第一张，要取全部同名表需要别的通道。
  - `*NVMe*` 匹配不到 NVMe 控制器：Windows 上常见名称是 `Standard NVM Express Controller`（带空格）。正确做法是从 `Win32_DiskDrive` 反查 `PNPDeviceID`（`PCI\VEN_xxxx&DEV_yyyy&SUBSYS_…`），再走 `DEVPKEY_Device_Parent` 父链。
- 结论边界：这是**方法级**错误，不构成任何硬件事实；两条命令的失败不说明"没有 IORT"或"没有 NVMe 设备"。修正后的命令已写回 `docs/TODO_EVIDENCE.md` 的 W1 与 G7。
- 重测条件：以修正命令重跑。kernel32 路线若返回 `Access is denied`（`SeSystemEnvironmentPrivilege` 未提权），记录错误码并要求管理员窗口；若枚举出的表清单里没有 `IORT`，那才是关于固件的真实证据，需按 G8 的判定重做 B3。
- 2026-12-25 补充（同类方法级错误第三处，自查定位）：`tools/dump_acpi_windows.ps1` 初版把 provider 四字符码按小端拼（`'ACPI'` 拼成 `0x49504341`），`EnumSystemFirmwareTables` 返回 0、`GetLastError=1`（`ERROR_INVALID_FUNCTION`）。provider 应按**大端**拼（`0x41435049`，与常见 `'RSMB'`=`0x52534D42` 同型）；**表 ID** 才是文档所说的小端"反串"（`FACP`→`0x50434146`），那一半原本就对。脚本已修（provider 改 `Be()`），并新增打印 `Elevated=` 状态，便于把 err=1（provider 错）与 err=5（未提权）分开。`err=1` 本身不证明本机禁止访问固件表。

## 16. G1 探针脚本 `startup.nsh` 语法错误导致零日志（2026-12-25 第五轮，由机主实跑暴露）

- 目标与基线：G1 要拿 11 份只读日志（BlockIo 句柄全集、驱动清单、devtree、memmap 等）。
- 方法与条件：UEFI Shell 2.2-26H2 自动执行 U 盘根目录 `startup.nsh`。
- 观测：`No matching 'then' for 'if' statement found. Line: 3` → `Script Error Status: Aborted (line number 3)`。我在第 3 行写了 `if exist \g1\ else`——UEFI Shell 的 `if` 需要 `then` 收尾（`if <cond> then`），我按别的 shell 的习惯漏掉了；且脚本从第 3 行中止，前面没有任何输出重定向，`version/alias/devices/...` 一份都没落盘。
- 结论边界：纯脚本 bug，与固件无关，不构成 G1 的负结果。反讽的是 Shell 启动自带的映射 banner 恰好把 G1 主问题的答案打在屏幕上（NVMe 的 BlockIo 存在，见 `evidence/g1/00_screen_transcription_2026-12-25.txt`），所以 G1 没有被打回，只是"补全量日志"。教训与 PowerShell here-string 同型：**外部脚本语言的语法要按该语言的规范写死再交付，不能靠通用 shell 直觉**。
- 重测条件：已改为无条件 `mkdir \g1`（重复目录报错不致命、脚本继续），并新增 `map`（不带 -r）日志。重跑一次即可补齐 11 份。
- 2026-12-25 补充（同日二跑，同类错误又暴露两处）：v2 修了 `if/then` 后仍中止——(a) `version` 是 EFI Shell 1.x 命令，Shell 2.x 应为 `ver`，"是 shell 命令"想当然没有对 2.x 内建清单核实；(b) `mkdir g1` 失败（默认当前卷未必是 U 盘所在 fs，可能落在别的映射卷上）后，重定向到不存在的目录直接让脚本以 `Invalid Parameter` 中止——Shell 的失败重定向是**致命**的，不是警告。v3 改为：按 `FS0:..FS3:` 上是否存在 `startup.nsh` 显式选盘、用 `ver`、目录确认存在后我才写文件，否则打印诊断并原地停止（不向任何卷写入）。教训合并：**给外部 shell 写脚本，命令名与失败语义都要查该 shell 的规范**。另：两轮 banner 证明 BLKx 别名编号跨启动不稳定（HD4 两轮 BLK7→BLK6），loader 合同已改为按设备路径与 GPT 分区 GUID 匹配。
- 2026-12-25 再补充（三跑又暴露三处方言问题，脚本这次**未中止**跑到底）：(1) `set G1FS = FS0:` 报 `too many arguments`——edk2 `Set.c` 对 raw 参数≥3 直接拒绝，`=` 两边不能有空格（正确：`set NAME=VALUE`）；(2) 裸 `%G1FS%` 行没能执行切盘——变量未设值时，行首 `%VAR%` 不展开而按字面报"not recognized"（echo 参数里的同名变量却展开为空——同一脚本内两种行为，方言坑）；(3) `echo ... - ...` 里**独立的 `-` token 被 echo 当旗标**（`Unknown flag '-'`）。另有两条语义收获：`mkdir` 类错误**非致命**（脚本继续），与"失败重定向致命"形成对照；`set: too many arguments` 恰好只出现两次（初始化+一次命中），反证四个候选卷里恰有一个含 `startup.nsh`——选盘思路对、语法错。v4 因此**彻底不用变量**：对 FS0..FS3 逐个 `if exist FSx:\startup.nsh then mkdir FSx:\g1 + 全部重定向走绝对路径`，`startup.nsh` 只存在于启动 U 盘——用它作写入门禁，物理上排除向内部盘写目录/文件。
- 2026-12-25 终注：v4 模式（无变量、逐卷绝对路径、`startup.nsh` 存在性作写入门禁）**一次通过**——三轮六个方言 bug 到此清零，该模式可作为本项目 UEFI Shell 探针的标准写法。
- 2026-12-26 再补充（S2b E2 中转脚本 v5 又栽回同一类坑，由机主实跑暴露）：我把已验证的 v4 模式**压缩成单行** `if exist X then CMD`——本 shell 的 `if` 只认多行块（`if <cond> then` 换行写语句、以 `endif` 收尾），单行写法报 `No matching 'endif' for 'if' … Line: 3` → 脚本在第 3 行中止，应用根本没执行。同时 `@echo off` 被当字面参数、屏幕上多打一行 `off`——正确旗标是 `@echo -off`（v4 本来就这么写）。两处都在 v6 修掉：多行 `if` 块 + `@echo -off`，其余结构不变。**教训升级：复用已实机验证的脚本时必须整模式照搬（含换行与旗标写法），不得"等效压缩"**。

## 17. 主机侧 QEMU 干跑被 Homebrew formula API 故障阻断（2026-12-26 第二十四轮）

- 目标与基线：在实机 R1-A/R1-B 之前，用 qemu-system-aarch64 + AAVF（edk2-aarch64-code.fd）+ 模拟 NVMe 假盘对 `S2bStage.efi` 做主机侧运行时干跑（已为此给 `identify.c` 加 `S2B_TEST_ANY_NVME` 编译宏并产出测试模块 `S2bStageTest.efi`，假盘脚本已在计划内）。
- 方法与条件：`brew install qemu mtools`（本机 macOS x86_64，Homebrew 6.0.22；先跑过 `brew update`）。
- 观测：`Error: mtools: mtools: undefined method 'manifest_sha256' for an instance of BottleSpecification`（qemu 同型）；`which qemu-system-aarch64 mformat` 均不存在。brew 自身 API 与该 formula 元数据不兼容，安装没有走到下载步骤。
- 结论边界：纯本机工具链故障，与 S2b 代码和固件无关；**本轮起不做主机侧运行时干跑**，实机 R1 即是第一次运行时验证（G1 先例：真机一轮的信息量最大）。代码侧缓解已做：全部逻辑层有主机单测（rbdesc/rbwin/adt/gpt/dbr/identify）、生产与测试两版 edk2 编译均通过、`identify` 宏两向语法检查全绿。
- 重测条件：brew 修复（升级到修复该 API 的版本或 `brew update-report` 提示的迁移）后可补干跑；或改用另一台有 qemu 的机器。若不修，直接进入实机轮不影响推进。

## 18. v5 panic 屏首轮转写虚构了 APFS 行（2026-12-28 第六十轮，主机字符串成员检查抓获）

- 目标：转写 v5 [plain] 末屏（evidence/raw/R2_V5_PLAIN_PANIC_2026-12-28.jpeg `0e95e2ea…`）作为根因③判定数据。
- 方法：第一遍小字号整屏转写 → 对每条拟引用行在**已启动镜像**（kernel.plain.macho 86af8ff0…，142,655,488 B）做 `grep -abo` 字符串成员检查；未命中者放大 4 倍重读（sips crop 全分辨率带）。
- 观测：首轮把 nonce 告警行转写成 `[apfs]:disk0p2: magic/signature(): Failed to read nonce slot data: 2`——而镜像里 `[apfs]`、`disk0p`、`magic/signature` **均不存在**；真行为 `AppleImage4: magazine[clr|cptrx1|pdmg]: failed to read nonce slot data: 2`（模板 5167547）。同轮还错读 `B4→04`（stage 标签）、`0.097→16.609`（时间戳）、`100→108`（slot count）、`BNW→BANK`。全部在入档前被主机比对拦截。
- 结论边界：这不是设备事实而是**转写负结果**；经验性熟悉词（APFS/disk0p2 是这条链路的"合理嫌疑人"）会主动污染小字 OCR，比 0↔8 类形近错更危险，因为它生成的行"看起来能自证因果"。
- 重测：规则本身已固化（照片行级转写必过镜像成员检查+放大重读）；若未来屏幕文本来自**不在本镜像内**的组件（stage1/DarwinBoot 日志），成员检查要对该组件二进制做，不能只查 kernel。

## 19. 合并镜像里 kext 自带 LC_SYMTAB 不可用，取不到原类符号地址（2026-12-28 第六十四轮，主机存储语义闭环）

- 目标：为"NativeRamBlock 绑定到 prelinked IOStorageFamily 的原类"（kit 规范 RamBlock bindings）尝试直接从已启动 bundle（kernel.macho ada63a90）的符号表提取 `IOBlockStorageDevice` 全部方法地址。
- 方法：解析 IOStorageFamily 自身 Mach-O 头（file 0xb30120）的 LC_SYMTAB（nsym=1477, strsz≈17.5 MB），对 symoff/stroff 三种基（命令相对/文件绝对/头相对）逐一解析 nlist；再按 needle（strtab 中确有其串的 mangled 名）反查引用；外层镜像同时扫 LC_SYMTAB。
- 观测：三种基下 n_type 全是 ASCII 垃圾字节；1477 条里 `IOBlockStorageDevice` 命中 0；strtab 内 needle 存在（0x7dbc015，外层 __LINKEDIT）但整个 symtab 区间无引用它的有效 nlist；外层镜像根本没有 LC_SYMTAB（97 个 load command 里无 cmd 0x2）。
- 边界：这只判定 **bundle 内** 的 per-kext symtab 不可作为地址来源（kit 生产 kernelcache 剥离 + 我们 binder 的 __LINKEDIT 重排），不判定 26C5035r 原始 kernelcache 本身（那是 out/ipsw/26C5035r/kernelcache.decompressed，未测）。
- 重测：地址改由两条确定性路线取：(a) kit 审计链（audit-storage-interface.py，需对本 OS 重生成 candidate+plan，含 gdb-stop 快照，R3 形状）；(b) 板侧结构扫描（kext __DATA_CONST 里 16B 头+190 个区间内指针的 vtable 形状 + refer/ 编译件代码身份匹配少量直接调用点）。重测即按 (b) 落地时校验 v9 屏上级联行消失。

## 20. feed 公共存储头被当作 27.3 二进制类 ABI 直接使用：TARGET_OS_OSX 门控虚拟缺席（2026-12-29 第六十七轮，v10 实机 panic + 主机逐槽审计）

- 目标：核验"`out/feeds/IOStorageFamily-a4f5240a`（Big Sur 时代公共头，钉 7edb88fb）编出的 NativeRamBlock 与 prelinked IOStorageFamily 二进制类 ABI 一致"这一隐含假设。
- 方法：v10 实机 [seed] 双 panic（pc=IOBlockStorageDriver::handleStart+0x180，x8=签名后的 NativeRamBlock::setWriteCacheState）→ capstone 反汇编 handleStart 调用点（slot vptr+0x6b0/vptr+0x8f8，x1=this+0x118）→ 用钉死 kc 的 fileset symtab+chained fixups 逐槽导出二进制 `__ZTV20IOBlockStorageDevice`（326 槽）与我们镜像里 `__ZTV14NativeRamBlock` 对照 → 回读 feed 头门控。
- 观测：feed 头 `IOBlockStorageDevice.h` 用 `#if TARGET_OS_OSX` 门控 4 个虚拟（行 230/293/324/412：doLockUnlockMedia、reportLockability、reportPollRequirements、doDiscard）；内核配方以 `--target=arm64e-apple-ios27.0.0`（iOS triple，TARGET_OS_OSX=0）编译我们的 TU → 我们类里 4 槽缺席，自 0x8a8 起逐段漂移 −1/−2/−3/−4；二进制（macOS 构建）四槽具名存在。handleStart 在 vptr+0x8f8 要 `reportRemovability`，取到我们漂移到该槽的 `setWriteCacheState` 签名指针 → arm64e BPI PAC 异常。除门控外，feed 未门控方法与二进制逐槽吻合（Big Sur 公共头+强制开闸即可描述该二进制；feed 无 IOStorageDevice 中间类也与二进制一致）。
- 边界：只判定 storage 头**门控**不可默认关闭；同名符号地址推导路线（第 19 条的重测路线）不受影响。`IOBlockStorageDriver.h`（12 处）/`IOStorage.h`（14 处）同族门控未处理——当前无这两个类的子类，属潜伏面。AES 绑定器把 IOAESAccelerator 引脚 `.set` 进 NativeAES vtable 槽=同族（根因⑤）隐患，仍未动（一次一个变量）。
- 重测：永久主机闸门 `scripts/check-nrb-vtable.py`（对钉死 kc 逐槽比对 50 槽，v11 内核 8b4f26ef… PASS）；任何换 feed/换 triple/换 OS 后要重跑。修复与实机判定点见 ADDENDUM 11。
