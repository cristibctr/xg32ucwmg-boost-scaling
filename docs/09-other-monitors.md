# 09 – Other monitors and the wider picture

The [hardware result](22-osd-hardware.md) applies only to the XG32UCWMG
with MCM103. A shared panel or similar model name does not establish
firmware compatibility. Do not try this image on another monitor.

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
