# R1-A cross-check record (2026-12-27, single-round on-device + host independent verify)

Round: S2b mechanism round R1-A (channel A, stageonly) — **PASSED**.
Build on device: round-32 `S2bStage.efi` (118,784 B, sha256
15883c49b1095127728a7b80ad9252e84872ad94356a33e1f9f802552cbe0be7),
run under the G1 shell via relay `startup.nsh` v6, manifest = R1-A
(`stageonly 1`, `part 874bf997-...aa18` = HD2/ESP, `win 0 65535` = first
32 MiB, `out \S2B\staged.dbr`).

## Device screen (photo evidence/raw/S2B_R1A_success_2026-12-27.jpg,
264,695 bytes, sha256 b3f57f986472d420df83cba98e3764c0952228bf52df97928868ec21b37bfc19)

Key lines as read from the screen:

```
S2B stage v0.1 (channel A, read-only against internal NVMe)
S2B: internal whole-disk #1 LastBlock=0x7738028E IoAlign=0x... MediaId=0x...   (values not fully legible in photo)
S2B: GPT disk ce11a678-da66-496c-bb87-055ca5d8188a parts=4 usable 0x22-0x7738028E
S2B: source partition 874bf997-8ef2-488b-bd4d-eaf80234aa18 lba 0x200800-0x2827ff
S2B: packed blob=29556912 extents=9 logical=33554432
S2B: seed_identity=efbcfc9c83aa751df899a9fac8bfbf9cff47b97b6e7bdd88ae9beddd20171a5b
S2B: runtime blob at 0x2100000 (7217 pages)
S2B: wrote \S2B\staged.dbr (29556912 bytes)
S2B: STAGEONLY complete; halting in Boot Services (power off when ready)
```

The source-partition line matches G1 run4's HD2 device-path row
(`HD(2,GPT,874BF997-8EF2-488B-BD4D-EAF80234AA18,0x200800,0x82000)`)
byte-for-byte.

## Host cross-check (independent binary, built from the same shared logic
but a separate compilation unit; never involved in producing the blob)

Artifact received from the stick (transient; NOT archived in-repo per the
runbook red line — only hashes and probe output are):

```
size    29,556,912 bytes   (= screen "packed blob=" and the wrote-line)
sha256  067ce450eaf770301e63ad4f70d891a436b86cdb2261fa2ea2bbed535dec1f2c
```

```
$ probe validate staged.dbr
VALIDATE OK logical=33554432
$ probe identity staged.dbr
identity efbcfc9c83aa751df899a9fac8bfbf9cff47b97b6e7bdd88ae9beddd20171a5b
```

**seed_identity host == device, character for character.** The blob also
satisfies the DBRDISK1 contract (magic/version/page size/extent
tail-accounting) against the independent validator.

Internal arithmetic consistency: 29,556,912 = 32 (header) + 9*16 (extent
table) + 7,216*4096 (nonzero pages) => 7,216 data pages + header = 7,217
pages, matching the screen's runtime-blob page count. ESP density: 7,216
of 8,192 pages nonzero (~88%), 9 extents.

## Red-line audit for this round

- Internal NVMe: only ReadBlocks issued (whole-disk handle located by
  section-3 device-path rules; BLK3/BLK5/BLK6/BLK9 partition views and the
  USB stick untouched by reads/writes).
- Only write: the boot stick's own ESP (`\S2B\staged.dbr`).
- Firmware settings untouched; stick restored to G1 shell boot afterwards.

## What this proves (evidence levels)

- Section-3 whole-disk identification, GPT parse, unique-GUID partition
  identity, 4 KiB-aligned ReadBlocks staging, DBRDISK1 packer, and
  seedIdentity: **single-round on-device**, cross-verified host-side.
- The D4 acceptance hook ("staged ranges hash SHA-256 identical on both
  sides") is now demonstrated between loader-side packer and an
  independent consumer; the kernel-side half lands with R2.

## Follow-ups

- R1-B (channel B, `winb 874bf997-... 0 32768` + `handoff.bin`) can run on
  the same round-32 binary: swap the manifest, then the host checks
  handoff.bin with rbdesc/rbwin validators and per-window sha256 against
  the screen lines.
- IoAlign exact value was not legible in the success photo; 4 KiB-aligned
  destinations pass on this firmware (proven by this round). Confirm the
  precise mask when it matters for kernel-side DMA work.
- Note: direct-boot with round-32 has not been re-attempted since the
  relay path succeeded; it is expected to work now that the app returns
  cleanly (the earlier "boot failed" dialogs were this app's own error
  returns). Optional confirmation run.
