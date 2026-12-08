$ErrorActionPreference = 'Stop'

$distroName = 'Ubuntu-22.04'
$vhdPath = 'D:\Ubuntu-22.04\ext4.vhdx'
$logPath = Join-Path $PSScriptRoot 'compact_wsl_vhd_admin.log'
$diskpartScriptPath = [System.IO.Path]::ChangeExtension($logPath, '.diskpart.txt')

$source = @'
using System;
using System.Runtime.InteropServices;
public static class NativeCompactVhd {
  [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
  public static extern uint GetCompressedFileSizeW(string lpFileName, out uint lpFileSizeHigh);
}
'@
Add-Type -TypeDefinition $source -ErrorAction SilentlyContinue

function Get-SizeOnDisk([string]$Path) {
    $item = Get-Item -LiteralPath $Path
    $high = 0
    $low = [NativeCompactVhd]::GetCompressedFileSizeW($Path, [ref]$high)
    $sizeOnDisk = ([int64]$high -shl 32) -bor $low
    [pscustomobject]@{
        Path = $Path
        Length = $item.Length
        SizeOnDisk = $sizeOnDisk
        LastWriteTime = $item.LastWriteTime
    }
}

function Get-SparseStateText([string]$Path) {
    $output = fsutil sparse queryflag $Path 2>&1 | Out-String
    $output.Trim()
}

Start-Transcript -Path $logPath -Force
Write-Host '== Before =='
Get-SizeOnDisk -Path $vhdPath | Format-List
Get-SparseStateText -Path $vhdPath

Write-Host '== Shutdown WSL =='
wsl --shutdown
Start-Sleep -Seconds 3

Write-Host '== Disable Sparse Before Compact =='
wsl --manage $distroName --set-sparse false --allow-unsafe

@"
select vdisk file="$vhdPath"
attach vdisk readonly
compact vdisk
detach vdisk
exit
"@ | Set-Content -LiteralPath $diskpartScriptPath -Encoding ASCII

Write-Host '== DiskPart Compact =='
diskpart /s $diskpartScriptPath

Write-Host '== Enable Sparse =='
wsl --manage $distroName --set-sparse true --allow-unsafe

Write-Host '== After =='
Get-SizeOnDisk -Path $vhdPath | Format-List
Get-SparseStateText -Path $vhdPath
Stop-Transcript
