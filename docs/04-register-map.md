# 04 – Register map (what is known)

There's no public NT68575 datasheet or register map. Everything below comes from firmware tracing plus live reads and
writes on one unit. Full raw dumps are in [`data/register-dumps/`](../data/register-dumps/).

## Scaler window banks

All banks share the same "window" register layout (sizes at the same offsets, `0x20` control, etc.). In Boost mode:

| Bank | Base | Role in Boost |
|---|---|---|
| `0x7D00` (**block 9**, selector 9) | `0xCF01F400` | **The 2× horizontal scaler.** In 1080 × 1920 (`0x18`/`0x1A`), out 1080 × 3840 (`0x64`/`0x68`, `0x71`/`0x75`) |
| `0x2600` (block 0) | `0xCF009800` | 3840 × 1080 post-stage after block 9. Regs `0x00`–`0x0B` are global statistics/"ruler" configuration |
| `0x2A00` | `0xCF00A800` | 3840 × 1080 stage |
| `0x2700`, `0x2900` | `0xCF009C00`, `0xCF00A400` | Small windows (OSD-like) |
| `0x2400`, `0x2800`, `0x5D00`, `0x7F00`, `0x7E00` | – | Idle, 4K defaults |

Selector 8 broadcasts byte, masked and word writes to banks 0 through 7, even though its table entry
matches selector 9. See [the two stock replays](11-boost-audit.md).

Dumps
- [`banks_boost.txt`](../data/register-dumps/banks_boost.txt) holds all banks in Boost.
- [`banks_sharp0.txt`](../data/register-dumps/banks_sharp0.txt) and
  [`banks_sharp100.txt`](../data/register-dumps/banks_sharp100.txt) are the same with OSD Sharpness at 0 and 100.

## Block 9 (`0xCF01F400`): 4K vs Boost

Registers that change between 4K 240 Hz (1:1) and Boost (2× H) — full diff in
[`regs_diff_4k_vs_boost.txt`](../data/register-dumps/regs_diff_4k_vs_boost.txt):

| Reg | 4K | Boost | Meaning |
|---|---|---|---|
| `0x1A/0x1B` | `0x0F00` | `0x0780` | input width 3840 → 1920 |
| `0x54` | `0x90` | `0x80` | mode control. A later Boost dump also shows `0x90` |
| `0x61` | `0x16` | `0x12` | |
| `0x8E` | `0x0D` | `0x0C` | restore failed during the sweep |
| `0x5E`, `0x82` | | +`0x10` | |
| `0xB0/0xB1` | `0x1E0` | `0xF0` | |
| `0x84/0x85` | `0x859` | `0xC6` | |

The early dumps show the same values for `0x20`, `0x24` and block 0 `0x91` in both modes.
These bytes alone cannot identify the filter.

## Block 9 registers by observed behaviour

A failed hold check describes the immediate read. Some writes appeared later. The [log review](11-boost-audit.md)
lists missing tests and explains the changed geometry.

| Reg | Finding |
|---|---|
| `0x00`–`0x17`, `0x1E`–`0x1F`, `0x30`–`0x37`, `0x3E`–`0x3F`, `0x41`–`0x4A` | No immediate hold in completed rows |
| `0x18`–`0x1B` | Input height/width |
| `0x1C`/`0x1D` b0, `0x38`–`0x3D`, `0x4F` | Writable, no effect |
| **`0x20`** | **Enhancement control** (stock `0x80`). The init call at `0x1005AC` targets banks 0 through 7 |
| `0x21`–`0x23` | Don't hold |
| **`0x24`** | **`02` gives the [pixel copy response](17-boost-copy.md) with `20=80`. Factory value `00` blends columns.** |
| `0x24` b0, `0x26` b7 | Both line orientations changed. The functions remain uncertain |
| `0x25` = `0x3A`, `0x27` = `0x33` | Immediate hold masks `0x2F` and `0x7F`. No clear effect on the faint line pattern |
| `0x28`–`0x2F` | Writable, no effect |
| `0x40` b7 | Picture mute (blank) |
| `0x4B` b0 | Changes the statistics reading (127 M), not the kernel |
| `0x4E` | Bit 7 appeared in the end check after eight failed hold checks |
| `0x54`, `0x62`, `0x6F`, `0x83`, `0xBE` | Some tests failed or reverted. `0x62` and `0x6F` are low bytes of word writes. Both changed later |
| `0x62`–`0x76` | Output size/step/crop (zoom and crop the image) |
| `0x6E` b0, `0x8F` b1–b3, `0x99` b7 | Gave zero in some tests. The later comparison did not reproduce this for `8F=82` or `8F=88` |
| `0x8E`, `0xA1` b0, `0xC6` b4 | Restore failures or drift. The 0x8E failure occurred on the first attempt after other fields changed |
| `0xD0`–`0xD7` = `30 00 01 C0 00 30 00 C0` | Shared initial values. D1, D2, D4 and D6 accepted all eight bit changes. D0, D3, D5 and D7 changed later |
| `0xDC`–`0xDF` | Live per-bank status/counters |
| **`0xF0` b0** | Selects the [programmed horizontal mapping](16-boost-position.md). All-zero pairs with F0=01 raised a FIFO flag at 8E |
| `0xF1` | Unknown. 40 and 80 gave similar readings to 00 at the 2× step |
| `0xF2` and `0xF6` pairs | Starting horizontal step in each section. 8000 fits half a source column per output column |
| `0xF4` and `0xF8` pairs | Change in step within each section. See the [position model](16-boost-position.md) |
| `0xFA` pair | Boundary between the two sections. 0040 and 0080 fit 512 and 1024 output columns |

Block 9 register `0x24` is at `0xCF01F490`. The [UART change](17-boost-copy.md)
on stock firmware stayed active in 4K and when Boost resumed. The
[OSD patch](20-osd-toggle.md) clears a value of `02` on a change away from
the target dimensions.

## Register `0x20` (`0xCF01F480`)

Stock value `0x80`. These ratios use the 23:36:54 comparison for gray levels and the 00:58:50 comparison
for black/white. A ratio of 1.00 means matching counters.

| Value | 120/136 | 100/156 | 60/196 | 40/216 | V at 0/255 |
|---|---|---|---|---|---|
| `0x80` stock | 0.815 | 0.461 | 0.948 | 0.736 | 105 M |
| `0x82` | 0.820 | 0.786 | 0.696 | 1.698 | 0.9 M |
| `0x69` | 0.874 | 0.906 | 0.998 | 1.013 | – |
| `0x9E` (best original score) | 0.997 | 0.871 | 0.992 | 2.160 | – |
| `0x99` | 1.006 | 0.805 | 0.968 | 1.372 | – |

The original black/white test favoured `0x82`. The expanded gray test favoured `0x69` on the counter metric.
The [audit](11-boost-audit.md) also identifies `0xA0` as a useful control. The position of this stage relative
to the stretch remains unknown.

## OSD Sharpness (DDC/CI VCP `0x87`, 0–100)

The OSD Sharpness setting drives register `0x20` in banks `0x2600`/`0x2700`/`0x2A00` (after the stretch). **It never
touches block 9.**

| OSD value | 0 | 10 | 25 | 40 | **50** | 60 | 75 | 90 | 100 |
|---|---|---|---|---|---|---|---|---|---|
| Reg `0x20` | `DF` | `DC` | `D9` | `D3` | **`80` (off)** | `C3` | `C6` | `CC` | `CF` |

Below 50 it softens. Above 50 it sharpens. It works on the 3840-column image after scaling.

## Other blocks

- **`0xD003xxxx`.** Graphics-layer scalers (`0xD0030100`/`0200`/`0300`, `0xD0038xxx`):
  - `+0x04` control, `+0x10` pixel-format mode, `+0x18` sizes, `+0xD0`/`+0xD4` H/V step.
  - The firmware's 1920→3840 step value (`0x7FF7`) is written here. The live step reads `0x10000` (1:1) in both modes,
    and halving it changes nothing, so this block isn't in the video path.
  - Dump: [`d003_channels_boost.txt`](../data/register-dumps/d003_channels_boost.txt).
- **`0xD004xxxx`.** Image-statistics engine:
  - `0x40`/`0x44`/`0xD0` are content sums, `0xA0`/`0xB0` count once per second, `0xC8` increments by `0x10000` per read.
  - Unity-gain curves (`0x0400`, Q10) and `0x1717171A` thresholds.
  - Very likely feeds ABL/burn-in protection. **Read-only use only.**
