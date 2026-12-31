#Requires -RunAsAdministrator
# Run on the PC. Pauses the virtual machine while a game runs and resumes it afterwards. Only resumes a pause that it made itself.
# A job that was running when the game started may fail on GitHub and need "Re-run failed jobs"; waiting jobs fail after 24 hours.
param([string]$Name = 'Nexus-Builder', [string[]]$Games = @('StarCitizen'), [int]$Seconds = 10)
$ErrorActionPreference = 'Stop'
$paused = $false
while ($true) {
    $playing = [bool](Get-Process -Name $Games -ErrorAction SilentlyContinue)
    $state = (Get-VM -Name $Name).State
    if ($playing -and $state -eq 'Running') { Suspend-VM -Name $Name; $paused = $true }
    elseif (-not $playing -and $paused) {
        if ($state -eq 'Paused') { Resume-VM -Name $Name }
        $paused = $false
    }
    Start-Sleep -Seconds $Seconds
}
