# 19 — Can USB recover a monitor that fails to start?

**The normal update screen works without video on the XG32UCWMG with MCM103.**
Both USB paths that we found need the main program. We found no verified way
to restore a monitor if that program cannot start.

The [OSD installation](22-osd-hardware.md) succeeded with an active DisplayPort
signal and a functioning main program. That test did not simulate a failed boot.
Use the [installation guide](install.md) for the ordinary update procedure.
Keep the [automatic builds](18-boost-firmware.md) off installation media.

## What worked on 13 December 2026

This earlier test used one assembled monitor without UART. The USB-A ports were empty.
The USB cable to the PC and the mains supply stayed connected. We did not
do a factory reset, load a file, force a boot failure or flash firmware.

| State | Action | Result on the monitor |
|---|---|---|
| Desktop visible, menu closed | Hold joystick Down and Close (×) together for six seconds. | Update screen, then a USB error after about a minute. Close returned to the desktop. |
| DisplayPort disconnected at the PC, screen dark | Hold Down and × together for about ten seconds. | Only the logo below the screen lit up. |
| Still disconnected | Press the joystick in once and release it. As the screen wakes, tilt the joystick down and hold × at the same time for six seconds. | Update screen, then the USB error. |
| Power button check | A short press gave no visible change. A press of about one second showed the logo on the screen. | DisplayPort no signal. The initial power state was unclear. We skipped the mains test. |
| DisplayPort reconnected | Use the same PC port. | The desktop returned. Windows reported 1920 × 1080 at 480 Hz. |

The expected error was **Update fail. Please check USB setting.** The first
screen appears before the program checks for a drive. No file was loaded.
We did not test a downgrade, an update without video or a cold start with a
damaged program. No further button tests are necessary on this unit.

The [Windows observations](../data/logs/mcm103_recovery_20261213.csv) show
the display disappearing while the USB hub stayed visible. The hub later
disappeared and returned after the display. The two sessions had 425 and
1,431 device scans. The CSV keeps the first record, changes to the selected
counts and the last logged record. Times are relative to each session.
The counts cover display `AUSAA07`, USB devices `0BDA:5411`, `0BDA:0411`,
`0BDA:1100` and `0B05:1CAA`, Novatek name matches and USBSTOR entries.
No matching updater or disk appeared in the samples. A PC can miss a brief
connection. It cannot see storage under the monitor's own USB host.

## Why the first screen appears

The [main program replay](../tools/firmware/replay_recovery.py) uses the
original MCM103 and MCM105 programs. It also builds the two candidates in
memory for comparison. Addresses below refer to MCM103.
The replay supplies button voltages as byte values, elapsed time, USB status
and file results. It replaces logging, display output, hardware access and
unrelated tasks. It stops before the programming routine runs.

- The main key scanner combines the two simulated inputs into mask `60`
  (hex). Holding both for 5,000 ticks did not start an update. At 5,001
  ticks the program sent event `4F`. Each button alone failed to trigger it.
- At `24024` the action calls `29BB4` to show screen `3B`. Only then does
  it set up USB. With both ports idle, the two calls through `125A54` each
  waited 25,000 simulated ticks. Screen `3A` and `UpdateFail` followed.
- With a simulated ready port, only file result 2 of the five values tested
  reached the entry at `14A514`. The file check itself was simulated.
  Each release passed 66 shortcut cases.
- The service loop at `A00295C8` runs the receiver and display task before
  it calls the application at `A00295D0`. We tested 16 receiver status values
  and two timing classifications with the channel near mode selection.
  The simulated timings came from the first [480 Hz case](../data/logs/mcm103_modes_20261213.csv).
  With both values at 5, the code called `0FFFB4` before the button check.
  The candidate added one write of `02` at `CF01F490`. All 76 other
  register writes matched. The other 31 cases skipped mode selection.
  Both versions reached the no-drive error in each comparison.

The simulation starts with the main program running. These inputs cannot
identify the real receiver state with the cable out. A hang during mode
selection could still block the shortcut.

## What the standby controller can do

The SPARC program at `137D58` prepares four command 8 packets. The
[8051 replay](../tools/firmware/replay_keys.h) runs the receiver at `3F5E`
and the scanner at bank 1, `5074`. The test uses both 36-byte key tables
with the remaining 24 bytes set to zero. The known direct caller selects
the first table. Other wake sources are inactive.

For each table and each release, we tested all 65,536 pairs of analog
readings with the digital inputs released. The scanner reported channel 6
in 63,744 cases, channel 5 in 1,743 and no key in 49. It reported at most
one key. A combined press can wake the monitor. The main program can then
read the buttons again.

In 32 wake cases per release, the tests varied the power state, selected
region, buttons and reply from the main processor. With a key held, the
controller started the selected main program. With no reply, it reached
the reset wait at `73FE`. Eight more simulated cold starts per release
used both inputs held. No tested start requested a USB update. These tests
do not model what the physical reset circuit does after the wait.

## The second USB path

The message `Update Fw through USB` at the branch starting at `26638` is
easy to misread. The [earlier test](archive/XG32UCWMG-rollback-verification.md)
supplied a notification. We traced a source of that notification in the
USB device program inside the main image at `1F5D78`. This is separate
from the USB flash drive host.

The [device test](../tools/firmware/replay_usb.h) exercised the transfer
finish flag and status publisher on each port. In 16 cases per release it
confirmed that the finish flag can produce status `D0`. The main program
test tried all 256 status bytes on each port with the other port idle.
Only `D0` reached the programming call after a simulated acknowledgement.
The test did not run a PC updater or transfer a file. This branch also needs
a working main program.

## What ASUS documents

**We found no public ASUS emergency restore procedure for this model.**
We checked the XG32UCWMG support material on 13 December 2026. A service
procedure outside the public documents could exist.

| Condition | ASUS guidance | Limit |
|---|---|---|
| An update failed or power was lost during an update | The [firmware FAQ, question 2](https://www.asus.com/us/support/faq/1041883/) suggests another attempt using the normal method, then support. | There is no separate startup sequence in this guidance. |
| OneKey reported failure or could not detect the monitor | The OneKey guide on page 3 says to close the tool, disconnect and restore AC power to the monitor, then reopen the tool. | This is a retry after failure. Never interrupt an update in progress. |
| The normal USB flash drive method is available | The model guide specifies a working HDMI or DisplayPort source, the menu, USB-A port 9 and the [Down and Close shortcut](https://rog-forum.asus.com/t5/gaming-monitors/looking-for-xg32ucwmg-mcm101-factory-hardware-reset-firmware/m-p/1158865). | Our no-video test only reached the screen with empty ports. |
| No picture and no power light | The [no-display guide](https://rog.asus.com/support/faq/1012723/) lists power, cable and source checks, then service if the fault remains. | This symptom alone cannot identify a firmware fault. |
| No picture with the power LED flashing continuously twice per second, after checking the PC and cables | The [XG32UCWMG manual, section 3.6, printed page 3-18](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/XG32UCWMG_English.pdf#page=44) calls this **System Safe Mode**. ASUS specifies service inspection and log analysis. | This is a protection state. ASUS gives no user restore steps for it. We did not observe this pattern. |

We compared both guides in the [MCM103 archive](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/ASUS_XG32UCWMG_MCM103.zip)
and the [MCM105 package](https://www.asus.com/us/supportonly/xg32ucwmg/helpdesk_bios/).
The corresponding PDFs are byte identical. The MCM105 notes mention a fix
for the startup logo in Boost. A missing logo alone cannot prove that the
main program failed. The [manual listing](https://www.asus.com/us/supportonly/xg32ucwmg/helpdesk_manual/)
dates the English guide to 15 October 2026. Section 2.6 also explains why
the power light can be dark in power saving mode.

## What would change the decision?

A question for [ASUS technical support](https://www.asus.com/support/Product/ContactUs/Services/questionform/?lang=en-us) follows.

> Does the XG32UCWMG have a recovery method that runs before the main scaler
> firmware starts? Assume there is no picture, the on-screen menu does not
> open and OneKey cannot detect the monitor. Can the owner restore the
> original firmware or select the previous bank without opening the case?
> If so, please provide the model-specific procedure and the indicator
> that confirms recovery mode. If service is required, please confirm.

A documented independent method and a verified restore on a matching spare
would address recovery. They would not establish a numerical flash success
rate. The [remaining risks](18-boost-firmware.md#why-a-flash-remains-uncertain)
include the final flash operation and bank selection.

## Repeat the software tests

Use the [offline prerequisites](18-boost-firmware.md#reproduce-offline).
Run both commands for each original ASUS USB file. Do not connect any test
hardware. The tests use local files and emulator memory only.

```powershell
python tools/firmware/replay_recovery.py $stock
python tools/firmware/replay_standby.py $stock $emu
```
