# Boost mode at 1920 × 1080 and 480 Hz

**Update.** The later [live tests](17-boost-copy.md) identified a copy setting at `24=02`.
The [MCM103 OSD switch](22-osd-hardware.md) now controls that setting on the monitor.
The earlier captures reviewed below were insufficient to establish a hardware limit.
Two errors changed the interpretation of the original tests. The firmware treats selector 8 as a broadcast for writes.
The sweep could also leave a pending byte in the scaler after a failed readback check.

This review used the existing captures and stock firmware. It did not change a monitor.

## Which setting deserves an optical check?

The [comparison at 23:36:54 on 6 December](../data/logs/cmp_log.txt) contains two rounds of five configurations.
The original search used three gray pairs. The later comparison repeated those pairs and added five more.
For each pair, average the two vertical readings (V) and the two horizontal readings (H) separately.
The first two columns below give the mean of `abs(V/H − 1)`. The last column checks whether the horizontal
reference moved relative to stock under the same test, using `abs(H/H_stock − 1)`.

| Block 9 register 0x20 | Original three | Five extra pairs | H change on the extra pairs |
|---|---:|---:|---:|
| 0x80 stock | 25.88% | 20.80% | 0.00% |
| 0x82 previous pick | 23.27% | 43.90% | 0.10% |
| 0x9E original search winner | 4.68% | 53.25% | 1.62% |
| 0x99 | 7.75% | 11.82% | 1.28% |
| **0x69** | **7.39%** | **5.95%** | **2.73%** |

The extra pairs were 110/146, 80/176, 40/216, 128/160 and 30/90. At 40/216 the ratios were 1.013 for
`0x69`, 1.698 for `0x82` and 2.160 for `0x9E`. At 30/90 they were 0.926, 0.471 and 0.002 respectively.
The change in H for `0x69` reaches about 6% at 40/216. The run did not include black/white.
These are differences in a nonlinear counter. A smaller difference does **not** establish less visible blur.

Across all eight gray pairs, the mean mismatch was 6.49% for `0x69`, 10.29% for `0x99`, 22.70% for stock,
35.04% for `0x9E` and 36.16% for `0x82`. Adding the original penalty for a change in H relative to
`0x82` leaves `0x69` first on the five extra pairs. It scored 0.086 per pair, followed by `0x99` at 0.131.

There is a useful control for `0x69`. In the [256-value sweep](../data/logs/val20_log.txt), all 64 values with
bits 5 and 6 set produced a narrow range of vertical readings. Changing bit 5 alone from stock gives `0xA0`,
which fell in each range. The first [black/white test with a gray band](../data/logs/b9blind_log.txt) also put
`0xA0` near the band floor at 19.3 million. There is no eight-pair comparison for `0xA0`.

| Input levels | 0x60–7F and 0xE0–FF, V in millions | 0xA0 |
|---|---:|---:|
| 120/136 | 200.2–202.1 | 200.4 |
| 100/156 | 232.6–235.0 | 234.2 |
| 60/196 | 178.9–179.8 | 179.6 |

The evidence supports an optical comparison of stock, `0x82`, `0x69` and `0xA0` if those states are available.
It does not justify a permanent change. All figures above come from the same unit.

## Why the sweep missed writes

The [soft sweep log](../data/logs/b9soft_log.txt) has completed hold checks for **1,953 of 2,048** distinct
block 9 bit positions. Of these, **769** held at least once. This count excludes block 0, repeated positions,
failed attempts and the separate write-only probe. The early runs lack a bank label and used the block 9 script.

- Registers `18 19 1A 1B 4C 4D 84 8E A1 C0` have no completed hold rows. Failures at `8E` and `A1` still matter.
- Registers `54 96 C6` have partial coverage. Their completed bit masks are `01 0F 0F`.
- At **34** offsets a bit 7 write logged as “not held” matched the changed value at the end of that run.
  At 32 of them the next register accepted all eight bit changes. At `FA` it accepted the low four.
  The test at `A1`, after `A0`, stopped on drift.

The old loop skipped the restore if an immediate read returned the original value. A device can stage a low byte
until it receives the high byte. The last trial of each byte toggled bit 7. A later write to the high byte could
then commit that pending low byte. Restoring only the high byte would leave the low byte changed.

There is a control for this explanation. Stock MCM105 calls its 16-bit writer for `0x68` at `0x1032C0` and
`0x75` at `0x103300`. In the 22:52:34 sweep the low bytes at both offsets changed from `00` to `80`.
With high bytes of `0F`, the register values went from 3840 to **3968**. Both height fields, `64` and `71`,
changed from `0438` to `04B8` (1080 to **1208**). These are register values. The physical output was not measured.
The sweep also changed other fields. Its later measurements cannot isolate one bit at the original geometry.

The updated sweep writes back the original byte even on a failed hold check and stops on a failed restore.
In a simulated D0/D1 pair, the original script from `f312b9a` left D0 at `B0`. The updated script kept it at
`30` throughout all 16 high-byte writes. This reproduces the failure mode. It cannot prove the chip's
internal commit timing.

## The open question at 0xF0

In the 00:52:56 sweep on 7 December, `F0` bit 0 was tested **before** the offsets `F2` through `FB`.
The final snapshot showed ten changed bytes. The [01:00:26 probe](../data/logs/wonly_log.txt) recorded the same
ten values as its starting bytes.

| Offsets | Before | At the end and in the next probe |
|---|---|---|
| D0, D3, D5, D7, DA | 30 C0 30 C0 00 | B0 40 B0 40 80 |
| F2, F4, F6, F8, FA | 00 00 00 00 00 | 80 80 80 80 80 |

The alternating pattern suggests five paired fields starting at `F2 F4 F6 F8 FA`.
Their function is unknown. The tests did not establish that they are filter coefficients.

For `20=82`, `F0=01` and 120/136, the first V and H readings were 199.4 and 223.9 million. In the
[00:58:50 comparison](../data/logs/cmp_log.txt) they were 191.3 and 222.1 million.
The intervening writes make a simple bypass explanation uncertain. The comparison did not record the complete
bank at the time. A clean repeat should start with a fresh bank dump and compare full states before and after each
measurement. Do not use the old byte sweep to set up a reference state.

## What the two firmware images do

Both bank tables contain `0x7D00` at indices 8 and 9. The byte, masked and word write helpers branch before
a normal lookup for selector 8. They iterate over indices **0 through 7**. Selector 9 targets `0xCF01F400`.

| Stock Leon2M code | MCM103 | MCM105 |
|---|---:|---:|
| Start of the two calls including argument setup | 0x0FD504 | 0x100590 |
| Byte call for register 0x24 | 0x0FD50C | 0x100598 |
| Masked call for register 0x20 | 0x0FD520 | 0x1005AC |
| Word writer | 0x0E588C | 0x0E8918 |
| Function that writes D0 then D1 | 0x0FF2AC | 0x102338 |

The replay ran the original instructions for the two calls in each image. Each run made 16 writes.
None reached block 9. A separate control with selector 9 wrote to `0xCF01F480`. The two-byte control for
register `0x68` stored the low byte first, then the high byte four addresses later.

MCM105 also has two calls at `0x142020` and `0x142068` to the D0/D1 function. They supply `3F FF`
or `30 C0` and a runtime selector. The replay uses a synthetic selector 9 to check the write order.
It does not show that either caller selects bank 9 in Boost. The direct-call scan leaves 230 selectors
unresolved in each build. It cannot exclude other paths or indirect calls.

## A test that can distinguish the models

Open [column-test.html](../tools/column-test.html) locally. This page works without the console.
Use full screen, confirm the monitor receives 1920 × 1080 at 480 Hz and keep all picture settings fixed.
Press **C** for an 8 × 10 physical pixel tile. Press **R** to isolate red. Lock focus and exposure.
Avoid clipping. Use the same camera setup for all states.

On the default 100/156 pattern, compare the isolated line with the flat strips above it.

| Hypothesis | Four output columns across a bright line |
|---|---|
| Pixel duplication | 100, 156, 156, 100 |
| Centre-aligned linear blend in input code values | 114, 142, 142, 114 |

Use the strips as local references. Camera brightness does not directly give a digital pixel value.
Inspect single dark lines and alternating lines too. Check 40/216 and 120/136 before black/white.
A screen capture records the input to the monitor and cannot measure the panel.

## Reproduce the review

From the repository root with Python 3, run the first two commands using only the standard library.
The firmware replay also needs Unicorn (tested with 2.1.4) and the two stock containers or extracted runtimes.
It checks each runtime against a known SHA-256 before execution. Use separate paths for the two releases.

```powershell
python tools/audit_boost.py
python -m unittest discover -s tests -v
python tools/firmware/replay_banks.py path/to/MCM103/XG32UCWMG.bin path/to/MCM105/XG32UCWMG.bin
```

The test suite includes a simulated two-byte register, log checks and the
[phase-dependent inverse](06-root-cause.md). No test opens a real serial port.
