# 20 — Integer Scaling in the MCM103 on-screen menu

> [!WARNING]
> **Offline experiment. Do not flash this file.** The [OSD prerelease](https://github.com/cristibctr/xg32ucwmg-boost-scaling/releases/tag/v0.2.0-alpha.1)
> is for the ASUS XG32UCWMG with MCM103 only. A boot failure may require
> board repair. [Recovery before the main program starts](19-usb-recovery.md)
> is unverified. The XG32UCWG is a different monitor.

## What the switch does

In emulation, **Gaming → Integer Scaling** is the eighth row, below ASUS
DisplayWidget Center. The original seven controls stay in order. With Frame
Rate Boost active and the correct geometry, pressing the joystick or moving it
right toggles the switch. Closing the menu leaves the current value in place.
The new label stays in English for all 23 language settings.

| Event | OSD build behavior |
|---|---|
| Enter 1080p Boost | Read the live value. A factory value of zero stays Off. |
| Select On | Change block 9 register `0x24` from `0` to `2` for horizontal pixel copying. |
| Select Off | Change `2` back to `0` for factory processing. |
| Change the main image dimensions away from the target | Clear an exact `2`. Leave other values alone. |
| Use native 4K | Show a gray switch. Navigation skips the row. |
| Remove power | The patch saves no preference. The register state after power loss is unverified. |

The [automatic builds](18-boost-firmware.md) select copying during mode setup.
The OSD build starts from the original ASUS MCM103 file and requires a manual
selection to enable copying. The two MCM103 files have the same size. Use
their hashes to distinguish them. Keep both off update media.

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

The [physical measurement](17-boost-copy.md) used a temporary UART change on
stock MCM103. It supports horizontal copying. Row pairing in the panel remains
an inference. The new firmware adds menu and input code beyond the automatic
patch. That increases the number of possible failure points. The tests cannot
quantify the risk of a failed flash or boot.

## Reproduce the build

Use Python 3.12 from the repository root at tag `v0.2.0-alpha.1`.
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

To check a download, extract the prerelease ZIP locally and run the
`--verify` command with the extracted file. Skip `--output` for that check.
The package includes a warning and an inner checksum for the candidate.
The separate `SHA256SUMS.txt` on GitHub covers the ZIP.

| File | SHA-256 |
|---|---|
| Original MCM103 USB container | `c71b96972a361dcc41c898386e7e4d2b45cae7641a2c6b9c473b0da5c35ce55b` |
| OSD candidate, 3,324,800 bytes | `8f5ad4632b9c23272c619d0e5efc69c4b17ce875d636c33cb96dc7067ee54f94` |
| Experimental OSD ZIP | `c00826c4dc9fa05947a03c1f8f2a51d8e52d5b2b055d0a1681c735d5adbfb35a` |

All 15 record checksums pass. Only record 5 changes. Its checksum is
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

These tests use simulated peripherals. They do not test physical drawing,
programming, cold boot or recovery. Tests of USB media for the automatic
build do not validate this file.
