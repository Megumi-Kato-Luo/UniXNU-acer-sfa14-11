/* IEEE 802.3 CRC32 as used by GPT (reflected, poly 0xEDB88320). */
#ifndef S2B_CRC32_H
#define S2B_CRC32_H
#include "s2b_std.h"
uint32_t s2b_crc32(const void *data, unsigned long len);
#endif
