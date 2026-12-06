# USB I2C bridge: device-side trace

2026-11-14. Continues `usb-hub-service-findings.md`. **The three configuration fields now have a code-backed interpretation. The USB bridge is not a proved direct scaler-memory interface.** No USB reports, I2C transactions, GPIO changes or monitor writes were sent.

## Request dispatch in the hub firmware

The official hub image is `RTS5411S_QISDA_XG32UCWMG_V0005_202506101709_DB0133.bin`, 65536 bytes, SHA-256:

```text
ba9a49b3e8e6b6d135c63887b2c12c42b9112ef591f531905e28ce0d5c2d2f2f
```

It contains 8051 code. Parser `0x92A2` reads the request code from XDATA `0xD601`. Its Keil switch helper at `0x024E` selects entries from table `0x92D8`:

| Request | Case | Transfer helper |
|---|---|---|
| `C6` | `0x9352` | `0x920C`, write setup |
| `D6` | `0x9360` | `0x91B3`, read setup |

Both cases check bit 6 of code byte `0x7FA5`. That byte is `E0` in this image, so this feature is enabled in the supplied binary. The installed hub build is not yet read.

This ties the host's request codes to the hub's I2C implementation. The complete HID receive and completion paths are not yet verified on hardware.

## Configuration fields

The 11-byte header remains:

```text
40 C6/D6 address_LE32 count 00 destination address_bytes timing_flags
```

| Field | Firmware use | Conclusion and limit |
|---|---|---|
| Header byte 8 | `0x91F8` copies it to `0xA905`; `0x9447` writes it to controller register `0xDC00` | Raw I2C destination field. Official PD path supplies `AC`. The bus encoding is not measured. |
| Header byte 9 | Copied to `0xA906`; controls the address-copy loop and `0xDC06 = value + 1` | Number of address-prefix bytes, zero through four. |
| Header byte 10, low 3 bits | Helpers `0x91B3` / `0x920C` pass them to `0x90BC` | Selects controller timing values at `0xDC08..0xDC15`. Exact SCL frequencies remain unknown. |

The remaining flag bits are not fully traced. Host code sets bit 7. They must not be treated as a proved physical-bus selector.

The address argument is a peripheral transaction address. **Putting `0xCF01F490` in this field does not prove access to the Novatek register at that address.** It would instead supply up to four address-prefix bytes to the selected I2C destination.

## Address-prefix order

Helper `0x93C1` copies header bytes 2..5 into `0xA8DA..0xA8DD`, in little-endian order. Helper `0x93EA` uses the selected prefix length to fill controller address slots in reverse order.

For API address `0x12345678`:

| Address-byte count | Controller slots `0xDC01` onward |
|---|---|
| 0 | No address bytes |
| 1 | `78` |
| 2 | `56 78` |
| 3 | `34 56 78` |
| 4 | `12 34 56 78` |

These are verified controller-memory contents, not a logic-analyzer capture of bus order.

`work/cont/verify_hub_address_prefix.py` executes the original copy/setup instructions in a bounded 8051 interpreter. It rejects unsupported instructions. All five prefix widths pass. It stops at `0x941C`, before transfer launch. XDATA and controller registers are synthetic; electrical behavior is not simulated. See `usb-hub-service/device-address-verification.json`.

The assembly files were decoded with virtual addressing disabled. Every exported instruction's bytes are checked against the input file by `work/cont/dis8051.py`.

## Official PD destination path

The PD plugin's initializer reads `I2CAddress` into global `0x1005E7F0`. Its setup path at `0x1001F22E..0x1001F23E` calls the PD-device setter through vtable offset `0x18`. The selected setter, `0x1000BA90`, stores the byte at object offset `+0x24`.

The PD packet builder `0x100048E0` receives a pointer to this byte. At `0x100049B5..0x100049B7`, it copies the value into header byte 8. It sets the next two bytes to `00 82`.

Thus the official PD path uses destination `AC`, no separate address prefix, and timing selector 2. Its PD command bytes go in the transfer payload.

`work/cont/verify_pd_destination.py` runs the original vtable setter path and original packet builder with the official INI value supplied as input. The resulting header is:

```text
40 C6 00 00 00 00 05 00 AC 00 82
```

This is an offline updater-command test, not a request to send. Only CRT memset and a clock read are replaced. The test stops before transport. It passes; results and assembly are in `usb-hub-service/pd-destination-verification.json` and `pd-*.asm`.

`IsSetGPIO=1` selects a `CHidHoldGPIOUpdatePDFlow` object, with `OutputValue=0` stored in that flow. The exact GPIO and board signal remain unproved. This flow must not be run merely to obtain a version or test scaler access: it includes PD update actions.

## What remains

The host and hub code now explain the I2C request fields. The missing link is physical and target-specific: which devices share this bus, whether the Novatek controller is a slave on it, and which command that slave accepts for live register reads.

The UART memory console is still the only traced path that reaches a direct Novatek memory store. The USB bridge does not yet provide an equivalent path. The interpolation selector and kernel remain unknown, so the scaling goal remains active.
