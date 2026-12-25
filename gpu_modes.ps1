# RTX 4070 SUPER, build verified by the owner's one-time trial.
# No installation, MOK changes, Secure Boot changes, automatic unlock, or VBIOS writes.
[CmdletBinding()]
param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$Entry = $null
$Commit = '2ffc3b0039d0e8cfc33d68e7f48dbfbd52e829f8'
$EfiHash = '2e269b6726a5253e62f0f6bc500dacbb52d69261172a41fa82a0b8165901662d'
$MokHash = '3c2827685c00ffca8ccbd906c4c9d214ba6d27267f924a6b39eb73cead233a2f'
$CoreHash = '062cb133a43135d708993eaaae7a8dedb52c8f53cc2fe4e314b2f33387e24686'
$ShimHash = 'e103c5d02657879f141b086ed703584d28bb9e2721b423333be085ee1b4d397b'
$MmHash = '30ea13138310f0819c1d875fcf3a6cdce8a1607cfd7578053a2df894a41630ae'
$PatchHash = '9bd6aeea2ecfac3c55b2d7ec606ffdd7f2249209031fd50df58b3272f7320fa1'
$Kit = Join-Path ([Environment]::GetFolderPath('Desktop')) 'RTX4070_SUPER_SecureBoot_BuildKit'
$PSExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$Bcd = Join-Path $env:SystemRoot 'System32\bcdedit.exe'
$Usb = 'F:\'
$Armed = 'F:\GPU-UNLOCK\ARMED.TXT'
$Auto = 'F:\GPU-UNLOCK\AUTO.TXT'
$RegPath = 'HKLM:\SOFTWARE\GPU-Unlock'

function Assert-Hash([string]$Path,[string]$Expected) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing: $Path" }
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Expected) {
        throw "Hash mismatch: $Path"
    }
}
function Invoke-Bcd([string[]]$BcArgs) {
    $out = & $Bcd @BcArgs
    if ($LASTEXITCODE -ne 0) { throw "bcdedit failed: $($BcArgs -join ' ')" }
    return $out
}
function Get-FirmwareText {
    return ((Invoke-Bcd -BcArgs @('/enum','{fwbootmgr}')) -join "`n")
}
function Get-BcdIds([string]$Output,[string]$Field) {
    $capture = $false
    foreach ($line in ($Output -split '\r?\n')) {
        if ($line -match ('^\s*' + [regex]::Escape($Field) + '\s+(\{[^}]+\})\s*$')) {
            $Matches[1]
            $capture = $true
        }
        elseif ($capture -and $line -match '^\s+(\{[^}]+\})\s*$') { $Matches[1] }
        else { $capture = $false }
    }
}
function Assert-NoOtherBootRequest {
    $seq = @(Get-BcdIds (Get-FirmwareText) 'bootsequence')
    if ($seq.Count -gt 0 -and ($seq.Count -ne 1 -or $seq[0] -ne $Entry)) {
        throw 'A different one-time firmware boot is scheduled. Nothing was changed.'
    }
}
function Set-WindowsDefault {
    Invoke-Bcd -BcArgs @('/set','{fwbootmgr}','displayorder','{bootmgr}','/addfirst') | Out-Null
    $order = @(Get-BcdIds (Get-FirmwareText) 'displayorder')
    if ($order.Count -eq 0 -or $order[0] -ne '{bootmgr}') {
        throw 'Could not verify Windows Boot Manager as the default. Do not restart.'
    }
}
function Clear-GpuBootRequest {
    Assert-NoOtherBootRequest
    $seq = @(Get-BcdIds (Get-FirmwareText) 'bootsequence')
    if ($seq.Count -eq 1 -and $seq[0] -eq $Entry) {
        Invoke-Bcd -BcArgs @('/deletevalue','{fwbootmgr}','bootsequence') | Out-Null
    }
    if (@(Get-BcdIds (Get-FirmwareText) 'bootsequence').Count -ne 0) {
        throw 'Could not verify cancellation of the one-time boot.'
    }
}
function Assert-Usb {
    $volume = Get-Volume -DriveLetter F
    $part = Get-Partition -DriveLetter F
    $disk = $part | Get-Disk
    if ($volume.FileSystem -ne 'FAT32' -or $volume.FileSystemLabel -ne 'GPUUNLOCK' -or
        $disk.BusType -ne 'USB' -or $disk.FriendlyName -notmatch 'Kingston.*DataTraveler' -or
        $part.PartitionNumber -ne 1) {
        throw 'F: is not the recorded Kingston GPUUNLOCK USB partition.'
    }
    $reg = Get-ItemProperty -LiteralPath $RegPath
    if ($reg.EntryGuid -ne $Entry -or $reg.Mode -ne 'usb' -or $reg.Shim -ne '1') {
        throw 'The recorded GPU Unlock installation does not match.'
    }
    if (-not $reg.VolumePath -or $reg.VolumePath -ne $volume.Path) {
        throw 'USB volume identity does not match the installation.'
    }
    $entryText = (Invoke-Bcd -BcArgs @('/enum',$Entry)) -join "`n"
    if ($entryText -notmatch '(?mi)^\s*device\s+partition=F:\s*$' -or
        $entryText -notmatch '(?mi)^\s*path\s+\\EFI\\GPUUNLOCK\\shimx64\.efi\s*$') {
        throw 'Firmware entry does not point to the recorded USB shim.'
    }
    Assert-Hash (Join-Path $Usb 'EFI\GPUUNLOCK\grubx64.efi') $EfiHash
    Assert-Hash (Join-Path $Usb 'EFI\GPUUNLOCK\shimx64.efi') $ShimHash
    Assert-Hash (Join-Path $Usb 'EFI\GPUUNLOCK\mmx64.efi') $MmHash
    if ($reg.EfiSha256 -ne $EfiHash) { throw 'Registry EFI hash differs.' }
    if (-not (Test-Path -LiteralPath (Join-Path $Usb 'GPU-UNLOCK\PROFILE.TXT') -PathType Leaf)) {
        throw 'Saved GPU profile is missing.'
    }
}
function Get-VerifiedCore {
    if (-not (Confirm-SecureBootUEFI)) { throw 'Secure Boot is not enabled.' }
    Assert-Usb
    $found = Get-Command nvidia-smi.exe -ErrorAction Stop
    $gpu = @(& $found.Source '--query-gpu=name,pci.device_id,pci.sub_device_id,vbios_version' '--format=csv,noheader')
    if ($LASTEXITCODE -ne 0 -or $gpu.Count -ne 1 -or
        $gpu[0] -notmatch '^NVIDIA GeForce RTX 4070 SUPER,\s*0x278310de,\s*0x896e1043,\s*95\.04\.69\.00\.90\s*$') {
        throw 'Current GPU identity differs from the validated hardware.'
    }
    $reports = Get-ChildItem -LiteralPath (Join-Path $Kit 'dual-monitor-runs') -Filter BUILD-REPORT.json -Recurse -File |
        Sort-Object LastWriteTime -Descending
    foreach ($f in $reports) {
        $r = Get-Content -LiteralPath $f.FullName -Raw | ConvertFrom-Json
        if ($r.source_commit -ne $Commit -or $r.variant -ne 'dual-monitor-strict' -or
            $r.patch_sha256 -ne $PatchHash -or $r.efi_sha256 -ne $EfiHash -or
            $r.authenticode_sha256 -ne $MokHash) { continue }
        $dir = Join-Path $f.Directory.FullName 'review-source\installer'
        $core = Join-Path $dir 'core.ps1'
        Assert-Hash $core $CoreHash
        $manifest = Get-Content -LiteralPath (Join-Path $dir 'payload\manifest.json') -Raw | ConvertFrom-Json
        if ($manifest.efi.file -ne 'gpuunlock.efi' -or $manifest.efi.sha256 -ne $EfiHash -or
            $manifest.efi.authenticode_sha256 -ne $MokHash) { throw 'Build manifest differs.' }
        Assert-Hash (Join-Path $dir 'payload\gpuunlock.efi') $EfiHash
        $mok = & $PSExe -NoProfile -ExecutionPolicy Bypass -File $core secureboot -DryRun -NoPause
        if ($LASTEXITCODE -ne 0 -or ($mok -join "`n") -notmatch 'already in the MOK list') {
            throw 'Could not verify existing MOK enrollment. Launcher will not enroll a hash.'
        }
        return $core
    }
    throw 'The locally validated dual-monitor build was not found.'
}
function Remove-PendingTrial {
    # Invoked only after verifying the exact USB and installed EFI.
    Assert-Usb
    if (Test-Path -LiteralPath $Armed) {
        Remove-Item -LiteralPath $Armed -Force
        if (Test-Path -LiteralPath $Armed) { throw 'Could not cancel the pending trial.' }
    }
}
function Show-Status {
    Write-Host "Secure Boot: $(Confirm-SecureBootUEFI)" -ForegroundColor Cyan
    $fw = Get-FirmwareText
    Write-Host $fw
    try {
        $null = Get-VerifiedCore
        Write-Host 'Known EFI, USB, GPU, installer and MOK: verified' -ForegroundColor Green
        Write-Host "Pending trial: $(Test-Path -LiteralPath $Armed)"
        Write-Host "Automatic unlock marker: $(Test-Path -LiteralPath $Auto)"
        $log = Get-ChildItem -LiteralPath (Join-Path $Usb 'GPU-UNLOCK') -Filter REPORT.TXT -Recurse -File |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($log) {
            Write-Host "Last recorded trial: $($log.LastWriteTime)"
            Get-Content -LiteralPath $log.FullName | Select-String '^FINAL ' | ForEach-Object { Write-Host $_.Line }
            Write-Host 'An earlier trial log does not prove the current boot is unlocked.'
        }
        return $true
    } catch {
        Write-Host "Validation stopped: $($_.Exception.Message)" -ForegroundColor Yellow
        return $false
    }
}
function Restart-Gaming {
    Assert-NoOtherBootRequest
    if ((Read-Host 'Save your work. Restart into normal Windows? [y/N]') -ne 'y') { return }
    Set-WindowsDefault
    Clear-GpuBootRequest
    try { Remove-PendingTrial } catch {
        Write-Warning "USB trial marker was not changed: $($_.Exception.Message)"
        Write-Warning 'Do not manually select the GPU Unlock entry. Normal Windows remains first.'
    }
    Write-Host 'Normal Windows is first; no GPU one-time boot request.' -ForegroundColor Green
    Restart-Computer
}
function Restart-AI {
    Assert-NoOtherBootRequest
    $seq = @(Get-BcdIds (Get-FirmwareText) 'bootsequence')
    if ($seq.Count -ne 0) { throw 'A boot request is already queued. Use Gaming to cancel it first.' }
    $core = Get-VerifiedCore
    if (Test-Path -LiteralPath $Auto) { throw 'Automatic unlock marker exists; refusing to arm a trial.' }
    if (Test-Path -LiteralPath $Armed) { throw 'Trial already armed. Use Gaming to cancel it first.' }
    Write-Host 'AI mode boots experimental GPU firmware once. Use normal Windows for games.' -ForegroundColor Yellow
    if ((Read-Host 'Save your work and confirm both monitors are connected. Restart once for AI? [y/N]') -ne 'y') { return }
    try {
        try {
            & $PSExe -NoProfile -ExecutionPolicy Bypass -File $core trial -NoPause
            if ($LASTEXITCODE -ne 0) { throw 'Trial preparation failed.' }
        } finally {
            Set-WindowsDefault
        }
        if (-not (Test-Path -LiteralPath $Armed)) { throw 'Trial marker was not written.' }
        Invoke-Bcd -BcArgs @('/set','{fwbootmgr}','bootsequence',$Entry) | Out-Null
        $next = @(Get-BcdIds (Get-FirmwareText) 'bootsequence')
        if ($next.Count -ne 1 -or $next[0] -ne $Entry) { throw 'One-time firmware boot was not verified.' }
        $order = @(Get-BcdIds (Get-FirmwareText) 'displayorder')
        if ($order.Count -eq 0 -or $order[0] -ne '{bootmgr}') { throw 'Normal Windows default was not verified.' }
        Write-Host 'AI trial queued once. Windows remains the regular default.' -ForegroundColor Green
        Restart-Computer
    } catch {
        $err = $_.Exception.Message
        try {
            Set-WindowsDefault
            Clear-GpuBootRequest
            Remove-PendingTrial
        } catch {
            Write-Warning "Recovery checks failed: $($_.Exception.Message). Do not restart until reviewed."
        }
        throw "AI launch stopped: $err"
    }
}
try {
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $admin) {
        Write-Host 'Please right-click GPU-MODES.cmd or CHECK-MODES.cmd and choose Run as administrator.' -ForegroundColor Yellow
        exit 1
    }
    $Entry = [string](Get-ItemPropertyValue -LiteralPath $RegPath -Name EntryGuid)
    if ($Entry -notmatch '^\{[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\}$') {
        throw 'A valid locally installed GPU Unlock boot entry is required.'
    }
    $entryText = (Invoke-Bcd -BcArgs @('/enum',$Entry)) -join "`n"
    if ($entryText -notmatch '(?mi)^\s*description\s+GPU Unlock \(auto\)\s*$' -or
        $entryText -notmatch '(?mi)^\s*path\s+\\EFI\\GPUUNLOCK\\shimx64\.efi\s*$') {
        throw 'Local registry entry does not identify the expected GPU Unlock shim.'
    }
    if ($CheckOnly) { if (Show-Status) { exit 0 }; exit 1 }
    while ($true) {
        Write-Host ''
        Write-Host 'RTX 4070 SUPER - BOOT MODE' -ForegroundColor Green
        Write-Host '  1. GAMING - restart into normal Windows'
        Write-Host '  2. AI     - restart for one GPU unlock trial'
        Write-Host '  3. STATUS - check installation / last trial'
        Write-Host '  Q. Quit (no changes)'
        $choice = Read-Host 'Choose a mode'
        try {
            switch ($choice) {
                '1' { Restart-Gaming }
                '2' { Restart-AI }
                '3' { $null = Show-Status }
                'q' { exit 0 }
                default { Write-Host 'Choose 1, 2, 3 or Q.' }
            }
        } catch {
            Write-Host "STOPPED: $($_.Exception.Message)" -ForegroundColor Red
        }
    }
} catch {
    Write-Host "STOPPED: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
