#include "identify.h"
#include "s2b_std.h"

/* Required prefix; EUI64 inside NVMe() is wildcarded on purpose (redaction rule).
   S2B_TEST_ANY_NVME is ONLY for the QEMU dry-run build (no board PCIe topology
   there); the production build keeps the section-3 contract untouched. */
#ifdef S2B_TEST_ANY_NVME
static const char REQ[] = "NVMe(0x1,";
#else
static const char REQ[] = "PcieRoot(0x6)/Pci(0x0,0x0)/Pci(0x0,0x0)/NVMe(0x1,";
#endif

static const char *EXCL[] = {
  "VenHw(7CCE9C94",   /* virtual block family, identity unresolved (interface doc 3.3) */
  "USB(",             /* the boot stick itself */
  "MemoryMapped(",
  "Fv(",
};

const char *s2b_path_reject_reason(const char *dp) {
  unsigned long i;
  if (!dp) return "null path";
#ifdef S2B_TEST_ANY_NVME
  if (!s2b_find(dp, REQ)) return "no NVMe(0x1,) substring (test build)";
#else
  if (!s2b_prefix(dp, REQ, sizeof(REQ) - 1)) return "prefix not internal-NVMe(seg6/dev0fn0/ns1)";
#endif
  for (i = 0; i < sizeof(EXCL) / sizeof(EXCL[0]); i++)
    if (s2b_find(dp, EXCL[i])) return "excluded family in path";
  return 0;
}

int s2b_path_is_internal_nvme(const char *dp) { return s2b_path_reject_reason(dp) == 0; }
