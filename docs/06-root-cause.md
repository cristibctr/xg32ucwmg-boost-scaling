# 06 – Where scaling occurs and what the model predicts

The [working menu switch](22-osd-hardware.md) selects the horizontal copy
mode in the scaler. It does not change the panel timing or apply an inverse filter.

## Two directions, two different mechanisms

```
GPU 1920×1080 ──► NT68575 scaler ──────────────────────────► LG panel / T-CON ─────────────► 3840×2160 pixels
                  block 9: 1920 → 3840 columns                1080 rows → 2160 rows (inferred)
                  rows stay 1080                              each row driven onto 2 physical rows
```

### Vertical row pairing in the panel

- **What the chip sends.** Block 9's input and output heights are both 1080. In Boost, the firmware's panel timing is
  **3840 active columns × 1080 active lines** (4416 clocks/line, 1184–1185 total lines at 480 Hz).
- **Panel model.** Driving pairs of rows with the same data would light 2160
  physical rows from those 1080 lines.
  - LG Display describes this design in its patents
    ([US20240221680A1](https://patents.google.com/patent/US20240221680A1/en),
    [US12334021B2](https://patentimages.storage.googleapis.com/2d/0b/a9/4bac34d6975790/US12334021B2.pdf)):
    adjacent gate lines driven together, and horizontal resizing done separately, upstream.
- The 1080-line timing and the horizontal-line test support this explanation. The panel drive was not probed.
  A zero reading on the counter alone cannot prove exact duplication.

### Horizontal scaling in block 9

With `0x24 = 0x02`, the [live measurements](17-boost-copy.md) support copying each
source column twice. This leaves the normal position mapping and sharpness settings
in place. The model below describes the factory setting `0x24 = 0x00`.

The firmware's panel timing tables (`0x1F04DE` / `0x1F7FF8`) have only **3840-wide** entries: 3840 × 2160 (three
variants) and 3840 × 1080. The panel always receives full 3840-column rows. Within a row, every column has its own
source driver and all are written at once, so halving the columns would give the panel no speed benefit. There's no
1920-column panel mode, so the horizontal stretch must happen in the scaler.

The single-column photos are consistent with a centre-aligned linear model. They do not measure its coefficients.
For this model, output column `j` samples the source at `(j + 0.5)/2 − 0.5`.

```
out[2k]   = ¼ x[k−1] + ¾ x[k]
out[2k+1] = ¾ x[k]   + ¼ x[k+1]
```

This predicts four lit columns with relative weights `[¼ ¾ ¾ ¼]` for one white column on black.
Alternating 0/255 lines would give levels near 64 and 191 if mixing operates on code values.
Other filters can produce similar photographs. The [new test](11-boost-audit.md) includes local reference strips.

## What correction is possible under this model?

For a linear filter that applies the same operation at every output column, the original argument applies.
After inserting zeros between samples, the model has response `¼ (1 + z⁻¹)³` up to a shift.
Duplication has response `1 + z⁻¹`. Their ratio has a double pole at −1. A stable, shift-invariant
post-filter cannot give an exact inverse for all inputs.

A processor that knows which columns form each pair has another option. Take the two columns at the boundary
between consecutive input values `a` and `b`.

```
p = out[2k+1] = (3a + b)/4
q = out[2k+2] = (a + 3b)/4

a = (3p − q)/2
b = (3q − p)/2
```

This uses two different operations on odd and even columns. The [test suite](../tests/test_boost.py)
checks all 65,536 pairs of 8-bit inputs with exact intermediate values. The result assumes the correct phase
and exact arithmetic. Quantisation or clipping before correction can lose information. Edge columns require
a boundary rule. No identified monitor control implements this inverse.

A GPU that can send only 1920 columns operates before the scaler. Under the same model, equality within each
output pair requires the two neighbouring prefiltered samples to be equal at every interior position.
That condition forces a period of two. It cannot give arbitrary duplicated images.

## What remains open

The digital tests do not establish the factory filter weights, the optical output
on each side of the panel or the effect of the control on all color levels.
The [new measurements](17-boost-copy.md) show how we checked sample selection.
