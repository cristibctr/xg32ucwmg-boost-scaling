# Wide-input Boost trials, 3 December 2026 (session 2)

The goal was to fix the horizontal blur at 1920 × 1080 and 480 Hz. **It is not fixed.** This file records why. As in the handoff, input timing, firmware behavior and physical pixels are kept separate. No firmware was flashed and no scaler register was written. Contact with the monitor was limited to reversible timing changes from Windows and DDC/CI reads.

## Idea

In stock Boost, block 9 takes a 1920-column input and stretches it to 3840 columns. If the GPU sent 3840 × 1080 with each column already doubled, block 9 would have nothing to stretch. The same-chip search found no documented duplication setting, so this route needed no firmware change. [Same-chip search](same-chip-search-2026-12-03.md)

## Firmware behavior (emulation, MCM103)

The emulator ran the stock `drv_Scaler_ModeSel` path with a 3840 × 1080 input. The timing was 4000 × 1214 total at 2330.88 MHz (480.000 Hz). Script: [wide_input_trace.py](../../work/cont/wide_input_trace.py). Raw output: [wide-input-trace.json](wide-input-trace.json).

| Aspect setting | 1920 × 1080 input | 3840 × 1080 input |
| --- | --- | --- |
| Fill (aspect 0, 1 and 2) | 480 Hz panel. Block 9 **1920 → 3840**, control `0x81` | 480 Hz panel. Block 9 **3840 → 3840**, control `0x81` |
| Square → Full | Same as Fill | Same as Fill |
| Square → Equivalent | 1920 → 3840 | 3840 → 3840 × 540, control `0xC1` (not useful) |
| Square → Pixel by pixel | 240 Hz panel timing, 1920 → 1920 | 240 Hz panel timing, 3840 → 3840 |

The block 9 input width (register `0x1A`) is the only programmed difference between the blurred mode and a pass-through. With a 3840-column input, the stock code requests no horizontal resampling at 480 Hz. This is emulation only. It shows what the code requests, not what the panel displays.

## Live input timing tests

Setup:
- DisplayPort, 4 HBR3 lanes at 8.10 Gbit/s, NVIDIA GPU, Boost identity `AUSAA07`.
- The aspect setting was not read this session. The handoff records Square → Full. In emulation, Fill and Square → Full treat a 3840 input the same way.
- The GPU reported the outgoing timing. The monitor reported its own field rate (VCP `AE`).
- Probe source: [wide_boost_trial.cpp](../../work/cont/wide_boost_trial.cpp). It uses NVIDIA timing trials with a watchdog that reverts the timing and restores the saved color format.

NVIDIA's trial API refused every timing that was not in the EDID (`NVAPI_ERROR`, for example 3840 × 1080 at 200 Hz, 971.20 MHz). So the 3840 × 1080 timings were added with a temporary Windows EDID override on the Boost identity only:
- Block: [wide-3840x1080-displayid.bin](../../work/cont/wide-3840x1080-displayid.bin), SHA-256 `9F4662C6…5231286B7`.
- Built by: [make_wide_displayid.py](../../work/cont/make_wide_displayid.py).
- Installed and removed by: [wide_override.ps1](../../work/cont/wide_override.ps1).

| Input timing | Format | Result |
| --- | --- | --- |
| 3840 × 1080, 4000 × 1214, **1165.44 MHz, 240.000 Hz** | RGB 10 bpc | **Locked.** NVIDIA scanout 3840 × 1080. Windows desktop 3840 × 1080. The monitor reported **240.00 Hz**. Gains read back 100/96/100. [Log](../../work/cont/wide-3840x1080-240-edid-trial.txt) |
| 3840 × 1080, 4000 × 1214, **2330.88 MHz, 480.000 Hz** | RGB 10 bpc | **Dropped.** The ASUS left the desktop within 500 ms, on both runs. The trial was reverted and the monitor reattached at 1080p 480. [Run 1](../../work/cont/wide-3840x1080-480-edid-trial.txt) · [Run 2](../../work/cont/wide-3840x1080-480-edid-trial-2.txt) |
| Same, 480.000 Hz | YCbCr 4:2:2, 8 bpc | **Dropped** within 500 ms. The color format was restored to RGB 10 bpc afterwards. [Log](../../work/cont/wide-3840x1080-480-yuv422-trial.txt) |
| 3840 × 1080 at 270, 290 and 360 Hz (aspect code 4) | | **Not tested.** The second override was installed, but the NVIDIA driver kept serving the first one, so these timings never reached the mode list. [Transcript](../../work/cont/wide-override2-admin-278ce7c4-9312-481c-98fc-09dfa833ac1f.txt) |

DDC/CI reads sometimes failed (`0xc0262585`) right after a drop or a mode change. Later reads succeeded.

## What limits it

- Factory 4K works at **2332.00 MHz** (3840 × 2160, 4000 × 2429 total). Boost dropped at 2330.88 MHz in both RGB and 4:2:2. The similar pixel clocks weaken a simple cable bandwidth explanation. The tests did not establish the compressed payload or the receiver configuration in both modes.
- Boost accepted some timings and rejected others. The measured rates depend on the input width and blanking.
  - The highest verified Boost inputs are 1920 × 1440 at 450 Hz (2000 × 1490 total, **1341 MHz**) and the factory 1080p 480 (**1324 MHz**).
  - At 453 Hz (**1350 MHz**) NVIDIA returned an error. From 455 Hz (**1356 MHz**) upward the monitor dropped.
  - Today 3840 columns locked at **1165 MHz** and dropped at **2331 MHz**.
  - Together these are consistent with an acceptance limit near 1.34–1.35 GHz in Boost. For 3840 columns the limit was not bracketed, because the ladder never loaded.
  - The failing stage remains unknown.
- **A 3840 × 1080 input at 480 Hz needs about 2.0 GHz even with minimal blanking.** That is far above the 1.34–1.35 GHz seen with 1920-wide inputs. At 3840 columns only 2331 MHz was tried, and it dropped. Tighter blanking at about 2.0 GHz was not tried.
- If the 1.34 GHz figure did apply to 3840 columns, a 3840 × 1080 input could reach roughly 276 Hz with today's totals, or roughly 300 Hz with reduced blanking. These figures are arithmetic and were not tested.
- **None of this applies to the owner's goal.** The goal is a 1920 × 1080 input, and block 9 always stretches that.
- **The GPU cannot make up for it with a 1920-column signal.** If the signal stays 1920 wide, block 9 still interpolates it. A GPU pre-filter can sharpen the result but cannot recreate doubled columns.

## Physical pixels

No photos were taken of any wide-input mode. Two things are unverified:
- Whether 3840 × 1080 at 240 Hz in Boost actually displays sharp columns.
- Which panel timing Boost uses for that input. The emulation covered the 480 Hz input timing only.

## Remaining routes (owner's decision)

| Route | Status |
| --- | --- |
| Modify firmware so Boost accepts a 2.33 GHz 3840 × 1080 input, or so block 9 duplicates columns | Needs a custom flash. The owner's recovery requirement is still unmet, so this was not attempted. Neither the acceptance check nor a duplication filter has been located in code. |
| HDMI input | Untested live. It needs a cable change, and the same Boost limit may apply. |
| 4K 240 Hz with NVIDIA integer scaling | Works with the stock firmware. The owner's native 4K photo shows the monitor passes single columns through unblurred, and the GPU does the 2 × 2 duplication. A 1080p integer-scaled image was not photographed. Limited to 240 Hz. |
| 3840 × 1080 Boost input below the limit (about 240–300 Hz) | 240 Hz locked. Sharpness was not measured. Above 240 Hz it was not tested. At 240 Hz it gains nothing over the 4K route. |

## Cleanup, verified at 16:54

- `EDID_OVERRIDE` is absent on the Boost identity.
- Removing the override and restarting the monitor node did **not** make the NVIDIA driver drop the round-1 block. It kept serving that copy (EDID source 4), and Windows kept listing 3840 × 1080 at 480 Hz (drops) and at 240 Hz (locks).
- One elevated restart of the NVIDIA display adapter fixed this at 16:53:38 ([script](../../work/cont/restart_nvidia_adapter.ps1), [transcript](../../work/cont/restart-nvidia-adapter-admin-db36ddb9-8982-4fbe-85b3-c97ed87019a0.txt)). Before running it, the GPU had only desktop apps on it.
- State after the restart:
  - Driver EDID is source 0 (default) with the factory DisplayID block.
  - The registry cache block hash is `F5753005…B2D69592043`.
  - No 3840 × 1080 modes are listed.
  - Scanout is 1920 × 1080 at 480.001 Hz (2080 × 1326, 1323.88 MHz), RGB 10 bpc, user color policy. The monitor reported 479.90 Hz. Gains are 100/96/100.
  - Both monitors are attached. The ASUS is primary at 1920 × 1080. The LG is in portrait at 1440 × 2560 on the left.
- Windows GDI display names change after hotplugs and adapter restarts (the ASUS was `\\.\DISPLAY2`, then `DISPLAY1`, now `DISPLAY29`). The probe resolves the ASUS by device ID.
