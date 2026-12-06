# Scaling mode selection: original-code execution

2026-11-14. Continues `continuation-findings.md`. No monitor commands, firmware flashing or hardware changes.

**The exact branch that selects the extra processing stage is verified. The pixel interpolation kernel is still unknown.**

## Verified code

Main-runtime function `0x103040`, named `drv_Scaler_ModeSel` by its log string, is called at `0x1434C0` in the display-mode workflow. The workflow supplies a source timing descriptor and a destination window descriptor.

For channel 0, these instructions select the short path:

| Runtime address | Operation |
|---|---|
| `0x1030D0..0x1030DC` | Compare source width at source `+0x0C` with destination width at destination `+0x04`; width must be smaller |
| `0x1030E4..0x1030EC` | Compare source height at source `+0x0E` with destination height at destination `+0x0C` |
| `0x1030F0` | `BCS,a 0x103688`: take short path only if source height is smaller |
| `0x1030F8` | Start the long path otherwise |

The assembly-derived decision is:

```c
if (source_width < destination_width &&
    source_height < destination_height) {
    // Short path at 0x103688: configure block 0 directly.
} else {
    // Long path at 0x1030F8: configure block 9, then block 0.
}
```

This is control code, not an implementation of a pixel filter.

## Execution results

The original function, register accessors, memcpy and arithmetic helpers ran in Unicorn. Only logging and clock getter/setter functions were replaced. All timing descriptors, prior geometry registers and MMIO were synthetic.

| Source | Destination | Short path | Block 9 programmed |
|---|---|---|---|
| 1920×1080 | 3840×1080 | No | Yes |
| 1920×1080 | 3840×2160 | Yes | No |
| 3840×2160 | 3840×2160 | No | Yes |
| 2560×1440 | 3840×2160 | Yes | No |
| 3840×1080 | 3840×1080 | No | Yes |

For the first case, the code copies these geometry values into block 9:

- Register `0x1A`: 1920; register `0x18`: 1080.
- Registers `0x68` and `0x75`: 3840; registers `0x64` and `0x71`: 1080.
- It then sets block 0 register `0x1A` to 3840 and register `0x18` to 1080.

This verifies the register transfer described in the continuation notes. It supports block 9 as the horizontal expansion stage for the supplied geometry. The native 1:1 cases also take this path, so entering the long path alone is not proof that interpolation occurs.

The first case executes 2,982 instructions, including 58 register-accessor entries. It sets block 9 control registers `0x50=0x81`, `0x51=2`, `0x54=0`, `0x6E=7`, `0x86=0`, `0x88=0x11`, `0x8D=0`, and `0xC4=0x0E`, with the supplied synthetic state. It also clears selected bits of `0x90`. The register meanings are not established by these values.

## Register `0x24`: a needed correction

Each test starts block 9 register `0x20` at `0x5A` and register `0x24` at `0xA5`. Both markers survive the complete original function.

Therefore, ModeSel does not select an interpolation mode through these two registers. The stronger earlier claim that they remain at hardware reset defaults is not proven. An earlier initializer, another processor, ROM, or prior mode state could set them. The test does not establish that `0x24` is an interpolation selector at all.

## Counterfactual branch test

In emulator RAM only, changing the instruction at `0x1030F0` from `2A800166` (`BCS,a`) to `28800166` (`BLEU,a`) permits equal heights. Three checks show:

- 1920×1080 → 3840×1080 then takes the short block 0 path.
- 1920×1080 → 3840×2160 still takes the short path.
- 3840×1080 → 3840×1080 still takes the long path because its width is equal.

This isolates the exact instruction that controls this routing difference. **It is not a monitor fix.** No patched firmware file was made. Block 0's filter, bandwidth limits and equal-height operation at 480 Hz remain unverified. Passing these CPU tests says nothing about the resulting picture or stability on hardware.

## What remains

The DFR timing table and earlier selection emulation establish the firmware's 3840×1080 target. They are not a measurement of the panel interface. These new tests establish conditional execution with supplied descriptors; they do not capture a live 480 Hz call.

Completion still requires identification of the active horizontal filter selector, phase or coefficients, or primary hardware evidence that the filter is fixed. We have not found that code or established a firmware fix.

Evidence: [full execution results](mode-select-emulation.json), [original assembly](drv_Scaler_ModeSel.asm). Reproduction script: `work/cont/emulate_mode_select.py`. It requires the existing runtime image, `work/emulate_geometry.py` for register IDs, and Unicorn 2.1.4 under `work/python-libs`.
