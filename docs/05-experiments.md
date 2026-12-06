# 05 – Experiments and results

Chronological. Raw outputs are in [`data/`](../data/). Unless stated otherwise, every write was restored immediately
after measuring.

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
| `0x20 → 0x82` (bit 1) | 19.8 M | V-line area has zero mid-tones (crisp) |
| `0x20 → 0x88` (bit 3) | 19.3 M | same |
| `0x20 → 0xA0` (bit 5) | 19.3 M | same |

With `0x82` written and left in place, macro photos showed **pure black gaps and paired lit columns** (2 on / 2 off),
which is what NN looks like *on hard 0/255 edges*. A half-width bypass was ruled out: the grey band read full-width.

## D. Is `0x82` true nearest-neighbour? No.

Leak test ([`calib_leak.html`](../tools/uart-bench/calib_leak.html)):
- V 0/255 read 0.9 M vs H 0. The lit stripes are exactly 255, so the black neighbours get zero weight.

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

Values above 1 mean overshoot. The pattern is contrast-dependent:
- Contrast 255: perfect.
- Contrast 56: mostly sharpened.
- Contrast 16: identical to stock.

So `0x82` is an **edge-adaptive sharpener after the blend**, not a kernel change.

The idea that register `0x25` (`0x3A` = 58) is the edge threshold died:
- `0x25` writes don't hold.
- No firmware code writes `0x25` or `0x27` (static scan [`scan_b9writes.py`](../tools/uart-bench/scan_b9writes.py)).

## E. Automated bench + full block 9 sweep (6–7 Dec)

With the wires taped and the pattern server running, [`uart_b9soft.py`](../tools/uart-bench/uart_b9soft.py) flipped
every bit of every block 9 register. It hold-checked each flip and measured V 120/136. For any change it also measured
H under the same config ("H UNCHANGED → REAL HORIZONTAL EFFECT"). Then it restored the register. A drift guard
triggers self-recovery via a refresh-rate bounce.

| Run | Registers | Outcome |
|---|---|---|
| Run 2 | `0x20`–`0x2F` | Hits only `0x20` (b2, b3, b5, b7), `0x24` (b0, b1), `0x26` b7. `0x24` and clearing `0x20` b7 also move H → 2-D enhancement |
| Run 3 (`uart_modes2.py`) | combos | `20=02`: V/H 0.885 / 0.890, but H jumps 221.8 → 242.8 M → not a horizontal kernel |
| Run 4 | `0x00`–`0x4F` | `0x40` b7 = mute; `0x4B` b0 changes the statistics only; everything else locked or no effect |
| Run 5 | `0x50`–`0xCF` | Size/step registers only zoom/crop; `0x8E`, `0xA1` b0 and `0xC6` b4 latch bad states (auto-recovered); no kernel control |
| Run 6 (`uart_cmp.py`) | block 0 `0x00`–`0x0B` | Changes the D004 reading wildly but also H → statistics/"ruler" config, not the picture |
| Write-only probe ([`uart_wonly.py`](../tools/uart-bench/uart_wonly.py)) | all never-holding regs in `0x00`–`0xCF` (304 writes) | No effect |
| **7 Dec** | **`0xD0`–`0xFF`** ([`sweepD0_out.txt`](../data/sweeps/sweepD0_out.txt), [`wonlyD0_out.txt`](../data/sweeps/wonlyD0_out.txt)) | `0xD0`–`0xD7` read-only constants (same in every bank). One hit: `0xF0` b0 (see G). Write-only probe of 33 non-holding regs: no effect |

Sweep outputs: [`data/sweeps/`](../data/sweeps/). Main log: [`b9soft_log.txt`](../data/logs/b9soft_log.txt).

## F. All 256 values of `0x20`

[`uart_val20.py`](../tools/uart-bench/uart_val20.py) scored every value by its distance from NN over the 120/136,
100/156 and 60/196 pairs ([`val20_out.txt`](../data/sweeps/val20_out.txt)):

```
0x9E  score 0.157   120/136 V/H 0.998   100/156 V/H 0.870   60/196 V/H 0.993
0x99  score 0.239   120/136 V/H 1.001   100/156 V/H 0.806   60/196 V/H 0.971
...
0x82  score 0.699   120/136 V/H 0.824   100/156 V/H 0.781   60/196 V/H 0.696
```

The best values get close on some pairs and miss on others; 40/216 and 30/90 were also off. That's sharpening, not NN.

## G. `0xF0` bit 0 (7 Dec)

The 0xD0–0xFF sweep flagged `0xF0` b0 as a real horizontal effect (V/H 0.82 → 0.89 with H unchanged). The full
comparison ([`uart_cmp.py`](../tools/uart-bench/uart_cmp.py)):

| Config | 120/136 | 100/156 | 60/196 | 40/216 | V 0/255 |
|---|---|---|---|---|---|
| `20=80` | 0.815 | 0.461 | 0.946 | 0.735 | 105.1 M |
| `20=80, F0=01` | 0.866 | 0.713 | 0.653 | 0.998 | 93.6 M |
| `20=82` | 0.819 | 0.788 | 0.695 | 1.699 | 0.9 M |
| `20=82, F0=01` | 0.861 | 0.714 | 0.661 | 1.012 | 94.1 M |

With `F0` b0 set, `0x20` stops mattering. This bit switches the `0x20` enhancement stage off or reroutes around it.
Hard edges stay blended, so it isn't NN.

## H. Characterising the blur itself

- **Band test** ([`uart_bands.py`](../tools/uart-bench/uart_bands.py)): V/H ≈ 0.79–0.83 in every screen tenth, i.e. a
  constant phase.
- **Flat-grey response** of the metric ([`uart_histo.py`](../tools/uart-bench/uart_histo.py),
  [`histo_log.txt`](../data/logs/histo_log.txt)): non-monotonic, so the V/H criterion is required.
- **OSD Sharpness mapping.** Read via DDC ([`ddc.ps1`](../tools/uart-bench/ddc.ps1)) and bank dumps at 0 / 50 / 100:
  it only drives post-stretch banks (see [04](04-register-map.md)).
- **D003 step.** Halving the graphics-layer H step had no effect on the picture.

## Result

Every reachable control was tried:
- every block 9 register and bit;
- every value of the only filter-adjacent register;
- the write-only strobes;
- the other banks and the OSD.

None of them produces V/H = 1.00 on all contrast pairs, so the scaler can't be switched to pixel duplication. Why
this is a hardware limit is explained in [06](06-root-cause.md).
