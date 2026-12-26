/* Minimal Apple-style ADT walker (channel B runtime slot location).
   Layout mirror of the pinned baseline walk (pack-stage1-esp.py visit() and
   DarwinBoot AdtNode()):
     node := u32 nprops | u32 nchildren
     prop := char name[32] | u32 length (low 24 bits) | data | pad to 4
   Every node carries a `name` property. Parity-tested host-side against
   tools/s2b_pack/adt_slots.py (same layout in Python). */
#ifndef S2B_ADT_H
#define S2B_ADT_H
#include "s2b_std.h"

typedef struct { uint64_t payloadOff; uint32_t payloadLen; } s2b_adt_slot;

/* Locate a property along a slash-separated child path ending in the property
   name, e.g. "chosen/memory-map/RamBlockWindows". 1 = found.
   Rejects malformed blobs: out-of-bounds fields, oversized counts, and any
   root node that does not span the buffer exactly (baseline Offset==Size rule). */
int s2b_adt_find(const uint8_t *blob, uint64_t size, const char *path, s2b_adt_slot *out);
#endif
