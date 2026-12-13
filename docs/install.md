# Install and check the Integer Scaling switch

**ASUS ROG Strix OLED XG32UCWMG · MCM103 · DisplayPort · 1080p at 480 Hz**

> [!WARNING]
> **Use at your own risk.** This is unofficial, experimental firmware.
> [One XG32UCWMG running MCM103 worked](22-osd-hardware.md).
> A failed update can leave the display unusable. There is no verified rollback or
> [emergency recovery](19-usb-recovery.md). If you need a guaranteed way back,
> keep the original firmware.

Already see **Gaming → Integer Scaling**? [Use the switch](#check-the-switch).
The firmware in the two OSD releases is identical.

## Check the monitor

1. Open **System Setup → Information** and check the model and firmware version.
   We tested **XG32UCWMG** with **MCM103**. Installing this image from MCM105
   would be a [downgrade](20-osd-toggle.md#compatibility) to modified MCM103.
   Compatibility with the [XG32UCWG](09-other-monitors.md) and other models is unknown.
2. Record your settings. **All Reset** clears custom settings.
3. Keep the display on a stable power source with an active picture. The tested
   setup used DisplayPort with the USB-B cable connected. Use a reliable USB
   drive that fits securely. Do not proceed if power or the connection is unstable.

## Prepare the drive on the PC

1. Open [v0.2.0-alpha.2 · Experimental OSD switch](https://github.com/cristibctr/xg32ucwmg-boost-scaling/releases/tag/v0.2.0-alpha.2).
   Under **Assets**, download **`XG32UCWMG-MCM103-integer-osd-v0.2.0-alpha.2-EXPERIMENTAL.zip`**.
   The GitHub source archives contain code. Avoid the separate automatic builds.
2. Check the ZIP hash below. Extract the ZIP **on the PC**. Read `READ-ME-FIRST.txt`.
3. Use an empty FAT32 drive. The test used one MBR partition with 32 KiB clusters.
   Back up any files before formatting. Formatting erases the drive.
4. Copy **only `XG32UCWMG.bin`** to the root of the drive. Keep the exact name and
   case. Turn on file extensions. Leave the ZIP, checksums and backups on the PC.
   In [simulation](../data/logs/osd_media_20261213.txt), the updater could select
   a file named `XG32UCWMG.bin.old` first.
5. Check the file **on the drive**. It must be **3,324,800 bytes** and match
   the BIN hash. A match checks the bytes. It cannot verify safe installation.

| File | SHA-256 |
|---|---|
| OSD ZIP | `16ef77c3a590cd58f5b5c45920fb4bc099ae7e85b7919c6b073d80f5825b826b` |
| `XG32UCWMG.bin` | `8f5ad4632b9c23272c619d0e5efc69c4b17ce875d636c33cb96dc7067ee54f94` |

In Windows PowerShell, open the download folder. Replace `F:` with the drive letter.
Compare each result with the table. Stop on any difference.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\XG32UCWMG-MCM103-integer-osd-v0.2.0-alpha.2-EXPERIMENTAL.zip'
Get-FileHash -Algorithm SHA256 -LiteralPath 'F:\XG32UCWMG.bin'
```

<details>
<summary>Optional Windows check for a fragmented file or a second matching name</summary>

The simulated USB reader skipped data in some fragmented files. The
[read-only checker](../tools/firmware/check_mcm103_media.ps1) checks the
drive, root names, firmware hash and file allocation. Run it from a local
copy of this repository with Python 3.12 and the Windows `py` launcher.
Use your drive letter without a colon.

```powershell
.\tools\firmware\check_mcm103_media.ps1 -Letter F -Build OSD
```

Look for **PASS. MCM103 OSD**. If the check reports **STOP**, resolve the
problem before you proceed. This tool cannot check the monitor or test recovery.

</details>

## Run the USB update

The procedure below follows the **USB Type A** guide in the
[ASUS MCM103 download](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/ASUS_XG32UCWMG_MCM103.zip).
ASUS describes its own firmware. The project image is unofficial. The
[hardware report](22-osd-hardware.md) lists the steps the owner confirmed.

1. Safely eject the drive from the PC. Insert it fully in **port 9** on the
   monitor. This is the **horizontal USB-A socket beside the headphone jack**.
   Keep the other USB-A ports empty.
2. Select **System Setup → All Reset → Yes**. Wait for the picture to return.
   Close the menu.
3. Tilt the joystick **down** without pressing it inward. Hold it down together
   with the adjacent **Close / Exit (×)** button for **six seconds**. Release
   both. This [shortcut](https://rog-forum.asus.com/t5/gaming-monitors/looking-for-xg32ucwmg-mcm101-factory-hardware-reset-firmware/m-p/1158865)
   starts the update.
4. **Leave the power, drive, buttons and cables alone while the update runs.**
   Wait for **Firmware update completed** and the instruction to cycle AC.
   ASUS estimates five to six minutes. Elapsed time is never permission to
   interrupt an update.
5. **Only after the completion prompt**, switch off AC to the monitor. Remove
   the drive while power is off. Restore AC and turn the monitor on.
6. Select **System Setup → All Reset → Yes** again. Check **System Setup →
   Information**. The project keeps the MCM103 version label. Check the new
   menu row to identify the modification.

## Check the switch

1. Enable **Frame Rate Boost**. Set **1920 × 1080 at 480 Hz**. Check the
   active signal in the monitor menu. A game rendering at 1080p inside a 4K
   signal does not select this mode.
2. Open **Gaming → Integer Scaling** below **ASUS DisplayWidget Center**.
   The label stays in English. Press the joystick to switch **On** or **Off**.
3. Compare fine text or one-pixel vertical lines. **On** selects horizontal
   pixel copying. **Off** restores the original scaling. It leaves the switch
   installed. Check the setting again after a mode change or restart.

For a closer look, download [pixel-check.html](../tools/pixel-check.html)
using GitHub’s **Download raw file** button. Open the saved file in a browser.
Use the [photo procedure](17-boost-copy.md#check-after-reassembly). A screenshot
cannot show the monitor's scaling.

## If something looks wrong

| Symptom | Action |
|---|---|
| The warning is still on screen | Keep power and the USB drive connected. No safe power-off timeout is known. See [ASUS guidance](19-usb-recovery.md#what-asus-documents). |
| The warning disappeared without a final message | Treat the result as unknown. Do not use the timer, a drive disconnect or a black screen as a completion signal. Do not start a second update. |
| **Update fail. Please check USB setting.** | Wait for the final error. Dismiss it when prompted. Check the drive, port, name and hash before any further attempt. The message has several causes. |
| Windows cannot see a fully inserted drive before starting | Stop. Check the upstream cable, KVM selection and port with a known working USB device. Never flash with a loose plug. [Port 9 observations](22-osd-hardware.md#earlier-stock-mcm103-attempts). |
| The row is gray | Check Frame Rate Boost and the active signal. A disabled switch is expected in native 4K. |
| The row is missing | Check the model, Gaming menu and file hash. The version label alone cannot confirm the installation. |
| The monitor cannot start | The usual update shortcut needs a working main program. [No independent recovery method is verified](19-usb-recovery.md). |

[Back to the project](../README.md) · [Test record](22-osd-hardware.md) · [Rebuild the file](20-osd-toggle.md#reproduce-the-build)
