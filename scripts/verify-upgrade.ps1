# CI-only real cross-build installation; both builds may have the same app version.
param([Parameter(Mandatory=$true)][string]$PriorRoot)
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or -not $env:RUNNER_TEMP) { throw 'CI only.' }
python -m scripts.historical_installer $PriorRoot
if ($LASTEXITCODE -ne 0) { throw 'Historical installer verification failed.' }
$prior = @(Get-Item -LiteralPath (Join-Path $PriorRoot 'installer/SC-CoPilot-Setup-0.8.0.exe'))
$current = @(Get-ChildItem 'dist/installer/Krypt_Stalker-Setup-*.exe')
if ($prior.Count -ne 1 -or $current.Count -ne 1) { throw 'Expected one installer per build.' }
if ((Get-FileHash $prior[0].FullName).Hash -eq (Get-FileHash $current[0].FullName).Hash) { throw 'Expected distinct binaries.' }
function Invoke-Checked {
    param([string]$File,[string]$Arguments,[int]$Timeout=120000)
    $options=@{FilePath=$File;PassThru=$true}
    if ($Arguments) {$options.ArgumentList=$Arguments}
    $p=Start-Process @options
    try {
        if (!$p.WaitForExit($Timeout)) {$p.Kill();throw 'Upgrade process timed out.'}
        if ($p.ExitCode -ne 0) {throw "Upgrade process failed: $($p.ExitCode)"}
    } finally {$p.Dispose()}
}
$nonce=[Guid]::NewGuid().ToString('N')
$target=Join-Path $env:RUNNER_TEMP ('sc-copilot-upgrade-install-'+$nonce)
$data=Join-Path $env:RUNNER_TEMP ('sc-copilot-upgrade-data-'+$nonce)
$oldExe=Join-Path $target 'SC-CoPilot.exe'
$exe=Join-Path $target 'Krypt_Stalker.exe'
$uninstall=Join-Path $target 'unins000.exe'
$argsInstall='/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="'+$target+'"'
$previousData=$env:SC_COPILOT_DATA
$previousSmoke=$env:SC_COPILOT_SMOKE
$previousUpgrade=$env:SC_COPILOT_UPGRADE_SMOKE
$env:SC_COPILOT_DATA=$data
try {
    Write-Host 'Installing verified historical installer.'
    Invoke-Checked -File $prior[0].FullName -Arguments $argsInstall
    $env:SC_COPILOT_SMOKE='1'
    Invoke-Checked -File $oldExe -Timeout 60000
    $env:SC_COPILOT_SMOKE=$null
    python -c "import os; from sc_copilot.upgrade_fixture import seed; seed(os.environ['SC_COPILOT_DATA'])"
    if ($LASTEXITCODE -ne 0) {throw 'Fixture seed failed.'}
    $oldHash=(Get-FileHash $oldExe).Hash
    Write-Host 'Installing successor over historical build.'
    Invoke-Checked -File $current[0].FullName -Arguments $argsInstall
    if ((Test-Path -LiteralPath $oldExe) -or !(Test-Path -LiteralPath $exe)) {throw 'Legacy executable was not migrated.'}
    if ((Get-FileHash $exe).Hash -eq $oldHash) {throw 'Executable was not replaced.'}
    python -m scripts.installed_payload 'dist/Krypt_Stalker' $target
    if ($LASTEXITCODE -ne 0) { throw 'Upgraded payload verification failed.' }
    $env:SC_COPILOT_UPGRADE_SMOKE='1'
    Write-Host 'Checking successor against isolated synthetic fixture.'
    Invoke-Checked -File $exe -Timeout 60000
    $env:SC_COPILOT_UPGRADE_SMOKE=$null
    Invoke-Checked -File $uninstall -Arguments '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
    if (Test-Path -LiteralPath $exe) {throw 'Successor executable remains.'}
    python -c "import os; from sc_copilot.upgrade_fixture import verify; verify(os.environ['SC_COPILOT_DATA'])"
    if ($LASTEXITCODE -ne 0) {throw 'Fixture preservation failed.'}
    Write-Host 'Pinned historical preview to successor cross-build upgrade passed; synthetic knowledge, history, privacy, hangar, inventory and settings retained.'
} finally {
    $env:SC_COPILOT_DATA=$previousData
    $env:SC_COPILOT_SMOKE=$previousSmoke
    $env:SC_COPILOT_UPGRADE_SMOKE=$previousUpgrade
    if (Test-Path -LiteralPath $uninstall) {
        try {Invoke-Checked -File $uninstall -Arguments '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'}
        catch {Write-Warning 'Upgrade test cleanup failed.'}
    }
    if (Test-Path -LiteralPath $data) {Remove-Item -LiteralPath $data -Recurse -Force}
}
