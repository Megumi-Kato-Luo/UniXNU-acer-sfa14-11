# S2b loader ↔ kernel RamBlock handoff interface (draft, 2026-12-25)

Status: **Draft**. Except where a line is explicitly tagged "firmware-observation / single device round", everything here is
**design inference** pending the S2b device round (after the G9/P1 batch). Purpose: turn decision D4 (S2b's `EFI_BLOCK_IO`
read lives in the **loader stage**, see `docs/NVME_PCIE_PLAN.md` §7 D4) into an interface contract: the loader stages
**specified byte ranges** of the internal NVMe into RAM before `ExitBootServices`, hands the manifest and buffers over in a
discoverable way, and the kernel mounts a RAM root via existing catalog components (`RamBlock`/`NativeRamBlock`, see the
baseline's `drivers/RamBlock/`). **The kernel carries no storage driver duty before S2c.**

## 1. Input facts (closed this round, evidence-tagged)

| Input | Value | Level |
| --- | --- | --- |
| Whole-disk handle | `PcieRoot(0x6)/Pci(0x0,0x0)/Pci(0x0,0x0)/NVMe(0x1,<EUI64>)/`, protocol set BlockIo/BlockIo2/DiskIO/DiskIO2/DiskInfo/StorageSecurityCommand | Single device round (UEFI Shell, run4) |
| Partition table | GPT; handles for HD1..HD4; LBAs byte-exact against `evidence/partitions.csv`; partition GUIDs in `evidence/g1/01_run4_findings.txt` | Single device round |
| File system visibility | `SimpleFileSystem` only on the ESP (HD2). NTFS/APFS invisible to the firmware ⇒ **staging must use raw BlockIo by LBA** | Single device round |
| Memory | Available 31.02 GiB; 30 GiB contiguous from `0x880000000`; largest block ≤4 GiB ≈ 445 MiB (**2026-12-25 snapshot**) | Single device round (memmap) |
| Alias warning | BLKx/FSx aliases drift across boots | Single device round |
| Distractors | `VenHw(7CCE9C94-…)` virtual block family (~77 small partitions); the stick itself at `Pci(0x83,0x0)/USB(…)` | Single device round |
| Baseline handoff precedent | `pack-stage1-esp.py`: the packed ADT keeps **exactly one empty 16-byte slot** under `/chosen/memory-map` (TrustCache; optionally GpuAddon) that the loader fills at boot | Source review (`evidence/baseline/repo/tools/pack-stage1-esp.py`) |
| Kernel-side component | `NativeRamBlock` + `YogaDataOverlay` (sparse page tree, seed `transfer(Seed&, …)`, journal serialized by `gate`) | Source review (`evidence/baseline/repo/scripts/build-yoga-usb-storage.py`, `package/yoga-usb/YogaDataOverlay.h`) |

**Gap closed (2026-12-25 source review, pinned snapshot `evidence/baseline/ramblock/`)**: the catalog
(`evidence/upstream/components-unixnu-main.toml`, `UniXNU/UniXNU` main `ccd2dc1b…`) pins the `RamBlock` component to
**`UniXNU/RamBlock` @ `847e7207056bd9d2b93543b43cc272fdf6ebf57d`**, whose `os_abi` includes `macos-27.3-26C5035r`
(our target). The native handoff contract (source-review level):

- `NativeRamBlock::start` reads properties **`PackedRAMDisk`** or **`RAMDisk`** from DT `/chosen/memory-map` in
  `gIODTPlane` (both are 16 bytes: u64 physical address + u64 length; page aligned; must lie inside XNU's physical
  window `gPhysBase..gPhysSize`; if both properties exist, start refuses).
- Packed blob format **"DBRDISK1"**: magic 8B, version u32=1, page u32=4096, logical bytes u64 (4 KiB aligned,
  ≤2^40), extent count u64 (≤65536), extent table {at,len} (4 KiB aligned, ascending, disjoint), data region follows
  with exact end-accounting; **the blob itself ≤256 MiB**; logical >2 GiB takes the `SeedDisk` big-seed path
  (nonzero pages only).
- After import the kernel computes the seed SHA-256 itself and exports global **`native_ram_block_seed_sha256`** —
  the D4 "identical hashes on both sides" acceptance hook (the loader computes the same value per `seedIdentity` in
  `SeedDisk.h`: full-bytes hash ≤2 GiB, else `SHNGSEED2` header + nonzero-page hash).
- Related boot-args: `data-fua` (write-through), `data-reset`, `boot-payload-release` (returns loader memory after
  the packed seed is copied in).

## 2. Roles and lifecycle

```
[loader (UEFI Boot Services)]                       [kernel (XNU, after ExitBootServices)]
locate whole-disk handle (§3 rules)                  RamBlock presents a virtual block device from the manifest
read GPT → verify CRC32 → match partition GUIDs      mount RAM root (read-only; reads outside windows return EIO)
per manifest range: BlockIo.ReadBlocks               recompute SHA-256 per range; mount only if they match
allocate EfiRuntimeServicesData buffers + SHA-256    VerifiedRoot chain per existing flow
write handoff block (§4) → fill ADT slot → ExitBS    never touches any BlockIo/DiskIO protocol
```

All staging buffers are `EfiRuntimeServicesData` (survive `ExitBootServices`). **No `EfiPersistentMemory`, no UEFI variable writes.**

## 3. Device identification rules (hard contract)

1. Enumerate all handles carrying `EFI_BLOCK_IO_PROTOCOL`; filter by **device path**: it must begin with
   `PcieRoot(0x6)/Pci(0x0,0x0)/Pci(0x0,0x0)/NVMe(0x1,*)` — the **EUI64 inside `NVMe()` is always wildcarded**;
   EUI64/serial must never appear in code, manifests or logs (redaction rules).
2. Cross-check (warn, do not hard-fail): DiskInfo model string contains `KINGSTON OM8PGP41024Q-A0`
   (firmware-observation; changes with disk/batch swaps).
3. **Exclusions**: the `VenHw(7CCE9C94-…)` family, `Pci(0x83,0x0)/USB(…)` (the stick itself), and any
   `MemoryMapped(...)`/`Fv(...)`/`F0:` firmware volumes.
4. **Never** address disks by BLKx/FSx aliases (they drift across boots; negative result 16 side finding).
5. **Red line**: nothing may open or call `EFI_STORAGE_SECURITY_COMMAND_PROTOCOL` (Sanitize/Erase class); no write requests
   to the internal NVMe (S2b is read-only end to end; writes belong to S2c and need separate owner authorization plus backup).

## 4. Handoff channels (loader → kernel; settled into A/B after §1 closed)

**Channel A (native, zero new kernel code)**: the property name and slot format are fixed by source — at pack time the
ADT keeps a new 16-byte **`PackedRAMDisk`** slot under `/chosen/memory-map` (same empty-slot mechanism as
`pack-stage1-esp.py`: u64 physical + u64 length), filled by the loader at boot; it points at a loader-built
**DBRDISK1 packed blob** (extent table + zero-suppressed data; blob ≤256 MiB, contiguous, page aligned,
`EfiRuntimeServicesData`). `NativeRamBlock` presents it as a block device directly. Fits: the Data seed and any
staged image packing to ≤256 MiB.

**Channel B (extension, needs board-side kernel adaptation)**: an APFS System volume is nearly all nonzero pages, so
its packed blob will exceed 256 MiB (design inference; measure after install) — root-volume window staging therefore
uses a custom handoff block, discovered via the same node: a new property `RamBlockWindows` (16 bytes pointing at the
block). The handoff block (contiguous, ≤64 KiB, also `EfiRuntimeServicesData`):

```c
struct RbHeader {            // filled by the loader; kernel checks magic/version/self-consistency first
  uint32_t magic;            // 'URB1' (UniXNU RamBlock v1)
  uint32_t version;          // 1
  uint32_t descCount;
  uint32_t flags;            // bit0: FULL-partition mode is the default semantics
  uint8_t  diskGuid[16];     // whole-disk GPT disk GUID (read from the staged GPT header)
  uint64_t wholeDiskLbaCount;
};
struct RbDescriptor {        // one per staged range
  uint8_t  partGuid[16];     // owning partition's GPT GUID (public identifier, safe to archive)
  uint64_t partLbaStart;     // partition start (LBA, from the staged GPT)
  uint64_t windowLbaOff;     // window offset within the partition (0 for FULL)
  uint64_t windowLbaCount;   // window length (LBA)
  uint64_t bufferPhys;       // staging buffer physical address (page aligned)
  uint64_t bufferBytes;      // = windowLbaCount * blockSize
  uint32_t blockSize;        // from Media.LogicalBlockSize (observed 512 on this board; still read at runtime)
  uint32_t mediaId;          // Media.MediaId (disambiguates handles on the same disk)
  uint8_t  sha256[32];       // loader computes over the buffer contents
  uint32_t coverage;         // FULL=1 / PARTIAL=2
  uint32_t reserved;
};
```

Channel B is a mechanism this document introduces (no consumer exists in source yet): the kernel needs a new adapter
class mapping window descriptors to a block device (or an added window-seed source inside `NativeRamBlock`). Until it
is implemented and unit-tested, treat channel B entirely as design inference. Selection rule: anything that packs to
≤256 MiB **always prefers channel A** (native, backed by the component's own `Test/*.cpp` suite); only root-volume
window staging beyond that cap goes to channel B.

### 4A Boot-chain ownership (2026-12-25 source review of DarwinBoot and the toolchain; snapshots `evidence/baseline/darwinboot/`, `evidence/baseline/unixnu-app/`)

```
stock UEFI → EFI\BOOT\BOOTAA64.EFI = UniXNU.efi (first-stage app, reads EFI\UniXNU\unixnu.toml)
           → loads Payloads\DarwinBoot.efi (UEFI_DRIVER producing gUniXNULoaderProtocolGuid)
           → UNIXNU_LOADER_BOOT_REQUEST{Volume, KernelPath, Ramdisk+RamdiskSize, BootArgs}
           → DarwinBoot: RamdiskLayout validates DBRDISK1 (same constraints as the kernel side) → places
             kernel/ramdisk → fills the ADT /chosen/memory-map slots (RAMDisk xor PackedRAMDisk, TrustCache,
             GpuAddon, RootPolicies, darwinboot-memory-size/floor/excluded, darwinboot-loader-inputs)
           → ExitBootServices → XNU
```

Key points (source-review level):

1. **Slots are reserved at pack time and filled by DarwinBoot at boot**: `AdtNode()` records the property offsets and
   writes physical addresses; `PackedRAMDisk` sets KeepPacked (the blob stays packed and goes straight to the
   `NativeRamBlock` big-seed path).
2. **Data seed needs zero new code**: the baseline's `[[entry]] initrd = "Payloads/<seed>.img"` in unixnu.toml is
   exactly that channel (Yoga's `scratch-data.img`; its `.github/workflows/macos-data-seed.yml` shows the full offline
   recipe: fetch the macOS IPSW → `ipsw fw aea` → build the APFS Data seed → pack). We reuse it; the prerequisite is a
   reserved **`PackedRAMDisk` empty slot** in our own ADT/pack (`pack-stage1-esp.py` mechanism). Version note: that
   workflow pins DarwinBoot `59fcf5d` while the catalog pins `847e7207` — trust the catalog pin and validate the seed
   format once at first real build.
3. **The first stage's existing input surface**: `initrd` only supports "a file on the boot volume" (Config.c joins the
   path and reads it into a pool buffer); `[[block_slice]]` (`UniXNUBlockSlice.h`: partition path + vendor device-path
   node carrying StartingLba/NumberOfBlocks, `writable` defaults to false, consistent with our red line) publishes
   **read-only firmware BlockIo views** of partition slices — but it does not copy into RAM nor pass anything to the kernel.
4. Conclusion: **"read windows from the internal NVMe and stage them" requires a board-side extension** (consistent with
   B2's board-first rule): add a new entry to the first-stage app (locate the internal disk per §3 → read GPT/windows →
   produce a DBRDISK1 blob (channel A if ≤256 MiB) or the channel-B manifest), living as a board fork of UniXNU.efi;
   propose a Draft PR to the catalog component once proven. The old §8-2 question is closed: **the slot filler is
   DarwinBoot (existing); what we must write is the board-side first-stage extension that feeds it**.
5. DarwinBoot's memory-window machinery (`MemoryWindow.h`; the README claims windows up to 16 GiB in high banks) returns
   verified inputs fully inside the window to XNU as usable memory (via `darwinboot-loader-inputs` + the excluded table) —
   channel-B staging buffers stay referenced by the kernel adapter, so the adapter must keep them excluded.
6. **Slot filling is a strict in-place patch (round-18 source-review addition)**: `Boot()` reads
   `<KernelPath>.adt` from the volume itself (≤16 MiB) and **rejects a non-NULL
   `Request->DeviceTree` with `EFI_UNSUPPORTED`** (non-empty Kexts likewise; it also requires
   `DarwinCurrentEl()==4`, to be checked on device). `AdtNode()` only *finds* existing properties
   and records payload offsets; the fill is paired `WriteUnaligned64` overwrites of the 16-byte
   (phys, len) value — the ADT structure is never resized. **Every slot must therefore be
   pre-placed at pack time with the exact length (16 bytes, zero).** `S2bStage.c` passing
   `DeviceTree=NULL` matches this contract.
7. **Pairing-presence rules (same review)**: `Request->Ramdisk != NULL` ⇔ the ADT must carry a
   zero-value `RAMDisk`/`PackedRAMDisk` slot (slot without input, or input without/with a
   non-zero slot ⇒ rejected). `TrustCache` slot ⇔ a `<KernelPath>.trustcache` file on the volume
   (the baseline `check_trust_mapping` asserts exactly this symmetry). Using the property name
   `PackedRAMDisk` also sets KeepPacked, so the blob must be DBRDISK1-packed — which matches
   our channel-A output.
8. **Our pack-time reservation tool exists**: `tools/s2b_pack/adt_slots.py` (pure Python, no
   UniXNU dependency): FDT→ADT converter + `place` (pre-places 16-byte zero
   `PackedRAMDisk` / optional `TrustCache` (pairing switch) / `RamBlockWindows` slots) + `check`
   (mirrors the baseline assertions) + `fill` (same-length in-place patch mirroring the
   `WriteUnaligned64` contract). selftest + end-to-end all green (build-and-unit-test level).
   Channel B's `RamBlockWindows` **runtime fill** is thereby settled in shape: the loader
   allocates the handoff block, `fill`s (phys,len) into the `.adt` on the ESP (a boot-volume
   write; the red line only protects the internal disk), then StartImages DarwinBoot (which
   re-reads the file every Boot); stale addresses left behind are caught by the kernel
   adapter's magic/self-consistency/memory-map validation. Design inference until proven on
   device.

## 5. Staging manifest (what to read)

The manifest is the loader's input list (generated at pack time, stored on the ESP, same media as the loader); it contains
**no** disk serial or EUI64:

- **MUST**: GPT primary+backup headers and partition arrays (for kernel verification).
- **MUST**: macOS root-volume windows (the S2b acceptance object). Two modes:
  - **FULL**: stage the whole partition. Capacity precondition: volume bytes ≤ a contiguous block. Under this round's memmap
    snapshot a 30 GiB contiguous block covers an APFS System volume up to ~28 GiB (design inference; at runtime decide from
    the live memory map, **do not hardcode `0x880000000`** — that is a snapshot, not a contract).
  - **PARTIAL**: a window list (e.g. APFS superblock + metadata roots + boot-critical B-tree ranges). Reads outside windows
    return EIO. Which windows suffice is an S2b empirical question; start with FULL.
  - Channel choice (§4): if both modes exceed the packed-blob 256 MiB cap, use channel B; if the measured packed System
    fits ≤256 MiB, switch to channel A.
- **MUST**: the Data seed — **built directly as a DBRDISK1 packed blob via channel A** (this is exactly the native
  design object: hundreds of GiB of disk stored as nonzero pages only, extents ≤65536, logical ≤2^40; the
  `NativeRamBlock` big-seed path supports it natively). Used for mount visibility and overlay semantics only;
  Data persistence remains S2c acceptance.
- **OPTIONAL**: windows for volumes other than System (App/OS if separate).

Kernel-side adaptation (per the source-review facts in §1): channel A needs **no adaptation** — `NativeRamBlock::start`
consumes the `PackedRAMDisk` slot natively; `YogaDataOverlay`'s sparse page tree and journal semantics stay (writes on
the RAM volume go to the overlay, S2b does not replay them). Channel B requires a new board-side adapter class
(window descriptors → `Seed`/page view); design inference until implemented.

## 6. Buffer allocation strategy

1. The loader calls `GetMemoryMap` at runtime and consumes only `EfiConventionalMemory`;
2. prefer contiguous blocks at or below 4 GiB (the firmware NVMe driver's DMA behavior for high addresses is untested —
   conservative design inference), fall back to the high-address giant blocks;
3. any single-range failure ⇒ whole-staging failure: **do not** `ExitBootServices`; print the error code and last stage on
   screen and halt (consistent with our "record negatives as run" flow);
4. memory budget: the manifest generator emits the total estimate; the loader adds GPT/handoff overhead and checks it
   against the live memory map, failing outright if over budget.

## 7. Verification and acceptance (D4's acceptance clause made into an interface)

| Layer | Action | On failure |
| --- | --- | --- |
| loader | GPT header CRC32; partition GUIDs match the manifest; ReadBlocks succeeds for every range; re-read buffers and compute SHA-256 | halt, never enter the OS |
| kernel | Channel A: `NativeRamBlock::start` already validates (magic/version/extent end-accounting/physical window) and computes `native_ram_block_seed_sha256` — comparing it with the loader's precomputed `seedIdentity` value **is** the D4 both-sides-match hook. Channel B: handoff magic/version/self-consistency; per-descriptor SHA-256 recomputed and equal to the manifest | start failure ⇒ no root device, archive as a negative; hash mismatch prints descriptor index and difference before panic (redacted, no serial) |
| mount | RAM root mounts + `VerifiedRoot` chain matches upstream digests | record as S2b not met, in negative-result format |
| boundary | reads outside PARTIAL windows = EIO; number of write requests to the internal disk = 0 (audit points: neither loader nor kernel may issue WriteBlocks/Sanitize) | treat as red-line violation, stop the round immediately |

## 8. Open items (registered here, closed later)

1. ~~Exact `NativeRamBlock` `Seed`/`Descriptor` signatures~~ **closed (2026-12-25 source review, §1)**. New open items:
   measure the real DBRDISK1 packed size of the System volume after macOS install (decides channel A vs B for the root);
   implement and unit-test the channel-B adapter class: the host logic core
   `s2b_proto/rbdesc.*` + `rbwin.*` now has unit tests (2026-12-26), and the XNU
   skeleton `s2b_proto/kernel/rbwin_xnu_skeleton.cpp` is written (**design-inference
   level, not compilable here**, with explicit TODOs O1-O4); real in-kernel
   compilation, wiring, and device validation remain open.
2. ~~Where the ADT-slot-filling loader code lives~~ **closed (2026-12-25 source review, §4A)**: the filler is DarwinBoot
   (existing: `AdtNode()` + `RamdiskLayout()`); what must be written is the board-side first-stage extension feeding
   `UNIXNU_LOADER_BOOT_REQUEST.Ramdisk`. The `RamBlockWindows` slot reservation extends the `pack-stage1-esp.py`
   mechanism to our board's pack step. **2026-12-25 round 18**: the board-side place/check/in-place-fill
   tool now exists at `tools/s2b_pack/adt_slots.py` (build-and-unit-test level; mechanics in §4A items 6-8).
3. Whether the XNU EFI stub keeps `EfiRuntimeServicesData` region mappings as-is — no counter-evidence in the baseline patch
   snapshot; verify on device.
4. Runtime confirmation of `Media.IoAlign/BlockSize` (observed 512 on this board; `hdinfo` was not captured — collect it in
   the next device batch if convenient).
5. The W3 ESP file listing remains an input for the manifest generator (an elevated-side errand).
6. Boot-args surface: `boot-payload-release=1` returns the packed seed's loader memory after import (saves resident
   bytes on this 32 GiB machine), but the baseline records that the corecrypto POST seal forbids casual boot-arg
   changes — adding it must go through the baseline's verification flow.

## 10. Prototype status (2026-12-25, build/unit test + UEFI compile level)

The pure-logic layer of worklist item 2 is built and passing host-side unit tests: `s2b_proto/`
(compiled with `-Wall -Wextra -Werror`; the DBRDISK1 packer/validator mirrors both upstream
implementations line for line; `seedIdentity` (≤2 GiB path) matches an independent Python/hashlib
reference byte for byte; extent counts and blob sizes match; 6 adversarial corruptions all rejected;
the §3 identification rules pass accept/reject cases). The shared logic now builds dependency-free
in dual mode (host / edk2 from one source) via `s2b_std.h`.

The thin UEFI layer is written: `s2b_proto/uefi/S2bStage.c` + `S2bStage.inf` (UEFI_APPLICATION)
implement the whole channel-A path — ASCII manifest on the ESP (§5 keys; sample
`uefi/manifest.example.txt`) → internal whole-disk BlockIo located strictly by the §3 device-path
rules (no BLKx aliases/EUI64/serials; `/HD(` partition views filtered out) → GPT parse → partition
GUID match → DBRDISK1 pack → `EfiRuntimeServicesData` runtime copy → `seedIdentity` printed (the
D4 acceptance hook) → optional diagnostic blob on the ESP (the only volume ever written; the
internal disk stays read-only) → LoadImage/StartImage of `DarwinBoot.efi` → loader-protocol locate
→ handoff via `Request->Ramdisk`. The protocol struct and GUID are copied verbatim from the pinned
snapshot `evidence/baseline/unixnu-app/UniXNULoader.h` (declared locally as a STATIC GUID, no
upstream .dec needed). All six source files pass `-Wall -Werror` syntax checks against **real
edk2 headers** (MdePkg AArch64 include dirs, `-fshort-wchar`; edk2
`ad79787acf3995160bfb2656b2dfccc1658b52cb` sparse checkout, snapshot under `evidence/upstream/edk2-inc/`).
The check caught and fixed three real API errors (`OpenVolume` → `EFI_FILE_PROTOCOL->Open` chain,
the edk2 `Open` argument order taken from the header rather than from memory, and an `FAIL` macro
that returned unconditionally).

**A real edk2 workspace build now passes (round 18, same day)**: `board/edk2/S2bStage.dsc`
(module-only DSC) + `s2b_proto/S2bProto.dec`, edk2 `ad79787` + Arm GNU Toolchain 13.2.rel1
(aarch64-none-elf cross prefix), `build -a AARCH64 -t GCCNOLTO -b RELEASE` produces
`S2bStage.efi` (61,440 bytes, PE32+ AArch64 subsystem 10, verified by `file` and header parse);
binary/map/provenance under `evidence/build/s2bstage/`. Upstream drift caught during the build
(recorded because the board pack chain reuses it): current edk2 dropped GCC5 (use GCCNOLTO +
`GCCNOLTO_AARCH64_PREFIX`); the class renamed `BaseCpuLib`→`CpuLib`; new `StackCheckLib` +
`StackCheckFailureHookLib` requirements; GCC 13 makes MdePkg BasePrintLib emit a real `memcpy`
call while this tree has no ArmPkg CompilerIntrinsicsLib — the board ships
`s2b_proto/uefi/IntrinsicsLib` as the shim, and BaseMemoryLib uses the `BaseMemoryLibOptDxe`
(AArch64 asm) instance. This remains **compile/link-level** evidence; never executed on the board.

**Big-seed seedIdentity reference parity closed (round 19, same week)**: `test/make_bigseed.py`
adds an independent Python reference mirroring `SeedDisk.h` line for line
(`seedImportSparse`'s skip of interior all-zero extent pages + the big-path stream
`SHNGSEED2` + u64(size) + per-resident-page (idx,page); plus a small-path hole-parity fixture).
The comparison **immediately caught a real bug**: our C big path had been hashing interior zero
pages that upstream never keeps resident and never hashes — fixed (any-check skip in `dbrdisk1.c`;
blobs from `s2b_dbr_pack` never contain such pages, so self-produced channel-A blobs are
unaffected, but foreign blobs must follow upstream semantics). The 3 GiB-logical fixtures and the
zero-page variant now match the reference byte for byte (`BIGSEED PASS`).

**Channel B handoff block, host logic layer landed (same round)**: `rbdesc.h/.c` — serialization
of the `URB1` header plus structural self-consistency validation (magic/version/length-vs-count
tail accounting/blockSize enum/bytes=cnt×bs/4 KiB-aligned phys/window-inside-disk in
subtraction form/coverage enum/FULL⇔off=0/reserved=0) and accessors; probe selftest covers the
round-trip and 10 single-byte corruptions that must all be rejected. The kernel-side adapter class
(descriptor → block device) is still missing — §8-1 remains open. Evidence levels unchanged:
build-and-unit-test on the host, compile/link for UEFI; device viability still awaits the device round.

**Channel B write path wired into S2bStage (round 20, same week; compile/link level)**: the manifest
grew `winb <partGuid> <lbaOff> <lbaCount>` (one or more lines selects channel B); per window the
loader ReadBlocks → SHA-256 → its own `EfiRuntimeServicesData` buffer, then assembles the `URB1`
handoff block (self-validated) and **patches `<KernelPath>.adt` on the boot volume in place**: a new
shared module `adt.h/.c` (bounds-checked Apple-ADT walker) locates the
`chosen/memory-map/RamBlockWindows` slot, writes the 16-byte (phys,len) pair and writes the file
back at identical size; a missing slot fails with the exact pack command to run
(`place --no-packedramdisk` — channel-B packs must NOT pre-place `PackedRAMDisk`, DarwinBoot
rejects input-less slots; `adt_slots.py` gained that flag plus negative assertions, covered by its
selftest). The channel-A path is untouched; the boot request branches per channel (B:
`Ramdisk=NULL`). The C walker is **offset-pinned against `adt_slots.py`** (`ADTWALK PASS`: same
offset from both implementations, verified 16-byte-only touch, truncated/bad-path blobs rejected).
The real edk2 workspace build passes with it: new `S2bStage.efi` 69,632 bytes (archive and
PROVENANCE updated; sha256 `a5fa7327…`). The build surfaced two more pitfalls: GCC 13
`-Wmaybe-uninitialized` across the mutually-exclusive channel branches (A-path variables now
initialized at declaration) and `gEfiFileInfoGuid` requiring an INF `[Guids]` entry for AutoGen to
emit its definition.

**Channel-B kernel adapter skeleton landed (round 21, same day)**: two layers.
① **Pure-logic core `rbwin.h/.c` (build-and-unit-test level)**: `s2b_rb_setup` (rbdesc
validation + a `map` callback that turns physical ranges into readable addresses and doubles as
the liveness gate — kernel wiring: gPhysBase bounds + `ml_static_ptovirt`; uniform blockSize
enforcement; absolute-LBA sorting; **overlapping-window rejection**); `s2b_rb_read` (virtual disk
= whole-disk LBA space; **two-pass contract**: full coverage is verified before anything is
copied, so gap/straddle/beyond reads return EIO leaving the destination untouched);
`s2b_rb_verify` (per-window SHA-256 recompute against the descriptor digests — the channel-B D4
acceptance hook, reporting only the window index). probe selftest covers: cross-adjacent-window
reads, gap/straddle/beyond EIO with untouched buffers, overlap rejection, map refusal,
tamper-located-to-window and restore — all green.
② **XNU skeleton `kernel/rbwin_xnu_skeleton.cpp` (design-inference level; NOT compiled in this
workspace)**: `class RamBlockWindows : public IOBlockStorageDevice` whose start() follows the
upstream patterns segment by segment (`/chosen/memory-map` → 16-byte `RamBlockWindows` →
bounds gate → `ml_static_ptovirt` → setup/verify → diagnostics → `registerService()`),
`doAsyncReadWrite` accepting only `kIODirectionIn` (writes refused per the read-only red line),
`reportWriteProtection=true`, and unwired paths returning `kIOReturnUnsupported` loudly.
Four explicit TODOs: **O1** service matching/attach ordering, **O2** the liveness gate is only
the gPhysBase hard bound until the EFI-stub mapping question (section 8 item 3) is verified on
device, **O3** buffers must stay excluded from DarwinBoot's window return (section 4A-5),
**O4** the read-only contract. Accompanying fixes: `extern "C"` guards in `rbdesc.h`/`rbwin.h`
and explicit casts in `s2b_std.h` helpers (C++ does not convert `void*` implicitly — a real
compatibility bug caught here); three-way validation green: host suite, UEFI-mode syntax, and
`c++ -fsyntax-only`.

Still missing/unverified (the earlier "still missing" items are closed by the
round-19/20 paragraphs above): DTB provisioning
(`Request->DeviceTree` is left NULL), and the channel-B **kernel-side** adapter
class. Evidence stops at compile level; any "works on the device" claim still awaits the
device round.

## 11. References

`docs/NVME_PCIE_PLAN.md` §1 B1 / §4 G1 / §7 D4; `docs/ACPI_TABLES.md` §1/§2/§6; `evidence/g1/01_run4_findings.txt`;
`evidence/partitions.csv`; `porting.toml` storage/pcie areas; baseline snapshots
`evidence/baseline/repo/tools/pack-stage1-esp.py`, `evidence/baseline/repo/scripts/build-yoga-usb-storage.py`,
`evidence/baseline/repo/package/yoga-usb/YogaDataOverlay.h`
(`ccmd16/UniXNU-yoga-slim7x` main `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5`);
pinned RamBlock component snapshot `evidence/baseline/ramblock/` (`UniXNU/RamBlock` @ `847e7207056bd9d2b93543b43cc272fdf6ebf57d`:
`NativeRamBlock.cpp`, `SeedDisk.h`, `SparseDisk.h`, `DirectDisk.h`, `PersistOverlay.h`, `README.md`);
catalog `evidence/upstream/components-unixnu-main.toml` (`UniXNU/UniXNU` main `ccd2dc1b4e25d518e007812f39ce375164c8cebe`);
component page snapshot `evidence/upstream/site-drivers-ram-block.html` (https://unixnu.com/drivers/ram-block);
first-stage chain snapshots `evidence/baseline/darwinboot/` (`UniXNU/DarwinBoot` @ `980cb3c640e5e3945384a42aef4b3e5173acbd07`:
`DarwinBoot.c`, `PackedRamdisk.h`, `LoaderInputs.h` and 5 more) and `evidence/baseline/unixnu-app/`
(`ccmd16/UniXNU` @ `0ae5817064e64896e2bdb1b73ec5bbce6d7d68ff`: `UniXNU.c`, `UniXNUBlockSlice.h`, `UniXNULoader.h`,
`UniXNURamDiskDxe.c`, `Boot.c`, `Config.c`); Data-seed precedent `evidence/baseline/repo/.github/workflows/macos-data-seed.yml`.
