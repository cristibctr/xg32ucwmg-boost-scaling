# ASUS XG32UCWMG scaling investigation update

4 December 2026 · Stock firmware MCM103 · DisplayPort

The goal is sharp 2× horizontal scaling from a 1920 × 1080 input at 480 Hz, with no change to the resolution that games render. This update adds the live and offline checks made after the 3 December handoff.

## What the monitor displayed

Both optical runs used Boost, full-width aspect control and Clear Pixel Edge off. Windows reported a 240 Hz input in both. The ASUS reported 240.00 Hz and returned `0x6929` for the Boost status query.

| Input | Test stripe | Optical result |
|---|---|---|
| 1920 × 1080 at 239.989 Hz | One red source column | Four evenly spaced red subpixel columns. The outer two were dimmer. |
| 3840 × 1080 at 240.000 Hz | Two red source columns | Two bright columns. There were no distinct peaks where neighboring red columns would be. |

Photo 1 is the narrow run. Photo 2 is the wide run. The same count appeared in three vertical regions of each original JPEG. The brightest pixels clip, so the photos cannot give exact blending weights. Photo 3 shows a notification squeezed horizontally, as expected from the 32:9 input filling a 16:9 panel. NVIDIA reported 3840 columns on the wire and a 3840-to-3840 viewport in the wide trial. Its source-desktop field still reported 1920, while Windows reported a 3840-wide desktop.

The wide mode used 4000 × 1214 total timing and a 1165.44 MHz pixel clock. The earlier wide 480 Hz trial with those totals failed to lock. Shorter blanking at 480 Hz remains untested. The wide-mode experiment is a diagnostic. The intended fix keeps the physical input at 1920 × 1080.

The temporary Windows timing override was removed. The NVIDIA driver cache was reset and checked against the factory DisplayID block. The ASUS was restored to 3840 × 2160 at about 240 Hz with Boost off.

## Read-only Boost status

Across 62 monitor-control queries, 60 replied in both modes. The two signal-frequency codes changed. The only other change was ASUS VCP `0xFD` from `0x6829` to `0x6929`. It returned to `0x6829` when Boost was turned off.

The MCM103 reply code copies bit 30 of the monitor RAM word at `0xA8035D68` into bit 8 of the reply. The stock toggle changes that flag and panel-mode selection reads it. This reports the requested Boost setting. It does not read active scaler registers. Original reply instructions reproduced the measured values offline with synthetic RAM and a stubbed helper.

## Scaler code checks

- **Setup for the photographed inputs.** Fill and Square → Full gave the same ordered writes for both widths. The stock code requested the same nominal 480 Hz internal panel profile in both cases. This was an emulator result. The physical panel refresh was not measured. ModeSel wrote 57 values per case. Only the two bytes of block 9's input width changed. The 3840-column canvas stayed the same. Register `0x51` received integer `7680 / output width`. Its hardware function is unknown.
- **Display startup.** The extended startup path reached its return after 6,249 display-register writes per run for two panel profiles and two starting register patterns. It made no direct reads or writes in block 9's range. The same 4,096 bytes went to a separate data port in all cases. These bytes were the stock brightness-curve tables.
- **Boost mode switch.** The emulated panel transition prepared two one-byte transfers to the same panel-control field, with a delay request between them. The low two bits went from 3 to 2 on enable and from 1 to 0 on disable. The tested routine returned without writing block 9. Panel status, transfer and timing behavior were simulated.
- **Detected input.** For 1920 at 480, 1920 at 240, and 3840 at 240, the stock code classified the supplied DisplayPort timing, configured input capture, ran ModeSel and its follow-up, and ran output setup and two FIFO check cases. These were connected code slices with supplied receiver and timing state. They were not a continuous simulation of the physical link.

### Detected-input comparison

| Change | Register-write differences in the traced code |
|---|---|
| 1920 → 3840 columns at 240 Hz | Six input-capture writes and the two bytes of the block 9 input width. The capture writes contained the input width and a value equal to one quarter of it. |
| 240 → 480 Hz at 1920 columns | One write in output setup, outside block 9. Its hardware function remains open. All block 9 writes matched. |

Markers in block 9 registers `0x20` and `0x24` survived all three detected-input runs. The tests found no filter selector. The tested paths are consistent with a filter that uses a chip default or receives settings elsewhere. The next code lead is to find any other writers to the scaler register range, including code that accesses it indirectly. No monitor control or firmware writes were made during these code checks.

## Recovery and evidence

The original handoff still contains the stock firmware comparison, timing trials and recovery analysis. Recovery after a failed scaler boot remains unverified. No custom firmware was flashed.

- Original handoff and reports are under `<local>/Codex/2026-11-08/investigation-handoff-asus-xg32ucwmg-integer-scaling/`. Start with `SESSION-HANDOFF.md`.
- Live VCP and timing logs are under `<local>/Codex/2026-12-04/let/work/`. See `vcp-normal-first.txt`, `vcp-boost-full.txt`, `vcp-normal-repeat.txt`, `stripe-narrow-long-mode.txt`, and `stripe-wide-long-mode.txt`.
- The JPEG originals are the three attachments named `1-Photo-1.jpg`, `2-Photo-2.jpg`, and `3-Photo-3.jpg` in the monitor investigation chat.
- The new trace scripts and detailed register log are under `<local>/ChatGPT/OLED Monitor/work/`. Reproduce the latest comparison with `python work/trace_detected_input.py work/detected-input-trace.json` from the monitor workspace.
