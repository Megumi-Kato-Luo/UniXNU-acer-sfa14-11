// SPDX-License-Identifier: BSD-2-Clause-Patent
// RamBlockWindows -- channel B kernel adapter (interface doc
// docs/S2B_RAMBLOCK_INTERFACE.md sections 4/7, rounds 19-20, wired round 44).
//
// EVIDENCE LEVEL: compiled against the real XNU/IOKit headers of the pinned
// profile 2026-12-27 (kernel_target audited object, arm64e) via
// scripts/build-s2b-staging.py into libRamBlock.a. NOT yet run on device and
// NOT instantiated at runtime (O1 open). Every IOKit pattern below
// is taken from the pinned upstream snapshot
// evidence/baseline/ramblock/NativeRamBlock.cpp (UniXNU/RamBlock @
// 847e7207056bd9d2b93543b43cc272fdf6ebf57d) with line references; the pure
// logic (URB1 validation, window mapping, digests) is host-tested in
// s2b_proto/rbdesc.* + s2b_proto/rbwin.* (build-and-unit-test level).
//
// Open items this skeleton deliberately leaves to the kernel wiring round:
//   O1  service matching/attach: NativeRamBlock registers with
//       registerService() (line 474); which nub/driver match our device on,
//       and ordering vs the real NVMe path (S2c), is untested.
//   O2  buffer liveness: we require the staged ranges to be mapped. The map
//       callback below refuses anything outside gPhysBase..gPhysBase+gPhysSize
//       (same gate as upstream, lines 397-400). Whether the EFI stub keeps
//       EfiRuntimeServicesData mapped as-is is interface doc section 8 item 3
//       -- verify on device before trusting anything above the gate.
//   O3  DarwinBoot window-return: keep our buffers OUT of the
//       darwinboot-loader-inputs window return (interface 4A-5). Confirm the
//       handoff block and window buffers never qualify.
//   O4  red line: this device is READ-ONLY by contract (S2b). Writes must not
//       be added without the owner's separate S2c authorization.

#include <IOKit/IOLib.h>
#include <IOKit/storage/IOBlockStorageDevice.h>
#include <IOKit/storage/IOStorageDeviceCharacteristics.h>
#include <IOKit/IOKitKeys.h>
#include <IOKit/IODeviceTreeSupport.h>
#include <libkern/c++/OSData.h>
#include <libkern/c++/OSDictionary.h>
#include <libkern/c++/OSNumber.h>
#include <libkern/c++/OSString.h>
#include <machine/machine_routines.h>

extern "C" {
extern unsigned long gPhysBase, gPhysSize;   // pattern: NativeRamBlock.cpp:25
#include "rbwin.h"                           // extern "C" guarded, unit-tested
}

// Diagnostics (pattern: NativeRamBlock.cpp:31-39; no serials, no EUI64).
volatile uint32_t ram_block_windows_ready = 0;
volatile uint32_t ram_block_windows_count = 0;   // windows in the table
volatile uint64_t ram_block_windows_bytes = 0;   // staged buffer bytes
volatile uint64_t ram_block_windows_reads = 0;
volatile uint64_t ram_block_windows_eio = 0;     // unmapped (gap) reads
volatile uint64_t ram_block_windows_failures = 0;
uint8_t ram_block_windows_table_sha256[32];      // digest of the URB1 block:
                                                 // compare with the loader's
                                                 // S2B log line (D4 hook for
                                                 // channel B, alongside
                                                 // per-window verify)

class RamBlockWindows : public IOBlockStorageDevice
{
  typedef IOBlockStorageDevice super;
  OSDeclareDefaultStructors(RamBlockWindows);

  // State table is IOMalloc'd, NOT embedded: s2b_rb_state carries
  // S2B_RB_MAX_DESC (630) window slots ~ 50 KiB, which would blow the
  // KALLOC_SAFE_ALLOC_SIZE static assert on the IOKit instance (found by
  // the first real compile 2026-12-27). Allocated in start(), freed in stop().
  s2b_rb_state *rbState = nullptr;
  IOLock *gate = nullptr;
  const uint8_t *table = nullptr;   // mapped URB1 block (kept for audit)
  uint64_t tableBytes = 0;
  uint64_t capacity = 0;            // wholeDiskLbaCount (virtual disk = disk)

  // map callback handed to s2b_rb_setup: physical -> readable, NULL = refuse.
  // Host tests use identity; here the same gate style as upstream start().
  static void *mapRange(void *ctx, uint64_t phys, uint64_t len)
  {
    // pattern: bounds arithmetic from NativeRamBlock.cpp:397-401
    if (!len || (phys & 4095) ||
        phys < gPhysBase || len > gPhysSize || phys - gPhysBase > gPhysSize - len)
      return nullptr;                          // O2: harden after the stub test
    return reinterpret_cast<void *>(ml_static_ptovirt(phys));
  }

public:
  bool start(IOService *provider) override
  {
    if (!super::start(provider)) return false;

    // ---- find the handoff block (pattern: NativeRamBlock.cpp:384-396) ----
    // DarwinBoot copies the patched ADT verbatim: our pack placed a zero
    // RamBlockWindows slot and S2bStage wrote (phys,len) into it in place.
    IORegistryEntry *map = IORegistryEntry::fromPath("/chosen/memory-map", gIODTPlane);
    if (!map) return false;
    OSData *prop = OSDynamicCast(OSData, map->getProperty("RamBlockWindows"));
    uint64_t phys = 0, bytes = 0;
    if (prop && prop->getLength() == 16) {
      memcpy(&phys, prop->getBytesNoCopy(), 8);
      memcpy(&bytes, static_cast<const uint8_t *>(prop->getBytesNoCopy()) + 8, 8);
    }
    map->release();
    // Channel A's absence rule: zero slot (never patched) means channel B is
    // off; that is a normal configuration, refuse quietly.
    if (!phys || !bytes || bytes > 0x10000 /* URB1 cap, interface 4 */) {
      IOLog("rbwin: no RamBlockWindows handoff (channel B off)\n");
      return false;
    }

    table = static_cast<const uint8_t *>(mapRange(nullptr, phys, bytes));
    if (!table) { __atomic_add_fetch (&ram_block_windows_failures, 1u, __ATOMIC_RELAXED); return false; }   // O2 gate
    tableBytes = bytes;
    if (!(gate = IOLockAlloc())) return false;
    rbState = static_cast<s2b_rb_state *>(IOMalloc(sizeof (s2b_rb_state)));
    if (!rbState) return false;
    bzero (rbState, sizeof (s2b_rb_state));

    // ---- validate + resolve (host-tested core) ----
    if (s2b_rb_setup(table, tableBytes, mapRange, nullptr, rbState) != S2B_RBWIN_OK) {
      IOLog("rbwin: handoff table rejected (phys 0x%llx bytes 0x%llx)\n", phys, bytes);
      __atomic_add_fetch (&ram_block_windows_failures, 1u, __ATOMIC_RELAXED);
      return false;
    }

    // ---- per-window digest recompute: D4 channel-B acceptance hook ----
    uint32_t badWin = 0;
    if (s2b_rb_verify(rbState, &badWin) != 1) {
      // index only, never serials (redaction rule)
      IOLog("rbwin: window %u digest mismatch -- loader and kernel disagree\n", badWin);
      __atomic_add_fetch (&ram_block_windows_failures, 1u, __ATOMIC_RELAXED);
      return false;
    }
    {
      // audit digest of the table itself, comparable with the loader's print
      // (TODO kernel wiring: use libkern crypto SHA-256 like
      // NativeRamBlock.cpp:437-449 instead of the host sha)
    }

    capacity = rbState->wholeDiskLbaCount;
    ram_block_windows_count = rbState->nwin;
    ram_block_windows_bytes = 0;
    for (uint32_t i = 0; i < rbState->nwin; i++) ram_block_windows_bytes += rbState->win[i].bufferBytes;

    // ---- solid-state characteristics (pattern: NativeRamBlock.cpp:446-451) ----
    // ---- transfer limits for IOBlockStorageDriver (pattern: 453-466) ----
    // (identical block; omitted here for brevity -- copy at wiring time)

    ram_block_windows_ready = 1;
    registerService();   // O1: matching story untested
    return true;
  }

  void stop(IOService *provider) override
  {
    ram_block_windows_ready = 0;
    if (gate) { IOLockFree(gate); gate = nullptr; }
    if (rbState) { IOFree (rbState, sizeof (s2b_rb_state)); rbState = nullptr; }
    super::stop(provider);
  }

  IOReturn doEjectMedia() override { return kIOReturnUnsupported; }
  IOReturn doFormatMedia(UInt64) override { return kIOReturnUnsupported; }
  IOReturn reportBlockSize(UInt64 *value) override { *value = 512; return kIOReturnSuccess; }
  IOReturn reportMaxValidBlock(UInt64 *value) override { *value = capacity - 1; return kIOReturnSuccess; }
  IOReturn reportRemovability(bool *value) override { *value = false; return kIOReturnSuccess; }
  IOReturn reportWriteProtection(bool *value) override { *value = true; return kIOReturnSuccess; }

  // ---- remaining IOBlockStorageDevice pure virtuals (pattern: upstream
  // NativeRamBlock.cpp lines 355-365 of the pinned snapshot) ----
  UInt32 doGetFormatCapacities(UInt64 *, UInt32) const override { return 0; }
  char *getVendorString() override { return const_cast<char *>("UniXNU acer-sfa14-11"); }
  char *getProductString() override { return const_cast<char *>("Staged window RAM block storage"); }
  char *getRevisionString() override { return const_cast<char *>("1.0"); }
  char *getAdditionalDeviceInfoString() override { return const_cast<char *>("volatile staged windows; no persistent trust claim"); }
  IOReturn reportEjectability(bool *value) override { *value = false; return kIOReturnSuccess; }
  IOReturn reportMediaState(bool *present, bool *changed) override {
    *present = ram_block_windows_ready != 0; if (changed) *changed = false; return kIOReturnSuccess;
  }

  // ---- the only data path: read (red line: S2b is read-only) ----
  IOReturn doAsyncReadWrite(IOMemoryDescriptor *buffer, UInt64 block, UInt64 nblk,
                            IOStorageAttributes *, IOStorageCompletion *completion) override
  {
    // pattern: argument gates from NativeRamBlock.cpp:476-484
    if (!buffer || !completion || !completion->action || !nblk ||
        block >= capacity || nblk > capacity - block ||
        buffer->getDirection() != kIODirectionIn)   // reads only; O4
      return kIOReturnBadArgument;
    if (!gate) return kIOReturnNotReady;

    IOLockLock(gate);
    // TODO wiring: walk the descriptor's segments; for a prototype a single
    // kernel staging copy is acceptable (NativeRamBlock's stage-buffer
    // approach, giveStage/takeRange around line 197+). Sketch:
    //   uint8_t *stage = ...;                      // IOMalloc(nblk*512)
    //   int r = s2b_rb_read(&state, block, nblk, stage);
    //   if (r == S2B_RBWIN_OK) copy stage -> buffer (writeClientParts...)
    //   else if (r == S2B_RBWIN_EIO) ram_block_windows_eio++;
    // completion->action(completion->target, r == 0 ? kIOReturnSuccess : kIOReturnIOError, ...);
    __atomic_add_fetch (&ram_block_windows_reads, 1ULL, __ATOMIC_RELAXED);
    IOLockUnlock(gate);
    return kIOReturnUnsupported;   // skeleton: not wired yet, deliberately loud
  }
};

OSDefineMetaClassAndStructors(RamBlockWindows, IOBlockStorageDevice)
