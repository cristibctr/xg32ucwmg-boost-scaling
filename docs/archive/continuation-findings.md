> **2026-11-14 protocol update:** See `live-register-access.md`. The shared service startup reaches a repeated call to the UART console parser. Original receive-ring, parser, read/write and reply code pass offline checks. A serial client is supplied. Physical UART access is not yet established. F1's transfer helper is a storage writer, not a proved MMIO writer.
>
> **2026-11-14 execution audit:** See `mode-selection-findings.md`. Original-code tests verify the long/short path decision and geometry transfers. The claim that block 9 filter registers retain hardware reset defaults is unproven: ModeSel preserves supplied nonzero markers. The panel timing table also is not a wire capture. The interpolation kernel remains unknown.

# Continuation findings (2026-11-13)

Continues `trace-status.md` and `resample-step-findings.md`. Static analysis of the checksum-verified MCM105 image only. No monitor access, no flashing, no binary changes. Scripts are in `work/cont/`.

**Status: the filter kernel is still not proven.** The search area is now much smaller, and there is one specific register candidate.

## 1. Horizontal expansion is done in the Novatek SoC, not in the T-CON

Panel timing table at main runtime `0x1F7FD8`, entry size `0x48`, decoded as 16-bit words:

| Entry | Htotal | Vtotal | Rate (0.1 Hz) | Active |
|---|---:|---:|---:|---|
| 0 | 4416 | 2370 | 2400 | 3840 x 2160 |
| 1 | 4416 | 2370 | 1200 | 3840 x 2160 |
| 2 | 4416 | 2370 | 600 | 3840 x 2160 |
| 3 (DFR) | 4416 | 1184/1185 | 4800 | 3840 x 1080 |

The 480 Hz entry keeps the 4K line format (4416 total, 3840 active) and halves the line count. The SoC therefore sends 3840 active columns per line to the T-CON. The T-CON only has to repeat rows. This agrees with the LG patent (gate-line doubling) and puts the horizontal 1920 to 3840 step, and its blur, in the scaler SoC.

Confidence: high for the table contents; the earlier emulation already showed that the DFR path selects entry 3.

## 2. The two "resample step setters" are the graphics-plane (OSD) scaler

Setters A/B (`0x109F5C`, `0x10BF2C`) and their parents write the `0xD003xxxx` block. The byte-matched MSI sister firmware shows what this block is: each plane has a memory base address and a pixel format of 8/16/32 bits per pixel, and is split at half panel width. That is a frame-buffer graphics blender, not the video path. This also explains why no caller was found.

Confidence: strong by analogy with the sister code and identical register layout. Not proven on ASUS bytes alone. These routines should be dropped as blur suspects.

## 3. Register block map (new)

The firmware has five banked accessor families. Tables are at main runtime `0x1F2408..0x1F2455`.

| Table | Blocks (index x 4 + `0xCF000000`) | Role | Evidence |
|---|---|---|---|
| `0x1F2410` | `2600 2700 2800 2900 2A00 5D00 2400 7F00 7D00 7D00 7E00` | Display/scaler blocks | Indices match the old NT68667 `0x1XX` page: `5B/5E` totals, `62-68` background window, `6F-75` active window, `91` FIFO control |
| `0x1F2446` | `1A00 .. 2100` (8) | Input capture blocks | Indices `2E-37` match NT68667 capture window registers |
| `0x1F2426`, `0x1F2436`, `0x1F2408` | `1AB0..`, `B000..`, `4E00..` | Not identified | |

Block index 8 in the display accessor is a broadcast: `write8` at `0xE8728` loops over table entries 0 to 7. Index 9 is `0x7D00` (the block the firmware strings call the pre-scaler).

## 4. Sharpness and the interpolation-control candidate

- The OSD sharpness path is `0x14BBBC` -> `0xEA308(blk = 8, level)`. It writes display-block register `0x20`: bit 6 enable, bit 4 select, bits 3-0 level. This is the same layout as NT68667 register `0x060` "Back-end Horizontal Sharpness" (bit 6 adaptive sharpness enable, bit 4 smooth/sharpness select, bits 3-0 16 steps).
- NT68667 register `0x064`, four registers later, is "Interpolation Control": bits 2-0 horizontal type (`000` advanced DSP 4-pixel, `001` bilinear, `010` duplicate), bits 4-3 vertical type.
- With the same offset, that is display-block register `0x24`. The complete image has exactly two writes to it:
  - `0x100598` in the output-path init `0x100524`: `write8(8, 0x24, 0)`, a broadcast to blocks 0 to 7, immediately followed by setting bit 7 of register `0x20`.
  - `0x101294` in `0x101118`: `write8(5, 0x24, 0)`.
- No other code writes register `0x24`. The mode-change code never touches it, also not for DFR.

**Hypothesis:** register `0x24` is the interpolation selector, the firmware sets it once to 0 (filtered "DSP" interpolation), and never selects pixel duplication. If so, the blur is a firmware choice of a hardware filter mode, and the hardware may have a duplicate mode.

Limits: there is no NT68575 register manual. The match is one register (`0x20`) plus position. Counter-evidence: block 5 gets `0x25 = 0x1A`, which does not fit NT68667 `0x065`. The value encoding on this chip is unknown. This is not a patch proposal.

## 5. No coefficient table in the image

`work/cont/coef_scan.py` searched the full container for runs of 8 or more tap groups (2 to 8 taps, 8-bit and 16-bit, signed and unsigned) with a constant sum. Only one unrelated dither-like pattern was found. The filter coefficients are therefore most likely fixed in hardware and selected by a mode register. A format this scan does not cover (for example packed 10-bit) is still possible.

## 6. Ruled out as the blur source

| Code | What it is |
|---|---|
| `0x10261C` ("First Ratio") | Display clock ratio tracking |
| `0xEAB20` | 3x3 colour matrix loader |
| `0xCF00EC00` page, `0xEA914`, `0xEA370`, `0xE9E90` | Four-window mixer: window select, enable, position, size |
| `0xCF00FC00`, `SetPostSharpnessMode` `0x146F4C` | Post-sharpness coefficient sets |
| `0x103C18` | Panel frequency/total limit checks |
| `0x12D694` | Histogram-based picture control |
| `0x1315F4` | Factory/debug command handler |
| "H Scaling" strings at container `0x2AC7F0` | HDMI AVI InfoFrame text in the input processor |

## 6a. Update 2 (same day)

**Register `0x24` hypothesis is weaker than stated in section 4.** The old-chip match crosses register pages. In NT68667, "sharpness" (`0x060`) and "interpolation control" (`0x064`) are on page 0. The display-block registers that match NT68667 (`5B`, `5E`, `62-75`, `91`) are on page `0x1XX`. On that page, `0x120` and `0x124` are read-only auto-position registers. So only one register (`0x20`) and an offset coincidence remain. The MSI sister firmware (NT68500) has the same SDK code. It writes `0x24 = 0` at exactly the same two places and nowhere else, so it gives no extra meaning.

**The 1920 -> 3840 step at 480 Hz is done by display block 9 (`0xCF000000 + 0x7D00 * 4`), not block 0.** Static reading of `drv_Scaler_ModeSel` (`0x103040`), channel 0:

- Short path (`0x103688`): taken if source width < destination width AND source height < destination height, for example 1080p to 2160p in 4K mode. Block 0 scales directly.
- Long path (`0x1030F8`): taken for 1920x1080 -> 3840x1080, because the height is not smaller. It copies block 0's timing and window registers into block 9, including input size `0x18/0x1A` = 1920x1080 and output width `0x68/0x75` = 3840. It then writes block 9's output size back into block 0's input size (`0x1A`, `0x18`). Block 0 then runs 3840 -> 3840, 1:1.

So 4K mode and 480 Hz mode use different scaler blocks. A complete list of constant writes to block 9 (`work/cont/blk9.py`) shows that only `0x103040` and two timing helpers (`0x102918`, `0x102BE0`) configure it. The broadcast write (block index 8) covers table entries 0-7 only, so block 9 never gets the `0x24 = 0` or `0x20` sharpness writes. Its filter registers stay at their hardware reset values. Bits that are changed on block 9: `0x50` (`0xE1`, then `0xC1`/`0x81`), `0x51`, `0x54 = 0`, `0x86 = 0`, `0x88 = 0x11`, `0x8D = 0`, `0x90` bits 6/5/3 cleared, `0x6E = 7`, `0xBE = 1`, `0xC4` bits 1-3 set and bit 0 cleared.

**External observation that matches a specific mechanism.** In a Linus Tech Tips review of the LG 32GS95UE (same LG panel/T-CON family), the reviewer reports that in 1080p mode each pixel looks "offset by half of a 4K pixel", and that in 480 Hz mode the offset is horizontal only. This matches 2-tap linear interpolation with zero phase at exactly 2x: even output columns copy source pixel k, and odd columns are a 50/50 mix of k and k+1. A 1-pixel line then becomes one full-brightness column plus two half-brightness columns, which looks like a half-pixel shift. The SDK's step formula `(src - 1) * 65536 / (dst - 1)` (found in the graphics-plane scaler) uses the same endpoint-aligned convention. A smooth multi-tap filter would spread wider instead. This is a lead, not proof.

**Cheap test the owner can do (no commands to the monitor):** At 1920x1080 480 Hz, show a single-pixel white vertical line on black. Take a macro photo of the subpixels.
- 1 bright column + 2 half-bright columns: zero-phase linear interpolation (mechanism above).
- 2 equal bright columns: the horizontal path is already integer; look elsewhere.
- Wider gradual spread or dark ringing: multi-tap filter.

**LG 32GS95UE firmware:** LG offers no direct firmware file. Updates come through OnScreen Control (Windows package `Win_OSC_9.54.Zip`, about 364 MB). The firmware may be inside it. Not downloaded; this needs the owner's approval first.

**LG OnScreen Control 9.54, checked:** I downloaded the package from LG's own server. Source: `https://gscs-b2c.lge.com/downloadFile?fileId=IWpH2YJAPcRwljddKiHQ`, 372,417,032 bytes, SHA-256 `07D863B6912E35C3B8913EC3AFEB7498656F7FC49F6126FC0E3E173A5DA2E95E`, kept in `work/lg-osc/download/`. I unpacked it statically: zip -> InstallShield setup overlay (`work/cont/is_overlay.py`) -> `data1.cab`/`data2.cab` (zlib chunks, `work/cont/is_inflate.py`). Nothing was run. It contains no monitor firmware: no `NVTSC_IMG` container, no Novatek or scaler strings, no `LW315` panel ID. "32GS95UE" appears only in the app's list of supported models. OnScreen Control evidently downloads firmware from LG online, for each model, when an update is offered. The LG image is therefore not available offline, and this comparison cannot be done. The unpacked intermediates were deleted; only the original zip is kept.

**ASUS question:** drafted in `outputs/asus-support-question.md`.

## 7. Still open

1. Which display block does 1920 to 3840 at 480 Hz (block 0 at `0x2600`, or the `0x7D00` block). `drv_Scaler_ModeSel` takes its long path for 1920x1080 -> 3840x1080 because the height is not smaller, and that path programs block 9. Note that register `0x59` bit 7 is free-run mute in the old map, not a pre-scaler enable.
2. Whether register `0x24` really is the interpolation selector on this chip, and its encoding.

## 8. Best next step

Test register `0x24` on the live monitor without flashing. `0x1315F4` is a factory/debug command handler and calls a generic transfer routine at `0x145AC4`. If a DDC/CI factory command gives register read/write, a volatile write of block 0 register `0x24` (lost at power-off) would prove or disprove the hypothesis in minutes. This needs the command protocol to be traced first, and it sends commands to the monitor, so it needs the owner's approval.
## MCM103 filter checks, 2026-12-03

The two writes to register index `0x24` identified below do not reach block 9 in the stock MCM103 code. Earlier tests place the 1920-to-3840 width change in that block for the supplied Boost geometry. The meaning of `0x24` on this chip is still unknown.

| MCM103 routine | Offline input | Blocks that received the write to `0x24` |
|---|---|---|
| Output initialization, `0xFD498` | Synthetic configuration | 0 through 7 |
| Timing preset routine, `0xFE08C` | 1920 × 1080 at 60 Hz | 5 |
| Same routine | 1920 × 1080 at 480 Hz | 5, after the preset lookup selected its fallback |

The tests ran from each routine's entry through the candidate write. All three kept the marker in block 9. The 480 Hz case supplies the timing directly to the second routine. It does not show that live Boost calls that routine.

**Clear Pixel Edge is a separate lead.** The stock Image menu maps item 11 to that label. With the Boost flag set and other test state at its default emulator values, the menu check permits the item. The on and off actions toggle saved-setting bit 19 at offset `0x7C` and pass the new value to `0xBCE44`. That routine conditionally reads and changes one bit through separate transfer helpers. The panel settings routine can apply the saved value or force the feature off under other conditions. The trace establishes the control path. The destination chip, its live state during the photos, and its effect on horizontal blur remain unverified. ASUS describes the feature as a correction for color fringes on text and fine lines. [ASUS product announcement](https://press.asus.com/news/press-releases/asus-rog-strix-oled-xg32u-gaming-monitors/)

Reproduce the offline checks with `python work/cont/boost_filter_candidates.py`. The script uses the verified MCM103 main image, synthetic memory, and the original register accessors. It does not communicate with the display.

