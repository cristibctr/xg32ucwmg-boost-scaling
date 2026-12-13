# ASUS XG32UCWMG · Horizontal blur at 1080p and 480 Hz

An investigation of the horizontal blur in the 1920 × 1080 / 480 Hz "Boost" (dual-mode) setting of the ASUS XG32UCWMG
(Novatek NT68575 scaler, LG Display 31.5" WOLED panel). It covers firmware reverse engineering, opening the monitor,
getting a live debug console on the scaler, and several thousand automated register experiments.

## Findings

**No tested setting has shown exact pixel doubling at 480 Hz.**
The [live tests on 13 December](docs/16-boost-position.md) identified a way to set the
horizontal step to exactly half an input column. The line readings still matched the original blur signature.

- The monitor accepts 1920 × 1080 in Boost mode. Block 9 takes 1920 columns and produces 3840.
  It keeps 1080 rows. The photos and line tests support vertical row pairing inside the panel.
- A single bright column spreads across several physical columns. A centre-aligned linear blend fits the
  shape. The exact weights remain unmeasured.
- The firmware uses selector 8 to write to banks 0 through 7. The startup call previously attributed to
  block 9 does **not** set its sharpness byte.
- The sweep left 34 changed bytes after failed hold checks. This includes both output width fields.
  The old results cannot exclude a control that needs two writes.
- On five extra gray pairs, register `0x20 = 0x69` gave a mean vertical/horizontal counter mismatch of
  **5.95%**, compared with **43.90%** for the previous black/white candidate `0x82`. The counter cannot
  measure individual columns. Neither setting is a verified fix.
- The new measurements fit two horizontal sections. F2 and F6 set their starting steps,
  F4 and F8 change the steps along a row, and FA sets the boundary. With F0 enabled and
  all five pairs zero, the scaler raised a buffer flag. The [earlier F0 comparison](docs/13-f0-limits.md)
  did not check this flag.
- The [USB bridge trace](docs/14-usb-bridge.md) shows that the scaler initiates transfers to the
  USB-C power controller. No verified USB or DisplayPort route to block 9 was found.

[Download or open the local column test](tools/column-test.html) to check the panel with a macro camera.
It needs no serial connection. For offline analysis run `python tools/audit_boost.py`.

## Documentation

| Doc | Contents |
|---|---|
| [01 – The problem](docs/01-problem.md) | What dual mode is, what the blur looks like, photos, constraints |
| [02 – Hardware access and UART console](docs/02-hardware-and-console.md) | Opening the monitor, debug header pinout, console commands, safety |
| [03 – Measurement method](docs/03-measurement-method.md) | What the image counter measures and how to interpret it |
| [04 – Register map](docs/04-register-map.md) | Everything learned about the scaler's register banks |
| [05 – Experiments and results](docs/05-experiments.md) | Every sweep/test, with numbers |
| [06 – Root cause](docs/06-root-cause.md) | Evidence for the two axes and the limits of the interpolation model |
| [07 – Firmware analysis](docs/07-firmware-analysis.md) | Static reverse engineering of the MCM103/MCM105 firmware |
| [08 – Dead ends and corrections](docs/08-dead-ends-and-corrections.md) | Hypotheses that were wrong, and why |
| [09 – Other monitors](docs/09-other-monitors.md) | Same-panel monitors and the wider picture |
| [10 – Tools and reproduction](docs/10-tools.md) | How to run the scripts in `tools/` |
| [11 – Firmware replay and log review](docs/11-boost-audit.md) | Corrected bank selection, delayed writes and optical test candidates |
| [12 – F0 and external access](docs/12-f0-and-access.md) | Paired fields, four stock firmware images, VividPixel and USB command handling |
| [13 – What the saved tests tell us about F0](docs/13-f0-limits.md) | Comparison with all 256 sharpness values, order of writes and eight firmware images |
| [14 – Can the USB hub read block 9?](docs/14-usb-bridge.md) | Power controller, DDC pin assignments and offline transfer tests |
| [15 – NT68575 external diagnostics](docs/15-external-diagnostics.md) | Scaler labels, shared updater library, service tools and vendor contacts |
| [16 – Horizontal position at 480 Hz](docs/16-boost-position.md) | F0 and five pairs, buffer status, edge positions and exact 2× step tests |
| [archive/](docs/archive/) | Earlier-phase reports, kept for the record (some conclusions superseded) |

## Repository layout

```
docs/                 write-up (start with 01)
docs/archive/         earlier reports from the firmware-only phase
tools/audit_boost.py  offline analysis of the original captures
tools/boost_position.py  offline comparison of the position model with 137 edge measurements
tools/column-test.html   optical test with local reference levels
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
