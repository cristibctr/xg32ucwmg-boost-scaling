# 04 – Register map (what is known)

There's no public NT68575 datasheet or register map. Everything below comes from firmware tracing plus live reads and
writes on one unit. Full raw dumps are in [`data/register-dumps/`](../data/register-dumps/).

## Scaler window banks

All banks share the same "window" register layout (sizes at the same offsets, `0x20` control, etc.). In Boost mode:

| Bank | Base | Role in Boost |
|---|---|---|
| `0x7D00` (**block 9**; table indices 8 and 9 both map here) | `0xCF01F400` | **The 2× horizontal scaler.** In 1080 × 1920 (`0x18`/`0x1A`), out 1080 × 3840 (`0x64`/`0x68`, `0x71`/`0x75`) |
| `0x2600` (block 0) | `0xCF009800` | 3840 × 1080 post-stage after block 9. Regs `0x00`–`0x0B` are global statistics/"ruler" configuration |
| `0x2A00` | `0xCF00A800` | 3840 × 1080 stage |
| `0x2700`, `0x2900` | `0xCF009C00`, `0xCF00A400` | Small windows (OSD-like) |
| `0x2400`, `0x2800`, `0x5D00`, `0x7F00`, `0x7E00` | – | Idle, 4K defaults |

Dumps:
- [`banks_boost.txt`](../data/register-dumps/banks_boost.txt) holds all banks in Boost.
- [`banks_sharp0.txt`](../data/register-dumps/banks_sharp0.txt) and
  [`banks_sharp100.txt`](../data/register-dumps/banks_sharp100.txt) are the same with OSD Sharpness at 0 and 100.

## Block 9 (`0xCF01F400`): 4K vs Boost

Registers that change between 4K 240 Hz (1:1) and Boost (2× H) — full diff in
[`regs_diff_4k_vs_boost.txt`](../data/register-dumps/regs_diff_4k_vs_boost.txt):

| Reg | 4K | Boost | Meaning |
|---|---|---|---|
| `0x1A/0x1B` | `0x0F00` | `0x0780` | input width 3840 → 1920 |
| `0x54` | `0x90` | `0x80` | mode control, firmware-enforced every loop |
| `0x61` | `0x16` | `0x12` | |
| `0x8E` | `0x0D` | `0x0C` | latches a bad state if bit 7 is set |
| `0x5E`, `0x82` | | +`0x10` | |
| `0xB0/0xB1` | `0x1E0` | `0xF0` | |
| `0x84/0x85` | `0x859` | `0xC6` | |

The registers you'd suspect of being the filter (`0x20`, `0x24`, block 0 `0x91`) are **identical** in both modes. The
firmware doesn't pick a different filter for Boost.

## Block 9 registers, by behaviour (from the full bit sweeps)

| Reg | Finding |
|---|---|
| `0x00`–`0x17`, `0x1E`–`0x1F`, `0x30`–`0x37`, `0x3E`–`0x4A` | Locked (writes don't hold) |
| `0x18`–`0x1B` | Input height/width |
| `0x1C`/`0x1D` b0, `0x38`–`0x3D`, `0x4F` | Writable, no effect |
| **`0x20`** | **Enhancement/peaking control** (stock `0x80`). Written only once at init (`0x1005AC`), so writes persist until power-off. See below |
| `0x21`–`0x23` | Don't hold |
| `0x24` b0/b1, `0x26` b7 | Affect both V and H lines → 2-D enhancement, not the interpolator |
| `0x25` = `0x3A`, `0x27` = `0x33` | Writable low bits, no effect. No firmware writes them |
| `0x28`–`0x2F` | Writable, no effect |
| `0x40` b7 | Picture mute (blank) |
| `0x4B` b0 | Changes the statistics reading (127 M), not the kernel |
| `0x4E` | Read-only status flag (sticks at `0x80` after some writes, clears on power cycle) |
| `0x54`, `0x62`, `0x6F`, `0x83`, `0xBE` | **Firmware-enforced**: rewritten by the mode-select code (`0x1029FC`–`0x103930`) within ~100 ms |
| `0x62`–`0x76` | Output size/step/crop (zoom and crop the image) |
| `0x6E` b0, `0x8F` b1–b3, `0x99` b7 | Blank the picture |
| `0x8E` (bit 7), `0xA1` b0, `0xC6` b4 | Latch a broken state (recovered by a refresh-rate bounce) |
| `0xD0`–`0xD7` = `30 00 01 C0 00 30 00 C0` | **Read-only**, identical in *every* bank → block ID/capability constants, not writable taps |
| `0xDC`–`0xDF` | Live per-bank status/counters |
| **`0xF0` b0** | Switches the `0x20` enhancement stage off/around (with it set, `0x20 = 0x80` and `0x82` give identical output). Not NN |
| Everything else, `0xD0`–`0xFF` | Either no effect, or doesn't hold and has no effect even as a write-only strobe |

**No register in `0x00`–`0xFF` selects nearest-neighbour.**

## Register `0x20` (`0xCF01F480`)

Stock value `0x80`. Selected results (V/H, where 1.00 means unblended):

| Value | 120/136 | 100/156 | 60/196 | 40/216 | V at 0/255 |
|---|---|---|---|---|---|
| `0x80` stock | 0.815 | 0.461 | 0.946 | 0.735 | 105 M (blended) |
| **`0x82`** | 0.819 | 0.788 | 0.695 | 1.699 (overshoot) | **0.9 M (crisp)** |
| `0x9E` (best overall score) | 0.998 | 0.870 | 0.993 | off | – |
| `0x99` | 1.001 | 0.806 | 0.971 | off | – |

- **`0x82` is the practical pick.** Bit 1 enables an edge-adaptive sharpener: hard edges (contrast 255) come out
  perfectly pure, medium edges are partly sharpened, and faint detail (contrast 16) is unchanged.
- Bits 2, 3 and 5 also sharpen, with overshoot (V/H > 1).
- Clearing bit 7 shifts the H reference, so it acts on both directions.
- All 256 values were tested ([`val20_out.txt`](../data/sweeps/val20_out.txt)). None reaches V/H = 1.00 on all pairs.
  This is a sharpening stage *after* the bilinear stretch.

## OSD Sharpness (DDC/CI VCP `0x87`, 0–100)

The OSD Sharpness setting drives register `0x20` in banks `0x2600`/`0x2700`/`0x2A00` (after the stretch). **It never
touches block 9.**

| OSD value | 0 | 10 | 25 | 40 | **50** | 60 | 75 | 90 | 100 |
|---|---|---|---|---|---|---|---|---|---|
| Reg `0x20` | `DF` | `DC` | `D9` | `D3` | **`80` (off)** | `C3` | `C6` | `CC` | `CF` |

Below 50 it softens; above 50 it sharpens. Either way it works on the already-blended 3840-wide image.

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
