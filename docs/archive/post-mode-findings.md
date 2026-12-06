# Control after scaler mode selection

2026-11-14. Original-code execution with synthetic state. No monitor access.

**New result:** the real caller supplies the expected geometry to ModeSel and to the next helper. That helper changes register `0x5D`. The interpolation kernel remains unknown.

## Call path verified

The original caller fragment `0x143434..0x143534` ran without replacing its descriptor copies, port-code mapping, ModeSel or the next helper:

1. Copy 60 bytes from channel record `+0x06` into a source timing descriptor.
2. Copy 40 bytes from channel record `+0x48` into a destination window descriptor.
3. Call `0x103040` at `0x1434C0`.
4. Copy the descriptors again.
5. Call `0x10377C` at `0x14352C`.

With a supplied channel-0 record for 1920×1080 → 3840×1080, both calls receive those dimensions. ModeSel runs its long path and programs block 9, as in the prior test.

This closes the gap between isolated ModeSel arguments and its real caller's descriptor layout. It does **not** prove how the full workflow prepares that record on a live monitor. Execution starts inside the workflow, after its earlier state checks.

## Exact next-helper behaviour

Function `0x10377C..0x103860` selects block 9 for channel 0; other channel values select their own block. It then performs this operation:

```c
if (source_width > destination_width &&
    source_height > destination_height && flag == 1)
    register_5D |= 0xF0;
else
    register_5D &= 0x0F;
```

The caller supplies `flag = (RAM[0xA8036E56] > 4)`. The meaning of that RAM field and the register bits is not established.

The register address for block 9 is `0xCF01F574`. Its lower four bits are preserved. There is no filter-tap or sample-phase calculation in this helper. Its unknown bit meanings mean that it cannot yet be excluded from image processing.

## Twelve execution checks

All cases start register `0x5D` at `0xAB` and execute the original caller fragment and both original helpers. Each geometry was checked with flag 0 and flag 1:

| Source → destination | Flag 0 result | Flag 1 result |
|---|---|---|
| 1920×1080 → 3840×1080 | `0x0B` | `0x0B` |
| 1920×1080 → 3840×2160 | `0x0B` | `0x0B` |
| 3840×1080 → 3840×1080 | `0x0B` | `0x0B` |
| 3840×2160 → 1920×1080 | `0x0B` | `0xFB` |
| 3840×1080 → 1920×1080 | `0x0B` | `0x0B` |
| 1920×2160 → 1920×1080 | `0x0B` | `0x0B` |

The code therefore applies the upper-bit setting only when **both** axes shrink and the flag equals 1. The tested 480 Hz target geometry clears the upper bits for either flag value.

Block 9 registers `0x20` and `0x24` retained their supplied markers `0x5A` and `0xA5` through the complete fragment, including the follow-up helper.

## Evidence and limits

- [Execution results](post-mode-emulation.json): twelve cases, call arguments and all observed MMIO writes.
- [Caller assembly](mode-callsite.asm) and [helper assembly](post-mode-helper.asm).
- [Assembly-derived C excerpt](post-mode-control.c).
- Reproduction: `python work/cont/verify_post_mode.py`.

Mocks remain limited to logging and clock getter/setter functions. The SPARC JMPL workaround is unchanged. State, port type `0x51`, timing values and MMIO are synthetic. No pixels or panel electronics are simulated.

The next unresolved step is the meaning and initialization of the horizontal processing registers, including any fixed hardware defaults. Neither these tests nor the earlier branch test identify the filter that causes blur.
