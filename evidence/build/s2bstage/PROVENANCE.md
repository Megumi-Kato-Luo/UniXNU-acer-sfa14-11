# S2bStage.efi build provenance (2026-12-25, build-and-unit-test level)

- Source: this repo `s2b_proto/` (uefi/S2bStage.c + shared dual-mode logic layer)
  at workspace state of 2026-12-25 round 18.
- Module: `s2b_proto/uefi/S2bStage.inf` (UEFI_APPLICATION, BuildOptions -DS2B_UEFI),
  package root `s2b_proto/` with `S2bProto.dec` (declares the board
  CompilerIntrinsicsLib shim class).
- DSC: `board/edk2/S2bStage.dsc` (module-only, no FD).
- edk2: tianocore/edk2 @ ad79787acf3995160bfb2656b2dfccc1658b52cb (shallow,
  submodules depth-1) snapshot `evidence/upstream/edk2-inc/`.
- Cross toolchain: Arm GNU Toolchain 13.2.rel1 darwin-x86_64 aarch64-none-elf
  (arm-gcc.tar.xz, 87,993,300 bytes; sha256
  8473b67285af0f883004e5364c835b43af8d83ed148f493dd21c4c1067b1a0a8) snapshot
  `evidence/upstream/toolchain/`.
- Host: x86_64 macOS, GNU Make 3.81, Apple clang only for BaseTools.
- Command: WORKSPACE=edk2 tree; PACKAGES_PATH=edk2:s2b_proto:board;
  GCCNOLTO_AARCH64_PREFIX=<toolchain>/bin/aarch64-none-elf-;
  `build -a AARCH64 -t GCCNOLTO -p edk2/S2bStage.dsc -b RELEASE`
- Result: GenFw -e UEFI_APPLICATION -> S2bStage.efi, PE32+ machine 0xAA64
  subsystem 10 (verified by `file` + header parse).
  - 2026-12-25 round 18 (channel A only): 61440 bytes,
    sha256 01f13f9e5d9e2b30df18d7b59655edd29d2b81b66b4c9fe63f6b60f82cf1d409.
  - 2026-12-26 round 20 (channel B write path added: winb manifest windows,
    URB1 handoff block, in-place <KernelPath>.adt RamBlockWindows patch via
    the new shared adt.c walker; INF gained [Guids] gEfiFileInfoGuid — without
    it the AutoGen-generated GUID definition is not linked): 69632 bytes,
    sha256 a5fa732707ea79b4ec820bb015e18cf88fb59f26ef3b12e9417191d980f881fa,
    map sha256 a00a41368c675bf8beab171ee8dcfed0646b7db6401c9fdabcbb4d5626cdad4f.
    The archived binary is the round-20 build.
  - 2026-12-26 round 22 (`stageonly` mechanism-round switch: manifest key,
    skips DarwinBoot handoff and the .adt patch, dumps S2B\handoff.bin for
    cross-checks, halts in Boot Services): 73728 bytes,
    sha256 0cfb9d0661754761eff0fdd7316548220b6d9f5710e26ee8efa6fb2cd877441d,
    map sha256 609f12f7c3f92d01161860d315d47bfac7d02bc52aeb1075b834333c3c18becb.
    THE ARCHIVED BINARY IS NOW THIS ROUND-22 BUILD (it is what the S2b
    runbook's first device round boots).
  - 2026-12-26 round 23 (dual-mode identify + test module): S2bStage.efi
    73728 bytes sha256 1902518d341de1a4ab5f4c6bf42fe9941960722b882449fdc1c9af2d514da6d4
    — THE ARCHIVED PRODUCTION BINARY IS NOW THIS ROUND-23 BUILD.
    New: S2bStageTest.efi 73728 bytes sha256 80de23cb551dea2291f036b0cdd943f8473c2c34a941a7ee6b47509d759440b8
    (identical sources with -DS2B_TEST_ANY_NVME widening the device-path rule;
    QEMU dry-run only, NEVER for the real board).
    Reproducibility observation: two clean rebuilds with SOURCE_DATE_EPOCH
    pinned still differ (debug-directory entropy) — as-built hashes are
    archived per build; the runbook quotes the archived file's hash.
    A QEMU host dry-run was attempted and blocked: Homebrew 6.0.22 fails on
    qemu/mtools with `undefined method 'manifest_sha256' for BottleSpecification`
    (see docs/NEGATIVE_RESULTS.md entry 17).
  - DEVICE OBSERVATION 2026-12-26 evening: direct boot of the round-23
    S2bStage.efi failed with the firmware dialog "EFI USB Device boot failed."
    (Secure Boot measured False, stick hash verified, the G1 shell boots fine
    from the same stick/path). PE forensics vs the shell and vs our S2bHello
    control: data directories and the whole OptionalHeader are field-for-field
    identical except sizes; S2bHello.efi (20480 bytes, sha256
    24b1da2b369c77e532478933633cdb7a294c1bb3ae1452a670d1f5a7f7a108ec)
    DIRECT-BOOTS AND RUNS on the target — so the firmware accepts our
    toolchain outputs. Prime suspect: stack working-set overflow inside
    s2b_gpt_parse (~17.5 KiB locals) under the firmware's app stack.
  - 2026-12-26 round 24 (stack-reduced build):
    big working sets moved to file scope (gpt.c buffers, dbrdisk1.c page
    buffers, S2bStage mGpt/mDescs). S2bStage.efi 102400 bytes sha256
    235c9131232b8d4340878f6338adef4687cb4760ab21c8cf1d78801cca597f47;
    S2bStageTest.efi sha256 2b62974b4935d981c4080dd568b36c94c18452f0e0f60e86c5246c63b7b7656c
    (test build, never on device). Host suite ALL PASS unchanged.
  - DEVICE OBSERVATION 2026-12-26 late (round-24 retry): direct boot of the
    stack-reduced S2bStage.efi (sha256 235c9131...) as BOOTAA64.EFI ended in
    the same firmware dialog "EFI USB Device boot failed." The stack-overflow
    hypothesis is NOT confirmed — the single-variable change did nothing.
    Size is also not a boot-manager filter at this scale: the G1 shell
    (1,105,920 bytes, docs/G1_RUNBOOK.md) direct-boots from the same stick
    and the same \EFI\BOOT\BOOTAA64.EFI path. Leading remaining hypothesis:
    S2bStage crashes or returns early inside StartImage, and the dialog
    overwrites the console text before it can be read (the app prints
    "S2B stage v0.1..." as its very first action, yet nothing of it survives
    on the failure screen). Decisive next step: E2 shell-relay run — under
    the shell, breadcrumb lines, S2B: FAIL lines and any exception dump
    stay on screen.
  - DEVICE OBSERVATION 2026-12-26 23:14 (E2 relay with startup.nsh v6): the
    app RAN FULLY under the shell - breadcrumb "S2B stage v0.1", internal
    whole-disk location, GPT parse (parts=4, header CRC32 verified) - then
    failed with "manifest part 874bf997-... not in GPT" / "FAIL partition
    lookup: Not Found" and returned to the shell prompt. ROOT CAUSE (ours,
    present in every build to date): s2b_hextext placed the 4th GUID dash at
    byte index 12 instead of 10, rendering 8-4-4-8-8 groups instead of the
    canonical mixed-endian 8-4-4-4-12; GPT-side text could therefore never
    equal the manifest text (which comes from UEFI device-path canonical
    form, evidence/g1/run4/09_map_r.txt). The disk GUID printed on the
    failure screen shows exactly the wrong grouping - smoking gun. This
    retroactively explains the whole direct-boot saga: every S2bStage run
    executed, hit the same lookup failure, returned a non-success status out
    of StartImage, and the boot manager dialog overwrote the console text.
    The firmware-filter and stack-overflow hypotheses are retired. Screen
    evidence: evidence/raw/S2B_E2_relay_guidfail_2026-12-26.jpg (364132
    bytes, sha256 e084a52b7f97ba71a7ae980c556a81e357dfbc84902f80f3569f32068056ee1b).
  - 2026-12-26 round 29 (GUID text-form fix):
    dash at i==10; probe selftest gained a canonical-form assertion pinned
    to the real run4 HD2 GUID raw bytes (874bf997-8ef2-488b-bd4d-eaf80234aa18).
    Host suite ALL PASS. S2bStage.efi 102400 bytes sha256
    974de51003bf1a2992b3add94831bafc0154dd5feb2f87b6bd226bca8acfdb6f;
    S2bStageTest.efi sha256 21065665aadf6cb234b4541ecf340523394f0057f8b307092417b58cf5757ebe
    (still QEMU-only, never on device); map sha256
    03fb33748f675e478cadfba2b9ece2d92ca021426edfc16051c5005ea30ed8c9.
    Next device step: R1-A direct boot with this build (expected to pass),
    relay v6 as fallback.
  - DEVICE OBSERVATION 2026-12-26 23:44 (E2 relay with round-29 binary):
    same failure point, but the on-screen disk GUID now prints in canonical
    8-4-4-4-12 groups - the formatter fix verified live; the remaining fault
    is a SECOND bug: s2b_gpt_parse copied GPT entry offset +0 (the
    PartitionTypeGUID) as the partition identity instead of +16 (the unique
    PartitionGUID that device paths show). The host fixture had the very
    same wrong layout (unique GUID written at +0), so no host test could
    ever catch it. Photo: evidence/raw/S2B_E2_relay29_guidfail_2026-12-26.jpg
    (283606 bytes, sha256 229294b26aaf7e803de7ff18f5772e87cc4d26a3882b26028bf413977d1ab219).
  - 2026-12-26 round 30 (GPT entry offset fix):
    gpt.c reads the unique PartitionGUID at e+16 (empty-entry check stays on
    the all-zero TYPE GUID at +0 per UEFI 2.11); make_fixture.py rewritten
    isomorphic to real GPT entries (type GUID ESP/Basic at +0, unique at
    +16); run.sh gained a GPT GUID PARITY section asserting parser output
    equals fixture unique GUIDs in canonical text. Host suite ALL PASS.
    S2bStage.efi 102400 bytes sha256
    2ba99ccc60ae132e095c11ece477213c857208124586ff785dc2491d4427a34c;
    S2bStageTest.efi sha256 ad671d30d9ea3756e62ee527d3d4f45f9fd72240b0007a29cd2d4dc8769d73c5
    (QEMU-only); map sha256 83a205833780cb9023465122f6bf1f41f4856fe9e1a4953c3945a348ca5d3a3d.
  - DEVICE OBSERVATION 2026-12-27 00:02 (E2 relay with round-30 binary):
    the predicted anchor line appeared - "source partition
    874bf997-8ef2-488b-bd4d-eaf80234aa18 lba 0x200800-0x2827ff" - matching
    run4's HD2 device-path row byte-for-byte; GPT identity + section-3 whole
    disk location are now proven at single-round on-device level. The run
    then failed one station later: "pack failed (media read error, or blob
    > cap 33685536)" (photo OCR shows 33885536; the formula value is
    32+8192*16+33554432 = 33685536) / "FAIL dbr pack: Out of Resources".
    Of the three pack -1 branches, win/extents/cap are unreachable by
    construction at this window (8192 pages <= MAX_EXTENTS; cap covers the
    worst-case blob), so a ReadBlocks failure inside the two-pass page reads
    is the only live cause; the old message could not distinguish them.
    Photo: evidence/raw/S2B_E2_round30_packfail_2026-12-27.jpg (286812
    bytes, sha256 09152d55dbf02781bfe4d21e134a4335b03659a280ce9269052431ff15d18827).
  - 2026-12-26 round 31 (pack diagnostics + one retry): s2b_dbr_pack gained why/whyPage out-params (WIN/READ/EXTN/CAP +
    failing logical page); UEFI pg_rd records the failing absolute LBA and
    %r status and retries the page once (transient EFI_TIMEOUT-class errors);
    channel-B whole-window ReadBlocks also retries once; probe selftest
    asserts why=READ page=2. Host suite ALL PASS. S2bStage.efi 102400 bytes
    sha256 86d26f98263e111531904424a5843cb1fb658b1dea7f813243211fce0babd76b;
    S2bStageTest.efi sha256 d1e95b85c1215e5bf8780f2fbf6053ddc1f6f1cbf67612943cab4f55b10eadc8
    (QEMU-only); map sha256 697730494787d9aa8d5f74b0208750a373419348e578d32737a5c2be0768b83b.
  - DEVICE OBSERVATION 2026-12-27 00:25 (E2 relay with round-31): the new
    diagnostic line answered exactly - "pack failed why=2 (1=win 2=media-read
    3=extents 4=cap) page=0x0 lba=0x200800 status=Invalid Parameter" - the
    FIRST page failed with EFI_INVALID_PARAMETER (not a media/device error),
    still failing after the retry. Signature matches the edk2 BlockIo buffer
    alignment gate: stock NvmExpressDxe advertises Media->IoAlign = 0xFFF and
    rejects misaligned destinations; GPT reads worked because those static
    buffers happened to land page-aligned, while pack_page was a plain static
    array (16-byte aligned). Photo:
    evidence/raw/S2B_E2_round31_packwhy2_2026-12-27.jpg (258216 bytes,
    sha256 9795b487ead072c3bd743fdec2c76b78013aa176ff4fdc66f97b038bee9f1c33).
  - 2026-12-26 round 32 (IoAlign fix): new
    S2B_ALIGN (4 KiB) in s2b_std.h applied to every ReadBlocks destination
    (gpt.c buffers, pack/ident pages); channel-B window reads now go straight
    into the page-aligned EfiRuntimeServicesData buffer (AllocatePool's
    8-byte guarantee was the same bug class); pg_rd/channel-B retries get a
    200 ms stall first; whole-disk discovery now prints IoAlign and MediaId
    to confirm the hypothesis live. Host ALL PASS. S2bStage.efi 118784 bytes
    sha256 15883c49b1095127728a7b80ad9252e84872ad94356a33e1f9f802552cbe0be7;
    S2bStageTest.efi sha256 81596affb143313f780eb4cec451b387458ad2e833073d9d84808a96f249295f
    (QEMU-only);     map sha256 fcf682480a580e3a43f265a933b6f9ef1c8f2ef70d2b3c864cd49bcb82b74ae5.
  - DEVICE RESULT 2026-12-27 00:41 (round-32, E2 relay): R1-A PASSED. Full
    ladder in one pass; seed_identity=efbcfc9c83aa751df899a9fac8bfbf9cff47b97b6e7bdd88ae9beddd20171a5b
    matched the host-side independent probe identity character for
    character; staged.dbr 29,556,912 bytes sha256
    067ce450eaf770301e63ad4f70d891a436b86cdb2261fa2ea2bbed535dec1f2c
    (not archived in-repo per red line). Success screen photo:
    evidence/raw/S2B_R1A_success_2026-12-27.jpg (264695 bytes, sha256
    b3f57f986472d420df83cba98e3764c0952228bf52df97928868ec21b37bfc19).
    Cross-check record: evidence/s2b/R1A_CROSSCHECK.md. The alignment fix is
    confirmed by behavior; the printed IoAlign value was not legible in the
    photo (4 KiB-aligned destinations pass on this firmware).
  - DEVICE RESULT 2026-12-27 00:51 (round-32, E2 relay): R1-B ladder
    PASSED (channel B, 1 window; handoff block 144 bytes; wrote
    \S2B\handoff.bin; STAGEONLY complete). Host probe-handoff: URB1
    structural VALID; desc fields all correct (guid/partStart/cnt/bytes/
    cov; file sha256 64a0c864d50f503263d214c47fc8d6ca3d913d7a7786f4fdd99e08b1c68517eb).
    OPEN anomaly: expanded-R1-A first-16MiB hash (40428491...57d21) !=
    R1-B window digest (aa4d2e1d...16515b). Candidates: ESP changed
    between the two boots (owner to confirm whether Windows booted in
    between), or the single 16 MiB ReadBlocks differs from page-wise
    reads (OEM huge-transfer quirk). Full record:
    evidence/s2b/R1B_CROSSCHECK.md; photo evidence/raw/S2B_R1B_success_2026-12-27.jpg.
  - 2026-12-26 round 33 (channel-B 1 MiB chunked reads): channel A path byte-identical to round-32; B window
    reads split into 1 MiB page-aligned chunks with one 200 ms retry each
    (mitigates the huge-transfer hypothesis and matches the A pattern
    proven on board). probe gained the handoff subcommand. Host suite ALL
    PASS. S2bStage.efi 118784 bytes sha256
    fa92c23b5deed5b5a8f9ea6e4b22a0d5ca55fe14832af7a0ae68ba72d79ad99d;
    S2bStageTest.efi sha256 aaaa1ee9f52c81114b5aff1e4bee26c8b595783be1f48330431b3d45ac8ec5c9
    (QEMU-only); map sha256 a13a5c5481be603c0050e0b7123508f9ff982d71cd3d02f9057e087cd0955d01.
  - DEVICE OBSERVATION 2026-12-27 01:15 (round-33 re-run pair, owner
    confirms no OS boot between any rounds): ALL FOUR digests pairwise
    differ (A-new seed 699a0562... != A-old efbcfc9c...; B-new desc
    f308f9c2... != B-old aa4d2e1d...; expanded-A-new first-16MiB !=
    B-new). Blob size and the 9-extent layout are IDENTICAL between A-old
    and A-new - bytes inside changed: pattern of small in-place metadata
    writes. Remaining candidates: per-boot ESP writer (firmware) vs
    unstable read path (driver DMA/cache coherency). Record:
    evidence/s2b/R1B_CROSSCHECK.md (appended section).
  - 2026-12-26 round 34 (dual-stream determinism probes): channel A, after packing, hashes the LIVE window
    twice more inside the same boot and prints stream_hash1/stream_hash2/
    determinism lines (expect == seed). Unequal within a boot => read-path
    instability; equal within a boot but different across boots => ESP
    written between boots. Staging semantics otherwise unchanged.
    S2bStage.efi 126976 bytes sha256
    c33c810cf1976203dae0432c681b18adcbd33bc07608e56ce2ec36374fac124a;
    S2bStageTest.efi sha256 f379cddfa19354e17d5bb36f96512a6ad25ad5f1717be5da0da221414c29e336
    (QEMU-only). Host suite ALL PASS.
  - 2026-12-27 round 35 (cntfrq_el0 print, THE CURRENT ARCHIVED BINARY):
    entry prints "S2B: cntfrq_el0=<Hz>" (MRS CNTFRQ_EL0) to settle the
    time-base question after measuring this board's GTDT CntFreqBase =
    0xFFFFFFFF (unspecified; CNTFRQ_EL0 is authoritative).
    S2bStage.efi 126976 bytes sha256
    c7173633d126e81724c4e079baddc12b5b9166dc575fbd157222a0979c6b4465;
    S2bStageTest.efi sha256 ea9c53d37db880bf5fe4ec099c9a7592c4175fe268679b88e65c76c6459003ef
    (QEMU-only). Host suite ALL PASS.
- Build notes (upstream drift caught during this build, recorded because the
  board pack chain will reuse it): current edk2 dropped GCC5 (use GCCNOLTO +
  GCCNOLTO_AARCH64_PREFIX), renamed BaseCpuLib class to CpuLib, requires
  StackCheckLib + StackCheckFailureHookLib, MdePkg BasePrintLib under GCC 13
  emits real memcpy calls (MdePkg no longer ships ArmPkg CompilerIntrinsicsLib)
  -> board IntrinsicsLib shim provides memcpy/memset/memmove/memcmp.
  BaseMemoryLib instance must be BaseMemoryLibOptDxe (AArch64 asm) or the
  intrinsics shim; the plain C instance has no memcpy either.
- Evidence level: compile/link. Never loaded or executed on the target board;
  that requires the device batch (and the .adt pack slots from
  tools/s2b_pack/adt_slots.py).
