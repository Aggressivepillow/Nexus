# Run INSIDE the virtual machine after the repository is private. Token: repository page, Settings > Actions > Runners > New self-hosted runner.
param([Parameter(Mandatory=$true)][string]$Repo)
$ErrorActionPreference = 'Stop'
if ((Get-CimInstance Win32_ComputerSystem).Model -ne 'Virtual Machine') { throw 'Only for the virtual machine, never the PC itself.' }
# Asked without signing in, GitHub answers 404 for a private repository. Anything else is not proof that it is private.
$code = 0
try { $code = [int](Invoke-WebRequest -UseBasicParsing "https://api.github.com/repos/$Repo").StatusCode }
catch { if ($_.Exception.Response) { $code = [int]$_.Exception.Response.StatusCode } }
if ($code -ne 404) { throw "Stopped: could not confirm that $Repo is private (HTTP $code)." }
$secret = Read-Host 'Registration token' -AsSecureString
$token = [Net.NetworkCredential]::new('', $secret).Password
Set-Location C:\actions-runner
.\config.cmd --unattended --url "https://github.com/$Repo" --token $token --name nexus-windows --labels nexus-windows --replace
if ($LASTEXITCODE -ne 0) { throw 'GitHub did not accept the registration.' }
# In the signed-in session rather than as a service: the checks install Nexus for the current user and open its window.
$action = New-ScheduledTaskAction -Execute 'C:\actions-runner\run.cmd' -WorkingDirectory 'C:\actions-runner'
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName 'Nexus runner' -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName 'Nexus runner'
Write-Host 'Connected. It takes jobs whenever this user is signed in.'
