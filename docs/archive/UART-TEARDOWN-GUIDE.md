# XG32UCWMG — UART teardown & live scaler-register read guide

_Written 5 December 2026. Offline/static firmware analysis only; no monitor action was taken to produce this. Every protocol detail below is verified against the leon2m runtime image `outputs/code-trace/MCM105-main-runtime.bin` (base-0, SPARC v8 big-endian). **All physical steps and all writes are owner-executed — this document gives no instruction to any automated agent to touch the monitor.**_

## 0. Purpose and safety preface

Goal: capture the leon2m scaler registers over the firmware's **UART memory console** in both display modes (4K-240 and Boost 1080p/480), diff them, and (optionally, with care) try volatile test-writes on the candidate interpolation fields. This is the decisive experiment that static analysis cannot finish, and it is only reachable by teardown — the companion finding (`AVENUES-2026-12-04.md`, "DDC register-read verdict: NO") proved no DDC/CI command reads these registers.

Non-negotiable safety rules (owner-set):
- **Read-only first.** Capture the full Boost-vs-4K diff before considering any write.
- **Writes are volatile and power-cycle-recoverable** via the `wmem` console — but still change **one field at a time**, re-read, and observe the screen.
- **Never flash** from this console. `wmem` writes RAM/MMIO, not flash. A persistent fix is a separate, higher-risk track that still needs a verified recovery image first.
- The OLED panel, flex cables and the power-supply section are fragile/hazardous — unplug and wait before opening; avoid the PSU area.

## 1. Adapter spec

- **USB-to-TTL serial adapter at 3.3 V logic.** CP2102, FT232RL, or CH340 are all fine **provided the data lines are 3.3 V**. On FT232RL/CH340 boards set the voltage jumper to **3.3 V** (not 5 V — 5 V logic can damage the Novatek SoC). CP2102 boards are natively 3.3 V.
- **Wire only three/ two lines:** `GND` (always), adapter `RX` ← board `TX`, adapter `TX` → board `RX`. **Cross TX/RX.** **Do NOT connect VCC/3.3V** from the adapter to the board — the monitor powers itself; the adapter only needs a common ground and the two data lines.
- Serial settings: **115200 baud, 8 data bits, no parity, 1 stop bit (8N1).** (Derived: the firmware UART init programs divisor 26 from a 48 MHz clock → ~115385 baud, and line-control value 3 → 8N1. 115200 is the standard rate to try; it is a candidate, not a measured value.)
- Terminal: PuTTY / Tera Term / `pyserial`. Disable hardware (RTS/CTS) and software (XON/XOFF) flow control; let DTR/RTS idle low. Keep a log file open to capture the dumps.

## 2. Locate and verify the service pads safely

Work with the monitor **unplugged** except where a step explicitly needs power, and keep one hand away from the PSU.

1. **Find candidate pads.** Look on the main (Novatek) board for an unpopulated 3- or 4-pin header or a row of labeled test pads near the SoC — common silk labels: `GND / TX / RX`, `RXD / TXD`, `DBG`, `UART`, `J?`, or `CON?`. A 4-pad group with one pad tied to the ground plane is the usual console header.
2. **Identify GND by continuity (power off).** With a multimeter in continuity mode, find the pad that is continuous with the board's metal shield / chassis ground / a large ground pour or the shell of a connector. That pad is `GND`. Connect the adapter `GND` here.
3. **Confirm 3.3 V logic (power on, probe carefully).** Briefly power the monitor and measure each remaining candidate pad to GND with a DC voltmeter: a UART `TX` idles **high at ~3.3 V**; `RX` sits near 0 V or floats. Any pad reading ~5 V or a supply rail is **not** a logic line — leave it. This also confirms the SoC is 3.3 V logic.
4. **Identify TX by activity on power-up.** With only `GND` + adapter `RX` ← candidate `TX` connected and the terminal open at 115200 8N1, power-cycle the monitor. The boot log / banner streaming out of a pad identifies it as the board `TX`. (If you see garbage, try 115200 variants only after confirming the pad is a data line; wrong baud shows consistent framing errors.)
5. **Identify RX and get the prompt.** Connect adapter `TX` → the remaining candidate (board `RX`). Press **Enter** (CR). The console should answer with its prompt **`MDBG >>`**. If it does, RX is correct and the console is live. (If the console does not echo, the parser is still consuming bytes; see §3 — commands execute on CR regardless of echo.)

## 3. Firmware console protocol (verified against the image)

Path (all runtime addresses in the leon2m main image, confirmed this session):
- The shared-service loop repeatedly calls the line parser at **`0xE0AF0`**; the parser pulls bytes from the UART RX ring via `0xE3578` (ring at `0xA8033B04`, UART MMIO base `0xC00B0000`).
- The parser tokenizes a line on **space / tab / comma**, executes on **carriage return (`0x0D`)**, then `strcmp`s token 0 against the **14-entry command table at `0x1F1034`** (36-byte records: 32-byte name + 4-byte handler pointer at `+0x20`).
- Numeric arguments are parsed by `0xE0964`, which accepts **decimal and `0x`/`0X` hexadecimal**. Up to four args are passed to the handler.

Command table (extracted verbatim from `0x1F1034`):

| Name | Handler | Role |
|---|---|---|
| `mem` | 0xE0E80 | read + print memory (bytes, LSB-first per word) |
| `wmem` | 0xE1004 | **write one 32-bit word** |
| `mdw` | 0xE11C4 | **read + print 32-bit words** |
| `mww` | 0xE1004 | alias of `wmem` |
| `ReadStackApi` | 0xE12C8 | (diagnostic) |
| `dump` | 0xE1368 | (diagnostic) |
| `ldc`,`typec`,`help`,`AT`,`DDRStress`,`ATTIMING`,`i2cScanMode`,`region` | … | other factory diagnostics |

**No password / unlock / auth gate.** The parser dispatches straight from the table with no challenge; the console is open as soon as RX is wired and the service loop is running. (The only special input char is `^` = `0x5E`, a line-edit/escape helper — not a lock.)

Verified handler semantics:
- **`mdw <address> <count>`** — reads `<count>` 32-bit words starting at `<address>`. The handler force-aligns the address (`addr & ~3`) and loads with `ld [addr]` (store site `0xE1280`). `<count>` is in **words**; if `<count>` is 0 or omitted it defaults to **0x20 words**. Output prints 4 words per row with the row address; the prompt `MDBG >>` returns after. Rejects a null address.
- **`wmem <address> <value>`** (or `mww`) — writes the **full 32-bit** `<value>` to `<address>` with `st [addr]` (store site `0xE1050`). Rejects a **null** address and a **non-4-aligned** address; **no range check** and **no read-back** (it echoes the value you supplied, not the register). It is a whole-word store, **not** a masked/byte update — so to change one byte-register slot you must **read-modify-write** (see §5).
- These act in the **leon2m CPU address space**, which directly includes the scaler MMIO (`0xCF0xxxxx`), the per-channel scaler bus (`0xD003xxxx`), and the `0xD004` image-processing bus. (It does **not** reach the leon2s HDR core's `0xA806xxxx` RAM / `0xD001` ports — not needed here.)

MMIO address formula used elsewhere in the firmware (for cross-checking any address below): `MMIO = 0xCF000000 | ((bank + reg) << 2)`, bank table `0x1F2410 = 2600 2700 2800 2900 2A00 5D00 2400 7F00 7D00 7D00 7E00`. Block 0 = bank `0x2600` (base `0xCF009800`); block 9 = bank `0x7D00` (base `0xCF01F400`).

## 4. Ready-to-run READ sequence (run in BOTH 4K-240 and Boost 1080p/480)

Do this twice — once with the monitor in **4K-240** (DFR off, native 3840×2160 1:1) and once in **Boost 1080p/480** (DFR on, internal 1920×1080 → 3840×1080) — and diff the two logs. Log everything.

Fastest = block dumps (each target register is a byte living in the low bits of its own 32-bit slot; dumping the block captures them all):

```
mdw 0xCF009800 0x60      ; block 0 (bank 0x2600): covers regs 0x00..0x5F incl 0x90/0x91/0x92/0x94 slots
mdw 0xCF009A00 0x20      ; block 0 upper slots (regs 0x80..0x9F) — ensures 0x90/0x91/0x92/0x94 captured
mdw 0xCF01F400 0x80      ; block 9 (bank 0x7D00): covers regs 0x00..0x7F incl 0x20/0x24/0x50/0x51/0x54/0x5E/0x6E
mdw 0xCF01F600 0x40      ; block 9 upper slots (regs 0x80..0xBF) incl 0x86/0x88/0x8D
mdw 0xCF01F700 0x10      ; block 9 incl 0xC4
```

Then the exact target words (use these if you prefer point reads; all are 4-aligned):

| Target | Address | Reg | Notes |
|---|---|---|---|
| block0 0x90 | `0xCF009A40` | up-size flag (bit0x20 set when upscaling) | diff candidate |
| block0 0x91 | `0xCF009A44` | **candidate filter field bits[2:1]** (ModeSel forces 0) | **candidate** |
| block0 0x92 | `0xCF009A48` | scale-ratio | expected to differ (geometry) |
| block0 0x94 | `0xCF009A50` | scale-ratio | expected to differ (geometry) |
| block9 0x20 | `0xCF01F480` | **candidate filter field bit7** (set once at init 0x100524) | **candidate** |
| block9 0x24 | `0xCF01F490` | init-only ctrl | diff candidate |
| block9 0x50 | `0xCF01F540` | ModeSel ctrl | |
| block9 0x51 | `0xCF01F544` | H step-derived | expected to differ |
| block9 0x54 | `0xCF01F550` | ModeSel ctrl | |
| block9 0x5E | `0xCF01F578` | ratio-derived | expected to differ |
| block9 0x6E | `0xCF01F5B8` | ModeSel ctrl | |
| block9 0x86 | `0xCF01F618` | ModeSel ctrl | |
| block9 0x88 | `0xCF01F620` | ModeSel ctrl | |
| block9 0x8D | `0xCF01F634` | ModeSel ctrl | |
| block9 0xC4 | `0xCF01F710` | ModeSel ctrl | |

Per-channel scaler bus `0xD003` (step / size / bypass-enable), point reads:

```
mdw 0xD00301D4 1         ; scaler-A step/size (setter A)   — expect H-step 0x7FF7 in Boost, ~0x10000/bypass at 1:1
mdw 0xD00381D4 1         ; scaler-A (mirror/second channel)
mdw 0xD0032034 1         ; scaler-B step/size (setter B)
mdw 0xD003A034 1         ; scaler-B (mirror/second channel)
mdw 0xD0030000 0x10      ; scaler-A control window (bypass/enable bits live here)
mdw 0xD0038000 0x10      ; scaler-A second channel control window
```

**`0xD004` engine — one-shot confirmation read only (NOT a per-mode diff target).** A deep static trace (5 Dec, see AVENUES) found `0xD004` is a real coefficient-loadable polyphase scaler-filter engine, **but it is unreachable dead code in this firmware** — no function anywhere invokes it, and the firmware never writes any `0xD004` register on any mode. So it is **not** the active Boost blur path and is **not** a live-knob fix. Read it once in either mode only to confirm it is disabled/at power-on default (expected identical in both modes):

```
mdw 0xD0040000 1         ; engine enable/status — expect "disabled" power-on default
mdw 0xD0040098 1         ; mode/control register — expect unwritten default (no per-mode change)
```
(If, unexpectedly, `0xD0040000` shows the engine enabled or `0xD0040098` differs between 4K and Boost, that would overturn the static finding and warrant re-tracing — otherwise do not pursue `0xD004` via the console; wiring it up would be a firmware-patch track needing the vendor map + a verified recovery image.)

**Interpretation of the diff:** a register (or bitfield) that (a) differs between Boost and 4K, or (b) differs with the H-scaler active vs bypassed, is a knob worth probing. If the two **candidate** fields (block9 0x20 bit7, block0 0x91 bits[2:1]) are **identical** in both modes, that is further evidence the horizontal taps are a fixed hardware/power-on default (consistent with the static trace). The `0xD004` block and `0xD0040098` are the main new thing to inspect — if they differ with input width ≠ output width, that is a strong new lead.

## 5. OPTIONAL volatile test-writes (owner-executed, after the diff is captured)

Only after the full read diff is logged. Every write below is **volatile** (a power cycle fully reverts it) and must be **owner-executed, one field at a time, re-reading and watching the screen between each**. `wmem` writes a whole 32-bit word with no mask, so each test is a **read-modify-write** of a single byte-slot. Do these in **Boost** (where the blur appears).

General pattern for one byte-register slot at address `A` (change only its low byte `v` → `v'`):
```
mdw A 1            ; note the current word W (the live byte is the low 8 bits)
wmem A W'          ; W' = (W AND 0xFFFFFF00) OR v'   (compute by hand from the mdw output)
mdw A 1            ; confirm it took; then LOOK at the screen
```

Candidate tests, in priority order (change one, observe, then power-cycle or restore before the next):
1. **block9 0x20 bit7** at `0xCF01F480` — toggle bit7 of the low byte. `W' = W XOR 0x80`. (This is the field set once at init `0x100524`; flipping it is the top candidate for a tap/filter-type select.)
2. **block0 0x91 bits[2:1]** at `0xCF009A44` — ModeSel forces these to 0; try `v' = (v AND 0xF9) OR 0x02`, then `OR 0x04`, then `OR 0x06` (i.e. bits[2:1] = 1, 2, 3). Re-read and observe each.
3. **`0xD0040098` — do NOT test-write.** The `0xD004` engine is unreachable dead code (never invoked, never written by firmware); writing its mode bits live would have no effect and only risks a hang. Skip it unless the §4 confirmation read surprisingly shows the engine *enabled* — in which case stop and re-trace before any write.

Stop immediately and power-cycle if the screen blanks, the mode drops, or the panel misbehaves. Do **not** batch writes. Do **not** write any address not read first. Do **not** write flash.

## 6. While the enclosure is open (prudent, optional)

- Confirm the scaler marking under the heatsink (expected **Novatek NT68575**) and the SPI-flash part number — this is the only way to get a real vendor register map (none is public; see AVENUES Task 1).
- A CH341A + SOIC-8 clip SPI read-back of the flash (twice, hashes compared) gives a **verified full-chip recovery image** — capture this before any future persistent/flash work. It is not needed for the volatile console reads/writes above.
