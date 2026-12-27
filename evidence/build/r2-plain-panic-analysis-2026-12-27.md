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
