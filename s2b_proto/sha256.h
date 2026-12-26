/* Minimal SHA-256 (prototype use only; parity-checked against shasum in test/run.sh). */
#ifndef S2B_SHA256_H
#define S2B_SHA256_H
#include "s2b_std.h"
typedef struct { uint32_t h[8]; uint64_t bits; unsigned long nl; uint8_t buf[64]; } s2b_sha256;
void s2b_sha256_init(s2b_sha256 *c);
void s2b_sha256_update(s2b_sha256 *c, const void *data, unsigned long len);
void s2b_sha256_final(s2b_sha256 *c, uint8_t out[32]);
#endif
