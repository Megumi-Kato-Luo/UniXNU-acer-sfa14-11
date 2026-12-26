# Mac-side Handoff Notes

This workspace contains no buildable code. The Mac side receives data, structural placeholders, and a pending collection checklist.

## Pre-work search

Per `UniXNU/LLM-Docs` CONTRIBUTING section 1, search these entries before starting:

- `native-metal/README.md`, `native-metal/TODO_TRACKER.md`, `native-metal/MACOS_METAL_BUNDLE_CONTRACT.md`
- `native-metal/HYBRID_PAGE_TABLE_AND_DPU.md` (16 KiB CPU page table plus Adreno 4 KiB SMMU) and the DPU 9.0 document
- `m2v/GPU_BOOT_ARGS_REFERENCE.md` (boot args and process environment variables lookup entry)
- Baseline `ccmd16/UniXNU-yoga-slim7x` `porting.toml` and `dts/yoga_slim7x.dts`

When a similar record is hit, first check the commit SHA, device model, system version, and test conditions, then decide whether retesting is needed.

## Gates

- Code PRs stay Draft until self-testing passes; do not move them to Ready for Review.
- Cross-link the code PR and the LLM-Docs PR; the LLM-Docs side lists all linked PRs.
- Record status and verification separately: progress status plus build, unit test, and on-device each marked on its own. Every entry in this workspace currently has only two levels: source review, and single-round on-device (Windows side).
- Negative results go into the record. Fifteen entries exist (including the 2026-12-24 corrections and additions), see `docs/NEGATIVE_RESULTS.md`.
- Keep Chinese and `en/` mirrors in sync; commit titles use `Docs: Capitalized complete sentence`.
- De-identification: no personal usernames, local absolute paths, serial numbers, or credentials. Repositories are written as `org/repo`; commits keep the full SHA.
- External citations require a complete fetch: check HTTP status, byte count and SHA256, keep the snapshot in `evidence/upstream/` and register it in `provenance.csv`. A rate-limit error page or a redirect is not file content.

## Structural reference baseline

From `ccmd16/UniXNU-yoga-slim7x` (HEAD `2ad5ffd9a88fc9cc5e6eb3a124ef29a65edeb5f5`):

- Repository layout: `board.toml`, `configs/`, `dts/`, `patches/`, `package/`, `scripts/`, `tests/`, `tools/`, `.github/workflows/`, `porting.toml`, `feeds.toml`, `local.toml.example`, `proprietary-files.txt`, `AGENTS.md`
- `porting.toml` `[[area]]` fields: `id`, `status`, `components`, `paths`, `inputs`, `configuration`, `procedure`, `findings`, `completion`, `limits`, `next_action`, `evidence` (each entry has `kind`, `reference`, `result`)
- Proprietary firmware lives under the root `.cache/firmware` directory and is Git-ignored
- The external USB ESP is built by `.github/workflows/stage1-kernel.yml`; `scripts/package.sh` runs `unixnu release` and produces an Android boot image, not the USB ESP

## Data the Mac side must add

Execute groups C, D, and E of `docs/TODO_EVIDENCE.md` and fill results into `docs/HARDWARE_FACTS.md`. Group C (bus, GPIO, interrupt, SMMU, remoteproc, PCI) runs on the target hardware and cannot be completed from the Windows side.

## Inputs confirmed usable

- Manifest and hashes of the 18 firmware blobs (`docs/FIRMWARE_MANIFEST.md`)
- Partition layout and panel model (`evidence/`)
- The two ACPI nodes and registry parameters for I2C HID (`board/i2c-map.md`)
