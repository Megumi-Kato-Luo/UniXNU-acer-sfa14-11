# R2 [plain] first boot: kernel text on panel, panic inside the PE_init_iokit window

Date: 2026-12-27. Images: v2 (kernel 29fae512…, bundle esp-2026-12-27) booted on device;
this round is analysis + a panic-observability upgrade (bundle v3, kernel 0052d3ec…).
Evidence grades: screen text = device observation (photo transcription, cross-checked on
host); fileset layout/symbol facts = host verification against the exact booted image.

## Photo chain (device level)

| file | sha256 (8) | content |
| --- | --- | --- |
| evidence/raw/R2_STAGE1_MENU_PLAIN_2026-12-27.jpg | e673596c | UniXNU menu (3 entries incl. Restart), default [plain] |
| evidence/raw/R2_PLAIN_P1_2026-12-27.jpg | c9758635 | kernel text: vm_cache_geometry_cores, dp_conf_build, 12× processor_init, pmap_bootstrap, bootargs echo, pm_setup_interrupt_controller lines, ApplePMGR/AppleARMClock lines, "configuring debugging over serial", initializing serial console |
| evidence/raw/R2_PLAIN_P2_2026-12-27.jpg | 7393f732 | zone_init tables, processor_init ×12 again, SMMU ASID pool line, "Scheduler: Default of cluster" |
| evidence/raw/R2_PLAIN_PANIC_2026-12-27.jpg | bfcf4a8a | XNU PANIC / "01 IOKit init" / abort line / registers x0..x19 / flushed boot-log block (zone/VM/quantum/Scheduler lines) |

Screen continuity: P2's last line = first line of the panic screen
("23.110622: Scheduler: Default of cluster") → one continuous [plain] boot.

Transcription corrections (host string audits against the exact 142,655,488 B image):
- "ATM/AMFI subsystem is initialized" is really **BANK subsystem is initialized**
  (bank.c:218; "AMFI subsystem"/"ATM subsystem" do not exist in the image).
- "Unable to find va tag for btag" is really **"Unable to find vm tag %s for btlog"**
  (vm_resident.c:11266).
- Lines that do NOT exist in the image at all: "Serial traceability", "coreready handler",
  "I/O Kit thread", "ASID pool", "failed to find dev", "defaultIdlePowerState",
  "platform clock", "SMMU personality", "dp_conf_build", "kme_compmemory". Several of
  P1's lines therefore belong to a DIFFERENT image (baseline bundle from an earlier
  phase on this ESP). Never mix P1/P2 line sets into "our" boot narratives without this
  membership check; lesson recorded in the diagnostics area.

## Panic facts (device level, photo bfcf4a8a, cross-checked)

    XNU PANIC
    01 IOKit init
    Kernel data abort at pc 0xfffffff00c10c1c8, lr 0xfa752f00c10c190 (saved state: 0xfffffff00c10c190)
    registers x0..x19 dumped; output STOPS after the x16-x19 line with ~3 free rows

- "01 IOKit init" is `yoga_boot_stage("01 IOKit init")` from
  `osfmk/kern/startup.c:851` — the panic context = we are INSIDE
  `PE_init_iokit()` (prelinked root-kext bootstrap). bsd_init (where skywalk_init,
  AMFI-style inits and everything network-related live) has NOT been reached:
  `kernel_bootstrap_thread` runs PE_init_iokit BEFORE the STARTUP callbacks and long
  before bsd_init:888.
- The printed saved-state POINTER (0xfffffff00c10c190) is inside kernel TEXT — an ISS
  must live on a stack. The exception frame itself is corrupt.
- At the printed pc the outer `__TEXT_EXEC` (vm 0xfffffff008b40000, file 0x1b3c000)
  holds `bl` (0x940ad4ca) — a data abort cannot happen on a branch-and-link. So pc/lr
  are not trustworthy fault coordinates; they are garbage read through a corrupted frame.

## Fileset anatomy used for every address claim (host level)

- Outer MH_FILESET, 97 load commands: 83 `LC_FILESET_ENTRY` + 10 `LC_SEGMENT_64` + 4
  others. entry_id nameoff = cmd+24 (an earlier attempt used cmd+32 → garbage names).
- Real code lives in the outer segments; each inner `MH_KEXT_BUNDLE` at an entry's
  fileoff carries per-entry `__TEXT_EXEC` fragments pointing INTO the outer
  `__TEXT_EXEC`. 83 fragments mapped; 0xfffffff00c0f4514/c102a08/c10c1c8/c131c90 →
  **com.apple.kernel** (modern XNU compiles bsd/skywalk INTO the base kernel; the
  IOSkywalkFamily entry is a 26 KB class shim with no test strings).
- `nm -n kernel.macho` = 215,905 relocated symbols; `_skmem_buflet_tests` +0x1b80 = pc,
  inside a run of branch veneers (`bl _skmem_buflet_tests.cold.N`, N=1..187 — each cold
  stub = `paciasp; adrp x0/file; adrp x1/func; mov w2,<line>; bl __assert`, lines
  321/341/643 correspond to VERIFY sites in skmem_test.c). This is where a WILD jump
  landed — it does NOT mean the tests ran.
- skmem test trigger audit (host): `skmem_test_start` has exactly one starter — the
  sysctl handler (skmem_test.c:1975); `skywalk_init` (bsd_init.c:888) runs the
  DEVELOPMENT-gated `skywalk_self_tests()/skmem_test_init()/cht_test_init()` block
  (skywalk.c:495-497) — ALL after PE_init_iokit. → the skmem-tests hypothesis is DEAD
  (negative result; retest: if a future boot reaches bsd_init, the DEVELOPMENT block
  can be boot-arg-gated as already drafted).
- The "17 panic return addresses" from the first transcription pass were re-audited:
  the panic screen contains NO backtrace block; those values matched zone_init
  two-column ranges. Recorded as a transcription negative result (crop+zoom+string
  membership mandatory before interpreting a screen).

## Instrumentation shipped this round (host level, bundle v3)

- `patches/xnu/native-panic-live-esr.patch` (device series tail): inside
  `panic_with_thread_kernel_state` re-read `ESR_EL1/FAR_EL1/SPSR_EL1` and SP with live
  `mrs` (the exception context is still installed — those registers are hardware-
  locked until exception return) and print them as the SECOND line of the abort
  message — the proven-to-reach head of the screen. Behavior-neutral otherwise.
- Full-prelink rebuild (pinned commands, kit @ ef97191f):
  kernel.macho **0052d3ecc81eb3ef36fe18ba28c3b8fd979afcbd610aac73480596d39dc0747f**
  (142,655,488 B; unresolved 0 / stubbed 0; corecrypto_hmac_sha256
  5e61ccbce2a410b788fdb1c2960a56616d94698fb735d89cbd2a69ff1b4b28e6; native input
  7b51b1eb2adc1865c0da8b90a7d9c3c483a55213d3ad1e5c92ba4a347d2534dd).
- Bundle v3: `UniXNU/out/acer-sfa14-11/esp-2026-12-27b/` (manifest + zip per-file
  re-check green; ADT pair packed `7b2775a7…` / plain `ad30dd4c…`; blob unchanged
  `7faf0a89…`; EFI/toml unchanged).

## Next-round decision tree

1. Boot v3 [plain], photograph the abort line's new esr/far/sp/spsr row FIRST.
2. ESR decodes the class (translation level / permission / SEA / PAC). If pc-side
   garbage persists, next bisect axis is the image itself: pack the native-only kernel
   (5b470c3a…; no profile-root kexts → no kext-bootstrap window) as a discriminator.
3. Candidate anchors for the window (unproven, level: note): __kmod_start table walk /
   threaded_starts section, OSMetaClass site./vtable init of the 80 original bundles
   (dby-w09's duplicate-OSMetaClass mod_init lesson is the nearest kit precedent),
   AMFI/credential early hooks (its kmod start is the last observed success).

---

# ADDENDUM (same day, v3 device round): instrumented abort line landed — frame is VALID, root cause localized

Photos: evidence/raw/R2_V3_P1_2026-12-27.jpg `74f4ecf5…`, R2_V3_P2 `8ac78053…`,
R2_V3_PANIC `71f598ad…` (all sha256 in repo). Same [plain] entry, bundle v3 (kernel 0052d3ec…).

Transcription (zoomed crops, host cross-checked against image bytes):

    Kernel data abort. at pc 0xfffffff00c18c1c8, lr 0x64c8003300c18c190 (saved state: 0xfffffff5d1c1ca10)
      esr 0x0000000096000006 far 0xfffffff006ae52e0 sp 0xfffffff5d1c1c6b0 spsr 0x000000000204013c4
      x0..x15 dump (continues to x19; flush block below as before)

Decode (host):
- ESR 0x96000006: EC=0x25 data abort same EL; IL=1; DFSC=0b000110 = **level 2 permission fault**.
- pc = `__ZN11OSMetaClass11postModLoadEPv + 0x350`; bytes at pc: `0xf9400b9c` =
  `ldr x28, [x28, #0x10]` in a `cbnz` walk loop (OSMetaClass registry walk reading `next`).
- far = 0xfffffff006ae52e0 = **pinned** `IOAESAccelerator::gMetaClass (A-symbol, 0xfffffff006ae52d0) + 0x10`.
  That A symbol is emitted by scripts/data/native-aes-original-bindings.S
  (`.set …gMetaClassE, 0xfffffff006ae52d0` — an address in the ORIGINAL Apple kernelcache layout).
  The REAL gMetaClass in our fileset is at 0xfffffff00cc205c0 (type S, __DATA).
- sp 0xfffffff5d1c1c6b0 with savedstate = sp+0x360: a real stack — **the frame is NOT corrupt**.
  The v2-round "corrupt frame / wild jump" reading was an OCR artifact of the continuation line
  (negative result updated). v2 and v3 are the SAME site (layout shifted +0x80000 by the patch).
- The pinned value appears 3x in the merged image (file 0x278c18/0x2df360 inside the com.apple.kernel
  extent, 0x142ece8 inside __DATA_CONST as {func,flags} pairs — kmod/meta table entries).

Mechanism (host+device, hypothesis→strong): our SoftwareAES bindings archive (kit fallback path,
"recorded original-kernelcache addresses") injects ORIGINAL Apple-kernelcache absolute addresses
into our source-linked image; during PE_init_iokit root-kext bootstrap, OSMetaClass::postModLoad
walks a meta node whose link points at the pinned 0x6ae52d0 — below our fileset's image floor
(all 10 outer segments obey vm = fileoff + 0x7004000; only ONE symbol in the whole file lives below
that floor — exactly this pinned A symbol) — reading its `next` faults (level-2 permission).

Corollary for the kit (upstream report candidate): `native-aes-original-bindings.S` is only sound
when the ORIGINAL kernelcache itself is what boots; in a source-merged MH_FILESET the emitter
relocates IOCryptoAcceleratorFamily data (0xcc205c0), so recorded original addresses dangle.

Discriminators queued:
1. native-only + bindings (bundle v4, building) — does the same far appear outside the fileset path.
2. full-prelink WITHOUT the SoftwareAES bindings/component (NATIVE_AES=n variant) — expected to pass
   the postModLoad walk if the pinned addresses were the trigger (IOCryptoAcceleratorFamily original
   stub stays in the profile roots, self-consistent).

# ADDENDUM 2 (same day): binding fix — original-kc symtab decoded, fragments proven identical, board binder adopted

Discriminator 2 (full-prelink with NATIVE_AES=n) — **negative result, blocked by the kit gate**:
- goal: run the same fileset without the SoftwareAES archive and see whether the postModLoad walk passes.
- method: CONFIG_XNU_NATIVE_AES=n (first rejected by kernel.py components/archives consistency;
  after removing the component, rejected by build-xnu-4k-baseline.sh:223-226).
- observation: baseline.sh forces `XNU_NATIVE_AES=1` whenever RamBlock is selected and storage is
  not source-mode ("qualified original storage/AES prelink closure"); the discriminator cannot run
  as configured. A native-only (`--skip-prelink`) image WAS built (7b51b1eb…, kept as the
  un-prelinked comparison artifact) but it carries no fileset, so it cannot test this site.
- boundary: gate is about the storage/AES prelink closure, not about this board specifically.
- retest: only meaningful if RamBlock is dropped or the gate is bypassed upstream.

Root-cause fix data (host, scripts/analyze-aes-fileset-symbols.py):
- The profile-pinned original kernelcache (out/ipsw/26C5035r/kernelcache.decompressed, sha256
  d1003b51… = the [kernel.prelink] kernelcache_sha256 pin) carries, in its AES fileset-entry
  LC_SYMTAB (524 nlist, inside the shared __LINKEDIT), defined addresses for **all** 22 symbols
  the kit's recorded bindings pin — including the 11 that NativeAES.o actually references
  (gMetaClass 0xfffffe000cc205c0; C2 0xfffffe000a9d4024; D2 0xfffffe000a9d4094; _queueLocked
  0xfffffe000a9d53f8; _startCommand 0xfffffe000a9d55dc; _completeAES 0xfffffe000a9d56b8;
  performAESQuantum 0xfffffe000a9d5390; completeAESQuantum 0xfffffe000a9d5294;
  performImmediateAES 0xfffffe000a9d53bc; disableHardwareKey 0xfffffe000a9d53cc;
  createSpecialKeys 0xfffffe000a9d590c).
- Fragment comparison (scripts/compare-aes-fragments.py, original kc vs bundle v3 image 0052d3ec…):
  the AES **__TEXT_EXEC fragment is byte-identical** (fo 0x39cffd0, fsz 0x3df4, in both files) —
  IOCryptoAcceleratorFamily enters our fileset as the unmodified Apple binary; __DATA and
  __DATA_CONST contents differ (fixup-bearing), but their SYMBOL ADDRESSES hold: uniform fragment
  vm delta = **0x1f000000000** (orig base 0xfffffe0007004000 → ours 0xfffffff007004000), and
  orig gMetaClass + delta = 0xfffffff00cc205c0 = the independently host-found S symbol. The
  earlier working note "delta 0x11000000000" was an arithmetic slip; no repo text carried it.
- Adopted fix: device binder scripts/build-acer-sfa14-11-software-aes-bindings.py re-derives all
  22 pins from the pinned original kc per build, cross-checked against the last prelinked image
  (byte-identity, uniform delta, symtab agreement, mapped-extent containment); build aborts on any
  failure. Wired in board.toml archives as component:SoftwareAES + this script (replacing the kit
  fallback binder). Dry-run PASS against bundle v3: 22 bindings, delta 0x1f000000000,
  archive_sha256 recorded in build/software-aes/bindings.json.
- Upstream report candidate (extends ADDENDUM corollary): the kit's recorded fallback bindings are
  ALSO not from this profile's pinned kernelcache at all — their cluster sits at 0x4a80000-based
  offsets with gMetaClass at 0xfffffff006ae52d0 (below the image floor of any profile layout);
  the fallback is board-portable NEITHER to source-merged filesets NOR to this profile's layout.

# ADDENDUM 3 (same day, v4 device round): binding fix PROVEN on device — new site, root-caused and fixed at board level

Photo: evidence/raw/R2_V4_PANIC_2026-12-27.jpg `cc3ee827ca217e03ad9f08bec11bc7057591e475a735d788dad7d85fc65ce2d1`.
Bundle v4 (esp-2026-12-27c, kernel 86af8ff0…), [plain] entry. Zoom-crops re-read on host.

Transcription (host-checked tokens):

    (! 59.854906): Scheduler: Default of cluster   -> template 'Scheduler: Default of %s' (in image x2)
    XNU PANIC
    01 IOKit init
    Kernel data abort. at pc 0xfffffff00c1fd84c, lr 0xb489bd300c1faea8 (saved state: 0xfffffff9c3fac880)
      esr 0x0000000096000005 far 0x0000000000000000 sp 0xfffffff9c3fac520 spsr 0x...(wrapped)
      x0 = 0  x8 = 0xfffffff00c98a000 (photo lost one digit)  x12 = 0xfffffff0026db4b0  x14 = -1 ...
    (flush block below, older timestamps 59.849190..59.854081)

ESR 0x96000005: EC=0x25 data abort same EL, DFSC=0b000101 = **translation fault level 1** at far=0
(classic NULL dereference; distinct from v2/v3's 0x96000006 level-2 permission fault).
sp+0x360 = saved state: frame VALID again (consistent with v3's correction).

Symbolization (host, scripts/symbolize-fileset.py on the booted 86af8ff0 image, 215,908 defined
symbols collected across all fileset-entry symtabs):
- pc 0xfffffff00c1fd84c = `__ZL18IODTGetICellCountsP15IORegistryEntryPjS1_` + 0x34 (com.apple.kernel,
  iokit/Kernel/IODeviceTreeSupport.cpp:606).
- lr (PAC-stripped -> 0xfffffff00c1faea8) = `__ZL24IODTMapInterruptsSharingP15IORegistryEntryP12OSDictionary`
  + 0x3f8 — IODTMapOneInterrupt inlined; the call site is `parent = IODTFindInterruptParent(...);
  IODTGetICellCounts(parent, ...)` with NO NULL guard.
- carve+capstone decode at pc: prologue keeps x0 in x20; `adrp x8,0xfffffff00c98a000; ldr x1,[x8,#0x310]`
  loads gIODTInterruptCellKey, then fault `ldr x16,[x0]` = vtable load of this=NULL. x0=0 and x8 in
  the dump match this decode exactly (arm64e signed-pointer chain autda/blraa follows).

Mechanism (host-closed, code+data+device): our DTS carried the Linux convention
`interrupts = <1 9 0x4>` (GIC maintenance IRQ) on the intc node itself (mainline
x1e78100-acer dts heritage, [S] level). XNU IODTFindInterruptParent returns NULL for a node that is
itself an interrupt-controller and has no interrupt-parent; IODTMapOneInterrupt then calls
IODTGetICellCounts(NULL) -> ldr from 0. In Apple ADTs the controller node never carries `interrupts`,
and the bootable baseline yoga_slim7x.dts intc likewise has no such property
(evidence/baseline/yoga_slim7x.dts:113-121). This is a board-data bug, not an XNU/kit bug.

Device proof of the binding fix: v2/v3's postModLoad site (far = pinned gMetaClass+0x10) is GONE;
boot advanced from 23.1 s to 59.85 s with zone_init map/metadata lines, 'VM bootstrap done:
0 maps, 382 entries and 12 nodes left' (photo's 0/382/12 match the template args), 'standard
timeslicing quantum is %d us' (10000) and 'standard background quantum is %d us' (2300) — the
merged-fileset meta walk + root-kext class registration completed; the crash is now inside the
root-kext `start()` phase (IODT interrupt mapping for the intc entry), still within the
'01 IOKit init' boot-stage label.

OCR lesson extended again: 'IOKit: root domain: 0 map 382 entries...' is the 'VM bootstrap done:
%d maps, %d entries and %d nodes left' line (numbers identical); 'standard clockspeed/batching
quantum' = 'timeslicing/background quantum'. Two photographed lines ('IO8234: IOInit done',
'IOKit: 3300 addpower-wlth timers', 'AM bootstrap time init') found NO template match in the image
-> treated as unresolved phantoms, not boot facts.

Fix: removed `interrupts = <1 9 0x4>` from intc in dts/acer_sfa14-11.dts (comment records the
mechanism + baseline parity). Kit fdt2adt note: it resolves interrupt providers per `interrupts`
node (devicetree.py:240-252) and ADDS 'interrupt-parent' to consuming nodes — with no `interrupts`
anywhere, the root 'interrupt-parent' also drops out of the ADT (expected kit behavior, matches
baseline). Repacked WITHOUT rebuilding the kernel: bundle v5 = esp-2026-12-27d — kernel unchanged
86af8ff0…; ADT pair 252613ff…/49c025ea…; ADT 16640->16552 B; string diff vs v4 ADT removes exactly
'interrupts' and 'interrupt-parent'.

# ADDENDUM 4 (2026-12-28, v5 device round, new machine): root cause ② PROVEN on device — boot reaches stage 04 (`mac_policy_init`); new site = image4r missing `crypto-hash-method` (direct panic, no abort frame)

Photo: evidence/raw/R2_V5_PLAIN_PANIC_2026-12-28.jpeg sha256
`0e95e2eaf2651ff6b693b9ee7063f585b9700a677dd66b995920c3b906db41ea` (4096x3072; an earlier HEIC of the same
screen was superseded and not archived). [plain] entry, bundle v5 (esp-2026-12-27d, kernel 86af8ff0...).
Zoomed bands (x4 full-res crops) re-read host-side; every interpreted line string-audited against the
booted 142,655,488 B image before interpretation.

Transcription (host-checked; corrections vs first pass listed after):

    (top of screen, oldest visible)
    ...eImage4: magazine[cptrx1]: failed to read nonce slot data: 2
    XNU PANIC
    04 MAC policy init
    panic: non-sensical crypto hash method:                 <- %s argument renders EMPTY
    ...eImage4: magazine[clr]: failed to read nonce slot data: 2   (x3)
    [16.609186]: OSLog stream configured: stream: 8192 bytes, cache: 2112 bytes
    [16.609188]: OSLog stream verification: 0
    [16.609192]: Long logs support configured: size: 16384
    [16.609678]: Log queues configured: slot count: 108, per-slot size: 32768, total size: 3538944
    [16.609722]: Firehose configured: 16 chunks, 8 io pages
    [16.609741]: {trap_telemetry} trap_telemetry_init
    [16.609953]: BANK subsystem is initialized
    [16.609972]: mig_table_max_displ = 90 mach_kobj_count = 381
    ...
    [16.611361]: Serial requested, consistent debug disabled or debug boot arg not present, configuring debugging over serial
    [16.611391]: Initializing serial KDP
     Boot version:
     Boot Stage 2 version:
    IONVRAM.cpp:start:1447 - ...
    IONVRAM.cpp:initImageFormat:1586 - NVRAM size is 8192 bytes
    IONVRAM.cpp:getNVRAMProperties:1340 - _bankSize=0x2000, _bankCount=0x1, _currentBank=0
    IONVRAMCHRPHandler.cpp:unserializeImage:487 - NVRAM : commonPartitionOffset - 0x30, ...
    IONVRAMCHRPHandler.cpp:unserializeVariables:504 - _commonSize 0x800, _systemSize 0
    IONVRAM.cpp:handleEphDM:1373 - ephemeral-data-mode not supported
    vm: creating swapout thread
    vm: creating swapfile creation thread
    vm: creating swapfile GC thread
    memory outside the space: 0 pages adopted, 0 refused
    ...
    Darwin Image4 Extension Version 7/0.0: Fri Oct 30 08:13:25 PDT 2026; root:AppleImage4-374-17888/AppleImage4/RELEASE_ARM64
    calling mpo_policy_init for AppleImage4
    Security policy loaded: AppleImage4 hooks (AppleImage4)
    AppleImage4: no legacy blob present
    AppleImage4: magazine[pdmg]: failed to read nonce slot data: 2     <- last saved log line

First-pass OCR corrections (mandatory zoom+string audit caught them again):
- "B4 MAC policy init" is **04 MAC policy init** (B/0 class trap; the stage label table lives in the image
  next to "01 IOKit init": 01/02/03/yoga-early-usb-debug/04 MAC policy init/05 Static trust cache/06/07).
- "[apfs]:disk0p2: magic/signature(): Failed to read nonce slot data: 2" is
  "**AppleImage4: magazine[cptrx1|clr|pdmg]: failed to read nonce slot data: 2**" (template at file
  5167547 `magazine[%s]: failed to read nonce slot data: %d`). No "[apfs]"/"disk0p" strings exist in the
  booted image; the first pass confabulated a familiar APFS line.
- Timestamps were [16.609...] not [0.097...]; "slot count: 108" not 100; "BNW subsystem" is "BANK subsystem".

Boot milestone facts (device): the v4 site (IODTGetICellCounts NULL) is GONE; the whole PE_init_iokit
window completed (label 01 passed, 02/03 passed, kext start() done) and XNU is now inside `bsd_init`'s
kernel_bootstrap chain at label **04 MAC policy init** (`mac_policy_init`, startup.c after the kext
bootstrap): OSLog/bank/telemetry/firehose init, serial KDP, IONVRAM (our CHRP nvram-proxy in ADT parses:
bankSize 0x2000, commonPartition 0x30/0x600), vm threads, then the MAC policy loop reaches AppleImage4
("calling mpo_policy_init for AppleImage4" / "Security policy loaded: AppleImage4 hooks"). A1 (kernel
console + DarwinBoot handoff + boot past IOKit bootstrap) = FULLY ACHIEVED.

Panic facts (host+device): direct `panic()`, NOT a data abort (consistent with no esr/far line: that row of
the native-panic-live-esr patch only prints for exception-driven panics). Reason template lives in the
in-image image4r code at file offset 5161886 (`panic: non-sensical crypto hash method: %s`), inside the
same string neighborhood as `crypto-hash-method`, `sha1`, `sha2-384`, `panic: invalid secure boot state:
%#x`, `panic: IOAESAccelerator`, and the nonce-magazine templates (AppleImage4 extension banner
`@(#)PROGRAM:Image4 PROJECT:AppleImage4-374` at 5085996). The `%s` renders empty => the property was
ABSENT, not wrong-valued. The nonce-magazine "failed to read nonce slot data: 2" lines are warnings
(ENOENT: no prior nonce state in our volatile NVRAM proxy), same neighborhood, not the trigger.

Mechanism (root cause ③, board-data level): image4r (linked inside the prelinked AppleImage4 MAC policy)
initializes during/after its `mpo_policy_init` and requires the device-tree property
`crypto-hash-method` ("sha2-384"/"sha1"); our ADT /chosen did not carry it -> panic. Kit precedent:
the kit's own macOS boot fixtures always set it in /chosen (scripts/qemu-entry/make-dt.py
`--crypto-hash-method sha2-384`; used by probe-darwinboot-xnu/probe-keybag-bypass/probe-native-legacy-display
and ~8 more probe scripts) — baseline-carried [B] evidence for the fix; device verification pending v6.

Fix (board): board.toml new `[adt.chosen.string] crypto-hash-method = "sha2-384"` (kit devicetree.generate
typed-property path, lines 397-403). Repack WITHOUT rebuild: bundle v6 = esp-2026-12-28 — kernel unchanged
86af8ff0 (both variants), EFI/blob/toml unchanged; ADT pair a24a3b3e.../a53b3d55... (16,552->16,600 and
16,460->16,508 B; +48 B = the inserted property; strings confirm crypto-hash-method + sha2-384 present).
Next-round expectation: boot past stage 04 to 05 Static trust cache/06 page-table finalize, toward
bsd_init completion + mountroot (root-mount failure there remains expected pre-A2 given the unconfigured
owner/trust-cache chain).

# ADDENDUM 5 (2026-12-28, v6 device round): root cause ③ PROVEN on device (MAC stage crossed, first panic sits in `09 BSD entry`); new site root cause ④ = linker branch veneers swallowed by __LINKEDIT

Photo: evidence/raw/R2_V6_PLAIN_PANIC_2026-12-28.jpeg sha256
`359cd8ed4989b358473801c1801a8b04bc8c73fb00dfa1f65025f71d9080f5d8` (4096x3072; right-edge band cropped to
recover the full hex tails, left+right crops overlapped and cross-checked). [plain] entry, bundle v6
(esp-2026-12-28, kernel 86af8ff0 + crypto-hash-method ADT).

Transcription (host-checked against the booted image; line-level `grep -abo` membership, hex read across two
overlapping crops):

    Kext com.apple.iokit.IOSkywalkFamily start failed (result 0x8e00015c).        (screen top, oldest visible;
    ... several Kext-load/dependency lines above the panic header, templates present:
    "Kext %s start failed (result 0x%x)." / "Kext %s failed to load (0x%x)." / "Dependency %s of kext %s failed to load.")
    XNU PANIC
    09 BSD entry
    Kernel instruction fetch abort at pc 0xfffffff00f14c024, lr 0xfffffff00c3260d8 (saved state: 0xfffffffbbf94930)
      esr 0x000000000860000f far 0xfffffff00f14c024 sp 0xfffffffbbf94660 spsr 0x00000000040401204
      x0: 0xfffffff86d6c2e00  x1: 0xfffffff00c9965e0  x2: 0x000000000000040?  x3: 0x0000000000001044
      x4: 0xfffffff86d505b40  x5: 0xfffffff007e3ef4?  x6: 0x000000000000073  x7: 0
      x8: 0x00000000000003f0  ...

ESR 0x8600000f: EC=0x21 **instruction abort at the current EL**, DFSC=0b001111 = **level 3 permission fault**
(far == pc: fetch of a NON-EXECUTABLE mapped page; the page is __LINKEDIT - see below). sp+0x2d0 = saved
state: frame VALID again. "09 BSD entry" = the kernel reached bsd_init (yoga stage label table in-image:
01/02/03/04/05/06/07 ... 09 BSD entry at file 2027331).

Symbolization (host, scripts/symbolize-fileset.py on the booted 86af8ff0 image):
- lr 0xfffffff00c3260d8 = `__ZNK9NativeAES9MetaClass5allocEv + 0x34` (com.apple.kernel; SoftwareAES
  board archive, drivers/SoftwareAES/NativeAES.cpp OSDeclareDefaultStructors).
- x1 = 0xfffffff00c9965e0 = `__ZN9NativeAES10gMetaClassE` (exact, +0) and x5 = `__ZTV7OSArray+0x1e8`:
  the alloc() path is exactly the OSDeclareDefaultStructors generated body.
- pc 0xfffffff00f14c024 falls INSIDE the outer `__LINKEDIT` segment (vm 0xfffffff00cd40000 size 0x262c000,
  initprot read-only) -> instruction FETCH on a non-executable page -> ESR 0x8600000f.

Mechanism (root cause ④, host-closed code+data+device): inside alloc() the call
`__ZN16IOAESAcceleratorC2EPK11OSMetaClass` is an ARM64_RELOC_BRANCH26 against the board binder's
`.set` ABSOLUTE pin (0xfffffff00a9d4024). ld64 cannot emit a direct B to an extern-absolute beyond the
immediate's reach from its (pre-merge) placement, so it routed the call through a linker **branch veneer**
in a stub island - and the kit's prelink merge later GREW __LINKEDIT over exactly that island
(the u64 0xfffffff00f14c024 occurs ZERO times in the whole file: the address only exists as a branch
immediate). A whole-image scan (every B/BL inside __TEXT_EXEC whose target lands outside an executable
segment) found 13 sites: 6 NativeAES calls (C2 x5, D2 x1 -> the swallowed veneers) plus 7 com.apple.kec.Libm
sites of the same family (Libm's original link veneer islands also overwritten). This is why v2/v3 never hit
it: postModLoad died earlier; v5 never instantiated NativeAES (no AES provider in the [plain] path before
the storage stack came up at bsd entry).

Fix (board binder, root cause ④): scripts/build-acer-sfa14-11-software-aes-bindings.py now inspects
NativeAES.o relocations: every pin referenced via ARM64_RELOC_BRANCH26 (C2/D2 on this build) is emitted as a
self-contained **jump thunk** in `__TEXT_EXEC,__text` (movz/movk x16 + br x16, no relocations, target baked
from the same profile-locked derivation); address-only pins (gMetaClass etc.) stay `.set` absolute. Upstream
report candidate #5: the kit's prelink merge grows __LINKEDIT over linker/Libm veneer islands - any board
linking absolute pins (the kit fallback binder path does the same) can dangle branches this way.

Verification (host, new kernel): scan re-run -> NativeAES dangling sites 0 (the 7 Libm-family sites remain:
Apple-fragment internals, not our binder's fault; they are not on the bsd_init path so far). Direct decode of
the 6 sites: all `bl` to in-image thunks at 0xc3282e0/0xc3282f4, thunk heads decode to `movz x16,#0x4024;
movk #0xa9d4,lsl16; movk #0xfff0,lsl32; movk #0xffff,lsl48; br x16` = target 0xfffffff00a9d4024 exactly;
nm shows both the new S symbols (0xc3282e0 etc.) and the fragment T symbols (0xa9d4024).
Bundle v7 = esp-2026-12-28b: kernel 36e7c6a7e65157781fdbf29fa6c62859110c1e549a6eefb66f56a78f574aa5ca
(both variants), ADT pair 5cefa163/3669a66d (regenerated; random-seed differs by design), EFI/blob/toml unchanged.
Next-round expectation: the storage stack at bsd entry survives NativeAES instantiation (KAYT runs!), then
root-mount behavior (apfs over the packed RAMDisk / or the expected pre-A2 failure), or the Libm-family
latent sites if something reaches them (they would be a follow-up: Apple fragment fixups, not board data).

# ADDENDUM 6 (2026-12-28, v7 plain round): root cause ④ PROVEN gone on device — NO PANIC; boot reaches the mountroot wait window; storage bootstrap cascade = duplicate classes vs embedded __kernel__

Photo: evidence/raw/R2_V7_PLAIN_END_2026-12-28.jpeg sha256
`51ad8bcf7610d49fecd7597db93bc9c4e42bc34e7683dec348a88159f91d8d22` (4096x3072; 7 full-width horizontal
crops; every interpreted line `grep -abo` string-audited against the booted 36e7c6a7 image). [plain]
entry, bundle v7 (esp-2026-12-28b).

Screen facts (chronological bottom = newest; IOReport tick timestamps ~[852810737] = tens of seconds of
running bsd):
- NativeAES instantiation point PAST: no panic header anywhere on screen; the AES construction site of
  v6 (alloc+0x34 bl into __LINKEDIT) is gone -> root cause ④ device-proven fixed (thunks work).
- The screen is a runtime-kext bootstrap cascade, all lines template-verified in-image:
  "Kext %s start failed (result 0x%x)." / "Failed to load kext %s (error 0x%x)." /
  "Dependency %s of kext %s failed to load." / "removeKext() called for %s, only supported on embedded
  for DriverKit dexts" / "OSMetaClass: Kext %s class %s is a duplicate;kext %s already has a class by
  that name." / "Couldn't alloc class \"%s\"." / "Waiting on %s" next to "Waiting for matching to
  complete" and "Waiting for boot volume with UUID %s" (root-wait machinery).
- Cascade root line (repeats): "OSMetaClass: Kext com.apple.iokit.IOStorageFamily class
  IOBlockStorageDevice is a duplicate;kext __kernel__ already has a class by that name." followed by
  "Kext com.apple.iokit.IOStorageFamily did not start (return code 0xdc00400a)." - the runtime
  bootstrap of IOStorageFamily collides with the classes already EMBEDDED in the merged base kernel
  (modern-XNU built-in storage reality; the same built-in fact the v2 round recorded for skywalk).
  Collateral (0xdc000017/0xdc000015): com.apple.filesystems.apfs, AppleARMPlatform, IOUSBHostFamily,
  IOUSBMassStorageDriver; class alloc failures for AppleARMBootPerf/AppleARMSFRManifest/
  AppleDiskImagesController/AppleSystemPolicy/EndpointSecurityDriver/IOBluetoothHCIController/
  IOTimeSyncRootService/AppleUSBHostResources(TypeC)/IOUSBMassStorageResource/com_apple_filesystems_apfs.
- Root-wait line (last big one): "Waiting on <dict ID=\"0\"><key>IOProviderClass</key><string
  ID=\"1\">IOMedia</string><key>Content</key><string ID=\"2\">Apple_HFS</string></dict...>" = the
  boot-volume match machinery waiting for an IOMedia personality; [plain] has no PackedRAMDisk, so this
  WAIT/retry storm is exactly the expected pre-A2 terminal state (runbook: failure after A1/A2 =
  expected). Image4r line now shows "magazine[zinel]: magazine write failed; may be expected: 30"
  (warning class, template at 5160664; magazine names rotate: cptrx1/clr/pdmg/zinel across rounds).
- IONVRAM late writes: "IONVRAMCHRPHandler.cpp: serializeVariables:633 - No _nvramController" and
  ":928 - serializeVariables failed, ret=0xe00002d8" (templates at 2962948/2964168) = our volatile
  nvram-proxy has no writable controller - benign at this stage, follow-up for persistence.

Transcription correction to ADDENDUM 5 (mandatory honesty line): in the v6 photo pass the OSKext result
codes were read as "0x8e00040a/0x8e00015c"; the v7 crops of the SAME kext lines prove the code family is
**0xdc00400a / 0xdc000017 / 0xdc000015** (0xDCxxxxxx = kOSKextReturn domain). The duplicate-class line
in ADDENDUM 5 likewise read "text_kernel" where v7's sharper crop shows "kext __kernel__".

Next (this round's queue): seed-entry boot on the same v7 bundle for the A2/D4 identity closure
(host value 7028d78a...9dd43ab unchanged). Deeper questions OPENED by this screen (next-queue material,
[S]/[H] level notes): (a) why does the runtime path try to bootstrap IOStorageFamily/apfs at all when
they are prelinked roots - did their bootstrap in PE_init_iokit fail silently (watch the [IOStorage
bootstrap] line seen in the v6 screen), and does the RamBlock channel-A/B design (NativeRamBlock ->
IOBlockStorageDriver -> IOMedia -> apfs personality on RAM media) require suppressing this runtime
reload; (b) "Content Apple_HFS" boot-volume personality vs our APFS-in-RAMDisk seed layout - which
personality does the kit's seed window expect to match.

# ADDENDUM 7 (2026-12-28, v8 seed round): A2/D4 CLOSED - kernel-computed seed identity == host identity, character-for-character on screen

Photo: evidence/raw/R2_V8_SEED_END_2026-12-28.jpeg sha256
`131bfa07d0a3d14c583381b04882df427e0c53ee981b077bbb83071c26b5ba01` (8192x6144 original from Downloads,
hashed into evidence/raw BEFORE analysis this time; companion menu photo of the v7 seed round
evidence/raw/R2_V7_SEED_MENU_2026-12-28.jpg sha 340cf5c7b93101a0374392bc72b20d0a3a4f4a81fa9856c67cafdbec51756db3).
[seed] entry, bundle v8 (esp-2026-12-28c, kernel ada63a90, toml ceac3981 carrying nrb-identity=1 for the
seed entry only). Read via full-width horizontal bands (8000 px) + 2x zoom on the NRB line in LEFT and
RIGHT halves with an overlapping seam.

Decisive line (one line, wrapped across two zoom crops with 6+ chars of overlap):

    Waiting on <dict ID="0"><key>IOProviderClass</key><string ID="1">IOMedia</string><key>Content</key><string ID="2">Apple_HFS</string></dict>
    NRB seed_sha256=7028d78a01fcd65ac4b7d22e18313136be67d2d2914ef3e7f7565ed6e9dd43ab bytes=33554432 sparse=1 resident=29556736 released=<garbage, see below>

- Left half: `7028d78a01fcd65ac4b7d22e18313136be67d2d2914ef3e7f75`; right half: `7f7565ed6e9dd43ab` -
  seam overlaps "7f75". Host value for the bundle's scratch-data.img (unchanged since esp-2026-12-27):
  `7028d78a01fcd65ac4b7d22e18313136be67d2d2914ef3e7f7565ed6e9dd43ab` => **EQUAL, 64/64 characters**.
  bytes=33554432 (= 32 MiB logical, matches the host probe logical size); sparse=1 (big-sparse import path);
  resident=29556736 = 7216 pages x 4096 (matches the S2b-era runtime blob page count family).
  => **A2/D4 two-sided same-boot identity closure ACHIEVED on device.**
- released= prints garbage (10004509558728294400): device-patch type bug, mine - the global is
  `volatile uint32_t` (NativeRamBlock.cpp:38) and my patch passed %llu + extern uint64_t => varargs
  misread. True value 0 (no boot-payload-release arg). Patch fixed on disk (uint32_t + %u, dry-run clean);
  takes effect at the next kernel build; NO bundle rebuild needed for A2 (identity fields above are
  correctly typed and unaffected).
- New device facts on this screen: after the root wait, "[System Event] ... [Subsystem: nvram] [Event: write]
  boot-picker-bringup-reason as data with size 18" (template at file 987312/2997850) = the OSX-arm64
  IOSetRecoveryBoot(BSD_BOOTFAIL_MEDIA_MISSING) branch of IOKitBSDInit actually ran (consistent with the
  60 s waitForService timeout and the stopped scrolling); cascade codes FINALLY settled at full res:
  0xdc00400a (did not start / start failed), 0xdc008015 (kext failed to load family), 0xdc008017, 0xdc000015 -
  ALL earlier "0x8e..." readings were low-res misreads, and the thumbnail's second
  "Waiting on ... Apple_EXT2" line does NOT exist (Apple_EXT2 absent from source and image - a confabulated
  line caught by the full-width band audit; single Waiting line = Apple_HFS).
- NativeRamBlock instantiation path (host [S]): CONFIG_XNU_NATIVE_RAM_BLOCK=y (defconfig L67) + kit
  KernelConfigTables personality IOProviderClass=IOResources IOResourceMatch=IOBSD IOProbeScore=1000;
  the screen proves start() COMPLETED with the packed seed (ready=1 implied by the printed identity).
  Root still never mounts because IOStorageFamily/IOBlockStorageDriver runtime bootstrap collides with the
  embedded classes (ADDENDUM 6) - the O1-O4/adapter question stands, now REFRAMED: the seed disk IS alive
  in-kernel; what is missing is media publication (IOBlockStorageDriver/IOMedia) above it given the
  duplicate-class cascade.

Transcription discipline note: every claim here comes from the 8192x6144 original; the chat thumbnails of
the SAME round produced three misreads (0x8e..., Apple_EXT2, resident=229376 vs 29556736) - archived as
evidence that downscaled previews must never feed the record.

# ADDENDUM 8 (2026-12-28, host): storage semantics CLOSED - the duplicate class is OURS, the canonical fix is the kit's own RamBlock bindings

No new board round needed for this one; everything below is host evidence against the booted v8 image.

## Error family fully decoded (fixes our own sub-domain arithmetic)

err_system(0x37)=0xdc000000 and err_sub(x)=x<<14 (NOT <<16; libsyscall/mach/err_libkern.sub +
OSReturn.h/OSKextLib.h). So the settled v7/v8 codes decode exactly:
  0xdc00400a = kOSMetaClassDuplicateClass   (sub 1 = 0x4000, code 10)
  0xdc008015 = kOSKextReturnDependencyLoadFailed (sub 2 = 0x8000, code 0x15)
  0xdc008017 = kOSKextReturnStartStopFailed      (sub 2, code 0x17)
  0xdc000015 = NO such code (sub 0 has only code 1) - that band reading of ours was a mis-decode
  of 0x8015; the on-screen family is {0xdc00400a, 0xdc008015, 0xdc008017}.

## The cascade, closed at source level

1. Our booted image PRELINK_INFO maps 91 kexts, com.apple.iokit.IOStorageFamily among them
   (vm 0xfffffff007b34120, size 0x38b5e, kmod info present, OSBundleRequired=Local-Root), together
   with apfs, hfs, DiskImages(+UDIF/KernelBacked), IOSCSIBlockCommandsDevice, IOUSBMassStorageDriver.
   So there is no "runtime reload of a missing kext" - it is the START of an already-mapped
   prelinked kext that fails.
2. The failure is a name collision against OUR kernel: scripts/build-s2b-staging.py (our provider,
   lines 136-163) deliberately compiles refer/IOStorageFamily/IOBlockStorageDevice.cpp (unmodified
   Darwin 23 public source) into libRamBlock.a; baseline.sh:759 force_loads that archive into
   __kernel__ (non-virtio branch). Both sides therefore define class IOBlockStorageDevice.
3. OSMetaClass.cpp:895-911: on XNU_TARGET_OS_OSX (this profile) a duplicate is LOGGED and
   result=kOSMetaClassDuplicateClass; the registering kext's whole class list ROLLS BACK
   ("Bail if we didn't go through the entire list"). __kernel__ registered first, so IOStorageFamily
   loses everything: IOStorage/IOMedia/IOBlockStorageDriver/all schemes/IOMediaBSDClient never
   exist. Dependents then die with 0x8015/0x8017. No IOMedia is ever published => the root-wait
   dict can never match. IOSetRecoveryBoot at the 60 s timeout (nvram write, ADDENDUM 7) ends it.
   The NativeRamBlock class itself survives (it is __kernel__-owned) - that is why the A2 NRB line
   printed while root stayed unsatisfiable.
4. The catalog side is fine: IOStorageFamily's personalities ARE in PRELINK_INFO
   (IOBlockStorageDriver provider=IOBlockStorageDevice, GPT/Apple/FDisk schemes on IOMedia,
   IOMediaBSDClient at score 30000). If the kext starts, IOBlockStorageDriver attaches to our
   NativeRamBlock, media publishes, /dev nodes appear. Nothing else is missing above the seed.

## Seed blob truth (new [W] fact about our own initrd)

scratch-data.img is the kit DBRDISK1 packed format (drivers/RamBlock/SparseDisk.h: magic, ver 1,
4096-block, 9 extents, logical 33554432). Expanded on the host, the 32 MiB LOGICAL disk is a
FAT32 superfloppy containing a Windows boot-manager ESP copy (BOOTMGFW.EFI, BCD, FONTS, 24 language
dirs) - the S2b round's staged window came from the board's internal disk ESP. hdiutil rejects it
(not UDIF). Consequence: this seed is identity material (A2/D4 - closed), it can NEVER satisfy
Content=Apple_HFS; "RamBlock root" (defconfig R2 goal) needs a root-appropriate seed or a
different root decision - open board decision, not a defect.

## Decision: adopt the canonical kit RamBlock binding (drop our embedded IOBlockStorageDevice.o)

scripts/build-virtio-mmio-bindings.py --component RamBlock is the kit's canonical path ("Bind the
concrete block driver to the qualified original ordinary iOS class", accepts NativeRamBlock
directly): NativeRamBlock.o keeps IOBlockStorageDevice imports UNDEFINED, an original-bindings.S
(.globl+.set absolute vmaddrs: methods, ctor C2, D2, gMetaClass, __ZTV) satisfies the link, and the
archive = NativeRamBlock.o + original-bindings.o with NO embedded family copy. Then IOStorageFamily
starts normally, registers the whole family, its own personality binds IOBlockStorageDriver to our
device, and IOMedia/BSD clients exist. dizi-rchen14b device record proves this exact route boots
("NativeRamBlock bindings, KDK-free bindings", RamBlock seed served, launchd, Data mount).
Our board provider must merge that pattern: keep rbwin/rbdesc/RamBlockWindows/sha256 members,
replace IOBlockStorageDevice.o with original-bindings.o.

## Blocker for v9 (honest): the address table is NOT in our tree

bindings come from build/storage-abi/interface-audit.json, which audit-storage-interface.py produces
only against its pinned qualification chain (candidate build/xnu-prelink/native-apfs-load-positive
.macho+.json, original_sha256 f18b4df8... = the 24A446 iOS chain, plus gdb-stop live snapshots) -
none of it exists in our tree, and the pins are 24A446-specific, not 26C5035r. Two host routes:
(a) reproduce the kit candidate pipeline against our pinned 26C5035r kernelcache
(out/ipsw/26C5035r/kernelcache.decompressed exists on the host) - kit-qualification shape work;
(b) board-side derivation from OUR booted image, same precedent as our AES pins: locate the class
vtable inside the kext __DATA_CONST by structure scan (16-byte head + 190 in-range pointers; the
Darwin-23 refer source gives the slot order and 14 pure-virtual positions) and match the few
non-virtual direct-call imports (super::start etc.) by code-identity against our own refer compile.
Both are deterministic host work; (b) is board-level and stays [W]-marked until the v9 screen shows
the cascade lines GONE (same proof shape as root causes 1-4).

## Method negatives recorded (see NEGATIVE_RESULTS entry 19)

- The merged bundle's per-kext Mach-O LC_SYMTAB is NOT usable for address recovery (symoff/stroff
  bases give ASCII garbage in every candidate base; the module's 1477-entry table contains no
  IOBlockStorageDevice name; the outer image has no LC_SYMTAB at all). Do not plan symbol-table
  based bindings against the bundle; scan by structure/code identity.

# ADDENDUM 9 (2026-12-28, host+build): storage bindings IMPLEMENTED - bundle v9 (kernel 2fd54a5a)

Resolution of the ADDENDUM 8 blocker, better than both planned routes. The structural-scan
route was tried and abandoned (the merged bundle's per-kext symtab is garbage - already
NEGATIVE_RESULTS 19 - and the vtable chain layout in the collection defeated run matching;
the Darwin-23 code-identity route also failed honestly: only 1/43 function bodies of the
shipped 27.3 binary match the public Darwin 23 source - Apple's binary moved on, which is
exactly why the kit audit pins original_executable_sha256).

Decisive fact (host [S], from the OS profile itself): profiles/os/macos-27.3-26C5035r/profile.toml
lines 38-39 - "mac17j keeps full symbol tables on the kernel and every kext, so the prelink
map is built from names". The ORIGINAL pinned kernelcache (out/ipsw/26C5035r/kernelcache.decompressed,
sha d1003b51..., LC_FILESET_ENTRY format) contains per-kext Mach-O images with complete nlist
symbol tables: kits/XnuPrelink/kc_image.py reads them (that is what emit_prelink uses).

scripts/build-s2b-staging.py step 3 rewritten (board provider, all checks hard-fail):
  - import set = the union of undefined IOBlockStorageDevice symbols of the real compiled
    objects + __ZTV (43 names);
  - every name resolved in the ORIGINAL kext symtab (exact mangled match);
  - rebased to the last prelinked layout image (IOStorageFamily _PrelinkExecutableLoadAddr
    vs fileset entry vm; delta 0x1f000000000) and every pin verified to land inside a mapped
    bundle segment;
  - every FUNCTION pin additionally verified byte-identical (64 B) between the original kc
    and the booted-layout image (Apple's own code, unmodified);
  - pins our objects BRANCH26-call (exactly 2: the C2 and D2 ctors/dtor path) are emitted as
    self-contained movz/movk+br jump thunks in __TEXT_EXEC (root-cause-4 pattern); address
    pins (gMetaClass 0xfffffff00cc75220, __ZTV 0xfffffff00891cb70, all vtable method pins)
    stay absolute .set;
  - archive now: NativeRamBlock sha256 rbdesc rbwin RamBlockWindows original-storage-bindings
    (NO embedded IOBlockStorageDevice.o) => __kernel__ no longer registers a duplicate class,
    IOStorageFamily's kmod start must succeed and the whole media chain (IOBlockStorageDriver
    personality -> IOMedia -> schemes -> IOMediaBSDClient) comes from Apple's own kext.
Provenance record: tree/build/ram-block/storage-bindings.json (+ evidence/build/
original-storage-bindings-audit-2026-12-28.json for the standalone derivation).

Build: ./unixnu build kernel -D ../Macos -> kernel.macho sha256
2fd54a5ac6cd6a4e50bc426462122d86463f773e026f2e61f1c8c4f7085acc69 (both variants equal,
as in v8). The round-63 released=%u instrumentation-patch fix is in this image (host-verified:
'released=%u' present at file 2998795, 'released=%llu' absent), and the NRB format string
is present at 2998741. Bundle v9 = out/acer-sfa14-11/esp-2026-12-28d (manifest host-verified;
blob 7faf0a89 unchanged => host seed identity 7028d78a...9dd43ab unchanged; toml ceac3981
unchanged - still the v8 seed entry with nrb-identity=1).

Expected v9 device facts (the single variable is the binding change):
  [plain]: the duplicate-class lines and the 0xdc00400a/0xdc008015/0xdc008017 dependency
    cascade must be GONE; boot still ends in the root-wait Waiting line (no seed = expected).
  [seed]: cascade gone AND the NRB identity line still prints (start now runs against Apple's
    own IOBlockStorageDevice implementation); media publication above the seed should be alive
    (IOBlockStorageDriver attaches to our NativeRamBlock; whole-disk IOMedia on the 32 MiB
    FAT32 window). Root-wait still unsatisfied (Content=Apple_HFS vs FAT32 media) - expected;
    the explicit root-mount attempt (root= boot-arg, expected terminal 'mount rejected') is a
    deliberate v10 variable, not mixed into this round.

# ADDENDUM 10 (2026-12-29, v9 board round): the duplicate-class cascade is DEVICE-PROVEN GONE;
# new root cause (5) = arm64e PAC failure on RAW vtable slots - same family as root cause (4)

Photos (hashed BEFORE analysis): evidence/raw/R2_V9_PLAIN_PANIC_2026-12-29.jpg sha
12c15b5a3bf4d96e05c982b279d67be246fd1406a542de11d46decf32d3184e7 and
evidence/raw/R2_V9_SEED_PANIC_2026-12-29.jpg sha f365a1473dad0fddce03854004bb124063f1f9c13c7ac7f986f366723109fe52
(both 4096x3072 from Downloads; order as presented: 1=[plain], 2=[seed]).

Both rounds end at the IDENTICAL panic site (full-res band audit; the chat thumbnails'
esr readings 0x86000000/0x8000000072000000 were low-res misreads - the real value in BOTH
rounds is esr 0x0000000072000000, EC=0x1C = PAC exception):

    XNU PANIC
    PAC failure from kernel with IA key while branching to x8 at pc 0xfffffff00c213e98,
      lr 0xfffffff00c213e6c (saved state: 0xfffffffafade14970 plain / 0xfffffff5ad89c970 seed)
    esr 0x0000000072000000 far 0xfffffff97cba5000 (plain) / 0xfffffff94b4e17000 (seed)
      sp 0xfffffff9a6de14600 / 0xfffffff5ad85c600 spsr 0x60400204
    x8: 0xfffffff00aeb5d60 (both)      x9: 0x0000000080000001

Symbolized against the booted v9 image (scripts/symbolize-fileset.py, 215,894 defined fileset
symbols):
    pc 0xfffffff00c213e98  = __ZN9IOService15probeCandidatesEP12OSOrderedSet + 0xaa0  (kernel)
    lr 0xfffffff00c213e6c  = same function + 0xa74
    x8 0xfffffff00aeb5d60  = __ZN20IOBlockStorageDevice4initEP12OSDictionary EXACTLY -
      which is precisely our v9 binding pin for IOBlockStorageDevice::init (storage-bindings.json).
So IOKit's probe machinery made an authenticated virtual dispatch (BRAA x8,x9; x9=0x80000001
modifier) THROUGH OUR DRIVER'S VTABLE and x8 held our raw unsigned pin.

The cascade itself is gone - device-proven by what now SUCCEEDS at the end of both screens:
"com.apple.AppleFSCompressionTypeDataless kmod start"; "AppleARMPlatform start() - built pmu
wearmanager's PM tree in getArmHardwareSupport()"; "AppleCredentialManager: startImpl ...
returning EEI32 -> true"; "CoreAnalyticsHub start ... functions ok ... start completed";
"srrsize register subsystem strings set subsystem 8 strings"; "sbhint: saw 36 MB total pool
size (66/225 split)"; "idle: all workgroup initialization selected"; "dli_init: All the
created dli kernel threads have been scheduled at least once. Proceeding." - in v7 these
kexts died with 0x8015/0x8017 dependency failures; here AppleARMPlatform and friends start,
and no duplicate-class/"did not start" line appears. IOStorageFamily's classes register;
probe reaches our NativeRamBlock - and then dies on authentication, BEFORE bsd_init's
storage attach and long before the root-wait (so no NRB line this round, and no media
publication claim yet).

Host mechanism proof: 35 relocation slots inside __ZTV14NativeRamBlock of our compiled
NativeRamBlock.o reference IOBlockStorageDevice pin symbols directly (slot-index analysis,
same method as the kit storage audit). With extern-absolute .set pins, ld64 fills those
__DATA_CONST slots with RAW kext addresses; arm64e IOKit virtual dispatch authenticates
them with the IA key -> PAC fault. Root cause (4) already taught that extern-absolute pins
must not be branch targets; root cause (5) extends the rule: they must not be VTABLE SLOT
values either. Fix (same proven pattern as the AES thunks, which authenticated fine on
v7/v8): every FUNCTION pin becomes a kernel-local movz/movk+br jump thunk so ld64 emits
proper AUTH entries; only true data pins (gMetaClass, __ZTV20IOBlockStorageDevice) stay
.set. Provider updated accordingly (thunked_pins now = all 41 function pins).

Known latent same-family hazard (recorded, deliberately NOT touched this round): the AES
binder still .set-pins IOAESAccelerator symbols referenced from NativeAES vtable slots
(it only thunked the two branch-referenced ones); if IOKit ever virtual-dispatches an
unimplemented IOAESAccelerator slot, it will PAC-fault the same way. One-variable rule.

Bundle v10 = out/acer-sfa14-11/esp-2026-12-29 (kernel rebuilt with all-function-pin thunks;
blob/toml unchanged; seed identity expectation unchanged).

# ADDENDUM 11 (2026-12-29, v10 board rounds): root cause (5) is DEVICE-PROVEN FIXED;
# new root cause (6) = TARGET_OS_OSX vtable drift between our compiled class and the
# 27.3 binary IOStorageFamily kext - qualified, gate scripted, bundle v11 built

Photos (hashed BEFORE analysis): evidence/raw/R2_V10_PLAIN_END_2026-12-29.jpg sha
3646b9329708ad555bdd506e248f6b84c098b032d41aa028e58eb23fdd8227b3 and
evidence/raw/R2_V10_SEED_PANIC_2026-12-29.jpg sha f34c4506e2e0306d62ccd8567f99435172b3cd070394ed56c84663654824dffc
(both 4096x3072; order as presented: plain first, seed second). Bundle = esp-2026-12-29
(kernel 0fc57a29, 41 function-pin thunks + 2 data pins).

PLAIN [W-device]: deepest boot of the whole port. No panic. Scroll stops after
AppleCredentialManager (startImpl KEI returning true), CoreAnalyticsHub (start completed),
ktriage subsystem 8, mbinit 96 MB pool, "New aio workqueue implementation selected",
dli_init waiting/Proceeding. The v9 PAC failure at IOService::probeCandidates is GONE:
the thunk-signed vtable slots authenticate under IOKit's arm64e virtual dispatch.
Root cause (5) fix is device-proven. IOKit got far enough to ATTACH AND START
IOBlockStorageDriver on our NativeRamBlock (see seed).

SEED: TWO panics at one NEW site (early block + re-panic block after "monitor reset_tick"):
  panic: PAC failure from kernel with IA key while branching to x8 at
    pc 0xfffffff00aeb9808, lr 0xad9aa6300aeb97e4 (saved state 0xfffffbffb0c850 / re-panic
    dump: saved-state 0xaeb97e4, esr 0x0000000072000000 first block, 0x0000000072000800
    re-panic, far 0 re-panic=0xfffffff00aeb9808, spsr 0x60401204/0x60000204)
  first-block registers (full-res bands 900/1200/1500):
    x0 0xfffffff91e861c80 x1 0xfffffff88511ab38 x2 0x000000000002e1f6 x4 0 x5 0x57 x6 0x73
    x8 0x71b915f80c32ce48 x9 0xfffffff91e912408 x10 0x2e1f6 x11 0xfffffff00c941000 (_high_MutexSpin)
    x13 0x26f1e86d ; sp 0xfffffbffb0c4e0
  (the x8=0xfffffff0a9d42408/x9=7 reading from this morning's low-res crops was a misalignment
  artifact - withdrawn; the full-res x8 above is the one consistent with everything below)
Symbolized (symbolize-fileset on the booted v10 image):
  pc = __ZN20IOBlockStorageDriver11handleStartEP9IOService + 0x180 (kext)
  lr = same function + 0x15c, and lr carries IA residue (0xad9aa630_0aeb97e4): the FIRST
  authenticated blraa inside handleStart (at +0x158) SUCCEEDED and returned.
capstone disassembly of handleStart (file bytes, vm=fileoff+0xfffffff007004000):
  +0x138 ldr x16,[x0]; +0x144 autda x16,x17(this|0xcda1<<48)   vtable-pointer auth OK
  +0x148 mov x17,#0x6b0; +0x150 ldr x8,[vptr+0x6b0]; +0x154 movk x16,#0x93b7,lsl48; +0x158 blraa
      -> IOService::getProvider() (binary vtable vptr+0x6b0 == IOService::getProvider slot) OK
  +0x15c ldr x16,[x0]; +0x168 autda; +0x16c mov x17,#0x8f8; +0x174 ldr x8,[vptr+0x8f8]
  +0x178 add x1,x19,#0x118; +0x17c movk x16,#0xa1c8,lsl48; +0x180 blraa x8,x16  <- FAILED
Feed source ../UniXNU/out/feeds/IOStorageFamily-a4f5240a/IOBlockStorageDriver.cpp:1294-1301:
handleStart starts with  result = getProvider()->reportRemovability(&_removable);  and
this+0x118 is exactly the driver's _removable byte (x1 argument). In the 27.3 binary the
provider-side target slot __ZTV20IOBlockStorageDevice+0x908 (= vptr+0x8f8) is the
reportRemovability slot (feed header line 340; binary slot target is a pure-virtual stub).
x8 held 0x71b915f8_0c32ce48: a PAC-signed pointer whose base is EXACTLY
__ZN14NativeRamBlock18setWriteCacheStateEb (vm 0xfffffff00c32ce48) - which our v10 build
places at __ZTV14NativeRamBlock+0x908. So the kext asked our object for reportRemovability
and got a pointer signed for a different slot/type -> BPI PAC exception. The pointer was
genuinely signed (root cause 5 fix working); the SLOT INDEX is wrong because the layouts
drift.

Root cause (6) host audit, slot for slot:
  Pinned 27.3 kext __ZTV20IOBlockStorageDevice (326 slots; names via fileset symtab):
    vtable+0x8a8 doLockUnlockMedia, +0x8e8 reportLockability, +0x900 reportPollRequirements,
    +0x938 doDiscard  (all four NAMED in the binary)
  Our v10 __ZTV14NativeRamBlock (from image fixups): those four slots are ABSENT; everything
  from doSynchronizeCache onward is shifted -1/-2/-3/-4 (e.g. at vptr+0x8f8 = __ZTV+0x908
  ours holds setWriteCacheState where the binary class has the reportRemovability slot; our
  requestIdle pin sat at vtable+0x928 where the binary has +0x930).
  Why: the feed header IOBlockStorageDevice.h guards exactly four virtuals with
  '#if TARGET_OS_OSX' (lines 230, 293, 324, 412 = doLockUnlockMedia, reportLockability,
  reportPollRequirements, doDiscard; 8 mentions total = 4 guards + 4 endifs). Our kernel
  recipe compiles consumers with --target=arm64e-apple-ios27.0.0 (iOS triple), where
  TargetConditionals TARGET_OS_OSX = 0, so the four slots dropped from OUR class layout.
  Apple's IOStorageFamily binary for mac17j is a macOS build where TARGET_OS_OSX = 1.
  The feed's remaining (ungated) method order matches the binary slot-for-slot - the
  Big-Sur-era public headers DO describe this binary once the four gates are forced open.

Fix (bundle v11): scripts/prepare-storage-headers.py (kit) now QUALIFIES the copied
IOBlockStorageDevice.h - asserts exactly 4 '#if TARGET_OS_OSX' occurrences, rewrites them
'#if 1 /* qualified: macOS-built binary kext */', re-hashes the header into headers.json,
and records the qualification note. Rebuild: kernel 8b4f26ef...; storage-bindings.json now
47 pins / 45 kernel-local thunks / 2 data pins (the four new base-method pins resolve in the
pinned kext symtab and are byte-verified like the rest).
Permanent host gate: scripts/check-nrb-vtable.py compares our __ZTV14NativeRamBlock against
the pinned binary __ZTV20IOBlockStorageDevice slot-for-slot for vptr+0x890..0xa18 (50 slots;
each must be the same base method via pin/thunk or our same-named override) - PASS on v11.

Bundle v11 = out/acer-sfa14-11/esp-2026-12-29b: kernel.macho == kernel.plain.macho
8b4f26ef4ca12ce30ef07feb7501c17e5fcab8a40fe181c7340c2152859d4d27 (142,655,488);
ADT 6dfca78b... (16,600) / c96c390e... (16,508) (random-seed rotation, pairs differ every
repack); scratch-data.img 7faf0a89... unchanged; unixnu.toml ceac3981... unchanged.
Seed identity expectation unchanged (7028d78a...9dd43ab).

Same-family latent items (recorded, NOT touched this round): (1) the AES binder still
.set-pins IOAESAccelerator symbols referenced from NativeAES vtable slots; (2)
IOBlockStorageDriver.h (12 TARGET_OS_OSX mentions) and IOStorage.h (14) carry the same gate
family - any future subclass of those classes must be audited the same way.

# ADDENDUM 12 (2026-12-29, v11 board rounds): NO PANIC IN EITHER MODE - the
# storage/media chain is DEVICE-PROVEN END TO END (R2 storage milestone, option A)

Photos (hashed BEFORE analysis): evidence/raw/R2_V11_SEED_END_2026-12-29.jpg sha
0b339f244e30f3354f05ecfdb844ba296c0f1cf895b3625d74290ecdbbdbb091 and
evidence/raw/R2_V11_PLAIN_END_2026-12-29.jpg sha 4195cd2ec32ddc18da397eff79933e4b78bbda1f3aab0d0817930f265c082dc3
(4096x3072; the seed photo carries the NRB line and was presented first). Bundle =
esp-2026-12-29b (kernel 8b4f26ef, binary-ABI-qualified headers, 47 pins/45 thunks).

BOTH screens are the deepest non-panicking boots of the project. Zero XNU PANIC lines;
scroll ends at "...mbinit: done [96 MB total pool size, (64/32 split)]", "New aio
workqueue implementation selected", "dli_init: Waiting ...", "dli_init: All the created
dli kernel threads have been scheduled at least once, Proceeding." Root cause (6) fix is
device-proven: IOBlockStorageDriver::handleStart passed its reportRemovability blraa and
the driver attach/start completed.

SEED carries the whole chain:
  - root-wait dict printout (our nrb-root-wait-identity instrumentation):
    Waiting on <dict ID="0"><key>IOProviderClass</key><string ID="1">IOMedia</string>
    <key>Content</key><string ID="2">Apple_HFS</string></dict>
  - the NRB publication line, matching the host-side expected identity EXACTLY (blob
    unchanged since v2): NRB seed_sha256=7028d78a01fcd65ac4b7d22e18313136be67d2d2914ef3e7f7565ed6e9dd43ab
    bytes=33554432 sparse=1 resident=29556736 released=0
    (image template NRB seed_sha256=%s bytes=%llu sparse=%u resident=%llu released=%u at
    file 2998745; the released=%u fix from round 65 now displays a clean 0).
  - deeper than ever before: apfs_module_start:3369: load: com.apple.filesystems.apfs,
    v3200.60.7, apfs-3200.60.7, 2026-10-30 / apfs_module_start:3404: setting max link-id
    cache size to: 12 / ktriage_register_subsystem_strings: set subsystem 7 strings /
    AppleImage4 magazine lines (30) / nvram sync events ret=e00002d8 / ASP security policy
    loaded / apfs_sysctl_register:1328 done / ACM + AppleCredentialManager KEI started /
    CoreAnalyticsHub start completed / subsystem 8 strings.
Every transcribed line was host-audited as a member of the booted 8b4f26ef image
(seed_sha256 template 2998745, No _nvramController 2963303, NVRAMCHR 968503, magazine
strings 5167831/5160664, NVRAM pointer initialized 7298524, recovery key 7298588,
apfs_module_start 13777349, 2026-10-30 7345421, link-id cache 13777409, acm_root_pivot
124052880, getSEPEndpoint 3883039, aio workqueue 749806, functions with xnu 939660).
Low-res misreads retracted and corrected against full-res bands:
  "No jun CoreCreator!"          -> IONVRAMCHRHandler.cpp:serializeVariables:633 - No _nvramController
  "applearmvirtualcable ... 0x2d0" -> IONVRAMCHRHandler.cpp:sync:928 - serializeVariables failed, ret=0xe00002d8
  "MBR: No recovery key unit"    -> ASP: No recovery key set
  "skip attaching kdm to IOKernel legacy TZ mode" -> skip attaching fsw to lo0 using legacy TX model
  "getSEPDevice"                 -> getSEPEndpoint
PLAIN shows the same boot minus the NRB publication line (no seed boot-args, so no seed
store attach), proving the NRB seed publication is boot-mode-gated, not ambient.

R2 storage/media milestone (owner option A) is now [W]-device-proven: prelinked
IOStorageFamily starts, its IOBlockStorageDriver personality attaches AND starts on our
NativeRamBlock (handleStart authenticated), and NRB publishes the pinned seed media with
the host-known identity; released=0. The only remaining planned R2 storage item is the
explicit root= mount attempt (v12, next round). Six root causes closed; five device-proven
fixed across v4/v5/v6/v7/v10/v11 (v10 = fix of 5, v11 = fix of 6).

# ADDENDUM 13 (2026-12-29, v12 board rounds): rd=disk0 root-attempt - the ROOT PATH IS
# END-TO-END PROVEN ON DEVICE (owner option A closed): the kernel resolves its root device
# THROUGH OUR RAM-BLOCK STACK and attempts a real mount, rejected only by filesystem type

Photos (hashed BEFORE analysis): evidence/raw/R2_V12_PLAIN_END_2026-12-29.jpg sha
3d17907051c587617e90e6e2c76710b06bb9a91c6eb20fd997a692befccdf24c and
evidence/raw/R2_V12_SEED_ROOTATTEMPT_2026-12-29.jpg sha 9a80fa01dc6f2a444d80d18f8090b550f571ee56ceb6fc47f36d8ba3a343a251
(4096x3072; the archived seed photo's screen ends at "BSD root: disk0, major 1, minor 0";
the session chat render of the SAME round additionally shows the later scroll through the
init-failure tail, transcribed below and marked as such). Bundle = esp-2026-12-29c
(kernel UNCHANGED 8b4f26ef; only change: seed entry boot-args + ' rd=disk0').

PLAIN: identical to v11 plain (regression clean): zero panic, default Apple_HFS wait dict,
deepest alive terminal state.

SEED root-attempt chain (band-by-band, full resolution):
  Waiting on <dict ID="0"><key>IOProviderClass</key><string ID="1">IOService</string>
    <key>BSD_Name</key><string ID="2">disk0</string></dict>      <- rd=disk0 matching dict
  Got boot device = IOService:/IOResources/NativeRamBlock/IOBlockStorageDriver/Native Owned
    RAM block storage Media                                      <- ROOT DEVICE RESOLVED
    THROUGH OUR STACK (KCT-instantiated NativeRamBlock under IOResources, attached
    IOBlockStorageDriver, published media; media name built from our vendor/product
    strings - "Owned RAM block storage" present in the image at file 3032487)
  BSD root: disk0, major 1, minor 0
  vnode_create_internal: alias vnode (vid = 767051291) is in state of change (start/end)
  hfs_ValidateHFSPlusVolumeHeader: unknown Volume Signature : 0
  hfs_mount: hfs_mountfs returned error=22 for device unknown-dev       <- explicit HFS try
  apfs_vfsop_mountroot:3156: apfs: mountroot called!
  container_rootmount:2689: Can't find AppleAPFSMedia for devvp 0xfffffff6eeadb8c0 (root_device)
  apfs_vfsop_mount:2650: unable to root from devvp:0xfffffff6eeadb8c0 (root_device): 2
  apfs_vfsop_mountroot:3160: apfs: mountroot failed, error: 2
  apfs_mountroot failed: 2 / cannot mount root, errno = 19 / mount(8) failed   <- ENODEV
  (loop repeats: mount(9)/mount(10) failed, same dict printed again, and the NRB identity
   line re-prints at every pass: seed_sha256=7028d78a...9dd43ab bytes=33554432 sparse=1
   resident=29556736 released=0 - stable across all passes)
  container_remap[2669]: unable to remap IOBlockStorageDriver@0/1 to disk0 (already mapped
   with UUID)                                                     <- APFS kext engaged on our media
  After the root-wait window: IONVRAMCHRHandler serializeVariables ret=e00002d8 and the
   boot-picker-bringup-reason nvram write (known root-wait timeout behavior).
Init tail (from the chat render of the same round, low-res, membership-audited):
  initproc_exec: /sbin/launchd not executable! error 2 / cannot open /sbin/mount_apfs /
  cannot find init arg 0 error 2; init: failed to exec /sbin/mount_apfs -1 error 2;
  init: preinit failed! error code 2; init: failed, error = 2; "kernel trap 12 with
  interrupts disabled"; "Debug - arm_init crashed - reboot"; saved Panic log (1) box
  (pc/lr in the unsymbolized 0xc6-0xc7 gap; consequence of init failure, not a new cause).
  Image string members: with interrupts disabled 749047, not executable 2129673,
  init arg 14013795, preinit 763795, arm_init 447059.
All other quoted lines are members of the booted 8b4f26ef image (Got boot device 988263,
BSD root 987889, cannot mount root 743722, mount(%d) failed 987760, apfs mountroot 13874201/
13874260, devvp 13861518, AppleAPFSMedia 13776223, Volume Signature 9305568, hfs_mountfs
9298960, IOBSDNameMatching 13784567).

VERDICT: owner option A is fully satisfied on device. The root pipeline - IOFindBSDRoot
(rd=disk0 via IOBSDNameMatching) -> IOKit media resolution -> BSD device node (disk0) ->
VFS mount attempts (HFS then APFS) - runs end to end against our NativeRamBlock media, and
is stopped ONLY by the seed's FAT32 content having no mountable signature (errno 22/2/19
exactly as designed). The planned FAT-rejection proof is achieved. With v11 (chain alive,
media published, identity stable) and v12 (root path proven), the R2 kernel-on-board
mission - kernel boots, storage/media chain, seed identity closure (A2/D4), root semantics
- is COMPLETE. Known remaining same-family latent item (untouched): AES binder .set pins
referenced from NativeAES vtable slots; fix = same thunk pattern plus a vtable audit gate
if we proceed there.

# ADDENDUM 14 (2026-12-29, round 70 artifact): the AES binder's LAST same-family landmine
# found by host audit and defused - every function pin now a kernel-local thunk

Host audit against the shipped v12 kernel (before any board run): __ZTV9NativeAES slots
272..284 vs the pinned 27.3 binary __ZTV16IOAESAccelerator (285 slots; family virtuals at
272-284). Six slots resolve through chained entries to NativeAES overrides/pin thunks, but
EIGHT slots (277..284 = performAESQuantum, completeAESQuantum, performImmediateAES,
disableHardwareKey, createSpecialKeys, _queueLocked, _startCommand, _completeAES) held
RAW UNSIGNED qwords (0xfffffff00a9d5390 etc.) = the exact root-cause-(5) shape from v9:
extern-absolute .set pins dropped straight into vtable __DATA_CONST slots. Any IOKit
virtual dispatch to an un-overridden base method (corecrypto wrapping IOAESAccelerator
work-loop paths, callPlatformFunction users) would have BPI-panicked the same way
IOService::probeCandidates did in v9. It simply had not been exercised yet: the storage
fixes deepened boot past the AES consumers.

Fix (bundle v13 = esp-2026-12-29d): scripts/build-acer-sfa14-11-software-aes-bindings.py
now thunks EVERY function pin (21/22; only IOAESAccelerator::gMetaClass stays absolute
.set), identical to the device-proven storage pattern. bindings.json records
thunked_pins/absolute_data_pins. Kit header check: drivers/SoftwareAES/OriginalAESABI.h is
already binary-qualified (IOCryptoAccelerator chain, 13 family virtuals in binary order,
size static_asserts; NATIVE_AES_DARWIN26 only restyles getAlgorithmName - slot count
identical either way), so no header qualification was needed on this side.

Permanent gates (run against any built kernel.macho; both PASS on v13 2c5cd052):
  scripts/check-nrb-vtable.py  - 50 IOBlockStorageDevice slots aligned, storage side
  scripts/check-aes-vtable.py  - 13 IOAESAccelerator slots aligned AND no raw (non-chained)
                                 vtable qwords
Baseline sanity: check-aes-vtable.py correctly FAILS on the v12 image (8 raw-pin slots).

Kernel v13 = 2c5cd0527ccb4590468adecfe68135961d1187ddde999659d08e28620d5e6a76; toml unchanged
from v12 (rd=disk0 kept on the seed entry); blob 7faf0a89 unchanged. Bundle flashed with 8/8
on-disk verification.

# ADDENDUM 15 (2026-12-29, v13 board rounds): AES defusing is regression-clean - the
# root-attempt loop and the plain terminal state are IDENTICAL to v12/v11

Photos (hashed BEFORE analysis): evidence/raw/R2_V13_SEED_ROOTLOOP_2026-12-29.jpg sha
b887b6fa58ab799c15f49b37d682c7ba3da7b6e774f8a3511bf0894db4a5f0c0 and
evidence/raw/R2_V13_PLAIN_END_2026-12-29.jpg sha e8578126c5da16018ee912f7bb5257f06018a79e351b4b38532913b6c86375c2
(4096x3072; seed first). Bundle = esp-2026-12-29d (kernel 2c5cd052, AES pins fully thunked;
toml identical to v12).

SEED (screen captured mid-loop, more passes than the v12 photo): the root-attempt cycle
repeats identically - Waiting on <dict IOService/BSD_Name=disk0> ->
Got boot device = IOService:/IOResources/NativeRamBlock/IOBlockStorageDriver/Native Owned
RAM block storage Media -> BSD root: disk0, major 1, minor 0 -> hfs_ValidateHFSPlusVolumeHeader
unknown Volume Signature : 0 + hfs_mount error=22 (device unknown-dev) -> apfs_vfsop_mountroot
3156/3160 + container_rootmount:2689 Can't find AppleAPFSMedia for devvp 0xfffffff886c56870
-> apfs_vfsop_mount:2650 unable to root from devvp...: 2 -> apfs_mountroot failed: 2 ->
cannot mount root, errno = 19 -> mount(10)/(8)/(9)/(11) failed. At every pass the NRB line
re-prints byte-stable: seed_sha256=7028d78a...9dd43ab bytes=33554432 sparse=1
resident=29556736 released=0. NVRAM sync events (serializeVariables ret=e00002d8,
No _nvramController, image string 2963303) and the boot-picker-bringup-reason write
(image string 987312) recur as before. Zero XNU PANIC on this screen.
(Note: two lines the v12 chat render appeared to show as "VFS: mount root device failed..."
have no members in the image and are NOT quoted in any record - render misreads.)

PLAIN: identical to v11/v12 (zero panic, default Apple_HFS wait dict, deepest alive
terminal state).

VERDICT: the thunked AES binder (host gates: check-aes-vtable.py PASS 13 slots no raw
qwords; check-nrb-vtable.py PASS 50 slots) changes nothing observable, as intended - the
last known same-family landmine is now defused with a permanent gate on each side.
Known remaining upstream-report items (not board hazards): 7 latent com.apple.kec.Libm
swallowed-veneer bl sites; the upstream kit fallback binder pinning another board's layout.
