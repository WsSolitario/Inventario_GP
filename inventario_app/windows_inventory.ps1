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
$chassis = @(Read-Cim 'Win32_SystemEnclosure')
$osInfo = @(Read-Cim 'Win32_OperatingSystem')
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
$officeEvidence = [System.Collections.Generic.List[object]]::new()
try {
    foreach ($path in @(
        'HKLM:\SOFTWARE\Microsoft\Office\ClickToRun\Configuration',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Office\ClickToRun\Configuration'
    )) {
        if (Test-Path $path) {
            $item = Get-ItemProperty $path
            $office.Add("$($item.ProductReleaseIds) $($item.VersionToReport) $($item.Platform)".Trim())
            $officeEvidence.Add(@{
                source = 'ClickToRun'; product_ids = "$($item.ProductReleaseIds)"
                version = "$($item.VersionToReport)"; architecture = "$($item.Platform)"
                path = $path
            })
        }
    }
    foreach ($path in @(
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKCU:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
    )) {
        Get-ItemProperty $path -ErrorAction SilentlyContinue |
            Where-Object {
                $_.DisplayName -match '(Microsoft.*(Office|365)|Office.*(Professional|Home|Hogar|ProPlus))' -and
                $_.DisplayName -notmatch '(Update|Actualizaci|Proof|Language Pack|MUI|Click-to-Run Extensibility)'
            } |
            ForEach-Object {
                $office.Add("$($_.DisplayName) $($_.DisplayVersion)".Trim())
                $officeEvidence.Add(@{
                    source = 'Uninstall'; display_name = "$($_.DisplayName)"
                    version = "$($_.DisplayVersion)"; path = "$($_.PSPath)"
                })
            }
    }
} catch {
    $warnings.Add("Office: error de lectura del registro")
}
# Bounded fallback: inspect known Office executables, never recursively scan disks.
# Office16 is shared by 365/2016/2019/2021/2024 and does NOT identify the edition.
if ($officeEvidence.Count -eq 0) {
    foreach ($base in (@($env:ProgramFiles, ${env:ProgramFiles(x86)}) | Select-Object -Unique)) {
        if (-not $base) { continue }
        foreach ($folder in @('Microsoft Office\root\Office16', 'Microsoft Office\Office16',
                             'Microsoft Office\Office15', 'Microsoft Office\Office14')) {
            foreach ($exeName in @('WINWORD.EXE', 'EXCEL.EXE', 'POWERPNT.EXE', 'OUTLOOK.EXE')) {
                $exePath = Join-Path (Join-Path $base $folder) $exeName
                try {
                    if (Test-Path -LiteralPath $exePath -PathType Leaf) {
                        $versionInfo = (Get-Item -LiteralPath $exePath).VersionInfo
                        $officeEvidence.Add(@{
                            source = 'Directory'; path = $exePath
                            version = "$($versionInfo.ProductVersion)"
                        })
                    }
                } catch {
                    $warnings.Add("Office: no se pudo leer version de $exeName")
                }
            }
        }
    }
}
$antivirus = @(Read-Cim 'AntiVirusProduct' 'root/SecurityCenter2' |
    ForEach-Object { "$($_.displayName)" })
$antivirusSource = 'SecurityCenter2'
# Windows Server often does not expose SecurityCenter2.
if ($antivirus.Count -eq 0 -and (Get-Command Get-MpComputerStatus -ErrorAction SilentlyContinue)) {
    try {
        $defender = Get-MpComputerStatus -ErrorAction Stop
        if ($defender.AMServiceEnabled -and $defender.AntivirusEnabled) {
            $antivirus = @('Microsoft Defender')
            $antivirusSource = 'Get-MpComputerStatus (servicio y antivirus habilitados)'
        }
    } catch {
        $warnings.Add('Antivirus: no se pudo consultar Microsoft Defender')
    }
}
$ram = ($memory | Measure-Object -Property Capacity -Sum).Sum
$officeText = (@($office | Select-Object -Unique) -join '; ')
if (-not $officeText) { $officeText = 'No detectado' }

@{
    processor_name = (($cpu | ForEach-Object { $_.Name.Trim() }) -join '; ')
    computer_model = "$($computer[0].Model)".Trim()
    manufacturer = "$($computer[0].Manufacturer)".Trim()
    pc_system_type = $computer[0].PCSystemType
    os_product_type = $osInfo[0].ProductType
    chassis_types = @($chassis | ForEach-Object { $_.ChassisTypes } | ForEach-Object { [int]$_ })
    service_tag = "$($bios[0].SerialNumber)".Trim()
    hardware_uuid = "$($product[0].UUID)".Trim()
    ram_installed_bytes = $ram
    disks = @($disks)
    office_version = $officeText
    office_evidence = @($officeEvidence.ToArray())
    antivirus_detected = @($antivirus)
    antivirus_detection_source = $antivirusSource
    hardware_source = 'Windows CIM, Storage y registro'
    warnings = @($warnings.ToArray())
} | ConvertTo-Json -Depth 6 -Compress
