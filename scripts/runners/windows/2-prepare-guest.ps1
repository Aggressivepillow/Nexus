#Requires -RunAsAdministrator
# Run INSIDE the virtual machine, once. Installs what windows.yml and tests.yml expect to find on the machine.
# The installer checks delete Nexus data folders of the current user, so this refuses to prepare a real PC.
$ErrorActionPreference = 'Stop'
$model = (Get-CimInstance Win32_ComputerSystem).Model
if ($model -ne 'Virtual Machine') { throw "This is not a Hyper-V virtual machine ($model). Nothing was changed." }
if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw 'winget is missing. Run Windows Update, sign in again and retry.' }
$programs = @(
    @('Git.Git'), @('Microsoft.PowerShell'), @('Microsoft.VCRedist.2015+.x64'),
    @('JRSoftware.InnoSetup', '--version', '6.7.3')      # windows.yml looks for Inno Setup 6
)
foreach ($program in $programs) {
    winget install --exact --silent --scope machine --accept-package-agreements --accept-source-agreements --source winget --id @program
    if ($LASTEXITCODE -ne 0) { throw "Could not install $($program[0]) (exit code $LASTEXITCODE)." }
}
if (-not (Test-Path (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6/ISCC.exe'))) { throw 'Inno Setup 6 is not where the build looks for it.' }

# Builds need the internet, not the devices at home. Hyper-V's own network can also lie in a blocked range and changes when the PC restarts,
# so names are looked up at public servers (Cloudflare, Quad9) instead of through it.
Get-NetAdapter | Where-Object Status -eq 'Up' | Set-DnsClientServerAddress -ServerAddresses '1.1.1.1', '9.9.9.9'
$rule = 'Nexus builder: no home network'
if (-not (Get-NetFirewallRule -DisplayName $rule -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $rule -Direction Outbound -Action Block -RemoteAddress '10.0.0.0/8', '192.168.0.0/16', '100.64.0.0/10' | Out-Null
}
powercfg /change standby-timeout-ac 0
powercfg /change monitor-timeout-ac 0

$version = '2.339.1'
$sha256 = 'F9DB00513C1FD98332B2A58C3A4DDC9598074E90F729F465C71A3057048EC54D'
$folder = 'C:\actions-runner'
if (-not (Test-Path (Join-Path $folder 'config.cmd'))) {
    $zip = Join-Path $env:TEMP 'actions-runner.zip'
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest -UseBasicParsing "https://github.com/actions/runner/releases/download/v$version/actions-runner-win-x64-$version.zip" -OutFile $zip
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $sha256) { throw 'The runner download does not match its checksum.' }
    Expand-Archive -LiteralPath $zip -DestinationPath $folder
}
Write-Host 'Prepared. Restart the virtual machine. Connect it with 3-connect.ps1 only after the repository is private.'
