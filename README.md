# ASUS XG32UCWMG · Integer scaling at 1080p and 480 Hz

**Block 9 register `0x24 = 0x02` selects horizontal pixel copying on the test unit.**
The PC still sends 1920 × 1080 at 480 Hz over DisplayPort. The Novatek NT68575
outputs 3840 × 1080. The evidence supports row pairing in the panel.

In the [live tests](docs/17-boost-copy.md), all nine black and white patterns gave the
expected edge counts. A [line scan](data/logs/columns_20261213.csv) checked all 960
source columns in the measured half. Six gray and color boundaries changed at the
same sample position. The counters cover the left half of the image. We have no macro
photo of the new setting or direct measurement of the panel drive.

> [!WARNING]
> **Offline firmware experiments only. Do not flash either build.**
> The live UART test ran on stock firmware. A failed boot may require board repair.
> See [what ASUS documents](docs/19-usb-recovery.md#what-asus-documents).

## Firmware experiments

| Prerelease | ASUS base | Behavior in emulation |
|---|---|---|
| [Automatic · v0.1.0-alpha.1](https://github.com/cristibctr/xg32ucwmg-boost-scaling/releases/tag/v0.1.0-alpha.1) | MCM103 and MCM105 | [Selects copying automatically](docs/18-boost-firmware.md) for the target dimensions. |
| [OSD switch · v0.2.0-alpha.1](https://github.com/cristibctr/xg32ucwmg-boost-scaling/releases/tag/v0.2.0-alpha.1) | MCM103 only | Adds [Gaming → Integer Scaling](docs/20-osd-toggle.md). Press the joystick to switch copying on or off. |

These are separate experiments. The OSD build starts from the original ASUS
MCM103 image. It adds a manual switch and leaves the automatic release unchanged.

## Use the setting

These Windows controls require the connected **J29 UART** on COM4, the tested FTDI
adapter, Python 3.12 and pyserial. No firmware update or background program is needed.
Use them only with the tested monitor and connection.

1. Select Frame Rate Boost and 1920 × 1080 at 480 Hz. The tests used VividPixel 50.
2. Run [Enable Integer Scaling](Enable%20Integer%20Scaling.cmd). It changes one live register.
3. Run [Check Integer Scaling](Check%20Integer%20Scaling.cmd) for a read-only test.
   It shows patterns for about ten seconds. Press Esc to stop.
4. To undo, run [Restore Factory Scaling](Restore%20Factory%20Scaling.cmd).
   This restores only the interpolation control.

The setting survived a switch to 4K at 240 Hz and back. **It also stays set in 4K.**
Use Restore for factory processing there. If a reset clears the setting, run Enable again
in Boost. Persistence after power loss is untested. No USB or DisplayPort control path
to this register has been verified.

## Can I disconnect UART?

Yes. Removing power may clear the live setting. Both firmware experiments
work without UART in emulation. The OSD switch uses the current register value
and saves no preference. The tests do not establish that the monitor will boot
or recover after a failed update. Keep both builds off update media.

We reached the [USB update screen without DisplayPort](docs/19-usb-recovery.md)
on MCM103. We used empty USB ports. Recovery after a failed boot is still unverified.

After a restart, open [Check pixel copying](tools/pixel-check.html) in a browser.
Use a close-up photo to inspect each half of the panel. The page works offline.
It does not change settings or read the register. See [the limits](docs/17-boost-copy.md#check-after-reassembly).

## Reproduce the result offline

Run `python tools/check_copy.py` to analyze the [recorded samples](data/logs/copy_20261213.csv).
See [the measurements](docs/17-boost-copy.md) for the controls, the rejected runs and the limits.
The [column test](tools/column-test.html) provides a pattern for an optical check.
The other reports cover firmware analysis, the UART connection and earlier experiments.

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
| [17 – Pixel copying at 480 Hz](docs/17-boost-copy.md) | Enable, check, restore and interpret the digital measurements |
| [18 – Firmware candidate](docs/18-boost-firmware.md) | Mode selection, USB checks, boot tests and limits on recovery |
| [19 – USB recovery](docs/19-usb-recovery.md) | No-video test, wake buttons and the need for a running main program |
| [20 – Integer Scaling in the OSD](docs/20-osd-toggle.md) | MCM103 switch, joystick tests, guard conditions and reproducible archive |
| [21 – Automatic MCM103 preflight](docs/21-mcm103-preflight.md) | FAT32 readback, file selection, startup emulation and recovery limits |
| [archive/](docs/archive/) | Earlier-phase reports, kept for the record (some conclusions superseded) |

## Repository layout

```
docs/                 start with 17 for the fix or 01 for the original problem
docs/archive/         earlier reports from the firmware-only phase
tools/boost_copy.py   guarded status, enable and restore commands
tools/check_copy.py   offline replay or read-only live pattern test
tools/audit_boost.py  offline analysis of the original captures
tools/boost_position.py  offline comparison of the position model with 137 edge measurements
tools/column-test.html   optical test with local reference levels
tools/uart-bench/     UART console scripts, pattern server, test pages, Windows helpers
tools/firmware/       firmware builder, verifier, replays, packaging and disassembly tools
tools/ghidra/         Ghidra memory map, seeds, function names, headless runner + how to reproduce
data/register-dumps/  live register dumps (4K vs Boost, all scaler banks, OSD sharpness variants)
data/sweeps/          bit-sweep and value-search outputs
data/logs/            raw experiment logs
photos/               macro photos of the panel subpixels (4K reference vs Boost)
photos/teardown/      main board and internals (labels blurred), annotated J29 UART pinout
```

The Git tree contains source, tests and measurements. The modified images are
separate prerelease assets. The original ASUS packages, datasheets and third-party
decompilations are excluded. To regenerate the firmware disassembly and the
Ghidra project, see [tools/ghidra/README.md](tools/ghidra/README.md).

## Disclaimer

- [ASUS warns against opening the monitor](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/XG32UCWMG_English.pdf#page=6) due to shock risk.
- Writing to scaler registers can produce a garbled or blank picture until the next mode change or power cycle.
- Some register areas on this chip likely feed OLED brightness or burn-in protection, and were deliberately left alone.
- Nothing here was flashed to the monitor.
- Novatek, ASUS and LG Display are not affiliated with this work. Everything is reverse-engineered and may be wrong in
  details. Measurements come from one unit running firmware MCM103/MCM105.
