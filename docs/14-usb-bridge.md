# Can the USB hub read block 9?

This study concerns direct register access. The [working USB installation](22-osd-hardware.md)
uses the monitor's firmware loader to add a menu control.

**No verified route to F0 or F2 through FB was found.** The ASUS updater uses the
USB hub to reach the USB-C power delivery (PD) controller. The scaler also starts requests to that
controller. To read a scaler register over this link, the scaler would have to accept
a request or another chip would have to forward it. Neither function appears in the
paths checked here.

## Two paths to the power controller

Both [ASUS releases](https://rog.asus.com/us/monitors/27-to-31-5-inches/rog-strix-oled-xg32ucwmg/helpdesk_bios/)
use USB HID interface `0BDA:1100` for the RTS5411S hub and the RTS5450M PD updater.
The PD configuration selects destination byte `AC`. The hub firmware trace follows
this field into its I²C controller. Realtek describes the [hub's I²C output](https://www.realtek.com/Product/Index?id=4144)
and the [RTS5450 family control interfaces](https://www.realtek.com/Product/Index?cate_id=801&id=4128&menu_id=1158).
Chip capabilities alone cannot establish the board wiring.

The Novatek firmware identifies a function as `RTS5450_Set_LaneCnt`. Its write and
read paths generate the clock and send `AC` and `AD`, respectively. These are the two
direction bytes for the same 7-bit target, `0x56`. A read here means **the scaler asks
the power controller for data**.

| Stock image | Lane function | Calls to four transfer functions | Slot 3 writes | Slot 3 reads |
|---|---:|---:|---:|---:|
| MCM103 | 0C87F4 | 222 | 27 | 36 |
| MCM105 | 0CAC88 | 227 | 27 | 36 |

These are direct call sites, not counts of live transfers. All slot 3 calls use
destination `AC`. No other slot uses that destination in these calls.
The [top](../photos/teardown/06-mainboard-top-usb-audio-io.jpg) and
[bottom](../photos/teardown/07-mainboard-bottom-full.jpg) photos do not show enough
of the tracks to tell whether both chips use one bus or a switch separates them.

## The factory “IIC Slave” option

The menu path supplies input IDs 5 and 6 and address bytes `6E` or `7C` to an
input address function. That function changes a byte in the display data channel
(DDC) address array. The firmware uses a separate table of seven pin pairs for DDC.
None matches the PD pair.

| Firmware data | MCM103 | MCM105 |
|---|---:|---:|
| Input address function | 14B03C | 14E168 |
| DDC address array in RAM | A8032870 | A80329E0 |
| DDC pin table in the main program | 1F2388 | 1F81C8 |
| Slot 3 clock and data, port/mask | 04/04 and 04/08 | 04/04 and 04/08 |

These are internal GPIO identifiers. The comparison can detect a match. Transfer
slot 0 and DDC entry 2 both use `01/10` and `01/20`. The option supplies no evidence
for a USB link to the scaler registers.

On DisplayPort, DDC/CI feature `F0` refers to a settings flag. Its Get VCP handlers
at `0B9744` and `0BB89C` test bit 31 of the word at settings offset `74` in MCM103
and MCM105 respectively. This is separate from register `F0` in block 9.
See the [earlier USB and VividPixel review](12-f0-and-access.md).

## Reproduce offline

Use Python 3, Unicorn 2.1.4 and each original ASUS USB-stick image. The optional
updater directory contains the unpacked Hub and PD folders. The tool reads only
their text settings. It never runs the updater or opens a device.

```powershell
python tools/firmware/trace_pd.py MCM103/USBFlashDriveUpdate/XG32UCWMG.bin --updater MCM103/unpacked
python tools/firmware/trace_pd.py MCM105/USBFlashDriveUpdate/XG32UCWMG.bin --updater MCM105/unpacked
python -m unittest discover -s tests -v
```

[The replay](../tools/firmware/trace_pd.py) checks the stock file hash. It maps flash
chunks `206000` and `222000` at `A0028000` and `A8024000` in the emulator. The latter
mapping aligns the seven default DDC addresses and four transfer records in both
builds. It starts at lane function offsets `+480` and `+C8` with the ready condition
set. It substitutes GPIO and timing services, assumes high input levels and checks
all eight clock pulses and data bits. It stops before the acknowledgement.
It does not simulate a reply or establish which wires connect to the hub.
An undocumented service mode or a different interface remains possible.
