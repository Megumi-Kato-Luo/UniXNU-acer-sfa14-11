# R2 XNU build path assessment (2026-12-26)

Status: **assessed**. Evidence level: host validation (kit resolution and network probes
actually run; **nothing compiled**). Purpose: settle the build-chain shape, host choice,
resource budget, and the board device-repo gap list for R2 (DarwinBoot + kernel + RamBlock
mount — the D4 two-side hash-compare round).

## 0. Bottom line

- The chain is **viable and doubly confirmed** (official docs + this machine's kit resolution).
  The only local hard gap: **no full Xcode** (the kernel step on macOS needs Xcode + the
  `iphoneos` SDK; this machine has CommandLineTools only).
- Suggested order: run R1-A/R1-B mechanism rounds first (kernel-free, see
  `docs/S2B_RUNBOOK.md`); meanwhile pick the build host; then stand up the board device repo
  per §4 — passing `defconfig + status + porting-record check` closes the configuration area.

## 1. Chain confirmed by this assessment (host-validation level)

- Main checkout at `ef97191f9624513d043f72de91f778d8e3f4f3d3`; `profiles/os/` contains
  **`macos-27.3-26C5035r`** (`arch=arm64e`, `target=macosx`, `ios_version=27.0`; 16 KiB CPU
  pages default, optional 4 KiB — the board follows Yoga's EL1 4 KiB route).
- **XNU source = `github.com/apple-oss-distributions/xnu.git`**, tag `xnu-12377.121.6`
  (commit `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`). The profile notes Darwin 26 source is
  unpublished (Apple's actual kernel is xnu-13432.60.57); the `patches/xnu/series` layer adds
  macOS syscalls/KPIs/machine config. **Other boards already boot macOS 27.3 on this exact
  profile** (main-repo device records).
- kernelcache: the os profile embeds the `UniversalMac_27.3_26C5035r_Restore.ipsw` URL
  (Mac17,11/k114cap); our HEAD probe: **HTTP 200, 27,206,093,542 bytes**; fetch list includes
  KernelCache/DeviceTree/trust caches; prelink pins `kernelcache_sha256` (`d1003b51…`) and
  the tool is the `XnuPrelink` component.
- `./unixnu defconfig yoga_slim7x_macos_defconfig` + `status` against the pinned Yoga baseline
  snapshot: all 16 components and the four patch-series layers resolved cleanly;
  `python3 scripts/porting-record.py check` → **14 areas pass**.
- Embedded-component mechanism (what our adapter will use): `[kernel] archives` +
  `kernel.embedded_components` (e.g. `RamBlock ← build-yoga-usb-storage.py`): anchor-based
  source-transformation scripts inject upstream component sources into the XNU tree, compiled
  with the kernel; patches follow the arch/soc/os/device series.
- boot-args sealing lives in the pack step (main-repo `scripts/seal-source-crypto-kernel.py
  --kernel-args`); the ADT slot pairing assertions live in the device repo's
  `tools/pack-stage1-esp.py` — aligned with our `tools/s2b_pack/adt_slots.py` mechanism
  (rounds 18/22).

## 2. Three host options

| option | prerequisites | cost/risk | notes |
| --- | --- | --- | --- |
| **A local build on this Mac** (recommended if installing Xcode is acceptable) | full Xcode 26.x (Apple ID browser download, ≈40 GB); `brew install cmake ninja llvm dtc mtools unifdef` (brew present) | one-time install; full xnu build est. 1–3 h/run on this 16-core x86_64 | fastest iteration; kernel.macho never leaves the machine |
| **B GitHub macOS runner** | fork the main repo, run the `macOS build` workflow (`macos-26` image ships Xcode 26.6); the board device repo must live on GitHub (private = `UNIXNU_DEVICE_TOKEN`) | officially a build *check*: only redacted logs are published — **getting kernel.macho means adding our own artifact step in the fork**; macOS minutes bill at 10×; full build 2–4 h | zero local installs; good first smoke |
| **C Linux toolchain** | another glibc Linux box (no docker/podman/VM here); `scripts/linux/setup-toolchain.py` builds the Xcode-free toolchain once (patched clang with xnu builtins, ld64, mig, lzfse… — building clang dominates) | Linux VMs on Intel Macs are slow; external machines mean data moves | fully supported upstream path |

Rust 1.98 is only needed for the Metal bridge (Stage 3 GPU), skipped for R2. `--skip-setup`
and Data-seed resizing need macOS image tools (native under A; on the runner under B).

## 3. Resource budget (local path)

| item | size | status |
| --- | --- | --- |
| Xcode | ≈40 GB | not installed (decision point) |
| IPSW (one-time) | 27.2 GB | CDN 200-OK |
| kit tree + build + out | ≈25–40 GB | — |
| total | ≈100 GB | 261 GB free on this machine ✓ |

## 4. Board device-repo gap list (working name `UniXNU-acer-sfa14-11`)

1. Repo skeleton: promote this workspace's `board/` into a Format 2 device repo
   (board.toml/configs/dts/tools/patches).
2. `board.toml`: `soc_source = "sm8750"` (same feed as the baseline X1E);
   `os_profile = "macos-27.3-26C5035r"`; in `[components]` **drop ShengUfs** (no UFS on this
   board); keep RamBlock/VerifiedRoot/DarwinBoot/GopFramebuffer/ArmCpu/ArmDTPlatform/XnuPrelink;
   point `[kernel] archives` + `kernel.embedded_components` at our own
   `build-s2b-staging.py`.
3. `configs/sfa14_11_macos_defconfig`.
4. `dts/sfa14_11.dts`: Stage-1 minimum (12×Oryon in three clusters, GICv3, 19.2 MHz timer,
   memory map, GOP panel) — values carry evidence-level annotations (community DTS references
   plus our closed ACPI/DSDT facts; unverified items marked).
5. `patches/xnu/series` (device layer): reuse Yoga's board-level diagnostics/console patches
   plus board-specific ones.
6. `tools/`: pack flow port (`pack-stage1-esp.py` pipeline wired to our `adt_slots.py` slot
   pre-placement) plus the S2B manifest generator (partition GUIDs from the partition/BlockIo
   observations).
7. **`build-s2b-staging.py`**: anchor-inject `RamBlock@847e7207` upstream sources + our
   channel-B adapter class (the `rbwin` logic core + skeleton O1–O4 wiring) into the tree —
   the official kernel-side landing point for S2b.
8. `unique_chip_id`: choose the board's platform seed (hex; recorded in the archive).

## 5. Risks and open items

- **Exact Xcode version**: the runner defaults to 26.6; align local installs with the main
  repo's CI matrix (record the version in provenance once installed).
- The IPSW is a 2026FallSeed beta-channel URL that may rotate — hash it at download time;
  never rely on the URL persisting.
- The prelink base is the Mac17,11 (Apple Silicon) kernelcache: irrelevant to this board
  (Yoga proves the same profile on real hardware).
- The runner publishes no images by design; artifact upload in our fork is ours to maintain.
- arm64e/PAC: X1E-78-100 shares Yoga's SoC; Oryon v1 implements FEAT_PAuth (device records).
- The kernel having **no NVMe driver** in R2 is expected (S2c adds it); the R2 root is the
  RamBlock RAM root, per plan.

## 6. Suggested sequence

1. **R1-A/R1-B mechanism rounds** (runbook ready; validate the loader chain without any kernel).
2. Host decision (recommend A; if you prefer a zero-install sanity pass, run B once as a smoke).
3. Device repo skeleton (§4) → `defconfig + status + porting-record check` passing = the
   configuration area closes.
4. First `./unixnu build kernel` smoke (expect 1–3 h) → adapter-class wiring (O1–O4) → R2 on device.

## 7. Provenance (external fetches this round)

| item | value |
| --- | --- |
| main checkout | `UniXNU/UniXNU` @ `ef97191f9624513d043f72de91f778d8e3f4f3d3` (shallow, scratch outside this repo) |
| org repo list | `evidence/upstream/unixnu-org-repos.json` (HTTP 200, 304,132 B, sha256 `bc4df748487aa0c1ddb00666f1130cf311e6d442fb42e899e940339a247d1258`) |
| main README | `evidence/upstream/unixnu-main-README.md` (HTTP 200, 3,113 B, sha256 `626bb03e…309c3`) |
| IPSW HEAD | `updates.cdn-apple.com/2026FallSeed/…/UniversalMac_27.3_26C5035r_Restore.ipsw` → 200, content-length 27,206,093,542 |
| site docs | unixnu.com `/building`, `/guide/requirements` (fetched 2026-12-26) |
| kit runs | `defconfig` + `status` + `porting-record check` (against the baseline snapshot; all passed) |

## 8. Device repo skeleton landed (2026-12-27, configuration close-out in progress)

- **Layout**: the workspace root IS the Format 2 device repo (`board.toml / feeds.toml / configs/ / dts/ / patches/ / porting.toml` promoted to root; `board/` keeps only `edk2/` (S2b module DSC) and `i2c-map.md`). The kit is a full shallow clone OUTSIDE the repo as a sibling: `../UniXNU` (HEAD `ef97191f9624513d043f72de91f778d8e3f4f3d3`, same as the assessment; matches the `[package] unixnu = "../UniXNU"` sibling convention). With this layout the check's rule "evidence references must be existing in-repo files" is naturally satisfied (`evidence/`, `docs/`, `s2b_proto/` are all in-repo).
- **Section 4 gap list status**: 1 repo skeleton = done (60 doc path references updated); 2 `board.toml` = done (ShengUfs/Adreno740/NativeMetal out, VerifiedRoot in; `archives` + `[kernel.embedded_components] RamBlock = build-s2b-staging.py`; `[payload.adt]/[payload.runtime]` filled; `unique_chip_id = "53464131"` ("SFA1", recorded here as the board seed); 3 defconfig = done (board-named force_load; GPU and SOURCE_STORAGE off); 4 DTS = present (evidence-annotated version; on-device values pending W4/G2/HID); 5 `patches/xnu/{series,hamoa-series}` = done (same-SoC baseline reuse with provenance and keep/skip notes; `hamoa-oryon-smp` covers 12 cores in 3 clusters - the old sm8750-feed 8c/2cc concern does not apply to this board); 6 `tools/` = done (`gen-s2b-manifest.py` functional; pack-stage1-esp equivalent waits for the kernel); 7 `build-s2b-staging.py` = honest skeleton (fails loudly until O1-O4 wired) + stubs script = skeleton; 8 unique_chip_id = done.
- **Three-check status**: `./unixnu defconfig acer_sfa14_11_macos_defconfig -D ../Macos` PASS; `./unixnu status -D ../Macos` PASS (186 patches across four series layers; all refs pinned: xnu `ac9718fb1af6`, edk2 `cfb93724a06f`, sm8750 `feaa135df476`); `scripts/porting-record.py check --device ../Macos`: porting.toml rebuilt to the kit schema (14 areas; host/device evidence now carries command + 40-hex commit revision; private status value `blocked-needs-device` migrated) - currently blocked ONLY on the repo's initial git commit (placeholder `__C1__` revisions await the first commit hash; git identity pending owner confirmation).
- **Three checks all green (2026-12-27 03:0x)**: porting-record check prints acer-sfa14-11: 14 structured areas checked. The check caught three real problem classes along the way: unescaped TOML backslashes (13+), evidence references pointing outside the repo (20, remapped to in-repo snapshot files), and a private status word outside the kit five-value set. The repo is published and pushed: Megumi-Kato-Luo/UniXNU-acer-sfa14-11 (main at this close-out commit; history = snapshot C1 f7b4c8f4 + revision-binding + close-out commits; edk2/toolchain bulk snapshots and transfer artifacts are gitignored). Configuration area CLOSED.
- **Host chosen = Plan A (2026-12-27)**: Xcode 26.5 (17F42) + iPhoneOS26.5 SDK; python 3.13.12. Homebrew 6.0.22 remains unusable on this Intel machine (manifest_sha256 bottle API bug; Homebrew dropped Intel macOS support), so cmake 3.31.6 (official universal package) and ninja 1.12.1 (official zip) were installed outside the repo under WorkBuddy/tools-bin and injected via PATH for kit runs; dtc/mtools deferred until a step actually needs them; if the kernel step demands an upstream LLVM/lld, point --clang-bin at an official release. fetch started (kit ef97191f..., device repo ../Macos).
- Bonus fact: GTDT `CntFreqBase = 0xFFFFFFFF` (the firmware specifies no time base; CNTFRQ_EL0 is authoritative) - the time-base decision moves to the S2bStage round-35 `cntfrq_el0` printout.
