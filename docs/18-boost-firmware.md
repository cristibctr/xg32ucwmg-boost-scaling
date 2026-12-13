# 18 — Firmware candidate for 1080p Boost

This report covers the **automatic** builds in v0.1.0-alpha.1. The separate
[MCM103 OSD switch](20-osd-toggle.md) has its own files, checksums and test results.
Use the matching verifier for each build.

**Offline only. No custom firmware was installed.** The live fix uses
[one register](17-boost-copy.md). It survived mode changes. Its state after
power loss is unknown. The candidate would apply the setting during mode
selection with no serial cable. It has never been tested on hardware.

The external USB port supports the normal [ASUS update process](https://www.asus.com/support/faq/1041883/).
We reached the [update screen without a video signal](19-usb-recovery.md)
with the case closed. A USB update file does not contain a full backup of
this unit. The tests below cannot support a 95% success estimate.

## Experimental prerelease

> [!WARNING]
> [v0.1.0-alpha.1](https://github.com/cristibctr/xg32ucwmg-boost-scaling/releases/tag/v0.1.0-alpha.1)
> is for offline analysis only. **Do not flash these images.** No modified
> build has run on a monitor. A failure could prevent the monitor from
> starting. [Recovery after a failed boot](19-usb-recovery.md) is unverified.
> These are for the XG32UCWMG only. The XG32UCWG is a different model.

Each ZIP contains a complete modified scaler update container, a warning
and the SHA-256 of the extracted `.candidate` file. The file extension
keeps it separate from update media. There is no installer or backup of
unit-specific data. The version identifies the original ASUS build.

| Base | Candidate size in bytes | SHA-256 of the extracted candidate |
|---|---:|---|
| MCM103 | 3,324,800 | `6928011f175d6a52ef2bb89405850a0226f67a451ab93da9e3e095f684d370b1` |
| MCM105 | 3,349,376 | `305876af1b9815c04b386127b68936969aa54a590ff248612c3e5cd40a3c5057` |

The separate `SHA256SUMS.txt` asset covers both ZIP files. Verify a download
locally with `Get-FileHash -Algorithm SHA256`. The following example compares
the extracted MCM103 candidate to the original USB file. Set `$stock` to
the path of `USBFlashDriveUpdate/XG32UCWMG.bin` from the matching ASUS ZIP.
Run from the repository root with the extracted candidate in that directory.

```powershell
python -I tools/firmware/boost_firmware.py $stock --verify XG32UCWMG-MCM103-copy.candidate
```

To reproduce both archives, download the original [MCM103](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/ASUS_XG32UCWMG_MCM103.zip)
and [MCM105](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/ASUS_XG32UCWMG_MCM105.zip)
packages from ASUS. From a checkout of `v0.1.0-alpha.1`, use Python 3.12 with
the two ZIP files in the current folder. The [packager](../tools/firmware/package_candidates.py)
checks both [archive hashes](07-firmware-analysis.md), reads only the scaler
files and creates a new local directory. It uses no third-party packages.

```powershell
python -I tools/firmware/package_candidates.py ASUS_XG32UCWMG_MCM103.zip ASUS_XG32UCWMG_MCM105.zip research-output
```

## What changes

The test unit runs MCM103. Two reads of each [sampled area](../data/logs/mcm103_runtime_20261213.csv)
matched each other. Eight byte ranges matched the ASUS package, including
the mode function, its caller and the USB checksum code. The running `CHK`
block differed at offsets 23 through 31. Memory reads cannot reconstruct U8.

The [builder](../tools/firmware/boost_firmware.py) changes two spans of
`drv_Scaler_ModeSel` at offsets `+04..+4B` and `+70..+AB`. Entry addresses
are `0FFFB4` on MCM103 and `103040` on MCM105. The ordinary clock call
retains its address. The patch reuses a size diagnostic and duplicate loads.
It reads the four dimensions from complete input and output descriptors.

| Primary channel | Register `24` before | Action at `CF01F490` |
|---|---|---|
| 1920 × 1080 to 3840 × 1080 | `00` | Write `02` |
| Any other size, including 4K | `02` | Write `00` |
| Same setting or unexpected value | Any | No write |

Secondary channels skip the control. The rule uses sizes at any refresh rate.
It assumes these are the two normal register values. A main-channel call reads
the register even when it makes no change. A different writer could change it
later. The first size message on the debug console is lost. No changes were
made to sharpness, `F0..FB`, timing code, panel protection, USB or boot code.

On MCM103 the only direct call found is `140434`. The display task at
`13F12C` returns immediately if the channel index at `A80354AA` is `FF`.
The path through `13FA00` tests elapsed time and a channel flag before it
copies the descriptors at `1403A8`. This task runs in the main loop, after
initialization. An unplugged input does not guarantee that the task stays idle.

## What passed in software

| Test | Result | Limits |
|---|---|---|
| [Unicorn SPARC](../tools/firmware/verify_boost_firmware.py) | 756 comparisons per release. Only the expected read, conditional write and log change. | Clock and log functions simulated. Tests all byte values, single upper bits, dimensions, eight channels and repeated modes. |
| [QEMU LEON2](../tools/firmware/replay_leon2.py) | 884 comparisons per release, repeated with 16 and 8 register windows. Exactly 82 control changes per run. | Original clock and log functions. Eleven banks, stack and return checked after each call. RAM stands in for peripherals. |
| [MCM103 display path](../tools/firmware/replay_display.py) | 105 [recorded scenarios](../data/logs/mcm103_modes_20261213.csv) and 36 non-Boost controls. Seven enables, 40 restores and 94 unchanged. All 22,194 other writes matched. | Synthetic receiver and timings. Includes 24 output lock cases. No optical result. |
| [USB update shortcut](19-usb-recovery.md) | 32 comparisons per release. The patch preserved the error screen with no drive. | Main program already running. Synthetic receiver and buttons. |
| USB checksum | All eight predicted results matched. | Programmed data and cold boot remain untested. |

Unicorn and QEMU share some emulator technology. Neither test gives a
hardware success rate. The [MCM103 service loop replay](21-mcm103-preflight.md)
now resolves the memory setup call from `10F210` to `9F21C4DC` in record 13.
Both programs completed 1,000 cycles with simulated hardware responses.

## File integrity

Use only the original `USBFlashDriveUpdate/XG32UCWMG.bin` from the matching
[ASUS package](https://www.asus.com/us/supportonly/xg32ucwmg/helpdesk_bios/).
The builder pins the input, output and runtime SHA-256 values, checks every
record and reconstructs the allowed edits independently. It creates no file
unless given a new local `.candidate` path.

| Release | Record count | Original to candidate record 5 sum | Original to candidate CHK | Changed bytes in records |
|---|---:|---|---|---:|
| MCM103 | 15 | `0621 → 0545` | `D2E7 → D22E` | 120 |
| MCM105 | 16 | `CEBD → D08B` | `B734 → B8D2` | 121 |

Each big-endian record sum covers its payload. The little-endian `CHK` at
Leon2M `20017` covers the record chain, including itself and the record sums.
Testing all 511 possible totals for the two CHK bytes gives one solution per
build. The [stock comparison](../tools/firmware/replay_update_sum.py) at
`149EC4` or `14CFF0` returns 2 on a match and 3 for a one-bit error.
It uses the embedded value. The filename calculation appears in diagnostic output.

The MCM103 USB file has 17,536 trailing `FF` bytes. With them the original
file gives `0E67` instead of `D2E7` in this routine. The candidate omits
only that trailer, ends at `32BB80` and gives `D22E`. Appending it again
gives `0DAE` and a rejection. MCM105 has no such trailer. We did not change
the ASUS files or test a vendor update on the device.

## Why a flash remains uncertain

The [8051 replay](../tools/firmware/replay_standby.py) runs the original
programs with synthetic hardware responses. The [USB tests](../tools/firmware/replay_usb.h)
use a representative 16 MiB device ID. No chip ID or current slot was read.

1. The USB host returned the FAT directory length. We tested seven layouts
   at each of seven cluster sizes from 512 bytes through 32 KiB. Every
   contiguous case loaded in full. If the last cluster was alone in its run,
   the loop returned at `467D` without reading it. Fourteen of 49 MCM103
   candidate layouts missed data, including 2,944 bytes at 4 KiB per cluster.
   These layouts were chosen to test edge cases. They give no failure rate.
   The [Windows layout check](../tools/firmware/check_usb_layout.py) uses
   [the file allocation map](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-fsctl_get_retrieval_pointers).
   It rejected NTFS. A [real FAT32 stick](21-mcm103-preflight.md) passed
   the file checks on the PC. No monitor update was started in this test.
2. With the primary region selected, the loader moved the MCM103 main image
   from `246000` to `A46000` in its staging buffer. It shifted 13 table entries
   by `800000`. The boot table sum changed from `18D0` to `1F50` while its
   header kept `18D0`. The same change occurs on the ASUS file. The reverse
   direction retained `18D0`. The separate ISP ROM performs the final operation.
   We cannot check how it handles this table or the erase and write order.
3. For each of 256 fixed simulated replies, the USB status loop at `6191`
   either continued to the marker update (8), reported an error (128) or kept
   polling (120). After a completion reply, it attempted to set the new marker
   and then clear the old one. It reported completion even with a simulated
   error on either or both marker writes. The simulation makes no physical writes.
4. Boot selection and update selection can disagree. The first stage checks
   `7FFF` first. The updater checks `6FFF` first. Each active marker is `AA`.

| Active markers | Boot selection | USB updater's current region |
|---|---:|---:|
| Neither | 0 | 0 |
| First only | 0 | 0 |
| Second only | 1 | 1 |
| Both | 1 | 0 |

Two simulated cold starts selected the same unresponsive main image at each
of two alternate offsets. Even an erased main address did not cause a retry
of the other region. The modeled cold starts never read the keypad inputs.
In [wake tests](19-usb-recovery.md#what-the-standby-controller-can-do) the
standby controller read a single key and started the selected main program.
With the main processor silent, [standby replies](../data/logs/mcm103_standby_20261213.csv)
for GET DD, GET 10 and SET DD were all zero on both regions and eight modeled
ports. All seeded test replies passed. No tested path started the USB loader.
A separate hardware recovery feature could exist.

## Next hardware test

Keep the original chip intact. A repair shop can obtain two independent
reads of the [U8 device](../photos/teardown/09-mainboard-bottom-spi-flash.jpg)
and prove a restore on a matching spare. The [backup checker](../tools/firmware/check_u8_backup.py)
checks the 16 MiB arrays, markers, address table, model and stock code.
It cannot verify physical recovery or the chip settings outside the array.
Keep unit-specific data private. Never use a package or reconstructed flash
layout as a complete backup.

Use a recoverable test board for the first hardware test. Verify a stock boot,
a cold start without a video source, 1080p at 480 Hz, 4K at 240 Hz, the
return to Boost, a power cycle and restoration of the original firmware.
Check both halves with the [column test](../tools/column-test.html).
A successful trial on a spare reduces uncertainty but gives no fleet failure rate.

## Reproduce offline

Use Python 3.12. The SPARC tests use Unicorn 2.1.4 and QEMU 9.1.0
(`qemu-system-sparc`). The 8051 tests require GCC and the pinned
[emu8051 sources](https://github.com/jarikomppa/emu8051/tree/5dc681275151c4a5d7b85ec9ff4ceb1b25abd5a8).
The test harness uses the [QEMU SPARC memory model](https://github.com/qemu/qemu/blob/v9.1.0/target/sparc/mmu_helper.c)
to map the display registers to guest RAM.

Set `$stock` to an original USB file and `$emu` to the emulator source folder.
These commands do not open a monitor, run an updater or create installation media.

```powershell
python -m unittest discover -s tests
python tools/firmware/boost_firmware.py $stock
python tools/firmware/verify_boost_firmware.py $stock
python tools/firmware/replay_leon2.py $stock
python tools/firmware/replay_update_sum.py $stock
python tools/firmware/replay_standby.py $stock $emu
```

Repeat with each supported release. For a saved local candidate, add
`--verify path.candidate` to the builder or `--candidate path.candidate`
to a replay. For MCM103, run `python tools/firmware/replay_display.py $stock`.
This verifies the 105 saved cases from the earlier aspect-window traces. It
also runs 36 cases with Boost off, including native 4K. In the simulated
square pixel-by-pixel mode the firmware selects the 4K panel descriptor
even with the Boost flag set. This test follows selected display stages.
It skips the time between them.
