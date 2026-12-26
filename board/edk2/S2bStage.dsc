## @file
#  Minimal module-only DSC that builds the S2b thin UEFI layer (s2b_proto)
#  against stock MdePkg library instances. Used for the compile-level
#  evidence build (AARCH64). No flash layout; output is the module EFI.
#
#  Build (host: x86_64 macOS + Arm GNU toolchain aarch64-none-elf 13.2):
#    WORKSPACE=<edk2 tree>; PACKAGES_PATH=$WORKSPACE:<repo>/s2b_proto:<repo>/board
#    GCCNOLTO_AARCH64_PREFIX=<toolchain>/bin/aarch64-none-elf-
#    build -a AARCH64 -t GCCNOLTO -p edk2/S2bStage.dsc -b RELEASE
#    (current edk2 dropped GCC5; the GCC-family class names are CpuLib and
#    StackCheckLib as registered below)
##

[Defines]
  PLATFORM_NAME                  = S2B_STAGE
  PLATFORM_GUID                  = 6b2f4b39-6d2e-4f2a-9a4e-2f5c0b2b0002
  PLATFORM_VERSION               = 0.1
  DSC_SPECIFICATION_VERSION      = 0x0001002C
  OUTPUT_DIRECTORY               = Build/S2bStage
  SUPPORTED_ARCHITECTURES        = AARCH64
  BUILD_TARGETS                  = DEBUG|RELEASE
  SKUID_IDENTIFIER               = DEFAULT

[LibraryClasses]
  BaseLib|MdePkg/Library/BaseLib/BaseLib.inf
  BaseMemoryLib|MdePkg/Library/BaseMemoryLibOptDxe/BaseMemoryLibOptDxe.inf
  PrintLib|MdePkg/Library/BasePrintLib/BasePrintLib.inf
  DebugLib|MdePkg/Library/BaseDebugLibNull/BaseDebugLibNull.inf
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
  UefiLib|MdePkg/Library/UefiLib/UefiLib.inf
  DevicePathLib|MdePkg/Library/UefiDevicePathLib/UefiDevicePathLib.inf
  CompilerIntrinsicsLib|uefi/IntrinsicsLib/IntrinsicsLib.inf

[Components]
  uefi/S2bStage.inf
  uefi/S2bStageTest.inf
  uefi/S2bHello.inf
