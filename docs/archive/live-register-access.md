# MCM105 live register access trace

2026-11-14. **The firmware has a reachable UART memory console. The board connection is still unknown.** No commands were sent to the monitor. No firmware was changed.

Later USB check: the user confirms DisplayPort and USB hub connections. A present `0BDA:1100` HID interface matches the official hub/PD updater configuration. Its I2C host request and HID packing code are traced in `usb-hub-service-findings.md`. This is a separate lead; access from that bus to scaler registers is still unproved.

## Firmware path

All addresses below are runtime addresses. The shared service payload is at flash `0x206000`, mapped at `0xA0028000`. Its payload hash is checked against the parsed update container.

| Step | Original code |
|---|---|
| Service reset vector | `0xA0028000..0xA002800C` jumps to `0xA0029000` |
| Service startup | `0xA0029040` calls `0xA00295A4` |
| Main initialization | `0xA00295B0` calls `0x158FD0` |
| UART setup | `0x159100` calls `0xE27FC`; `0xE28D0` calls `0xE349C` |
| RX callback registration | `0xE3528..0xE3538` supplies callback `0xA002E870` |
| Receive bytes | Callback `0xA002E870` reads UART `0xC00B0000` into ring `0xA8033B04` |
| Repeated console call | `0xA00295D8` calls `0xE0AF0`; `0xA00295E0` branches back to `0xA00295C0` |
| Consume bytes | `0xE0AF0` calls `0xE3578`, which reads that RX ring |
| Register write | `wmem` / `mww` handler `0xE1004`, store at `0xE1050` |
| Register read | `mdw` handler `0xE11C4`, load at `0xE1280` |

The earlier search found no caller in the main image. The caller is in the shared service image. This corrects the earlier reachability gap. The trace does not prove that a UART connector is exposed on the ASUS board or that the current installed build has the same code.

Assembly: `debug-protocol/console-service-entry.asm`, `console-startup-init.asm`, `uart.asm`, `console-parser.asm`, `console-mdw.asm`, and `console-write.asm`.

## Exact command protocol

ASCII. End a command with carriage return (`0x0D`). Numeric fields accept decimal or `0x` hexadecimal. Spaces, tabs and commas separate fields.

```text
mdw <address> 1<CR>
wmem <address> <value><CR>
mdw <address> 1<CR>
```

`mdw` count 1 reads one 32-bit word. It prints rows with four word columns, with blank cells outside the requested range. `wmem` writes one full 32-bit word. It is not a masked update. The handler rejects null and unaligned addresses; it has no address-range check. Both commands return the prompt `MDBG >>`.

Example from **synthetic RAM/MMIO**, not the real monitor:

```text
mdw 0xCF01F490 1
CF01F490 : 12345678
mdw OK.
MDBG >>

wmem 0xCF01F490 0xA5
 [CF01F490] : 000000A5
wmem OK.
MDBG >>
```

The write reply prints the supplied value. It does not read back the register. A second `mdw` is required to check the result. Prefer `mdw` to `mem`: `mem` prints each word's bytes from the least significant byte first. For word `0x000000A5`, it prints `A5 00 00 00`.

## Serial settings and physical limits

The initializer programs a divisor of 26 when called with `48,000,000`. It writes line-control value 3. With a conventional 16550 UART at 48 MHz, this corresponds to about 115385 baud and 8 data bits, no parity, one stop bit. **115200 8N1 is a test candidate, not a measured setting.** The board clock and pad routing are not verified.

Still needed: UART pad/header location, ground, RX/TX identification, signal voltage, and a PC serial port. Do not infer these from the software address. A USB upstream cable alone does not establish a UART connection. No USB-to-console bridge was found.

## Supplied serial client

`debug-protocol/console_client.py` implements the traced ASCII protocol. The `plan` action has no device access:

```powershell
python outputs/code-trace/debug-protocol/console_client.py plan --address 0xCF01F490
```

For a known UART connection, `read` requires `--port` and `--baud`. `write` also requires `--value` and `--expect`, the original full word. The client reads first, stops if the expected word differs, sends one write, then reads back. It does not retry writes or make automatic changes to recover a failed transaction. It requires `pyserial` for serial access. It disables flow control and requests DTR/RTS low before opening the port.

The expected-value check is not atomic with the monitor's own display updates. A register that changes itself may not retain the value. No claim is made that all MMIO reads have no side effects.

**Client status:** protocol and reply parsing tested against original firmware CPU emulation. Serial backend and physical hardware not tested.

## Offline verification

`work/cont/verify_console_roundtrip.py` executes original bytes for four commands: word read, word write, word read-back, and byte-formatted read. It then repeats the same commands through the original UART RX callback, ring-buffer producer and consumer, and service-loop CALL. Both paths produce identical replies and MMIO accesses. Only UART hardware service endpoints are mocked in the latter path.

`work/cont/verify_console_client.py` checks the client against those original-code replies. It checks read/write/read, expected-value mismatch without a write, all four output columns, and invalid addresses. All checks pass. Results are in `debug-protocol/console-roundtrip.json` and `client-verification.json`.

`debug-protocol/external-path-search.json` records the cross-image caller search. It finds the service CALL at `0xA00295D8`. Computed calls, ROM and unknown runtime mappings are outside the search.

## DDC and USB findings

F1 factory packets are documented in `factory-debug-protocol.md`. That handler was not established as an arbitrary MMIO writer. The earlier `0x145AC4` lead is a storage/configuration writer.

A second DDC parser at `0xC7A28` checks `(byte0 + byte1 + byte2) & 255 == byte3`. It is selected by bit `0x10` of halfword `0xA8035AAC`. One decoded command family uses an 11-bit offset and calls storage helpers with region `0x30`; it is not a full register-address command. Other branches are not ruled out by this finding. Its entry code is in `debug-protocol/ddc-alternate-entry.asm`.

The USB updater uses a separate command set. The service wrapper `0xA003201C` packs a 24-bit pointer into command `0x2F` and calls internal service `0xA0031EC0`. This writes a command word through `0xA002CA40` and uses a completion handshake at offset `0xB8`. It is an internal service path, not a proved external memory-write API. See `debug-protocol/usb-mode-service.asm` and `usb-service-findings.md`.

## Scaling limit

Display block 9 register index `0x24` maps to `0xCF01F490`. Its role as an interpolation selector and its value encoding remain unproved. The synthetic `0xA5` value above is a test marker, not a value to use on the monitor. The UART trace provides memory access; it does not identify a scaling fix.
