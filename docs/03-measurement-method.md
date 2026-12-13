# 03 · Measuring the picture with the monitor's counters

These are bench measurements on stock firmware. See the [OSD report](22-osd-hardware.md)
for the separate observations after the USB update.

The monitor lay face-down on a bench with the back cover off, so nobody could watch the panel during experiments.
Camera macro shots were too slow and too noisy for thousands of tests. Instead, the chip measured its own output.

## The D004 statistics engine

The Novatek SoC has an image-statistics block at `0xD004xxxx`. It most likely feeds OLED brightness limiting and
burn-in protection, so **it was only ever read, never written** (see [08](08-dead-ends-and-corrections.md)). Its word
`0xD0040040` is a content-dependent sum. The [13 December tests](16-boost-position.md)
show a response to the left half and full height at 480 Hz. Full-screen patterns gave these readings:

| Pattern (Boost mode) | `0xD0040040` |
|---|---|
| Full black (0) | 0 |
| Full white (255) | 0 |
| Flat grey 3 / 8 / 16 | 0 |
| Flat grey 128 | ~194 M |
| Flat grey 146 | ~296 M |
| Flat grey 186 | ~247 M |
| Flat grey 247 / 252 | ~148 M / ~139 M |
| 1-px **vertical** lines 0/255 (stock, full screen in final comparison) | **~105 M** |
| 1-px **horizontal** lines 0/255 | **0** |

What this tells us:
- It ignores pixels that are pure 0 or pure 255, and it's **non-monotonic** in grey level. It isn't a histogram, so
  a single reading can't be read as "more blur" or "less blur" on its own.
- Earlier notes disagree about the right half. The [new band readings](../data/logs/boost_20261213.csv)
  in run 150902 give zero for all four bands on the right at the original settings.
- The line readings differ by orientation. Several flat gray levels also read zero. A zero cannot prove that
  all columns are black or white. The 174.7 M blind test included a gray band.

## Edge counts at 480 Hz

The [copy tests](17-boost-copy.md) use three read-only signals. At `24=02`, black and
white columns gave zero at `0xD0040040` and `0xD0040044`. At `0xD00400D0` the count
equalled 1080 times the number of transitions within the first 960 source columns.
The checker also requires a positive gray reference before and after the patterns.
This distinguishes a correct zero from a lost signal.

This rule is specific to black and white in the tested mode. Grays can give nonzero
counts even on a flat field. A separate position test moved the sample across six
boundaries and checked where each reading changed.

## The earlier V/H test

At native 4K the PC itself expanded each source pixel to a 2 × 2 square. Even with
that known input, 40/216 stripes gave 90,565 per row in V and 121,429 in H. Equal
readings in the two directions are an unreliable test of duplication.

The comparison uses two orientations at each pair of input levels.

1. Show 1-px **vertical** lines alternating grey levels `a`/`b` and read the metric: **V**.
2. Show 1-px **horizontal** lines with the same `a`/`b` and read it: **H**.
3. Compare under the **same** register configuration.

Each horizontal line has a constant value along its width. A horizontal filter with unity gain leaves that row
unchanged. If the counter treats the two orientations equally and all other stages stay fixed, duplication should
give matching readings. Different images can produce the same sum. Check H against stock to detect changes
to the reference itself. When H is zero, report V and H separately.

Stock example (block 9 `0x20 = 0x80`): V/H = 0.815 (120/136), 0.461 (100/156), 0.946 (60/196), 0.735 (40/216), and
V 0/255 = 105 M instead of ~0. These values disagree with the reference.

## Band test (is the blur the same everywhere?)

Showing the line patterns in only one tenth of the screen at a time ([`uart_bands.py`](../tools/uart-bench/uart_bands.py))
was reported to give V/H near 0.79–0.83. This is consistent with a uniform phase where both signals were
measurable. It does not determine the weights or prove a uniform phase.

## Automation

Experiments run unattended:

- [`patsrv.py`](../tools/uart-bench/patsrv.py) is a tiny HTTP server on `127.0.0.1:8765`.
- [`screen.html`](../tools/uart-bench/screen.html) is opened once full-screen (F11) on the monitor. It polls the
  server every 50 ms and draws the requested pattern:
  - `v` / `h` / `flat`: vertical lines, horizontal lines, or a flat grey.
  - `v0`..`v9` / `h0`..`h9`: lines in a single screen tenth.
- After two `requestAnimationFrame`s the page sends an **ack**, which records browser progress. It cannot confirm when the panel
  or the counter updated.
- The page can be told to reload itself remotely (`/reload`), so updated test pages never need a human at the
  keyboard.
- [`patctl.py`](../tools/uart-bench/patctl.py): `show(o, a, b)` sets a pattern and waits for the ack.
- The UART scripts drive the console with `pyserial`:
  - Read the register, write it, check that it held, measure V (and H if anything changed), then restore it.
  - Retry flaky reads.
  - Self-heal via a refresh-rate bounce if the baseline drifts.

See the [capture review](11-boost-audit.md) for drift and changes in register state between runs.
