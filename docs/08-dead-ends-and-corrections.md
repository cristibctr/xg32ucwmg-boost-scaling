# 08 – Dead ends and corrections

Hypotheses that looked promising and turned out wrong. They're kept here so nobody has to repeat them.

| Hypothesis | Why it looked right | Why it's wrong |
|---|---|---|
| **The Leon2S "resampler"** (`0xA0042C14`, 256-word table streamed to `0xD0013F68`) is the horizontal filter | A large table, a streaming loop, called from video code | It's the **HDR10+ dynamic tone-mapping engine**. Its caller gates on the HDR10+ OUI bytes `90-84-8B`, and the defaults are the nine ST 2094-40 percentiles (1, 5, 10, 25, 50, 75, 90, 95, 99). The blur is universal, including SDR, so it can't live on an HDR-gated path. A Leon2S link-base error (`0xA0060000` vs the real `0xA0040000`) also confused early notes |
| **The D003 resample step** (`0x7FF7` = (1920−1) << 16 / (3840−1), endpoint-aligned) sets the 2× filter | The firmware computes exactly this step for Boost | The live D003 steps read `0x10000` (1:1) in both modes, halving them changed nothing, and the measured blur has constant phase, not endpoint-aligned drift. D003 holds idle graphics-layer scalers |
| **D004 is a programmable polyphase scaler** whose coefficients change with mode | Its registers differed between the 4K and Boost dumps, and it has index/data ports | The differing words are **live counters/sums** (they tick every second). It's an image-statistics engine, probably feeding ABL/burn-in protection. The static coefficient loader is dead code. A planned "zero the coefficients" test was **cancelled** as a panel-safety risk |
| **Block 9 `0x54`** is the per-mode filter control | It differed in the first two dumps | All four alternatives failed the hold check at 23:59:05. That test produced no valid picture comparisons |
| **`0x20 = 0x82` is nearest-neighbour** | Hard 0/255 lines gave a near-zero reading | Soft-gray results differ by contrast. The test did not prove duplication |
| **`0x25` (`0x3A` = 58) is the sharpener's edge threshold** | The medium-contrast pair (56) sat right at it | The three multi-bit settings failed. The single-bit tests give a hold mask of `0x2F`. Its role remains unknown |
| **A change in both V and H rules out interpolation** | A horizontal filter should preserve a flat row | The counter can change with orientation and with uniform gray. The [position test](17-boost-copy.md) shows a sharp switch at `24=02` |
| **Copy the NT68667 address directly** | The older Novatek chip has a duplication mode | Its offset `0x64` is output height here. On the NT68575 the measured copy response occurs at `0x24` |
| **A DDC/CI factory command** can read/write scaler registers | Rich factory `F1` command set | Every handler is bounded to storage regions, and none can form an MMIO address |
| **The debug header has no RX** | Probing pins 4/8 showed a dead-flat 3.65 V | Pins 4/8 are supply rails. **Pin 1** is RX. Command execution, not echo, is the test |
| **0xD0–0xD7 (`0x30`/`0xC0`) are the ¾ blend weights** | 0x30 = 48/64 and 0xC0 = 192/256 are both ¾ | Shared initial values do not identify their purpose. The bytes changed during the sweep. See [11](11-boost-audit.md) |
| **Sharpen afterwards to recover NN** | The best `0x20` values hit V/H ≈ 1.00 on some pairs | A fixed linear filter cannot invert this model. A [phase-dependent inverse](06-root-cause.md) exists in exact arithmetic. No available control implements it in these tests |

## Corrections from the USB tests

The warning screen appears before the drive check. Its appearance cannot
confirm file acceptance. Its disappearance cannot confirm success. The
[working OSD row](22-osd-hardware.md) after the restart distinguishes the
new firmware from stock MCM103. The stock reinstall remains inconclusive.
The [normal no-video shortcut](19-usb-recovery.md) requires the main program.

## Approaches ruled out by the owner

- Sending 3840 × 1080 from the GPU, i.e. having the GPU do the horizontal doubling. It also doesn't lock at 480 Hz.
- Running 4K 240 Hz with GPU integer scaling.

Both defeat the purpose (a 1080p input at 480 Hz), so they weren't treated as fixes.
