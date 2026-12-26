# I2C 与 HID 映射（Windows 侧观测 + Mac 端源码对照）

采集时间 2026-12-23（Windows 侧），2026-12-24（Mac 端源码复核）。父总线未确定，见 `docs/NEGATIVE_RESULTS.md` 第 2 条。

## ACPI I2C 总线节点

| 实例 | _UID |
| --- | --- |
| `ACPI\QCOM0C10\1` | 1 |
| `ACPI\QCOM0C10\2` | 2 |
| `ACPI\QCOM0C10\4` | 4 |
| `ACPI\QCOM0C10\5` | 5 |
| `ACPI\QCOM0C10\6` | 6 |
| `ACPI\QCOM0C10\8` | 8 |
| `ACPI\QCOM0C10\9` | 9 |

_UID 3 与 7 未作为总线设备出现。注意：枚举中没有 _UID 0 的总线设备，而 mainline 把两个 HID 设备放在 `&i2c0`。二者不吻合，`_UID` 与 QUP SE 实例号的对应关系未确认，不能据此推定总线号。

## HID 设备节点

| 实例 | _UID | 角色 | 判定依据 |
| --- | --- | --- | --- |
| `ACPI\QTEC0001\3` | 3 | 键盘 | COL01 为 HID Keyboard Device |
| `ACPI\QTEC0002\3` | 3 | 触控板 | COL01 HID 鼠标，COL02 触摸板 |

注册表 `Device Parameters`（两个节点相同）：

| 键 | 值 |
| --- | --- |
| `CommandRegister` | 34 |
| `DeviceResetNotificationEnabled` | 1 |
| `EnhancedPowerManagementEnabled` | 1 |
| `FirmwareIdentified` | 1 |
| `LegacyTouchScaling` | 0 |

## 逐节点对照（M5 修订）

证据等级：`[W]` 单轮实机（Windows 侧观测）；`[S]` 源码审查；`[B]` 基线沿用（结构对照，不作为本板事实）。

| 项 | 基线（HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5`） | mainline acer 文件（commit `7bde0047368525887368ddf112ab590d2da6ea45`） | 本板实机 | 状态 |
| --- | --- | --- | --- | --- |
| 基线 DTS 是否含 I2C/HID 节点 | 无（只有 `cpus`、`psci`、`memory`、`soc` + `intc`） | — | — | `[B]` 已核实；M5 的"基线值"栏作废，见负结果第 9 条 |
| 总线 | `i2c0`（记录出处是历史项目，不在基线 DTS） | `&i2c0`（QUPV3 Wrap0 SE0，`i2c@b80000`） | 未知 | `[S]`，与历史"i2c-1"冲突，未实机 |
| 键盘节点 | 记录称 `keyboard@5` | `keyboard@3a` | 未知 | `keyboard@5` 无来源支撑，作废 |
| 触控板节点 | 记录称 `touchpad@2c` | `touchpad@2c`（`reg = <0x2c>`） | 未知 | `[S]` 参考值，未实机 |
| `hid-descr-addr`（触控板） | 记录称 `0x20` | `0x20` | 未知 | `[S]` 参考值，未实机 |
| `hid-descr-addr`（键盘） | 无记录 | `0x01` | 未知 | `[S]` 参考值，未实机 |
| 中断脚 | 无记录 | 触控板 `&tlmm 3`，键盘 `&tlmm 67`（pinctrl `tpad_default` = gpio3、`kybd_default` = gpio67） | 未知 | `[S]` 参考值，未实机 |
| 供电 | 无记录 | `vdd-supply = <&vreg_misc_3p3>`；触控板 `vddl-supply = <&vreg_l12b_1p2>` | 未知 | `[S]` 参考值，未实机 |
| 时钟频率 | 无记录 | `clock-frequency = <400000>` | 未知 | `[S]` 参考值，未实机 |
| 控制器时钟与电源域 | 无记录 | `GCC_QUPV3_WRAP0_S0_CLK`，`RPMHPD_CX` | 未知 | `[S]` 参考值，未实机 |
| 厂商设备 ID | 基线不适用 | 文件内无（型号注释被删去） | 未知 | `[W]` 历史记录 `048D:8987`、`36B6:C001`，未验证 |

参考值的来历：T14s DTSI 在同一段列出多个候选型号（`ELAN06E2/E3`、`SYNA8022/8024`、`ELAN06F1/SYNA06F2`），acer 文件保留 `@2c` 与 `@3a` 并删去型号注释。所以这些地址是作者的取值，不是本板测量。

## 收口条件

~~实机（或可启动 Linux）枚举 `i2c` 总线与设备地址~~——Linux 路线已作废（负结果第 5 条），总线与地址改由 DSDT 直取收口（见下一节，2026-12-25）。剩余：XNU 侧行为级确认（枚举、描述符地址、中断计数）与 `GpioInt` 引脚编码，在第一轮实机回填 `docs/HARDWARE_FACTS.md` 第 4 块与 `board/dts/acer_sfa14_11.dts`。

## DSDT 收口（2026-12-25，固件表解析）

DSDT 经 W1 补充路线直取成功（`evidence/acpi/DSDT.bin`，226,864 B，OEM `QCOMM/SDM8380`，Creator `MSFT`；反编译产物 `evidence/dsdt/dsdt.dsl`，iasl 20261217）。上面的"`_UID` 与 QUP SE 对应关系未确认"由此收口。

**控制器全集与映射**。DSDT 的 7 个 I2C 控制器（`_HID QCOM0C10`）每个都带 `_STR`，直接标明 QUP 层级位置；mainline `x1e80100.dtsi`（tag `v6.17`＝`6063257da111c7639d020c5f15bfb37fb839d8b6`，快照 `evidence/upstream/x1e80100-v6.17.dtsi`）的标签按全局 SE 编号：

| DSDT 节点 | _UID | _STR | MMIO | GSIV | mainline（SPI＝GSIV−32） |
| --- | --- | --- | --- | --- | --- |
| `I2C1` | 1 | `QUP_0_SE_0` | `0xb80000` | `0x195` | `i2c0`（SPI 373） |
| `I2C2` | 2 | `QUP_0_SE_1` | `0xb84000` | `0x267` | `i2c1`（SPI 583） |
| —（未下发） | — | SE2 | `0xb88000` | `0x268` | `i2c2`（SPI 584） |
| `I2C4` | 4 | `QUP_0_SE_3` | `0xb8c000` | `0x269` | `i2c3`（SPI 585） |
| `I2C5` | 5 | `QUP_0_SE_4` | `0xb90000` | `0x26a` | `i2c4`（SPI 586） |
| `I2C6` | 6 | `QUP_0_SE_5` | `0xb94000` | `0x26b` | `i2c5`（SPI 587） |
| —（未下发） | — | SE6 | `0xb98000` | `0x1ed` | `i2c6`（SPI 461） |
| `I2C8` | 8 | `QUP_0_SE_7` | `0xb9c000` | `0x1ee` | `i2c7`（SPI 462） |
| `I2C9` | 9 | `QUP_1_SE_0` | `0xa80000` | `0x340` | `i2c8`（SPI 800） |

规律（7 个节点 MMIO 与 GSIV 全部对位，缺的 UID 3/7 恰是未下发的 SE2/SE6）：**Windows `_UID` ＝ 全局 SE 索引 + 1 ＝ mainline `i2c` 标签 + 1**。"没有 0 号总线"不是矛盾，是编号起点差异。

**HID 设备（DSDT 侧）**：

- `TCPD`：`_HID QTEC0002`、**`_CID PNP0C50`（HID-over-I2C 协议设备）**、`_UID 3`；挂在 `\_SB.I2C1`（＝mainline `i2c0`）地址 **0x2C**，总线速率 400 kHz（`0x61A80`，与 acer DTS 的 `clock-frequency = <400000>` 一致）；`GpioInt (Edge, ActiveLow, ExclusiveAndWake, PullUp)` 指向 `\_SB.GIO0`，引脚列表 **`0x0380`**。
- `ECKB`：`_HID QTEC0001`、`_CID PNP0C50`、`_UID 3`；同在 **I2C1** 地址 **0x3A**；`GpioInt` 引脚 **`0x0180`**。
- 同总线其他消费者：`SAR1`/`SAR2`（QCOM0CA5/6）在 I2C6 上 0x28/0x2C；`UCS0`（QCOM0CA4）在 I2C2/4/8 上均 0x08；`NSPM`（QCOM0D0A）在 I2C6 上 0x76；PMIC 侧走 `ABD`（QCOM0427）与 `IC12` 虚拟总线（PRTC 0x2/0x5、PMGK 0x3/0x4/0x6、PEP0 0x1、PML0 0x8/0x9/0xC/0xD）。
- GPIO 控制器：`GIO0`（`QCOM0C0C`，MMIO `0xf100000`，即 TLMM）、`QGP0/1/2`（`QCOM0C88`，`0xb04000`/`0xa04000`/`0x804000`）。

**仍未收口的子项**：`GpioInt` 引脚编码（`0x0380`/`0x0180` 与 TLMM 号的换算规则）未定——候选假设是"TLMM 号 <<8 | 修饰"（3→0x300≠0x380），不成立；也可能是 QCOM ACPI GPIO 驱动的组编码。acer DTS 的 `&tlmm 3 / 67` 是社区取值不是本板测量，不能直接对齐。此子项留给第一轮实机（XNU 侧枚举 HID 设备 + 中断计数）收口。

证据等级：**[F] 固件表解析**（本板固件真实下发）＋ mainline 源码对位。`_UID` 映射、总线归属、I2C 地址、400 kHz、PNP0C50 均升到该级；GPIO 编码与 DTS 中断脚归属仍未决。
