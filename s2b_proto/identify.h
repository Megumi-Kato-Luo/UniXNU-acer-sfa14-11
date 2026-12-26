/* Device identification rules from docs/S2B_RAMBLOCK_INTERFACE.md section 3 (host model).
   On-device this becomes a UEFI device-path node walk; the predicates are identical.
   Never key on BLKx/FSx aliases, EUI64, or serials. */
#ifndef S2B_IDENTIFY_H
#define S2B_IDENTIFY_H
int s2b_path_is_internal_nvme(const char *devicePathText);
/* reason codes for logging (all redacted, no serials) */
const char *s2b_path_reject_reason(const char *devicePathText);
#endif
