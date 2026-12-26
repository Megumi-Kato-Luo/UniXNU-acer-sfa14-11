# S2b runbook: internal-NVMe firmware staging, mechanism round (loader alone)

Goal: verify the **entire S2b loader stage on the real machine** — locate the internal
disk by the interface-doc §3 hard rules, read the GPT, stage manifest windows, produce the
DBRDISK1 blob / URB1 handoff table, print digests on screen, put diagnostic files on the
stick. This is the **mechanism round** (`stageonly`): no XNU kernel needed, no root mount,
no DarwinBoot. The kernel handoff round (R2: seed → RAM root) gets its own runbook after
the kit decision and the kernel build.

Rounds:
| round | content | depends on |
| --- | --- | --- |
| **R1-A** | channel A mechanism (packed blob + seedIdentity on screen + `staged.dbr` back) | this runbook |
| **R1-B** | channel B mechanism (URB1 table + per-window SHA-256 + `handoff.bin` back) | one manifest line |
| R2 | DarwinBoot + kernel + `NativeRamBlock` mount, D4 two-side hash compare | XNU build (kit decision) |
| R3 | kernel adapter consuming the handoff | R2 + skeleton wiring (O1–O4) |

Materials:

| file | role | check |
| --- | --- | --- |
| `evidence/build/s2bstage/S2bStage.efi` | first-stage staging app (round-35 adds the cntfrq_el0 print; otherwise identical to round-34) | SHA-256 `c7173633d126e81724c4e079baddc12b5b9166dc575fbd157222a0979c6b4465` (126,976 B; PROVENANCE lists every build) |
| `tools/s2b_uefi/r1a/manifest.txt` | ready R1-A manifest | copy to the stick as `\S2B\manifest.txt` |
| `tools/s2b_uefi/r1b/manifest.txt` | ready R1-B manifest | swap in after the A round |
| the G1 stick | reuse it (FAT32 ESP ready), or rebuild per the G1 runbook | — |

> Note: the host-side QEMU dry run was blocked by a local Homebrew failure
> (negative result 17) — the device R1 round is the first runtime validation, with the full
> logic layer already unit-tested on the host. `S2bStageTest.efi` is the widened-match test
> build for that dry run; **use `S2bStage.efi` on the real machine, always**.

## Step 1: prep the stick (any computer)

On the stick's ESP:

1. **Rename** the existing `\EFI\BOOT\BOOTAA64.EFI` (the G1 shell) to `BOOTAA64.SHELL` (keep it for later debugging).
2. Copy `S2bStage.efi` into `\EFI\BOOT\` and **rename it to `BOOTAA64.EFI`**.
3. Create `\S2B\` and save the `manifest.txt` below into it verbatim.

R1-A (channel A, run this first) `\S2B\manifest.txt`:

```
stageonly  1
part       874bf997-8ef2-488b-bd4d-eaf80234aa18
win        0 65535
out        \S2B\staged.dbr
```

(`part` is HD2 — the 260 MB System/ESP partition, GPT GUID in text form; the window is
its first 32 MB. HD2 is the only partition the firmware ever exposed SimpleFileSystem for,
and its content is boot files. **Never** change this to HD3/HD4 — those are Windows data areas.)

## Step 2: run

Reboot → boot menu (F12) → pick the stick (`UEFI: <name>`). S2bStage starts automatically
and prints progress; it ends halted at `STAGEONLY complete; halting in Boot Services` —
that is success: **hold the power button to shut down, pull the stick**. Expect seconds
to a couple of minutes (32 MB read + pack).

Success lines (fixed order):

```
S2B stage v0.1 (channel A, read-only against internal NVMe)
S2B: cntfrq_el0=<Hz>                                ← since round-35; settles the time base (24 MHz vs 19.2 MHz)
S2B: internal whole-disk #1 LastBlock=0x... IoAlign=0x... MediaId=0x...
                                                    ← since round-32 also shows align mask + media id; exactly one whole-disk line
S2B: GPT disk <guid> parts=4 usable ...
S2B: source partition 874bf997-8ef2-488b-bd4d-eaf80234aa18 lba 0x200800-0x2827ff
                                                    ← independently cross-checkable with run4's HD2 map row
S2B: packed blob=<N> extents=<N> logical=33554432
S2B: seed_identity=<64 hex>                        ← photograph! cross-checked against the file
S2B: stream_hash1=<64 hex>                         ← round-34 probe (live re-read streams, twice per boot)
S2B: stream_hash2=<64 hex>
S2B: determinism: stream1 == stream2 ; blob == stream1   ← expect both ==; a != is the key clue, photograph the screen
S2B: wrote \S2B\staged.dbr (<N> bytes)
S2B: STAGEONLY complete; halting in Boot Services
```

## Step 3: bring back and verify (I do the checking; you just bring the data)

1. Photograph the screen (must include the `seed_identity` line).
2. Paste the stick's `\S2B\` folder (`staged.dbr`) into the conversation.

Mac-side cross-check (proves the loader's blob is independently validatable and the digest
reproducible): `probe validate` should print VALIDATE OK and `probe identity` must equal the
on-screen `seed_identity` (build the probe first via `s2b_proto/test/run.sh`).

R1-B (channel B): after shutdown, replace the manifest with the following and run Step 2
again (success lines include `channel B`, per-window `win sha256=`, `handoff block ... at
0x...`, `wrote \S2B\handoff.bin`):

```
stageonly  1
winb       874bf997-8ef2-488b-bd4d-eaf80234aa18 0 32768
```

The returned 248-byte `handoff.bin` table is parsed by the rbdesc validator on the Mac side
and compared with the screen window by window.

## Stop conditions and failure plan

| screen | meaning | action |
| --- | --- | --- |
| `FAIL open manifest` | `\S2B\manifest.txt` missing/misplaced | redo Step 1.3 |
| `found N internal whole-disk handles (need exactly 1)` | §3 location rules tripped | photograph full screen, archive as negative result |
| `FAIL gpt parse/CRC` | GPT disagrees with the firmware view | photograph; stop using this stick until analyzed |
| `S2B: pack failed why=...` | why=2: media read failed (line carries failing page, absolute LBA and status; one auto-retry already spent); why=4: window too full (>packed cap) | why=2: photograph the whole screen and bring it back — the status code decides; why=4: shrink `win` to `0 32767`, one retry |
| no S2B output at all (black screen / boots Windows) | stick did not boot | check the BOOTAA64.EFI rename and the F12 entry |

At most **two retries** per symptom, then archive as a negative result
(goal / method / observation / boundary / retest condition). If you suspect the firmware
recorded boot-entry changes, only delete entries related to this stick; touch nothing else.

## Red lines (same as porting.toml / the interface doc)

- The internal NVMe is **read-only**: the code only ever issues `ReadBlocks`; no write or
  erase path exists, and none may be "helpfully" added.
- On the stick do exactly what this runbook says; `staged.dbr` is disk content — it does
  **not** enter the repo; we archive hashes and probe outputs under `evidence/s2b/` by default.
- Zero firmware-settings changes (Secure Boot measured False already); boot order untouched
  (pulling the stick restores everything).
- Screen photos and files stay inside this conversation: `handoff.bin` contains physical
  addresses and partition GUIDs (GUIDs are already in the repo); the app never reads or
  prints serials or EUI64 by design.

## Per-round log template (paste after the run)

```
round: R1-A / R1-B
date:
screen: <photo>
key lines: seed_identity=... / win sha256=...
returned: staged.dbr <SHA-256> / handoff.bin <SHA-256>
anomalies: none / <verbatim>
```

## Troubleshooting: `EFI USB Device boot failed.` (observed on device, 2026-12-26)

Situation: F12 picks the stick, `BOOTAA64.EFI` is our S2bStage, and the firmware pops that error (Secure Boot=False; file hash verified identical; the same stick with the G1 shell boots normally). PE-directory comparison shows our image structurally matches the shell (which itself has no certificate table) — root cause open; bisect in two steps:

**E1 control (5 min)**: rename `evidence/build/s2bstage/S2bHello.efi` (20,480 B, sha256 `24b1da2b369c77e532478933633cdb7a294c1bb3ae1452a670d1f5a7f7a108ec`) to `BOOTAA64.EFI` and boot once.
- Screen shows `S2BHELLO: this image was booted...` → the firmware accepts our toolchain's output; the problem is specific to S2bStage (next: the widened test build / size-reduction bisection).
- Still `boot failed` → this firmware's boot manager rejects our toolchain's unsigned outputs directly (proceed to E2; also photograph the firmware's Boot/Security page looking for `Other OS` / `Boot Option Filters` style switches).

**E2 relay run (independent of root cause; gets the R1 data now)**: restore the stick to "G1 shape + S2B folder":
1. Put the G1 shell back as `\EFI\BOOT\BOOTAA64.EFI` (rename `BOOTAA64.SHELL` back).
2. Copy `S2bStage.efi` to the stick as `\S2B\S2BSTAGE.EFI` (8.3 name).
3. Keep `\S2B\manifest.txt` at the R1-A content.
4. Replace the root `startup.nsh` with `tools/s2b_uefi/relay/startup.nsh` (**v6**: the shell auto-executes `\S2B\S2BSTAGE.EFI`; the v5 single-line `if` form was rejected by this shell and has been rewritten as multi-line blocks + `@echo -off` per the NEG16 addendum).
5. Boot into the shell via F12: after the banner, S2bStage runs automatically; expected lines and judging criteria are identical (photograph `seed_identity=`); stageonly halts in Boot Services — hold power to shut down.
6. Bring back `\S2B\` as usual (staged.dbr etc.).

Same for R1-B (swap in the r1b manifest). In relay mode the shell is the bootable (Microsoft-signed-CA) artifact and our app is loaded via Boot Services `LoadImage`, which does not reject unsigned images while Secure Boot is off — this bypasses any boot-manager-level filtering.
**E1 result (2026-12-26 evening)**: `S2bHello.efi` **direct-booted and ran** (the S2BHELLO line appeared) - the firmware accepts our toolchain's outputs, so suspicion converges on an early runtime crash inside S2bStage (prime suspect: `s2b_gpt_parse`'s ~17.5 KiB of local buffers plus the caller's 5.3 KiB `s2b_gpt`, exceeding the firmware's application stack). A **round-24 stack-reduced build** (all big buffers moved to file scope; 102,400 B, sha256 `235c9131...`) is archived: retry R1-A by direct boot with it first; if it still fails, switch to the E2 relay (a crash under the shell prints an exception dump - high information value).

**E1b result (2026-12-26 late night)**: direct boot with the round-24 stack-reduced build still ends in the same firmware dialog - the stack-overflow hypothesis is not confirmed (the single-variable change did nothing). Size is not a boot-manager filter either: the 1,105,920-byte G1 shell direct-boots from the same stick and the same `\EFI\BOOT\BOOTAA64.EFI` path (already verified in diagnostic step 3). Leading remaining hypothesis: **S2bStage crashes or returns early inside StartImage, and the dialog overwrites the console text** (the app prints `S2B stage v0.1...` as its very first action, yet nothing survives on the failure screen). **Next step: go straight to the six E2 relay steps above.** Relay success = R1 data captured on the spot and the problem scoped to something specific to the direct-boot path; relay failure = the screen keeps the scene after the breadcrumb (an `S2B: FAIL <stage>: <code>` line or an exception dump) - photograph every screen and send it to me for an exact fix. The direct-boot path (equally important later for UniXNU.efi) gets closed out after E2 characterizes it.

**E2 first attempt (2026-12-26 23:00)**: relay v5 aborted in the shell with `No matching 'endif' for 'if'` at line 3 — my single-line `if` form violated this shell's dialect (NEG16 addendum); **the app never ran**. The shell itself is healthy (BLK mappings and the `Press ESC...startup.nsh` prompt both present). **v6** issued (multi-line `if` blocks + `@echo -off`, structure unchanged): only replace the root `startup.nsh` on the stick, leave everything else in place, and re-run step 5 of the six.

**E2 second attempt = root cause found (2026-12-26 23:14)**: under the v6 relay the app **ran fully** — breadcrumb `S2B stage v0.1`, internal whole-disk location, GPT parse (parts=4, header CRC32 verified) all worked — then failed with `manifest part 874bf997-... not in GPT` → `FAIL partition lookup: Not Found` and returned to the shell prompt. Root cause is **our own GUID text-form bug**: `s2b_hextext` placed the 4th dash at byte 12 (groups 8-4-4-8-8) instead of the canonical 8-4-4-4-12, so a GPT-rendered GUID could never equal the manifest text (copied from run4's UEFI device path). The disk GUID printed on screen shows exactly the wrong grouping (photo archived at `evidence/raw/S2B_E2_relay_guidfail_2026-12-26.jpg`). **This single bug also explains every earlier direct-boot "failure"**: the app always ran, hit the same lookup failure, returned a non-success from StartImage, and the boot manager's dialog overwrote the console text. No firmware filter, no stack overflow — both hypotheses retire. **Fixed in round-29** (dash at `i==10`; selftest now asserts the canonical form using the real run4 HD2 GUID bytes): host suite ALL PASS; `S2bStage.efi` 102,400 B sha256 `974de510...`, test build `21065665...` (still never on device). **Next step: direct-boot R1-A again with round-29 as `BOOTAA64.EFI` (expected to pass first try)**; relay v6 remains as fallback (swap `\S2B\S2BSTAGE.EFI` to round-29 too).

**E2 third attempt (2026-12-26 23:44, round-29 via relay)**: still `FAIL partition lookup: Not Found`, but **the on-screen disk GUID now prints in canonical 8-4-4-4-12 groups** — the formatter fix verified live. The remaining fault is a **second bug**: `gpt.c` treated GPT entry **offset +0** (the Partition**Type**GUID; ESP=C12A7328-..., Basic=EBD0A0A2-...) as the partition identity, while the unique GUID shown by device paths lives at entry **+16**. The host fixture shared the exact same wrong assumption (unique GUID written at +0), so the suite could never catch it — fixture meta-lesson: **fixtures must be layout-isomorphic to the real structure they emulate**. **Fixed in round-30**: parser reads `e+16` (empty-entry detection stays on the all-zero type GUID at +0 per UEFI 2.11); make_fixture.py now writes ESP/Basic type GUIDs at +0 and unique GUIDs at +16; run.sh gained a **GPT GUID PARITY** section asserting the parser's canonical text equals the fixture unique GUIDs. Host suite ALL PASS; `S2bStage.efi` 102,400 B sha256 `2ba99ccc...`, test build `ad671d30...`; photo evidence `evidence/raw/S2B_E2_relay29_guidfail_2026-12-26.jpg` (283,606 B, sha256 `229294b2...`). **Next run expectation** (round-30, direct boot or relay): a `source partition ... lba 0x200800-0x2827ff` line (cross-checkable against run4's HD2 map row), then packed blob / seed_identity / staged.dbr / STAGEONLY in one pass.

**E2 fourth attempt (2026-12-27 00:02, round-30 via relay) — the anchor line appeared**: the screen showed `S2B: source partition 874bf997-... lba 0x200800-0x2827ff`, byte-for-byte consistent with run4's HD2 row — **section-3 whole-disk location + GPT parse + unique-GUID identity are now proven at single-round on-device level**. One station later the run failed: `pack failed (media read error, or blob > cap 33685536)` (photo OCR renders 33885536; the formula value is 32+8192×16+33,554,432 = 33,685,536). Of the packer's three -1 branches, win/extents/cap are unreachable by construction at this window, so the only live cause is a `ReadBlocks` failure inside the two-pass page reads — and the old message could not distinguish them. **Round-31**: `s2b_dbr_pack` gains `why/whyPage` (1=win 2=read 3=extents 4=cap + failing logical page); UEFI page reads now record the failing absolute LBA and `%r` status and **retry the page once** (transient EFI_TIMEOUT-class errors); channel-B whole-window reads also retry once; selftest asserts the why=READ case. Host suite ALL PASS; material is now `S2bStage.efi` sha256 `86d26f98...`. Photo evidence `evidence/raw/S2B_E2_round30_packfail_2026-12-27.jpg` (286,812 B, sha256 `09152d55...`). **Next-run expectation**: if the retry absorbs a transient error, the round completes in one pass; if it still fails, the new line names `why/page/lba/status` directly — a genuine bad block would be routed around with a different window.

**E2 fifth attempt (2026-12-27 00:25, round-31 via relay) — the diagnostic answered itself**: `pack failed why=2 page=0x0 lba=0x200800 status=Invalid Parameter`. The FIRST page failed with a parameter error (not a device error), still failing after the retry — the signature of edk2 BlockIo's buffer-alignment gate: stock `NvmExpressDxe` advertises `Media->IoAlign = 0xFFF` (4 KiB) and returns `EFI_INVALID_PARAMETER` for misaligned destinations. GPT reads had worked because those static buffers happened to land page-aligned; `pack_page` was a plain static array (16-byte aligned). Channel B's `AllocatePool` (8-byte guarantee) carries the same bug. **Round-32 fixes**: new `S2B_ALIGN` (4096) in s2b_std.h applied to every ReadBlocks destination; channel-B window reads go **straight into the page-aligned RSD buffer** (double copy removed); retries now wait 200 ms first; the whole-disk discovery line prints `IoAlign` and `MediaId` so the next screen confirms the value live. Host ALL PASS; material is `S2bStage.efi` 118,784 B sha256 `15883c49...` (the alignment padding grew the image). Photo evidence `evidence/raw/S2B_E2_round31_packwhy2_2026-12-27.jpg` (258,216 B, sha256 `9795b487...`). **Next-run expectation**: `packed blob= / seed_identity= / wrote staged.dbr / STAGEONLY`; an `IoAlign=0xfff` on screen is itself the on-device confirmation of the alignment hypothesis.

**R1-A result (2026-12-27 00:41, round-32 via relay): PASSED.** The full ladder ran in one pass: `source partition ...` → `packed blob=29556912 extents=9 logical=33554432` → `seed_identity=efbcfc9c83aa751df899a9fac8bfbf9cff47b97b6e7bdd88ae9beddd20171a5b` → `runtime blob at 0x2100000 (7217 pages)` → `wrote \S2B\staged.dbr (29556912 bytes)` → `STAGEONLY complete`. Host cross-check with the independent probe: `validate` OK and `identity` **character-for-character equal** to the screen digest; blob size/hash consistent with the screen (29,556,912 = 32 + 9×16 + 7216×4096 — page accounting self-consistent). Full record: `evidence/s2b/R1A_CROSSCHECK.md` (red line: the blob itself is not archived in-repo, only hashes and probe output; the `staged.dbr` copy at the workspace root is a transfer artifact and may be deleted now). Success screen: `evidence/raw/S2B_R1A_success_2026-12-27.jpg` (264,695 B, sha256 `b3f57f98...`). **Next round: R1-B** — same round-32 binary, swap the manifest to `tools/s2b_uefi/r1b/manifest.txt` (`winb ... 0 32768`); bring back `\S2B\handoff.bin` and I will run the rbdesc/rbwin validators and per-window sha256 against the screen lines.

**R1-B result (2026-12-27 00:51, round-32 via relay): ladder complete, structure fully valid, one open content anomaly.** Screen: `channel B, 1 window(s)` → `win ... cnt=0x8000 bytes=0x1000000 cov=PARTIAL` → `handoff block 144 bytes` → `wrote \S2B\handoff.bin (144 bytes)` → `STAGEONLY complete`. Host `probe handoff` (new subcommand): URB1 structural validation PASS, 144 B = 40+104, every desc field matches manifest/GPT/run4 (record in `evidence/s2b/R1B_CROSSCHECK.md`). **Anomaly**: expanding the R1-A blob into its logical 32 MiB (expansion proven bit-exact because the full expansion hashes to exactly the R1-A seed_identity) and hashing the first 16 MiB gives `40428491...57d21`, while the R1-B desc digest is `aa4d2e1d...16515b` — **not equal**. Two candidate explanations: H1, the ESP's first 16 MiB changed between the two runs (e.g. Windows booted in between — owner asked to confirm); H2, the single 16 MiB ReadBlocks returned different bytes than page-wise reads (OEM driver quirk on huge transfers; this was the only huge read ever on this board). Round-33 switches channel B to 1 MiB chunked reads (channel A unchanged); the discrimination protocol and 2x2 interpretation table are in `evidence/s2b/R1B_CROSSCHECK.md`: two back-to-back boots (R1-B round-33, then R1-A) with **nothing touched on the target machine in between** (manifest swapped only on the Mac) — four hashes and we know who it is. Photo `evidence/raw/S2B_R1B_success_2026-12-27.jpg` (247,552 B, sha256 `84a25a1e...`).

**Four-hash review (2026-12-27 01:15, round-33 back-to-back boots; owner confirms NO OS was ever booted between rounds)**: A-new seed `699a0562...` != A-old `efbcfc9c...` (identical blob size and **identical 9-extent layout**, bytes inside changed); B-new desc `f308f9c2...` != B-old; expanded-A-new first 16 MiB != B-new — **all four digests pairwise different**. The 2x2 lands on "different / same as neither": either the **ESP is written between boots** (firmware maintenance writer), or the **read path is unstable** (driver DMA/cache coherency returning inconsistent bytes). The extent pattern smells like small in-place metadata writes. Discriminator shipped as **round-34**: channel A now hashes the live window twice inside one boot and prints `stream_hash1/stream_hash2/determinism` — equal within a boot while differing across boots ⇒ something WRITES the ESP; unequal within one boot ⇒ the READ PATH itself is unreliable (a big deal for staging; double-read agreement would then be mandatory). Next protocol (full detail in the appended section of `evidence/s2b/R1B_CROSSCHECK.md`): (1) round-34 on the stick, manifest r1a, boot, photograph the FULL screen (three hash lines included), power off; (2) boot the same setup again and photograph; (3) if per-boot drift is confirmed, run again and keep each boot's staged.dbr under a distinct name on the Mac (staged_boot1.dbr...) for a byte-level diff that localizes the writer. Lesson recorded: the earlier pair of blobs was overwritten by name and the diff opportunity lost.

**Determinism verdict (2026-12-27 01:36, round-34, two back-to-back boots, direct boot)**: both runs launched **directly as BOOTAA64.EFI with no dialog at all** (the firmware-filter hypothesis is dead — every historic "boot failed" was our app returning an error). Boot 1: `seed == stream1 == stream2 = 6a0a964af183f3a8e09cb3b8e5c80f5b9afdc24e56e660a5fb16b65a3a77f316`; boot 2: all three equal `704f9fb7f1088c931a07aec3d2278136dc8fbdee4ded695358bca01bee11ae82`. **Reads are perfectly stable within one boot; the ESP's first 32 MiB is written BETWEEN boots — H1 confirmed.** New fact: `IoAlign=0x8 MediaId=0x0` (my earlier 0xFFF read was OCR error — the round-31 INVALID_PARAMETER cause is re-opened; 4 KiB alignment stays as defense in depth. Lesson: a behavior change is not confirmation of a hypothesis.) Methodology consequence: the D4 two-side hash acceptance MUST close within one boot (loader prints seed, kernel re-hashes and compares — already designed that way); cross-boot blob comparisons are leads, not evidence. Photos: `evidence/raw/S2B_R34_boot{1,2}_2026-12-27.jpg` (sha256 `30955de6...`/`c10c2050...`). **Next (localize the writer)**: two more boots (materials unchanged); after each boot copy the stick's `\S2B\staged.dbr` on the Mac to `staged_b1.dbr`/`staged_b2.dbr` and send both back for a byte-level diff that names the written structures.

**The writer, named (2026-12-27 01:51, byte-level diff of the back-to-back pair): CASE CLOSED.** The two blobs have identical extent tables; across the full 32 MiB exactly **one page, two bytes** differ — the DOS write-time field of the root-directory entry for `\PersistentInfo.bin` (LFN; **~70 MiB file**, its data clusters sit just outside the window), decoding to `17:47:46 UTC -> 17:48:58 UTC` — precisely the two boots (01:47/01:49 local, 72 s apart). **Board fact: this firmware writes that persistent log file on the internal ESP on every boot** (its content most likely changes too, just outside our window). Consequently the original round-32 A/B mismatch, the four pairwise-different digests, and the new-pair mismatch are ALL explained by cross-boot drift; H2 and the huge-read theory are fully retired, while within-boot determinism stands. Port implications: any ESP-content forensics must close within one boot and record the boot id; the future macOS ESP will carry this 70 MiB legacy file (harmless, but count it in capacity and volatility). Full data in `evidence/s2b/R1B_CROSSCHECK.md` ("the writer named"). **With that, S2b mechanism rounds R1-A and R1-B are closed out**; next station per the roadmap is R2 (device-repo skeleton + XNU build-host decision + adapter wiring).
