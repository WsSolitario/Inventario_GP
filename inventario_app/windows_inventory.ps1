$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$warnings = [System.Collections.Generic.List[string]]::new()

function Read-Cim($Class, $Namespace = 'root/cimv2') {
    try {
        @(Get-CimInstance -ClassName $Class -Namespace $Namespace -OperationTimeoutSec 8 -ErrorAction Stop)
    } catch {
        $warnings.Add("${Class}: $($_.Exception.Message)")
    }
}

$cpu = @(Read-Cim 'Win32_Processor')
$computer = @(Read-Cim 'Win32_ComputerSystem')
$bios = @(Read-Cim 'Win32_BIOS')
$product = @(Read-Cim 'Win32_ComputerSystemProduct')
$memory = @(Read-Cim 'Win32_PhysicalMemory')
$physical = @()
try {
    $physical = @(Get-PhysicalDisk -ErrorAction Stop)
} catch {
    $warnings.Add("Get-PhysicalDisk: no disponible; se consultara Win32_DiskDrive")
}
$disks = @()
if ($physical.Count -gt 0) {
    $disks = @($physical | ForEach-Object {
        @{
            name = "$($_.DeviceId)"
            model = "$($_.FriendlyName)".Trim()
            serial = "$($_.SerialNumber)".Trim()
            size_bytes = [long]$_.Size
            media_type = "$($_.MediaType)"
            bus = "$($_.BusType)"
        }
    })
} else {
    $disks = @(Read-Cim 'Win32_DiskDrive' | ForEach-Object {
        @{
            name = "$($_.DeviceID)"
            model = "$($_.Model)".Trim()
            serial = "$($_.SerialNumber)".Trim()
            size_bytes = [long]$_.Size
            media_type = 'Desconocido'
            bus = "$($_.InterfaceType)"
        }
    })
}

$office = [System.Collections.Generic.List[string]]::new()
try {
    foreach ($path in @(
        'HKLM:\SOFTWARE\Microsoft\Office\ClickToRun\Configuration',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Office\ClickToRun\Configuration'
    )) {
        if (Test-Path $path) {
            $item = Get-ItemProperty $path
            $office.Add("$($item.ProductReleaseIds) $($item.VersionToReport) $($item.Platform)".Trim())
        }
    }
    foreach ($path in @(
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'
    )) {
        Get-ItemProperty $path -ErrorAction SilentlyContinue |
            Where-Object { $_.DisplayName -match 'Microsoft (Office|365)' } |
            ForEach-Object { $office.Add("$($_.DisplayName) $($_.DisplayVersion)".Trim()) }
    }
} catch {
    $warnings.Add("Office: error de lectura del registro")
}
$antivirus = @(Read-Cim 'AntiVirusProduct' 'root/SecurityCenter2' |
    ForEach-Object { "$($_.displayName)" })
$ram = ($memory | Measure-Object -Property Capacity -Sum).Sum
$officeText = (@($office | Select-Object -Unique) -join '; ')
if (-not $officeText) { $officeText = 'No detectado' }

@{
    processor_name = (($cpu | ForEach-Object { $_.Name.Trim() }) -join '; ')
    computer_model = "$($computer[0].Model)".Trim()
    service_tag = "$($bios[0].SerialNumber)".Trim()
    hardware_uuid = "$($product[0].UUID)".Trim()
    ram_installed_bytes = $ram
    disks = @($disks)
    office_version = $officeText
    antivirus_detected = @($antivirus)
    hardware_source = 'Windows CIM, Storage y registro'
    warnings = @($warnings.ToArray())
} | ConvertTo-Json -Depth 6 -Compress
