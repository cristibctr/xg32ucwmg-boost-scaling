# 22 · First working OSD installation

**14 December 2026, local time.** One ASUS ROG Strix OLED XG32UCWMG
on MCM103 accepted the experimental USB update. The owner unplugged the
monitor at the end and reconnected power. After that restart the owner
reported working integer scaling and a working **Gaming → Integer Scaling**
switch. The monitor was assembled. UART was disconnected.

[Use the switch](../README.md#use-the-switch) · [Installation guide](install.md) · [Technical details](20-osd-toggle.md)

## What ran

| Item | Observation |
|---|---|
| Before the update | The monitor menu showed XG32UCWMG and MCM103. Windows reported 3840 × 2160 at 240 Hz. |
| File | OSD `v0.2.0-alpha.1`, renamed to `XG32UCWMG.bin`. The [v0.2.0-alpha.2 ZIP](https://github.com/cristibctr/xg32ucwmg-boost-scaling/releases/tag/v0.2.0-alpha.2) contains identical firmware. |
| USB drive | SanDisk, one MBR partition, FAT32, 512-byte sectors and 32 KiB clusters. One file in the root. |
| Connection | DisplayPort video, USB-B upstream, KVM set to USB-B. Drive fully inserted in horizontal USB-A port 9 beside the headphone jack. |
| Update | The owner held joystick Down and Exit together for six seconds and disconnected and restored AC at the end. |
| After the update | The owner confirmed the new control and the result on screen. Windows reported `AUSAA07` at 1920 × 1080 and 480 Hz. |

The exact final message and the use of **All Reset** were not recorded.
The [ASUS procedure](install.md#run-the-usb-update) includes reset steps.
We have no result for OneKey, another update method or a different model.

## File checks

The original ASUS MCM103 package and the OSD prerelease passed their hash
checks. A fresh build matched the published OSD image byte for byte.
The file and raw volume reads agreed on the PC and through port 9.
The boot sector matched its backup. Both FAT copies matched.
The file occupied 102 consecutive clusters, 6 through 107.

| OSD image | Value |
|---|---|
| Size | 3,324,800 bytes |
| SHA-256 | `8f5ad4632b9c23272c619d0e5efc69c4b17ce875d636c33cb96dc7067ee54f94` |
| Record checks | All 15 passed. Record 5 sum `03D7`. File and embedded sums `D150`. |

The [USB replay](../data/logs/osd_usb_20261213.txt) used the drive's boot
sector, first FAT sector, first root sector, file data and a reconstructed
MBR. The simulated 8051 USB host read all the data. Both the original and
OSD MCM103 checks returned 2 on both simulated port indices. These checks
end before programming. The PC did not read the monitor's internal flash.

## What Windows saw

The [device log](../data/logs/osd_devices_20261213.csv) records changes in
device presence. The timestamps below are **13 December 2026 UTC**.
The local date had passed midnight. The device scan did not measure flash
progress. **Do not use these times to decide when to remove power.**

| UTC | Event |
|---|---|
| 22:00:35 | Windows detected the drive through the monitor. |
| 22:02:57 | Windows lost access to the drive as the update started. The hubs stayed visible. |
| 22:06:19 | The display and hubs disappeared from Windows. |
| 22:06:20 | The display returned with its `AUSAA06` identity. |
| 22:06:32 | The USB hubs returned. |
| 22:06:45 | The hub control interface returned. |
| 22:06:58–59 | `AUSAA06` disappeared and the Boost identity `AUSAA07` appeared. |

We sampled Windows device IDs about every 0.7 seconds and kept state changes.
One means present. Zero means absent. The generic disk field checks `USBSTOR`.
That check can miss a drive that uses USB Attached SCSI. The SanDisk field
checks the USB device directly. A separate Windows display query confirmed
the final resolution and refresh rate. Windows cannot see the OSD pixels.

## Earlier stock MCM103 attempts

Before the OSD test, we tried the original ASUS MCM103 file on the same unit.

1. The first attempt showed **Update fail. Please check USB setting.**
   Windows could not detect the fully seated drive or a working mouse receiver
   in port 9. A vertical port detected the receiver. After the failed attempt
   had ended, an AC restart restored port 9. KVM stayed on USB-B.
2. We read and verified the entire ASUS file through port 9. On the second
   attempt the warning remained for at least 30 minutes. It disappeared while
   the owner was away. No final message was seen. The menu still showed MCM103.

**The stock result is unknown.** Reinstalling the same version cannot be
confirmed from its version label. The first error can indicate a missing
drive, file rejection or another update error. The Windows hub path and
the monitor's USB host are separate.

With the complete file length supplied, the [simulated file check](21-mcm103-preflight.md#usb-replay)
rejected the padded stock MCM103 file. That result cannot tell us what
happened on the monitor. We have no verified return to stock.

## What this proves

- The distinct OSD row and the owner's report identify the working modification
  after a real AC restart. The automatic builds have no such row.
- The [nine patterns and column scan](17-boost-copy.md) came from an earlier
  temporary register change on stock firmware. We did not repeat the UART
  measurements or take new close-ups with the installed firmware.
- The patch saves no preference. The test did not check whether **On** survives
  a later restart. It did not test a failed boot, bank fallback, rollback, other
  firmware versions or long-term reliability. One result gives no useful failure rate.
