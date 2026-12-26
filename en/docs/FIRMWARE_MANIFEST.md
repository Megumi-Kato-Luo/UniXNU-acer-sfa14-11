# Firmware Manifest

Source decision: `DriverStore/FileRepository` is the reproducible firmware source for this board. The earlier claim that `nvme0n1p4` was the only source is superseded, see `docs/NEGATIVE_RESULTS.md`.
Binaries stay out of this workspace. Proprietary firmware goes only into the board repository `.cache/firmware` directory; Apple private binaries are not distributed.

Extraction command (Windows PowerShell, read-only):

```powershell
Get-ChildItem -Path 'C:\Windows\System32\DriverStore\FileRepository' -Recurse -Include '*.mbn' |
  ForEach-Object { "{0},{1},{2},{3}" -f $_.Directory.Name, $_.Name, $_.Length, (Get-FileHash $_.FullName -Algorithm SHA256).Hash }
```

Collected 2026-12-23, 18 entries. Full result in `evidence/firmware_manifest.csv`.

| Source package (relative to DriverStore/FileRepository) | File | Bytes | SHA256 |
| --- | --- | --- | --- |
| `qcdx8380.inf_arm64_d6cabb718c2947fb` | `qcav1e8380.mbn` | 4607848 | `AF40AA69C9ABB389853F8F4F378F0EC66B3F3591DE94222BD8CAE531F69CB2E2` |
| `qcdx8380.inf_arm64_d6cabb718c2947fb` | `qcdxkmsuc8380.mbn` | 12088 | `28A27CE776A677D7663A92EC12ECF6865620A9722113DC8E8A2950F2C6B7DEDE` |
| `qcdx8380.inf_arm64_d6cabb718c2947fb` | `qcdxkmsucpurwa.mbn` | 12088 | `200A1D642EFE63965BE3251B33817DB197DE593A596DCF1296E38DE9F9BBE4FA` |
| `qcdx8380.inf_arm64_d6cabb718c2947fb` | `qcvss8380.mbn` | 2327144 | `7DB5C12E59FFEDE143E52B6003911A6FD1CB2674003B6E4D442B970F28CDA7DC` |
| `qcdx8380.inf_arm64_d6cabb718c2947fb` | `qcvss8380_pa.mbn` | 2327144 | `85D04E08D10F00FD9CD38FE54C4CC77BDD44679339BF8AD99BD4BF2ED83C6FE7` |
| `qceva8380.inf_arm64_5d6fc05e80d90729` | `evass.mbn` | 1794664 | `C9B007F4A597D76AB72F0B412D617FE833C271364E96E4813C96E55A0CE5DD77` |
| `qcnspmcdm_ext_cdsp8380.inf_arm64_3a193ac6c692a32a` | `qccdsp8380.mbn` | 3195304 | `4A67A03367F2EFF2F8A0E867CA25D2BF2FCD5AEE3E41E2C9F436C804E257C789` |
| `qcnspmcdm_ext_cdsp8380.inf_arm64_4a8c3ebe3aad408a` | `qccdsp8380.mbn` | 3195304 | `4A67A03367F2EFF2F8A0E867CA25D2BF2FCD5AEE3E41E2C9F436C804E257C789` |
| `qcnspmcdm_ext_cdsp8380.inf_arm64_4fcc46a11d78dd9a` | `qccdsp8380.mbn` | 3195304 | `ECD1A7BC64BD05BEAB199DA1058B816E8680CA83EB05EC618392523599F01923` |
| `qcsubsys_ext_adsp8380.inf_arm64_ce3508ff786fe68f` | `qcadsp8380.mbn` | 21805400 | `A8D004CBF1095DDECD8A0ABA0AE2CCCB8951F19560778A0152EA615D4D43BCCE` |
| `qcsubsys_ext_cdsp8380.inf_arm64_d9146ed988022539` | `qccdsp8380.mbn` | 2990504 | `D3877B0CADF55B67DD77610FC7082175CB8E862A96E019553AA4B399D10EAC51` |
| `qctreeextqcom8380.inf_arm64_c3395fc427fc1fd4` | `hdcp1.mbn` | 65624 | `86F3D2AFC9FDCF6FB6A2946CE5B61BA814AC7D82671D9C7EAEB3D8BD0B946ED1` |
| `qctreeextqcom8380.inf_arm64_c3395fc427fc1fd4` | `hdcp2p2.mbn` | 168024 | `5A4C582C981EDFBE7EFA0F0D89B9F99970419D79D26C38507AA0AF8D728D2BF6` |
| `qctreeextqcom8380.inf_arm64_c3395fc427fc1fd4` | `hdcpsrm.mbn` | 53336 | `38C57F4B4102C11770653EFF623ED724E398C58CAB328742D3F55CBE0ECC9A00` |
| `qctreeextqcom8380.inf_arm64_c3395fc427fc1fd4` | `pr_3_wp.mbn` | 855008 | `08CC9E6A23F42E21D37EABCFC5C8FD986A975AC4661A7D5519844A652C55444F` |
| `qcwlanhmt8380.inf_arm64_65dc3a54016c78cf` | `wlanfw20.mbn` | 6053952 | `707A3A7F59010F725E8724CDD66C457FAFC1326FB56899250C152A1A62338AC8` |
| `qcwlanhsp8380.inf_arm64_ac558ccbe216c343` | `wlanfw.mbn` | 4851488 | `1FC4A8816D5AB2F876E0281E0B45BC1B6B9CD70069AF57AB0BB21F3F0DA6CF90` |
| `qcwlanhsp8380.inf_arm64_ac558ccbe216c343` | `wlanfw20.mbn` | 4882432 | `7211702E3A6BEAE354A22603A926987B20C6642D100EE2D880A6D6AB3F8D4201` |

## Two points relevant to development

1. The ADSP blob (`qcadsp8380.mbn`, 21805400 bytes) and three CDSP blobs differ in content (two packages identical, one different). If the XNU side needs remoteproc, first confirm which CDSP variant is required.
2. Two WLAN firmware variants (hmt and hsp) are both present. Which one the device actually loads is unconfirmed and needs on-device `dmesg` or a PCI device ID comparison.

The `8380` in package names corresponds to `sc8380xp`, the same family as the mainline `x1e80100` naming and the baseline `soc_source = "sm8750"`.
