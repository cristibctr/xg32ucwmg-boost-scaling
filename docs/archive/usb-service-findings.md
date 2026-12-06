# USB service path: new controller images

2026-11-14. Static analysis and isolated CPU emulation. No DLL was loaded into Windows. No device handles, monitor commands or firmware writes were made.

**Result:** there is a USB service path in the official package. Two 8051 USB code images are available for further analysis. This has not yet provided live access to scaler registers or identified the blur filter.

## Host path

The package's `config.ini` selects `Novatek/nvt_usbMS_api.dll` as the scaler updater. This PE32 x86 library imports `DeviceIoControl`, `SetVCPFeature`, and monitor-enumeration functions. Its exports include `usbdev_NVT_Read`, `usbdev_NVT_Write_Array`, and firmware-transfer functions.

The packaged development logs record a device with vendor/product text `NOVATEK / USB_FLASH_DRIVE` and a firmware transfer through a drive handle. These are historical development logs, including other model/build names. They do not describe the user's present USB connection or prove which service mode is active now.

The host's mode-switch routine at preferred VA `0x10008D00` reads VCP `0xDD` and requests value 1. In the monitor's SPARC code, Set VCP `0xDD` dispatches to `0xB9B80`. It stores bit 0 of packet byte 5 into bit 9 of RAM halfword `0xA8035AB4`, sets bit 8 on the enabled branch, and schedules action `0x23` with argument `0x32`. This is a mode request, not a register-address command.

The DLL's command/data path uses `DeviceIoControl` code `0x4D014`. No Windows API was called during this analysis.

## Verified packet builders

Original linear x86 instruction ranges ran in Unicorn with synthetic stack memory. Each builder was checked with input values 0, `0x40`, and `0x12345678`; all nine cases passed.

| Builder | Preferred VA | Constructed bytes |
|---|---|---|
| Read | `0x10008023..0x10008063` | `E0 00 00 00 00 N3 N2 N1 N0 00` |
| Write block | `0x1000819A..0x100081D2` | `EE S3 S2 S1 S0 00 01 00 00 00` |
| Write start | `0x1000828E..0x100082C2` | `ED N3 N2 N1 N0` |

`N3..N0` and `S3..S0` are big-endian bytes of the supplied 32-bit value. The write-block function is called with a sequence/offset value. The read wrapper takes an output pointer and length; it has no separate address argument. The array-write wrapper starts a transfer, copies the payload into a staging buffer, sends a block with value 0, then finishes the transfer.

This proves how the host constructs these packets. It does not prove their complete device-side meaning or acceptance. They must not be treated as an arbitrary MMIO read/write API.

Evidence: [nine packet checks](usb-service/host-packet-verification.json) and the three assembly extracts in the same folder. Reproduction: `python work/cont/verify_usbms_packets.py`.

## Embedded 8051 program

The main-runtime byte image contains 8051 code starting at **`0x1FBBB8`**. Evidence:

- SPARC leaf function `0x15AF70` returns `0x1FBBB8`.
- Its caller `0x155390` obtains this pointer when its mode argument is 2, then passes it to service function `0xA003201C`.
- The first three image bytes are `02 84 D8`, an 8051 long jump to `0x84D8`.
- Code at `0x84D8` clears internal RAM and sets the stack pointer, consistent with 8051 startup.
- At image code address `0x4C6A`, instructions load the constant-string pointer `0x259C`; image bytes at `0x259C` contain `SCSI_OP_NVTAIUPDATE_START : DATA_STAGE`.
- The image also contains `Device Mode Init` and `fotg210` USB-controller messages.

An extracted `0x9400`-byte window is retained for analysis. The start address is verified; the exact linked array length is not yet established. The window ends before the following SPARC diagnostic strings.

The Keil byte-switch table at image address `0x4AC6` includes vendor cases `0xB0`, `0xB2`, `0xB3`, `0xB4`, `0xB6`, and `0xB7`. It is not yet linked to the host library's `0xE0/0xED/0xEE/0xEF` commands. Do not assume these command sets are interchangeable.

**Analysis correction:** `MCM105-main-runtime.bin` is not entirely SPARC code and SPARC data. It also includes this 8051 program. Broad SPARC scans of the embedded range can produce false instructions and false references.

## Separate USB code at flash `0x30000`

Container record 2 stores another image at flash address `0x30000`, length `0xF1C0`. Its initial bytes are `02 DE 5A`, an 8051 long jump to `0xDE5A`. It contains `fotg210` and firmware-update messages. This provides a second device-side command implementation to inspect.

The relationship between this image, the embedded program, the mode request and the current host library remains open. No conclusion about an active MMIO protocol follows from finding either image.

## Next evidence needed

Trace the USB command dispatch in the separate image and its transport helpers. Determine whether any supported request reaches scaler-register access while the video path runs. In parallel, the meaning of the horizontal filter registers remains unresolved. The scaling objective is still incomplete.
