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
Para incluirla de forma explícita en un build, utiliza la opción documentada abajo;
no necesitas editar el `.spec`.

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
5. Abre el ejecutable con `--smoke-test`, usando datos temporales, sin credenciales
   ni envío real, para comprobar interfaz, detección y guardado. Termina cuando
   recibe los resultados y guarda `dist\smoke-test-result.json`.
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

### Ejecutable único con conexión integrada (2.2.0)

Puedes incluir la cuenta de servicio, su proyecto y la colección para que equipos
nuevos no necesiten copiar ningún JSON ni crear `config.json`.
La cuenta conserva sus permisos IAM y la clave puede extraerse del ejecutable;
`onefile` no cifra secretos. La cantidad de equipos simultáneos no cambia ese hecho.

Con el JSON real disponible en la máquina de compilación:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\build-windows.ps1 -OneFile -CredentialsFile ".\inventariogp-83fa2-firebase-adminsdk-etu9u-3ea32c41d9.json" -Collection "Inventario_Equipos_Nuevos"
```

Distribuye solamente `dist\InventarioGP.exe`. La configuración integrada toma
`firebase_project` del propio JSON y utiliza exactamente la colección indicada.
No requiere Python, `_internal`, una clave externa ni configuración externa en
un equipo nuevo. Requiere red y permisos de acceso válidos.

Si el equipo ya tiene `%LOCALAPPDATA%\InventarioGP\config.json`, sus campos prevalecen
sobre los integrados. Para probar exclusivamente la configuración integrada, renombra
ese archivo, por ejemplo a `config-anterior.json`, conservando una copia.
Las variables `GOOGLE_APPLICATION_CREDENTIALS`, `INVENTARIO_API_URL` e
`INVENTARIO_API_TOKEN` también prevalecen si están definidas.
La consola muestra el origen de configuración, proyecto y colección efectivos.

La prueba automática desactiva las credenciales integradas y no envía registros
a Firebase. Después del build prueba un envío normal en el destino que elegiste.
`INVENTARIO_DISABLE_EMBEDDED_CONFIG=1` se reserva para esa prueba; no lo establezcas
en los equipos donde quieras usar la configuración integrada.

Las claves y los archivos generados permanecen en ubicaciones ignoradas por Git
(`build/`, `dist/` y archivos JSON privados). El workflow estándar de GitHub
no recibe claves y genera un paquete sin credenciales integradas.
Para actualizar/revocar una clave distribuida, genera un nuevo paquete con la clave
nueva y revoca la anterior cuando corresponda.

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

### “La prueba del ejecutable excedio 90 segundos”

Si aparece después de `Build complete!`, el ejecutable **sí se compiló**. Lo que
falló fue la validación posterior, por lo que el script no generó el ZIP final.
Ese mensaje por sí solo no identifica la causa.

Desde 2.1.2 se cierran explícitamente las conexiones SQLite (el contexto de SQLite
solo confirma/revierte transacciones y no cierra archivos). Esto evita mantener la
base temporal bloqueada en Windows. Además, cualquier error de la prueba se guarda
en un archivo en lugar de terminar en un diálogo de error de PyInstaller que
podría quedar esperando un clic. La prueba deja de esperar 45 segundos fijos y
valida cuando recibe la detección y la respuesta de configuración.

Actualiza y comprueba primero el código sin recompilar:

```powershell
git pull --ff-only
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe scripts\smoke_gui.py --diagnostic-output .\smoke-source-result.json
Get-Content .\smoke-source-result.json
```

Debe indicar `"status": "passed"`. Después compila normalmente:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\build-windows.ps1
```

Si la prueba del paquete falla, consulta:

```powershell
Get-Content .\dist\smoke-test-result.json
```

El resultado incluye etapa, duración y traceback cuando se capturó una excepción.
Si no existe, el proceso no llegó a iniciar el diagnóstico: utiliza un build
`-Console` para revisar errores de carga anteriores al arranque de la aplicación.
No cierres manualmente la ventana durante la prueba. GitHub Actions conserva
también el archivo de diagnóstico como artefacto aunque el build falle.

## Certificados: `self-signed certificate in certificate chain`

Este error indica que no se pudo verificar la cadena HTTPS que recibió la aplicación.
Es frecuente con inspección TLS de un proxy/antivirus corporativo, aunque el mensaje
por sí solo no identifica quién emitió el certificado.

Desde **2.0.1**, las conexiones HTTPS de Python en Windows usan `truststore` para
consultar el almacén de confianza de Windows, manteniendo la validación de certificado
y nombre del servidor. Esto incluye Requests y el transporte OAuth de Firebase.
**gRPC, utilizado por Firestore, tiene su propio almacén de raíces**, explicado abajo.

### 1. Actualizar el código y las dependencias

```powershell
git pull --ff-only
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe inventario.py
```

En la consola debe aparecer `HTTPS: validación con el almacén de certificados de Windows`.
Para actualizar un ejecutable ya generado, vuelve a compilarlo con el script de build.

### 2. Comparar Windows y Python

```powershell
Get-Date
Invoke-RestMethod 'https://api.ipify.org'
.\.venv\Scripts\python.exe -c "from inventario_app.network import requests; r=requests.get('https://api.ipify.org',timeout=(3,5)); r.raise_for_status(); print(r.text)"
```

Si ambos fallan, revisa el certificado que presenta esa URL y solicita a TI la CA
legítima del proxy/antivirus. Confirma emisor y huella mediante un canal de confianza.
La actualización no convierte certificados desconocidos en confiables.

Si TI confirma que su CA debe confiarse para ese usuario, puedes importarla en su
almacén de raíces (usa el archivo real proporcionado por TI):

```powershell
Import-Certificate -FilePath 'C:\Certificados\CA-corporativa.cer' -CertStoreLocation Cert:\CurrentUser\Root
```

Cuando la aplicación se ejecuta con otra cuenta, como servicio o con elevación,
el almacén de usuario puede ser distinto. TI puede distribuir la CA al almacén de
equipo mediante su política corporativa. Reinicia la aplicación tras el cambio.
No desactives la validación HTTPS ni uses `verify=False`.

### 3. Firebase directo: raíces adicionales para gRPC

Si la consulta de IP funciona pero Firestore falla específicamente por certificados,
crea un bundle **PEM** con raíces públicas y la CA corporativa aprobada por TI.
No uses una clave privada ni un certificado final del sitio como raíz.

```powershell
$bundle = Join-Path $env:LOCALAPPDATA 'InventarioGP\ca-bundle.pem'
New-Item -ItemType Directory -Force (Split-Path $bundle) | Out-Null
.\.venv\Scripts\python.exe -c "import certifi,pathlib,sys; pathlib.Path(sys.argv[1]).write_bytes(pathlib.Path(certifi.where()).read_bytes()+b'\n'+pathlib.Path(sys.argv[2]).read_bytes())" $bundle 'C:\Certificados\CA-corporativa.pem'
$env:REQUESTS_CA_BUNDLE = $bundle
$env:GRPC_DEFAULT_SSL_ROOTS_FILE_PATH = $bundle
.\.venv\Scripts\python.exe inventario.py
```

Las variables anteriores afectan solo a procesos iniciados desde esa terminal.
Si funcionó, puedes persistirlas para ese usuario:

```powershell
[Environment]::SetEnvironmentVariable('REQUESTS_CA_BUNDLE', $bundle, 'User')
[Environment]::SetEnvironmentVariable('GRPC_DEFAULT_SSL_ROOTS_FILE_PATH', $bundle, 'User')
```

Abre una sesión nueva de Windows para que los programas lanzados desde el escritorio
hereden las variables. Mantén el bundle actualizado cuando roten las CA. Un proxy
también puede bloquear HTTP/2/gRPC aunque sus certificados sean confiables.
En modo API, el cliente solo utiliza HTTPS; la conexión gRPC se realiza en el servidor.

## Interpretar los datos de una VM Windows Server

- `QEMU HARDDISK` y `Standard PC (Q35 + ICH9, 2009)` describen hardware virtual.
- `Unspecified` significa que Windows no informa si el medio físico es SSD o HDD;
  no debe inferirse a partir de que el bus virtual sea SATA.
- `274.9 GB (256.0 GiB)` son dos unidades de la misma capacidad, no una discrepancia.
- Una serie BIOS vacía puede ser normal en una VM. Se utiliza el UUID para la identidad;
  los clones deben tener UUID distintos en Proxmox.
- Una lista vacía de antivirus no demuestra que no haya antivirus: SecurityCenter2
  no siempre informa productos en Windows Server.
- Varias IPv6, interfaces virtuales y adaptadores de túnel pueden coexistir.
  La IP principal es la elegida por la ruta IPv4 consultada, no necesariamente la
  interfaz deseada para gestión.
- `registro` se guarda en UTC (`+00:00`); la consola usa hora local. Es normal ver
  una diferencia de horas entre ambos.

El mensaje **“Falta configurar api_url o firebase_credentials”** es independiente
de los errores TLS. Sigue el paso 8 de esta guía: las credenciales no viajan en
GitHub ni dentro del `.exe`.
