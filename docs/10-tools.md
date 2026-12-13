# 10 – Tools and reproduction

## OSD switch

The [USB guide](install.md) covers the working MCM103 image. The menu
requires no PC tool. Use the [build and test commands](20-osd-toggle.md#reproduce-the-build)
to verify the file offline.

| Tool in `tools/firmware/` | Purpose |
|---|---|
| [build_osd.py](../tools/firmware/build_osd.py) | Build, verify or package the exact OSD firmware. |
| [check_mcm103_media.ps1](../tools/firmware/check_mcm103_media.ps1) | Check a USB drive on Windows. Use `-Build OSD` for the switch. |
| [replay_osd.py](../tools/firmware/replay_osd.py) | Test the menu, joystick, mode selection, display setup and checksum. |
| [replay_mcm103_control.py](../tools/firmware/replay_mcm103_control.py) | Test startup and mode reports in QEMU. Use `--osd` for the switch. |
| [replay_mcm103_media.py](../tools/firmware/replay_mcm103_media.py) | Test FAT32 file selection and the updater checks. Use `--osd` for the switch. |
| [replay_standby.py](../tools/firmware/replay_standby.py) | Test startup, wake inputs and USB staging in emu8051. Use `--osd` for the switch. |

## Pixel copying at 480 Hz

The following tools cover [the original UART experiment](17-boost-copy.md).
Only the first command in this table runs without a connected UART.
All commands start from the repository root.

| Command | Purpose |
|---|---|
| `python tools/check_copy.py` | Replay saved results without a monitor |
| `py -3.12 -I -B tools/boost_copy.py` | Read the setting on COM4 |
| `py -3.12 -I -B tools/boost_copy.py enable` | **Writes** block 9 register 24 in Boost |
| `py -3.12 -I -B tools/check_copy.py --live` | Show test patterns and read the counters |
| `py -3.12 -I -B tools/boost_copy.py restore` | **Writes** the factory value in Boost or native 4K at 240 Hz |

## Earlier experiments

The [offline review](11-boost-audit.md) and [column test](../tools/column-test.html)
need no serial connection. The earlier Windows bench uses Python 3 (`pip install pyserial`)
and PowerShell 7. These scripts expect the Leon2M console on a COM port.

> ⚠️ Scripts marked **WRITES** change live scaler registers. Some writes can take effect only after a later
> write. Readback and a refresh-rate change cannot guarantee restoration. A bad write can blank or garble the picture. Don't point
> them at unknown address ranges. In particular, never write to `0xD00x` blocks, which may feed OLED
> brightness/protection.

## Earlier bench setup

1. **Wire the console:** J29 pin 1 = RX, pin 3 = TX, pin 9/10 = GND, 3.3 V logic, 115200 8N1 (see
   [02](02-hardware-and-console.md)).
2. **Switch the monitor to Boost.** Set the PC to 1920 × 1080 @ 480 Hz. Keep the panel awake (disable the proximity
   sensor).
3. **Start the pattern server and page:**
   - Run `py tools/uart-bench/patsrv.py`.
   - On the monitor, open `http://127.0.0.1:8765/` and press F11. Leave it there.
4. **Sanity check:** `py tools/uart-bench/uart_rd.py 20` should print `{'20': '80'}` (stock) and three metric readings.

## Bench infrastructure

| File | Purpose |
|---|---|
| `patsrv.py` | Local pattern server (`/set`, `/state`, `/ack`, `/acked`, `/reload`), bound to 127.0.0.1 |
| `screen.html` | Full-screen pattern page driven by the server: `v`/`h`/`flat`, per-tenth `v0`–`v9`/`h0`–`h9`, acks after the frame is presented, remote reload |
| `patctl.py` | `show(o, a, b)`, `page_alive()`, `reload_page()` |
| `modebounce.ps1` | Re-runs the monitor's mode setup by switching the display 480 → 240 → saved Hz. Finds the monitor by EDID ID `AUSAA07` |
| `ddc.ps1` | DDC/CI VCP get/set/caps via dxva2, e.g. `ddc.ps1 get 0x87` (OSD Sharpness) |

## Read-only scripts

| Script | Usage | What it does |
|---|---|---|
| `uart_rd.py` | `uart_rd.py 20,24,F0` | Read block 9 registers + 3 metric samples |
| `uart_readregs.py` | `uart_readregs.py COM4 label` | Curated register capture |
| `uart_dumpranges.py` | `uart_dumpranges.py COM4 label` | Whole-block dumps for 4K-vs-Boost diffs |
| `uart_dump2.py` | `uart_dump2.py COM4 label` | D004 block + per-mode table dump |
| `uart_bankdump.py` | `uart_bankdump.py COM4 label` | All 11 bank-table entries × 0x100 registers |
| `uart_tick.py` | `uart_tick.py COM4 [passes]` | Which registers change by themselves (counters) |
| `uart_d004meter.py` | with `calib*.html` open | Use D004 as a light meter for clock-synced test patterns |
| `uart_bands.py` | `uart_bands.py COM4 [a/b] [rounds]` | V/H per screen tenth (is the blur uniform?) |
| `uart_histo.py` | `uart_histo.py COM4 step` | Flat-grey response of the D004 words |

## Experiment scripts (WRITES)

| Script | Usage | What it does |
|---|---|---|
| `uart_write.py` | `uart_write.py COM4 0xCF01F480 0x82` | One write with before/after readback |
| `uart_wdiag.py` | – | Write + rapid reads (does the firmware revert it?) |
| `uart_b9blind.py` | with `sweep.html` | Original blind single-bit sweep |
| `uart_b9sweep.py` | – | Early interactive sweep (spoken test numbers) |
| `uart_b9soft.py` | Historical test | A byte sweep cannot isolate paired registers. The revised loop also restores unheld bytes |
| `uart_wonly.py` | Historical test | Immediate readback cannot distinguish staged bytes from write-only registers |
| `uart_cmp.py` | `uart_cmp.py COM4 2 "20=80" "20=82,F0=01"` | Compare configurations: V/H on several contrast pairs under the same config (`CMP_PAIRS`, `CMP_SETTLE` env vars) |
| `uart_val20.py` | – | All 256 values of one register, scored against NN |
| `uart_modes.py`, `uart_modes2.py` | with `calib_modes.html` | Earlier clock-synced mode comparisons |

Config syntax for `uart_cmp.py`:
- `20=82` writes block 9 register `0x20`.
- `0.0B=0C` writes block 0 register `0x0B`.
- `D00301D4=20008000` writes an absolute address.

## Static analysis

| File | What it does |
|---|---|
| `scan_b9writes.py`, `scan_b9all.py` | List direct calls with literal selector 9. Set `FW_RUNTIME` to an MCM103 or MCM105 runtime or stock container. Requires Capstone. Use `scan_b9all.py 8 9` to separate broadcasts from block 9 |
| `tools/firmware/replay_banks.py` | Replay both stock startup sequences and synthetic controls under Unicorn |
| `tools/firmware/compare_scalers.py` | Compare direct writes, replay Set VCP 87h and check USB command tables in [four stock images](12-f0-and-access.md) |
| `tools/firmware/trace_offsets.py` | Trace the register argument of direct scaler reads and writes across [eight images](13-f0-limits.md) |
| `tools/f0_limits.py` | Test whether any sharpness value reproduces the six F0 readings and reconstruct the order of pending writes |
| `tools/firmware/nvtsc_img.py` | Parse and serialize `NVTSC_IMG` and recompute chunk sums. The reconstructed `flash-image` lacks device data. It cannot replace a U8 backup. |
| `tools/firmware/boost_firmware.py` | Build and verify the [offline candidate](18-boost-firmware.md). Checks the stock hash, both checksum types, allowed edits and final hashes. |
| `tools/firmware/package_candidates.py` | Reproduce the [prerelease archives](18-boost-firmware.md#experimental-prerelease) from two original ASUS ZIP files. |
| `tools/firmware/verify_boost_firmware.py` | Compare original and modified SPARC code across modes, channels and control values. |
| `tools/firmware/replay_leon2.py` | Compare eleven banks in QEMU with the original clock and logging functions. |
| `tools/firmware/replay_display.py` | Check MCM103 receiver, aspect, capture, scaler and output stages against the saved cases and non-Boost controls. |
| `tools/firmware/replay_update_sum.py` | Run the scaler checksum routine against stock, modified and damaged input. |
| `tools/firmware/replay_recovery.py` | Check the [USB shortcut](19-usb-recovery.md), display task order and USB device status under Unicorn. |
| `tools/firmware/check_usb_layout.py` | Read the hash and cluster map of a known candidate on Windows. Does not prepare media. |
| `tools/firmware/check_u8_backup.py` | Compare two independent U8 files and an optional restore readback. |
| `tools/firmware/export_disasm.py` | Regenerates the 19 annotated disassembly listings of the key routines |
| `tools/ghidra/` | Ghidra memory map, seeds, names and headless runner. See its [README](../tools/ghidra/README.md) |

## Test pages

Use [Check pixel copying](../tools/pixel-check.html) with the case closed.
It draws one line per half and estimates side light from a close-up.
See the [method and camera limits](17-boost-copy.md#check-after-reassembly).
The [column test](../tools/column-test.html) adds gray and red reference strips.

`sweep.html`, `vpat.html`, `htest.html`, `sbs.html`, `calib.html`, `calib_vh.html`, `calib_leak.html` and
`calib_modes.html` are the earlier static or clock-synced patterns. `screen.html` supersedes them for automated work.

## Earlier sharpness experiments

The original `0x82` setting gave a low black/white counter reading. The extra gray tests favoured `0x69` on
the counter metric. The [comparison](11-boost-audit.md) explains the limits of both results.
The working switch uses [register `0x24`](17-boost-copy.md) and leaves `0x20` alone.
