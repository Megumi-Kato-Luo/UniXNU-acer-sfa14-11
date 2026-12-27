#!/usr/bin/env python3
"""Compile minimal kernel link stubs required for SFA14-11 Stage 1 bring-up.

Pattern: ccmd16/UniXNU-yoga-slim7x scripts/build-yoga-stage1-stubs.py
(snapshot evidence/baseline/repo/scripts/, same SoC board). The archive name
must match CONFIG_XNU_EXTRA_LD_ARCHIVES force_load in
configs/acer_sfa14_11_macos_defconfig:
  {tree}/build/acer_sfa14_11_stage1_stubs/libAcerSfa1411Stage1Stubs.a

Symbol set v2 - grown from the FIRST real kernel link (bootstrap pass,
2026-12-27, kernel-bootstrap.log "Undefined symbols for architecture
arm64e.kernel", 14 entries). Every entry names its referencing object and
provider decision; nothing is guessed. Two of the fourteen,
native_legacy_display_probe/_late_probe, are NOT stubbed here: they belong to
the GopFramebuffer provider archive we have not ported yet, so the defconfig
flips CONFIG_XNU_NATIVE_LEGACY_DISPLAY=n for the smoke (R2b task: fork the
baseline display script and flip back). arm64_platform_sleep_hook and
native_exit_trace stay as in v1.

  * arm64_platform_sleep_hook  - referenced by drivers/ArmCpu/ArmCpu.cpp:72
    (weak_import; assigned when boot-arg sleep=1 at ArmCpu.cpp:730-732).
    Stage 1 provides the global slot; sleep is disabled anyway
    ([adt.defaults] sleep-disabled=1 until core sleep is proven on device).
  * native_exit_trace          - referenced from bsd/kern/kern_exit.c after
    the os-profile patch macos-droidvm-k27-parity.patch applies in our chain
    (verified present in the prepared xnu worktree).
  * yoga_bootlog_putc/_ready/_panic, yoga_cdc_start/_active/_panic -
    referenced from osfmk/kern/debug.c:1254+ (panic paths), osfmk/kern/
    startup.c:204/875 and osfmk/console/serial_console.c:263 after our
    device patches yoga-boot-diagnostics.patch/yoga-early-boot-log.patch.
    The baseline provider is its package/yoga-cdc USB CDC-ACM console
    (dwc3), which this board does not have until S2a; no-op/false keeps the
    panic path on its original console route.
  * native_owner_root_accepted (int), native_owner_root_mount_device (dev_t)
    - data symbols referenced from bsd/vfs/vfs_syscalls.c:5445-5446
    (openat_dprotected_np); the kern_exec.c definitions sit under the
    XNU_OWNER_DATA_MOUNT gate which is off on this board, and the baseline
    ships them inside its ShengSourceStorage archive. 0/NODEV means "owner
    root not accepted", which is exactly the closed path.
  * native_gpu_addon_stage (int) - data symbol referenced from security/
    mac_vfs.c:97 under XNU_TARGET_OS_OSX; the kern_exec.c:8510 definition is
    compiled out with the owner gates (verified by nm on kern_exec.o). 0 =
    no GPU addon staged; gpu-bundle vnodes stay denied (GPU is deferred).
  * native_ufs_store_mode/_open/_read/_readv/_write/_write_cached/_sync/
    _gpt_check (8) + arm64_platform_idle_enter/_resume_hook,
    native_legacy_panel_off, native_external_display_active,
    sheng_system_sleeping, sheng_sched_has_active_gpu_render (6) - round 2
    of the same link: weak_import symbols of the FORCE_LOAD archives
    (NativeRamBlock store hooks; ArmCpu idle/power probes). The arm64e
    auth_ptr for &weak_fn makes them hard link references; the kit's own
    recipe builder documents this and synthesizes the same "absence"
    defaults (weak_defaults in build-sheng-source-storage.py). See the
    section comments in the source.
  * source_corecrypto14_original/_start_once - glue for a documented kit
    asymmetry in prelinked crypto mode: the arch patch native-security-init.
    patch guards the OSKext.cpp call with XNU_SOURCE_CORECRYPTO14 (defined
    globally, build-xnu-4k-baseline.sh:626) while prng_random.o is compiled
    with -U of that define in prelinked mode (:193-196), so no object in the
    tree defines them. The kit's own vermeer-qusno1 device record states the
    same finding and that board fell back to source mode; we cannot (the
    NativeAES closure branch requires prelinked), so we provide the no-op
    answer: original() returns NULL, OSKext.cpp:8517 never matches, and the
    original corecrypto component initializes through the real startfunc -
    which is precisely what the "prelinked" comment demands.
"""
import json
import subprocess
from pathlib import Path

from kernel_target import TRIPLE, check_object

ROOT = Path(__file__).resolve().parents[1]
RECIPE = ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json'
OUT = ROOT / 'build/acer_sfa14_11_stage1_stubs'

STUB_SOURCE = """#include <stdint.h>
#include <sys/types.h>
#include <mach/kern_return.h>
#include <mach/kmod.h>

extern "C" {

/* ArmCpu writes &arm64_platform_sleep_hook when sleep=1; Stage 1 provides
   the global slot (ArmCpu.cpp:72 weak_import; boolean_t is int). */
void (*arm64_platform_sleep_hook)(int boot_cpu) = 0;

/* macos-droidvm-k27-parity.patch (os profile) checks native_exit_trace
   non-null on exit(); kept as an empty hook until a real tracer lands. */
void native_exit_trace(int pid, const char *name, int status) {
    (void)pid;
    (void)name;
    (void)status;
}

/* yoga-boot-diagnostics.patch / yoga-early-boot-log.patch console hooks.
   Baseline provider is the USB CDC-ACM debug console (package/yoga-cdc,
   dwc3-based), absent on this board until S2a. Answer "no CDC console":
   panic paths keep the stock console route (osfmk/kern/debug.c:1254-1292,
   osfmk/kern/startup.c:204-225/875, osfmk/console/serial_console.c:263). */
void yoga_bootlog_putc(char c) {
    (void)c;
}
bool yoga_bootlog_ready(void) {
    return false;
}
bool yoga_bootlog_panic(void) {
    return false;
}
void yoga_cdc_start(void) {
}
bool yoga_cdc_active(void) {
    return false;
}
bool yoga_cdc_panic(void) {
    return false;
}

/* Owner-root data slots referenced by bsd/vfs/vfs_syscalls.c:5445-5446
   (openat_dprotected_np). OWNER_* family is off on this board, so the
   kern_exec.c definitions are compiled out; 0 / NODEV keeps the owner
   dprotected path closed. */
volatile int native_owner_root_accepted = 0;
volatile dev_t native_owner_root_mount_device = 0; /* NODEV */

/* GPU addon staging counter referenced by security/mac_vfs.c:97
   (XNU_TARGET_OS_OSX); the kern_exec.c:8510 definition is owner-gated
   off (verified with nm). 0 = no addon staged, bundle vnodes stay denied. */
volatile int native_gpu_addon_stage = 0;

/* Prelinked-crypto glue for the kit define asymmetry (see module docstring):
   OSKext.cpp keeps the XNU_SOURCE_CORECRYPTO14 call block while
   prng_random.o is compiled with -U in prelinked mode, so nothing in the
   tree defines these. Returning NULL makes OSKext.cpp:8517 fall through to
   the real startfunc - the original corecrypto component initializes
   through genuine OSKext startup, as prelinked mode requires. */
kmod_info_t *source_corecrypto14_original(void) {
    return 0;
}
kern_return_t source_corecrypto14_start_once(kmod_info_t *module, void *data) {
    (void)module;
    (void)data;
    return KERN_FAILURE; /* unreachable while original() is NULL */
}

/* Weak-import absence defaults, round 2 of the first real link (2026-12-27).
   Upstream declares these weak_import and probes them with &sym guards, but
   on arm64e taking an imported function address emits an auth_ptr link
   symbol, which forces a hard reference: the kit's own Sheng archive builder
   states it ("The kernel link cannot leave weak imports undefined... Data is
   zero, functions report absence"). Values follow that kit convention
   (kit weak_defaults): int -1, scalars 0, bool false, pointers null.
   NativeRamBlock attachStore (drivers/RamBlock/NativeRamBlock.cpp:42-52,
   243-255): mode()==0 selects pure-RAM; the store path stays dark. */
unsigned native_ufs_store_mode(void) {
    return 0;
}
int native_ufs_store_open(uint64_t window, uint64_t *first, const char **why) {
    (void)window;
    (void)first;
    (void)why;
    return -1;
}
int native_ufs_store_read(uint64_t rel, uint32_t blocks, void *dst) {
    (void)rel;
    (void)blocks;
    (void)dst;
    return -1;
}
struct NativeUfsStoreRun { uint64_t rel; uint32_t blocks; void *dst; };
int native_ufs_store_readv(const NativeUfsStoreRun *runs, uint32_t count) {
    (void)runs;
    (void)count;
    return -1;
}
int native_ufs_store_write(uint64_t rel, uint32_t blocks, const void *src) {
    (void)rel;
    (void)blocks;
    (void)src;
    return -1;
}
int native_ufs_store_write_cached(uint64_t rel, uint32_t blocks, const void *src) {
    (void)rel;
    (void)blocks;
    (void)src;
    return -1;
}
int native_ufs_store_sync(void) {
    return -1;
}
unsigned native_ufs_store_gpt_check(void) {
    return 0;
}

/* ArmCpu idle/power/display probes (drivers/ArmCpu/ArmCpu.cpp:73-79, used in
   psciIdleEnter at :1190-1193): data slots start null (ArmCpu itself assigns
   the idle hooks at :758-759), state words zero, no GPU render active.
   The pointer slots use int-stand-in prototypes to stay header-free: extern
   "C" data binds by name and every slot is one 8-byte pointer (declarations
   verified against the pinned component source). */
int (*arm64_platform_idle_enter_hook)(int cpu_id, int no_local_timer,
                                      int (*migrate_local_timers)(void)) = 0;
void (*arm64_platform_idle_resume_hook)(int cpu_id) = 0;
volatile uint32_t native_legacy_panel_off = 0;
volatile uint32_t native_external_display_active = 0;
volatile uint32_t sheng_system_sleeping = 0;
bool sheng_sched_has_active_gpu_render(void) {
    return false;
}

}
"""


def main():
    if not RECIPE.is_file():
        raise SystemExit(f'Missing XNU compile recipe: {RECIPE}')
    record = json.loads(RECIPE.read_text().strip().rstrip(','))
    OUT.mkdir(parents=True, exist_ok=True)
    source = OUT / 'stage1_stubs.cpp'
    destination = OUT / 'stage1_stubs.o'
    source.write_text(STUB_SOURCE)

    arguments = record['arguments']
    command = []
    index = 0
    while index < len(arguments):
        value = arguments[index]
        if value == record['file']:
            command.append(str(source))
        elif value == '-o':
            command.extend(['-o', str(destination)])
            index += 1
        elif value in ('-MF', '-MT'):
            index += 1
        elif value in ('-MMD', '-MD'):
            pass
        elif value == '-Xclang' and index + 1 < len(arguments) and arguments[index + 1].startswith('-W'):
            index += 1
        elif not value.startswith('-W'):
            command.append(value)
        index += 1

    command.extend(['-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter'])
    (OUT / 'compile-command.json').write_text(json.dumps(command, indent=2) + '\n')
    result = subprocess.run(command, cwd=record['directory'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (OUT / 'compile.log').write_text(result.stdout)
    if result.returncode:
        raise SystemExit(result.stdout[-3500:])

    check_object(destination.read_bytes(), 'AcerSfa1411Stage1Stubs')
    archive = OUT / 'libAcerSfa1411Stage1Stubs.a'
    archive.unlink(missing_ok=True)
    subprocess.run(['xcrun', 'ar', 'rcs', str(archive), str(destination)], check=True)
    subprocess.run(['xcrun', 'nm', '-g', str(archive)], check=True)
    print(f'AcerSfa1411Stage1Stubs: built {archive} ({TRIPLE})')


if __name__ == '__main__':
    main()
