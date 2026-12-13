# 09 – Other monitors and the wider picture

We tested [one XG32UCWMG with MCM103](22-osd-hardware.md).
Compatibility with other models is unknown. **Use at your own risk.**

ASUS lists different maximum refresh rates at 1080p for the
[XG32UCWMG](https://rog.asus.com/monitors/27-to-31-5-inches/rog-strix-oled-xg32ucwmg/spec/)
(480 Hz) and the [XG32UCWG](https://rog.asus.com/monitors/27-to-31-5-inches/rog-strix-oled-xg32ucwg/spec/)
(330 Hz). Their [firmware files](15-external-diagnostics.md#which-monitors-match)
also identify different scalers, NT68575 and NT68507 respectively.
For an XG32UCWMG running MCM105, see the [downgrade test limits](20-osd-toggle.md#compatibility).

## Same panel family, same symptom

The 32" 4K 240 Hz / 1080p 480 Hz WOLED panel is shared by several monitors. Public reports (web research, Dec 2026):

- **LG UltraGear 32GS95UE.** XDA's close-up photos of its dual mode show the same **horizontal-only** smoothing, with
  vertical doubling clean.
- **ASUS ROG Swift PG32UCDP.** Same behaviour reported. A Blur Busters forum request for a firmware fix went
  unanswered. The XG32UCWMG firmware even contains a `PG32UCDP_NT68580` build string, suggesting shared code.
- **General.** PC Gamer's coverage of dual-mode monitors describes interpolation in the low-resolution mode as the
  norm. The Alienware AW2725QF (an LCD) is the one probable exception.

The original review found no verified vendor fix. These reports do not establish a common hardware limit.

## Related reverse-engineering work (Novatek NT68500 family)

- [schlarpc/asus-pg42uq-firmware-re](https://github.com/schlarpc/asus-pg42uq-firmware-re) covers the ASUS PG42UQ with
  an NT68552. It confirms the same Leon2M console (UART `0xC00B0000`, `MDBG >>`, `mdw`/`wmem`), the core layout, and
  the USB-ISP protocol.
- [zhubaohi/neo-g9-49-dp-ddcci](https://github.com/zhubaohi/neo-g9-49-dp-ddcci) covers the Samsung Neo G9 (NT68500
  family), including the `NVTSC_IMG` format and the USB-stick firmware update route.

## If you own one of these monitors

Use the [column test](../tools/column-test.html) to check a specific unit. The register addresses and
measurements here apply to the XG32UCWMG. Do not transfer them to another model.
