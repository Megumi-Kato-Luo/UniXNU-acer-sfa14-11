# First acer-sfa14-11 kernel artifact (host build, 2026-12-27)

## Artifact

    kernel.macho  sha256 5b470c3acdbb0dfb6056ba7b68d8365f3e6d96ffc71c45c2aa450c74316e6a12
                  24,730,424 bytes, MH_EXECUTE arm64e, ios-min 27.0,
                  linked at 0xfffffff007004000, 4 KiB page mode
    path (kit work dir, not in-repo): out/acer-sfa14-11/macos-27.3-26C5035r/acer_sfa14_11_macos/kernel/kernel.macho

Produced by the kernel step of the pinned kit (UniXNU @ ef97191f9624513d043f72de91f778d8e3f4f3d3)
with this device repository at commit 3f46673 or later, in native-only mode:

    env -u PYTHONPATH PATH=<python3.13>/bin:/usr/bin:/bin:/usr/sbin:/sbin:<tools-bin> \
      ./unixnu build kernel --skip-prelink -D ../Macos

The staged file is byte-identical to the freshly linked
tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837.unstripped.noctf.

## Link input archives (all arm64e + deployment audited by kernel_target.check_object)

| archive | sha256 | bytes |
| --- | --- | --- |
| build/ram-block/libRamBlock.a (provider: scripts/build-s2b-staging.py) | 9f705f41ca435ecca8022eba95cb1e038f33f2cb0cb4bf752c2733c5011d534f | 866,608 |
| build/acer_sfa14_11_stage1_stubs/libAcerSfa1411Stage1Stubs.a (scripts/build-acer-sfa14-11-stage1-stubs.py) | a5a783d28b2f078bc057c18161daa0583ae989bdf0d2c232bd2dc45565710542 | 10,816 |
| build/software-aes/libSoftwareAES.a (component + kit recorded original bindings) | 7a25469464fd217a21b3b8cd9c7ff7bbfa404625a92ac88a3b9a1d8f9a2514fe | 267,416 |
| build/corecrypto-2023/libcorecrypto_kernel_noasm-namespaced.a | 4d74783c8cbbb784301878f4bb8a863c396269d9e4dd2ef129f9908ff897bc2e | 966,112 |
| build/libpthread-kernel/libpthread_kernel.a | 021b9e83aebdd13c87450ac46b8b1627b561d8d2ea377bc5a294fc26f3a78a8f | 58,120 |
| build/armcpu/libArmCpu.a | 5a354dbd199f6b5a6a6ad33a3b4fdefc01bf6bd974b38f5e0f3f6e0673599214 | 410,544 |
| build/armdt-platform/libArmDTPlatform.a | 80aabeb238278b6cf1f4c1f5ff8ceecd587e43e3fbc7a1048c9a98a2f0c42e75 | 245,624 |

libRamBlock.a members: NativeRamBlock.o (upstream @ 847e7207, unmodified), RamBlockWindows.o
(board adapter, compiled in, not instantiated), rbwin/rbdesc/sha256 logic cores (host-tested),
IOBlockStorageDevice.o (original base class from the kit-pinned refer/IOStorageFamily,
compiled with -Wno-deprecated-declarations for its own deprecated-call site).

## What it took to close the first real link (error-driven, per symbol family)

1. 14 symbols from the bootstrap-path link (see logs archived in evidence/provenance.csv flow):
   yoga_bootlog_* / yoga_cdc_* (6) - no-op/false defaults until the S2a USB console provider;
   native_owner_root_accepted / _mount_device, native_gpu_addon_stage (3 data) - closed-path
   zeros while the OWNER family and GPU are off (kern_exec.o verified via nm to compile those
   definitions out); source_corecrypto14_original / _start_once (2) - prelinked-mode glue for
   a documented kit define asymmetry (the kit's own vermeer-qusno1 record describes the same
   break; original()=NULL makes OSKext use the real startfunc, which is exactly the prelinked
   contract); arm64_platform_sleep_hook / native_exit_trace (2) - already in stubs v1.
2. Round-2 link list: native_ufs_store_* (8) and ArmCpu idle/power probes (6) - all upstream
   weak_import, but the arm64e auth_ptr of &weak_fn makes them hard link references; the kit's
   own recipe builder documents this and synthesizes the same absence defaults.
3. Family base classes: IOBlockStorageDevice (45 names incl. vtable) - original open-source
   implementation compiled into libRamBlock.a; IOAESAccelerator (11 names) - closed source,
   bound to the recorded original-kernelcache addresses via the kit's
   build-software-aes-bindings.py (scripts/data/native-aes-original-bindings.S, pinned to the
   26C5035r collection; only meaningful once the original kexts are present in a full prelink,
   and never force-loaded when XNU_NATIVE_AES is off).

## Addendum (same day): the FIPS-field blocker was solved the next hour

The section-reservation fix: reserve the 32-byte field at link time via
CONFIG_XNU_EXTRA_LD_ARCHIVES `-Wl,-sectcreate,__DATA,__fips_hmacs,{tree}/scripts/data/fips-post-field.bin`
(zeros; the emitter overwrites it with the real HMAC during merge). With that, the FULL prelink
run for this board succeeded on the first try:

    kernel.macho (MH_FILESET, native + profile-rooted original kexts)
      sha256 142,655,488 bytes; 0 unresolved closure references; 0 stubbed functions
      corecrypto_hmac_sha256 eaa77e461755653d5dd218e3208b00959ad5801eb5b548f9b6310e6c0b92e333
      inputs.native_sha256 68de1e6ec7a0cd76f8a9bd711d192754ea21c9eca3c23d32b99a440d3b18dd9e (relinked with the section)
      kernel.json record in the kit work dir (kernel/)

The native-only artifact above remains valid as the bring-up fallback path (build kernel
--skip-prelink); the search trail below stays as the record of why the field was missing.

## Open issue found at the prelink boundary (later resolved; search trail kept)

Running the kernel step WITHOUT --skip-prelink reached the emitter
(kits/XnuPrelink/fileset_segmented.py patch_entry_header) and failed with
'Expected one 32-byte corecrypto HMAC field': the emitter requires the native image to carry
exactly one 32-byte __fips_hmacs section. Searched and ruled out as sources of that section for
this kit revision (ef97191f) + xnu-12377: the xnu tree (makedefs, Makefile, KEXT configs), the
kit scripts (only consumers: fileset_segmented.py, seal-source-crypto-kernel.py which itself
requires the pre-existing section), both linkers (ld64 -kernel -add_split_seg_info and
ld-classic -threaded_starts_section, reproduced with the exact kernel link flag set), the
AvailabilityVersions firehose libs, every object under ios-obj, and the KDK path (not set on
this host). No board record in the kit docs shows which step creates it. The macOS 27.3 profile
pins this emitter as the board prelink tool, so full-prelink R3 needs this resolved (question
for upstream / re-check kit HEAD later). R2 bring-up proceeds native-only per the kit's
documented skip-prelink bring-up mode.

## Boot-relevance (R2 acceptance path)

The image embeds: NativeRamBlock (channel A consumer of the PackedRAMDisk slot; kernel-side
seed identity = native_ram_block_seed_sha256, a copy of the loader-provided seed hash - the
kernel computes no hash, so the R2 in-boot closure needs no corecrypto kext), the RamBlock-
Windows adapter type (present, unmatched until O1), ArmCpu + ArmDTPlatform (12-core 3-cluster
SMP), namespaced corecrypto for kernel-internal crypto, and the stub glue families above.
Kernel console (GOP display archive) is still open (R2b display fork).
