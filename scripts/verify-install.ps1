# Run only on the disposable Windows CI runner. No administrator access required.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or -not $env:RUNNER_TEMP) {
    throw 'This installer lifecycle test is intended only for GitHub Actions.'
}
function Invoke-CheckedProcess {
    param([string]$File, [string]$Arguments, [int]$TimeoutMs = 120000)
    $options = @{ FilePath = $File; PassThru = $true }
    if ($Arguments) { $options.ArgumentList = $Arguments }
    $p = Start-Process @options
    try {
        if (-not $p.WaitForExit($TimeoutMs)) {
            $p.Kill()
            throw 'Installer lifecycle process timed out.'
        }
        if ($p.ExitCode -ne 0) { throw "Installer lifecycle process failed: $($p.ExitCode)" }
    } finally { $p.Dispose() }
}
$installers = @(Get-ChildItem 'dist/installer/Krypt_Stalker-Setup-*.exe')
if ($installers.Count -ne 1) { throw 'Expected exactly one built installer.' }
$target = Join-Path $env:RUNNER_TEMP ('sc-copilot-install-' + [Guid]::NewGuid().ToString('N'))
$data = Join-Path $env:LOCALAPPDATA 'SC-CoPilot'
$marker = Join-Path $data ('ci-preservation-' + [Guid]::NewGuid().ToString('N') + '.txt')
$markerText = 'synthetic CI user data'
$previousSmoke = $env:SC_COPILOT_SMOKE
$uninstall = Join-Path $target 'unins000.exe'
New-Item -ItemType Directory -Path $data -Force | Out-Null
Set-Content -LiteralPath $marker -Value $markerText -NoNewline
try {
    Invoke-CheckedProcess -File $installers[0].FullName -Arguments ('/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="' + $target + '"')
    $exe = Join-Path $target 'Krypt_Stalker.exe'
    if (!(Test-Path -LiteralPath $exe) -or !(Test-Path -LiteralPath $uninstall)) {
        throw 'Installed application or uninstaller is missing.'
    }
    python -m scripts.installed_payload 'dist/Krypt_Stalker' $target
    if ($LASTEXITCODE -ne 0) { throw 'Installed payload verification failed.' }
    $env:SC_COPILOT_SMOKE = '1'
    Invoke-CheckedProcess -File $exe -TimeoutMs 60000
    $env:SC_COPILOT_SMOKE = $previousSmoke
    # Repeat installation in place. This is a same-version reinstall, not an
    # assertion of compatibility with an older released binary.
    Invoke-CheckedProcess -File $installers[0].FullName -Arguments ('/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="' + $target + '"')
    if (!(Test-Path -LiteralPath $marker) -or (Get-Content -LiteralPath $marker -Raw) -ne $markerText) {
        throw 'In-place reinstall did not preserve the synthetic user-data marker.'
    }
    python -m scripts.installed_payload 'dist/Krypt_Stalker' $target
    if ($LASTEXITCODE -ne 0) { throw 'Installed payload verification failed.' }
    $env:SC_COPILOT_SMOKE = '1'
    Invoke-CheckedProcess -File $exe -TimeoutMs 60000
    $env:SC_COPILOT_SMOKE = $previousSmoke
    Invoke-CheckedProcess -File $uninstall -Arguments '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
    if (Test-Path -LiteralPath $exe) { throw 'Application executable remains after uninstall.' }
    if (!(Test-Path -LiteralPath $marker) -or (Get-Content -LiteralPath $marker -Raw) -ne $markerText) {
        throw 'Uninstall did not preserve the synthetic user-data marker.'
    }
    Write-Host 'Per-user install, same-version reinstall, installed startup, uninstall and user-data marker preservation passed.'
} finally {
    $env:SC_COPILOT_SMOKE = $previousSmoke
    if (Test-Path -LiteralPath $uninstall) {
        # Best-effort cleanup of this test installation only.
        try { Invoke-CheckedProcess -File $uninstall -Arguments '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' }
        catch { Write-Warning 'CI test installation cleanup failed.' }
    }
    Remove-Item -LiteralPath $marker -ErrorAction SilentlyContinue
}
