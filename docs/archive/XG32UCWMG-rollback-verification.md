# XG32UCWMG firmware rollback verification

The official MCM103 image is available. Recovery after a failure of the main scaler application remains unverified. No flash writes, recovery commands or intentional boot failures were used.

## ASUS update procedures

The model-specific USB Type-A procedure in the official package starts with a working input and an on-screen reset. It then uses the monitor controls to start the update. The OneKey procedure covers retrying the updater after a power cycle. Neither procedure describes recovery with the scaler application unavailable. The general ASUS update FAQ specifies retrying the update or contacting service after a failure. [Model firmware package](https://rog.asus.com/us/monitors/27-to-31-5-inches/rog-strix-oled-xg32ucwmg/helpdesk_bios/) · [ASUS update FAQ](https://www.asus.com/us/support/faq/1041883/)

## Checks on the release images

The official MCM103 archive has SHA-256 `FA88FD685579AF8DF3A3D27FF137CDD21B03FCB97F3399F62756A61F9C74D60E`. The MCM105 archive matches ASUS's published SHA-256. The packaged partition table in both releases lists one main scaler runtime starting at flash address `0x246000`. The two adjacent main-runtime chunks in MCM105 make up the single runtime described by that table. The image files could omit factory or hardware-resident data.

The first 32 KiB of boot code match between the two releases. The original boot code checks a partition table and logs its failure if the table check does not pass. In that case the traced branch remains at the early boot stage. On the success branch it proceeds with restarting the standby-controller code. The traced check does not establish a second selectable copy of the main scaler application or a USB recovery path for it. [MCM103 partition ranges](MCM103-segments.json) · [MCM105 partition ranges](MCM105-segments.json) · [Runtime section reconstruction](trace-status.md)

## Where the USB update starts

The MCM103 string `USBFWUpdatePWRON` looks like a cold-boot clue. Its caller is inside the main scaler program's standard firmware-update action. That action calls the on-screen-update routine before reaching the power-on step. Original instructions executed offline from the action's entry at `0x24024` and reached the menu call at `0x29BB4`. This trace model stops at the call. It does not initialize the emulated display.

The main scaler task also has a branch labeled `Update Fw through USB`. In two original-code runs starting at `0x26638`, the task took the USB-update branch only when the emulator supplied the expected standby-controller notification. The control run with no notification skipped it. This proves that the documented software path can recognize the notification in the running main program. It does not establish whether the standby controller has a separate recovery path when the main program fails.

The packaged MCM103 standby controller has a main-processor crash handler. The traced handler logs the failure, goes through the processor shutdown calls, and waits in its reset path. It does not select a second main image in that sequence. These are boot and update code checks on the stock image. The monitor was untouched.

## What would establish recovery

The necessary evidence is a recovery path specific to this model that can start before the main scaler application, and evidence that it can restore a compatible stock image from that state. Successful installation of an older version while the monitor boots would establish a downgrade only. A black picture with the normal USB or menu functions still active would also leave the failure case untested.

### What does ASUS publish for service?

ASUS directs monitor owners to **Service Guide and Maintenance** for model-specific repair documents. The XG32UCWMG page data reported zero service documents in Romania, the United States and the United Kingdom on 3 December 2026. The same check returned one PDF each for XG32UQ and XG32WCMS. The related XG32UCWG and PG32UCDP returned zero in the United States. This checks public listings only. It leaves service-center tools and unpublished instructions open. [ASUS repair instructions](https://www.asus.com/support/faq/1051611/) · [XG32UCWMG manual listing](https://www.asus.com/us/supportonly/xg32ucwmg/helpdesk_manual/) · [XG32WCMS comparison](https://www.asus.com/us/supportonly/xg32wcms/helpdesk_service_guide/) · [Recorded listing checks](service-guide-listings-2026-12-03.json)

The Philips 190EW9 service manual documents Novatek EasyUSB Writer with a dedicated jig and VGA on that model. It supplies no evidence that the program supports the XG32UCWMG or that any of its USB, HDMI, or DisplayPort connections can reach an equivalent loader before the main scaler starts. [Philips service manual, p. 15](https://manuals.plus/m/814907ab42ab48d6b79c1a6c510bc5cf8fb5bd3eafe2d43e3e3e711b2e1aa227.pdf#page=15)

## Alternate boot table check, 3 December 2026

The stock boot code can choose between two partition table locations. In MCM103 and MCM105, the entire alternate table area in the distributed boot segment contains zeros. A separate container record supplies the primary table. No other record covers the alternate area. The packages therefore provide one populated boot table. The images do not show whether a particular monitor has other factory or previously saved data.

The standby program also contains a routine that starts the USB coprocessor during startup. This establishes that the USB hardware has a startup path outside the main application. It does not show that the official updater can reach it and restore the main image after the application has failed. No failure was induced on the monitor.

## What the USB-stick updater selects

3 December 2026. **The stock USB-stick update path selects the mode Novatek calls DUALFW. The old selection marker is cleared during the update. Automatic return to working firmware after the new main application crashes remains unverified.** This qualifies the earlier finding about one main image in the ZIP. A release supplies one replacement image. The updater can still select between regions on the monitor. [ASUS firmware source](https://www.asus.com/us/supportonly/xg32ucwmg/helpdesk_bios/)

| Offline check | Result in MCM103 and MCM105 |
| --- | --- |
| Which update mode does ASUS request? | The main firmware calls a shared update service. Running its selection instructions with either USB port index gives the same choice. The receiving USB firmware branches to code labeled DUALFW. It has separate code for ordinary updates and for two flash chips. This test covers the monitor's USB-stick path. |
| How is the next region selected? | Original 8051 code was run with all four combinations of two synthetic marker readings. With only region 0 marked, it chose region 1 next. With only region 1 marked, it chose region 0 next. With both or neither marked, it treated region 0 as current. |
| When does selection change? | The USB controller requests two writes before the next application boot. It marks the new region, then clears the old marker. The first test captured the arguments in RAM. The later test below ran the writer and supplied bus acknowledgments. |
| What does another boot do? | With the same simulated selection flag, the first-stage selector chose the same table twice. In a separate test, the alternate table's 192 descriptor bytes were zero and the primary table was valid. With the alternate selected, the stock check took its normal continuation after a single selection. Its success path alone does not certify that the main program can start. |
| What happens after a reported crash? | The stock standby crash branch ran through its processor shutdown code, including its bank-switched helper, and reached the final reset wait. The test used simulated hardware registers and skipped UART logging. It does not model a physical reset circuit, undocumented ROM behavior or a user-accessible recovery control. |

The standby and standalone USB-controller images match byte for byte across the two releases. The USB-controller image has SHA-256 `e19bb33363c1e45edabdac5927657e2668887a9fc5bd61f5e81dd4e7bf579af3`. Both versions passed the offline checks. The SPARC code and 8051 instructions came from the stock packages. The CPU core is pinned to [emu8051 revision 5dc6812](https://github.com/jarikomppa/emu8051/tree/5dc681275151c4a5d7b85ec9ff4ceb1b25abd5a8). Reproduce with `python work/cont/check_dual_region.py` from the workspace. It uses GCC and the existing Python Unicorn installation. It opens no device. [Test runner](../../work/cont/check_dual_region.py) · [8051 tests](../../work/cont/check_dual_region.c)

The ASUS forum case where the USB-button procedure was suggested still had video at 120 Hz. Another XG32UCWMG owner reported loss of power after an update and planned a return. That unit already had startup problems. Its failure cause was never diagnosed. Neither case demonstrates external recovery of a known failed scaler application. [ASUS forum case](https://rog-forum.asus.com/t5/gaming-monitors/looking-for-xg32ucwmg-mcm101-factory-hardware-reset-firmware/m-p/1158865) · [Owner report](https://www.reddit.com/r/OLED_Gaming/comments/1wxrenf/my_new_oled_is_dead_after_2_days/)

Two questions remain. Does the update preserve a complete usable copy of the previous main image? Can the owner select it or start an independent stock restore from outside the enclosure after the new image fails to boot? The observed region switch alone does not establish either requirement.

## Does the stock updater move the main program?

**The updater can assign the main program a separate destination.** We extracted every main program record header and its boot table entry from the releases. MCM103 has one record. MCM105 has two contiguous records. We ran the stock USB-controller instructions that calculate the new addresses. The test covered both update directions and three configurations per release. It used a simulated 16 MiB flash layout. The capacity and settings of the owner's flash chip remain unknown. [Test runner](../../work/cont/check_dual_region.py) · [Storage tests](../../work/cont/check_dual_region.c)

| Simulated update | Each main program record | New boot table entry |
| --- | --- | --- |
| Region 0 to 1, 1 MiB reserved | Moves up by 7.5 MiB | Moves up by 7.5 MiB |
| Region 0 to 1, zero reserved, first policy tested | Moves up by 8 MiB | Moves up by 8 MiB |
| Region 0 to 1, zero reserved, second policy tested | Keeps the original address and changes a flag in the record | Moves up by 8 MiB |
| Region 1 to 0, all three cases | Uses the original region 0 address | Uses the original region 0 address |

The special case matters because the boot table alone cannot establish where the updater writes.

### Would the staged addresses preserve the old main program?

We compared the destination ranges emitted by the stock USB updater with the primary main program's range from the stock table. The test switched from region 0 to region 1. It used the corresponding release for both regions and excluded the shared boot and table records from the count. The current flash chip's capacity remains unknown. The donor photos show an eight-pin package marked U9 beside the unpopulated pad group, with no reliable part-number reading or confirmation that it is the scaler flash. [Donor board photo](../board-photo-evidence/asus-outlut-4.webp) · [Stock staging tests](../../work/cont/check_dual_region.c)

| Simulated capacity and settings | Records overlapping the old main | Records ending beyond capacity |
| --- | ---: | ---: |
| 8 MiB, 1 MiB reserved | 5 in each release | 0 |
| 8 MiB, zero reserved, explicit relocation | 3 in each release | 1 in MCM103, 2 in MCM105 |
| 16 MiB, 1 MiB reserved | 0 | 0 |
| 16 MiB, zero reserved, explicit relocation | 0 | 0 |

Both hypothetical 8 MiB layouts passed the tested staging routine despite these overlaps. The receiving programmer may reject them or interpret their fields differently. For the 16 MiB special case the sender leaves the original destination and sets a relocation flag, so the receiving programmer must determine the effective address. The tests stop before flash erase or programming. They cannot establish which layout the monitor uses or whether the old image survives.

## What survives an update failure?

**The USB controller can enter its completion state even if the storage interface rejects the new selection marker.** This result applies to the stock USB-stick update path in both releases. It was reproduced in memory. The monitor was untouched. [Offline runner](../../work/cont/check_dual_region.py) · [Stock instruction tests](../../work/cont/check_dual_region.c)

| Test | Result |
| --- | --- |
| Prepare the whole update | The stock routine processed all 15 MCM103 record headers and all 16 MCM105 headers. Each version had 13 nonempty boot table entries. In the 16 MiB examples, the standby controller, USB controller and main program followed the region rules above. The first 32 KiB boot record kept address zero in both directions. Its address range includes both table locations. The updater cleared a field in that record. Whether the receiving programmer skips or rewrites those bytes remains unknown. |
| Start programming | After staging, the USB controller sends the staged-image location and half the configured flash size to the programming interface. It then polls for a result. In 8 MiB and 16 MiB examples, a rejected start and four reported error states left this path before the marker change. A pending result kept it waiting. A reported success reached the marker writer. The receiving programmer's erase operations were outside this test. |
| Write the two markers | Each request covered the last 512 bytes of its table region. The writer returned an error when the simulated receiver rejected the bytes. The caller still attempted the second write and set its completion state. This held for errors on the first write, the second, or both, and for both starting regions. This is an internal state. The on-screen message and actual retained flash bytes were not measured. |
| Restart with both regions marked | The stock boot selector chose region 1 on two consecutive runs. The stock update routine treated region 0 as current with the same two marks. With only one mark, both selected the marked region. With neither, both selected region 0. No automatic test boot of the previous main program was observed. |

The staging test used the original package headers and table. It modeled temporary storage and supplied stock values for two metadata reads from the previously installed table. It simulated the flash capacity, storage policy, and acknowledgments. A completed byte transfer does not verify physical flash contents. There is still no measured erase range or verified external recovery after the main program fails to start.

### What does the USB-stick updater check before programming?

| Offline test | Result in MCM103 and MCM105 |
| --- | --- |
| Stock file metadata | After the simulated file load, the parser recognized the format identifier and read each released record header. No payload reads occurred in that metadata pass. |
| One changed byte in the format identifier, in memory | The parser stopped before reading any record headers. The caller still signaled that file loading was ready. The test stopped at that status. Later handling of this file remains untested. |
| Changed byte in the staged boot-header readback | The stock staging routine reread its 32-byte boot record header and returned an error on the mismatch. Feeding that result to the original caller reached its error status before any programming request. |

The staging readback checks a header in temporary memory. Whole-image verification by other parts of the updater and the behavior of the physical flash programmer remain unverified. These tests read the release files and changed only emulator memory. [Offline runner](../../work/cont/check_dual_region.py) · [Stock instruction tests](../../work/cont/check_dual_region.c)

### Does a failed alternate application trigger automatic fallback?

We passed the alternate table produced by the stock update code to the stock first-stage boot code. The simulated flash used a 16 MiB layout with 1 MiB reserved. It contained both boot tables. The model then ran the stock standby program and supplied no reply from the main scaler.

| Simulated state | Result in MCM103 and MCM105 |
| --- | --- |
| Alternate table selected | Two cold boots per release each requested the alternate main address once and reached the standby reset wait. The primary table was still present. Standby made no attempt to launch the primary main in the tested interval. |
| Alternate table selected, with the main entry erased | The first stage reached the same standby handoff. Standby used the erased address field and reached the reset wait. |
| Both tables intact, primary marker selected | The first stage and standby requested the primary addresses. Changing the simulated selection markers alone changed the selected main program. |

These runs cover the boot and standby instructions through reset wait. The model supplies the stock standby code after the first-stage transfer and treats a failed scaler as a processor that sends no reply. It does not execute the failed main or model a hardware reset. A practical fallback still requires evidence that the previous image survives and that its marker can be selected independently of the failed scaler. [Offline runner](../../work/cont/check_dual_region.py) · [Stock instruction tests](../../work/cont/check_dual_region.c)

## What happens when the scaler gives no reply?

**In both releases, a simulated standby key requested the selected main firmware. With no reply, standby reached the crash handler and waited for reset.** A control that supplied the expected heartbeat replies continued to run. The test below started with the stock primary table. [Offline runner](../../work/cont/check_dual_region.py) · [Stock instruction tests](../../work/cont/check_dual_region.c)

| Test | Result |
| --- | --- |
| Boot data | The stock first-stage loader populated shared memory from the release table. Standby then requested the initialized data at flash address `0x222000` and programmed the launch address for the stock main image at `0x246000`. |
| Key in standby | A synthetic analog key gave wake reasons 4 and 2 in the two standby states. Both paths requested the main image, reported the reason, then checked for replies. A released key gave no wake event in either state. |
| Standby reset with a silent main processor | Execution started at the standby reset vector. Each release was tested with four simulated platform values and two analog input levels. All eight cases per release requested the main image before entering the traced keypad scanner. After repeated heartbeat checks, each reached the crash wait. None called the identified USB coprocessor loader during the trace. |

The emulator supplied elapsed time and storage-transfer completion. The wake tests held competing wake sources inactive. The test used the stock program bytes with synthetic hardware and no USB device attached. It did not model the physical button combination, USB enumeration, or the circuit that acts after the reset wait. The ASUS Type-A guide uses **joystick down and Close for more than five seconds**, after an on-screen reset with a video input connected. Both releases contain the same guide. [ASUS USB-stick procedure, page 1](../../work/MCM105/USBFlashDriveUpdate/XG32UCWMG%20USB%20Type%20A%20FW%20update%20SOP.pdf)

### Does the standby timer trigger a later fallback?

After each cold-start test reached reset wait, we continued with the emulator's timer and interrupt handling enabled. This included the selected-primary cases and the selected-alternate cases with a silent main, including the case with an erased main entry. In each test, 24 timer interrupts ran and returned to the reset wait. The standby time counter advanced by 24. No extra main launch or USB recovery request occurred in this interval. Physical watchdog timing and external interrupt inputs were outside the simulation. [Stock timer tests](../../work/cont/check_dual_region.c)

### Who recognizes the USB-stick update shortcut?

**The main scaler application contains a complete two-button path to the firmware update screen.** We ran the stock key configuration, analog input decoder, hold timer, event queue and action dispatcher in MCM103 and MCM105. The test supplied two simulated analog input levels and elapsed time. The key handler chose the event itself. It logged `APPATN_UPDATE_FW` and called the update-screen routine. Execution stopped at the routine entry, before an update could begin. [Button test](../../work/cont/check_update_keys.py) · [Stock test runner](../../work/cont/check_dual_region.py)

| Simulated input | Result in both releases |
| --- | --- |
| Both inputs held for 4,999 or 5,000 timer ticks | No update event. |
| Both still held at 5,001 ticks | The main application dispatched the update event and reached the update-screen routine. |
| Released at 5,000 ticks | No update event on release or the following poll. |
| Each input alone, or both released throughout | No update event during the same test. |

This behavior matches the hold time and two-button action in the ASUS guide. The test used simulated button voltages and time. The physical button wiring and the duration of a hardware timer tick were not measured. This software path requires a running main application. A second path in standby, immutable boot code or the physical reset circuit remains possible. Recovery after a failed boot still requires independent evidence.

## What can the Windows updater detect?

The two Windows packages use different detection logic. These results come from static inspection of the stock Windows files. Only Windows device inventory was queried on the PC. No ASUS updater was run.

| Stock updater | Result |
| --- | --- |
| MCM103 | When the first model lookup fails, the interface can ask the scaler plug-in for the model. The Novatek plug-in reads that name from the local scaler firmware file. Its installed-version check calls the Windows monitor-control API. A failed version read supplies zero in that path. If the installed version is still zero, the interface clears the model and stops. A displayed or logged model name alone cannot establish contact with the scaler. |
| MCM105 | The interface stops if model detection returns empty, no device, or multiple devices. Its native model query includes an ASUS USB enumeration step. If one compatible model is identified, converter initialization succeeds and the package version is read, the interface can display **Update** with an installed version of zero. It handles a multiple-display error separately. No test yet shows that the required USB interface survives a failed main program. |
| Same-version or older image | In both interfaces, a matching model and valid version checks can lead to the Update button for an equal, higher or lower package version. The developer log below records a downgrade on a responding unit. The owner has not flashed this monitor during the investigation. |
| Owner's PC on 3 December | A read-only count of present Windows devices found one named XG32UCWMG and four disk devices. Zero disks matched the Novatek updater identity recorded in the ASUS development logs. This was the normal operating state. The earlier saved USB inventory filtered out disk-class instance IDs and cannot answer this question by itself. |

**Which USB device is which?** The MCM105 Windows library has a model table. The entry for XG32UCWMG pairs ASUS USB ID `0B05:1CAA` with the solution name `PDControllerI2C`. The native model lookup calls a routine that enumerates USB device and hub IDs against this table. The name describes how ASUS classifies the entry. It does not identify a physical chip. A read-only Windows check found zero present USB or HID nodes with that ASUS ID. It found the Realtek hub IDs `0BDA:5411` and `0BDA:0411`, plus `0BDA:1100` for the hub control interface. All three Realtek USB descriptors also appear in the stock hub firmware. A further check of all 497 device entries that Windows retained on the owner's PC found zero matches for the ASUS USB/HID identity and zero for the Novatek storage identity. These observations cover this PC's retained entries and the working monitor.

**What if the update disk is missing?** In MCM103 and MCM105 the Windows scaler plug-in first tries to open the Novatek disk. During initialization, a failed open leads to a retry through the Windows monitor-control API. In both paths through the retry helper, a monitor must answer a feature query before the program issues the mode request. During the update itself, a failed disk open goes directly to the device-open error, before the firmware transfer. The Realtek hub uses a separate plug-in. Seeing the hub alone therefore does not meet the scaler plug-in's disk requirement. A pre-existing Novatek disk could satisfy the open check. Whether it remains usable after the scaler fails is unknown. [MCM103 Novatek plug-in](../../work/MCM103/unpacked/Novatek/nvt_usbMS_api.dll) · [MCM105 Novatek plug-in](../../work/MCM105/unpacked/Novatek/nvt_usbMS_api.dll) · [Offline branch tests](../../work/cont/check_windows_disk.py)

The test ran the stock x86 decisions with successful and failed return values for disk opening and monitor queries. It checked the imported API names and the firmware transfer error in each original file. It made no Windows display-control calls. The test stops at each decision and does not simulate a complete Windows session.

### Can another OneKey plug-in restore the scaler?

The MCM103 and MCM105 packages list the Realtek USB hub, Realtek USB-C power controller and Novatek scaler as separate update targets. Only the Novatek plug-in has the scaler flag. Both native libraries return the plug-in update mode unconditionally. The packages contain the same hub and power-controller payloads and plug-ins, byte for byte. They also carry the same STM32 test image and program files. The active configuration contains no STM32 target. [MCM103 configuration](../../work/MCM103/unpacked/config.ini) · [MCM105 configuration](../../work/MCM105/unpacked/config.ini) · [Package inventory](../investigation-results.md)

MCM103 processes its loaded plug-ins in the native converter. MCM105 selects a plug-in by index and loops in the Windows interface. In each native converter we simulated a failed plug-in, ran the stock error branch and checked its return to the caller. MCM103 exits its loop on that error. MCM105 ends the update when the selected plug-in reports failure. The **Retry** action calls ordinary device detection again. The checked stock routes contain no handoff to a different plug-in to restore the scaler. The test skipped error-string formatting, used no hardware, and did not verify any undocumented service function. [Offline tests](../../work/cont/check_windows_disk.py) · [ASUS firmware download](https://www.asus.com/us/supportonly/xg32ucwmg/helpdesk_bios/)

### What happened during the manufacturer's downgrade tests?

Both official packages contain the same Novatek development log, SHA-256 `bd4e2c0f0f4a02e1cf426935baf49dc4c2e2424b912024e2d535be54327104d3`. On 20 June 2025 the plug-in read version **128** from a monitor, read **101** from the update file and reported **101** after reboot. These were development versions. There is no comparable record here for a release MCM105-to-MCM103 downgrade. [Bundled log, lines 11355–12406](../../work/MCM105/unpacked/Novatek/nova.txt)

The log records 11 attempts with XG32UCWMG filenames. Seven ended with a matching version after reboot. Three timed out after transfer. One could not open the disk. After each timeout the log records a nonzero monitor version before the next transfer attempt. The entries do not identify the physical unit or any operator intervention between attempts. They cannot establish automatic fallback after a bad boot.

The message `Device remove, Wait reboot...` appeared ten times. In both plug-ins a monitor-control query that returns zero can lead to that message without a Windows USB removal notification. The log therefore leaves the disk's actual USB connection state unknown. [Plug-in branch tests](../../work/cont/check_windows_disk.py) · [Microsoft monitor-control query](https://learn.microsoft.com/en-us/windows/win32/api/lowlevelmonitorconfigurationapi/nf-lowlevelmonitorconfigurationapi-getvcpfeatureandvcpfeaturereply)

### Which USB program supplies the update disk?

In both stock releases, the embedded USB program can prepare the disk identity once it starts. In MCM105 the running main scaler passes this program to its USB service in mode 2. The stock boot table identifies a separate default USB program at flash address `0x30000`, length `0xF1A2`. Both programs were tested separately from reset. [Offline runner](../../work/cont/check_dual_region.py) · [Stock instruction tests](../../work/cont/check_dual_region.c)

| Offline test | Result in both releases |
| --- | --- |
| First-stage boot | From reset through the handoff to standby, the loader copied the stock default USB entry. It made no writes to the known USB program address fields or the USB request register during this trace. The test supplied stock bytes for the flash read and simulated transfer completion. |
| Standby USB initialization and default reload | In four offline runs, both routines in each release selected the USB program at flash address `0x30000` and requested `0xF1A2` bytes. The bytes came from the default boot-table entry. The Novatek update disk is a different program stored inside the main image. |
| Default USB program | With no request from the other processors, the program stayed idle for 20 passes through its main loop. It made no file-load call. Giving it the normal host or device role in memory reached the matching initialization code. Its tested USB device handler selected the Billboard class. |
| Embedded USB program | When the emulator started this program separately, it initialized both ports and selected mass storage. Its USB configuration specified two bulk endpoints. The standard SCSI inquiry returned a removable disk with vendor `NOVATEK` and product `USB FLASH DRIVE`. These match the disk identity used by the ASUS updater. |
| What the PC would see | The embedded program supplied zero for the USB vendor and product IDs in the simulated reset state. The disk name comes from a separate SCSI response. The test stopped before any USB transfer. It establishes neither successful Windows detection nor access to flash storage. |

The test ran stock 8051 instructions with simulated memory, delays and hardware responses. It did not attach a physical USB stick, simulate the USB-C power controller, or operate the monitor's buttons. The embedded program was read from the stock image at file offset `0x246B58` in MCM103 and `0x24CB38` in MCM105. The USB-IF defines class `08h` as Mass Storage and class `11h` as Billboard. [USB-IF class definitions](https://www.usb.org/defined-class-codes)

The standby loader checks started directly at the two routine entries with the shared table produced by the stock first-stage boot. The emulator checked the requested image address and length before it supplied a load-complete signal. These tests establish which program those paths select. Whether an external event can select the separate disk program after a failed boot is still open. The default program also has USB-host code. A USB stick would require evidence that standby can start that host path and restore the stock image while the main application is silent. [Offline tests](../../work/cont/check_dual_region.c)

### Does the Windows updater provide a flash backup?

The Novatek Windows plug-in in both releases exports a read function. We ran its stock request builder with lengths of 4 and 512 bytes, then supplied matching parsed requests to the embedded USB program in the emulator. The embedded handler took the same default branch as an unhandled request. It prepared a status reply that echoed the command tag. The residue and status fields were both zero. The earlier report misidentified the tag as the residue. The handler returned without requesting a data transfer or flash operation in the test. The complete USB exchange and Windows error reporting remain untested. [USB-IF transport definition, section 5.2](https://www.usb.org/sites/default/files/usbmassbulk_10.pdf#page=14) · [Windows test](../../work/cont/check_windows_disk.py) · [Embedded USB test](../../work/cont/check_dual_region.c)

The same embedded program handed the USB transfer function a fixed response of 8,388,608 logical blocks at 512 bytes each, for **4 GiB**. It took those bytes from a constant in program code. That reply describes the logical disk presented to the PC and gives no measurement of the fitted scaler flash. No complete backup or confirmed flash capacity was obtained. [Embedded USB test](../../work/cont/check_dual_region.c)

The program creates the first two sectors of that disk during initialization. In both releases, we observed it prepare a boot sector with the standard signature and then construct a sector with a FAT-style allocation table prefix. For separate one-block SCSI READ (10) tests at logical blocks 0 and 1, the program selected those same two buffer locations as the data transfer sources. We stopped before the transfer, with the register-read completion simulated. These two sectors are unsuitable as evidence of the physical flash contents. [T10 SCSI block commands, section 5.6](https://t10.org/ftp/t10/document.05/05-344r0.pdf#page=62) · [Embedded USB test](../../work/cont/check_dual_region.c)

### Does a USB stick start loading the firmware by itself?

In MCM103 and MCM105, the default USB host program returned to its polling loop with a simulated USB drive present and ready. It reached the stock firmware-file loader only when the emulator also supplied a separate file-load request. This held for either port. The test began after simulated USB enumeration and stopped at the file-load entry, before any file read or write. [Offline tests](../../work/cont/check_dual_region.c)

The first-stage boot, standby initialization, default USB reload, and the tested cold starts and button wakes with a silent main processor made no writes at the corresponding role and file request addresses in the model. The reported controls describe the stock instructions we ran. Port routing, any request made by a separate hardware controller, and recovery on a physical monitor remain unverified. [Offline tests](../../work/cont/check_dual_region.c)

### Can an already running update disk accept a second image after restart?

**On the three tested completion paths, the USB disk firmware stopped polling for new requests.** We started the stock embedded disk program from reset, entered its first-port handler from its normal loop, then resumed at the status check for an update already submitted to the programmer. The tests used each of the three named programming modes in both releases. [Stock tests](../../work/cont/check_dual_region.c)

| Simulated programmer result | Stock USB disk behavior |
| --- | --- |
| Pending | The program stayed in the status poll for all 50 observations. |
| Each of four reported errors | The handler selected the matching error state and returned to the normal foreground loop. The electrical USB link and a second transfer were not tested. |
| Successful programming | The firmware marked the operation complete and reached an unconditional loop with global interrupts disabled in all three modes. Keeping power applied does not make that code return to disk service. It would take a reset or another component to start the USB program again. |

We also tested the separate standby crash handler. We copied five settings observed at USB disk startup into the standby memory model, using the same numeric addresses. On four simulated platform IDs per release, the crash handler rewrote all five to different values before it waited for reset. This does not measure port power, establish that the processors map each address to the same hardware, or identify what resets the USB controller. The update and crash paths were tested separately. The physical unit's behavior after a failed boot remains unverified.

**Next recovery check.** The standby CPU retained its global and both external interrupt enables at the reset wait in all eight cold-start tests per release. This leaves an open question about which external requests, if any, can reach it before a hardware reset. Determine whether the monitor can answer the Windows updater and start the disk while its main scaler is silent. Another possible recovery path is external selection of an intact old firmware region. Either path needs evidence of a return to a working display. The physical reset timing and the erase range for the shared boot record remain unknown.

**Sources for the Windows comparison.** Extract the original ASUS packages and inspect the inner `FirmwareOneKeyUpdate.exe` with ILSpy 11.2.0.10050. In `FirmwareOneKeyUpdate.MainWindow`, compare `DetectModelAndVersion`, `Scenes`, and `ScenesUI`. The two executable SHA-256 values are `a5cec26fbb5a6954e44d938b4cb9f8c6a91f65d3dbd6a05d2195363c5602ced3` for MCM103 and `85e2ebeaaf1c8591d0d630116267a96499a9042b61c4e73c998a7051636b2b3b` for MCM105. The MCM103 Novatek library is `34b3f0f41b4adc83c388a7f84b6f955038305fd2555f5d1b82038d5b4a410992`. Its model and version exports were inspected with Rizin. The MCM105 Windows detection library is `7fd6661be2ef7c0962721669aa7d74e8ca86ea7b4b33246d05ac0fee5c7763e4`. Its `GetModelName` path contains the USB enumeration log. [Original MCM103 package](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/ASUS_XG32UCWMG_MCM103.zip) · [Original MCM105 package](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/ASUS_XG32UCWMG_MCM105.zip?model=XG32UCWMG) · [ILSpy](https://github.com/icsharpcode/ILSpy) · [Rizin](https://github.com/rizinorg/rizin)

Two public reports concern different failures. One owner found the correct model package after the updater stopped at 56%. In an MCM103 thread another owner could still read the version through the on-screen menu at 99%. The commenter in that thread who described a button procedure without a video input later identified their unit as an XG32UCWG. These accounts do not verify recovery for an XG32UCWMG with a failed main application. [ASUS forum report](https://rog-forum.asus.com/t5/gaming-monitors/xg32ucwmg-new-firmware-104-fails-at-56/td-p/1140210) · [MCM103 owner thread](https://www.reddit.com/r/OLED_Gaming/comments/1o1bqo7/asus_xg32ucwmg_failed_firmware_update_version/)
