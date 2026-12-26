/* Compiler intrinsics shim for the edk2 GCC AARCH64 build of S2bStage.
   GCC 13 with -fno-builtin emits real memcpy calls from value copies inside
   MdePkg BasePrintLib; this upstream no longer ships ArmPkg's
   CompilerIntrinsicsLib, so the board package provides the symbols.
   Straight loops only: correctness first, these paths are cold at pack time. */

void *memcpy(void *dst, const void *src, unsigned long n) {
  unsigned char *d = dst;
  const unsigned char *s = src;
  unsigned long i;
  for (i = 0; i < n; i++) d[i] = s[i];
  return dst;
}

void *memset(void *dst, int c, unsigned long n) {
  unsigned char *d = dst;
  unsigned long i;
  for (i = 0; i < n; i++) d[i] = (unsigned char)c;
  return dst;
}

void *memmove(void *dst, const void *src, unsigned long n) {
  unsigned char *d = dst;
  const unsigned char *s = src;
  if (d == s || n == 0) return dst;
  if (d < s) {
    unsigned long i;
    for (i = 0; i < n; i++) d[i] = s[i];
  } else {
    unsigned long i = n;
    while (i--) d[i] = s[i];
  }
  return dst;
}

int memcmp(const void *a, const void *b, unsigned long n) {
  const unsigned char *x = a;
  const unsigned char *y = b;
  unsigned long i;
  for (i = 0; i < n; i++)
    if (x[i] != y[i]) return (int)x[i] - (int)y[i];
  return 0;
}
