The firmware path that selects the internal 480 Hz geometry is now traced and checked with synthetic CPU execution. The interpolation filter that causes horizontal blur is not yet identified.

Two exact resample-step setters have now been found and checked with 12 synthetic CPU runs. They use `(source size - 1) * 65536 / (destination size - 1)`. Their use during FHD480 remains unconfirmed; their parent routines may be unused library code. See [resample-step-findings.md](resample-step-findings.md) for addresses, register writes, evidence, and limits.

The source is the checksum-verified official MCM105 USB image. The source-image SHA-256 is `7173f87be6504ded275a1c6bcfe906a78c0da4a211351604f1eca48114a4d13f`.

**Container and code map**

The `NVTSC_IMG` container has a 32-byte global header. Each payload has a 32-byte header. Its first three big-endian words are destination flash address, payload size, and a byte-sum checksum. All 16 payload sums match their stored checksum modulo 65536. All 15 MCM103 payload sums also match; that file has 17,536 bytes of final FF padding.

MCM105 main-program sections are contiguous in destination flash: `0x246000`, size `0x1F0000`, followed by `0x436000`, size `0x15580`. Removing the intervening container header gives the reconstructed main runtime file. Runtime address zero corresponds to destination flash `0x246000`. This map is supported by matching absolute string addresses and absolute code jumps.

For this main program:

- Runtime `[0, 0x1F0000)` maps to original file offset `runtime + 0x50F60`.
- Runtime `[0x1F0000, 0x205580)` maps to original file offset `runtime + 0x50F80`.
- Code uses SPARC big-endian instructions. Its data globals use `0xA8xxxxxx`; these are not code addresses.

**Identified code**

| Function or role | Original file offset | Main runtime address | Evidence |
|---|---:|---:|---|
| `drv_Scaler_ModeSel` | `0x153FA0` | `0x103040` | References this exact firmware function-name string and logs input/output sizes. Compares source fields `+0x0C/+0x0E` with destination fields `+0x04/+0x0C`; selects register paths. |
| `drv_Disp_ConfigPostScaler` | `0x15249C` | `0x10153C` | References this exact function-name string. Writes scaler bank 4 and output-related MMIO. |
| Display mode caller, analysis label | `0x193118` | `0x1421B8` | Calls the two functions above at original offsets `0x194420`, `0x194598`, and `0x1945B8`. Only the relevant caller range is exported. |
| DFR ready, analysis label | `0x110228` | `0x0BF2C8` | Uses the DFR Ready debug text, forms a control byte, and calls the I2C transfer function. |
| DFR display, analysis label | `0x110278` | `0x0BF318` | Uses the DFR Display debug text and the same transfer function. |
| DFR transition, analysis label | `0x12F240` | `0x0DE2E0` | Calls the ready/display routines. |
| LG T-CON updater, analysis label | `0x111A84` | `0x0C0B24` | Contains the update-state machine and calls I2C helpers. |
| Register write16, analysis label | `0x139878` | `0x0E8918` | Splits values into bytes and stores them in banked MMIO. |

The listings include runtime PC, original file offset, instruction bytes, and assembly. Some function bounds were recovered from prologues; callers and register effects were checked separately. Names based on debug text are distinguished from analysis labels.

**Register access**

The bank-offset table at main runtime `0x1F2410` is:

`2600 2700 2800 2900 2A00 5D00 2400 7F00 7D00 7D00 7E00`

The normal MMIO address is `0xCF000000 | ((bank_offset + register_index) << 2)`. Each byte register occupies a 32-bit MMIO slot. The write16 helper writes low byte then high byte to adjacent slots. It has special cases and broadcast behavior, so this formula alone does not describe every call.

For example, bank 0 registers `0x90/0x91`, selected by `drv_Scaler_ModeSel`, map to `0xCF009A40/0xCF009A44`. The upscaling-size branch sets bit `0x20` in register `0x90`, then sets bit 0 and clears bits 1–2 in register `0x91`. The hardware meaning of those bits is not yet known. This is not a proposed patch.

**480 Hz lead**

The panel timing table getter at original offset `0x17AE34` computes `0x1F7FD8 + index * 0x48`. In the container, the fourth entry starts at `0x249030`. Its fields include:

- `+0x1A`: `4808`.
- `+0x1C/+0x1E`: `4800/4800`.
- `+0x20/+0x22`: `3840/1080`.

Adjacent entries contain `2410/2390/2400`, `1210/1190/1200`, and `601/590/600`, each with `3840/2160`. These patterns support refresh values in tenths of Hz. The 480 entry is strong evidence for an internal 3840-column, 1080-row mode.

The panel updater at original offset `0x17A990` calls a callback from global `0xA80352FC`. It copies callback fields `+0x20/+0x22` into working panel width/height at `0xA8035240/0xA8035242`.

The callback is now linked. The panel template at main runtime `0x1F80F8` contains flags `0x20000000` at `+0xC0` and callback address `0x129ED4` at `+0xC4`. The latter is the timing-table getter at original offset `0x17AE34`. Startup at original `0x17A840` copies all `0xD0` template bytes to RAM `0xA8035238`. Thus the updater's callback is enabled and points to this table getter.

`User_SelPanel`, original `0x12F590`, checks a DFR control bit at RAM `0xA8035F18`, bit 30, except when the source-type byte at `0xA8035ECE` is 2. In its DFR branch it selects index 3, with a special forced-mode/ELMB exception. It calls `SYSAPI_ChangePanelParamsByIdx`, original `0x19EB54`, which calls the callback-based updater. The associated mode transition function then calls the DFR Ready and Display routines.

These RAM addresses correct an arithmetic error in the earlier trace. Original file offsets and runtime code addresses in the earlier listings are unchanged.

**Synthetic execution check**

`panel-selection-emulation.json` records execution of the original SPARC selection and callback code. The initial RAM panel bytes are copied from the real template. Input timing measurements, printf, and later hardware application calls are mocked. The emulator does not access the monitor.

| Synthetic state | Callback index | Resulting internal size |
|---|---:|---|
| DFR bit set, 480 Hz input | 3 | 3840 × 1080 |
| DFR bit clear, 240 Hz input | 0 | 3840 × 2160 |
| DFR bit clear, 120 Hz input | 1 | 3840 × 2160 |
| DFR bit clear, 60 Hz input | 2 | 3840 × 2160 |
| DFR bit set, forced-mode argument 1, ELMB byte 1 | 0 | 3840 × 2160 |

All five cases return through the expected call chain without emulation errors. Unicorn 2.1.4 has a reproduced JMPL fault in a minimal retl/nop case; the script resolves that instruction's target explicitly and executes its original delay instruction in Unicorn. The script records this limit. These checks prove behavior for the supplied RAM state, not a measurement of the user's live monitor.

The next application stage, original `0x197534`, copies the panel configuration and calls original `0x151E38`. That leaf routine places a working copy at RAM `0xA8036298` and stores its address at `0xA8036290`. The post-scaler setup reads that pointer. This connects the selected geometry to scaler setup; it does not yet reveal the pixel-filter algorithm.

The control bit also has a toggle routine at original `0x855E8`. It inverts bit 30 at `0xA8035F18` and selects message ID 13 when set or 14 when clear. A second toggle occurs at `0x8658C`. Linking those message IDs to the Frame Rate Boost language-table entries remains to be checked.

**Exact geometry register setters**

The caller at original `0x192C7C` passes channel geometry fields to two functions:

- Original `0x151B3C`, runtime `0x100BDC`: writes the source width/height fields to indices `0x68/0x64`.
- Original `0x151C68`, runtime `0x100D08`: writes horizontal start, width, vertical start, and height to indices `0x73/0x75/0x6F/0x71`.

Their caller compares the corresponding channel source/destination fields to choose size-dependent paths. Register-role names are inferred from those comparisons; no vendor register manual has been obtained.

`geometry-emulation.json` records execution of these exact setters and their real MMIO helpers. No function is mocked in these runs. Arguments and initial zero MMIO are synthetic. The four cases cover 1:1, horizontal 2×, vertical 2×, and both axes 2×. The observed size registers match all supplied dimensions.

For the horizontal 2× case:

| Role | Low-byte MMIO slot | High-byte slot | Combined value |
|---|---|---|---:|
| Source width, index `0x68` | `0xCF0099A0` | `0xCF0099A4` | 1920 |
| Source height, index `0x64` | `0xCF009990` | `0xCF009994` | 1080 |
| Destination width, index `0x75` | `0xCF0099D4` | `0xCF0099D8` | 3840 |
| Destination height, index `0x71` | `0xCF0099C4` | `0xCF0099C8` | 1080 |

`geometry-control-excerpt.c` expresses these instruction-verified operations in C. The source setter excerpt deliberately omits its additional offset/blanking writes; the destination setter reproduces all four of its writes. Neither function contains the pixel-filter arithmetic. This is narrower evidence than a complete trace of the live display workflow.

Ghidra 12.0.2 was obtained from its official release and verified against release SHA-256 `cf6e9de0b4d6e4ad2810bb4cd7fda59da726a98a454cd140694782aeaf2580e1`. A persistent analysis project now includes the main program and shared service runtime at `0xA0028000`. Initial decompilation inferred wrong signatures and produced questionable control-flow results. Raw decompiler output is retained in the work folder, not treated as verified source. The C excerpt above is checked against assembly and the emulator's MMIO writes.

Two runtime addresses in the earlier summary table have also been corrected: post-scaler setup is `0x10153C` and the display workflow is `0x1421B8`. The original file offsets and generated assembly mappings were already correct.

**Remaining work**

1. Establish the DFR control bit's connection to the Frame Rate Boost OSD setting, including all relevant mode exceptions.
2. Follow 1920-to-3840 horizontal size programming through `drv_Scaler_ModeSel`, post-scaler setup, and their register helpers. The internal vertical size remains 1080 in the selected DFR configuration.
3. Identify the register or coefficient table that controls interpolation. Determine whether the pixel filter is in the Novatek hardware or the LG T-CON.
4. Separate image-processing code from timing, clock, color, and sharpness code. A function near the scaler is not sufficient evidence.

No runtime monitor commands, driver installation, flashing, or binary changes were performed. The reconstructed image is for analysis and is not an update image.
