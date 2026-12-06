# ASUS XG32UCWMG MCM105 debug protocol

2026-11-14. Static analysis and CPU emulation only. No device was opened. No commands were sent. No firmware was changed.

**Update: the UART console now has a verified firmware call path.** The shared service startup reaches a loop that calls the console parser. Original UART receive, ring-buffer, parser, memory-access and reply code pass offline read/write/read checks. See `live-register-access.md`. The physical UART connection remains unverified. No live write was made.

Addresses are runtime addresses, not offsets in the update container. Addresses beginning `0xA002` are in the shared service image; the other listed code addresses are in `MCM105-main-runtime.bin`.

## 1. Factory DDC route

The path is:

`0xB4EE8` receive/parser -> Set VCP opcode `0x03` -> VCP `0xF1` -> `0xB6F80` -> handler `0x1315F4`.

Evidence:

- `0xB4F28..0xB4F70`: length is `(packet[1] & 0x7F) + 3`. XOR of these bytes must equal `0x6E`.
- `0xB4F98`: opcode `0x03` enters the Set VCP branch.
- The table at `0xBC590`, entry `0xF1`, contains `0xB6F80`.
- `0xB6F80` passes the complete packet to `0x1315F4`.
- `0x1315F8` reads `packet[4]`; the table at `0x132804` selects subcommands `0x11..0x40`. Values outside that range return.

The expected host packet is:

| Byte | Meaning |
|---|---|
| 0 | `0x51`, conventional DDC host source byte; this parser does not separately enforce it |
| 1 | `0x80 OR (3 + argument_count)` |
| 2 | `0x03`, Set VCP |
| 3 | `0xF1`, factory command |
| 4 | Subcommand |
| 5 onward | Subcommand arguments |
| Last | `0x6E XOR` all preceding packet bytes |

Example for the return-only subcommand `0x15`: `51 83 03 F1 15 5B`. This packet was checked offline only. Its existence does not establish the physical transport or the reply format. The usual DDC address convention is distinct from these packet bytes; the board routing and port acceptance remain unverified.

The offline [packet encoder](debug-protocol/packet_codec.py) has no transport code.

## 2. Why `0x145AC4` is not the required register writer

The earlier continuation notes called this a generic transfer routine. Its code instead matches a configuration/storage writer:

- Parameters are a device/region selector, a 16-bit offset, a byte count, a buffer, and a completion option.
- It selects device records at `0x1FA0AA`, switches write-protection state, splits transfers at a configured page boundary, waits, and restores protection.
- Factory callers add fixed configuration-layout offsets. For example, subcommand `0x3A` writes two bytes at a configuration base plus the helper-derived offset.
- Subcommand `0x29` changes that configuration base in RAM. It does not accept a 32-bit MMIO address.

Thus, **do not use F1 subcommands as a volatile register-write protocol**. Some commands write persistent configuration or alter display state. No generic address-based MMIO reader/writer was identified in this handler. This does not rule out a separate lower-level service protocol.

## 3. Direct memory-write console

The table at `0x1F1034` has 14 records of 36 bytes. The command name occupies 32 bytes and the final word is a handler pointer.

| Command | Handler | Behaviour |
|---|---|---|
| `wmem` | `0xE1004` | Store one 32-bit word at an aligned address |
| `mww` | `0xE1004` | Same handler |
| `mem` | `0xE0E80` | Read and print memory words |

Parser `0xE0AF0` accepts ASCII tokens separated by spaces, tabs or commas. Carriage return (`0x0D`) executes the command. Numeric parser `0xE0964` accepts decimal and `0x`/`0X` hexadecimal values. The handler makes a direct store at `0xE1050`:

```c
// Assembly-derived behaviour, not original ASUS source.
if (address != 0 && (address & 3) == 0)
    *(uint32_t *)address = value;
```

There is no address-range check in this handler. The store replaces a full 32-bit word. It is not a byte write or a masked update.

Command grammar: `wmem <address> <value><CR>` or `mww <address> <value><CR>`.

**Call path found in the shared service image:** `0xA0029040` calls `0xA00295A4`; its repeated loop calls parser `0xE0AF0` at `0xA00295D8`. The earlier negative search covered only the main image. It did not establish that the parser was inactive. The physical UART route still needs confirmation.

## 4. Console transport evidence

UART code uses MMIO base `0xC00B0000`. Receive-ring storage starts at `0xA8033B04`; producer/consumer indices are at `+0x80/+0x81`. Input helper `0xE3578` removes one byte from that ring. Output code writes to the UART.

Startup function `0x158FD0` calls `0xE27FC` at `0x159100`, which calls initializer `0xE349C` at `0xE28D0`. It sets UART registers and registers callback `0xA002E870`. The callback reads UART data into the same receive ring that `0xE3578` consumes. The parser is called from the shared service loop. Board connector, pinout, voltage, and measured baud rate remain unknown. No USB-to-console bridge was established.

## 5. Register address translation

The previously traced normal display accessor uses:

`MMIO = 0xCF000000 | ((table_entry + register_index) << 2)`.

| Target | Table entry | Register `0x24` address |
|---|---|---|
| Display block 0 | `0x2600` | `0xCF009890` |
| Display block 9 | `0x7D00` | `0xCF01F490` |

These are address calculations, not a proposed write. Register `0x24` is still an unverified interpolation-control candidate. Its value encoding is unknown. A store to it cannot yet be called a safe or effective scaling fix.

## 6. Verification and remaining work

`work/cont/trace_debug_protocol.py` runs the original console parser, numeric parser, command table, and store instructions in Unicorn. Only terminal input/output routines are mocked. RAM and MMIO are synthetic. The established SPARC JMPL workaround executes the original delay instruction separately.

Five tests passed: hexadecimal address with decimal value; alias with hexadecimal value; rejected unaligned address; rejected unknown command; and a value above 255 that confirms a full-word store. See [verification results](debug-protocol/offline-verification.json). Assembly extracts are in the same folder.

New verification also covers the original service-loop CALL, original UART callback and original receive ring. A conditional serial client is supplied in `debug-protocol/console_client.py`. Its protocol and reply parser pass offline checks. It has not been tested on a real serial port. The next requirement is to identify the physical UART connection. A DDC/USB route to arbitrary registers is still unproved.
