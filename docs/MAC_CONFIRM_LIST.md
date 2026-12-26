# Mac 端待确认清单（Acer Swift Go Pro AI SFA14-11）

来源：目标机 Windows 侧单轮观测，采集于 2026-12-23。以下条目除标注"已核实"外，当前证据等级为**源码审查**或**单轮实机（Windows 侧观测）**，均不构成 XNU 实机通过。确认后请回填 `docs/HARDWARE_FACTS.md` 对应功能块与 `evidence/`。

基线引用：`ccmd16/UniXNU-yoga-slim7x` main HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5`（2026-12-18），仅作结构对照，不作为本板事实来源。

---

## P0 硬门槛（这 4 项先确认，其余等它）

| # | 待确认 | 当前状态 | 确认方式 | 回填位置 |
| --- | --- | --- | --- | --- |
| M1 | 内部 NVMe 作为根卷能否挂载与写入 | 盘型号与 4 分区布局已核实（`evidence/partitions.csv`），内容未知 | Stage 1 实机 | `docs/HARDWARE_FACTS.md` 第 2 块 |
| M2 | 显示能否点亮、亮度能否控制 | 面板厂商与型号已核实（`BOE0A92`，物理 30x19 cm）；2560x1600 @ 120 Hz 与背光路径未验证 | `GopFramebuffer` 首帧 + `CTL_FLUSH` 帧率；DSE/ADM 背光路径 | 第 3 块 |
| M3 | 键盘与触控板的实际 I2C 总线号与 7 位地址、`hid-descr-addr` | Windows 给不出父总线（`Parent` 为空，`pnputil /enum-devicetree` 无输出）；"都在 `i2c-1`"与基线 `i2c0` 冲突，仍是源码审查级 | `i2cdetect -l` / `i2cdetect -y <bus>` 或 XNU 侧 I2C 枚举 | 第 4 块、`board/i2c-map.md` |
| M4 | 网络能否工作；实际加载的是 hmt 还是 hsp WLAN 固件 | Wi-Fi 7 FastConnect 7800（WCN7850）与双蓝牙（UART 传输）已核实；两个 WLAN 固件包并存 | `lspci -nn` + `dmesg \| grep -i wifi`；XNU 侧 PCIe 中断与电源域 | 第 5 块 |

## P1 源码审查即可完成（不需要实机）

| # | 待确认 | 当前状态（2026-12-24 更新） | 确认方式 | 回填位置 |
| --- | --- | --- | --- | --- |
| M5 | 基线 `dts/yoga_slim7x.dts` 与本板的逐节点差异（`i2c0 keyboard@5`、`touchpad@2c`、`hid-descr-addr 0x20`） | **部分收口，前提被推翻**：基线 HEAD 的 DTS 全文只有 `cpus`/`psci`/`memory`/`soc`+`intc`，无 I2C 或 HID 节点；`keyboard@5` 无来源支撑，作废。`touchpad@2c` 与 `hid-descr-addr 0x20` 的出处是 mainline T14s/Acer 文件。差异表已按 `[W]/[S]/[B]` 三级重写 | 已完成源码审查；本板列仍需实机枚举填入 | `board/i2c-map.md`、`dts/acer_sfa14_11.dts`、`docs/NEGATIVE_RESULTS.md` 第 9 条 |
| M6 | "mainline acer DTS 判为复制 T14s"的出处 | **已收口**：文件存在，commit `7bde0047368525887368ddf112ab590d2da6ea45`（2026-12-04），31902 字节、1566 行，单提交历史；与 `x1e78100-lenovo-thinkpad-t14s.dtsi` 逐行比对重合 1405 行（89.7%）。"复制"判定成立，"不存在"判定作废（上一轮抓到的是 429 错误页） | 已完成；文件仍只作为参考来源，不作为本板事实 | `docs/NEGATIVE_RESULTS.md` 第 3、7、8 条、第 9 块 |
| M7 | `board.toml` 待填字段 | **部分收口**：`gpu-base`/`gpu-size`/`gmu-base`/`smmu-base`/`gpucc-base` 与 `gpu-spi = 300`、三个 `sid`（0/1/5）与 mainline `hamoa.dtsi` 一致（源码审查级）；`hfi-spi`、`gmu-spi` 无外部可对照值；`soc_source` 的含义与 kit/catalog 选择、`kern.maxvnodes`、时间基准（19.2 MHz 与 24 MHz 冲突）仍待定 | 对照 `NativeMetal` 文档与实机枚举逐项确认 | `board.toml`、第 1 块 |
| M8 | `defconfig` 与 `porting.toml` 的 `[[area]]` 划分 | **已填充**：defconfig 逐条照基线符号、板级值标 TBD（数据卷 UUID、归档名）；`porting.toml` 建 8 个 area（configuration、firmware、storage、display、input、network、gpu、power），状态除 configuration 外均为 `blocked-needs-device`，无 device 级证据 | 在固定版本的 UniXNU 上跑 `./unixnu defconfig` 与 `porting-record.py check` 才算构建单测 | `board/`、`porting.toml`、`feeds.toml` |

## P2 需要可启动环境（本机无 Linux，且 `wsl` 被命令安全策略拒绝）

| # | 待确认 | 当前状态 | 确认方式 | 回填位置 |
| --- | --- | --- | --- | --- |
| M9 | GPIO 复位脚 / INT 脚 / GPIO 控制器号 / 中断号 | **部分（源码审查级参考值，非本板实测）**：mainline acer 文件给触控板 INT gpio3、键盘 INT gpio67、codec 复位 gpio191、WLAN enable gpio117、BT enable gpio116、Wi-Fi 模组复位 gpio146 与唤醒 gpio148、NVMe 复位 gpio152 与唤醒 gpio154、lid switch gpio92、`nvme_reg_en` gpio18；控制器为 QUPV3 Wrap0 SE0（`i2c@b80000`，GIC_SPI 373）。该文件 89.7% 行与 T14s DTSI 相同，参考值不等同于本板 | `cat /sys/kernel/debug/gpio`、`/proc/interrupts` | 第 4 块逐节点待核 |
| M10 | 音频控制总线是 Slimbus 还是 SoundWire；LPASS pinctrl clock 是否仍失败 | Windows 侧只见 `Qualcomm(R) Slimbus Device`（`ADSP\VEN_QCOM&DEV_0C0F`），未见 SoundWire 节点；与既有"SoundWire 被 LPASS clock 阻塞"记录并存，关系未确认 | `ls /sys/bus/slimbus/devices/`、SoundWire 总线目录、`dmesg \| grep -iE 'soundwire\|slimbus\|lpass\|pinctrl'` | 第 6 块、`docs/NEGATIVE_RESULTS.md` 第 4 条 |
| M11 | SFA14-11 能否注册 core sleep | 基线 `sleep-disabled = 1`（源码审查）；本板未知 | core sleep 注册观测 | 第 7 块 |
| M12 | GPU 加速（`NativeMetal` PM4 路径）能否点亮，是否需回退 GOP | 软目标；GPU 型号已核实（`Adreno X1-85`），基址与 SMMU 行为未验证 | `ls /sys/class/devfreq/`、`dmesg \| grep -iE 'adreno\|gmu\|smmu'`；XNU 侧 PM4 | 第 1 块、第 3 块 |

## 不占用 Mac 的项（在目标机以管理员重跑即可）

`Secure Boot` 状态、ESP 分区内容、EDID 原始字节、ACPI/DSDT 表——2026-12-23 本轮在本机被拒（需管理员）。**ACPI/DSDT 已于 2026-12-25 经 Windows 管理员侧（W1，kernel32 直取）收口**，见 `docs/ACPI_TABLES.md`；剩 `Secure Boot`/ESP/EDID 仍待管理员重跑（A1/A2/A3）。命令与所需权限在 `docs/TODO_EVIDENCE.md` A 组，Mac 端不必处理。

---

## 已确认可沿用的输入（勿重做）

- 18 个固件 blob 的文件名、来源包、字节数、SHA256 与可复现提取命令：`docs/FIRMWARE_MANIFEST.md`（`nvme0n1p4` 已降级为备用来源，见负结果第 1 条）
- 分区布局与容量：`evidence/partitions.csv`
- 设备枚举（SoC、GPU、内存、Wi-Fi/蓝牙、音频、NPU、BIOS 1.00 / `QCOM - 8380` / 2024-06-07）：`evidence/devices.csv`
- I2C-HID 两个 ACPI 节点与注册表参数（`CommandRegister = 34` 等）：`evidence/i2c_hid.csv`、`board/i2c-map.md`

## 本轮已收口（2026-12-24，Mac 端源码审查）

- M6 收口：出处为 commit `7bde0047368525887368ddf112ab590d2da6ea45`（2026-12-04，单提交），文件 31902 字节、1566 行；与 T14s DTSI 重合 1405 行（89.7%）。"复制 T14s"成立，"mainline 不存在"作废。
- M5 前提被推翻：基线 DTS 无 I2C/HID 节点，`keyboard@5` 无来源。差异表已重写为 `[W]/[S]/[B]` 三级。
- M7 部分收口：GPU 与 SMMU 基址、尺寸、SPI 300、三个 sid 与 mainline `hamoa.dtsi` 一致；`hfi-spi`/`gmu-spi` 无对照值。
- M8 完成（填充级）：defconfig、board.toml、porting.toml、feeds.toml 已按基线字段语义写入，板级专属值标 TBD。
- M9 拿到源码审查级参考值（GPIO 与 QUP SE 实例），仍需实机覆盖。
- F 组结果：F1（时间基准，两条路径不同，本板按 19.2 MHz）、F2（12 核 3 簇，补丁已确认）、F3（4 KiB 页表模式适用，但 X1-85 芯片常量需重推导）与 F5（catalog 选择）部分收口；F4 已于 2026-12-25 由 DSDT 收口（`_UID`＝SE+1＝mainline 标签+1；仅 GpioInt 引脚编码待实机）。F5 带一条阻塞：**目录无 PCIe NVMe 实现**，`ShengUfs` 对应基线的 UFS，本板是 M.2 NVMe，存储硬门槛没有现成驱动路径。
- 仍开放：Windows `_UID` 枚举无 0 号总线与 `&i2c0` 不吻合；`hfi-spi`/`gmu-spi` 无对照值；kit 与本板归档命名未定；`AdrenoMetal` 已按废弃名改为 `NativeMetal`。

## 本轮已收口（2026-12-24 第三轮，存储与 PCIe）

- 存储硬门槛拆成 S2a/S2b/S2c 三级，验收信号与失败判据写在 `docs/NVME_PCIE_PLAN.md`。
- 基线 PCIe 实况核实：main 与全部 35 个 ref 都没有 NVMe 块设备实现；分支 `feat/yoga83ed-tlmm-dpu-smmu`（`30d22317dbf32214f923440cdd8494c687544c38`，2026-12-24 12:58）有 `pcie4` 的 PCIe 接管实现与 device 级 MSI 投递证据（run #151 "mask 31, MSI 98"）。"Yoga 已适配 NVMe"不成立，见负结果第 14 条。
- DMA/SMMU 结论更正：mainline DT 的"无 `iommus` + `dma-coherent`"不能推断本板不需要 SMMU；基线 IORT 研究给出 Wi-Fi SID `0x40100`、storage SID `0x60100` 挂在同一个 SMMUv3。见负结果第 13 条与 `porting.toml` 的 `pcie` 区域。
- 中断路线收口：门槛阶段不经 ITS，改按 DWC iMSI（DBI `0x820`/`0x824`/`0x828`/`0x82c`/`0x830`）+ 控制器 doorbell SPI；`pcie6a` 的 doorbell 候选 SPI 773/774/837–842、global 672。
- 上电策略收口：默认接管（"Firmware owns reset, rails and clocks"），完整上电顺序只作为降级路径。
- 新增采集项 G1–G9（`docs/TODO_EVIDENCE.md` G 组）。其中 **G7**（Windows 只读取 NVMe 的 `DeviceID` 与 ACPI 根端口路径）与 **G8**（读本板 ACPI IORT 的 SMMUv3 与存储 stream ID）不需要实机、不需要新权限，是下一轮最该先做的两件事。
- 抓取完整性门禁已补：本轮把 `https://unixnu.com/porting/drivers`、`/drivers/sheng-ufs`、`/reference/components` 三个页面按完整抓取入档（HTTP 200、字节数、SHA-256 记在 `evidence/provenance.csv`），并在官方能力表里核实"存储与根"行本身写的是 **UFS and block/root integration**。

## 回填与门禁

- 证据分五级（设计推断 / 源码审查 / 构建单测 / 单轮实机 / A-B 交错或完整回归）；构建通过不得写成实机通过。
- 负结果必须入档，含适用基线、方法与条件、结论边界、重测条件。
- 外部引用必须核对 HTTP 状态、字节数与 SHA-256；限流错误页或重定向不能当作文件内容（见 `docs/NEGATIVE_RESULTS.md` 第 8 条）。快照在 `evidence/upstream/` 与 `evidence/baseline/`，清单在 `evidence/provenance.csv`。
- 中文与 `en/` 镜像同步；引用一律用 `组织/仓库` + 完整 SHA + 仓库相对路径；不写个人用户名、本机绝对路径、序列号、凭据。
- 未经自行测试通过的代码 PR 保持 Draft；代码 PR 与 LLM-Docs PR 互链。
