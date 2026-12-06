Two exact resample-step setters are now identified in the MCM105 image. Their use in the FHD480 display path is unconfirmed.

| Setter | Container offset | Main runtime address | Channel-0 state |
|---|---:|---:|---:|
| A | `0x15AEBC` | `0x109F5C` | `0xA8036324` |
| B | `0x15CE8C` | `0x10BF2C` | `0xA80362E4` |

Both routines calculate these unsigned fixed-point steps:

```c
horizontal_step = ((source_width  - 1u) << 16) / (destination_width  - 1u);
vertical_step   = ((source_height - 1u) << 16) / (destination_height - 1u);
```

Source fields are `+0x0C/+0x0E`; destination fields are `+0x16/+0x22`. Width/height roles are inferred from window setup and the split-at-half-width callers. These are analysis names, not recovered vendor symbols.

For channel 0, setter A writes horizontal/vertical steps at `0xD00301D4/0xD00301D0` or `0xD00381D4/0xD00381D0`, depending on the half selector. The base pointers come from the original firmware tables at runtime `0x1F42D4/0x1F42C8`.

Setter B writes the horizontal step at `0xD0032034` or `0xD003A034`. It writes the vertical step to both `0xD0032038` and `0xD003A038`. Both setters also change size and bypass/enable fields.

Twelve synthetic CPU runs passed. Each run executes the original SPARC routine and uses the original pointer tables. No function is mocked. The checks use zero initial MMIO and synthetic channel-0 state. The existing documented Unicorn JMPL workaround handles return instructions. No monitor is accessed.

| Synthetic conversion | Horizontal step | Vertical step |
|---|---:|---:|
| 1920x1080 to 1920x1080 | `0x10000` | `0x10000` |
| 1920x1080 to 3840x1080 | `0x7FF7` | `0x10000` |
| 1920x1080 to 3840x2160 | `0x7FF7` | `0x7FF0` |

The equation aligns the first and last sample positions. At an exact 2x size, its step differs from `0x8000`. A phase-step value alone does not establish whether the hardware uses bilinear filtering, nearest-neighbor sampling, or another filter. It cannot establish the visible result without the rest of the hardware configuration.

The immediate callers are at container `0x15F818` for A and `0x15F378` for B. They split windows at half the configured panel width. No direct CALL or Bicc branch to either caller was found in the scanned main-code range `0x20000..0x169000`. Searches for their raw runtime pointers also found no match in the complete container. This is a material limit: these may be unused library paths. Their presence does not prove that they cause FHD480 blur.

The search was guided by the independently authored [MSI firmware reconstruction project](https://github.com/Cainam-git/MPG321URX-FW-DECOMP/tree/a32a5da91b39a7bfa8a4cfa353f13863c19b0022), especially its `FUN_a010bee4` and `FUN_a010de54` functions. The ASUS results above were checked against ASUS bytes and CPU execution. MSI symbol names, chip compatibility, and matching claims were not assumed to apply to ASUS.

An older Novatek-authored [NT68667 datasheet, page 66](https://www.entegreci.com/wp-content/uploads/2019/04/NT68667FG.pdf) separately documents selectable horizontal and vertical interpolation, including duplication. Its register `0x064` is not a verified NT68575 filter selector. Some display-window offsets match the older design, but this does not establish interpolation-register compatibility. No patch is proposed.

Remaining requirement: prove which resampler is active during FHD480, then identify its filter selector or coefficients. The responsible IC and firmware-fix feasibility remain open.
