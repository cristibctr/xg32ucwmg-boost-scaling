# ASUS XG32UCWMG · Integer scaling at 1080p and 480 Hz

This firmware adds **Gaming → Integer Scaling** to the monitor’s on-screen display (OSD).
Keep the PC at **1920 × 1080, 480 Hz**. Select **On** to copy each source column
twice or **Off** for the original ASUS scaling. The switch works with the case
closed and needs no serial cable or background app.

**First hardware result · 14 December 2026**

A ROG Strix OLED XG32UCWMG on MCM103 accepted the update from a USB drive.
After an AC power cycle, the owner confirmed that the switch and integer scaling
worked. Windows reported 1920 × 1080 at 480 Hz over DisplayPort.
[Read the test report](docs/22-osd-hardware.md).

> [!WARNING]
> **Experimental firmware. Use at your own risk.**
> We tested the XG32UCWMG on MCM103. [Installing from MCM105](docs/20-osd-toggle.md#compatibility)
> may also work, but we have not tested that downgrade on hardware.
> Compatibility with the [XG32UCWG](docs/09-other-monitors.md), other models and
> other versions is unknown. A failed update can leave the monitor unusable.
> We have no verified [recovery method](docs/19-usb-recovery.md).

**[Installation and checks](docs/install.md)** · **[Download OSD v0.2.0-alpha.2](https://github.com/cristibctr/xg32ucwmg-boost-scaling/releases/tag/v0.2.0-alpha.2)** · [Build from ASUS MCM103](docs/20-osd-toggle.md#reproduce-the-build)

The new ZIP contains the **same firmware bytes** as the OSD `v0.2.0-alpha.1`
hardware test. If the switch already works, **do not update again**.

## Use the switch

1. Enable **Frame Rate Boost**. Select **1920 × 1080 at 480 Hz** on the PC.
2. Open **Gaming → Integer Scaling** below **ASUS DisplayWidget Center**.
3. Press the joystick to switch between **On** and **Off**. Check a thin vertical
   line or small text. [Compare both sides of the screen](docs/17-boost-copy.md#check-after-reassembly).

The menu is part of the firmware. The switch reads the current scaler setting
and saves no preference. Check it again after changing modes or power.
In native 4K the switch should be gray. **Off** leaves the custom firmware installed.

## What changes on screen

![One bright source column. The factory model lights two center columns and two dim neighbors. Integer scaling lights only the two center columns.](docs/column-copy.svg)

*Illustration of the [scaling model](docs/06-root-cause.md). The [original photos](docs/01-problem.md)
show factory Boost and a native 4K reference. No post-update macro photo is available.*

The Novatek NT68575 scaler doubles the width from 1920 to 3840 columns.
The switch sets block 9 register `0x24` to `0x02` for copying or `0x00` for
factory processing. It leaves the sharpness and position controls alone.
The panel appears to double the 1080 rows separately.

| Evidence | What it shows |
|---|---|
| [Physical USB update](docs/22-osd-hardware.md) | The new menu worked on one assembled monitor after power was removed and restored. |
| [Measurements on stock firmware](docs/17-boost-copy.md) | A temporary UART change to the same register matched all nine edge-count predictions. A line scan covered all 960 source columns in the measured half. |
| [Firmware tests](docs/20-osd-toggle.md) | The menu, control checks and mode changes ran in emulation. The tests cannot establish a failure rate or confirm every physical pixel. |

## Identify the firmware

Use the **OSD** ZIP on the [release page](https://github.com/cristibctr/xg32ucwmg-boost-scaling/releases/tag/v0.2.0-alpha.2).
The extracted `XG32UCWMG.bin` is **3,324,800 bytes**. Check its SHA-256 against this value.

```text
8f5ad4632b9c23272c619d0e5efc69c4b17ce875d636c33cb96dc7067ee54f94
```

The [automatic builds](docs/18-boost-firmware.md) are separate, offline experiments.
They have no menu switch. The automatic MCM103 file has the same size and a different hash.
The three `.cmd` files in the repository use an internal UART connection. They do not install firmware.

## Research and tools

- [Documentation index](docs/README.md) · [Register map](docs/04-register-map.md) · [Source and tools](docs/10-tools.md)
- [How the switch works](docs/20-osd-toggle.md) · [Why the original picture was soft](docs/06-root-cause.md) · [USB recovery limits](docs/19-usb-recovery.md)
- [Report a result](https://github.com/cristibctr/xg32ucwmg-boost-scaling/issues/new?template=osd-report.md) from an existing installation. Exclude serial numbers, flash dumps and personal data.

Run `python tools/check_copy.py` to analyze the recorded measurements without a monitor.
The Git tree holds the source, tests and research data. The complete modified update is
a prerelease asset. ASUS, Novatek and LG Display have no affiliation with this project.
