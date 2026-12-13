# Read-only media check. Specify -Build OSD for the menu switch.
# No raw disk handle, writes, volume changes or monitor access.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidatePattern('^[A-Za-z]$')][string]$Letter,
    [ValidateSet('OSD', 'Automatic')][string]$Build = 'Automatic'
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$Letter = $Letter.ToUpperInvariant()
$root = $Letter + ':\'
$expectedName = 'XG32UCWMG.bin'
$expectedHash = if ($Build -eq 'OSD') {
    '8f5ad4632b9c23272c619d0e5efc69c4b17ce875d636c33cb96dc7067ee54f94'
} else {
    '6928011f175d6a52ef2bb89405850a0226f67a451ab93da9e3e095f684d370b1'
}
$issues = [System.Collections.Generic.List[string]]::new()
try {
    $part = Get-Partition -DriveLetter $Letter
    $disk = $part | Get-Disk
    if ($disk.BusType -ne 'USB' -or $disk.IsBoot -or $disk.IsSystem -or $disk.IsOffline) {
        throw 'Use an online USB data drive on the PC. System drives are excluded.'
    }
    $vol = Get-Volume -DriveLetter $Letter
    Write-Output ("{0}  USB  {1:n0} bytes  {2}  {3}  {4} bytes per cluster  {5}" -f
        $root,$disk.Size,$disk.PartitionStyle,$vol.FileSystem,$vol.AllocationUnitSize,$vol.HealthStatus)
    if ($disk.HealthStatus -ne 'Healthy' -or $vol.HealthStatus -ne 'Healthy') {
        $issues.Add('Windows detected a storage issue.')
    }
    if ($disk.PartitionStyle -ne 'MBR' -or $disk.NumberOfPartitions -ne 1 -or $part.PartitionNumber -ne 1) {
        $issues.Add('The offline test uses a single MBR partition.')
    }
    if ($vol.FileSystem -ne 'FAT32') {
        $issues.Add('ASUS specifies FAT32 for the USB drive procedure.')
    }
    if ($disk.LogicalSectorSize -ne 512 -or $vol.AllocationUnitSize -notin @(512,1024,2048,4096,8192,16384,32768)) {
        $issues.Add('The sector or cluster size is outside the tested range.')
    }
    # Count the root entries, including hidden ones. Do not list names or open unrelated files.
    $entries = @(Get-ChildItem -LiteralPath $root -Force)
    $files = @($entries | Where-Object { -not $_.PSIsContainer })
    $prefixed = @($entries | Where-Object { $_.Name -like 'XG32UCWMG*' })
    $exact = @($files | Where-Object { $_.Name -ceq $expectedName })
    Write-Output ("Root files {0}. Names that start with the model {1}. Exact files {2}." -f
        $files.Count, $prefixed.Count, $exact.Count)
    if ($exact.Count -ne 1) { $issues.Add("Expected one $expectedName in the root.") }
    if ($prefixed.Count -gt 1 -or $files.Count -gt 1) {
        $issues.Add('More than one file or possible match in the root. Extensions can be misleading.')
    }
    if ($exact.Count -eq 1 -and $issues.Count -eq 0) {
        $item = $exact[0]
        if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $item.Length -ne 3324800) {
            throw 'Unexpected file type or length.'
        }
        if ((Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash -ne $expectedHash) {
            throw "The file does not match the MCM103 $Build prerelease."
        }
        $tool = Join-Path $PSScriptRoot 'check_usb_layout.py'
        $map = @(& py -3.12 -I -B $tool $item.FullName)
        if ($LASTEXITCODE -ne 0) { throw 'Could not verify the file allocation map.' }
        if ($map.Count -lt 1 -or $map[0] -notlike "MCM103 $Build hash matches.*") { throw 'The version changed during the check.' }
        Write-Output $map[0]
        $again = Get-Partition -DriveLetter $Letter | Get-Disk
        $after = @(Get-ChildItem -LiteralPath $root -Force | Where-Object {
            -not $_.PSIsContainer -or $_.Name -like 'XG32UCWMG*'
        })
        if ($after.Count -ne 1 -or $after[0].Name -cne $expectedName -or
            $disk.UniqueId -ne $again.UniqueId -or $disk.Number -ne $again.Number -or
            (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash -ne $expectedHash) {
            throw 'The drive or file changed during the check.'
        }
    }
} catch {
    $issues.Add($_.Exception.Message)
}
if ($issues.Count) {
    $issues | ForEach-Object { Write-Output ('STOP. ' + $_) }
    exit 1
}
if ($Build -eq 'OSD') {
    Write-Output 'PASS. MCM103 OSD file and layout only. Check the monitor model and version separately. Recovery is unverified.'
} else {
    Write-Output 'Automatic build. Media checks only. Do not flash.'
}
exit 0
