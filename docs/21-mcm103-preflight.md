# 21 — Automatic MCM103 preflight

**Experimental. Do not flash.** The PC verified the USB file. No update was
started on a monitor in this test. The final programming ROM and recovery
after a failed start remain unverified. These results cannot support a 95%
safety estimate. See the [recovery findings](19-usb-recovery.md).

This test covers the [automatic MCM103 prerelease](https://github.com/cristibctr/xg32ucwmg-boost-scaling/releases/tag/v0.1.0-alpha.1)
on the XG32UCWMG. The [working OSD switch](22-osd-hardware.md) has different
code and a different hash. See the [OSD file checks](install.md#prepare-the-drive-on-the-pc).

## PC readback on 13 December 2026

[ASUS specifies FAT32](https://www.asus.com/us/support/faq/1041883/).
Windows formatted one 123,048,296,448-byte USB stick at full capacity.
Windows warned that some devices have compatibility problems above 32 GB.
The same drive later worked with the OSD image through port 9.

| Check | Result |
| --- | --- |
| Partition | Single MBR entry, type 0C, start sector 32, length 240,328,672 sectors |
| FAT32 | 512 bytes per sector, 64 sectors per cluster, 6,876 reserved sectors, 29,330 sectors per FAT |
| Metadata | Boot sector matched its backup. Both FAT copies matched in full. |
| Root | One regular file, `XG32UCWMG.bin`. No competing model name. |
| Allocation | 102 consecutive clusters, 6 through 107. Both the FAT chain and Windows allocation map agreed. |
| Readback | Unbuffered file and volume reads matched all 3,324,800 bytes of the release. |
| Container | 15 valid records. Record 5 sum `0545`. File and embedded checksums `D22E`. |

SHA-256 of the file on the stick was
`6928011f175d6a52ef2bb89405850a0226f67a451ab93da9e3e095f684d370b1`.

Python 3.12 returned Windows error 87 for `os.fstat` on the open FAT32 file.
The [layout checker](../tools/firmware/check_usb_layout.py) now measures the
length by seeking on the same handle. With `-Build Automatic`, the
[read-only Windows script](../tools/firmware/check_mcm103_media.ps1)
checks the USB volume, root names, hash and allocation map. The direct
sector comparison above was a separate check.

## USB replay

For the stick-specific run, Windows supplied the partition geometry. The
test reconstructed the MBR because direct physical disk access was unavailable.
It used the actual FAT32 boot sector, first FAT sector, first root sector and
file bytes. The emulated host returned the volume label, the Windows system
directory and then the correct file. Both simulated ports returned 2 for
the checksum comparison. This result ends before programming.

The [repeatable replay](../tools/firmware/replay_mcm103_media.py) uses
[synthetic sectors](../tools/firmware/fat32_probe.c). Its 84 contiguous
placements included 42 with the same partition start and length as the stick.
All loaded in full. With the last cluster isolated, the host skipped that
cluster at seven cluster sizes. The checksum rejected all 14 cases where the
missing area held zeroes or `FF`. Other data can have the same additive sum.

**Keep backup files off update media.** The first matching name can win.
A valid image called `XG32UCWMG.bin.old` or `XG32UCWMG.txt` passed both checks.

Both running MCM103 programs accepted the [original ASUS MCM105](https://www.asus.com/us/supportonly/xg32ucwmg/helpdesk_bios/)
file in simulation. Both rejected the padded ASUS MCM103 file with the
directory length supplied (`0E67` versus `D2E7`). MCM105 is a later release.
This test needs a working updater. Neither package is a complete U8 backup.
See [media results](../data/logs/mcm103_media_preflight_20261213.txt).

## Startup and mode changes

The [QEMU replay](../tools/firmware/replay_mcm103_control.py) starts at the
service CPU reset entry with the images in memory. Record 13 at `9F21C000`
and record 12 at `9F1FC000` resolve the memory setup call at `9F21C4DC`.
Clocks, standby messages, memory responses and receiver data are simulated.

- Without a memory acknowledgment both builds reached the same timeout.
- With simulated responses both completed 1,000 service cycles. With no
  input, CPU state, translation logs and sampled memory matched.
- Six fresh reports selected Boost, 4K, Boost, ordinary 1080p, Boost and
  4K. The automatic register sequence was `02 00 02 00 02 00` with and
  without the call logger. The unexpected initial value `06` was preserved.
- With the previous receiver state retained, both builds skipped later
  mode calls. A real reconnect and the optical result remain untested.

See [control results](../data/logs/mcm103_control_preflight_20261213.txt).

## Repeat offline

Use the [existing prerequisites](18-boost-firmware.md#reproduce-offline).
Set `$stock` to the original ASUS MCM103 USB file, `$emu` to the emu8051
source directory and `$asus105` to the original ASUS MCM105 ZIP.
The scripts can also take `--candidate` with the extracted automatic file.
Both rebuild the automatic candidate by default. No USB stick is needed.

```powershell
python tools/firmware/replay_mcm103_control.py $stock
python tools/firmware/replay_mcm103_media.py $stock $emu --asus105 $asus105
```
