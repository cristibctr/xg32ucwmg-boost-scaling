# 09 – Other monitors and the wider picture

## Same panel family, same symptom

The 32" 4K 240 Hz / 1080p 480 Hz WOLED panel is shared by several monitors. Public reports (web research, Dec 2026):

- **LG UltraGear 32GS95UE.** XDA's close-up photos of its dual mode show the same **horizontal-only** smoothing, with
  vertical doubling clean.
- **ASUS ROG Swift PG32UCDP.** Same behaviour reported. A Blur Busters forum request for a firmware fix went
  unanswered. The XG32UCWMG firmware even contains a `PG32UCDP_NT68580` build string, suggesting shared code.
- **General.** PC Gamer's coverage of dual-mode monitors describes interpolation in the low-resolution mode as the
  norm. The Alienware AW2725QF (an LCD) is the one probable exception.

No vendor firmware is known to give true integer scaling in this panel's 1080p/480 Hz mode. This fits a limit in
the scaler hardware rather than an ASUS settings choice.

## Related reverse-engineering work (Novatek NT68500 family)

- [schlarpc/asus-pg42uq-firmware-re](https://github.com/schlarpc/asus-pg42uq-firmware-re) covers the ASUS PG42UQ with
  an NT68552. It confirms the same Leon2M console (UART `0xC00B0000`, `MDBG >>`, `mdw`/`wmem`), the core layout, and
  the USB-ISP protocol.
- [zhubaohi/neo-g9-49-dp-ddcci](https://github.com/zhubaohi/neo-g9-49-dp-ddcci) covers the Samsung Neo G9 (NT68500
  family), including the `NVTSC_IMG` format and the USB-stick firmware update route.

## If you own one of these monitors

- **1080p @ 480 Hz will be horizontally soft.** That's fixed in the scaler hardware; no setting fixes it.
- **OSD Sharpness** works on the already-stretched image. Values above 50 sharpen and below 50 soften. It can't restore
  exact doubling.
- **If you have UART access** (monitor opened), `wmem 0xCF01F480 0x82` gives crisp hard edges until power-off. Read
  [02](02-hardware-and-console.md) first.
- **What would actually help:** a scaler with a copy mode, or a panel that accepts half-width rows. That's a hardware
  design decision for monitor makers. It's worth asking for when buying, and worth reporting to the vendor.
