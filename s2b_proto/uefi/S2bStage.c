/* S2bStage.c -- thin UEFI layer of the S2b prototype (channel A).
 *
 * Flow (docs/S2B_RAMBLOCK_INTERFACE.md; decision D4: staging runs while
 * Boot Services are alive, kernel carries no storage duty before S2c):
 *   1. read ASCII manifest \S2B\manifest.txt from the boot volume;
 *   2. locate the internal NVMe whole-disk EFI_BLOCK_IO using the interface
 *      section 3 hard rules (device-path text predicate; BLKx/FSx aliases,
 *      EUI64 and serials are never used);
 *   3. parse the GPT (header CRC32), find the source partition by GUID;
 *   4. pack the requested window into a DBRDISK1 blob (sparse, zero pages
 *      omitted) and copy it into EfiRuntimeServicesData memory;
 *   5. LoadImage+StartImage the payload DarwinBoot.efi, locate the UniXNU
 *      loader protocol, hand the blob over as RAMdisk and call Boot().
 *
 * Red lines (interface section 3.5 / 7): only ReadBlocks is ever issued to
 * the internal disk; EFI_STORAGE_SECURITY_COMMAND_PROTOCOL is never located
 * or called. The only writes this app performs are to the boot volume's own
 * ESP (diagnostic staged-blob copy), same volume the G1 probe logs used.
 *
 * Evidence level: design inference + compile. Never run on the target board
 * (see s2b_proto/README.md). Runtime gaps are listed in the README.
 */

#include <Uefi.h>
#include <Library/UefiApplicationEntryPoint.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/DevicePathLib.h>
#include <Protocol/BlockIo.h>
#include <Protocol/DevicePath.h>
#include <Protocol/LoadedImage.h>
#include <Protocol/SimpleFileSystem.h>
#include <Guid/FileInfo.h>

#include "s2b_std.h"
#include "identify.h"
#include "gpt.h"
#include "dbrdisk1.h"
#include "rbdesc.h"
#include "adt.h"
#include "sha256.h"

/* -------------------------------------------------------------------------
 * UniXNU loader protocol contract.
 * Copied verbatim from the pinned snapshot
 * evidence/baseline/unixnu-app/UniXNULoader.h
 * (ccmd16/UniXNU @ 0ae5817064e64896e2bdb1b73ec5bbce6d7d68ff).
 * Declared locally with a STATIC guid (not via [Protocols]) because the
 * upstream .dec is not vendored into this prototype.
 * ---------------------------------------------------------------------- */
#define UNIXNU_LOADER_REVISION  0x00020000

typedef struct {
  CONST CHAR16  *BundlePath;
  CONST CHAR16  *PlistPath;
  CONST CHAR16  *ExecutablePath;
  CONST VOID    *InfoPlist;
  UINTN         InfoPlistSize;
  CONST VOID    *Executable;
  UINTN         ExecutableSize;
} UNIXNU_LOADER_KEXT;

typedef struct {
  EFI_HANDLE    Volume;
  CONST CHAR16  *KernelPath;
  CONST CHAR16  *BootArgs;
  VOID          *DeviceTree;
  UINTN         DeviceTreeSize;
  VOID          *Ramdisk;
  UINTN         RamdiskSize;
  CONST UNIXNU_LOADER_KEXT  *Kexts;
  UINTN                     KextCount;
} UNIXNU_LOADER_BOOT_REQUEST;

typedef struct _UNIXNU_LOADER_PROTOCOL UNIXNU_LOADER_PROTOCOL;
typedef
EFI_STATUS
(EFIAPI *UNIXNU_LOADER_BOOT)(
  IN UNIXNU_LOADER_PROTOCOL            *This,
  IN CONST UNIXNU_LOADER_BOOT_REQUEST  *Request
  );

struct _UNIXNU_LOADER_PROTOCOL {
  UINT32                Revision;
  UNIXNU_LOADER_BOOT    Boot;
};

STATIC EFI_GUID mUniXNULoaderProtocolGuid = {
  0x0f0a492e, 0x5a6a, 0x49f6, { 0xa1, 0xbf, 0x74, 0x3c, 0x87, 0xab, 0x1c, 0xfe }
};

/* -------------------------------------------------------------------------
 * Prototype limits. The interface-level blob cap is 256 MiB (S2B_BLOB_MAX,
 * both upstreams); this prototype stays conservative until the pack-time
 * measurement lands (interface section 8 item 1).
 * ---------------------------------------------------------------------- */
#define S2B_APP_CAP   (64u * 1024u * 1024u)
#define S2B_MAX_WINB  8
#define S2B_MANIFEST  L"\\S2B\\manifest.txt"
#define S2B_MFSIZE    65536

/* conditional fail: prints and returns ONLY when st is an error.
   Every "st = call(); FAIL(stage, st);" line continues on success. */
#define FAIL(stage, st) do { \
  EFI_STATUS s2bFail_ = (st); \
  if (EFI_ERROR(s2bFail_)) { \
    Print(L"S2B: FAIL %a: %r\n", (stage), s2bFail_); \
    return s2bFail_; \
  } \
} while (FALSE)

/* ----------------------------- small helpers --------------------------- */

static UINTN a_len(const char *s) { UINTN n = 0; while (s[n]) n++; return n; }

static void w2a(const CHAR16 *w, char *a, UINTN cap) {
  UINTN i = 0;
  while (i + 1 < cap && w[i]) { a[i] = (w[i] < 128) ? (char)w[i] : '?'; i++; }
  a[i] = 0;
}

static void a2w(const char *a, CHAR16 *w, UINTN cap) {
  UINTN i = 0;
  for (; a[i] && i + 1 < cap; i++) w[i] = (CHAR16)a[i];
  w[i] = 0;
}

/* manifest path token -> FAT-style wide path: '/' -> '\', leading '\' added */
static void norm_path(const char *a, CHAR16 *w, UINTN cap) {
  UINTN i = 0, k = 0;
  if (cap < 2) { w[0] = 0; return; }
  if (a[0] != '\\' && a[0] != '/') w[i++] = L'\\';
  for (; a[k] && i + 1 < cap; k++) w[i++] = (a[k] == '/') ? L'\\' : (CHAR16)a[k];
  w[i] = 0;
}

static int ieq(const char *a, const char *b) {
  while (*a && *b) {
    char x = *a, y = *b;
    if (x >= 'A' && x <= 'Z') x = (char)(x + 32);
    if (y >= 'A' && y <= 'Z') y = (char)(y + 32);
    if (x != y) return 0;
    a++; b++;
  }
  return !*a && !*b;
}

static int parse_u64(const char *s, UINT64 *v) {
  UINT64 x = 0;
  if (!*s) return 0;
  while (*s) {
    if (*s < '0' || *s > '9') return 0;
    x = x * 10 + (UINT64)(*s++ - '0');
  }
  *v = x;
  return 1;
}

/* ------------------------------- manifest ------------------------------ */

typedef struct {
  char *kernel, *darwinboot, *args, *part, *out;
  UINT64 winFirst, winLast;
  int winGiven;
  int stop;          /* "stageonly": full staging, no DarwinBoot handoff */
  /* channel B: windows staged as raw buffers, handed over via URB1 block */
  struct { char guid[40]; UINT64 off, cnt; } wb[S2B_MAX_WINB];
  UINT32 nWb;
} s2b_manifest;

/* case-insensitive compare of NUL-terminated ascii (kept local: no Libc) */
static int AsciiCmpK(const char *a, const char *b) {
  while (*a && *b) {
    char x = *a, y = *b;
    if (x >= 'A' && x <= 'Z') x = (char)(x + 32);
    if (y >= 'A' && y <= 'Z') y = (char)(y + 32);
    if (x != y) return (int)(x - y);
    a++; b++;
  }
  return (int)((unsigned char)*a - (unsigned char)*b);
}

/* in-place parse of a NUL-terminated manifest copy. */
static void parse_manifest(char *buf, s2b_manifest *m) {
  char *line = buf;
  ZeroMem(m, sizeof(*m));
  while (line && *line) {
    char *nl = line;
    char *cur = line;
    char *s, *k, *v, *t, *e;
    while (*nl && *nl != '\n') nl++;
    if (*nl) { *nl = 0; line = nl + 1; } else { line = NULL; }
    s = cur;
    while (*s == ' ' || *s == '\t' || *s == '\r') s++;
    if (!*s || *s == '#') continue;
    k = s;
    t = s;
    while (*t && *t != ' ' && *t != '\t' && *t != '\r') t++;
    v = NULL;
    if (*t) {
      *t = 0;
      v = t + 1;
      while (*v == ' ' || *v == '\t') v++;
      e = v + a_len(v);
      while (e > v && (e[-1] == ' ' || e[-1] == '\t' || e[-1] == '\r')) *--e = 0;
      if (!*v) v = NULL;
    }
    if (!v) continue;
    if (!AsciiCmpK(k, "kernel")) m->kernel = v;
    else if (!AsciiCmpK(k, "darwinboot")) m->darwinboot = v;
    else if (!AsciiCmpK(k, "args")) m->args = v;
    else if (!AsciiCmpK(k, "part")) m->part = v;
    else if (!AsciiCmpK(k, "out")) m->out = v;
    else if (!AsciiCmpK(k, "win")) {
      char *sp = v;
      while (*sp && *sp != ' ' && *sp != '\t') sp++;
      if (*sp) {
        *sp = 0;
        if (parse_u64(v, &m->winFirst) && parse_u64(sp + 1, &m->winLast)) {
          m->winGiven = 1;
        } else {
          Print(L"S2B: WARN bad win line, ignored\n");
        }
      }
    }
    else if (!AsciiCmpK(k, "stageonly")) m->stop = (v[0] == '1');
    else if (!AsciiCmpK(k, "winb")) {
      /* "winb <partGuid> <lbaOff> <lbaCount>" (partition-relative, decimal) */
      char *a = v, *b, *c2, *sp;
      unsigned j;
      if (m->nWb >= S2B_MAX_WINB) { Print(L"S2B: WARN too many winb lines\n"); continue; }
      sp = a; while (*sp && *sp != ' ' && *sp != '\t') sp++;
      if (!*sp) { Print(L"S2B: WARN bad winb line, ignored\n"); continue; }
      *sp++ = 0; b = sp;
      while (*b == ' ' || *b == '\t') b++;
      sp = b; while (*sp && *sp != ' ' && *sp != '\t') sp++;
      if (!*sp) { Print(L"S2B: WARN bad winb line, ignored\n"); continue; }
      *sp++ = 0; c2 = sp;
      while (*c2 == ' ' || *c2 == '\t') c2++;
      if (a_len(a) >= 38 || !parse_u64(b, &m->wb[m->nWb].off) || !parse_u64(c2, &m->wb[m->nWb].cnt)) {
        Print(L"S2B: WARN bad winb line, ignored\n");
        continue;
      }
      for (j = 0; a[j] && j < 38; j++) m->wb[m->nWb].guid[j] = a[j];
      m->wb[m->nWb].guid[j] = 0;
      m->nWb++;
    }
    else Print(L"S2B: WARN unknown manifest key '%a'\n", k);
  }
}

/* --------------------------- BlockIo adapters -------------------------- */

/* shared-logic read fn: nblk 512-byte blocks at absolute lba */
static int rd_lba(void *ctx, uint64_t lba, uint32_t nblk, void *out) {
  EFI_BLOCK_IO_PROTOCOL *b = (EFI_BLOCK_IO_PROTOCOL *)ctx;
  EFI_STATUS s = b->ReadBlocks(b, b->Media->MediaId, lba,
                               (UINTN)nblk * b->Media->BlockSize, out);
  return EFI_ERROR(s) ? 1 : 0;
}

typedef struct {
  EFI_BLOCK_IO_PROTOCOL *b;
  UINT64 partFirstLba;   /* partition start on the whole disk */
  UINT64 winFirstLba;    /* window start relative to partition */
  UINT64 lastLba;        /* absolute start LBA of the most recent ReadBlocks */
  EFI_STATUS lastErr;    /* status of the most recent ReadBlocks (after retry) */
} page_ctx;

/* shared-logic page fn: one 4 KiB page of the logical window.
   One retry on failure: transient EFI_TIMEOUT/medium errors have been seen
   in USB-boot firmware stacks; persistent errors still fail after retry and
   now report the exact page, LBA and status (round-31 diagnostics). */
static int pg_rd(void *ctx, uint64_t pageIdx, uint8_t *page) {
  page_ctx *c = (page_ctx *)ctx;
  UINT64 lba = c->partFirstLba + c->winFirstLba + pageIdx * 8;
  EFI_STATUS s;
  c->lastLba = lba;
  s = c->b->ReadBlocks(c->b, c->b->Media->MediaId, lba, 8 * 512, page);
  if (EFI_ERROR(s)) {
    gBS->Stall(200000);   /* 200 ms: transient media errors usually need time */
    s = c->b->ReadBlocks(c->b, c->b->Media->MediaId, lba, 8 * 512, page);
  }
  c->lastErr = s;
  return EFI_ERROR(s) ? 1 : 0;
}

/* ------------------------------- buffers ------------------------------- */

STATIC CHAR16 mKernelPath[512];
STATIC CHAR16 mDbPath[512];
STATIC CHAR16 mOutPath[512];
STATIC CHAR16 mAdtPath[600];
STATIC CHAR16 mArgs16[1024];
STATIC char   mDpText[1024];
/* Keep the big working sets at file scope: the target firmware may give a
   USB-booted application a small stack (suspected overflow round, see
   docs/S2B_RUNBOOK.md troubleshooting; the host probe is unaffected). */
STATIC s2b_gpt mGpt;
STATIC s2b_rb_desc mDescs[S2B_MAX_WINB];
STATIC S2B_ALIGN uint8_t mStreamPage[4096];

EFI_STATUS
EFIAPI
S2bStageMain (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_STATUS                    st;
  EFI_LOADED_IMAGE_PROTOCOL    *li;
  EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *fs;
  EFI_FILE_PROTOCOL            *mf;
  EFI_BLOCK_IO_PROTOCOL        *disk = NULL;
  EFI_HANDLE                   *hbuf;
  UINTN                        nh, i;
  UINTN                        nWhole = 0;
  s2b_part                    *sp = NULL;
  s2b_manifest                 m;
  char                        *mbuf;
  UINTN                        msize;
  s2b_extent                  *exBuf;
  s2b_extent                   win1;
  page_ctx                     pctx;
  uint8_t                     *scratch;
  /* A-path results; initialized so the B path cannot read garbage even if a
     future refactor blurs the channelB flow proof (-Wmaybe-uninitialized). */
  uint64_t                     cap, got = 0, exNcap;
  uint32_t                     exN = 0;
  uint8_t                      dig[32];
  char                         hex[65];
  char                         gt[40];
  EFI_PHYSICAL_ADDRESS         ra = 0;
  UINTN                        rPages;
  EFI_HANDLE                   dbHandle;
  EFI_DEVICE_PATH_PROTOCOL    *fp;
  UNIXNU_LOADER_PROTOCOL      *lp;
  UNIXNU_LOADER_BOOT_REQUEST   req;
  UINT64                       wFirst, wLast, lbaCount, logical, pages;
  int                          channelB;
  UINT64                       rbPhys = 0;
  UINTN                        rbSize = 0;

  Print(L"S2B stage v0.1 (channel A, read-only against internal NVMe)\n");

  {
    /* Time-base ground truth (round-35): this board's GTDT CntFreqBase is
       0xFFFFFFFF (unspecified), so CNTFRQ_EL0's reset value is authoritative
       for the timebase-hz decision (docs/R2_XNU_BUILD.md section 8). */
    UINT64 frq = 0;
#if defined(__aarch64__)
    __asm__ volatile("mrs %0, cntfrq_el0" : "=r"(frq));
#endif
    Print(L"S2B: cntfrq_el0=%lu Hz\n", frq);
  }

  /* 1. our own volume: the app was chain-loaded from the boot ESP */
  st = gBS->HandleProtocol(ImageHandle, &gEfiLoadedImageProtocolGuid, (VOID **)&li);
  FAIL("loadedimage", st);
  st = gBS->HandleProtocol(li->DeviceHandle, &gEfiSimpleFileSystemProtocolGuid, (VOID **)&fs);
  FAIL("fs on boot volume", st);

  /* 2. manifest (fs->OpenVolume -> root file -> Open) */
  EFI_FILE_PROTOCOL *root = NULL;
  st = fs->OpenVolume(fs, &root);
  FAIL("open boot volume", st);
  st = root->Open(root, &mf, S2B_MANIFEST, EFI_FILE_MODE_READ, 0);
  FAIL("open manifest", st);
  mbuf = AllocatePool(S2B_MFSIZE);
  if (!mbuf) FAIL("alloc manifest", EFI_OUT_OF_RESOURCES);
  msize = S2B_MFSIZE - 1;
  st = mf->Read(mf, &msize, mbuf);
  mf->Close(mf);
  if (EFI_ERROR(st)) FAIL("read manifest", st);
  if (msize == 0) FAIL("empty manifest", EFI_UNSUPPORTED);
  mbuf[msize] = 0;
  parse_manifest(mbuf, &m);
  if ((!m.stop && (!m.kernel || !m.darwinboot)) || (!m.nWb && !m.part)) {
    Print(L"S2B: manifest needs kernel+darwinboot (unless stageonly) and part (A) or winb (B)\n");
    FAIL("manifest fields", EFI_INVALID_PARAMETER);
  }
  if (!m.stop) {
    norm_path(m.kernel, mKernelPath, sizeof(mKernelPath) / sizeof(CHAR16));
    norm_path(m.darwinboot, mDbPath, sizeof(mDbPath) / sizeof(CHAR16));
  }

  /* 3. internal whole-disk BlockIo (interface section 3 hard rules) */
  st = gBS->LocateHandleBuffer(ByProtocol, &gEfiBlockIoProtocolGuid, NULL, &nh, &hbuf);
  FAIL("locate BlockIo handles", st);
  for (i = 0; i < nh; i++) {
    EFI_BLOCK_IO_PROTOCOL     *bio;
    EFI_DEVICE_PATH_PROTOCOL  *dp;
    CHAR16                    *txt;

    st = gBS->HandleProtocol(hbuf[i], &gEfiBlockIoProtocolGuid, (VOID **)&bio);
    if (EFI_ERROR(st)) continue;
    if (!bio->Media || !bio->Media->MediaPresent) continue;
    st = gBS->HandleProtocol(hbuf[i], &gEfiDevicePathProtocolGuid, (VOID **)&dp);
    if (EFI_ERROR(st)) continue;
    txt = ConvertDevicePathToText(dp, FALSE, FALSE);
    if (!txt) continue;
    w2a(txt, mDpText, sizeof(mDpText));
    FreePool(txt);
    if (!s2b_path_is_internal_nvme(mDpText)) continue;
    if (s2b_find(mDpText, "/HD(")) continue;   /* partition view; want whole disk */
    if (bio->Media->BlockSize != 512) {
      Print(L"S2B: internal disk BlockSize=%u, expected 512\n", (UINT32)bio->Media->BlockSize);
      FAIL("block size", EFI_UNSUPPORTED);
    }
    Print(L"S2B: internal whole-disk #%u LastBlock=0x%lx IoAlign=0x%x MediaId=0x%x\n",
          (UINT32)(nWhole + 1), (UINT64)bio->Media->LastBlock,
          (UINT32)bio->Media->IoAlign, (UINT32)bio->Media->MediaId);
    disk = bio;
    nWhole++;
  }
  FreePool(hbuf);
  if (nWhole != 1) {
    Print(L"S2B: found %u internal whole-disk handles (need exactly 1)\n", (UINT32)nWhole);
    FAIL("disk identity", EFI_NOT_FOUND);
  }

  /* 4. GPT (headers + entries CRC32 inside s2b_gpt_parse) */
  if (s2b_gpt_parse(rd_lba, disk, 512, &mGpt)) FAIL("gpt parse/CRC", EFI_VOLUME_CORRUPTED);
  s2b_guid_text(mGpt.diskGuid, gt);
  Print(L"S2B: GPT disk %a parts=%u usable 0x%lx-0x%lx\n",
        gt, mGpt.nparts, mGpt.firstUsable, mGpt.lastUsable);

  channelB = (m.nWb != 0);
  if (!channelB) {
  /* 5. source partition by GUID (manifest; never by index or alias) */
  for (i = 0; i < mGpt.nparts; i++) {
    s2b_guid_text(mGpt.parts[i].guid, gt);
    if (ieq(gt, m.part)) {
      sp = &mGpt.parts[i];
      Print(L"S2B: source partition %a lba 0x%lx-0x%lx\n", gt, sp->firstLba, sp->lastLba);
      break;
    }
  }
  if (!sp) {
    Print(L"S2B: manifest part %a not in GPT\n", m.part);
    FAIL("partition lookup", EFI_NOT_FOUND);
  }

  /* 6. window (partition-relative inclusive LBA; default whole partition) */
  wFirst = 0;
  wLast  = sp->lastLba - sp->firstLba;
  if (m.winGiven) {
    if (m.winFirst > wLast || m.winLast > wLast || m.winLast < m.winFirst) {
      Print(L"S2B: win %lx-%lx outside partition (0-%lx)\n",
            m.winFirst, m.winLast, wLast);
      FAIL("window bounds", EFI_INVALID_PARAMETER);
    }
    wFirst = m.winFirst;
    wLast  = m.winLast;
  }
  if (wFirst % 8) {
    Print(L"S2B: win start %lx not 4KiB aligned\n", wFirst);
    FAIL("window align", EFI_INVALID_PARAMETER);
  }
  lbaCount = wLast - wFirst + 1;
  if (lbaCount % 8) {          /* round the end down to a page boundary */
    lbaCount &= ~(UINT64)7;
    Print(L"S2B: win end rounded to %lx LBAs (4KiB pages)\n", lbaCount);
  }
  logical = lbaCount * 512;
  pages   = logical / 4096;

  /* 7. pack DBRDISK1 (sparse). Read-only against the internal disk. */
  exNcap  = (pages < S2B_MAX_EXTENTS) ? pages : S2B_MAX_EXTENTS;
  cap     = 32 + exNcap * 16 + logical;
  if (cap > S2B_APP_CAP) cap = S2B_APP_CAP;
  exBuf   = AllocateZeroPool((UINTN)S2B_MAX_EXTENTS * sizeof(s2b_extent));
  scratch = AllocatePool((UINTN)cap);
  if (!exBuf || !scratch) FAIL("alloc pack buffers", EFI_OUT_OF_RESOURCES);
  win1.at  = 0;
  win1.len = logical;
  pctx.b            = disk;
  pctx.partFirstLba = sp->firstLba;
  pctx.winFirstLba  = wFirst;
  pctx.lastLba      = 0;
  pctx.lastErr      = EFI_SUCCESS;
  {
    uint32_t packWhy = 0;
    uint64_t packPage = 0;
    got = s2b_dbr_pack(pg_rd, &pctx, &win1, 1, logical, scratch, cap, exBuf, &exN,
                       &packWhy, &packPage);
    FreePool(exBuf);
    if (got == (uint64_t)-1) {
      Print(L"S2B: pack failed why=%u (1=win 2=media-read 3=extents 4=cap) "
            L"page=0x%lx lba=0x%lx status=%r cap=%lu\n",
            packWhy, packPage, pctx.lastLba, pctx.lastErr, cap);
      FAIL("dbr pack", EFI_OUT_OF_RESOURCES);
    }
  }
  Print(L"S2B: packed blob=%lu extents=%u logical=%lu\n", got, exN, logical);

  /* seedIdentity: the D4 acceptance hook -- the kernel prints
   * native_ram_block_seed_sha256; these two digests must be identical. */
  if (!s2b_seed_identity(scratch, got, dig)) {
    Print(L"S2B: produced blob fails its own validator\n");
    FAIL("self-validate", EFI_DEVICE_ERROR);
  }
  {
    int j;
    for (j = 0; j < 32; j++) {
      static const char H[] = "0123456789abcdef";
      hex[j * 2]     = H[dig[j] >> 4];
      hex[j * 2 + 1] = H[dig[j] & 15];
    }
    hex[64] = 0;
  }
  Print(L"S2B: seed_identity=%a\n", hex);

  {
    /* Determinism probes (round-34): hash the LIVE window directly, twice.
       stream1 must equal seed_identity (blob vs disk); stream1 == stream2
       means reads are stable within one boot. All equal within a boot but
       changing across boots means something WRITES the ESP between boots;
       unequal within a boot means the read path returns inconsistent bytes
       (driver DMA/cache coherency suspect). R1 re-runs 2026-12-27 found
       all four cross-boot digests different with no OS ever booted. */
    s2b_sha256 scs;
    uint8_t d1[32], d2[32];
    uint64_t p;
    int j, ok1 = 1, ok2 = 1;
    s2b_sha256_init(&scs);
    for (p = 0; p < pages; p++) {
      if (pg_rd(&pctx, p, (uint8_t *)mStreamPage)) { ok1 = 0; break; }
      s2b_sha256_update(&scs, mStreamPage, S2B_PAGE);
    }
    s2b_sha256_final(&scs, d1);
    s2b_sha256_init(&scs);
    for (p = 0; p < pages; p++) {
      if (pg_rd(&pctx, p, (uint8_t *)mStreamPage)) { ok2 = 0; break; }
      s2b_sha256_update(&scs, mStreamPage, S2B_PAGE);
    }
    s2b_sha256_final(&scs, d2);
    for (j = 0; j < 32; j++) {
      static const char H[] = "0123456789abcdef";
      hex[j * 2]     = H[d1[j] >> 4];
      hex[j * 2 + 1] = H[d1[j] & 15];
    }
    hex[64] = 0;
    Print(L"S2B: stream_hash1=%a\n", hex);
    for (j = 0; j < 32; j++) {
      static const char H[] = "0123456789abcdef";
      hex[j * 2]     = H[d2[j] >> 4];
      hex[j * 2 + 1] = H[d2[j] & 15];
    }
    hex[64] = 0;
    Print(L"S2B: stream_hash2=%a\n", hex);
    Print(L"S2B: determinism: stream1 %a stream2 ; blob %a stream1\n",
          (ok1 && ok2 && s2b_memeq(d1, d2, 32)) ? "==" : "!=",
          (ok1 && s2b_memeq(dig, d1, 32)) ? "==" : "!=");
  }

  /* 8. runtime copy: must survive ExitBootServices */
  rPages = EFI_SIZE_TO_PAGES(got);
  st = gBS->AllocatePages(AllocateAnyPages, EfiRuntimeServicesData, rPages, &ra);
  if (EFI_ERROR(st)) FAIL("AllocatePages RuntimeServicesData", st);
  CopyMem((VOID *)(UINTN)ra, scratch, got);
  Print(L"S2B: runtime blob at 0x%lx (%lu pages)\n", ra, (UINT64)rPages);

  /* 9. optional diagnostic copy onto the boot volume ESP (not the internal disk) */
  if (m.out) {
    EFI_FILE_PROTOCOL *o;
    UINTN sz = (UINTN)got;
    norm_path(m.out, mOutPath, sizeof(mOutPath) / sizeof(CHAR16));
    st = root->Open(root, &o, mOutPath,
                    EFI_FILE_MODE_READ | EFI_FILE_MODE_WRITE | EFI_FILE_MODE_CREATE, 0);
    if (!EFI_ERROR(st)) {
      EFI_STATUS w = o->Write(o, &sz, scratch);
      o->Close(o);
      if (EFI_ERROR(w)) Print(L"S2B: WARN write %a failed: %r\n", m.out, w);
      else Print(L"S2B: wrote %a (%lu bytes)\n", m.out, (UINT64)got);
    } else {
      Print(L"S2B: WARN create %a failed: %r\n", m.out, st);
    }
  }
  FreePool(scratch);
  } else {
    /* ---- channel B: raw window buffers + URB1 handoff + in-place .adt patch ----
       Windows are addressed strictly by GPT partition GUID (interface section 3);
       only ReadBlocks touches the internal disk (red line). The single write is
       the 16-byte slot patch into <KernelPath>.adt on OUR boot volume. */
    uint8_t *rbPool;
    EFI_PHYSICAL_ADDRESS rbRa;
    uint64_t rbTot;
    uint32_t w;
    Print(L"S2B: channel B, %u window(s)\n", m.nWb);
    for (w = 0; w < m.nWb; w++) {
      s2b_part *wp = NULL;
      UINT64 partLen, bytes;
      uint8_t *buf;
      EFI_PHYSICAL_ADDRESS wa;
      UINTN wPages;
      s2b_sha256 sc;
      uint8_t dg[32];
      uint32_t j;
      for (j = 0; j < mGpt.nparts; j++) {
        s2b_guid_text(mGpt.parts[j].guid, gt);
        if (ieq(gt, m.wb[w].guid)) { wp = &mGpt.parts[j]; break; }
      }
      if (!wp) {
        Print(L"S2B: winb %a not in GPT\n", m.wb[w].guid);
        FAIL("winb lookup", EFI_NOT_FOUND);
      }
      partLen = wp->lastLba - wp->firstLba + 1;
      if (!m.wb[w].cnt || m.wb[w].off >= partLen || m.wb[w].cnt > partLen - m.wb[w].off) {
        Print(L"S2B: winb %a window 0x%lx+0x%lx outside partition (0-0x%lx)\n",
              m.wb[w].guid, m.wb[w].off, m.wb[w].cnt, partLen);
        FAIL("winb bounds", EFI_INVALID_PARAMETER);
      }
      bytes = m.wb[w].cnt * 512;
      wPages = EFI_SIZE_TO_PAGES((UINTN)bytes);
      st = gBS->AllocatePages(AllocateAnyPages, EfiRuntimeServicesData, wPages, &wa);
      if (EFI_ERROR(st)) FAIL("AllocatePages window", st);
      /* Read straight into the page-aligned runtime buffer. AllocatePool only
         guarantees 8-byte alignment and NvmExpressDxe (IoAlign 0xFFF) rejects
         misaligned destinations with EFI_INVALID_PARAMETER -- the same failure
         class that hit channel A's pack_page (round-32 fix). */
      buf = (UINT8 *)(VOID *)(UINTN)wa;
      {
        /* Chunked reads (round-33): the single 16 MiB ReadBlocks was the only
           on-board read pattern not split into small page multiples; OEM NVMe
           drivers can misbehave on huge transfers. Chunk to 1 MiB, each chunk
           retried once after 200 ms -- same pattern proven page-wise by
           channel A. */
        uint64_t done;
        st = EFI_SUCCESS;
        for (done = 0; done < bytes; done += 0x100000) {
          uint64_t len = (bytes - done < 0x100000) ? (bytes - done) : 0x100000;
          st = disk->ReadBlocks(disk, disk->Media->MediaId,
                                wp->firstLba + m.wb[w].off + done / 512,
                                (UINTN)len, buf + done);
          if (EFI_ERROR(st)) {
            gBS->Stall(200000);
            st = disk->ReadBlocks(disk, disk->Media->MediaId,
                                  wp->firstLba + m.wb[w].off + done / 512,
                                  (UINTN)len, buf + done);
          }
          if (EFI_ERROR(st)) break;
        }
        if (EFI_ERROR(st)) FAIL("ReadBlocks window", st);
      }
      s2b_sha256_init(&sc);
      s2b_sha256_update(&sc, buf, (unsigned long)bytes);
      s2b_sha256_final(&sc, dg);
      ZeroMem(&mDescs[w], sizeof(mDescs[w]));
      CopyMem(mDescs[w].partGuid, wp->guid, 16);
      mDescs[w].partLbaStart   = wp->firstLba;
      mDescs[w].windowLbaOff   = m.wb[w].off;
      mDescs[w].windowLbaCount = m.wb[w].cnt;
      mDescs[w].bufferPhys     = wa;
      mDescs[w].bufferBytes    = bytes;
      mDescs[w].blockSize      = 512;             /* confirmed against Media above */
      mDescs[w].mediaId        = disk->Media->MediaId;
      CopyMem(mDescs[w].sha256, dg, 32);
      mDescs[w].coverage = (m.wb[w].off == 0 && m.wb[w].cnt == partLen)
                            ? S2B_RB_COV_FULL : S2B_RB_COV_PARTIAL;
      s2b_guid_text(wp->guid, gt);
      for (j = 0; j < 32; j++) {
        static const char H[] = "0123456789abcdef";
        hex[j * 2]     = H[dg[j] >> 4];
        hex[j * 2 + 1] = H[dg[j] & 15];
      }
      hex[64] = 0;
      Print(L"S2B: win %a off=0x%lx cnt=0x%lx phys=0x%lx bytes=0x%lx cov=%a\n",
            gt, m.wb[w].off, m.wb[w].cnt, (UINT64)wa, bytes,
            mDescs[w].coverage == S2B_RB_COV_FULL ? "FULL" : "PARTIAL");
      Print(L"S2B: win sha256=%a\n", hex);
    }
    rbPool = AllocatePool(S2B_RB_MAX);
    if (!rbPool) FAIL("alloc rb", EFI_OUT_OF_RESOURCES);
    rbTot = s2b_rb_pack(mGpt.diskGuid, (UINT64)(disk->Media->LastBlock + 1), 0,
                        mDescs, m.nWb, rbPool, S2B_RB_MAX);
    if (rbTot == (uint64_t)-1) FAIL("rb pack", EFI_OUT_OF_RESOURCES);
    if (!s2b_rb_validate(rbPool, rbTot)) FAIL("rb self-validate", EFI_DEVICE_ERROR);
    st = gBS->AllocatePages(AllocateAnyPages, EfiRuntimeServicesData,
                            EFI_SIZE_TO_PAGES((UINTN)rbTot), &rbRa);
    if (EFI_ERROR(st)) FAIL("AllocatePages rb", st);
    CopyMem((VOID *)(UINTN)rbRa, rbPool, (UINTN)rbTot);
    FreePool(rbPool);
    rbPhys = (UINT64)rbRa; rbSize = (UINTN)rbTot;
    Print(L"S2B: handoff block %lu bytes at 0x%lx\n", rbTot, rbPhys);

    /* patch <KernelPath>.adt in place: RamBlockWindows <- (phys,len).
       Contract: interface sections 4A-6..8 (pack-time zero slot required;
       DarwinBoot never resizes the tree; kernel adapter re-validates).
       stageonly mechanism rounds skip the patch (no pack-shipped .adt) and
       instead dump the table itself to the boot ESP for cross-checks. */
    if (m.stop) {
      EFI_FILE_PROTOCOL *ho = NULL;
      UINTN hsz = (UINTN)rbTot;
      st = root->Open(root, &ho, L"\\S2B\\handoff.bin",
                      EFI_FILE_MODE_READ | EFI_FILE_MODE_WRITE | EFI_FILE_MODE_CREATE, 0);
      if (!EFI_ERROR(st)) {
        EFI_STATUS w = ho->Write(ho, &hsz, (VOID *)(UINTN)rbRa);
        ho->Close(ho);
        if (EFI_ERROR(w)) Print(L"S2B: WARN handoff.bin write: %r\n", w);
        else Print(L"S2B: wrote \\S2B\\handoff.bin (%lu bytes)\n", rbTot);
      } else {
        Print(L"S2B: WARN handoff.bin create: %r\n", st);
      }
    } else {
    {
      UINTN kl = StrLen(mKernelPath);
      EFI_FILE_PROTOCOL *af = NULL;
      EFI_FILE_INFO *fi;
      UINTN fisz, fsz, rd;
      uint8_t *tb;
      s2b_adt_slot slot;
      UINTN i2;
      if (kl + 5 > sizeof(mAdtPath) / sizeof(CHAR16)) FAIL("kernel path too long", EFI_INVALID_PARAMETER);
      CopyMem(mAdtPath, mKernelPath, (kl + 1) * sizeof(CHAR16));
      StrCatS(mAdtPath, sizeof(mAdtPath) / sizeof(CHAR16), L".adt");
      st = root->Open(root, &af, mAdtPath, EFI_FILE_MODE_READ | EFI_FILE_MODE_WRITE, 0);
      if (EFI_ERROR(st)) {
        Print(L"S2B: cannot open %s for the slot patch (pack step must ship it)\n", mAdtPath);
        FAIL("open adt", st);
      }
      fisz = sizeof(EFI_FILE_INFO) + 256;
      fi = AllocatePool(fisz);
      if (!fi) FAIL("alloc finfo", EFI_OUT_OF_RESOURCES);
      st = af->GetInfo(af, &gEfiFileInfoGuid, &fisz, fi);
      if (EFI_ERROR(st)) FAIL("GetInfo adt", st);
      fsz = (UINTN)fi->FileSize;
      FreePool(fi);
      if (!fsz || fsz > SIZE_16MB) FAIL("adt size", EFI_VOLUME_CORRUPTED);
      tb = AllocatePool(fsz);
      if (!tb) FAIL("alloc adt", EFI_OUT_OF_RESOURCES);
      rd = 0;
      while (rd < fsz) {
        UINTN chunk = fsz - rd;
        st = af->Read(af, &chunk, tb + rd);
        if (EFI_ERROR(st) || chunk == 0) FAIL("read adt", EFI_DEVICE_ERROR);
        rd += chunk;
      }
      if (!s2b_adt_find(tb, (uint64_t)fsz, "chosen/memory-map/RamBlockWindows", &slot)) {
        Print(L"S2B: %s has no RamBlockWindows slot; pack step must pre-place it (adt_slots.py place --no-packedramdisk)\n", mAdtPath);
        FAIL("adt slot", EFI_NOT_FOUND);
      }
      if (slot.payloadLen != 16) FAIL("adt slot length", EFI_VOLUME_CORRUPTED);
      for (i2 = 0; i2 < 8; i2++) {
        tb[slot.payloadOff + i2]      = (uint8_t)(rbPhys >> (8 * i2));
        tb[slot.payloadOff + 8 + i2]  = (uint8_t)((uint64_t)rbSize >> (8 * i2));
      }
      st = af->SetPosition(af, 0);
      if (!EFI_ERROR(st)) { UINTN wsz = fsz; st = af->Write(af, &wsz, tb); }
      af->Close(af);
      FreePool(tb);
      if (EFI_ERROR(st)) FAIL("write adt", st);
      Print(L"S2B: patched RamBlockWindows in %s at byte %lu\n", mAdtPath, slot.payloadOff);
    }
    }
  }
  root->Close(root);

  if (m.stop) {
    Print(L"S2B: STAGEONLY complete; halting in Boot Services (power off when ready)\n");
    for (;;) gBS->Stall(1000000);
  }

  /* 10. start the payload DarwinBoot (UEFI_DRIVER: installs loader protocol) */
  fp = FileDevicePath(li->DeviceHandle, mDbPath);
  if (!fp) FAIL("FileDevicePath darwinboot", EFI_OUT_OF_RESOURCES);
  st = gBS->LoadImage(FALSE, ImageHandle, fp, NULL, 0, &dbHandle);
  FreePool(fp);
  FAIL("LoadImage darwinboot", st);
  st = gBS->StartImage(dbHandle, NULL, NULL);
  FAIL("StartImage darwinboot", st);

  st = gBS->LocateProtocol(&mUniXNULoaderProtocolGuid, NULL, (VOID **)&lp);
  FAIL("LocateProtocol UniXNU loader", st);
  if (lp->Revision < UNIXNU_LOADER_REVISION) {
    Print(L"S2B: loader revision 0x%08x too old\n", lp->Revision);
    FAIL("loader revision", EFI_UNSUPPORTED);
  }

  /* 11. fill the boot request and hand off.
   *     channel A: DarwinBoot fills the RAMDisk/PackedRAMDisk ADT slot from
   *     Request->Ramdisk (pairing rule: that slot must have been pre-placed).
   *     channel B: Ramdisk stays NULL (then the ADT must NOT carry a
   *     RAMDisk/PackedRAMDisk slot -- pack with --no-packedramdisk); the
   *     kernel adapter finds our already-patched RamBlockWindows slot.
   *     DeviceTree/Kexts stay NULL here: DTB provisioning is an open item. */
  ZeroMem(&req, sizeof(req));
  req.Volume      = li->DeviceHandle;
  req.KernelPath  = mKernelPath;
  if (m.args) {
    a2w(m.args, mArgs16, sizeof(mArgs16) / sizeof(CHAR16));
    req.BootArgs = mArgs16;
  }
  if (channelB) {
    req.Ramdisk     = NULL;
    req.RamdiskSize = 0;
    Print(L"S2B: Boot() kernel=%a args=%a channel=B handoffPhys=0x%lx handoffBytes=%lu\n",
          m.kernel, m.args ? m.args : "", rbPhys, (UINT64)rbSize);
  } else {
    req.Ramdisk     = (VOID *)(UINTN)ra;
    req.RamdiskSize = (UINTN)got;
    Print(L"S2B: Boot() kernel=%a args=%a channel=A ramdisk=%lu\n",
          m.kernel, m.args ? m.args : "", (UINT64)got);
  }
  st = lp->Boot(lp, &req);

  /* Boot() returns only on failure -- never reach ExitBootServices then. */
  Print(L"S2B: Boot() returned %r; stopping in Boot Services as designed\n", st);
  return st;
}
