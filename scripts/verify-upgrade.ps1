# CI-only real cross-build installation; both builds may have the same app version.
param([Parameter(Mandatory=$true)][string]$PriorRoot)
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or -not $env:RUNNER_TEMP) { throw 'CI only.' }
$info = Get-Content (Join-Path $PriorRoot 'installer/build-info.json') -Raw | ConvertFrom-Json
if ($info.commit -ne '519992be05f5ba34a7ce04e0d42e54e63ef0a397' -or "$($info.run_id)" -ne '49207924014') { throw 'Unexpected historical build.' }
python scripts/artifact_manifest.py verify $PriorRoot
if ($LASTEXITCODE -ne 0) { throw 'Prior artifact integrity failed.' }
$prior = @(Get-ChildItem (Join-Path $PriorRoot 'installer/SC-CoPilot-Setup-*.exe'))
$current = @(Get-ChildItem 'dist/installer/SC-CoPilot-Setup-*.exe')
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
$exe=Join-Path $target 'SC-CoPilot.exe'
$uninstall=Join-Path $target 'unins000.exe'
$argsInstall='/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="'+$target+'"'
$previousData=$env:SC_COPILOT_DATA
$previousSmoke=$env:SC_COPILOT_SMOKE
$previousUpgrade=$env:SC_COPILOT_UPGRADE_SMOKE
$env:SC_COPILOT_DATA=$data
try {
    Invoke-Checked -File $prior[0].FullName -Arguments $argsInstall
    $env:SC_COPILOT_SMOKE='1'
    Invoke-Checked -File $exe -Timeout 60000
    $env:SC_COPILOT_SMOKE=$null
    python -c "import os; from sc_copilot.upgrade_fixture import seed; seed(os.environ['SC_COPILOT_DATA'])"
    if ($LASTEXITCODE -ne 0) {throw 'Fixture seed failed.'}
    $oldHash=(Get-FileHash $exe).Hash
    Invoke-Checked -File $current[0].FullName -Arguments $argsInstall
    if ((Get-FileHash $exe).Hash -eq $oldHash) {throw 'Executable was not replaced.'}
    $env:SC_COPILOT_UPGRADE_SMOKE='1'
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
