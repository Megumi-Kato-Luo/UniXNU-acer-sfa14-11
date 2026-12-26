# G1 运行手册：用 UEFI Shell 对位内部 NVMe 的 `EFI_BLOCK_IO`

目标：判定**原厂 UEFI 是否为内部 NVMe 发布了 `EFI_BLOCK_IO`**（§4 G1，S2b/loader 路线的前置），并把句柄、驱动与 PCI 路径对位到 G7 的 `2646:501b`（segment 6 根复合体、dev0 fn0）。全程只读，不向 NVMe 写任何字节。

物料（已备好在本工作区）：

| 文件 | 用途 | 校验 |
| --- | --- | --- |
| `tools/g1_uefi/shellaa64.efi` | ARM64 UEFI Shell（pbatard/UEFI-Shell 26H2，edk2-stable202608，作者签名 release） | SHA-256 `ce22900f22bce4e31edc26adc7bdb7608ece852d24370a9cf4095e4a2be5aa9e`（与发布值一致，HTTP 200，1,105,920 B，已记 provenance） |
| `tools/g1_uefi/startup.nsh` | 进壳自动执行的只读探针，把日志写到 U 盘 `\g1\` | 本地工具 |

另需一个 **8 GB 以上 U 盘**（会被格式化，里面别留东西）。

## 第 0 步（Windows 侧，顺带收口 A1）

管理员 PowerShell：

```powershell
Confirm-SecureBootUEFI
Get-FileHash -Algorithm SHA256 <把两个文件拷到 Windows 后的路径>
```

把 True/False 和一个哈希报给我。若 Secure Boot 为 True 且后面 U 盘引导被拒，需要到固件设置里**临时**关闭 Secure Boot（可逆；是否这样做由机主决定，动作会记入档案）。

## 第 1 步：做 U 盘（在目标机 Windows 上）

```powershell
diskpart
list disk                 # 认准 U 盘盘号，下面 select disk N 别选错
select disk N
clean
convert mbr
create partition primary size=512
format quick fs=fat32 label=G1
assign
exit
```

然后在资源管理器里：

1. 新建目录 `\EFI\BOOT\`，把 `shellaa64.efi` 拷进去并**改名为 `BOOTAA64.EFI`**。
2. 把 `startup.nsh` 拷到 U 盘**根目录**。

## 第 2 步：进 Shell

重启目标机，进启动菜单（Acer 常见是开机连按 **F12**；进不去就用 设置 → 系统 → 恢复 → 高级启动 → 使用设备 → U 盘）。选择 U 盘（可能显示为 `UEFI: <U盘名>`）。进壳后 `startup.nsh` 会自动运行（约 1 分钟）；如果停住了没跑，手动输入 `startup.nsh` 回车。

看到 `G1 done.` 即成功，关机拔盘。

## 第 3 步：回传

把 U 盘里的 **`\g1\` 整个文件夹**贴到对话里（和上次 ACPI 文件夹一样的方式）。

## 日志怎么读（我来解析，这里先列判据）

| 文件 | 回答什么 |
| --- | --- |
| `02_devices.txt` / `03_drivers.txt` | 固件里有没有 `NvmExpressDxe` 一类的 NVMe 驱动加载 |
| `04_dh_blockio.txt` | `EFI_BLOCK_IO` 句柄全集——S2b loader 可见面的直接答案 |
| `08_map.txt` / `09_devtree.txt` | BlockIo 挂在什么设备路径上（PCI 段/根总线/dev.fn），与 G7 对位 |
| `06_dh_fs.txt` | 固件是否连文件系统都发布了（loader 还能更省事） |
| `10_memmap.txt` | 可暂存用的连续空闲 RAM 概况（S2b 缓冲规划） |
| `00/01` | 壳版本与别名环境（排障用） |

**负结果预案**：若没有 NVMe 驱动/BlockIo 句柄，G1 按负结果格式入档（S2b 的固件 I/O 前提不成立），loader 路线退回"USB 根 + 直接进 S2c"，并把结论同步 `docs/NVME_PCIE_PLAN.md` §4/§7。

## 红线

只做上面这些：不执行 `load`、`store`、任何带写语义的 `dmem`、`format`、`mv` 类命令；不改动固件设置里除 Secure Boot 临时开关外的任何东西；引导顺序不动（拔盘即恢复）。

## 首跑记录与重跑指引（2026-12-25）

- **首跑已把 G1 主问题判定为"是"**：U 盘引导成功，Shell 启动 banner 直接显示固件为内部 NVMe 按 GPT 分区发布了
  `EFI_BLOCK_IO`（`PcieRoot(0x6)/…/NVMe(0x1,…)/HD1|HD3|HD4`，NSID=1；LBA 与分区表字节级吻合）。转写与判据已入
  `evidence/g1/00_screen_transcription_2026-12-25.txt`。
- Secure Boot 实测 **False**（A1 收口）：未签名 Shell 直接引导，**无需改动任何固件设置**。
- 脚本 bug：`if` 缺 `then` 致第 3 行中止、11 份日志未写（负结果第 16 条）。`tools/g1_uefi/startup.nsh` 已修。
- **重跑（只差这一步）**：把 U 盘根目录的 `startup.nsh` 替换为修复版（其余不动），再引导一次，等 `G1 done.`，
  把 `\g1\` 文件夹贴回来。补的是：驱动名与版本、整盘句柄、HD2/隐藏分区、devtree 全量、memmap（暂存缓冲规划）。
- 探针刻意**不含 `smview`**：SMBIOS 含序列号，与既有脱敏规则冲突；不需要就不采。

## 二跑记录与三跑指引（v3）

- 二跑（18:59）：**banner 收获完整**（整盘 BLK2、六项 LBA 全部精确、别名不稳定的教训），但 v2 脚本仍中止——
  `version` 命令在 Shell 2.x 叫 `ver`；且 `mkdir g1` 失败后重定向是致命的（默认当前卷未必是 U 盘 fs）。见负结果 16 补充。
- **三跑指引（v3）**：把 U 盘根目录 `startup.nsh` 再替换为 v3（其余不动），引导。v3 会先按 `FS0:..FS3:` 找到
  `startup.nsh` 所在卷、显式切过去、确认 `g1\` 建出来才开始写；若建目录失败会打印诊断并停止（不向任何卷写入，
  包括内部盘）。若仍失败，把屏幕拍回来即可——banner 已给大部分答案，日志只欠驱动名/HD2 身份/devtree/memmap。

## 三跑记录与四跑指引（v4）

- 三跑（19:20）：脚本这次**没中止**跑完了，但 v3 的三处方言错误（`set` 空格、裸 `%VAR%` 切盘失效、echo 独立 `-`）
  导致仍未写日志（负结果 16 再补充）。banner 读数与二跑逐字一致（BLK2/3/5/6/0），G1 判定不变。
- **一个待核查项**：run2/run3 的 `mkdir g1` 是在"Shell 当前卷"上执行的，哪一卷未定。回 Windows 后看一眼 U 盘根目录：
  若有 `g1` 文件夹（可能是二跑建的，里面或有半截文件）→ 删掉即可；若没有，**先别自己去查内部盘**，把情况告诉我，
  我给出只读的核查步骤。这也是 v4 用 `startup.nsh` 存在性作写入门禁的原因——从此不会在任何别的卷上建目录/写文件。
- **四跑指引（v4）**：把 U 盘根目录 `startup.nsh` 换成 v4（其余不动），引导。v4 无变量、逐卷绝对路径；
  成功时会打印 `G1 wrote logs to FSx:\g1`（顺带告诉我们 U 盘的 FS 字母）→ 关机、把 `\g1\` 文件夹贴回来。
  若没有那行，在 `Shell>` 敲 `map` 回车，把屏幕拍回来。
