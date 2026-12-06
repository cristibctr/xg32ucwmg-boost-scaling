# Higher 4:3 inputs at 480 Hz

## Live higher-timing test on DisplayPort, 3 December 2026

The second approved Windows override exposed the three prepared timings. NVIDIA reported the test block as active and returned the factory block on a separate hardware read. Both successful higher modes used four DisplayPort lanes at 8.10 Gbit/s and 8-bit RGB. Their timing budgets exceed uncompressed HBR3. With the reported format and mode, the readings are consistent with DSC. The public link probe has no DSC-active flag.

| Requested 4:3 mode | NVIDIA scanout | Monitor frequency | Result |
|---|---|---|---|
| 1600 × 1200 | 1728 × 1296 at 479.922 Hz | 480.20 Hz | Windows changed the desktop to 1600 × 1200, while the driver selected the 1728 × 1296 output timing. The earlier override independently verified 1600 × 1200 scanout. |
| 1728 × 1296 | 1728 × 1296 at 479.922 Hz | 480.20 Hz after the first unsuccessful frequency query | Input timing verified. |
| 1800 × 1350 | 1800 × 1350 at 480.001 Hz | 480.00 Hz on both queries | **Highest input timing verified.** |
| 1920 × 1440 | Unavailable | Unavailable | Windows accepted the mode change, then detached the ASUS from the extended desktop. The driver and monitor did not supply valid timing readings for this mode. |

The 1800 × 1350 scanout used 1880 × 1395 total and a 1258.85 MHz pixel clock. The monitor reported 669600 Hz horizontal and 480.00 Hz vertical twice. This confirms signal timing. Displayed detail and frame skipping remain unmeasured.

The primary restore and the watchdog failed to restore the disconnected ASUS after the 1920 × 1440 test. Windows still listed the monitor as present. Reapplying the saved extended desktop reattached it. The override was removed. A Boost cycle cleared the cached test block. The active driver, hardware read and Windows cache all returned the factory Boost block. The final state was Boost off and the original 1280 × 960 at 60.000 Hz.

[1728 × 1296 log](../../work/cont/override-higher-1728-trial.txt) · [1800 × 1350 log](../../work/cont/override-higher-1800-trial.txt) · [1920 × 1440 log](../../work/cont/override-higher-1920-trial.txt) · [Restored Boost timing block](../../work/cont/override-higher-factory-boost.txt) · [Restored desktop](../../work/cont/override-higher-factory-desktop.txt)

## Refresh search for 1920 × 1440 on DisplayPort

The test kept the 1920 × 1440 active area and the 2000 × 1490 totals. It changed only the pixel clock for each requested rate. The search started at 400 Hz and then tried 440, 479, 460 and 450 Hz.

| Refresh | Pixel clock | NVIDIA scanout | Monitor frequency | Result |
|---|---:|---|---|---|
| 400 Hz | 1192.00 MHz | 1920 × 1440 at 400.000 Hz | 400.20 Hz, twice | Verified input |
| 440 Hz | 1311.20 MHz | 1920 × 1440 at 440.000 Hz | 440.10 Hz | Verified input |
| 450 Hz | 1341.00 MHz | 1920 × 1440 at 450.000 Hz | 450.10 Hz, twice | Highest verified rate for these totals so far |
| 453 Hz | 1349.94 MHz | Unavailable | Unavailable | Windows returned an error during the mode change |
| 455 Hz | 1355.90 MHz | Unavailable | Unavailable | Windows detached the ASUS |
| 460 Hz | 1370.80 MHz | Unavailable | Unavailable | Windows detached the ASUS |
| 479 Hz | 1427.42 MHz | Unavailable | Unavailable | Windows detached the ASUS |

The working 440 and 450 Hz inputs exceed the unchanged 1260 MHz field in the base EDID. That field alone cannot explain the failures. The tests compare the same totals. They do not determine the maximum at a different blanking or color setting. Rates 451 and 452 Hz remain unverified. The Windows restore watchdog reloaded the last extended desktop after the 460 and 479 Hz attempts. At 455 Hz, the ASUS disappeared from the adapter list that the watchdog used. The same Windows topology command restored the display after the override was removed. The 453 Hz attempt returned an error and restored the original desktop. The last read confirmed Boost off, no override and the factory Boost block in the cache. [Microsoft display configuration API](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setdisplayconfig) · [Final restoration](../../work/cont/override-refresh-factory-desktop.txt)

[400 Hz log](../../work/cont/override-refresh-400-trial.txt) · [440 Hz log](../../work/cont/override-refresh-440-trial.txt) · [450 Hz log](../../work/cont/override-refresh-450-trial.txt) · [453 Hz log](../../work/cont/override-refresh-453-trial.txt) · [455 Hz log](../../work/cont/override-refresh-455-trial.txt) · [460 Hz log](../../work/cont/override-refresh-460-trial.txt) · [479 Hz log](../../work/cont/override-refresh-479-trial.txt)

## Live 1600 × 1200 override test on DisplayPort, 3 December 2026

With Square → Full and Frame Rate Boost on, the NVIDIA driver reported **1600 × 1200 at 480.000 Hz** twice. The monitor independently reported **480.00 Hz** twice through VCP 0xAE. Windows also reported a 1600 × 1200 desktop at 480 Hz. The transmitted timing used 1680 × 1250 total and a 1008.00 MHz pixel clock. The monitor readout measures frequency only. These readings do not measure displayed detail or frame skipping.

The only changed DisplayID record replaced 1152 × 864 with 1600 × 1200 in the Windows Boost display profile. NVIDIA reported the test block as its active EDID and the original block on its separate hardware read. Windows then listed and applied the new mode through its normal display API. The earlier custom-mode API error for this same timing therefore cannot establish a hardware input limit.

After the test, Windows restored the previous desktop mode. The override key was removed. With Boost off, the driver reported the original 1280 × 960 at 60.000 Hz and the monitor reported 60.00 Hz.

Windows initially kept the last test block in its inactive Boost cache. Reconnecting Boost once with the override removed restored the original cache. The active driver, the physical monitor and the Windows cache all supplied the same factory timing block. The test ended with Boost off and the original 60 Hz desktop active. [Factory Boost readback](../../work/cont/override-1600-restored-boost.txt)

[Active and physical timing blocks](../../work/cont/override-1600-active-link.txt) · [Windows mode list](../../work/cont/override-1600-windows-modes.txt) · [Live timing readings](../../work/cont/override-1600-windows-trial.txt) · [Restored timing](../../work/cont/override-1600-restored-link.txt)

The [second test block](../../work/cont/squareboost-higher-displayid.bin) retains 1280 × 960 and the verified 1600 × 1200 timing. It adds 1728 × 1296 at 479.922 Hz, 1800 × 1350 at 480.001 Hz and 1920 × 1440 at 480.000 Hz. The first candidate matches the total pixels, total lines, pixel clock and sync pulses of the factory 1728 × 1080 timing. It moves 216 lines from blanking to visible video. Both block checksums pass.

## DisplayPort bandwidth at 480 Hz

The read-only NVIDIA query reports a four-lane HBR3 maximum for this display. The current 1280 × 960 desktop uses one lane at 5.4 Gbit/s and 8-bit RGB. Full HBR3 provides 25.92 Gbit/s of payload. ASUS lists Display Stream Compression (DSC) for this input. The public NVIDIA query reports color format, bit depth and link rate. It does not report whether DSC is active. The 60 Hz reading does not establish the settings at 480 Hz. [Readback](../../work/cont/dp-link-and-controller-desktop.txt) · [NVIDIA query](https://docs.nvidia.com/nvapi/struct__NV__DISPLAY__PORT__INFO__V1.html) · [VESA link rates](https://vesa.org/displayport-developer/why-displayport/) · [ASUS port specification](https://rog.asus.com/monitors/27-to-31-5-inches/rog-strix-oled-xg32ucwmg/spec/)

| 4:3 mode | Pixel clock | Active video at 24 bits per pixel | Timing budget at 24 bits per pixel |
|---|---:|---:|---:|
| 1600 × 1200, verified input | 1008.00 MHz | 22.118 Gbit/s | 24.192 Gbit/s |
| 1728 × 1296, prepared | 1256.75 MHz | 25.795 Gbit/s | 30.162 Gbit/s |
| 1800 × 1350, prepared | 1258.85 MHz | 27.994 Gbit/s | 30.212 Gbit/s |
| 1920 × 1440, prepared | 1430.40 MHz | 31.850 Gbit/s | 34.330 Gbit/s |

The active-video column uses width × height × refresh × 24. The timing budget uses pixel clock × 24 before link allocation overhead. The three prepared modes exceed HBR3 for uncompressed 8-bit RGB at their listed timings. For 1800 × 1350 and 1920 × 1440, active video alone exceeds the limit, so shorter blanking cannot make them fit in that format. At exactly 480 Hz, 1732 × 1299 is the mathematical upper bound for exact 4:3 with uncompressed 8-bit RGB, even if all payload carries active video. The actual uncompressed limit with blanking can be lower. A 1648 × 1236 control with the same 80 horizontal and 50 vertical blanking intervals as the verified timing would use totals of 1728 × 1286, about 1066.66 MHz, and 25.600 Gbit/s before overhead. It is an untested alternative for separating transport limits from monitor acceptance. [DisplayPort bandwidth calculation in the Linux Intel driver](https://github.com/torvalds/linux/blob/master/drivers/gpu/drm/i915/display/intel_dp.c)

The 1920 × 1440 candidate also exceeds the 1260 MHz maximum reported in the unchanged Square profile's base EDID. Even its visible pixels require 1327.104 MHz at 480 Hz. If Windows omits this mode, the advertised range is a second variable to check before attributing the result to monitor hardware.

The monitor's read-only VCP controller ID returns `FF FF 00 12`. VESA assigns vendor byte `12` to Novatek. The remaining bytes do not establish the chip model. The same full reply was reported for an I-O DATA LCD-MF221XBR. In the 1600 × 1200 trial, the saved horizontal-frequency word `10176` agrees with the low 16 bits of the expected 600000 Hz. That log did not record the upper word. The current probe reads both words, so a future trial can check the complete reply. [VESA controller ID table](https://files.lunar.fyi/mccs.pdf#page=68) · [I-O DATA comparison](https://netlog.jpn.org/r271-635/2022/11/full_hd_io_data_ex-ldgc241sdb.html) · [1600 × 1200 log](../../work/cont/override-1600-windows-trial.txt)

## Square → Full on DisplayPort, 3 December 2026

The user selected Square → Full on the XG32UCWMG with firmware MCM103. With Frame Rate Boost on, the driver and the monitor returned the same DisplayID timing block. It lists five modes near 480 Hz. Four are 4:3: 1024 × 768, 1152 × 864, 1280 × 960 and 1440 × 1080. The fifth is 1728 × 1080 (16:10).

| Input tested at nominal 480 Hz | Result |
|---|---|
| 1440 × 1080 | NVIDIA reported this exact input at 479.903 Hz. Windows reported 1440 × 1080 at 480 Hz. The monitor reported 479.80 Hz twice through VCP 0xAE. |
| 1728 × 1080 | NVIDIA reported this exact input at 479.922 Hz. |
| 1444 × 1083, 1448 × 1086, 1536 × 1152 | NVIDIA returned an error for each mode. The first is the next exact 4:3 size above 1440 × 1080. |
| 1600 × 1200, 1728 × 1296, 1800 × 1350, 1920 × 1440 | NVIDIA returned an error for every trial. This includes 1600 × 1200 at 1008 MHz and 1728 × 1296 at the same clock and totals as the working 1728 × 1080 mode. |
| 1400 × 1050, 1432 × 1074 | Both smaller, unlisted 4:3 modes returned an error at the clock and totals of 1440 × 1080. Unlisted 1600 × 1080 also failed at the clock and totals of 1728 × 1080. |

1440 × 1080 was the largest confirmed 4:3 input using the factory timing list. The failures also affect smaller inputs. The generic NVIDIA error does not identify which device imposed the limit. The monitor's refresh report confirms frequency only. The driver supplied the active dimensions. These tests did not measure horizontal pixel blending.

After the trials, Boost was switched off. The ASUS returned to its original Square desktop timing of 1280 × 960 at 60.000 Hz (AA06, 108.00 MHz). No custom mode was saved.

[Monitor refresh and driver timing](../../work/cont/squareboost-monitor-1440-late.txt) · [DisplayID from the monitor and driver](../../work/cont/squareboost-link-report.txt) · [1728 × 1080 trial](../../work/cont/squareboost-wide.txt) · [1728 × 1296 trial](../../work/cont/squareboost-1728.txt) · [1432 × 1074 trial](../../work/cont/squareboost-1432.txt)

## HDMI profiles in MCM103

The Novatek image contains 80 valid AA07 EDID records with the HDMI vendor block. In each record the HDMI extension count override specifies two extension blocks. The last block contains DisplayID timings. Across all 80 records, the largest exact 4:3 timing listed near 480 Hz is 1440 × 1080. Sixteen records have a DisplayID block that matches the live Square DisplayPort block byte for byte. One matching HDMI record starts at file offset `0x22CB78` in `work/MCM103/unpacked/Novatek/ASUS_XG32UCWMG_V103.bin`. This was a firmware check. HDMI input acceptance remains untested. [Linux implementation of the extension count override](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/%2B/8934827db5403eae57d4537114a9ff88b0a8460f/drivers/gpu/drm/drm_edid.c)

The HDMI Forum block in all 80 records advertises four lanes at 12 Gbit/s, for a 48 Gbit/s raw link. Forty profiles also advertise DSC 1.2 with up to eight slices and the same maximum link rate. At 48 Gbit/s the link has 42.67 Gbit/s after 16b/18b coding and before other overhead. For the proposed 1920 × 1440 timing at 480 Hz, 8-bit RGB uses 34.33 Gbit/s in the timing budget. Its corresponding raw line-rate estimate is 38.62 Gbit/s. This leaves an HDMI transport option if the link trains at full speed. It is an estimate based on firmware capabilities. [Linux HDMI Forum block decoder](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/%2B/8934827db5403eae57d4537114a9ff88b0a8460f/drivers/gpu/drm/drm_edid.c) · [AMD FRL bandwidth calculation](https://docs.amd.com/r/en-US/pg350-v-hdmi-txss1/Clocking)

The checksum-verified MCM105 package keeps the same HDMI capability variants. Its six DisplayPort and sixteen HDMI Square timing blocks omit the 1440 × 1080 record that appears in MCM103. The four remaining timing descriptors match byte for byte. The largest listed 4:3 mode near 480 Hz in those MCM105 blocks is 1280 × 960. This changes which modes the monitor advertises. MCM105 mode acceptance was not measured, and the ASUS change log does not mention this record. [ASUS MCM105 package and checksum](https://rog.asus.com/us/monitors/27-to-31-5-inches/rog-strix-oled-xg32ucwmg/helpdesk_bios/)

## Preparation for the 1600 × 1200 input test

The cached AA07 base EDID reports a vertical range of 48–480 Hz, a horizontal range of 510–510 kHz and a maximum pixel clock of 1260 MHz. Its range descriptor is `000000fd0e30e1ffff7e010a202020202020`. The working factory timing for 1440 × 1080 uses 665.625 kHz. The nominal horizontal range in this record cannot establish the receiver limit. The NVIDIA driver's treatment of this field for unlisted modes is unknown. [EDID range decoding](https://github.com/gjasny/v4l-utils/blob/master/utils/edid-decode/parse-base-block.cpp#L636)

The [test timing block](../../work/cont/squareboost-1600x1200-displayid.bin) is a 128-byte Windows override candidate for AA07 DisplayID block 2. It replaces the 1152 × 864 slot with 1600 × 1200 at exactly 480 Hz, 1680 × 1250 total and 1008 MHz. The other four timing records match the original byte for byte. Both checksums pass. The original captured block and the block cached by Windows have the same SHA-256, `57c79832ebf5e8ed205cfce8d2636c2ff420800c482c3105c583a45d33658657`. The candidate has SHA-256 `56fe74f335c8950110e38d3bba56c1b9a0f9e6e7aaa65278c2bed98eac9948d8`. At preparation, the device had no Windows EDID override. [Microsoft's block override format](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/overriding-monitor-edids)

## Earlier Fill up tests on DisplayPort

The NVIDIA driver reported the active ASUS timing before and after each successful trial. The native control matched the timing in the firmware.

| Requested input | Total pixels × total lines | Pixel clock | NVIDIA result |
|---|---|---|---|
| 1920 × 1080 | 2080 × 1326 | 1323.88 MHz | Success. Driver reported 1920 × 1080 at 480.001 Hz. |
| 1440 × 1080 | 1600 × 1387 | 1065.00 MHz | Success. Driver still reported 1920 × 1080 at 480.001 Hz. |
| 1728 × 1080 | 1888 × 1387 | 1256.75 MHz | Error |
| 1448 × 1086 | 1600 × 1387 | 1065.00 MHz | Error |
| 1536 × 1152 | 1600 × 1387 | 1065.00 MHz | Error |
| 1600 × 1200 | 2080 × 1326 | 1323.88 MHz | Error |
| 1600 × 1200 | 1680 × 1250 | 1008.00 MHz | Error with variable refresh on and off. |
| 1728 × 1296 | 1888 × 1387 | 1256.75 MHz | Error with variable refresh on and off. The hardware-only trial also returned an error. |
| 1728 × 1296 | 1888 × 1664 | 1507.98 MHz | Error with NVIDIA's own CVT reduced-blanking timing. |
| 1800 × 1350 | 1920 × 1387 | 1278.26 MHz | Error |
| 1920 × 1440 | 2080 × 1500 | 1497.60 MHz | Error |

The monitor used Frame Rate Boost and the Fill up aspect setting. Each error was a generic `NVAPI_ERROR` from `NvAPI_DISP_TryCustomDisplay`. It gives no reason for the failure. There was no confirmed higher-resolution signal at the monitor. Even the documented 1728 × 1080 Square timing failed in this profile. These tests establish no physical upper limit.

The 1728 × 1296 test keeps the width, totals, pixel clock and sync frequencies of the factory 1728 × 1080 timing. It uses 216 more visible lines. The 1600 × 1200 test at 1323.88 MHz keeps the totals and clock of the successful native control. A higher clock alone cannot explain this set of results.

DisplayWidget Center disabled Aspect Control with variable refresh both on and off. The user later selected Square → Full in the monitor's own menu. The first section gives the results.

After the tests, variable refresh was on, Boost was off, and the NVIDIA driver reported the original 3840 × 2160 at 240.016 Hz. No custom mode was saved.

## Square settings in the firmware

MCM103 has three Square choices. In offline execution, Full and Equivalent selected the 480 Hz panel timing. Pixel by pixel selected the 240 Hz timing even with the Boost flag set. This was consistent for 1440 × 1080, 1448 × 1086, 1600 × 1200, 1728 × 1296, 1800 × 1350 and 1920 × 1440. Each run supplied a detected input size and a nominal input rate of 480 Hz. Only Full was tested live in this comparison.

| Square choice | Panel timing selected for a supplied 1728 × 1296 input |
|---|---|
| Full | 3840 × 1080 at 480 Hz |
| Equivalent | 3840 × 1080 at 480 Hz |
| Pixel by pixel | 3840 × 2160 at 240 Hz |

The tested 480 Hz panel timing has 1080 active lines. The largest exact 4:3 image that fits those lines at one input row per output row is 1440 × 1080. A working 1296-line input would still need a separate check of the displayed vertical detail. The panel timing and the maximum accepted input are different measurements.

### MCM103 code evidence

- The Square menu renderer at runtime `0x04B218` supplies the three English labels. The handler at `0x0979E8..0x097A24` reads the selection from the same menu ID, stores it, and calls the aspect routine.
- The DisplayPort profile selector at `0x0BF1F0` selects a 514-byte table record. In two tested configurations the Square selection returned records 216 and 217. Both list 1440 × 1080 and 1728 × 1080 near 480 Hz. Of those two modes, only 1440 × 1080 has a 4:3 aspect ratio.
- The aspect routine at `0x0D6D30` calls `0x0D55C0`. Input width and height come from the original timing getter at `0x146C7C`. In the panel selector `User_SelPanel`, the branch at `0x0DB6A0..0x0DB6C4` uses the aspect result to decide whether to take the Boost path. The table getter at `0x126E48` returns the selected timing record. The test read the resulting dimensions and refresh from the panel configuration immediately before hardware setup.
- The existing `drv_Scaler_ModeSel` trace identifies the horizontal geometry setup at `0x0FFFB4`. None of the Square decisions above calculates pixel colors or identifies the interpolation filter.

[Execution results](MCM103-square-selection.json) · [Reproduction script](../../work/cont/square_profile_trace.py)

### Image width in Square → Full and Square → Equivalent

The MCM103 image contains the code that calculates the image window. The registration call at `0x0B0BEC` installs function `0x0D59B0` in callback slot 3. The display workflow reads that slot at `0x13F2B8` and calls it at `0x14033C`. The callback reads the detected input size and the selected panel size. The following results come from running the original instructions offline.

| Input supplied at 480 Hz | Full image window | Equivalent image window |
|---|---|---|
| 1920 × 1080 | 3840 × 1080 | 3840 × 1080 |
| 1440 × 1080 | 3840 × 1080 | 2880 × 1080 |
| 1600 × 1200, 1728 × 1296, 1920 × 1440 | 3840 × 1080 | 2880 × 1080 |

Full executes the panel-size branch at `0x0D5E3C`. With each 4:3 input, Equivalent executes the aspect calculation at `0x0D6268`. The Boost path multiplies panel height by input width, doubles the product, and divides by input height at `0x0D67FC..0x0D6824`. For 1600 × 1200 the result is 2880. The subtraction and right shift at `0x0D6318..0x0D631C` give an offset of 480 columns on the 3840-column panel.

Function `0x13E53C` stores the calculated width and height in the channel record. In a separate display workflow step the original routines at `0x0FDB50` and `0x0FDC7C` write the geometry. The real caller then passes the same record to `drv_Scaler_ModeSel` at `0x140434`. For 1920 × 1080 with Boost and Full, block 9 receives an input size of 1920 × 1080 and a window of 3840 × 1080. For the 4:3 Equivalent cases, block 9 receives a 3840 × 1080 canvas and a centered 2880 × 1080 window.

At 1440 × 1080, Equivalent requests exactly two output columns per input column. Full requests 8/3. At 1600 × 1200, either setting requests 1080 output lines for 1200 input lines. These are geometric ratios. The instructions traced here do not specify which pixel samples the hardware mixes. The emulator supplies the detected dimensions and runs selected states of the display task.

[Execution results and controls](MCM103-aspect-window.json) · [Reproduction script](../../work/cont/aspect_window_trace.py)

### Input dimensions before scaler setup

The extended trace begins with a simulated progressive receiver report and two simulated status bits. The firmware at `0x120858` returns signal class 5 when both bits are set. With either bit or both bits clear, it returns class 1 for the same 1600 × 1200 receiver report. The test supplies the status bits and measured frequencies. Only a live test can establish whether a physical input produces those values.

For all five 480 Hz inputs with class 5, the firmware checks all 111 records at `0x1F3264`, finds no match, and keeps the measured dimensions. The highest refresh entry in this table is 87 Hz. The separate DisplayID table advertises the 480 Hz modes to the GPU.

For the simulated 1600 × 1200 input, `0x1447C4` reads the receiver record and `0x14144C..0x141458` copies its dimensions into the channel record. Function `0x0EB6DC`, called at `0x13DC2C`, programs the capture width and height in block 0. `drv_Scaler_ModeSel` then copies those dimensions to block 9. The result is a 1600 × 1200 capture and, with Square → Full, a 3840 × 1080 window. The physical receiver would have to lock to the signal before this result could apply.

The extended test enters capture setup at the real display-task call at `0x13F6B8` and runs it through its return. When the port has signal class 5, firmware function `0x13D330` reads the port dimensions again. It writes them back to both dimension pairs. Three controls started with a 1920 × 1080 port record and an edited capture size. Edits made before this refresh were overwritten in all three cases. Edits made immediately after the refresh reached block 9: 1600 × 1080, 1920 × 960 and 1920 × 1081. The earlier capture slices demonstrated the latter behavior only. The test uses the checksum-verified MCM103 service image and a simulated timer tick for its delay routine.

The three prepared DisplayID timings all passed this complete capture call and the scaler mode-selection call offline. A separate simulated 2048 × 1536 input at nominal 480 Hz also reached block 9 at its full input size and produced a 3840 × 1080 window. This places a lower bound on what this firmware path can configure once the receiver supplies dimensions. Physical acceptance above 1600 × 1200 remains unverified.

In the separate mode-table control, the simulated receiver reports 641 × 481 at VGA timing. The table matches 640 × 480 and corrects the reported size while preserving the original 641 × 481 capture fields at that stage. A missing entry alone does not reject a timing there.

The trace now runs the entire MCM103 mode-selection routine up to its return. At `0x100078` the routine reads capture height from source descriptor offset `+0x12`. It compares that height with the destination window height. At `0x1005B0` it writes a control byte to block 9. On the tested Square → Full path, 1920 × 1080 and 1440 × 1080 both give `0x81`. The 1200-, 1296-, and 1440-line inputs all give `0xC1`. With the reported size held at 1920 × 1080, changing only the capture width to 1600 keeps `0x81`. Changing only the capture height to 960 or 1081 gives `0xC1`. Thus bit 6 follows a mismatch in height in this path. Its meaning inside the chip and the horizontal interpolation weights remain unknown. [Execution results](MCM103-aspect-window.json)

The trace also runs the return to the display task and its next call, `0x1404A0 → 0x1006F0`. The caller tests a state byte against 4. With the byte set to either 4 or 5, the helper changes block 9 register `0x5D` from test value `0xAB` to `0x0B` for standard 1920 × 1080 and all tested 4:3 inputs, including the 1648 × 1236 lower-bandwidth control. The helper clears the upper four bits whenever the source width is at most the destination width. A larger input height alone leaves this result unchanged. This check covers the original MCM103 call and does not establish a hardware filter selector. [Execution results](MCM103-aspect-window.json)

### Timing and FIFO after scaler setup

The original MCM103 caller runs `0xFCC90` after the `0x5D` helper. In ten Square → Full executions there are 16 register writes before this state returns to the display task. Every write is outside block 9. Only one value differs across the modes. At `0x120DD0`, a horizontal frequency count above 7510 changes the timing value from `0xCA` to `0xEA` at the receiver register `0xCF006810` in the tested format. Controls at 7509, 7510 and 7511 confirm the cutoff. The simulated 2048 × 1536 timing crosses it. The prepared timings through 1920 × 1440 remain below it.

A later display state calls `0x0FFB54` at `0x13F90C`. The routine's firmware messages describe clock and horizontal total values. With the same supplied output measurement, all ten cases make the same 12 register writes. The next state calls `drv_PRESCALER_FIFOCheck` at `0x13F828`. With a normal status, it keeps the supplied output total of 3952. When the first read reports status 3 and the next reports 0, the code increments both lock counters and reduces the horizontal total by eight, to 3944. This identifies a timing retry after geometry setup. The timer, input clock, output total and FIFO status are synthetic. The test does not show which status the monitor would report at any higher input. It found no filter coefficient writes in the tested states. [Register write traces and controls](MCM103-aspect-window.json)

### Offline 1440-line Boost canvas test

The MCM103 Boost timing record at runtime `0x1F2270` matches the full MCM105 record byte for byte. It specifies 1080 active lines and vertical total fields of 1184 and 1185. I changed the active-height field in the emulator's copy of that record from 1080 to 1440 before the original selection routine ran. With a supplied 1920 × 1440 input at either 450 Hz or 480 Hz, the unmodified record programs a 3840 × 1080 scaler window and control byte `0xC1`. The altered record programs a 3840 × 1440 window and `0x81`. Both vertical total fields remain below the new active height. This isolates the firmware field that controls the geometry. A real 1440-line mode also needs a valid panel timing and a panel controller that accepts it. The physical receiver, panel link and pixels were outside the emulator. No firmware file or monitor was changed.

I then supplied a separate record to the firmware's panel timing getter in the emulator. For the 1920 × 1440 at 450 Hz input, the original code loaded a 3840 × 1440 internal image, a nominal 450 Hz rate and 1544–1545 total lines. For the 1920 × 1080 at 480 Hz control, it still loaded the original 3840 × 1080 record. The original timing table bytes were unchanged in both tests. The alternate record changes the geometry, vertical totals and nominal refresh fields. The panel link clock fields were not validated, and the test supplied synthetic link and FIFO responses. With the same horizontal total as stock Boost, the proposed 450 Hz mode would require about 22% more pixel timing bandwidth than the 1080-line Boost mode. Mapping 1440 distinct internal rows to 2160 physical rows also needs a panel operation other than uniform row doubling.

The stock UHD timing at 240 Hz and the stock Boost timing at 480 Hz both specify 568800 total line periods per second at 4416 clocks per line, using the nominal values of 2370 and 1185 lines. The proposed 1440-line mode at 450 Hz with 1544 total lines requires 694800 line periods per second. These are nominal rates calculated from the firmware table. The tested 1920 × 1440 DisplayPort input at 450 Hz is on a separate link, and does not measure panel-link capacity. The MCM103 DFR Ready and Display routines each pass a one-byte notification. These calls carry no image dimensions. A separate 1440-line mode still requires compatible timing and row selection at the panel controller.

The MCM103 panel power-up dispatch takes the UniVx1 transmitter branch with the original panel configuration selected for Square Full, Equivalent and Pixel by pixel. The offline check enters the dispatch at `0x143004` and follows the original instructions through `0x1434B4` to `0x123E38`. That routine references the `UniVx1Tx` diagnostic string. This is stronger evidence for the configured output path than the presence of a string alone. The result does not measure the physical link rate, lane count or protocol variant.

### LG Display patent drawings

Figures 17 and 18 show an example with a 2560 × 1440 input and an intermediate 3840 × 1080 image before gate-line doubling. Figures 19 and 20 show how four input lines can become three output lines. In the first group of four, the paired lines are 1 and 2 in an odd frame and 3 and 4 in an even frame. Figures 21 and 22 place the resizer in either the timing controller or the image supply unit. The drawings supply no horizontal pixel weights. They give a specific optical test for a 1440-line input: capture consecutive refreshes of a static pattern with distinct rows. A change in the row pattern between refreshes would distinguish temporal processing from a fixed spatial reduction. The ASUS firmware trace has established the 1080-line window, but not alternating row treatment. [LG Display patent, figures 17–22](https://patentimages.storage.googleapis.com/2d/0b/a9/4bac34d6975790/US12334021B2.pdf#page=14)

### Optical evidence

The [exact-pixel pattern](../scaler-test-pattern.html) displays isolated one-pixel vertical and horizontal lines at 1920 × 1080. Its 3840 × 2160 reference displays each line at exactly twice the width or height. Both cases must match the browser's full-screen viewport in device pixels.

The user supplied a macro photograph of the native 4K line and a second photograph in 1080p Boost. The native photo has two illuminated red-subpixel sites above background, one per panel column. The Boost photo has four, with two stronger central sites and a weaker response on each side. Sampling the same red-subpixel position in nine interior rows in the native photo and eight in the Boost photo reproduced that count. At each site, the median of the row-local 95th percentiles of red minus the larger of green and blue was `11, 233, 189, 3` in the reference crop and `-11, 207, 252, 249, 99, 1` in the Boost crop, ordered left to right. These are JPEG code-value differences. Some bright sites are clipped. The readings distinguish two columns from four, but cannot recover the scaler's tap weights. The Boost response is consistent with interpolation and does not match exact horizontal duplication. A dark-line or lower-exposure repeat can help identify the filter shape.

The repeat photograph, treated as a lower-exposure Boost capture, again resolves a response across four consecutive columns. In nine interior rows, the median green-channel 95th percentiles at the white-subpixel sites, in left-to-right order across the line, were `145, 239, 255, 255, 245, 143`. The two outer values are adjacent background sites. The two central sites are still clipped. The red-subpixel sites in the same columns also show the shoulders, with almost no clipped red samples. The four-column pattern is consistent with phase-centered linear interpolation, which would give two strong central samples and two weaker neighbors. The photo cannot distinguish it from other filters that produce the same shape. JPEG tone mapping and channel clipping prevent a reliable coefficient estimate.

The model-specific USB update procedure in the official MCM105 package calls for the monitor's on-screen reset before starting the update with the physical controls. The OneKey procedure describes retrying after a power cycle if the utility loses the monitor. Neither procedure documents an independent recovery route for a scaler that fails to boot. The official MCM103 package is available, but its availability does not establish that a failed custom build can be rolled back through USB. No experimental image was flashed. [ASUS firmware package](https://rog.asus.com/us/monitors/27-to-31-5-inches/rog-strix-oled-xg32ucwmg/helpdesk_bios/)

The MCM103 control labeled VividPixel has 11 levels, from 0 to 100. Its menu table at `0x17CFD8` associates both adjustment handlers with a return to image menu item 4. The menu renderer resolves this item to the English text “VividPixel”. Both handlers call `0x0CB7FC`, which sends the level to the sharpness setter at `0x0E727C`. In 22 offline executions, the setter wrote the sharpness field in blocks 0 to 7. At 50 it cleared the bits it controls. Across all levels it left block 9 untouched. This rules out direct control of the 480 Hz horizontal scaler through this setter. A change in the final picture from another processing stage remains possible. [Reproduction script](../../work/cont/vividpixel_trace.py)

Chimolog published two labeled close-ups of this exact model. One compares native 4K text with the dual-mode dot-by-dot setting. The other shows the 24.5-inch rescaled mode. Both use text with colored edges. Neither photograph identifies a full-screen Square → Full test with known source pixel values or measures the input refresh. They do not determine the 480 Hz horizontal filter. RTINGS separately reports that the XG32UCWMG and PG32UCDP look alike at 1080p. [Dot-by-dot close-up](https://chimolog.co/wp-content/uploads/2026/03/asus-xg32ucwmg-dual-4.webp) · [24.5-inch close-up](https://chimolog.co/wp-content/uploads/2026/03/asus-xg32ucwmg-dual-5.webp) · [Review method](https://chimolog.co/asus-xg32ucwmg/) · [RTINGS reviewer comment](https://www.rtings.com/monitor/tools/compare/asus-rog-swift-oled-pg32ucdp-vs-asus-rog-strix-oled-xg32ucwmg/49884/100486#discussions)

[ASUS user guide, section 3.7](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/XG32UCWMG_English.pdf#page=45) · [NVIDIA display API](https://docs.nvidia.com/nvapi/group__dispcontrol.html)
