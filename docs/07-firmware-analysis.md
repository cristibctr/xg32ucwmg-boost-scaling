# 07 – Firmware analysis (static)

All static work used the official ASUS packages:
- **MCM103.** SHA-256 `fa88fd685579af8df3a3d27ff137cdd21b03fcb97f3399f62756a61f9c74d60e`.
- **MCM105.** SHA-256 `5e413af3c4b1238f7317db6924b830a923e2ad3264c3cc9f645db24f61af31b0`, matching ASUS's published
  value.

Disassembly used capstone (SPARC big-endian) and Ghidra. No firmware is included in this repository.

## Package and container

- The Windows updater is an x64 exe with an embedded RAR5. Its configuration selects `Novatek/nvt_usbMS_api.dll`
  (`IsScaler=1`). The package also carries USB hub (RTS5411S) and USB-C PD (RTS5450M) payloads.
- `USBFlashDriveUpdate/XG32UCWMG.bin` (MCM105, `0x331B80` bytes) is a Novatek `\x7fNVTSC_IMG` container:
  - 16 chunks, each with a `0x20`-byte header: big-endian `u32 [flash_addr, size, csum, flags=0x04000000]` plus 16
    reserved bytes. The first header is at `0x20`, and the chain ends exactly at end-of-file.
  - **Checksums:** per chunk, `csum = sum(payload) & 0xFFFF`. For the USB-stick path there's a whole-file 16-bit sum
    in the filename. There's **no signature, encryption or rollback check**.
  - The Leon2M runtime is chunk 5 (flash `0x246000`, `0x1F0000` bytes) plus chunk 6 (flash `0x436000`, `0x15580`
    bytes), giving runtime VA `0x000000`–`0x20557F` (VA = flash − `0x246000`).
  - [`tools/firmware/nvtsc_img.py`](../tools/firmware/nvtsc_img.py) parses and re-serialises the container
    byte-identically (round-trip verified on MCM105).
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
- Address = `0xCF000000 | ((bankTable[blk] + reg) << 2)`, with the bank table at `0x1F2410`.

## Findings that matter for the blur

- **Scaler init `0x100524`** sets block 9 control once:
  - `0x20` bit 7 (at `0x1005AC`), `0x24 = 0`, `0x54 = 2`, `0x6E = 7`, `0x88 = 0x10`, `0x8E = 3`, `0x90` bits, plus clocks.
  - It's mode-independent, which is why a live write to `0x20` persists.
- **ModeSel writes per mode:**
  - Block 9 geometry and control (`0x50`/`0x51`/`0x54`/`0x6E`/`0x86`/`0x88`/`0x8D`/`0xC4`).
  - Block 0: width 3840, height 1080, `0x90 |= 0x20`, `0x91` bit 0 = 1 with bits [2:1] = 0, and ratio `0x92`/`0x94`.
  - 4K 240 Hz and Boost take the same long path and set the control bits **identically**. Only geometry and ratio
    differ.
  - Registers `0x54`/`0x62`/`0x6F`/`0xBE` are rewritten continuously by this code family (`0x1029FC`–`0x103930`),
    which explains why writes to them snap back.
- **No coefficient upload to the scaler.** There are no loops writing variable data into block 8/9 or into D003. D003
  has step/size/bypass registers only.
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

## Flash route (documented, unused)

The NT68500 family can be flashed without a programmer through the built-in USB-stick updater:
- A correctly named image goes on a FAT32 stick in the Service USB port.
- Both the ISP controller and Leon2M verify the whole-file checksum and header **before** erasing, so a malformed
  image aborts safely.

A code cave exists at VA `0x1FBCB8` (3840 zero bytes), and a hook point was identified at `0x14778C` (in the
mode-change detector).

None of this was used. No register fix was found worth making permanent, and the one candidate patch (`0x20 = 0x82` at
init) is an approximation that was declined.
