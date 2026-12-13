# What F0 and the five pairs do at 480 Hz

**The measurements fit a horizontal position control with two sections.**
We can set a step of exactly half an input column per output column.
The line readings then match the original blur signature. The later
[copy test](17-boost-copy.md) found the interpolation control at `0x24`.

The tests used one XG32UCWMG on 13 December 2026. Windows reported
1920 × 1080 at 480 Hz over DisplayPort. The block 9 dimensions were
1920 × 1080 in and 3840 × 1080 out throughout the recorded pattern tests.
The position tests used UART on stock firmware. The [later OSD installation](22-osd-hardware.md)
left the position controls unchanged.

## What each field appears to control

Offsets and register values are hexadecimal. Each pair starts at the low byte.
These names describe measured behaviour. We do not have a vendor register map.

| Field | Role that fits the tests |
|---|---|
| F0 bit 0 | Selects the programmed horizontal mapping. Zero selects the usual mapping. |
| F1 | Unknown. Values 40 and 80 gave similar readings to 00 at the 2× step. |
| F2/F3 | Starting step in section one. 8000 advances half a column. 4000 advances a quarter. |
| F4/F5 | Curvature in section one. A positive tested value increased the step across the row. |
| F6/F7 | Starting step in section two. 4000 and 8000 gave the same rates as in section one. |
| F8/F9 | Curvature in section two. The effect grew when we increased the field from 0080 to 0400. |
| FA/FB | Section boundary. 0040 and 0080 fit 512 and 1024 output columns. At zero we saw only section one. |

In each section let *n* be the number of output columns from its start. The
model gives the distance in input columns. Convert the register values to
integers first. All constants in the formula are decimal.

~~~text
distance(n, step, curve) = n × step / 65536 + n² × curve / 16777216

if FA is zero, use p = x
otherwise use p = min(x, 8 × FA)

source(x) = distance(p, F2, F4) + distance(x − p, F6, F8)
~~~

This is an empirical model of the measured half. It does not determine the
initial subpixel phase, sign conventions, rounding, precise transition clock,
behaviour on the right half or how the chip mixes adjacent samples.

## How we tested it

First we put a bright column every eight pixels within one 240-column band.
At the original settings only the first four bands produced a response.
A solid rectangle also showed that the counter at 0xD0040040 sees the left
half and the full height in this mode. Gray 128 on gray 40 through column
479 gave 49.30% of full gray. Through column 959 it gave 99.97%. The top
540 rows gave about 50%. The other two readings at 0xD0040044 and
0xD00400D0 showed a similar horizontal limit after subtracting their
backgrounds. We only read the D004 registers.

We moved the right edge of that rectangle. For each width we divided the
median of four readings at 0xD0040040 by the median for full gray 128 in
the same trial. Flat 40 read zero there. We compared the result with the
fraction of the first 1920 output columns that the model places inside
the rectangle. The large changes at F4=0080 in the isolated-line test
now have a simple explanation. The counter sees only about 28 input columns
instead of 960. The top half still gives about half the full reading.

The table shows selected trials with F0=01. Unlisted pairs were zero.
The span is the predicted input width at the end of the measured half.
The last two columns give one actual edge test per trial.

| Run | Fields | Model span | Gray width | Measured fraction |
|---|---|---:|---:|---:|
| 151051 trial 1 | F4=0080 | 28.125 | 16 | 74.99% |
| 151051 trial 3 | F2=0080 F4=0080 | 31.875 | 16 | 68.63% |
| 151251 | F2=4000 | 480 | 240 | 49.32% |
| 151311 | F2=8000 | 960 | 480 | 49.41% |
| 151606 | F2=8000 FA=0080 | 512 | 512 | 53.14% |
| 151650 | F2=8000 F6=4000 FA=0080 | 736 | 736 | 99.94% |
| 151711 | F2=8000 F6=4000 F8=0080 FA=0080 | 742.125 | 736 | 99.07% |
| 151819 | F2=8000 F6=4000 F8=0400 FA=0080 | 785 | 736 | 92.35% |
| 151847 | F2=8000 F6=4000 FA=0040 | 608 | 608 | 99.44% |
| 151903 | F2=8000 F6=8000 FA=0080 | 960 | 720 | 74.91% |

In run 151606 the second step was zero. The response jumped from 53.14%
at 512 columns to 99.85% at 544. With F6=4000 it rose gradually instead.
In run 151819 the 784-column reading was 99.91%. Across 137 edge measurements
the median absolute error was **0.47 percentage points**. The largest was
4.66 points at one input column. This includes the data used to derive
the model. It is not a measure of per-pixel accuracy.

## Why the step alone leaves the blur

For black and white, the table gives median counts in millions. Alternating
lines are one pixel wide. The isolated pattern has one white line every
eight pixels. Both horizontal controls gave zero in these four trials.

| Setting | Alternating columns | Isolated columns |
|---|---:|---:|
| Original, before | 105.720 | 21.063 |
| Original, repeat | 106.531 | 21.044 |
| F0=01 F2=8000 | 106.250 | 21.089 |
| F0=01 F2=8000 F6=8000 FA=0080 | 105.418 | 21.063 |

The 2× step sets the distance between samples. A filter can still blend
them. The counter cannot show the individual physical columns. We had no
view of the panel during these tests.

The [earlier sharpness candidates](11-boost-audit.md) also failed a wider
comparison. With 20=82, alternating black and white columns gave 0.900 M,
but isolated columns gave 25.518 M against zero for isolated rows.
With 20=69 at levels 40 and 216, alternating columns and rows gave 104.977 M
and 105.219 M. With two-pixel stripes they gave zero and 123.464 M.
The counter itself can respond to orientation. These results rule out
using a single matching pattern as proof.

The [later test](17-boost-copy.md) uses the two sections to check interpolation
at a single boundary. Normal use leaves F0 through FB at zero. An optical check
with the [single-column test](../tools/column-test.html) is still useful.

## Status checks and recovery

- With F0=00, each of the five low bytes still read 00 after the low write.
  After the high byte was written, the pair read 0080. This held in 20 of
  20 individual tests. Counter changes were comparable to reference drift.
- F0=01 with all five pairs zero raised 8E from 0C to 0E. The flag returned
  after acknowledgement. MCM103 code at 0x0FF8A8–0x0FF8F4 checks the low
  two bits in the prescaler FIFO check. We cannot distinguish overflow from
  underflow here. With just one pair set to 0080, only F4 avoided the flag.
  Adding F6=0080 or F8=0080 separately to F4=FA=0080 also raised the flag.
  Those tests stopped before collecting image data. Do not use the old
  F0-only measurements to infer a filter bypass.
- During the first blank readings Windows still reported 480 Hz. The gray
  reference returned after disabling the proximity sensor and switching
  from 480 to 240 and back to 480 Hz. Register 54 changed from 90 to 80
  before the first scaler write. It was never written by these tests.
  After restoring Tailored Mode the reference read zero again with 54
  still at 80. The sensor is a possible cause. We did not observe the panel.
- Each recorded run ended with a block read. The final state matched the
  working reference except for normal variation at 84, 96, 9A, A5, C0 and DC.
  The final check showed 8E=0C, 20=80 and F0 through FB at zero.

## Reproduce the analysis offline

Run `python tools/boost_position.py` and `python -m unittest discover -s tests`
from the repository root. The [CSV](../data/logs/boost_20261213.csv) contains
442 pattern records from 20 runs. Run IDs are local start times in HHMMSS.
Trial numbers start at one per run. Each row gives the active register
values in hex and four decimal samples per available counter. Blank fields
indicate an unmeasured counter. The reported counts use sum40.

Pattern `g` is flat level a. `lN` and `tN` put b in the first N columns or
rows against a. `v` and `h` alternate a and b in columns and rows. A suffix
sets the run length. `i8` and `j8` put b every eighth column or row.
`b0` through `b7` limit `i8` to one of eight equal bands from left to right.
