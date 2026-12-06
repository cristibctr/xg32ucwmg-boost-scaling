Firmware inspection found direct evidence of a Novatek scaler and an LG Display T-CON update interface. The source of horizontal blur remains unconfirmed. A firmware fix is still possible, but this inspection does not establish one. Later code tracing and synthetic execution are recorded in [the current trace status](code-trace/trace-status.md).

Inspection date: 8 November 2026. All work was static. No updater, driver, DLL, or monitor command was run. No firmware was changed.

**Official package**

The [ASUS firmware API](https://www.asus.com/support/api/product.asmx/GetPDBIOS?website=global&model=XG32UCWMG&cpu=&osid=0) listed MCM105, released 13 May 2026. The downloaded [official archive](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/ASUS_XG32UCWMG_MCM105.zip?model=XG32UCWMG) has 26,190,947 bytes. Its SHA-256 matches ASUS:

`5e413af3c4b1238f7317db6924b830a923e2ad3264c3cc9f645db24f61af31b0`

The release notes do not name an integer-scaling change.

The Windows updater is an x64 PE executable with an embedded RAR5 archive. 7-Zip extracted it without execution. Its configuration selects `Novatek/nvt_usbMS_api.dll` with `IsScaler=1`. This is direct package evidence for the scaler vendor.

**Firmware findings**

Offsets below are zero-based byte offsets in `USBFlashDriveUpdate/XG32UCWMG.bin`. They also apply to the OneKey scaler image, which contains the same bytes at its start.

| Offset | Exact text | Meaning and limit |
|---|---|---|
| `0x203A39` | `Scaler NT68575` | The firmware names this scaler. A physical chip marking remains unverified. |
| `0x221AA8` | `OLEDIIC_Set_DFR_Ready Set Data 0x03` | Contains a panel-interface DFR control message. |
| `0x221AD0` | `OLEDIIC_Set_DFR_Display Set Data 0x02` | Contains another DFR control message. |
| `0x221D90` | `LGD FW(T-Con) status : NO_UPDATE` | Contains T-CON update-state text. |
| `0x221E08` | `I2C update Task normal finish` | Suggests an I2C update path. Execution and target data remain untraced. |
| `0x242428` | Build string contains `PG32UCDP_NT68580` | Shared code or another processor component is possible. This does not prove an NT68580 is fitted. |

Other messages include T-CON Ready, Busy, Retry, and Error states, plus next-data address and size fields. This is stronger evidence of update-interface support than the handoff had. It does **not** prove that MCM105 writes T-CON firmware, that the code is active on this model, or that it can change scaling.

The scaler container begins with `7F 4E 56 54 53 43 5F 49 4D 47` (`\x7fNVTSC_IMG`). It contains readable strings and code-like data. No ELF header was found. Early bytes resemble 8051 instructions; later build strings identify Leon2M and Leon2S components. A full architecture and memory-map analysis is still required. The PC updater's x64 architecture does not identify the monitor CPU.

The image contains both `MCM105` and `MCM305` version strings, dated 24 March 2026. Their selection conditions are unknown.

**Payloads**

| File or component | Size | Finding |
|---|---:|---|
| USB `XG32UCWMG.bin` | 3,349,376 bytes | Novatek scaler container |
| OneKey `ASUS_XG32UCWMG_V105.bin` | 3,407,872 bytes | USB image plus 58,496 bytes of `FF` padding |
| `Novatek/ASUS_XG32UCWMG_V105.bin` | 3,407,872 bytes | Identical to the OneKey root copy |
| `Hub/RTS5411S_...bin` | 65,536 bytes | Separate USB hub payload, selected by Hub configuration |
| `PD/RTS5450M_...bin` | 131,072 bytes | Separate USB-C PD payload, selected by PD configuration |
| `MCU/.../test file/c071_tof_V08.bin` | 129,032 bytes | Bundled MCU test payload; not selected by the main configuration |

No separately named T-CON payload was found. Embedded T-CON data inside another image has not been excluded. Bundled libraries and test files do not prove fitted hardware or active update targets.

**Comparison with MCM103**

The [official MCM103 archive](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/XG32UCWMG/ASUS_XG32UCWMG_MCM103.zip) remains downloadable. Its computed SHA-256 is `fa88fd685579af8df3a3d27ff137cdd21b03fcb97f3399f62756a61f9c74d60e`. An independent ASUS-published checksum for this older package was not obtained. The checked MCM104 filename returned HTTP 404.

MCM103 already contains the NT68575 label, LG T-CON update messages, DFR messages, and PG32UCDP_NT68580 build strings. One contiguous region of 800,216 bytes is identical:

- MCM105: `[0x2564F2, 0x319ACA)`.
- MCM103: `[0x2504F2, 0x313ACA)`.
- Region SHA-256: `aa51aa098b08a63ca1518543651e3f2e7365f0bd351a153d3a6e404e98e446ee`.

This region includes the Leon2S build string and scaling-related text. It does not cover the full image. Changed code or settings elsewhere can still affect scaling.

**Answers to the four questions**

1. **Responsible component:** unresolved. Novatek scaler involvement and panel-interface DFR control now have direct firmware evidence. Neither identifies where horizontal expansion occurs.
2. **Horizontal versus vertical blur:** the [LG Display patent](https://patents.google.com/patent/US20240221680A1/en) describes horizontal resizing and paired gate-line driving for vertical expansion. It permits the resizer in the T-CON or upstream image-supply unit. It does not specify an interpolation kernel or prove this monitor uses that design.
3. **Firmware fix:** unresolved. Update-interface messages weaken a categorical claim that all panel-side logic is immutable. They do not establish adjustable scaling coefficients or nearest-neighbor support.
4. **Obtain, inspect, or modify:** official scaler binaries can be obtained and inspected. An independent T-CON image, source code, register map, image-integrity rules, and a valid modified image have not been established.

The next useful analysis is to map the container's processor sections, trace references to the DFR and T-CON update messages, and identify the horizontal scaler's register writes. Board photographs must then resolve NT68575 versus NT68580 labels. No usable chip photograph was obtained in this pass. No filter-coefficient table or nearest-neighbor control was identified. A string search cannot establish that either is absent.

For ASUS engineering: In full-screen FHD 480 Hz mode, does the Novatek scaler or LG T-CON expand 1920 columns to 3840? Does that block support sample duplication or programmable coefficients? Does the public MCM update carry T-CON firmware, and can it change that block?

The accompanying evidence bundle contains the source API response, both USB firmware images, the MCM105 OneKey scaler image, selected updater configuration, the inspection script, comparison data, and extracted string evidence. These files support further inspection; they are not a modified update package.
