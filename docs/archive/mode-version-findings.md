# Scaling control in MCM103 and MCM105

2026-11-14. **Both versions use the same mode-selection instruction sequence after verified address changes. Five original-code executions produce identical MMIO write sequences.** The interpolation kernel remains unknown.

No monitor commands, firmware changes or live register writes were made.

## Function comparison

| Item | MCM103 | MCM105 |
|---|---|---|
| `drv_Scaler_ModeSel` runtime entry | `0x0FFFB4` | `0x103040` |
| Compared function length | 1852 bytes | 1852 bytes |
| Instruction words | 463 | 463 |
| Branch requiring both dimensions to increase | `0x100064` | `0x1030F0` |
| Branch word | `2A800166` | `2A800166` |

Only eight words differ in the function:

- Six words form addresses of three log strings. The strings are byte-identical.
- Two words call arithmetic helpers at different addresses. The first helper's 92 bytes match exactly. The second helper's 852 bytes differ only in two words that form a lookup-table address. Its 256-byte lookup table matches exactly.

No geometry comparison, register index, mask, immediate register value or local branch changes within this function. The JSON file lists every differing word; both assembly listings are supplied.

## Original-code execution

The established ModeSel emulator ran each release's own firmware bytes, memory-copy code, arithmetic code and register accessors. Only the logger and clock getter/setter were replaced. Descriptors, RAM and initial MMIO values were synthetic.

For MCM103, the emulator's entry and hook address recognizers were moved to that release's addresses. No firmware instruction was changed. Counterfactual branch changes were disabled.

| Source → destination | Path in both releases | MMIO writes per release |
|---|---|---|
| 1920×1080 → 3840×1080 | Block 9, then block 0 | 57 |
| 1920×1080 → 3840×2160 | Direct block 0 path | 3 |
| 3840×2160 → 3840×2160 | Block 9 path | 57 |
| 2560×1440 → 3840×2160 | Direct block 0 path | 3 |
| 3840×1080 → 3840×1080 | Block 9 path | 57 |

For each row, the complete ordered `(address, size, value)` write sequence matches. Clock requests and the resulting block 9 control values also match. The FHD-to-3840×1080 case executes 2982 instructions in each release.

This is stronger than finding the same function name or similar code. It shows that this routine does not change its tested scaling-control behavior between the releases.

The user confirmed that MCM103 is installed. This comparison covers the mode-selection function only. A change elsewhere in the firmware could still affect scaling. The hardware interpolation kernel remains unknown.

## Other processor images

A separate scan covers the shared service image at runtime `0xA0028000` and the candidate input-processor image at `0xA0060000`. It searches aligned direct calls to the known main scaler helpers and bounded SETHI/immediate address constructions.

It found no direct calls to those helpers and no direct candidate addresses in block 9's `0xCF01F400..0xCF01F7FF` range. Seven `0x7C00` high-part candidates were inspected; each forms a mask value `0x7FFE` or `0x7FFF`, rather than bank offset `0x7D00`.

The scan does not resolve computed indexes, copied tables, indirect calls, other CPU architectures or ROM. It narrows this search; it cannot prove that no other processor can change the scaler.

## Evidence and next step

- `mode-version-comparison.json`: all eight word changes, equal strings, helper checks and five execution results.
- `MCM103-mode-selection.asm` and `MCM105-mode-selection.asm`: original function bytes and disassembly.
- `cross-image-scaler-search.json`: bounded scan results and scope.
- Reproduce with `python work/cont/compare_mode_versions.py` and `python work/cont/scan_scaler_other_cpus.py`. The emulator requires Capstone and Unicorn; its dependency path follows the existing workspace layout.

The exact code that selects and programs the geometry stage is identified. The remaining requirement is the hardware filter selector or coefficient behavior. A verified register map or live register evidence is still needed to connect a specific control value to nearest-neighbor versus filtered output.
## Panel timing and panel update data, 3 December 2026

The owner confirmed that Clear Pixel Edge was off when the blur was visible on MCM103.

The complete 288-byte panel timing table is identical in MCM103 and MCM105. It starts at main runtime offsets `0x1F2198` and `0x1F7FD8`, respectively. Its SHA-256 is `f7d11f5156276b92dc4bcba040740465f854f5bcf490a41d2c5013a4821d0976`. The match includes the entire 480 Hz entry.

The two functions that tell the panel to enter Boost also use the same bit operations and transfer arguments. The Ready function is at `0xBCFE4` in MCM103 and `0xBF2C8` in MCM105. The Display function is at `0xBD034` and `0xBF318`. Four instruction words differ per function. They form relocated log-string addresses and calls to the logging and transfer helpers. This comparison covers the two functions up to their returns. It does not cover every caller or the panel's response.

The panel updater reads its initial 32 bytes from RAM in both releases. In the MCM105 data-transfer branch at `0xC0DE4`, it adds an offset to the same buffer base and copies the requested bytes into the transfer buffer. The source of that RAM data remains open. The extracted packages have no separately named LG T-CON image. The updater alone gives no evidence that either release replaces the panel's scaling code.

### Follow-up on the source of the panel data

The initialized-data partition at flash address `0x222000` contains a matching block at partition offsets `0x1130` in MCM103 and `0x12A0` in MCM105. The corresponding offsets in the original USB files are `0x42B30` and `0x42CC0`. From those positions, 5,912 bytes compare equal. Their SHA-256 is `66e4bf2b478c78fb263f9ffded4f2b263f5a3f0786a8bf13cbd6696166e5053b`. This is the size of the span compared. The amount transferred on a physical unit is unknown.

The address match uses the related controller's initialized-data base of `0xA8024000`. Two independent checks support this mapping on ASUS. The model name at partition offset zero is at the address passed to a string reader. In MCM105, the two 13-byte display-identity fields at offsets `0x29D8` and `0x29E8` align with the firmware's copies of those fields. With this mapping, the original updater in each release reads the first 32 bytes from the block and constructs the same 38-byte first transfer in emulated RAM. Execution stopped before the transfer. Neither the purpose of the block nor its live installation is established.

### Follow-up on scaler initialization

MCM103 has two direct callers of the output initializer at `0xFD498`. The test ran the caller at `0x1553DC` through return and the caller at `0x1557CC` through the return from that initializer. Each received the panel configuration built by the stock firmware from synthetic Square Full and Square Pixel by pixel settings. The resulting internal sizes were 3840 × 1080 and 3840 × 2160. The first caller made 443 writes in the observed display-register range. The second made 1,746 up to the stopping point. Neither wrote to block 9 in either case. The tests use synthetic timing, memory, and timer state and do not resolve other setup paths or measure pixels.

Run `python work/cont/stock_boost_startup.py` from the workspace root to repeat the checks. The script also checks both packages for data in the alternate boot-table area.

## Panel timing on two other ASUS monitors, 3 December 2026

| Model | Scaler named in firmware | Firmware inspected | Active panel size in the high-refresh profile |
| --- | --- | --- | --- |
| XG32UCWMG, LG WOLED | NT68575 | MCM103 and MCM105 | 3840 × 1080 |
| PG32UCDP, LG WOLED | NT68581 | MCM106 | 3840 × 1080 |
| XG27UCGR (Gen2), Fast IPS | NT68507A | MCM102 | 1920 × 1080 |

An XG27UCGR owner photographed a pixel pattern at 1080p 480 Hz with MCM301. It shows integer scaling. The firmware available for this comparison was MCM102. The photo and the firmware trace thus describe different releases. [Owner's test](https://www.reddit.com/r/integer_scaling/comments/1y1ausa/asus_rog_xg27ucg_gen2_xg27ucgr_test/) · [ASUS product specifications](https://rog.asus.com/monitors/27-to-31-5-inches/rog-strix-xg27ucg-gen2-xg27ucgr/)

The XG27UCGR ZIP matched the ASUS SHA-256 `bb3c46267ac29cb8771c20a91b526fb1ca8d1abccfdfeb276c783e1168b0c0d2`. The two 72-byte timing profiles start at main runtime offsets `0x202468` and `0x2024B0`. In an offline emulator, the original panel setup function at `0x12A2FC` called the stock table getter. With each profile selected in turn, the setup function replaced preset values in the active width and height fields with 3840 × 2160 and 1920 × 1080. This test establishes the size selected by the code. It does not measure the panel connection. [ASUS XG27UCGR firmware](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG27UCGR/ASUS_XG27UCGR_MCM102.zip?model=XG27UCGR)

The PG32UCDP ZIP matched the ASUS SHA-256 `41fa14dfa74afe7407bbbc1925171d74c8c9003ebf16914723c23cffe7b5d5f8`. Its four 48-byte profiles start at main runtime offset `0x1C3C40`. The selector at `0xCC214` copies the selected profile. The consumer at `0x13E364` copies its height and width into the panel state. The fourth profile selects 3840 × 1080. [ASUS PG32UCDP firmware](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/PG32UCDP/ASUS_PG32UCDP_MCM106.zip?model=PG32UCDP)

The four XG32UCWMG profiles all use 3840 active columns. No public specification found for the reported LG module `LW315AQK-ESG1-YJ1` establishes a 1920-column internal mode at 480 Hz. The IPS example therefore supplies no verified alternate timing for this module. The firmware question is whether the NT68575 can copy each source column twice within the existing 3840-column output. The filter and its control are still unknown.
