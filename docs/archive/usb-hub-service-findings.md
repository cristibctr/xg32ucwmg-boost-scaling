# Present USB hub service path

2026-11-14. **A present Realtek HID interface matches the official ASUS hub and PD update configuration. Its host-side I2C request format is now traced. Scaler access is not yet proved.**

**Later device-side result:** `usb-i2c-device-findings.md` traces destination, address-prefix length and timing selection in the hub firmware. It also links the official PD address `AC` to header byte 8. The earlier statements below that all three field meanings are unknown are superseded by that result. The scaler's connection to this bus is still unproved.

The user confirms DisplayPort and USB hub connections. Windows present-device metadata identifies `DISPLAY\AUSAA06` as `ROG STRIX XG32UCWMG`. It also lists `USB\VID_0BDA&PID_5411`, `USB\VID_0BDA&PID_0411`, and a vendor HID function `0BDA:1100`. The USB 2 hub has the HID function and a downstream hub with `ROG Gaming Display Aura Device`. This supports the monitor-hub association; it is not a capture of the internal board wiring.

Unlike earlier registry entries, these records come from `SetupDiGetClassDevsW` with `DIGCF_PRESENT`. Serial and instance suffixes are omitted. See `usb-hub-service/present-device-map.json`.

## Official package match

The unpacked MCM105 Windows updater selects three plugins: hub, USB-C PD controller, and Novatek scaler.

| Config | Relevant entries |
|---|---|
| `Hub/config.ini` | `HidVID=0BDA`, `HidPID=1100`; hub image `RTS5411S_QISDA_XG32UCWMG_V0005_202506101709_DB0133.bin` |
| `PD/config.ini` | Same HID ID; `I2CAddress=AC`, `IsSetGPIO=1`, `OutputValue=0`; image `RTS5450M_QISDA_ASUS_XG32UCWMG_V0.5_202504301642.bin` |

Thus the package contains an I2C host path over the same HID ID that is present now. The PD address is a configuration value; its conversion to a bus address, GPIO route and three request fields still need a caller trace. It must not be replaced with a guessed scaler address.

The hub plugin is `OneKeyPlugInDll_HidHub.dll`, PE32 x86, SHA-256:

```text
318385a583f01070d2a8299f5f00b62b841ab4ee12595bcf29134a2027380cc2
```

No updater DLL was loaded into Windows or run natively. Ghidra and Capstone inspect file bytes; Unicorn runs isolated x86 instructions. Unchecked decompiled C remains in `work/cont/hub-decompiled`.

## Present HID metadata

An access-zero handle was opened only to read Windows HID preparsed metadata. `HidD_GetPreparsedData` and `HidP_GetCaps` returned:

| Property | Value |
|---|---|
| Usage page | `0xFFDA` |
| Usage | `0xDA` |
| Input report length | 193 bytes |
| Output report length | 193 bytes |
| Feature report length | 0 |

No input, output or feature report was requested or sent. No USB control command was sent. The handle was closed. See `usb-hub-service/present-hid-caps.json`.

## I2C request header

In the hub DLL, setter `0x10004350` stores its three input bytes at object offsets `+0xA0`, `+0xA1`, `+0xA2`. Their meanings remain open.

Writer `0x10004380` and reader `0x10004560` construct these 11 bytes before their indirect transport call:

```text
40 C6 A0 A1 A2 A3 N 00 C0 C1 (C2 OR 80)   write
40 D6 A0 A1 A2 A3 N 00 C0 C1 (C2 OR 80)   read
```

Here `A0..A3` are the supplied 32-bit address in little-endian order. `C0..C2` are the three object fields, not yet identified as bus, slave or address-size settings. `N` is the transfer count. The builder accepts write counts up to 128; the read builder accepts 1..192. The offline encoder restricts zero-length requests.

**This 32-bit address field is not proved to be a direct Novatek MMIO address.** An I2C target may use it as a register offset or other command field. The device-side interpretation is still needed.

Seven original builder executions passed with different addresses, lengths and configuration bytes. No import or transport function ran during those checks.

## HID packing path

The original vtables and forwarding code link these requests to HID output reports:

```text
I2C builder
 -> property vtable +0x2C / +0x30
 -> 0x10013AB0 / 0x10013AD0
 -> transfer vtable +0x14 / +0x18
 -> 0x10014BE0 / 0x10014C00
 -> 0x100151B0 / 0x10014FF0
 -> 0x100149E0
 -> HidD_SetOutputReport call site 0x10014A4D
```

The request occupies output bytes 1..11. Bytes 12..64 are zero. Byte 0 is zero in the constructed transfer object. The transfer buffer begins at byte 65. With the present device's 193-byte output report, that leaves 128 payload bytes. Therefore the read builder's generic 192-byte limit must not be treated as a proved end-to-end limit for this device.

Two complete host-side paths, one read and one write, ran through the original instructions to the HID API call site. Both 193-byte buffers matched the offline encoder. Only CRT memory functions and the lock-entry result were replaced. Object state and transfer data were synthetic. The HID API call itself did not execute. Read completion, status handling and response parsing are not yet verified end to end.

Evidence: `usb-hub-service/i2c-header-verification.json` and the assembly extracts in that folder. Reproduce with `python work/cont/verify_hub_i2c.py`. The offline `hub_i2c_codec.py` encodes bytes only; it has no device transport.

## Next requirement

Trace the PD plugin's use of `I2CAddress=AC`, its GPIO selection and its three I2C configuration arguments. Then inspect the hub firmware's `C6/D6` handlers to determine the bus transaction format and address width. Only board evidence or an established read-only transaction can confirm whether that bus reaches the scaler.

The UART console remains a separate verified firmware path. No connection from this HID bridge to the UART console or to Novatek register space has been proved. The interpolation register and filter are still unknown.
