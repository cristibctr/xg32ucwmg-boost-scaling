# Integer scaling on the ASUS XG32UCWMG

[Project home](../README.md) · [Install and verify the OSD switch](install.md) · [First hardware test](22-osd-hardware.md)

## Which result applies to my monitor?

| Method | Hardware evidence | Read first |
|---|---|---|
| MCM103 OSD switch | One assembled XG32UCWMG. USB update, AC restart and a working switch at 1080p and 480 Hz. | [Use the menu](install.md#check-the-switch) |
| Temporary UART change | Digital measurements on stock firmware. Requires an internal connection. | [Measurements](17-boost-copy.md) |
| Automatic MCM103 and MCM105 | Emulation only. Keep both off update drives. | [Automatic builds](18-boost-firmware.md) |
| Emergency restore | No independent recovery method verified. | [Recovery limits](19-usb-recovery.md) |

## Use, verify or rebuild

- [Installation](install.md) covers the exact model and file, the USB drive, the controls and error messages.
- [22 · First installation](22-osd-hardware.md) records the working update and the earlier inconclusive stock test.
- [20 · Menu switch](20-osd-toggle.md) explains the patch, checksum, build commands and emulator tests.
- [19 · Recovery](19-usb-recovery.md) distinguishes a working updater with no video from a failed boot.
- [10 · Tools](10-tools.md) lists the read-only checks, test pages, builders and UART tools.

## Understand the result

- [01 · The original problem](01-problem.md) shows the factory Boost and 4K reference photos.
- [06 · Root cause](06-root-cause.md) explains the separate horizontal and vertical paths.
- [17 · Horizontal copying](17-boost-copy.md) covers nine patterns, the column scan and a [camera check](17-boost-copy.md#check-after-reassembly).
- [16 · Horizontal position](16-boost-position.md) explains why setting the exact 2× step alone left the picture soft.
- [04 · Register map](04-register-map.md) lists the measured controls and addresses.
- [09 · Other monitors](09-other-monitors.md) explains why a similar panel does not imply compatibility.

## Follow the investigation

| Report | Subject |
|---|---|
| [02 · Hardware](02-hardware-and-console.md) | Main board and UART access used for the bench tests |
| [03 · Measurements](03-measurement-method.md) | What the image counters measure |
| [05 · Experiments](05-experiments.md) | Sweeps, rejected settings and later results |
| [07 · Firmware analysis](07-firmware-analysis.md) | Container, processors and stock program |
| [08 · Corrections](08-dead-ends-and-corrections.md) | Why early explanations failed |
| [11 · Audit](11-boost-audit.md) | Bank selection, delayed writes and optical controls |
| [12 · F0 and access](12-f0-and-access.md) | Paired fields, VividPixel and USB command handling |
| [13 · F0 limits](13-f0-limits.md) | Sharpness comparison and the limits of saved data |
| [14 · USB bridge](14-usb-bridge.md) | Which devices can read scaler registers |
| [15 · External diagnostics](15-external-diagnostics.md) | NT68575 identification and support tools |
| [18 · Automatic firmware](18-boost-firmware.md) | Earlier experimental builds without a menu switch |
| [21 · Automatic MCM103 tests](21-mcm103-preflight.md) | FAT32 layout, file selection and startup simulation |
| [Archive](archive/README.md) | Historical reports with some superseded conclusions |

## Files

- [Raw measurements](../data/logs/) · [Register dumps](../data/register-dumps/) · [Sweeps](../data/sweeps/)
- [Firmware tools](../tools/firmware/) · [Ghidra setup](../tools/ghidra/README.md) · [Test suite](../tests/)
- [Reference photographs](../photos/) · [Board photographs](../photos/teardown/)
