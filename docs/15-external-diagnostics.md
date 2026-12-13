# NT68575 external diagnostics

13 December 2026. **No public NT68575 register map or supported external register
reader was found.** No second monitor checked here had both a confirmed NT68575
and a documented procedure for reading live scaler registers over USB or DisplayPort.
This leaves the [internal UART](02-hardware-and-console.md) as the only verified
route for direct register reads on the tested unit. The search did not rule
out a manufacturer service tool. The [OSD switch](22-osd-hardware.md) works
with the case closed and needs no external register reader.

## Which monitors match?

The table uses the factory menu text next to the panel model in the stock files.
Offsets are hexadecimal byte positions in the complete `NVTSC_IMG` file.
These labels identify the firmware target. Physical chip markings remain unverified.

| Monitor | Firmware | Scaler label | Offset of `Scaler` |
|---|---|---|---|
| [XG32UCWMG](https://www.asus.com/us/supportonly/xg32ucwmg/helpdesk_bios/) | MCM103 | NT68575 | 1FDF41 |
| XG32UCWMG | MCM105 | NT68575 | 203A39 |
| [XG32UCWG](https://rog.asus.com/monitors/27-to-31-5-inches/rog-strix-oled-xg32ucwg/helpdesk_bios/) | MCM105 | NT68507 | 1EA7E9 |
| [PG32UCDP](https://rog.asus.com/monitors/27-to-31-5-inches/rog-swift-oled-pg32ucdp/helpdesk_bios/) | MCM106 | NT68581 | 1E47A1 |
| XG27UCGR | MCM102 | NT68507A | 1CBF49 |

**The two XG32 models use the same Windows updater library.** Both MCM105 packages
contain `Novatek/nvt_usbMS_api.dll` with SHA-256
`256d14798b256ccd799dbb9896e74205094a31b0a4d2d2f7902de2a2e4237a6d`.
The different scaler labels show why this match alone cannot identify a chip.
The PG32UCDP MCM106 updater uses `NvtI2C.dll` and `Writer_VC_API.dll` instead.
NT68580 appears in the shared software. It is insufficient to identify either chip.

Additional checks of the PG32UCWM, PG27UCDM, PG27AQWP-W, PG32UCDMR, PG27AQDP,
XG27UCDMG, XG32UCDS, XG27ACDNG and XG27ACDMS packages found
`WinOperateCScaler.dll` and Realtek references. These checks do not identify
the installed chips. The [MSI OLED firmware survey](https://github.com/SergeyZh/mpg-341cqpx-qd-oled-re/blob/main/docs/msi-oled-scaler-research.md)
lists several NT685xx targets. None of its listed targets is NT68575.

## Cross-check of the XG32UCWG

The [ASUS package listing](https://www.asus.com/support/api/product.asmx/GetPDBIOS?website=global&model=XG32UCWG&cpu=&osid=0)
gave MCM105 ZIP SHA-256 `5a499464499fd043b3e4b453bc36b60c8d82f988a208b036e347c60de3535803`.
The verified archive contained `USBFlashDriveUpdate/XG32UCWG.bin` with SHA-256
`61dc84653ae37325ba23af60787ce7489a015f55d8edf42c570ffab7cbf0912a`.
The checks used the analysis functions directly. The command line tools accept
only their original file lists. No updater ran.

- Join the chunks at flash addresses `108000` and `2F8000`. The main program
  has a different bank table from the XG32UCWMG. Its Get VCP F0 handler at
  `0BCA20` checks the sign of a settings word. It gives no block 9 reading.
- The [direct call scan](../tools/firmware/trace_offsets.py) used word writer
  `0F8250` and reader offsets `-234, +170, +280, +54C`. It resolved 112 read
  and 224 write calls. None overlaps F0 through FB. This is a separate comparison
  from the [eight original images](13-f0-limits.md).
- The [embedded USB check](../tools/firmware/compare_scalers.py) at `211B18`
  found two comparison chains at relative offsets `38C8` and `390B`, and a switch
  at `4B22`. Their command sets match the [XG32UCWMG checks](12-f0-and-access.md).
  The check covers these handlers only.

## Service tools and next decision

The [ASUS software listing](https://www.asus.com/us/supportonly/xg32ucwmg/helpdesk_download/)
includes DisplayWidget Center. It gives no block 9 read procedure. An
[Acer service manual](https://www.manualslib.com/manual/3501966/Acer-Cg437k-S.html?page=24)
describes an NT68500 programming mode for firmware updates. The
[PG42UQ investigation](https://github.com/schlarpc/asus-pg42uq-firmware-re/blob/main/usb_surface.md)
covers another hub and an NT68552. Neither source verifies live register access here.

Before opening the case, request a supported read method from
[ASUS](https://www.asus.com/ro/support/contact/troubleshooting/) or a register
description from [Novatek](https://www.novatek.com.tw/en-global/CsrForm/csr_stakeholder/Index/33).
A suggested question follows.

> The ASUS XG32UCWMG with MCM103 identifies its scaler as NT68575. At 1920 × 1080
> and 480 Hz, a vertical line spreads across several output columns. Can you provide
> a supported way to read scaler block 9 over USB or DisplayPort without opening the
> monitor? Can you confirm the functions of bit 0 at offset F0 and the five possible
> register pairs at F2 through FB, or identify a horizontal pixel duplication setting?

Later tests used the UART connection to [separate the five pairs](16-boost-position.md)
and [identify the pixel copy control](17-boost-copy.md). The firmware work
also checked the limits of [external USB recovery](19-usb-recovery.md).
