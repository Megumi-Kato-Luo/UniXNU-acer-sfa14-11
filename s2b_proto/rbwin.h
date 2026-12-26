/* Channel B kernel-side adapter CORE (interface doc sections 4/7): the
   device-independent half of the "RamBlockWindows -> block device" adapter.
   The IOKit shell (start/readAsync/reportMediaSize) lives in
   kernel/rbwin_xnu_skeleton.cpp and is design-inference only; everything in
   THIS file is host-compiled and unit-tested.

   Virtual disk model: LBA space [0, wholeDiskLbaCount) of the source disk.
   Reads wholly inside staged windows are served from the loader's buffers;
   any read touching a gap returns an error WITHOUT partial writes (two-pass
   map-then-copy). Windows must be disjoint in absolute LBA space.
   Buffers arrive as physical addresses; a map callback turns them into
   addresses this code can read (host tests: identity; kernel:
   ml_static_ptovirt; the same callback doubles as the liveness gate). */
#ifndef S2B_RBWIN_H
#define S2B_RBWIN_H
#include "s2b_std.h"
#include "rbdesc.h"
#ifdef __cplusplus
extern "C" {
#endif

#define S2B_RBWIN_OK   0
#define S2B_RBWIN_EIO  1   /* unmapped read (gap, or beyond whole disk) */
#define S2B_RBWIN_EBAD 2   /* malformed table / overlap / dead range */

typedef struct {
  uint64_t absLbaStart;    /* window start in whole-disk LBA space */
  uint64_t lbaCount;
  const uint8_t *buffer;   /* mapped, lbaCount * blockSize bytes */
  uint64_t bufferBytes;
  uint8_t  sha256[32];     /* loader-side digest from the descriptor */
} s2b_rb_win;

typedef struct {
  uint64_t wholeDiskLbaCount;
  uint32_t blockBytes;     /* uniform; enforced at setup */
  uint32_t nwin;
  s2b_rb_win win[S2B_RB_MAX_DESC];   /* sorted by absLbaStart, disjoint */
} s2b_rb_state;

/* phys -> readable address, or NULL to refuse (liveness gate). */
typedef void *(*s2b_map_fn)(void *ctx, uint64_t phys, uint64_t len);

int s2b_rb_setup(const uint8_t *block, uint64_t n, s2b_map_fn map, void *ctx,
                 s2b_rb_state *st);

/* two-pass read: map [lba,lba+nblk) to runs first, copy only if fully
   covered. S2B_RBWIN_EIO on any gap. */
int s2b_rb_read(const s2b_rb_state *st, uint64_t lba, uint32_t nblk, void *dst);

/* recompute SHA-256 over every buffer and compare with the descriptor
   digests (the channel-B D4 acceptance hook; kernel logs the first mismatch
   index, never serials). Returns 1 all-match, 0 mismatch (mismatchIdx may
   receive the first bad window), -1 bad state. */
int s2b_rb_verify(const s2b_rb_state *st, uint32_t *mismatchIdx);
#ifdef __cplusplus
}
#endif
#endif
