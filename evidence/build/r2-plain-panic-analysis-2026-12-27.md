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
