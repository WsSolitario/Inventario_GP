param(
    [switch]$OneFile,
    [switch]$Console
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
try {
    $env:INVENTARIO_ONEFILE = if ($OneFile) { '1' } else { '0' }
    $env:INVENTARIO_CONSOLE = if ($Console) { '1' } else { '0' }
    & $python -m PyInstaller --clean --noconfirm inventario.spec
    if ($LASTEXITCODE -ne 0) { throw 'Fallo PyInstaller' }
    $exe = if ($OneFile) { 'dist\InventarioGP.exe' } else { 'dist\InventarioGP\InventarioGP.exe' }
    $smoke = Start-Process -FilePath (Resolve-Path $exe).Path -ArgumentList '--smoke-test' -PassThru
    if (-not $smoke.WaitForExit(90000)) {
        Stop-Process -Id $smoke.Id -ErrorAction SilentlyContinue
        throw 'La prueba del ejecutable excedio 90 segundos'
    }
    if ($smoke.ExitCode -ne 0) { throw "Fallo la prueba del ejecutable: $($smoke.ExitCode)" }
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
}
