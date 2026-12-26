# R1-B cross-check record (2026-12-27, functional PASS; content link OPEN)

Round: S2b mechanism round R1-B (channel B, stageonly) — **ladder PASSED**,
but the cross-round content check surfaced an open anomaly (see below).
Binary on device: round-32 `S2bStage.efi` (sha256 15883c49...), relay v6,
manifest = R1-B (`stageonly 1`, `winb 874bf997-...aa18 0 32768` = first
16 MiB of HD2/ESP).

## Device screen (photo evidence/raw/S2B_R1B_success_2026-12-27.jpg,
247,552 bytes, sha256 84a25a1e9c94299b5a217386a41ab8d82c65f32c4477bedc9b19d7a38a717773)

```
S2B: channel B, 1 window(s)
S2B: win 874bf997-8ef2-488b-bd4d-eaf80234aa18 off=0x0 cnt=0x8000 phys=0x...c000 bytes=0x1000000 cov=PARTIAL
S2B: win sha256=<64 hex, photo OCR unreliable>
S2B: handoff block 144 bytes at 0x42e34000
S2B: wrote \S2B\handoff.bin (144 bytes)
S2B: STAGEONLY complete; halting in Boot Services (power off when ready)
```

## Host parse of handoff.bin (authoritative)

```
size   144 bytes
sha256 64a0c864d50f503263d214c47fc8d6ca3d913d7a7786f4fdd99e08b1c68517eb
probe handoff ->
  HANDOFF VALID descCount=1 (40 + 1*104 = 144)
  desc[0] guid=874bf997-8ef2-488b-bd4d-eaf80234aa18 partStart=0x200800
          off=0x0 cnt=0x8000 phys=0xc2d3c000 bytes=0x1000000
          bs=512 media=0x0 cov=PARTIAL
  desc[0] sha256=aa4d2e1daf605ba029f7f9bcd860f10537489997d799964d2d98ac93b016515b
```

URB1 structural validator PASSes; every field matches the manifest, the
GPT, and run4's HD2 row.

## Cross-round content check — MISMATCH (open)

Independent test: expand the R1-A blob (00:41) into its logical 32 MiB and
hash the first 16 MiB — it must equal the R1-B (00:51) window digest.

```
expanded-16MiB sha256 (from R1-A blob) = 4042849115c9538485f469faad753dd17bf3fdca11b9817a8b42263999357d21
R1-B desc sha256                       = aa4d2e1daf605ba029f7f9bcd860f10537489997d799964d2d98ac93b016515b
```

Sanity: the FULL 32 MiB expansion hashes to exactly the R1-A seed_identity
(efbcfc9c...1a5b), so the expansion reproduces the 00:41 logical image
bit-exactly. The mismatch is therefore real given both digests, and one of
two explanations must hold:

- **H1: the ESP's first 16 MiB changed between the two runs** (00:41 and
  00:51). Plausible if the machine booted Windows (or anything else that
  mounts the ESP) between the rounds. Owner was asked to confirm.
- **H2: the single 16 MiB ReadBlocks returned different bytes than the
  page-wise reads** (OEM driver quirk on huge transfers). The A path never
  issues reads bigger than 4 KiB; this R1-B run was the only huge read so
  far.

## Mitigation shipped (round-33)

Channel-B window reads now go in **1 MiB chunks** (page-aligned destination,
one 200 ms retry per chunk) — matching the pattern channel A proved.
Round-33 S2bStage.efi: 118,784 B, sha256
fa92c23b5deed5b5a8f9ea6e4b22a0d5ca55fe14832af7a0ae68ba72d79ad99d
(test build aaaa1ee9..., never on device; map a13a5c54...). Host suite ALL
PASS. Channel A code path is byte-for-byte unchanged from round-32.

## Discrimination protocol (next two boots, no edits on the target machine;
manifest changes are made only from the Mac)

1. R1-B with round-33 -> new handoff.bin + screen win sha256.
2. R1-A with round-33 (A path identical to round-32) -> new seed_identity.

| A-new vs 00:41 seed | B-new vs 00:51 desc | reading |
|---|---|---|
| same | different | H2: huge-read quirk; chunked B is the correct reader |
| same | same | contradictory: re-audit digest code paths |
| different | same as neither | H1: ESP drifting between boots; find the writer |
| different | B-new == A-new slice | H1 + chunked B correct: back-to-back pair is the canonical R1 evidence |

When the ESP is confirmed stable across a back-to-back pair, R1-A and R1-B
join into the two-side acceptance chain for R2 (kernel consumes both and
re-hashes).

## Red-line audit

ReadBlocks only against the internal disk (whole-disk handle per section-3
rules); only write = boot stick's own ESP (handoff.bin). handoff.bin and
staged.dbr at the workspace root are transfer artifacts — not archived
in-repo; hashes and parsed fields above are the archive record.

---

## Re-run results (2026-12-27 01:15, owner confirms NO Windows/OS boot between any rounds)

Round-33 pair (back-to-back boots: R1-B r33 ~01:05, then R1-A r33 ~01:15,
manifest swapped on the Mac only):

```
staged.dbr #2   29,556,912 B (size identical) sha256 5349be0a1805d3e9a90a0a4aaeacd788882dfb1feda595e99f56d5674fcd3755
probe identity  -> seed 699a0562919ed4914e8b19829a36e58f2c257584adfc13552d0ecbcd2a39c2c3   (A-new != A-old efbcfc9c...)
handoff.bin #2  144 B sha256 559cac6d5fa2e89c5a9014591793d4883245909a5d89bf5e58904ff851551fce
probe handoff   -> VALID; desc[0] guid/off/cnt/bytes/cov unchanged; desc sha f308f9c22650db3f78980011f38f12c4f4b03033d8e9b9d19528dfd680801e4f   (B-new != B-old aa4d2e1d...)
expanded A-new first 16 MiB sha = c3a1bd194eca55f72a8dbd24fd349e679146f093db5953a344949eacc443a908   != B-new  -> NEW PAIR ALSO MISMATCH
```

Table row: "different / same as neither" → **H1 per-boot ESP drift, or read
instability** (the 2x2 could not separate them; both candidates keep all
observations). Note extent structure stayed IDENTICAL across A-old/A-new
(9 extents, same positions/lengths) — only bytes inside differ: pattern of
small in-place writes (e.g. FAT/FSInfo-type metadata), not wholesale change.
Lesson recorded: per-boot artifacts must be kept under distinct names (the
00:41 blob bytes were overwritten before diffing).

## Decisive discriminator shipped (round-34)

Channel A now hashes the LIVE window twice inside one run (stream_hash1 /
stream_hash2) and prints comparisons against the blob seed:

- stream1 == stream2 == seed within a boot, but seeds differ across boots
  -> something WRITES the ESP between boots (firmware maintenance writer).
- stream1 != stream2 (or != seed) within one boot -> the READ PATH returns
  inconsistent bytes (driver DMA/cache coherency suspect).

Round-34 S2bStage.efi: 126,976 B sha256
c33c810cf1976203dae0432c681b18adcbd33bc07608e56ce2ec36374fac124a
(test build f379cddf..., never on device). Host suite ALL PASS.
Channel A/B staging semantics unchanged from round-33.

## Protocol for the next two boots

1. Put round-34 on the stick as \S2B\S2BSTAGE.EFI; manifest stays r1a.
   Boot, photograph the FULL screen (seed + both stream lines + the
   determinism line), power off.
2. Boot the SAME setup again, photograph again.
3. If per-boot drift is indicated, run once more and copy each boot's
   staged.dbr to the Mac under distinct names (staged_boot1.dbr,
   staged_boot2.dbr, ...) for a byte-level diff that localizes the writer.

---

## Determinism verdict (2026-12-27 01:36, round-34, two boots) — H1 CONFIRMED

Both runs launched directly as \EFI\BOOT\BOOTAA64.EFI (the historic
"boot failed" dialog never reappears once the app returns cleanly — the
firmware-filter hypothesis is dead, root cause was always our own bug chain).

Boot 1 (photo evidence/raw/S2B_R34_boot1_2026-12-27.jpg, 243,859 B,
sha256 30955de6376c3a472e0dd27f5f9368e521464e4e8630b161194671a9f1e7227c):

```
seed_identity=6a0a964af183f3a8e09cb3b8e5c80f5b9afdc24e56e660a5fb16b65a3a77f316
stream_hash1 == stream_hash2 == seed_identity   (determinism: == ; ==)
```

Boot 2 (photo evidence/raw/S2B_R34_boot2_2026-12-27.jpg, 295,712 B,
sha256 c10c205091409a38b888d90b66c5a5e6887b226143f58f14c0a6a2bb246c55cf):

```
seed_identity=704f9fb7f1088c931a07aec3d2278136dc8fbdee4ded695358bca01bee11ae82
stream_hash1 == stream_hash2 == seed_identity   (determinism: == ; ==)
```

Conclusions:
- Reads are fully stable WITHIN each boot (three digests identical in both
  photos). H2 (read-path instability) is set aside; H2-lite (deterministic
  per-boot wrong bytes) stays open only for the old round-32 huge-read pair.
- The ESP's first 32 MiB changes BETWEEN boots: H1 confirmed — something
  writes the ESP during boot/handoff.
- New fact: whole-disk media prints **IoAlign=0x8, MediaId=0x0** (previously
  mis-guessed 0xFFF from OCR). Round-31's EFI_INVALID_PARAMETER cause is
  therefore re-opened; 4 KiB alignment is kept as defense in depth.

Next: localization protocol. Two round-34 boots; after each boot copy the
stick's \S2B\staged.dbr to the Mac under distinct names (staged_b1.dbr,
staged_b2.dbr). Byte-diff of the two expansions pins the written structures
(extent/sector patterns identify the writer: firmware maintenance vs OS
hiberfil/rescan behavior).

---

## The writer named (2026-12-27 01:51, byte-level diff of a back-to-back pair)

Two more round-34 boots (local ~01:47 and ~01:49), blobs kept under distinct
names on the Mac:

```
staged1.dbr  29,556,912 B  sha256 13b4564ce2d60e336565f999af5938aa3f1444fc316d534cdfa95d77e1fe1edf  (expanded 6222d23b...)
staged2.dbr  29,556,912 B  sha256 7f71005eb3dd40cc29e481045a2f8219d7fd7acb60e6a2cee8908593ce39132a  (expanded 2d80fac3...)
```

Diff result: extent tables identical (9 extents); across the FULL 32 MiB
logical window exactly ONE 4 KiB page differs (page 1024) and within it
exactly TWO bytes (0x400096-0x400097).

Decoding: page 0x400000 is the ESP data-area first cluster = the root
directory. The entry at 0x400080 is `PERSIS~1BIN` (LFN `PersistentInfo.bin`,
attribute archive, size 0x04600000 = 73,400,320 B ~ 70 MiB, first cluster
0x1C3D — its data lies just beyond our 32 MiB window). Entry bytes 22-23 =
DOS last-write TIME; the two changed bytes decode to:

```
staged1: 2026-12-26 17:47:46 UTC (= 01:47:46 local)   <- boot A
staged2: 2026-12-26 17:48:58 UTC (= 01:48:58 local)   <- boot B, 72 s later
```

Creation/access fields, date, cluster and size are unchanged. Verdict:
**the firmware writes (or appends to) \PersistentInfo.bin on the ESP on
every boot** — inside our window the visible footprint is the directory
entry's write-time update; the 70 MiB file's own data sits outside the
window and almost certainly changes too.

All prior observations now have ONE explanation (per-boot ESP writes):
- original R1-A vs R1-B digest mismatch (two different boots) — explained;
- four pairwise-different digests — explained;
- within-boot determinism (round-34 streams) — unaffected.
H2 (read-path instability) is fully set aside; no huge-transfer theory
needed. H2-lite also retired: the round-32 A/B mismatch was drift, not
the 16 MiB read.

Consequences for the port:
- ESP-dependent staging must always close within ONE boot (already the
  design).
- Board fact: Qualcomm/Acer firmware maintains a ~70 MiB
  \PersistentInfo.bin log file on the System/ESP partition; expect it in
  any ESP content and account for its volatility in cross-round work.
- Channel-B window digests and any disk-content evidence must record the
  boot they came from.
