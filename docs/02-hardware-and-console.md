# 02 – Hardware access and the UART debug console

This is the original bench setup. The [OSD switch](install.md) uses the
external USB port. Installation and normal use require no internal connection.

> ⚠️ [ASUS warns against opening the monitor](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/XG32UCWMG_English.pdf#page=6)
> due to shock risk. The bench setup used **GND, TX and RX** at
> **3.3 V logic**. Never connect the adapter's VCC/5 V pin to the board.

## The main board

Main board `4H.6KF01.A00`. The SPI flash is an XMC `XM25QH128C` (16 MB). The NT68575 sits under a heatsink.

There are two debug headers. Only one of them is useful:

- **`JT1` (6 pins)** belongs to the proximity (ToF) sensor MCU. Its UART prints `TOF START!!`, and that's all.
- **`J29` (14 pins, 2 × 7)** is the scaler's debug header.

### J29 pinout (determined with a scope and by command execution, not by silkscreen)

| Pin | Function |
|---|---|
| 1 | **Leon2M console RX** (into the scaler) |
| 3 | **Leon2M console TX** (prints the `NT68500 Leon2M` boot banner and runtime messages) |
| 7 | Leon2S console TX (`Welcome to User's Command Line Debug`) |
| 9, 10 | GND |
| 4, 8 | ~3.6 V supply rails. **Do not connect.** |

Settings: **115200 baud, 8N1**, 3.3 V logic.

![J29 pinout](../photos/teardown/12-j29-uart-pinout-annotated.png)

The annotation uses the board's silkscreen numbering: ▼ marks pin 1, odd pins run down the right-hand column and even
pins down the left (top view). Check GND with a meter before connecting anything.

The pinout took several attempts:
- A first conclusion that "RX isn't broken out" was wrong; the RX pin was simply pin 1.
- The definitive test is executing a command, not seeing an echo. Partial echoes through coupling misled earlier
  attempts.

## The console

The Leon2M firmware ships with its debug console enabled. There's no password or unlock. Typing a command and
pressing Enter (CR, `0x0D`) executes it. The prompt is `MDBG >>`. The console also spams mode-change messages, but they
don't block commands.

Command table (firmware `0x1F1034`): `mem`, `wmem`, `mdw`, `mww`, `ReadStackApi`, `dump`, `ldc`, `typec`, `help`, `AT`,
`DDRStress`, `ATTIMING`, `i2cScanMode`, `region`.

The two used here:

```
mdw 0xCF01F480 1        read 1 32-bit word (address is aligned down to 4)
                        -> prints the 16-byte row header, the word in its column, then "mdw OK."
wmem 0xCF01F480 0x82    write a 32-bit word (no range check, no readback, must be 4-aligned)
                        -> "wmem OK."
```

The console runs on the Leon2M CPU, which can address the scaler register space directly (`0xCF0xxxxx`, `0xD003xxxx`,
`0xD004xxxx`).

## Scaler register addressing

The scaler's registers are byte-wide. Each occupies one 32-bit word:

```
MMIO address = 0xCF000000 | ((bank + reg) << 2)
```

Bank table (firmware `0x1F2410`): `2600 2700 2800 2900 2A00 5D00 2400 7F00 7D00 7D00 7E00`. "Block 9" is bank
`0x7D00`, i.e. base `0xCF01F400`, so block 9 register `0x20` is at `0xCF01F480`.

For a 16-bit field the low byte is at R and the high byte is at R+1 (address +4).
An immediate read can miss a pending low byte. The firmware write helpers also handle selector 8 as a
broadcast to banks 0 through 7. See the [replay and log review](11-boost-audit.md).

## Teardown photos

Serial-number and barcode labels have been blurred, and all photo metadata stripped.

**Inside the monitor, back cover removed.** The main board sits under the steel shield (top). The panel's timing
controller board and its flat cables are at the bottom.

![Assembled](../photos/teardown/01-assembled-internal-layout.jpg)

**Main board `4H.6KF01.A00`, top side.**
- The NT68575 scaler is under the large heatsink, with NANYA DRAM (`NT6AN128T32AV`) beside it.
- The video inputs (DisplayPort + 2 × HDMI) and the USB/audio ports are on the right edge.
- The panel cable connectors (`J6`, `J7`) are on the left edge.
- The **J29** debug header is just left of the heatsink.

![Top, full](../photos/teardown/02-mainboard-top-full.jpg)

| | |
|---|---|
| ![J29 and heatsink](../photos/teardown/03-mainboard-top-j29-heatsink.jpg) J29 header, panel connectors, scaler heatsink, `JT1` (bottom) | ![Power](../photos/teardown/04-mainboard-top-power.jpg) Power section (top-left of the board) |
| ![SoC, DDR, video I/O](../photos/teardown/05-mainboard-top-soc-ddr-video-io.jpg) Scaler, DRAM, DP/HDMI inputs | ![USB, audio](../photos/teardown/06-mainboard-top-usb-audio-io.jpg) USB ports, audio jack, ASUS Aura lighting controller (`U42`), internal connectors |

**Bottom side.** The XMC SPI flash (`U8`, 16 MB) holding the firmware is on this side. J29's pads are labelled 1/2
… 13/14 here too, with test points TP254–TP263 next to them.

| | |
|---|---|
| ![Bottom, full](../photos/teardown/07-mainboard-bottom-full.jpg) Whole bottom side, in the chassis | ![J29 pads](../photos/teardown/08-mainboard-bottom-j29-pads.jpg) J29 pads from below |
| ![SPI flash](../photos/teardown/09-mainboard-bottom-spi-flash.jpg) XMC SPI flash `U8` | ![J17 / J18](../photos/teardown/10-mainboard-bottom-j17-j18.jpg) Internal connectors J17/J18 |
| ![Bottom left](../photos/teardown/11-mainboard-bottom-left.jpg) Bottom, left part | |

## Practical notes

- The panel must be **awake and displaying** for register reads to mean anything. A sleeping panel reads idle defaults.
  The monitor's proximity sensor was disabled in ASUS DisplayWidget so the panel stayed on while the monitor lay
  face-down on the bench.
- Taping the wires in place made the bench hands-free, so experiments could be fully automated.
- **Recovery observations.** Switching the PC's refresh rate 480 → 240 → 480 Hz
  ([`modebounce.ps1`](../tools/uart-bench/modebounce.ps1)) re-runs mode selection. Block 9 register `0x20`
  survived the switch. A return to the original counter reading cannot verify every register.
- One cheap FT232RL adapter overheated and died mid-session. Its replacement worked fine. The board was unharmed,
  since only TX/RX/GND were ever connected.
