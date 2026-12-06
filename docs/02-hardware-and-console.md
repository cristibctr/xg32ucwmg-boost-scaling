# 02 – Hardware access and the UART debug console

> ⚠️ Opening the monitor voids the warranty and exposes mains-powered parts. Only connect **GND, TX and RX** at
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

16-bit fields are split: the low byte is at register R and the high byte at R+1 (address +4).

## Practical notes

- The panel must be **awake and displaying** for register reads to mean anything. A sleeping panel reads idle defaults.
  The monitor's proximity sensor was disabled in ASUS DisplayWidget so the panel stayed on while the monitor lay
  face-down on the bench.
- Taping the wires in place made the bench hands-free, so experiments could be fully automated.
- **Self-recovery without a power cycle.** Switching the PC's refresh rate 480 → 240 → 480 Hz
  ([`modebounce.ps1`](../tools/uart-bench/modebounce.ps1)) re-runs the firmware's mode selection and restores all
  geometry registers. Block 9 register `0x20` survives this; a power cycle resets everything.
- One cheap FT232RL adapter overheated and died mid-session. Its replacement worked fine. The board was unharmed,
  since only TX/RX/GND were ever connected.
