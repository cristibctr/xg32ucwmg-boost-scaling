# Archive of early reports

For the working result, see the [MCM103 menu switch](../22-osd-hardware.md).
The archived reports predate the USB installation.

These reports were written during the firmware-only phase, before the monitor was opened, plus the first teardown
guide. They're kept as a record of the method.

**Several conclusions in them were later overturned.** See [08 – Dead ends and corrections](../08-dead-ends-and-corrections.md):
- The Leon2S "resampler" is actually the HDR10+ tone-mapping engine.
- D004 is a statistics engine, not a scaler.
- The debug header's RX is on pin 1.

Links to local files (`work/…`, `outputs/…`, `<local>/…`) point to the original investigation workspace and aren't
part of this repository. Firmware binaries, disassembly dumps and third-party material were left out deliberately.

| File | Topic |
|---|---|
| `SESSION-HANDOFF.md` | State of the investigation on 3 Dec 2026 (firmware phase) |
| `investigation-results.md` | First inspection of the ASUS packages |
| `INVESTIGATION-UPDATE.md`, `AVENUES-2026-12-04.md` | 4 Dec status and ranked avenues |
| `UART-TEARDOWN-GUIDE.md` | Console protocol and teardown plan (pinout corrected later) |
| `trace-status.md`, `mode-selection-findings.md`, `post-mode-findings.md`, `resample-step-findings.md`, `axis-control-findings.md`, `continuation-findings.md` | Firmware code traces |
| `MCM103-higher-4by3-trials.md`, `wide-input-boost-trials-2026-12-03.md` | Custom-timing / EDID-override tests |
| `mode-version-findings.md` | MCM103 vs MCM105 comparison |
| `factory-debug-protocol.md`, `live-register-access.md` | DDC/CI factory commands and console access |
| `usb-*.md`, `XG32UCWMG-rollback-verification.md` | USB service/updater paths and firmware recovery analysis |
| `same-chip-search-2026-12-03.md` | Search for other monitors using the same chip |
