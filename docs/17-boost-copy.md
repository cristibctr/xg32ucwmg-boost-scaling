# Horizontal pixel copying at 1080p and 480 Hz

**This report covers the temporary UART change on stock firmware.** The
[installed OSD switch](22-osd-hardware.md) uses the same register. For
normal operation, [use the monitor menu](install.md#check-the-switch). No UART
or Windows command files are needed.

**The test changed block 9 register `0x24` from `0x00` to `0x02`.** On the test XG32UCWMG
this gave the edge counts expected from 2× horizontal copying. The PC sent
1920 × 1080 at 480 Hz over DisplayPort. The scaler produced 3840 × 1080.
[Vertical row pairing](06-root-cause.md) in the panel is inferred.

## Apply, check or undo

The three Windows controls use the existing J29 UART connection on COM4.
The tested USB serial adapter identifies as FTDI `0403:6001`. The scripts need
Python 3.12 with Tk and pyserial. Close any other program using the console.
Use the normal 1920 × 1080 desktop with Frame Rate Boost on. The test used
VividPixel 50. Wait for a stable picture and close menus and overlays.

| Control | Effect |
|---|---|
| [Enable Integer Scaling](../Enable%20Integer%20Scaling.cmd) | Check the mode, geometry and controls. Set `24=02` and verify twice. |
| [Check Integer Scaling](../Check%20Integer%20Scaling.cmd) | Show full-screen patterns for about ten seconds. Read the counters. Esc stops the test. |
| [Restore Factory Scaling](../Restore%20Factory%20Scaling.cmd) | Return `24` to `00` in Boost or native 4K at 240 Hz. Other settings stay unchanged. |

For a status check without patterns, run `py -3.12 -I -B tools/boost_copy.py`.
[Command options](10-tools.md) include `--port` for a different COM number on
the same adapter type. The test applies to one monitor. The tool checks the
Windows ID, the reported mode and known register values. It cannot verify
the firmware version, wiring or identity of a device on the other end of the cable.

The byte lives at `0xCF01F400 + 4 × 0x24 = 0xCF01F490`. Normal use leaves
`20=80` and `F0` through `FB` at zero. The [control tool](../tools/boost_copy.py)
only writes `00` or `02` at that address. It compares two snapshots before
writing. If the reply is lost or verification fails, it tries to restore
the factory value and reports whether it could confirm recovery. A broken
serial link can prevent recovery. Neither tool writes to the statistics block.
This UART procedure leaves the installed firmware unchanged.

The temporary setting held through both 480 → 240 → 480 Hz and Boost → 4K → Boost.
**On stock firmware it remained active in 4K.** Native black and white stripes retained detail,
but uniform gray readings changed. Restore the factory setting for the original
4K processing. We did not test a power cycle. If a reset clears the value,
enable it again in Boost.

## Digital results, 13 December 2026

The left half covers the first 960 source columns in Boost. For each black
and white row we count transitions between adjacent source columns within
that half. Repeating each column twice preserves the number of transitions.
For these patterns `0xD00400D0` divided by the number of rows matches that
prediction at `24=02`. Two other sums at `0xD0040040` and `0xD0040044`
were zero. A gray reference produced positive readings before and after the
live check. Black gave zero at all three addresses.

| Pattern | Factory Boost | Copy Boost | Expected | Native 4K reference |
|---|---:|---:|---:|---:|
| Alternating columns | 1439.77 | 959 | 959 | 959.00 |
| Two-column stripes | 1438.00 | 479 | 479 | 479.31 |
| Six-column stripes | 478.00 | 159 | 159 | 159.03 |
| Random black and white | 1157.97 | 491 | 491 | 491.20 |
| White every eighth column | 539.28 | 239 | 239 | 239.34 |
| White every 32nd column | 134.39 | 59 | 59 | 59.05 |
| One white column at 100 | 4.50 | 2 | 2 | 2.00 |

The native reference is a software copy of each pixel to a 2 × 2 square
at 3840 × 2160 and 240 Hz. Even this reference gives small deviations
on several patterns. We use the direct count prediction for Boost.
A single white line at source column 959 gave one transition per row.
At 960 it gave zero. The nine-pattern checker includes both positions.

One test alone could be misleading. A sharper filter can clip black and white
without copying soft edges. Also, transition counts alone cannot determine
the width of a stripe. We used two further checks.

## Moving a single line across the image

The [column scan](../data/logs/columns_20261213.csv) placed a one-pixel vertical
line on black. We read `D0` twice with the line at white and twice at gray 128
before moving on. An all-black frame checked the background at the start,
after every 64 positions, before any repeat and at the end. The test only
read the monitor. The scaler kept its normal mapping and `24=02`.

For source columns 1 through 958 the predicted white count is `2 × 1080`.
For 0 and 959 only one edge lies inside the measured half, giving 1080.
At 960, 961, 1152, 1408, 1664 and 1919 the expected count is zero.
These last six positions test the counter boundary. Their zeros provide
no information about the visible image on the right.

All 960 measured positions matched the white count. Across 1,920 gray
readings the excess over white was 228 to 366 counts per frame, with a
median of 307. All six positions outside the measured half gave zero at
both levels. All 19 black controls gave zero.

At column 624 one white reading was 2,147,485,808. At column 790 one
gray reading was 2,147,486,141. Both values exceed the maximum possible
transition count and have bit 31 set. Its meaning is unknown. We repeated
both levels after checking black at each position. The repeats matched.
The file retains the initial readings, black controls and repeats in order.

If a single source column produces only one output column, each row can
have at most two transitions in the interior, or one at either end. With a pair,
two gray outputs can differ slightly and add a transition inside the pair.
This gives a check against dropped or single-width columns under the edge
count model. The exact counter logic and cause of the gray variations
are unknown. This test cannot establish the brightness of either pixel.

## Six boundaries at fractional positions

For the experiment only, [the two position sections](16-boost-position.md)
provided a way to repeat a single sample across a wide strip. Section one
advanced by almost half a column per output column. Section two stopped
advancing near output column 1024. We moved the repeated sample across
the edge at source column 515. Columns 0 to 514 had level b. The rest had a.

The settings were `F0=01`, `F2/F3=0x8000−delta`, `FA/FB=0080` and zero for
the other three pairs. A unit increase in decimal delta moves the sample
by about 1/64 of a source column. The scan used 0 through 96 in steps of
eight, then 39 through 50 in steps of one at `24=02`. All position controls
returned to zero.

With factory interpolation, the black and white boundary gave about 445
counts per row at `D0` across deltas 32 through 72. At delta 56 the median
of `40` was 170.6 million. With copying, `40` and `44` stayed at zero
throughout the fine black and white scan. The `D0` count changed from
1080 to zero between **47 and 48**. For every other pair the largest
step in `40` was at the same boundary.

| a | b | Sum at 47 | Sum at 48 |
|---|---|---:|---:|
| 40 | 128 | 99.86 | 183.04 |
| 100 | 156 | 183.63 | 224.60 |
| 120 | 136 | 199.30 | 182.93 |
| RGB 60,160,50 | RGB 225,24,190 | 133.29 | 0.00 |
| 128 | 40 | 82.30 | 0.00 |

The last two columns give median `40` in thousands per row. These sums
are nonlinear. The common switch position across contrast, polarity and
color supports nearest-neighbor sampling. It does not establish exact RGB
values after later processing.

## Why the first sweep missed the setting

The original sweep treated a change in horizontal lines as grounds to
exclude an interpolation control. In the native 4K reference, vertical
40/216 stripes gave 90,565 per row at `40` and horizontal stripes gave
121,429. The PC had already doubled those pixels. Even a uniform 128
field changed with `24` in native mode, from about 180,304 to 198,322
per row. A comparison between orientations cannot isolate the filter.

The [position tests](16-boost-position.md) set the exact 2× step alone
and still measured blur. That experiment changed where the scaler sampled.
Register `24` changes how it selects values between columns. No sharpness
adjustment was needed.

## Reproduce the analysis

Run `python tools/check_copy.py` to analyze the [522 measurements](../data/logs/copy_20261213.csv)
without connecting a monitor. Run `python -m unittest discover -s tests` to check
the arithmetic and the serial simulations. The [live checker](../tools/check_copy.py)
uses only display patterns and UART reads. It never sets the mode.

Run IDs are local times in HHMMSS. Register 24 is hexadecimal. Counter samples,
row counts, color levels and deltas are decimal. Each pattern has two or three
samples per counter. Take the median of the filled fields before dividing by rows.

| Run | Purpose |
|---|---|
| 154725 | Excluded. A black frame gave nonzero readings. The cause was not established. |
| 154828, 155024 | Native 4K with `24=00` and `02` respectively |
| 155136, 155548 | Factory and copy comparisons in Boost |
| 160003, 160228 | Coarse and fine position scans |
| 160429, 160503 | Applied and after the refresh-rate round trip |
| 160639 | Excluded. The first run after changing modes counted a line outside the measured half. |
| 160705 | Stable repeat after the Boost round trip. All eight binary patterns matched. |
| 160821, 160835 | Restore reproduced the factory response. Enable recovered all four expected counts. |

Pattern `flat` uses level a. `v` and `h` alternate a and b in columns
and rows. A suffix gives the stripe width. `iN` and `jN` put b every N
columns or rows starting at zero. `sN` puts b only at column N. `lN` puts
b in the first N columns. `random` uses Python `Random(40803).choice([a,b])`
once per column with a single generator per pattern. `eight` uses the same
seed and levels 0, 24, 64, 100, 128, 156, 210, 255. `ramp` repeats a 240-column
ramp from 0 to 255 rounded down.

The measurements are internal. No new macro photograph was available.
An [optical check](../tools/column-test.html) can resolve individual physical
columns, compare the two halves and check for dim neighbors.

## Check after reassembly

Open [Check pixel copying](../tools/pixel-check.html) on the monitor. Set
1920 × 1080 at 480 Hz, select **Show full screen** and photograph one red
line at a time. Include 12 to 30 physical columns. The page draws one input
column per line. At 3840 × 2160 it draws two per line for comparison.
Check the active signal in the monitor menu. The page knows the viewport
size only. Press Esc to return. The target closes after 90 seconds.

Load a close-up with **Choose photo**. Reduce exposure if the tool warns
about clipping. Keep the camera parallel to the screen. Use the same
exposure and focus for both modes. Photos stay local. A screenshot records
the input before the scaler.

The tool samples 160 rows and corrects small tilts. It finds two bright
red peaks in `max(0, R − max(G, B))` and takes their separation as the
pixel pitch. It averages the middle half of each of six column positions,
subtracts the mean of the two outer positions and sets the mean of the
bright pair to 100%. Negative values can occur near the background level.

The following thresholds are heuristics. A two-column profile requires
both neighbours within 6 percentage points of the background. The side
light result requires at least 15% on one side and at least 6% on the other.
Other results need another photo. More than 3.5% clipped red samples in
one measurement area triggers a repeat request. The light levels depend
on the camera, focus and exposure. They do not measure scaler coefficients.

| Earlier photo | Left | Right | Exposure |
|---|---:|---:|---|
| [4K reference](../photos/4k-reference.jpg) | 1% | −1% | Clipped |
| [Factory Boost](../photos/1080p-boost.jpg) | 54% | 26% | Clipped |
| [Darker repeat](../photos/repeat-reported-as-boost.jpg) | 18% | 8% | No warning |

These photos predate the fix. They check the analysis only. A matching
pair after restart supports copying at the sampled positions. It cannot
establish the register value or prove the setting survives every restart.

Run `node tests/test_pixel_check.cjs` to check synthetic exposures, pitch,
tilt, missing pairs and side light. No monitor connection is needed.
