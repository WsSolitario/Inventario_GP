# Windows: preparar, compilar y probar Inventario GP

## 1. Qué máquina necesita cada cosa

**VM de compilación en Proxmox:** Windows 10/11 x64, acceso a internet,
Python 3.13 x64, Git y las dependencias de desarrollo.
Preferir una versión de Windows con soporte vigente.

**Equipos donde se ejecutará:** Windows x64 compatible, sin necesidad de Python,
pip, Chocolatey, Git u OpenCode. La detección utiliza Windows PowerShell 5.1 y
servicios CIM/Storage incluidos en Windows. No hace falta instalar PowerShell 7.

El ejecutable incluye el intérprete, Tk y bibliotecas. Para enviar datos sí hace falta
red y configuración de conexión. Sin red guarda en la cola local.

## 2. Comprobar si ya tienes Python

Abre PowerShell normal:

```powershell
Get-Command py,python,choco,git -ErrorAction SilentlyContinue
py -0p
py -3.13 --version
py -3.13 -c "import sys,struct,tkinter; print(sys.executable); print('bits:',struct.calcsize('P')*8); print('Tk:',tkinter.TkVersion)"
```

Si tienes Python **3.13 y 64 bits**, puedes omitir su instalación. Otras versiones
pueden coexistir; los comandos de esta guía eligen explícitamente 3.13.
Si `py` no existe pero tienes Python 3.13 x64, puedes usar la ruta absoluta de su
`python.exe` en lugar de `py -3.13`.

## 3. Instalar Chocolatey si falta

Abre **PowerShell como administrador**. Si `choco --version` funciona, omite este paso.
Instalación oficial: <https://chocolatey.org/install>.

```powershell
Set-ExecutionPolicy Bypass -Scope Process -Force
[System.Net.ServicePointManager]::SecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol -bor 3072
iex ((New-Object System.Net.WebClient).DownloadString('https://community.chocolatey.org/install.ps1'))
```

Cierra PowerShell y abre una ventana nueva como administrador:

```powershell
choco --version
```

## 4. Instalar Python 3.13 x64 y Git

Solo instala lo que falte:

```powershell
choco install python313 -y
choco install git -y
```

`python313` selecciona la rama 3.13; el paquete instala la revisión disponible de
esa rama, no la última rama general de Python. En Windows x64 no uses `--x86`.
Puedes consultar versiones con:

```powershell
choco info python313
```

Cierra la terminal y abre **PowerShell normal**, ya sin elevación:

```powershell
py -3.13 --version
py -3.13 -c "import struct; print(struct.calcsize('P')*8)"
git --version
```

El segundo comando debe mostrar `64`. Si `py` no se reconoce, localiza `python.exe`
de la instalación 3.13 y usa su ruta absoluta. No hace falta desinstalar otros Python.

## 5. Descargar el repositorio

```powershell
New-Item -ItemType Directory -Force "$HOME\Dev" | Out-Null
Set-Location "$HOME\Dev"
git clone https://github.com/WsSolitario/Inventario_GP.git
Set-Location Inventario_GP
```

Si es privado, autentícate cuando Git lo solicite. También puedes descargar el ZIP
desde GitHub y extraerlo. No necesitas configurar SSH en la VM si utilizas HTTPS.

Para actualizar una copia existente, primero guarda tus cambios y después:

```powershell
git pull --ff-only
```

## 6. Crear entorno virtual e instalar dependencias

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
```

No necesitas activar el entorno: usamos su intérprete explícitamente.
Si `.venv` fue creado con otra versión de Python, renómbralo y crea uno nuevo.
No copies el `.venv` de Fedora a Windows.

## 7. Primera ejecución sin Firebase

```powershell
.\.venv\Scripts\python.exe inventario.py
```

Comprueba que:

1. La ventana aparece y permite interactuar mientras detecta.
2. La pestaña de datos muestra hardware de la VM.
3. La consola indica configuración de Firebase ausente, sin cerrar la aplicación.
4. Al completar los tres campos obligatorios y guardar, aparece un pendiente.
5. Al cerrar y abrir, ese pendiente permanece.

Los datos de la VM corresponden al hardware virtual. Para validar series,
SSD/HDD/NVMe, antivirus y Office, prueba después en equipos físicos.

## 8. Configurar conexión

```powershell
$data = Join-Path $env:LOCALAPPDATA 'InventarioGP'
New-Item -ItemType Directory -Force $data | Out-Null
Copy-Item config.example.json "$data\config.json"
notepad "$data\config.json"
```

### Opción recomendada para equipos distribuidos: API

Sigue `docs/API.md` para desplegar el servicio. En el cliente configura:

```json
{
  "api_url": "https://inventario.tu-dominio.example",
  "api_token": "TOKEN_DEL_SERVICIO",
  "health_interval_seconds": 60
}
```

La URL de ejemplo debe reemplazarse por tu servicio real. El token también es un
secreto, pero no entrega al equipo las credenciales administrativas de Firestore.

### Opción directa para la estación administradora

Guarda la clave de cuenta de servicio en una ubicación externa al repositorio y
configura su ruta, el proyecto real y una colección **de pruebas** inicialmente:

```json
{
  "firebase_credentials": "C:/Credenciales/inventario-service-account.json",
  "firebase_project": "ID_REAL_DEL_PROYECTO",
  "collection": "inventario_equipos_pruebas",
  "health_document": "_diagnostics/connectivity",
  "health_interval_seconds": 60
}
```

La cuenta necesita permisos IAM de lectura y escritura de Firestore. Firebase Admin
no usa las reglas de seguridad de clientes. La clave queda fuera del build.
No añadas una clave administrativa al `.spec` para repartirla entre equipos.

Reinicia la aplicación. Comprueba lectura y luego guarda un registro de prueba:
el indicador debe confirmar escritura, los pendientes deben bajar y el documento
debe aparecer en la colección configurada.

## 9. Ejecutar pruebas y compilar (rápido: carpeta)

Desde la raíz del repositorio:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\build-windows.ps1
```

El script:

1. Comprueba Python 3.13 x64.
2. Verifica dependencias con `pip check`.
3. Ejecuta Ruff y pytest.
4. Ejecuta PyInstaller.
5. Abre el ejecutable unos 45 segundos con `--smoke-test`, usando datos temporales,
   sin credenciales ni envío real, para comprobar interfaz, detección y guardado.
6. Registra versiones exactas en `dist\build-requirements.txt`.
7. Genera `dist\InventarioGP-windows-x64.zip`.

El `.exe` se encuentra en:

```text
dist\InventarioGP\InventarioGP.exe
```

Puedes ejecutarlo así:

```powershell
.\dist\InventarioGP\InventarioGP.exe
```

Para repetir un build con las mismas dependencias, conserva el archivo
`build-requirements.txt`, crea un entorno Python 3.13 x64 limpio e instálalo con
`python -m pip install -r RUTA\build-requirements.txt`.
Los requirements del repositorio expresan rangos compatibles; el snapshot del
build registra las versiones efectivamente utilizadas.

## 10. Alternativa: un único `.exe`

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\build-windows.ps1 -OneFile
```

Salida: `dist\InventarioGP.exe`.

Incluye las dependencias y tampoco necesita Python en destino, pero extrae
componentes a una carpeta temporal en cada ejecución. Normalmente abre más lento.
La configuración y los datos siguen en `%LOCALAPPDATA%\InventarioGP`.

Para diagnosticar errores anteriores a la creación de la ventana:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\build-windows.ps1 -Console
```

Esta variante abre también una consola externa. La consola integrada permanece
disponible en los builds normales.

## 11. Probar en otra VM sin Python

Usa una segunda VM o una instantánea limpia. No desinstales herramientas de la VM
de desarrollo para realizar esta prueba.

1. Copia `InventarioGP-windows-x64.zip`.
2. Extrae **todo** el ZIP.
3. Abre `InventarioGP\InventarioGP.exe`.
4. Comprueba la detección, consola y guardado local.
5. Configura la API y prueba el envío.
6. Desconecta red, guarda, cierra y vuelve a abrir.
7. Reconecta red y pulsa **Comprobar / reintentar**.
8. Verifica que el mismo `submission_id` aparece una sola vez.

**No copies solamente el `.exe` de la variante en carpeta:** necesita `_internal`.
No necesitas ejecutar como administrador para el funcionamiento normal.
Si la política corporativa bloquea scripts PowerShell o ejecutables sin firma,
consulta con TI; firma el paquete/script según esa política.

## 12. Medir apertura

Compara ambos builds en la misma VM y con la misma configuración. Ejemplo para
medir hasta que Windows detecta la primera ventana visible:

```powershell
$exe = Resolve-Path '.\dist\InventarioGP\InventarioGP.exe'
$timer = [Diagnostics.Stopwatch]::StartNew()
$process = Start-Process $exe -PassThru
do {
    Start-Sleep -Milliseconds 50
    $process.Refresh()
} while (-not $process.HasExited -and $process.MainWindowHandle -eq 0 -and $timer.Elapsed.TotalSeconds -lt 30)
$timer.Stop()
if ($process.MainWindowHandle -ne 0) {
    "Ventana visible: $($timer.Elapsed.TotalMilliseconds) ms"
} else {
    "No se detectó ventana en ese proceso. Revisa la aplicación y la consola."
}
```

En `onefile` PyInstaller usa un proceso hijo, por lo que esta medición del PID
inicial puede no detectar su ventana: utiliza Process Monitor o mide visualmente
desde el lanzamiento hasta la ventana en ambos casos. No confundas tiempo de vida
del proceso con tiempo de apertura. Registra primer arranque y cinco posteriores,
la mediana, antivirus activo, CPU/RAM de la VM y ubicación local del ejecutable.

## 13. Compilar automáticamente en GitHub

En el repositorio abre **Actions → Windows build → Run workflow**.
También se inicia con cada push a `main`.
Cuando termine correctamente, descarga el artefacto `InventarioGP-windows-x64`.
No necesita credenciales de Firebase para compilar o ejecutar las pruebas.

## Problemas frecuentes

- **Falta un módulo:** instala requirements con el Python de `.venv`.
- **No abre la ventana:** usa build `-Console`, revisa antivirus y logs.
- **Hardware parcial:** consulta consola; CIM/Storage puede estar restringido.
- **No aparece Office:** comprobar instalaciones Click-to-Run/MSI y registro;
  “No detectado” no implica ausencia absoluta.
- **Firestore no disponible:** comprobar proyecto, IAM, reloj, DNS, proxy y HTTPS.
- **Pendientes que no bajan:** leer consola; una lectura exitosa no garantiza escritura.
- **Exportación Excel:** usa `.\.venv\Scripts\python.exe excel.py --source local`.
- **Dos versiones de la aplicación:** ambas comparten datos si usan el mismo perfil.
  Ejecuta una sola instancia a la vez para simplificar los diagnósticos.
