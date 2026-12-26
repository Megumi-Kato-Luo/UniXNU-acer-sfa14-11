/* S2bHello: minimal UEFI application built with this workspace's exact
   toolchain (GCCNOLTO AARCH64 + GenFw), used ONLY as a boot-capability
   control against "EFI USB Device boot failed" on the target firmware.
   Prints one line and returns success. */
#include <Uefi.h>
#include <Library/UefiApplicationEntryPoint.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>

EFI_STATUS
EFIAPI
S2bHelloMain (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  Print(L"S2BHELLO: this image was booted by the firmware and ran.\n");
  gBS->Stall(3000000);   /* 3 s so the line is visible */
  return EFI_SUCCESS;
}
