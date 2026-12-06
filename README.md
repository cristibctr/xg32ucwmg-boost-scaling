# ASUS ROG Strix OLED XG32UCWMG: why 1080p @ 480 Hz is blurry, and why it can't be fixed

An investigation of the horizontal blur in the 1920 × 1080 / 480 Hz "Boost" (dual-mode) setting of the ASUS XG32UCWMG
(Novatek NT68575 scaler, LG Display 31.5" WOLED panel). It covers firmware reverse engineering, opening the monitor,
getting a live debug console on the scaler, and several thousand automated register experiments.

## TL;DR

- **Symptom:** in Boost mode a 1080p image is doubled to the 4K panel. Vertically it's perfect (each row is
  repeated exactly), but horizontally it's soft. A 1-pixel vertical line becomes a bright pair of columns with a dim
  column on each side, instead of a clean 2-pixel-wide line.
- **Where it happens:** the two directions are doubled by different parts.
  - **Vertical 1080 → 2160** happens **inside the LG panel**, which drives two physical rows with the same data. This
    is exact and is the reason 480 Hz is possible at all.
  - **Horizontal 1920 → 3840** happens **inside the Novatek scaler**, in a hardware block at MMIO `0xCF01F400`
    ("block 9"). It takes 1920 columns in and produces 3840 out.
- **What the scaler does:** it's a fixed, centre-aligned **2-tap bilinear interpolator**:

  ```
  out[2k]   = ¼·x[k−1] + ¾·x[k]
  out[2k+1] = ¾·x[k]   + ¼·x[k+1]
  ```

  That's exactly the measured `[¼ ¾ ¾ ¼]` footprint. The blur is identical across the whole screen width.
- **Can it be fixed?** **No, not with anything reachable on this hardware.**
  - Every register of the scaler block (0x00–0xFF) was tested live, including write-only probes, and so were all
    256 values of the only filter-related register. None switches to nearest-neighbour (pixel duplication).
  - The firmware never loads filter coefficients; the kernel is fixed in silicon.
  - The firmware's panel timing table only has 3840-wide panel modes, so the stretch can't be handed to the panel.
  - Sharpening after the blend can't undo it exactly (see [root cause](docs/06-root-cause.md)).
- **Best approximation found:** writing `0x82` (stock `0x80`) to block 9 register `0x20` (address `0xCF01F480`).
  - Effect: hard black/white edges become perfectly crisp, but low-contrast detail is still blended.
  - Persistence: lost on power cycle. Needs the UART console.
- **Other monitors:** the LG 32GS95UE and ASUS PG32UCDP (same panel family) show the same horizontal-only
  smoothing. No vendor firmware is known to fix it.

## Documentation

| Doc | Contents |
|---|---|
| [01 – The problem](docs/01-problem.md) | What dual mode is, what the blur looks like, photos, constraints |
| [02 – Hardware access and UART console](docs/02-hardware-and-console.md) | Opening the monitor, debug header pinout, console commands, safety |
| [03 – Measurement method](docs/03-measurement-method.md) | How the picture was judged blind via the chip's own statistics engine; the V/H test |
| [04 – Register map](docs/04-register-map.md) | Everything learned about the scaler's register banks |
| [05 – Experiments and results](docs/05-experiments.md) | Every sweep/test, with numbers |
| [06 – Root cause](docs/06-root-cause.md) | The kernel, the maths, why vertical is clean, why no sharpening can fix it |
| [07 – Firmware analysis](docs/07-firmware-analysis.md) | Static reverse engineering of the MCM103/MCM105 firmware |
| [08 – Dead ends and corrections](docs/08-dead-ends-and-corrections.md) | Hypotheses that were wrong, and why |
| [09 – Other monitors](docs/09-other-monitors.md) | Same-panel monitors and the wider picture |
| [10 – Tools and reproduction](docs/10-tools.md) | How to run the scripts in `tools/` |
| [archive/](docs/archive/) | Earlier-phase reports, kept for the record (some conclusions superseded) |

## Repository layout

```
docs/                 write-up (start with 01)
docs/archive/         earlier reports from the firmware-only phase
tools/uart-bench/     UART console scripts, pattern server, test pages, Windows helpers
tools/firmware/       NVTSC_IMG container parser/extractor + disassembly exporter (no firmware included)
tools/ghidra/         Ghidra memory map, seeds, function names, headless runner + how to reproduce
data/register-dumps/  live register dumps (4K vs Boost, all scaler banks, OSD sharpness variants)
data/sweeps/          bit-sweep and value-search outputs
data/logs/            raw experiment logs
photos/               macro photos of the panel subpixels (4K reference vs Boost)
photos/teardown/      main board and internals (labels blurred), annotated J29 UART pinout
```

**Not included:** ASUS firmware images and update packages (download them from ASUS), datasheets, and third-party
decompilations. The firmware disassembly and the Ghidra project can be regenerated from the official package. See
[tools/ghidra/README.md](tools/ghidra/README.md).

## Disclaimer

- Opening the monitor voids its warranty and exposes you to mains-powered circuitry.
- Writing to scaler registers can produce a garbled or blank picture until the next mode change or power cycle.
- Some register areas on this chip likely feed OLED brightness or burn-in protection, and were deliberately left alone.
- Nothing here was flashed to the monitor.
- Novatek, ASUS and LG Display are not affiliated with this work. Everything is reverse-engineered and may be wrong in
  details. Measurements come from one unit running firmware MCM103/MCM105.
