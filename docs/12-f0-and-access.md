# Boost mode at 480 Hz. What can we test with the case closed?

This study covered external control of stock firmware. Only UART gave direct
access to block 9. The [later USB update](22-osd-hardware.md) installs a
specific menu switch for `0x24`. It provides no general register interface.
Use the [column test](../tools/column-test.html) for an optical check.
The [follow-up analysis](13-f0-limits.md) checks all 256 sharpness values and reconstructs the likely write order.

## The effect of F0

The [13 December tests](16-boost-position.md) found that F0 can change which input
columns contribute to the count. The comparison below predates those tests.

The [00:58:50 comparison](../data/logs/cmp_log.txt) started with `20=82` and `F0=00`.
The script set and checked both bytes for each measurement. Each input had two rounds.
For each configuration, average its two vertical pattern counts (V). Then take the absolute
difference between `20=80` and `20=82`. The table gives this difference in millions of counts.

| Input | F0=00 | F0=01 |
|---|---:|---:|
| 120/136 | 1.121 | 0.517 |
| 100/156 | 82.930 | 0.768 |
| 60/196 | 45.204 | 1.238 |
| 40/216 | 107.992 | 0.456 |
| 0/255 | 104.234 | 0.482 |
| Mean | **68.296** | **0.692** |

The mean difference fell **98.99%**. The largest change was at 40/216. In separate rounds the
differences there fell from 108.075 to 0.470 and from 107.910 to 0.443 million.
The reduction measures how strongly the counter responds to changing bit 1 of register 20.
It gives no percentage for blur reduction. F0 could select a different processing path or change
what the counter sees. It also moves the horizontal pattern count (H). At 40/216 with `20=82`,
H fell from 112.05 to 97.88 million. At 0/255 H is zero, so a V/H ratio is undefined.

## What the byte sweep missed

In the [00:52:56 sweep](../data/logs/b9soft_log.txt), the immediate hold masks were as follows.
A set bit means the read immediately after a write matched the trial value.

```text
Register  F0 F1 F2 F3 F4 F5 F6 F7 F8 F9 FA FB
Mask      01 FF 00 FF 00 FF 00 FF 00 FF 00 0F
End byte  00 00 80 00 80 00 80 00 80 00 80 00
```

This fits five fields starting at F2, F4, F6, F8 and FA. The last high byte accepted only four bits.
Both XG32 firmware versions use 16-bit writes at 15 distinct offsets with a literal selector 9.
The sweep skipped 18 and 1A. Of the 13 remaining offsets, **12** showed the same delayed bit 7
change as F2. BE was the exception. This supports a paired write mechanism. No firmware call
identified the purpose, order of commit or bit layout of these five possible fields.

The sweep tested F0 bit 0 first and restored it. All 36 successful high-byte trials at F3, F5,
F7, F9 and FB then ran with F0 set back to zero. V stayed between 183.9 and 185.1 million.
The later comparison varied 20 and F0 only. The [01:00:26 probe](../data/logs/wonly_log.txt)
again tested F0 separately. **None of these runs varied one complete pair with F0 held at 01.**

At 120/136 with `20=82, F0=01`, V was 199.4 million before the sweep reached F2.
The two subsequent runs gave 191.3 million each. The end check also found changes at D0, D3,
D5, D7 and DA. There was no simultaneous full dump. The change cannot be assigned to any one pair.

## Four stock firmware images

The scan covers direct SPARC calls to the byte, masked byte and word writers. The short search
stops at control flow changes. For the remaining register arguments, the script checks the MOV
instructions identified by manual tracing. At MCM105 address 100CF0, for example, the branch at
100CB0 uses the value 5B in its delay slot and skips a later assignment of 5E.

| Build | Word writer | Direct writer calls | Register sources checked manually | Selectors unknown in short scan |
|---|---:|---:|---:|---:|
| XG32UCWMG MCM103 | E588C | 380 | 11 | 188 |
| XG32UCWMG MCM105 | E8918 | 380 | 11 | 188 |
| PG32UCDP MCM106 | D9EA0 | 406 | 9 | 187 |
| XG27UCGR MCM102 | D56FC | 184 | 11 | 112 |

Across 1,350 call sites, the only register starts at or above D0 were D0 and D1.
The PG32 and XG32 share the same 15 literal selector 9 word offsets. The XG27 has a different
eight-entry bank table and no literal selector 9 calls in this scan. Each main program had ten
aligned SETHI matches for the page at CF009800 and none for CF01F400. Computed addresses, indirect
calls, alternate control flow, other processors and other writers remain outside this result.

## DDC/CI and VividPixel

For each build, the emulator starts at the Set VCP dispatch table with feature 87h and a
decoded value from 0 to 100. It runs both calls in the selected case and stops before the
branch to shared code. Each trial starts with fresh RAM, bank 0 register 20 at 80 and a marker
in block 9. This models one software state. It does not simulate the bus, panel or later tasks.

All **404** trials wrote register 20 in banks 0 through 7 only. For MCM105 the two direct
writes to 20 in the scan are the masked initialization at 1005AC and the byte write at EA364.
The latter takes a selector from EA308. Its sole direct caller at 14BCC0 passes 8 in the
RESTORE instruction. The other three builds have the same selector at both sites.

The [saved dumps](../data/register-dumps) agree at the low and high limits. Banks 0 through 7
read DF at 0 and CF at 100. In the Boost capture they read 80. Block 9 register 20 read **82**
in all three captures. F0 through FB were zero in block 9 in all three. These captures do
not establish the power-on default.

## USB

The local ASUS updater library builds commands E0, ED, EE and EF for a transfer. Its read
wrapper accepts a buffer and length. The previous hub trace reached the power delivery
controller. Neither trace established a scaler register address.

The embedded 8051 programs provide a comparison. The table shows code offsets relative to the
embedded image. All three code paths test the command byte at 057D. The last column lists only
the matching updater commands.

| Firmware | First comparisons | Second comparisons | Byte switch | Matching commands across all three |
|---|---:|---:|---:|---|
| XG32 MCM103 and MCM105 | 38AF | 38F2 | 4AC6 | None |
| XG27 MCM102 | 2E82 | 2F72 | 356D | E0 ED EE EF |

The XG27 provides a positive control for the search. EE appears in the comparisons and is
absent from the switch. Searching a switch alone would miss it. The XG32 branches handle
B0/B3 and B1/B5/2A. Its switch includes B0, B2, B3, B4, B6 and B7 alongside standard commands.

The XG32 embedded windows at 1F5D78 and 1FBBB8 match for 93F0 hex bytes. The separate USB
images at flash 30000 also match. Their three identified Keil byte switches lack these four
updater commands. Other command parsers or operating modes may exist. VCP DD on MCM105 sets
mode flags and schedules action 23. No live register operation was demonstrated. These results
give no reason to switch to update mode or install firmware from another model.

## Next measurement

1. At 1920 × 1080 and 480 Hz, photograph the isolated line at 40/216 and 100/156.
   Keep the reference strips in the photo. Use the same exposure and focus for later comparisons.
2. If UART is accessible, first save a fresh block 9 dump. Confirm input width 1920,
   both output widths 3840 and heights 1080. Compare with the [previous audit](11-boost-audit.md).
3. The first controlled comparison is F0 off and on with all other bytes fixed at their
   verified baseline. Record the optical line profile and both counters. Check that the full
   state and picture return to baseline. A change in the counter alone is insufficient.
   Defer pair changes until this control works. Avoid the old broad sweep.

## Reproduce

Python 3 runs the log checks. The firmware comparison also requires Unicorn 2.1.4 and original
USB-stick containers. It checks full file hashes and runs in memory. It opens no device.

```powershell
python tools/audit_boost.py
python -m unittest discover -s tests -v
python tools/firmware/compare_scalers.py MCM103/XG32UCWMG.bin MCM105/XG32UCWMG.bin PG32UCDP_MCM106.bin ASUS_XG27UCGR_MCM102.bin
```
