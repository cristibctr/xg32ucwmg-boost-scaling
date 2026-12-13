# 01 · Why 1080p looked soft at 480 Hz

The [Integer Scaling switch](../README.md) now works on one XG32UCWMG
with MCM103. These photographs and observations describe the original
problem. The [first installation](22-osd-hardware.md) came later.

## The monitor

- **Model:** ASUS ROG Strix OLED XG32UCWMG. A 31.5" LG Display WOLED panel with a physical grid of 3840 × 2160.
- **Dual mode:** the monitor supports two modes:
  - **4K at 240 Hz**: native, 1:1.
  - **"Boost" at 1920 × 1080 / 480 Hz**: the monitor receives 1080p and stretches it to fill the 4K panel.
- **Scaler:** Novatek **NT68575**. The firmware string `Scaler NT68575` and the ASUS updater's Novatek plug-in
  identify it; the chip itself is under a heatsink. The firmware is SPARC (Leon2M + Leon2S cores) plus an 8051 standby
  controller, packed in a Novatek `NVTSC_IMG` container.
- We analyzed MCM103 and MCM105. Only the MCM103 OSD build ran on the test monitor.

Since 1920 × 2 = 3840 and 1080 × 2 = 2160, Boost is an exact 2× scale. The ideal result is **integer scaling** (also
called nearest-neighbour or pixel doubling): every source pixel becomes a crisp 2 × 2 block of physical pixels, and the
image looks exactly like a native 1080p panel of the same size.

## What actually happens

In factory Boost, horizontal and vertical lines behave differently.

- **Horizontal lines** look sharp. The evidence supports [row pairing](06-root-cause.md)
  in the panel. We did not measure the panel drive directly.
- **Vertical lines** (1 px wide, alternating columns) are blended. A single white column on black becomes **two bright
  physical columns with a dimmer column on each side**, a four-column footprint instead of two.

Macro photos of the subpixels (red channel):

| 4K native reference | 1080p Boost | Boost, lower exposure |
|---|---|---|
| ![4K](../photos/4k-reference.jpg) | ![Boost](../photos/1080p-boost.jpg) | ![Boost repeat](../photos/repeat-reported-as-boost.jpg) |

Clipping and camera processing prevent an exact measurement of the weights. The live counter also
combines many pixels into one reading. See the [optical test](11-boost-audit.md).

Desktop text and pixel-art games at 1080p/480 Hz therefore look slightly soft, like a 1080p image upscaled by a
video player rather than shown on a native 1080p panel.

## Test conditions

- **The input must be 1920 × 1080.** A 3840-wide input (GPU doing the horizontal doubling) doesn't count as a fix,
  and neither does running 4K 240 Hz with GPU integer scaling. The goal was 1080p at 480 Hz, pixel-perfect.
- **No SPI programmer** or verified backup was available. The early tests used only
  live registers. The later USB test carried a risk of permanent failure.
- **Panel-safety red zone.** No writes to anything that could plausibly touch OLED power, brightness limiting (ABL),
  burn-in protection, Vcom, PLLs or DDR configuration.
- **Logic-level only wiring.** The debug-header connection used a 3.3 V USB-UART adapter, GND + TX + RX only.
  The adapter's VCC was never connected.

## Timeline in brief

1. **Firmware-only phase (Nov – early Dec 2026).** Static analysis and emulation of the stock firmware. Found the
   mode-selection code and the block that is programmed 1920 → 3840 ("block 9"). Several wrong turns along the way,
   e.g. an HDR10+ tone-mapping engine first mistaken for the resampler (see [08](08-dead-ends-and-corrections.md)).
   Reports for this phase are in [archive/](archive/).
2. **Teardown and console (6 Dec).** Found the Leon2M debug console on an internal header, got live read/write access
   to scaler MMIO, and captured the first live 4K-vs-Boost register diff.
3. **Live experiments (6–7 Dec).**
   - Found register `0x20` (an enhancement/sharpening control that can make hard edges crisp).
   - Built a fully automated blind measurement bench.
   - Swept individual register bits and compared the two line orientations.
4. **Offline review.** Replayed the stock writes and identified gaps in the sweep.
   See the [review](11-boost-audit.md).
5. **13 December.** Measured the [two horizontal sections](16-boost-position.md).
   With the usual mapping, [block 9 register 24](17-boost-copy.md) gave the expected
   edge counts for 2× column copying at 480 Hz.
6. **Firmware and recovery checks.** We built [MCM103 and MCM105 candidates](18-boost-firmware.md)
   for offline tests. On the assembled MCM103 monitor, we reached the normal
   [USB update screen with no video input](19-usb-recovery.md) and no drive.
7. **14 December.** The [MCM103 OSD switch](20-osd-toggle.md) worked on the
   assembled monitor after a USB update and AC restart. The PC still sent
   1920 × 1080 at 480 Hz. [Emergency recovery](19-usb-recovery.md) remains unverified.
