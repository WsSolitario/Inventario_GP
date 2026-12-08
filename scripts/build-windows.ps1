param(
    [switch]$OneFile,
    [switch]$Console,
    [string]$CredentialsFile = '',
    [string]$Collection = 'Inventario_Equipos_Nuevos'
)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    throw 'Falta el entorno virtual. Sigue docs/WINDOWS.md.'
}
& $python -c "import sys; assert sys.version_info[:2] == (3,13), 'Utiliza Python 3.13'; assert sys.maxsize > 2**32, 'Utiliza Python x64'"
if ($LASTEXITCODE -ne 0) { throw 'Python incorrecto' }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependencias incompatibles' }
& $python -m ruff check .
if ($LASTEXITCODE -ne 0) { throw 'Ruff detecto errores' }
& $python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Fallaron las pruebas' }
$previousOneFile = $env:INVENTARIO_ONEFILE
$previousConsole = $env:INVENTARIO_CONSOLE
$previousCredentials = $env:INVENTARIO_EMBED_CREDENTIALS
$previousCollection = $env:INVENTARIO_EMBED_COLLECTION
try {
    $env:INVENTARIO_ONEFILE = if ($OneFile) { '1' } else { '0' }
    $env:INVENTARIO_CONSOLE = if ($Console) { '1' } else { '0' }
    $env:INVENTARIO_EMBED_CREDENTIALS = ''
    $env:INVENTARIO_EMBED_COLLECTION = $Collection
    if ($CredentialsFile) {
        $env:INVENTARIO_EMBED_CREDENTIALS = (Resolve-Path -LiteralPath $CredentialsFile).Path
        Write-Host "Se incluira la cuenta de servicio en el ejecutable. Coleccion: $Collection"
    }
    & $python -m PyInstaller --clean --noconfirm inventario.spec
    if ($LASTEXITCODE -ne 0) { throw 'Fallo PyInstaller' }
    $exe = if ($OneFile) { 'dist\InventarioGP.exe' } else { 'dist\InventarioGP\InventarioGP.exe' }
    $report = Join-Path (Get-Location).Path 'dist\smoke-test-result.json'
    if (Test-Path $report) { Remove-Item $report }
    $smokeArgs = @('--smoke-test', '--diagnostic-output', ('"' + $report + '"'))
    $smoke = Start-Process -FilePath (Resolve-Path $exe).Path -ArgumentList $smokeArgs -PassThru
    if (-not $smoke.WaitForExit(90000)) {
        & taskkill.exe /PID $smoke.Id /T /F 2>&1 | Out-Null
        if (Test-Path $report) { Get-Content $report }
        throw "La prueba excedio 90 segundos. Revisa $report. El ejecutable ya fue compilado."
    }
    $smoke.WaitForExit()
    if ($smoke.ExitCode -ne 0) {
        if (Test-Path $report) { Get-Content $report }
        throw "Fallo la prueba del ejecutable (codigo $($smoke.ExitCode)). Revisa $report"
    }
    if (-not (Test-Path $report)) { throw 'La prueba termino sin generar su diagnostico' }
    $result = Get-Content $report -Raw | ConvertFrom-Json
    if ($result.status -ne 'passed') {
        Get-Content $report
        throw 'La prueba no confirmo un resultado satisfactorio'
    }
    Write-Host "Prueba del ejecutable aprobada en $($result.elapsed_seconds) segundos."
    & $python -m pip freeze | Set-Content -Encoding UTF8 'dist\build-requirements.txt'
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo registrar dependencias' }
    if ($OneFile) {
        Write-Host 'Creado dist\InventarioGP.exe'
    } else {
        Compress-Archive -Path 'dist\InventarioGP' -DestinationPath 'dist\InventarioGP-windows-x64.zip' -Force
        Write-Host 'Creado dist\InventarioGP-windows-x64.zip. Distribuye la carpeta completa.'
    }
} finally {
    $env:INVENTARIO_ONEFILE = $previousOneFile
    $env:INVENTARIO_CONSOLE = $previousConsole
    $env:INVENTARIO_EMBED_CREDENTIALS = $previousCredentials
    $env:INVENTARIO_EMBED_COLLECTION = $previousCollection
}
