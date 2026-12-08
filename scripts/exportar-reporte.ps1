param(
    [ValidateSet('local', 'firestore', 'csv')]
    [string]$Origen = 'firestore',
    [string]$Entrada = '',
    [string]$Salida = '',
    [string]$ZonaHoraria = 'America/Mexico_City'
)
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$python = Join-Path $project '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    throw 'Falta el entorno Python de desarrollo. Sigue docs/EXPORTAR.md.'
}
if (-not $Salida) {
    $Salida = Join-Path (Get-Location) ("Inventario_" + (Get-Date -Format 'yyyy-MM-dd_HH-mm-ss') + '.xlsx')
}
$parameters = @((Join-Path $project 'excel.py'), '--source', $Origen,
    '--output', $Salida, '--timezone', $ZonaHoraria)
if ($Entrada) { $parameters += @('--input', $Entrada) }
& $python @parameters
if ($LASTEXITCODE -ne 0) { throw 'No se pudo generar el reporte. Revisa el mensaje anterior.' }
Write-Host "Abre el archivo en Excel o LibreOffice: $Salida"
