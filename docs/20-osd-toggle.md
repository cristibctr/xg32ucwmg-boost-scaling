# 20 · How the MCM103 Integer Scaling switch works

The switch ran on [one XG32UCWMG after a USB update and AC restart](22-osd-hardware.md).
The [v0.2.0-alpha.2 prerelease](https://github.com/cristibctr/xg32ucwmg-boost-scaling/releases/tag/v0.2.0-alpha.2)
packages the same firmware with an updated guide and the USB file name.
See [installation and checks](install.md) for the monitor procedure.

> [!WARNING]
> **Experimental firmware. Use at your own risk.** A firmware fault can prevent
> startup. [Recovery before the main program starts](19-usb-recovery.md) is unverified.

## Compatibility

We tested the USB update on one XG32UCWMG running MCM103. It may also work
from MCM105 on the same model. Installing this image would replace MCM105
with modified MCM103. We have not tested that downgrade on a monitor.

In an [offline test](../tools/firmware/replay_update_sum.py), the stock
XG32UCWMG MCM105 checksum routine accepted the OSD file (`D150` matched
`D150`) and rejected a one-bit change (`D14F`). This test covers only the
checksum. It cannot confirm installation, startup or operation.

The [XG32UCWG firmware targets a different scaler](15-external-diagnostics.md#which-monitors-match).
Compatibility with that model, other monitors and other versions is unknown.

## What the switch does

**Gaming → Integer Scaling** is the eighth row, below ASUS
DisplayWidget Center. The original seven controls stay in order. With Frame
Rate Boost active and the correct geometry, pressing the joystick or moving it
right toggles the switch. Closing the menu leaves the current value in place.
The new label stays in English for all 23 language settings. The details
below come from the code and emulator tests. The owner confirmed the
working switch on hardware. We did not test every state on the monitor.

| Event | OSD build behavior |
|---|---|
| Enter 1080p Boost | Read the live value. A factory value of zero stays Off. |
| Select On | Change block 9 register `0x24` from `0` to `2` for horizontal pixel copying. |
| Select Off | Change `2` back to `0` for factory processing. |
| Change the main image dimensions away from the target | Clear an exact `2`. Leave other values alone. |
| Use native 4K | Show a gray switch. Navigation skips the row. |
| Remove power | The menu survived the installation restart. No preference is saved. Persistence of On across a later restart is unknown. |

The [automatic builds](18-boost-firmware.md) select copying during mode setup.
The OSD build starts from the original ASUS MCM103 file and requires a manual
selection to enable copying. The two MCM103 files have the same size. Use
their hashes to distinguish them. Keep the automatic build off update media.

## How the patch works

The [builder](../tools/firmware/build_osd.py) uses a dormant Overclocking
entry in the Gaming menu. Stock MCM103 does not list that entry. We found no
stock menu switch for integer scaling. All addresses below are MCM103 runtime
addresses.

| Address | Change |
|---|---|
| `0x6EEB4`, `0x1ABCA7` | Raise the row count to eight. Map the last row to item ID 0. |
| `0x4F5C8`, `0x4AB98` | Remove the unused preview call and use its code space for the new routines. |
| `0x5AF90`, `0x5B258`, `0x79FD0` | Draw the label, native switch and selection highlight. |
| `0x842C0`, `0x34E2C` | Check availability, handle a press and check the result again. |
| `0x100044` | Clear copying on a change away from the target. Preserve the stock diagnostic. |

The switch checks the Boost flag and primary channel dimensions. The input
must be 1920 × 1080 and the scaler output must be 3840 × 1080. It also checks
six size pairs and four control bytes against the [captured Boost state](../data/register-dumps/dump_boost.txt).
It has no separate refresh rate check. The hardware measurements used 480 Hz.

Only control words `0` and `2` at `0xCF01F490` permit a toggle. A press
reads back the state. If the checks fail after a write, the handler clears
only an exact `2`. It leaves an unknown value untouched. No new preference
is written to nonvolatile memory.

The [counter measurements](17-boost-copy.md) used a temporary UART change on
stock MCM103. It supports horizontal copying. Row pairing in the panel remains
an inference. The new firmware adds menu and input code beyond the automatic
patch. That increases the number of possible failure points. The tests cannot
quantify the risk of a failed flash or boot.

## Reproduce the build

Use Python 3.12 from the repository root at tag `v0.2.0-alpha.2`.
Extract the original [ASUS MCM103 package](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/ASUS_XG32UCWMG_MCM103.zip)
locally. Set `$stock` to the extracted `USBFlashDriveUpdate/XG32UCWMG.bin`.
Use a new local directory for the release archive.

```powershell
$stock = 'C:\research\MCM103\USBFlashDriveUpdate\XG32UCWMG.bin'
$file = 'XG32UCWMG-MCM103-integer-osd.candidate'
python -I tools/firmware/build_osd.py $stock --output $file
python -I tools/firmware/build_osd.py $stock --verify $file
python -I tools/firmware/build_osd.py $stock --package osd-release
```

To check an existing download, skip `--output`. Set `$file` to the path
of `XG32UCWMG.bin` extracted from the **OSD ZIP**, then run `--verify`.
Keep the original ASUS file in a different folder. The inner `SHA256SUMS.txt`
covers the firmware. The separate one on GitHub covers the ZIP.
The build commands only read or create local files.

| File | SHA-256 |
|---|---|
| Original MCM103 USB container | `c71b96972a361dcc41c898386e7e4d2b45cae7641a2c6b9c473b0da5c35ce55b` |
| OSD firmware in both ZIPs, 3,324,800 bytes | `8f5ad4632b9c23272c619d0e5efc69c4b17ce875d636c33cb96dc7067ee54f94` |
| OSD ZIP `v0.2.0-alpha.2` | `16ef77c3a590cd58f5b5c45920fb4bc099ae7e85b7919c6b073d80f5825b826b` |
| Original OSD ZIP `v0.2.0-alpha.1` | `c00826c4dc9fa05947a03c1f8f2a51d8e52d5b2b055d0a1681c735d5adbfb35a` |

To reproduce the first archive, use its [original source](https://github.com/cristibctr/xg32ucwmg-boost-scaling/tree/v0.2.0-alpha.1).
That ZIP still contains the original offline warning and `.candidate` name.

All 15 record checksums pass. Only record 5 changes. Its payload differs in
449 byte positions including the embedded checksum. Its record sum is
`03D7` and the embedded image sum is `D150`. As in the automatic MCM103
build, the file ends at the record boundary. This omits 17,536 trailing
`FF` bytes. The file contains a complete scaler update and no unit backup.

## Offline tests

The [replay](../tools/firmware/replay_osd.py) uses Unicorn 2.1.4.
For the second CPU check, put `qemu-system-sparc` on the path. We used
QEMU 9.1.0. Omit `--qemu` to run the Unicorn checks alone.

```powershell
python tools/firmware/replay_osd.py $stock --candidate $file --qemu
```

| Check | Result |
|---|---|
| Menu rendering | 23 language indices. Original seven rows matched. The new text and switch fit on page one. |
| Input in Unicorn | 14 events including entry, wrap, press, return and 4K skip. |
| Invalid inputs and readback | 857 blocked states, 32 repeated presses and two changes during readback passed. |
| Input in QEMU | Gaming page and ten events on LEON2 with 16 register windows. Original logging and a simulated timer. |
| Mode selection | 884 comparisons in Unicorn and 884 each in QEMU with 8 and 16 windows. |
| Display setup | 141 cases. 40 clears. All 22,194 other writes matched stock. |
| USB checksum | The emulated stock checker accepted the candidate and rejected a one-bit change. |

See the [menu replay output](../data/logs/osd_menu_20261213.txt).
The [hardware test](22-osd-hardware.md) is separate from all replay results.

## USB and startup tests

Use the [emulator prerequisites](18-boost-firmware.md#reproduce-offline).
Set `$emu` to the pinned emu8051 source directory. Use `--osd` on **each**
command below. The default tests the separate automatic build. No monitor
or USB drive is required.

```powershell
python tools/firmware/replay_standby.py $stock $emu --osd --candidate $file
python tools/firmware/replay_mcm103_control.py $stock --osd --candidate $file
python tools/firmware/replay_mcm103_media.py $stock $emu --osd --candidate $file
```

- The [service processor](../data/logs/osd_control_20261213.txt) completed
  1,000 cycles per normal case. Six fresh mode reports left the switch off.
  An initial `02` stayed on in Boost and cleared in 4K. An unknown `06` survived.
- The [USB reader](../data/logs/osd_media_20261213.txt) loaded all 84 contiguous
  placements. The 14 tests with a missing final cluster and zero or `FF` fill
  failed the checksum. The OSD and stock checkers accepted the OSD file.
- For the last comparisons in the USB log, add `--asus105` followed by the path
  to the [ASUS MCM105 ZIP](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/ASUS_XG32UCWMG_MCM105.zip).
  Both checkers rejected the full padded stock MCM103 and accepted stock MCM105
  under simulated conditions. This gives no verified restore or downgrade path.
- The [standby test](../tools/firmware/replay_standby.py) simulated boot inputs,
  USB staging and status replies. The programming ROM is absent from the ASUS
  package. No simulated test can confirm recovery after a failed physical boot.
