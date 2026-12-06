# 03 – Measurement method: judging the picture without looking at it

The monitor lay face-down on a bench with the back cover off, so nobody could watch the panel during experiments.
Camera macro shots were too slow and too noisy for thousands of tests. Instead, the chip measured its own output.

## The D004 statistics engine

The Novatek SoC has an image-statistics block at `0xD004xxxx`. It most likely feeds OLED brightness limiting and
burn-in protection, so **it was only ever read, never written** (see [08](08-dead-ends-and-corrections.md)). Its word
`0xD0040040` is a content-dependent sum over the displayed frame. It was calibrated with known full-screen patterns:

| Pattern (Boost mode) | `0xD0040040` |
|---|---|
| Full black (0) | 0 |
| Full white (255) | 0 |
| Flat grey 3 / 8 / 16 | 0 |
| Flat grey 128 | ~194 M |
| Flat grey 146 | ~296 M |
| Flat grey 186 | ~247 M |
| Flat grey 247 / 252 | ~148 M / ~139 M |
| 1-px **vertical** lines 0/255 (stock) | **~174 M** |
| 1-px **horizontal** lines 0/255 | **0** |

What this tells us:
- It ignores pixels that are pure 0 or pure 255, and it's **non-monotonic** in grey level. It isn't a histogram, so
  a single reading can't be read as "more blur" or "less blur" on its own.
- It only sums the **left half of the screen** (screen tenths 0–4; tenths 5–9 read 0).
- The last two rows of the table are the key observation, and the first hardware proof of where the blur lives.
  Pure 0/255 horizontal lines stay pure, so they read 0. Pure 0/255 vertical lines come out as greys, so they read high.

## The V/H test (the proof criterion)

Because the metric is non-monotonic, "the number went down" doesn't prove anything. The test that does is:

1. Show 1-px **vertical** lines alternating grey levels `a`/`b` and read the metric: **V**.
2. Show 1-px **horizontal** lines with the same `a`/`b` and read it: **H**.
3. Compare under the **same** register configuration.

This works because a horizontal-only filter can't change horizontal lines: every row is uniform, so blending
neighbouring columns leaves it unchanged. **H is therefore what the picture reads when nothing is blended**, and true
nearest-neighbour doubling would make the vertical-line image read the same. **NN ⇔ V/H = 1.00 on every contrast
pair, with H itself unchanged.** If H moves, the setting also affects things other than horizontal interpolation
(sharpening, a 2-D stage, etc.).

Contrast pairs used: `120/136` (faint detail), `100/156`, `60/196`, `40/216`, `30/90`, and `0/255` (hard edges). For
0/255, H is 0 by construction, so a crisp result shows as **V ≈ 0**.

Stock example (block 9 `0x20 = 0x80`): V/H = 0.815 (120/136), 0.461 (100/156), 0.946 (60/196), 0.735 (40/216), and
V 0/255 = 105 M instead of ~0. Clearly not NN.

## Band test (is the blur the same everywhere?)

Showing the line patterns in only one tenth of the screen at a time ([`uart_bands.py`](../tools/uart-bench/uart_bands.py))
gives V/H ≈ 0.79–0.83 in every tenth. The interpolation phase is the same across the whole width. That matches a
centre-aligned 2× scaler; an "align-corners" step would drift from edge to centre.

## Automation

Experiments run unattended:

- [`patsrv.py`](../tools/uart-bench/patsrv.py) is a tiny HTTP server on `127.0.0.1:8765`.
- [`screen.html`](../tools/uart-bench/screen.html) is opened once full-screen (F11) on the monitor. It polls the
  server every 50 ms and draws the requested pattern:
  - `v` / `h` / `flat`: vertical lines, horizontal lines, or a flat grey.
  - `v0`..`v9` / `h0`..`h9`: lines in a single screen tenth.
- After two `requestAnimationFrame`s the page sends an **ack**, which guarantees the new pattern is on screen before
  any measurement.
- The page can be told to reload itself remotely (`/reload`), so updated test pages never need a human at the
  keyboard.
- [`patctl.py`](../tools/uart-bench/patctl.py): `show(o, a, b)` sets a pattern and waits for the ack.
- The UART scripts drive the console with `pyserial`:
  - Read the register, write it, check that it held, measure V (and H if anything changed), then restore it.
  - Retry flaky reads.
  - Self-heal via a refresh-rate bounce if the baseline drifts.

Measurements are very repeatable: the same configuration measured hours apart agrees to within about 1%.
