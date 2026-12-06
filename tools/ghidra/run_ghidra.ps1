# Headless Ghidra import + analysis of the Leon2M runtime, with the hand-made memory map, seeds and names.
# Usage:
#   pwsh -File run_ghidra.ps1 -Ghidra <ghidra_install_dir> -Runtime MCM105-main-runtime.bin -Flash MCM105-flash.bin [-Project dir] [-Fix]
# Make the two .bin files with tools/firmware/nvtsc_img.py (extract-runtime / flash-image).
#   -Fix   re-run only GhidraFix.java (function bounds, names, signatures) on an existing project, no re-analysis.
param(
    [Parameter(Mandatory)] [string]$Ghidra,
    [Parameter(Mandatory)] [string]$Runtime,
    [Parameter(Mandatory)] [string]$Flash,
    [string]$Project = "ghidra-project",
    [string]$Decompiled = "decompiled",
    [switch]$Fix
)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$headless = Join-Path $Ghidra "support/analyzeHeadless.bat"
New-Item -ItemType Directory -Force $Project | Out-Null
if ($Fix) {
    & $headless $Project XG32 -process (Split-Path -Leaf $Runtime) -scriptPath $here `
        -preScript GhidraFix.java -noanalysis
} else {
    & $headless $Project XG32 -import $Runtime -processor "sparc:BE:32:default" -scriptPath $here `
        -preScript GhidraPrepare.java $Flash (Join-Path $here "ghidra-seeds.txt") `
        -postScript GhidraExport.java $Decompiled -analysisTimeoutPerFile 300
}
exit $LASTEXITCODE
