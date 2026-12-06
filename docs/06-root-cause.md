# 06 – Root cause

## Two directions, two different mechanisms

```
GPU 1920×1080 ──► NT68575 scaler ──────────────────────────► LG panel / T-CON ─────────────► 3840×2160 pixels
                  block 9: 1920 → 3840 columns (BLENDED)      1080 rows → 2160 rows (EXACT)
                  rows stay 1080                              each row driven onto 2 physical rows
```

### Vertical: done by the panel, exact

- **What the chip sends.** Block 9's input and output heights are both 1080. In Boost, the firmware's panel timing is
  **3840 active columns × 1080 active lines** (4416 clocks/line, 1184–1185 total lines at 480 Hz).
- **What the panel does.** It lights 2160 physical rows from those 1080 lines by driving pairs of gate lines (rows)
  with the same data.
  - LG Display describes this design in its patents
    ([US20240221680A1](https://patents.google.com/patent/US20240221680A1/en),
    [US12334021B2](https://patentimages.storage.googleapis.com/2d/0b/a9/4bac34d6975790/US12334021B2.pdf)):
    adjacent gate lines driven together, and horizontal resizing done separately, upstream.
- **Why this is exact.** It's a copy at the electrical level.
- **Why it exists.** An OLED panel writes one row at a time, and each row needs a minimum charge time. 2160 row-writes
  per frame can't be done 480 times a second; 1080 can. Row pairing is what makes 480 Hz possible.
- **Evidence, inferred:** 1-px horizontal lines are always perfectly pure (D004 reads 0), and the chip only ever sends
  1080 lines. The panel's internal row drive itself was not probed.

### Horizontal: done by the scaler, interpolated

The firmware's panel timing tables (`0x1F04DE` / `0x1F7FF8`) have only **3840-wide** entries: 3840 × 2160 (three
variants) and 3840 × 1080. The panel always receives full 3840-column rows. Within a row, every column has its own
source driver and all are written at once, so halving the columns would give the panel no speed benefit. There's no
1920-column panel mode, so the horizontal stretch must happen in the scaler.

Block 9 does it with a **centre-aligned 2-tap linear interpolator**. Mapping output column `j` to source position
`(j + 0.5)/2 − 0.5`:

```
j = 2k     → source k − 0.25  →  out[2k]   = ¼·x[k−1] + ¾·x[k]
j = 2k+1   → source k + 0.25  →  out[2k+1] = ¾·x[k]   + ¼·x[k+1]
```

A single white source column therefore spreads over four output columns, `[¼ ¾ ¾ ¼]`. That's the "two bright, two
dim" footprint in the photos. For alternating 1-px lines `a, b`, every output column becomes `¾a + ¼b` or `¼a + ¾b`, so
the contrast is **halved** and 0/255 lines become 64/191. That's why pure black/white vertical lines turn into
mid-tones while horizontal lines don't.

The blur is identical across the screen width (band test), so the phase is constant: a fixed 2× centre-aligned
scaler, not an endpoint-aligned step that drifts.

## Why it can't be switched off

1. **No register selects another kernel.** All 256 block 9 registers were swept bit by bit, including write-only
   strobes ([05](05-experiments.md)). The filter-adjacent registers are the same in 4K and Boost, and the firmware
   writes them once at init regardless of mode.
2. **No coefficients are loaded.** No code in the firmware streams filter taps into block 9 or the D003 scalers.
   - The only loadable-coefficient engine in the image (`0xD004` module) is dead code that nothing calls.
   - Live, D004 turned out to be a statistics engine.
   - So the `[¼ ¾]` weights are fixed in the silicon.
3. **The panel can't take over.** Its only modes are 3840 wide.
4. **The firmware CPU can't do pixel work.** 3840 × 1080 × 480 ≈ **2 billion pixels per second**. That's far beyond a
   Leon2 SPARC core, and the pixels don't pass through the CPU.

## Why sharpening can never undo it exactly

Write the doubling as "insert a zero between source samples, then filter". Then the scaler's filter and the ideal
duplication filter are, in z-transform terms:

```
bilinear (measured):   H(z) = ¼ (1 + z⁻¹)³          taps [¼ ¾ ¾ ¼]
nearest-neighbour:     N(z) =   (1 + z⁻¹)           taps [1 1]
```

To turn the scaler's output into NN, a post-filter `G` would need `G·H = N`:

```
G(z) = N / H = 4 / (1 + z⁻¹)²
```

That has a **double pole at z = −1**, the Nyquist frequency of the output grid. It would need infinite gain at
Nyquist, so it's unstable and has no finite filter. Every sharpener after the scaler, including the OSD Sharpness
banks and block 9 `0x20`, can only approximate it. That's exactly what was measured: right on some contrasts, wrong on
others.

**A pre-filter on the GPU side can't help either.** For out[2k] = out[2k+1] the bilinear equations require
`¼·y[k−1] = ¼·y[k+1]` for every k. The input would have to be periodic, which isn't true of any real image.

## Why a chip would blend at all

Copying is cheaper than blending, so why build a blender?
- **It's a general resizer.** The same block handles non-integer ratios (e.g. 1440p → 4K, 1.5×), where plain copying
  gives uneven 1- and 2-pixel-wide columns. Such scalers are designed around interpolation, and 2× runs through the
  same path.
- **It treats pixels as point samples, not squares.** A new sample a quarter of the way between two old ones is
  "correctly" their blend. Copying is only right if pixels are squares, which is how games and pixel art treat them.
- **Nobody added the switch.** A copy mode would cost almost nothing in silicon, but monitor scalers are tuned for
  video and desktop use, and integer scaling is a niche request.

## Bottom line

The horizontal blur in Boost mode is a fixed property of the NT68575 scaler. There's no exposed nearest-neighbour mode,
and the panel only accepts full-width rows. With this scaler, no register setting or firmware patch can make 1920 ×
1080 @ 480 Hz pixel-perfect. Only Novatek could say whether the silicon has an undocumented mode outside the
registers reachable here. Nothing found suggests one exists.
