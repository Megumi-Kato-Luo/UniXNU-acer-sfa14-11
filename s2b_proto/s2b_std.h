/* s2b_std.h: dependency-free base for the shared logic layer.
   Host builds get stdint/stddef; edk2 builds define S2B_UEFI and get typedefs.
   No <string.h>: byte helpers below are portable and visible to both. */
#ifndef S2B_STD_H
#define S2B_STD_H

#ifdef S2B_UEFI
#include <Uefi.h>
typedef UINT8  uint8_t;
typedef UINT16 uint16_t;
typedef UINT32 uint32_t;
typedef UINT64 uint64_t;
#define S2B_NULL 0
#else
#include <stdint.h>
#include <stddef.h>
#define S2B_NULL NULL
#endif

/* Destination buffers handed to EFI_BLOCK_IO.ReadBlocks must satisfy
   Media->IoAlign; the stock edk2 NvmExpressDxe advertises 0xFFF (4 KiB) and
   returns EFI_INVALID_PARAMETER otherwise (board symptom 2026-12-27: page 0
   at a 16-byte-aligned static buffer failed, while page-aligned GPT buffers
   succeeded). Every buffer below that can be a ReadBlocks destination gets
   this alignment explicitly. */
#define S2B_ALIGN __attribute__((aligned(4096)))

static __inline__ int s2b_memeq(const void *a, const void *b, unsigned long n) {
  const uint8_t *x = (const uint8_t *)a; const uint8_t *y = (const uint8_t *)b; unsigned long i;
  for (i = 0; i < n; i++) if (x[i] != y[i]) return 0;
  return 1;
}
static __inline__ void s2b_copy(void *d, const void *s, unsigned long n) {
  uint8_t *x = (uint8_t *)d; const uint8_t *y = (const uint8_t *)s; unsigned long i;
  for (i = 0; i < n; i++) x[i] = y[i];
}
static __inline__ void s2b_zero(void *d, unsigned long n) {
  uint8_t *x = (uint8_t *)d; unsigned long i;
  for (i = 0; i < n; i++) x[i] = 0;
}
static __inline__ unsigned long s2b_len(const char *s) {
  unsigned long n = 0; while (s[n]) n++; return n;
}
/* prefix compare, first n chars, NUL-terminated inputs */
static __inline__ int s2b_prefix(const char *h, const char *p, unsigned long n) {
  unsigned long i;
  for (i = 0; i < n; i++) { if (h[i] != p[i]) return 0; if (!p[i]) break; }
  return 1;
}
static __inline__ const char *s2b_find(const char *h, const char *n) {
  unsigned long hl = s2b_len(h), nl = s2b_len(n);
  unsigned long i;
  if (!nl) return h;
  for (i = 0; i + nl <= hl; i++) if (s2b_memeq(h + i, n, nl)) return h + i;
  return S2B_NULL;
}
static __inline__ void s2b_hextext(const uint8_t *g, char *out) { /* 16 bytes -> 36 chars + NUL, mixed-endian GUID text form (8-4-4-4-12) */
  static const char H[] = "0123456789abcdef";
  static const int SEQ[16] = {3,2,1,0, 5,4, 7,6, 8,9,10,11, 12,13,14,15};
  int i, k = 0;
  for (i = 0; i < 16; i++) {
    /* dashes after byte groups 4/2/2/2 (i.e. before indices 4,6,8,10); a
       wrong 4th dash position (12) corrupted every GUID on 2026-12-26 and
       made the device-side manifest partition lookup fail. */
    if (i == 4 || i == 6 || i == 8 || i == 10) out[k++] = '-';
    out[k++] = H[g[SEQ[i]] >> 4];
    out[k++] = H[g[SEQ[i]] & 15];
  }
  out[k] = 0;
}
#endif
