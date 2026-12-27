## @file
#  Module-only DSC building the two Stage-1 UEFI applications for
#  acer-sfa14-11 from the kit package trees:
#    UniXNU.efi   (UniXNUPkg/Application/UniXNU - menu + unixnu.toml reader)
#    DarwinBoot.efi (DarwinBootPkg/Driver/DarwinBoot - XNU loader, ADT slots)
#  Same host recipe as edk2/S2bStage.dsc (edk2 ad79787 + Arm GNU 13.2,
#  GCCNOLTO + our IntrinsicsLib shim). -Wno-maybe-uninitialized is board
#  toolchain policy for GCC 13 on the kit sources (gcc flags Boot arg Start
#  as maybe-uninitialized at DarwinBoot.c:904; clang builds it clean - the
#  kit's own CI target is CLANGPDB).
#
#  Build (from the edk2 workspace):
#    WORKSPACE=<edk2 tree>
#    PACKAGES_PATH=$WORKSPACE:<kit>/drivers/DarwinBoot:<kit>/package:<repo>/s2b_proto:<repo>/board
#    GCCNOLTO_AARCH64_PREFIX=<toolchain>/bin/aarch64-none-elf-
#    build -a AARCH64 -t GCCNOLTO -p edk2/Stage1Apps.dsc -b RELEASE
##

[Defines]
  PLATFORM_NAME                  = STAGE1_APPS
  PLATFORM_GUID                  = 6b2f4b39-6d2e-4f2a-9a4e-2f5c0b2b0003
  PLATFORM_VERSION               = 0.1
  DSC_SPECIFICATION_VERSION      = 0x0001002C
  OUTPUT_DIRECTORY               = Build/Stage1Apps
  SUPPORTED_ARCHITECTURES        = AARCH64
  BUILD_TARGETS                  = DEBUG|RELEASE
  SKUID_IDENTIFIER               = DEFAULT

[LibraryClasses]
  BaseLib|MdePkg/Library/BaseLib/BaseLib.inf
  BaseMemoryLib|MdePkg/Library/BaseMemoryLibOptDxe/BaseMemoryLibOptDxe.inf
  PrintLib|MdePkg/Library/BasePrintLib/BasePrintLib.inf
  DebugLib|MdePkg/Library/BaseDebugLibNull/BaseDebugLibNull.inf
  DebugPrintErrorLevelLib|MdePkg/Library/BaseDebugPrintErrorLevelLib/BaseDebugPrintErrorLevelLib.inf
  PcdLib|MdePkg/Library/BasePcdLibNull/BasePcdLibNull.inf
  CpuLib|MdePkg/Library/BaseCpuLib/BaseCpuLib.inf
  StackCheckLib|MdePkg/Library/StackCheckLib/StackCheckLib.inf
  StackCheckFailureHookLib|MdePkg/Library/StackCheckFailureHookLibNull/StackCheckFailureHookLibNull.inf
  RegisterFilterLib|MdePkg/Library/RegisterFilterLibNull/RegisterFilterLibNull.inf
  PeCoffLib|MdePkg/Library/BasePeCoffLib/BasePeCoffLib.inf
  PeCoffGetEntryPointLib|MdePkg/Library/BasePeCoffGetEntryPointLib/BasePeCoffGetEntryPointLib.inf
  MemoryAllocationLib|MdePkg/Library/UefiMemoryAllocationLib/UefiMemoryAllocationLib.inf
  UefiBootServicesTableLib|MdePkg/Library/UefiBootServicesTableLib/UefiBootServicesTableLib.inf
  UefiRuntimeServicesTableLib|MdePkg/Library/UefiRuntimeServicesTableLib/UefiRuntimeServicesTableLib.inf
  UefiApplicationEntryPoint|MdePkg/Library/UefiApplicationEntryPoint/UefiApplicationEntryPoint.inf
  UefiDriverEntryPoint|MdePkg/Library/UefiDriverEntryPoint/UefiDriverEntryPoint.inf
  UefiLib|MdePkg/Library/UefiLib/UefiLib.inf
  DevicePathLib|MdePkg/Library/UefiDevicePathLib/UefiDevicePathLib.inf
  HobLib|MdePkg/Library/DxeHobLib/DxeHobLib.inf
  FdtLib|MdePkg/Library/BaseFdtLib/BaseFdtLib.inf
  UniXNULib|UniXNUPkg/Library/UniXNULib/UniXNULib.inf
  CompilerIntrinsicsLib|uefi/IntrinsicsLib/IntrinsicsLib.inf

[Components]
  # Module-level LibraryClasses addition (the INFs themselves stay untouched):
  # GCC 13 emits bare memcpy into its objects; upstream edk2 dropped
  # ArmPkg/CompilerIntrinsicsLib, so the S2b shim (s2b_proto/uefi/IntrinsicsLib)
  # supplies it per module (same fix as the S2bStage round).
  UniXNUPkg/Application/UniXNU/UniXNU.inf {
    <LibraryClasses>
    NULL|uefi/IntrinsicsLib/IntrinsicsLibNull.inf
  }
  DarwinBootPkg/Driver/DarwinBoot.inf {
    <LibraryClasses>
    NULL|uefi/IntrinsicsLib/IntrinsicsLibNull.inf
  }

[BuildOptions]
  GCC:*_*_*_CC_FLAGS = -Wno-maybe-uninitialized
