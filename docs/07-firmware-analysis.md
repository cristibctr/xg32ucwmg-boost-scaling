# 07 – Firmware analysis (static)

All static work used the official ASUS packages:
- **MCM103.** SHA-256 `fa88fd685579af8df3a3d27ff137cdd21b03fcb97f3399f62756a61f9c74d60e`.
- **MCM105.** SHA-256 `5e413af3c4b1238f7317db6924b830a923e2ad3264c3cc9f645db24f61af31b0`, matching ASUS's published
  value.

Disassembly used Capstone (SPARC big-endian) and Ghidra. The original packages
are excluded from Git. The [MCM103 menu switch](20-osd-toggle.md) and the
[automatic experiments](18-boost-firmware.md#experimental-prerelease) have separate prereleases.

## Package and container

- The Windows updater is an x64 exe with an embedded RAR5. Its configuration selects `Novatek/nvt_usbMS_api.dll`
  (`IsScaler=1`). The package also carries USB hub (RTS5411S) and USB-C PD (RTS5450M) payloads.
- `USBFlashDriveUpdate/XG32UCWMG.bin` (MCM105, `0x331B80` bytes) is a Novatek `\x7fNVTSC_IMG` container:
  - 16 chunks, each with a `0x20`-byte header: big-endian `u32 [flash_addr, size, csum, flags=0x04000000]` plus 16
    reserved bytes. The first header is at `0x20`, and the chain ends exactly at end-of-file.
  - Each chunk uses `csum = sum(payload) & 0xFFFF`. The scaler compares the USB file sum with the
    embedded `CHK` at Leon2M offset `0x20017`. The filename value appears in a log message.
    See [the checksum replay](18-boost-firmware.md) for the MCM103 padding issue.
  - The Leon2M runtime is chunk 5 (flash `0x246000`, `0x1F0000` bytes) plus chunk 6 (flash `0x436000`, `0x15580`
    bytes), giving runtime VA `0x000000`–`0x20557F` (VA = flash − `0x246000`).
  - [`tools/firmware/nvtsc_img.py`](../tools/firmware/nvtsc_img.py) parses and re-serialises the container
    byte-identically (round-trip verified on MCM105).
- MCM103 has 15 chunks, a single 0x1FF720-byte Leon2M chunk at flash `0x246000` and 17,536 trailing bytes.
- Strings: `Scaler NT68575`, `NT68500 Leon2M system`, LG T-CON update messages (`LGD FW(T-Con) status`), DFR messages
  (`OLEDIIC_Set_DFR_*`), and a shared build string `PG32UCDP_NT68580`.

## Boost bring-up path (MCM105 Leon2M, runtime base 0)

```
User_SelPanel 0x12F590  (DFR bit 0xA8035F18 b30)  → panel index 3 = 3840×1080
  → workflow 0x1421B8
     → drv_Scaler_ModeSel 0x103040        (MCM103: 0x0FFFB4)
     → post-mode helper 0x10377C
     → geometry setters 0x151B3C / 0x151C68
     → resample-step setters 0x109F5C / 0x10BF2C   (write step 0x7FF7 to D003 — not the live path)
```

Register helpers:
- `w8` `0xE8728`, `w16` `0xE8918`, `bitfield` `0xE87BC`, `r8` `0xE86CC`.
- For selector 9 the address is `0xCF000000 | ((bankTable[9] + reg) << 2)`. The table starts at `0x1F2410`.
- For selector 8 the three write helpers iterate through banks 0 to 7. The byte reader uses bank 0.

## Findings that matter for the blur

- **Scaler init at 0x100524** uses selector 8 for the byte write to `0x24` and the bit 7 update to `0x20`.
  [Replay of both versions](11-boost-audit.md) shows that neither operation reaches block 9.
- **ModeSel writes per mode**
  - Block 9 geometry and control (`0x50`/`0x51`/`0x54`/`0x6E`/`0x86`/`0x88`/`0x8D`/`0xC4`).
  - Block 0: width 3840, height 1080, `0x90 |= 0x20`, `0x91` bit 0 = 1 with bits [2:1] = 0, and ratio `0x92`/`0x94`.
  - 4K 240 Hz and Boost take the same long path and set the control bits **identically**. Only geometry and ratio
    differ.
  - Some registers changed back soon after a test. The low bytes at `0x62` and `0x6F` changed in the
    final snapshot. An immediate read alone cannot establish continuous firmware enforcement.
- **No confirmed filter upload to block 9.** The direct-call search has unresolved selectors and cannot
  exclude indirect or hardware-controlled behaviour.
- **Panel timing tables** (`0x1F04DE`, `0x1F7FF8`) only hold 3840-wide modes. The 288-byte panel timing table is
  identical in MCM103 and MCM105.
- **The `0xD004` module (`0xEF50C`–`0xF1E48`, 48 MMIO sites)** is the only loadable-coefficient engine in the image:
  - Index/data ports at `0xD00400A0`/`A4` (12 phases × 24 taps) and `0x88`/`0xB4` (16 × 16).
  - It's **dead code**. Zero callers, zero pointer references in any image, and it never writes block 0, block 9 or
    D003.
  - Live, the D004 hardware behaves as a statistics engine. It isn't a route to a fix.

## Console and DDC

- **UART console** parser `0xE0AF0`, command table `0x1F1034`:
  - `mdw` handler `0xE11C4` (load at `0xE1280`).
  - `wmem` handler `0xE1004` (store at `0xE1050`).
  - No authentication. UART base `0xC00B0000` with an RX interrupt.
- **No DDC/CI path to MMIO.** Factory VCP `F1` sub-commands `0x11`–`0x40` (table `0x132804`) and the alternate parser
  `0xC7A28` only reach bounded storage regions through `0x145AC4`. Neither can form a `0xCF…` address.

## USB update and recovery

ASUS supplies an external USB update route for this model. The replay reached the
request to start a separate ISP ROM. Its code is absent from both packages. We cannot
verify the erase order or infer that a failed update leaves a working boot image.

The zero-filled MCM105 range at `0x1FBCB8` lies inside the embedded USB program.
Do not place scaler code there. The [automatic builds](18-boost-firmware.md) stay
within `drv_Scaler_ModeSel`. The [MCM103 switch](20-osd-toggle.md) also changes
menu drawing and input handling. Only the switch has a
[successful hardware installation](22-osd-hardware.md).
