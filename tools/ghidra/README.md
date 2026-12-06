# Reproducing the firmware analysis

The firmware isn't in this repository. Everything used for the static analysis can be regenerated from the official
ASUS package in a few minutes. The Ghidra auto-analysis takes longer, roughly 5–15 minutes depending on the machine.

## 1. Get the firmware

Download `ASUS_XG32UCWMG_MCM105.zip` from the ASUS XG32UCWMG support page (BIOS & Firmware). Its SHA-256 is
`5e413af3c4b1238f7317db6924b830a923e2ad3264c3cc9f645db24f61af31b0`. Unzip it; the scaler container is
`USBFlashDriveUpdate/XG32UCWMG.bin`.

## 2. Extract the images

```
py -I tools/firmware/nvtsc_img.py verify          XG32UCWMG.bin
py -I tools/firmware/nvtsc_img.py extract-runtime XG32UCWMG.bin MCM105-main-runtime.bin
py -I tools/firmware/nvtsc_img.py flash-image     XG32UCWMG.bin MCM105-flash.bin
```

The commands produce:
- `MCM105-main-runtime.bin`: the Leon2M main program, base 0 (VA = file offset), `0x205580` bytes. All runtime
  addresses in the docs refer to this.
- `MCM105-flash.bin`: chunks laid out at their flash addresses. Ghidra's prep script reads the shared-service
  runtime (flash `0x206000`, mapped at `0xA0028000`) from it.

Both are byte-identical to the files used during the investigation (checked by SHA-256).

## 3. Disassembly listings

```
pip install capstone
py tools/firmware/export_disasm.py MCM105-main-runtime.bin asm/
```

This writes 19 annotated `.asm` listings (mode selection, register helpers, panel setup, DFR, T-CON update,
resample-step setters, …) plus `function-index.json`. They're byte-identical to the original dumps.

The static block 9 write scans are [`tools/uart-bench/scan_b9writes.py`](../uart-bench/scan_b9writes.py) and
`scan_b9all.py`. Set the environment variable `FW_RUNTIME=MCM105-main-runtime.bin` before running them.

## 4. Ghidra project

```
pwsh -File tools/ghidra/run_ghidra.ps1 -Ghidra C:\ghidra_12.0.2_PUBLIC -Runtime MCM105-main-runtime.bin -Flash MCM105-flash.bin
pwsh -File tools/ghidra/run_ghidra.ps1 -Ghidra C:\ghidra_12.0.2_PUBLIC -Runtime MCM105-main-runtime.bin -Flash MCM105-flash.bin -Fix
```

The hand-made parts are in this folder:

| File | What it adds on top of auto-analysis |
|---|---|
| `GhidraPrepare.java` | Memory map: shared-service runtime at `0xA0028000`, DRAM globals `0xA8000000`, scaler MMIO `0xCF000000` (volatile). Function seeds, a SPARC `save` prologue scan, and the first function names |
| `ghidra-seeds.txt` | Function entry points found during tracing (Ghidra misses many on its own) |
| `GhidraFix.java` | Corrected function bounds, names and signatures for the key routines: `ScalerWrite8/16`, `ScalerMask8`, `ScalerRead8/16`, `drv_Scaler_ModeSel`, `drv_Disp_ConfigPostScaler`, `DisplayModeWorkflow`, `GeometryApply`, `ScalerInput/OutputGeometry`, `DebugPrintf`, pixel-clock get/set, panel config getters |
| `GhidraExport.java`, `ExportAddresses.java` | Decompile the key functions (or any given addresses) to `.c` files |

Ghidra version used: 12.0.2, processor `sparc:BE:32:default`.

For the full list of identified addresses, see [docs/07 – Firmware analysis](../../docs/07-firmware-analysis.md).
