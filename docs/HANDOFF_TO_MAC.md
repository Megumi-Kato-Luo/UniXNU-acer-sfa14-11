# Mac 端交接说明

本工作区不含可构建代码。Mac 端拿到的是数据、结构占位与待采清单。

## 开工前检索

按 `UniXNU/LLM-Docs` CONTRIBUTING 第 1 节，先检索以下入口再动手：

- `native-metal/README.md`、`native-metal/TODO_TRACKER.md`、`native-metal/MACOS_METAL_BUNDLE_CONTRACT.md`
- `native-metal/HYBRID_PAGE_TABLE_AND_SMMU`（16 KiB CPU 页表 + Adreno 4 KiB SMMU）与 DPU 9.0 文档
- `m2v/GPU_BOOT_ARGS_REFERENCE.md`（启动参数与进程环境变量查阅入口）
- 基线 `ccmd16/UniXNU-yoga-slim7x` 的 `porting.toml` 与 `dts/yoga_slim7x.dts`

命中相似记录时，先核对提交 SHA、设备型号、系统版本与测试条件，再决定是否需要重测。

## 门禁

- 未经自行测试通过的代码 PR 一律保持 Draft，不转 Ready for Review。
- 代码 PR 与 LLM-Docs PR 互链，LLM-Docs 侧列出全部关联 PR。
- 状态与验证分开记录：进度状态与构建、单测、实机三项分别标注。本工作区的所有条目目前只有源码审查与"单轮实机（Windows 侧观测）"两级。
- 负结果入档。本工作区已有 15 条（含 2026-12-24 的更正与新增），见 `docs/NEGATIVE_RESULTS.md`。
- 中文与 `en/` 镜像同步维护；提交标题用 `Docs: Capitalized complete sentence`。
- 脱敏：不写个人用户名、本机绝对路径、序列号、凭据。引用仓库用 `组织/仓库`，提交保留完整 SHA。
- 外部引用以完整抓取为前提：核对 HTTP 状态、字节数与 SHA-256，把快照留在 `evidence/upstream/` 并登记 `provenance.csv`。限流错误页或重定向不能当作文件内容。

## 结构对照基线

来自 `ccmd16/UniXNU-yoga-slim7x`（HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5`）：

- 仓库布局：`board.toml`、`configs/`、`dts/`、`patches/`、`package/`、`scripts/`、`tests/`、`tools/`、`.github/workflows/`、`porting.toml`、`feeds.toml`、`local.toml.example`、`proprietary-files.txt`、`AGENTS.md`
- `porting.toml` 的 `[[area]]` 字段：`id`、`status`、`components`、`paths`、`inputs`、`configuration`、`procedure`、`findings`、`completion`、`limits`、`next_action`、`evidence`（每条 `kind`、`reference`、`result`）
- 私有固件放在根目录 `.cache/firmware`，已被 `.gitignore` 忽略
- 外部 USB ESP 由 `.github/workflows/stage1-kernel.yml` 构建；`scripts/package.sh` 走 `unixnu release` 产出 Android boot image，不是 USB ESP

## Mac 端需要补的数据

按 `docs/TODO_EVIDENCE.md` 的 C、D、E 三组执行，回填到 `docs/HARDWARE_FACTS.md`。其中 C 组（总线、GPIO、中断、SMMU、remoteproc、PCI）在目标机上执行，Windows 侧无法完成。

## 已确认可沿用的输入

- 18 个固件 blob 的清单与哈希（`docs/FIRMWARE_MANIFEST.md`）
- 分区布局与面板型号（`evidence/`）
- I2C HID 的两个 ACPI 节点与注册表参数（`board/i2c-map.md`）
