# 05 – Experiments and results

Chronological. Raw outputs are in [`data/`](../data/). The scripts attempted to restore each change.
The [offline review](11-boost-audit.md) found persistent differences in several runs.

## A. Before the teardown (DisplayPort / DDC only)

- **Custom timings via EDID overrides** (NVIDIA):
  - The monitor accepted 4:3 inputs up to 1800 × 1350 @ 480 Hz and 1920 × 1440 @ 450 Hz.
  - 3840 × 1080 locked at 240 Hz but dropped out at 480 Hz.
  - None of these change the internal 1920 → 3840 stretch. Details in
    [archive/MCM103-higher-4by3-trials.md](archive/MCM103-higher-4by3-trials.md).
- **OSD options** (VividPixel, Clear Pixel Edge, Sharpness, aspect modes): none gives duplication.
- **DDC/CI.** No DDC/CI command (including the factory `F1` family and the alternate parser) can read or write scaler
  MMIO. They only reach bounded settings/flash storage regions
  ([archive/factory-debug-protocol.md](archive/factory-debug-protocol.md)).

## B. First live access (6 Dec)

1. **4K vs Boost register diff.** Captured 528 registers from block 0, block 9, D003 and D004 in both modes.
   - 62 differ, all geometry/ratio or live counters.
   - The suspected filter fields (block 9 `0x20`, block 0 `0x91`) are identical.
   - Files: [`dump_4k240.txt`](../data/register-dumps/dump_4k240.txt),
     [`dump_boost.txt`](../data/register-dumps/dump_boost.txt),
     [`regs_diff_4k_vs_boost.txt`](../data/register-dumps/regs_diff_4k_vs_boost.txt).
2. **First write** `wmem 0xCF01F550 0x90` (block 9 `0x54`): the firmware reverted it to `0x80` within 100 ms. Some
   registers are continuously enforced by the main loop.
3. **D004 tick test.** `0xD00400A0`/`B0` count +1 per second and `0x40`/`0x44` wander with content. The earlier
   "mode-dependent coefficient ports" were live counters. D004 is a statistics engine, not the scaler.

## C. Blind sweep → register `0x20` (6 Dec)

Test page [`sweep.html`](../tools/uart-bench/sweep.html): 90% 1-px V-lines 0/255 plus a 10% grey band. Script
[`uart_b9blind.py`](../tools/uart-bench/uart_b9blind.py), log [`b9blind_log.txt`](../data/logs/b9blind_log.txt).

| Write | Metric | Reading |
|---|---|---|
| baseline `0x20 = 0x80` | 174.7 M | blended |
| `0x20 → 0x82` (bit 1) | 19.8 M | Near the gray-band floor |
| `0x20 → 0x88` (bit 3) | 19.3 M | same |
| `0x20 → 0xA0` (bit 5) | 19.3 M | same |

With `0x82` written and left in place, macro photos showed **pure black gaps and paired lit columns** (2 on / 2 off),
which is what NN looks like *on hard 0/255 edges*. A half-width bypass was ruled out: the grey band read full-width.

## D. Test of `0x82` at different contrasts

Leak test ([`calib_leak.html`](../tools/uart-bench/calib_leak.html)):
- V 0/255 read 0.9 M vs H 0. The counter also gives zero for some dark grays. It cannot determine the exact levels.

Soft-grey pairs ([`uart_modes.py`](../tools/uart-bench/uart_modes.py), [`modes_log.txt`](../data/logs/modes_log.txt)),
V/H at 120/136 | 100/156:

| `0x20` | 120/136 | 100/156 |
|---|---|---|
| `80` stock | 0.826 | 0.564 |
| `82` | 0.820 | 0.930 |
| `88` | 0.605 | 0.636 |
| `8A` | 0.93 | 1.09 |
| `A0` | 0.874 | 0.764 |
| `A2` | 0.85 | 1.09 |
| `A8` | 1.13 | 0.83 |
| `AA` | 1.15 | 0.85 |

The response depends on contrast. A ratio above 1 only says that V exceeded H. It cannot measure optical overshoot.

The attempts to set register `0x25` to `20`, `08` and `00` failed. All three clear bit 4 of the original
`3A`. Other writes held. Bits 0–3 and 5 gave an immediate hold mask of `2F`. Its function remains unknown.

## E. Automated bench and block 9 sweep (6–7 Dec)

[The sweep](../tools/uart-bench/uart_b9soft.py) checked immediate readback and measured V 120/136 on
held writes. Some runs also measured H for large changes. The [audit](11-boost-audit.md) counts completed
rows and shows which changes persisted. Treat these historical results as preliminary.

| Run | Registers | Outcome |
|---|---|---|
| Run 2 | `0x20`–`0x2F` | Hits at `0x20` (b2, b3, b5, b7), `0x24` (b0, b1), `0x26` b7. The change in H led us to dismiss `0x24` too soon |
| Run 3 (`uart_modes2.py`) | combos | `20=02`: V/H 0.885 / 0.890, but H jumps 221.8 → 242.8 M → not a horizontal kernel |
| Run 4 | `0x00`–`0x4F` | `0x40` b7 = mute; `0x4B` b0 changes the statistics only; several offsets skipped |
| Run 5 | `0x50`–`0xCF` | Geometry changed during testing. The script reported restore failures or drift near `0x8E`, `0xA1` and `0xC6` |
| Run 6 (`uart_cmp.py`) | block 0 `0x00`–`0x0B` | Changes the D004 reading wildly but also H → statistics/"ruler" config, not the picture |
| Write-only probe ([`uart_wonly.py`](../tools/uart-bench/uart_wonly.py)) | selected offsets in `0x00`–`0xCF` (304 writes) | No effect |
| **7 Dec** | **`0xD0`–`0xFF`** ([`sweepD0_out.txt`](../data/sweeps/sweepD0_out.txt), [`wonlyD0_out.txt`](../data/sweeps/wonlyD0_out.txt)) | Ten bytes changed at the end of the run. The later probe repeated the `F0` bit 0 effect |

Sweep outputs: [`data/sweeps/`](../data/sweeps/). Main log: [`b9soft_log.txt`](../data/logs/b9soft_log.txt).

## F. All 256 values of `0x20`

[`uart_val20.py`](../tools/uart-bench/uart_val20.py) measured all 256 values on the 120/136,
100/156 and 60/196 pairs. The [original score](../data/sweeps/val20_out.txt) used H at the starting value
`0x82` as its reference. It excluded 16 values with a zero V reading. The revised script keeps those zeros.

```
0x9E  score 0.157   120/136 V/H 0.998   100/156 V/H 0.870   60/196 V/H 0.993
0x99  score 0.239   120/136 V/H 1.001   100/156 V/H 0.806   60/196 V/H 0.971
...
0x82  score 0.699   120/136 V/H 0.824   100/156 V/H 0.781   60/196 V/H 0.696
```

The best values get close on some pairs and miss on others; 40/216 and 30/90 were also off. See the [five extra pairs](11-boost-audit.md) for a comparison with `0x69`.

## G. `0xF0` bit 0 (7 Dec)

The 0xD0–0xFF sweep flagged `0xF0` b0 (V/H 0.82 → 0.89 with less than 1% change in H). The later
comparison ([`uart_cmp.py`](../tools/uart-bench/uart_cmp.py)):

| Config | 120/136 | 100/156 | 60/196 | 40/216 | V 0/255 |
|---|---|---|---|---|---|
| `20=80` | 0.815 | 0.461 | 0.946 | 0.735 | 105.1 M |
| `20=80, F0=01` | 0.866 | 0.713 | 0.653 | 0.998 | 93.6 M |
| `20=82` | 0.819 | 0.788 | 0.695 | 1.699 | 0.9 M |
| `20=82, F0=01` | 0.861 | 0.714 | 0.661 | 1.012 | 94.1 M |

With `F0` bit 0 set, the readings for `0x80` and `0x82` were close. The test followed changes to
ten other bytes. A bypass is one possible explanation. The experiment did not identify a specific circuit.

## H. Characterising the blur itself

- **Band test** ([`uart_bands.py`](../tools/uart-bench/uart_bands.py)): V/H ≈ 0.79–0.83 in every screen tenth, according to the original notes.
  The raw band measurements are missing.
- **Flat-grey response** of the metric ([`uart_histo.py`](../tools/uart-bench/uart_histo.py),
  [`histo_log.txt`](../data/logs/histo_log.txt)) is non-monotonic. [Native tests](17-boost-copy.md) also show an orientation effect.
- **OSD Sharpness mapping.** Read via DDC ([`ddc.ps1`](../tools/uart-bench/ddc.ps1)) and bank dumps at 0 / 50 / 100:
  it only drives post-stretch banks (see [04](04-register-map.md)).
- **D003 step.** Halving the graphics-layer H step had no effect on the picture.

## I. Pixel copying at 480 Hz (13 Dec)

The [five pairs](16-boost-position.md) change horizontal position. Setting the right
step alone left the blur. With normal positioning and `20=80`, changing `24` from
`00` to `02` gave exact binary edge counts. The [repeat tests](17-boost-copy.md)
include an undo, a fresh application and a check on six boundaries.

## J. USB installation and menu switch (14 Dec)

The [OSD firmware](20-osd-toggle.md) added a control for `24` to the Gaming
menu. After a USB update and AC restart, the owner confirmed the switch and
integer scaling at 1080p. See the [hardware record](22-osd-hardware.md).
