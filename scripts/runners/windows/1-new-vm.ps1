#Requires -RunAsAdministrator
# Run on the PC. Creates the separate Windows machine that builds and tests Nexus. Changes nothing else and starts nothing.
param(
    [Parameter(Mandatory=$true)][string]$IsoPath,
    [Parameter(Mandatory=$true)][string]$Folder,      # on the NVMe drive
    [string]$Name = 'Nexus-Builder',
    [int]$Processors = 8,
    [int64]$Memory = 16GB,
    [int64]$Disk = 150GB
)
$ErrorActionPreference = 'Stop'
if (-not (Get-Command New-VM -ErrorAction SilentlyContinue)) {
    throw 'Hyper-V is off. Turn on "Hyper-V" under "Turn Windows features on or off", restart the PC, then run this again.'
}
if (-not (Test-Path -LiteralPath $IsoPath -PathType Leaf)) { throw "No Windows ISO at $IsoPath" }
if (Get-VM -Name $Name -ErrorAction SilentlyContinue) { throw "A virtual machine called $Name already exists. Nothing was changed." }
$drive = Get-PSDrive -Name ([IO.Path]::GetPathRoot([IO.Path]::GetFullPath($Folder)).Substring(0, 1))
if ($drive.Free -lt $Disk + 50GB) { throw 'Not enough free space on that drive.' }
$network = Get-VMSwitch -Name 'Default Switch' -ErrorAction SilentlyContinue
if (-not $network) { throw 'The Hyper-V "Default Switch" is missing.' }
New-Item -ItemType Directory -Path $Folder -Force | Out-Null
$vhd = Join-Path $Folder "$Name.vhdx"
New-VM -Name $Name -Generation 2 -MemoryStartupBytes $Memory -NewVHDPath $vhd -NewVHDSizeBytes $Disk -Path $Folder -SwitchName $network.Name | Out-Null
Set-VMMemory -VMName $Name -DynamicMemoryEnabled $false
Set-VMProcessor -VMName $Name -Count $Processors -RelativeWeight 10      # the PC's own programs go first
Set-VM -Name $Name -AutomaticCheckpointsEnabled $false -AutomaticStartAction Nothing -AutomaticStopAction ShutDown
$dvd = Add-VMDvdDrive -VMName $Name -Path $IsoPath -Passthru
Set-VMFirmware -VMName $Name -EnableSecureBoot On -FirstBootDevice $dvd
Write-Host "$Name is ready. Open Hyper-V Manager, start it and install Windows Server 2025 (Standard, Desktop Experience)."
