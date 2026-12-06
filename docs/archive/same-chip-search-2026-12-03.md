# Same-chip duplication search, 3 December 2026 (session 2)

Continues `SESSION-HANDOFF.md` "Resume here". No monitor access. No firmware flashed, no live register written. Downloads only with the owner's approval.

## Question

Is there verified evidence, from an NT68575 programming reference or from same-chip stock firmware on a monitor that demonstrably duplicates columns at 2×, that block 9 can copy each input column twice while keeping the 3840 × 1080 internal timing?

## Result so far

**No public evidence meets the criterion.** Only two dual-mode monitors are confirmed sharp in the half-resolution mode (Tanalin, updated 2026-11-21): Alienware AW2725QF and ASUS XG27UCGR. The XG27UCGR uses NT68507A and its high-refresh panel profile is 1920 × 1080, so its sharpness does not come from a scaler duplicating to 3840 columns. No public scaler identification or firmware file exists for the AW2725QF. Every other ASUS dual-mode model on the list blurs horizontally, including the RGB-stripe WOLED PG27UCWM and PG32UCWM.

## Local checks

Keyword scan of three stock images for `pre-scal`, `dup`, `nearest`, `bilinear`, `interp`, `filter`, `phase`, `tap`, `zoom`, `NT685`…: no string names a horizontal interpolation or duplication mode. Script: `strscan.py` (session scratch, reproduced in the table below).

| Image | Scaler label | Relevant strings |
| --- | --- | --- |
| XG32UCWMG MCM103 | `Scaler NT68575` | `drv_PRESCALER_FIFOCheck`, `Pre-scaler FIFO 1..4`; `Initial NT68580 GTX and eDP`; `This function is not supported in NT68580 !`; DDR config `NT68580_PG32UCDP_LP4_3733_…_20250508` |
| PG32UCDP MCM106 | `Scaler NT68581` | Same pre-scaler FIFO strings; same NT68580 strings; DDR config `NT68580_ASUS_32LP4_3733_…_20240410` |
| XG27UCGR MCM102 | `Scaler NT68507A` | No pre-scaler FIFO strings; DDR config `NT68507_ASUS_XG32UCWG_MAU_32DDR3_2072_…_20241209` |

- **Shared SDK banner.** XG32UCWMG MCM103 and PG32UCDP MCM106 carry the identical banner `version: 186c1bb05d3-PG32UCDP_NT68580 commit: 2024-03-22 15:39:19`, with identical Leon2M (19:43:17) and Leon2S (19:42:23) release-build times. Aligning the two files on each banner and comparing 4 KB windows shows the surrounding code is not byte-identical (relinked). The banner identifies a common NT68580 SDK branch for the NT68575 and NT68581 products. It does not prove identical silicon or an identical block 9 register map.
- **XG32UCWG lead.** The XG27UCGR image names a DDR configuration for `XG32UCWG`, which suggests the XG32UCWG (LG WOLED, 4K 165 Hz / FHD 330 Hz) shares the NT68507 family with the sharp XG27UCGR. Unverified until its firmware is inspected.

## Web searches (all negative)

- `NT68575`, `NT68580`, `NT68581` datasheet or register terms: only NT68667 / NT68665 / NT68625 / NT68520 documents surface.
- SDK symbols `drv_Scaler_ModeSel`, `drv_PRESCALER_FIFOCheck`, `SYSAPI_ChangePanelParamsByIdx`: no public hit.
- AW2725QF scaler or teardown: none. Dell's AW2725QF driver page lists only DDPM, AWCC, Dell Display Manager and an INF monitor driver. No standalone firmware image.
- `LW315AQK-ESG1` / `LM315AQK` specification: no LG Display datasheet or Panelook entry. TFTCentral's 32GS95UE review gives the panel as LM315AQK-ESG1 (WOLED, 3840 × 2160, 240 Hz) without interface detail. No public source documents a 1920-column input mode. Time-boxed; not pursued further.

## ASUS firmware listings (metadata only, from the GetPDBIOS API)

| Model | Dual-mode result (Tanalin) | Latest package | Size | ASUS SHA-256 |
| --- | --- | --- | --- | --- |
| XG32UCWG | Not listed (LG 32GX850A, likely same panel class, blurs horizontally) | MCM105, 2026-05-20 | 24.52 MB | `5a499464499fd043b3e4b453bc36b60c8d82f988a208b036e347c60de3535803` |
| XG27UCG (Gen 1) | Blur | MCM106, 2026-08-18 | 2.16 MB | `5c6b6fc19fa1d7675b279ff0155e55198611687bf7f2bcab0e1614eb7e4592c7` |
| PG32UCWM | Blur horizontally, integer vertically | MCM102, 2026-07-15 | 26.4 MB | `208814aa3db32cd1752512786bc61f0b44776e6136a8b808362695676a31e5b7` |
| PG27AQWP-W | Blur horizontally, integer vertically | MCM107, 2026-11-13 | 23.73 MB | not supplied for MCM107 |
| PG27UCWM | Blur horizontally | none listed | | |
| XG27JCG | Blur horizontally | none listed | | |

## Sources

- [Tanalin, Integer scaling in dual-mode monitors (2026-11-21)](https://tanalin.com/en/integer-scaling/dual-mode-monitors/)
- [Dell AW2725QF drivers page](https://www.dell.com/support/product-details/en-us/product/aw2725qf-monitor/drivers)
- [TFTCentral LG 32GS95UE review](https://tftcentral.co.uk/reviews/lg-32gs95ue)
- [ASUS firmware API](https://www.asus.com/support/api/product.asmx/GetPDBIOS?website=global&model=XG32UCWG&cpu=&osid=0)
