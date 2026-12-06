# Separate-axis control trace

2026-11-14. **In the tested long path, horizontal resizing changes the input-width writes but no other register-write values. Register `0x50` bit 6 follows a different descriptor comparison.** The hardware filter is still unidentified.

Original MCM105 function `drv_Scaler_ModeSel`, runtime `0x103040`, executed without instruction changes. RAM, timing descriptors and MMIO were synthetic. Only logging and clock getter/setter functions were replaced. No commands were sent to the monitor.

## Horizontal-size comparison

All six cases use destination 3840×1080 and source height 1080. Source widths are 640, 960, 1280, 1920, 2560 and 3840. All take the long block 9 path.

The complete ordered MMIO write sequence was compared with the 3840×1080 → 3840×1080 case. Each case makes 57 writes. The addresses and access sizes match at every position.

Only these write values differ:

| Physical address | Block 9 register | Difference |
|---|---|---|
| `0xCF01F468` | `0x1A` | Low byte of source width |
| `0xCF01F46C` | `0x1B` | High byte of source width |

The 1280- and 2560-wide cases share the baseline's zero low byte, so only the high-byte write differs. In the other resized cases, both bytes differ.

All other MMIO write values and mocked clock requests match the 1:1 case. This includes both the initial and final writes to register `0x50`.

This rules out a width-dependent filter-mode or coefficient write **inside this tested function path**. It does not rule out a fixed filter selected earlier, a filter that the hardware derives from geometry, or control by a caller, another processor or ROM.

The fixtures retain the emulator's fixed timing totals and clocks. They are controlled software inputs, not six validated physical display modes.

## Exact predicate for register `0x50`

At `0x103104..0x103138`, the code compares source descriptor halfword `+0x12` with destination halfword `+0x0C`. The final write at `0x10363C` depends on that equality:

```c
// Assembly-derived local behavior, not original ASUS source.
// Applies to the channel-0 long path under test.
write8(9, 0x50,
       source_halfword_12 == destination_halfword_0C ? 0x81 : 0xC1);
```

Destination `+0x0C` is the previously traced destination-height field. The exact meaning of source `+0x12` is not established here. It must not be silently replaced with source height `+0x0E`.

Three tests keep the ordinary geometry at 1920×1080 → 3840×1080 and vary only source field `+0x12`:

| Source `+0x12` | Destination height | Register `0x50` write sequence |
|---|---|---|
| 1079 | 1080 | `E1`, then `C1` |
| 1080 | 1080 | `E1`, then `81` |
| 1081 | 1080 | `E1`, then `C1` |

These deliberately independent descriptor fields test the predicate. They do not represent valid video modes. The difference is bit 6; its hardware meaning is unknown. The predicate provides no evidence that this bit selects horizontal nearest-neighbor scaling.

## Evidence

`axis-control-comparison.json` records all six full-sequence comparisons and three independent-field checks. `axis-control-predicate.asm` contains the original comparison and final-write code. Reproduce with `python work/cont/compare_axis_controls.py`.

The existing MCM103/MCM105 comparison also passes after adding the optional descriptor-field override to the shared emulator. Its ordinary inputs retain the prior default.

The remaining requirement is to connect a hardware control or coefficient set to actual pixel interpolation. This trace identifies local control dependencies; it does not establish a register value that fixes the blur.
