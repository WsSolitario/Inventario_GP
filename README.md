# Inventario GP

Inventario de equipos Windows y Linux con interfaz Tkinter/ttkbootstrap, diagnóstico
integrado y sincronización con Cloud Firestore.

## Descargar / compilar para Windows

**[Guía paso a paso: Chocolatey, Python, compilación y pruebas](docs/WINDOWS.md)**

No necesitas OpenCode en la VM. Solo necesitas Python y herramientas de desarrollo
en la máquina que compila. Los equipos destinatarios ejecutan el paquete sin
instalar Python, pip ni bibliotecas.

La variante predeterminada es **onedir**: una carpeta con `InventarioGP.exe` y
`_internal`. Distribuye toda la carpeta, comprimida en ZIP. Evita la extracción
de dependencias en cada arranque que hace la variante de un solo archivo.

GitHub Actions compila Windows x64 en cada push a `main` y permite descargar
el resultado desde **Actions → Windows build → Artifacts**.
Un build exitoso no sustituye las pruebas en equipos Windows reales.

## Funcionalidad

- Ventana independiente de las consultas de hardware y red.
- Windows: CIM, Storage y registro; no usa `wmic` ni `Win32_Product`.
- Discos físicos individuales, bytes originales y capacidad en GB/GiB.
- RAM instalada cuando está disponible; memoria utilizable identificada por separado.
- CPU, modelo, número de serie, UUID, Office, antivirus e interfaces de red.
- Campos de Office, antivirus, tipo de equipo y almacenamiento completados automáticamente;
  se pueden corregir y las correcciones se conservan al volver a detectar.
- Nombre comercial de Office desde ProductReleaseIds o aplicaciones instaladas;
  directorios de instalación como respaldo, sin deducir la edición por `Office16`.
- Botón **Usar valores detectados** para restaurar el autocompletado. Se conservan
  los datos detectados y el origen automático/manual de cada campo al guardar.
- Consola oculta inicialmente, con botón **Mostrar consola / Ocultar consola**,
  niveles, copia, exportación y archivos de log rotativos.
- Datos técnicos JSON ocultos inicialmente, con botón independiente
  **Mostrar datos / Ocultar datos**. Los campos autocompletados siguen visibles.
- Al guardar, revisión de datos faltantes en una ventana flotante: modelo, serie,
  procesador, RAM, almacenamiento, tipo de equipo, Office, antivirus e IP.
  Se completan antes del envío; cancelar no crea un registro.
- Comprobación real de lectura de Firestore, con latencia y fecha de confirmación.
- Cola SQLite persistente; reintentos periódicos mientras la aplicación está abierta.
- Después de guardar, usa **Detectar de nuevo** para preparar una captura nueva.
- Un ID por envío: un reintento sobrescribe ese mismo documento, evitando duplicados
  por respuestas perdidas. Una nueva captura crea un registro histórico nuevo.
- `device_id` identifica el equipo por UUID/serie; si no están disponibles usa el
  hostname y lo declara. Clones de VM con UUID repetido requieren corregir su UUID.
- Exportación local CSV desde la interfaz y Excel mediante `excel.py`.
- Modo API para que los clientes no necesiten claves administrativas de Firebase.

## Desarrollo en Fedora

```bash
sudo dnf install python3-pip python3-tkinter
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python inventario.py
python -m pytest -q
python -m ruff check .
```

El desarrollo local puede usar Python 3.14; el build Windows está estandarizado en
**Python 3.13 x64**. `lsblk` (util-linux) se utiliza para discos Linux. Algunos datos
DMI no están disponibles para usuarios normales; la interfaz muestra datos parciales.

## Configuración y datos

Se puede abrir y guardar localmente sin configurar Firebase. La consola mostrará
que falta configuración y mantendrá los registros pendientes.

| Sistema | Directorio predeterminado |
|---|---|
| Windows | `%LOCALAPPDATA%\InventarioGP` |
| Linux | `${XDG_DATA_HOME:-~/.local/share}/InventarioGP` |

Allí se guardan `config.json`, `inventory.db` e `inventario.log` (más tres rotaciones).
No dependen de que la carpeta del ejecutable tenga permisos de escritura.

Copia `config.example.json` como `config.json` en ese directorio y reinicia
la aplicación después de editarlo. Las rutas relativas de credenciales se
resuelven respecto del archivo de configuración.

Variables opcionales:

- `INVENTARIO_CONFIG`: ruta alternativa del archivo de configuración.
- `INVENTARIO_DATA_DIR`: directorio de datos alternativo.
- `GOOGLE_APPLICATION_CREDENTIALS`: ruta de credenciales, prevalece sobre config.
- `INVENTARIO_API_URL`, `INVENTARIO_API_TOKEN`: configuración del cliente API.

Para varios equipos se recomienda la **[API intermediaria](docs/API.md)**.
Por defecto, las credenciales administrativas no se incluyen en el ejecutable ni en Git.
El modo Firebase directo queda disponible para una estación de administración.
También existe una compilación explícita con `-CredentialsFile` para incluir la clave
y el destino en el paquete; consulta la sección de ejecutable con conexión integrada
en [docs/WINDOWS.md](docs/WINDOWS.md). La clave incluida es extraíble.

La comprobación periódica usa una lectura de `_diagnostics/connectivity`; no hace
falta crear ese documento. Una respuesta “no existe” confirma acceso de lectura.
Esto no confirma permisos de escritura: estos se comprueban al enviar un registro.
Intervalo predeterminado: 60 segundos; mínimo: 30. Las lecturas pueden facturarse.

## Exportar Excel

```bash
python excel.py --source local --output inventario_gp.xlsx
python excel.py --source firestore --output inventario_firestore.xlsx
python excel.py --source csv --input inventario.csv --output inventario_reporte.xlsx
```

El reporte incluye **Resumen, Equipos, Discos, Avisos y Cómo leer el reporte**, con
columnas en español, filtros y explicaciones de los datos faltantes. Incluye los
campos principales del inventario y convierte los discos/avisos a tablas legibles.
Se conservan todas las capturas; no se deduplican equipos ni se modifica Firebase.
La exportación remota usa el proyecto y colección configurados y requiere credenciales
directas en la estación administradora.

En Windows puedes ejecutar `scripts/exportar-reporte.ps1`, que consulta Firestore
por defecto y genera un nombre de archivo con fecha y hora.
**[Instrucciones paso a paso para exportar](docs/EXPORTAR.md)**.

## Validación y límites

Consulta **[la matriz de pruebas](docs/PRUEBAS.md)**. La detección Windows y el arranque
del `.exe` se deben comprobar en la VM y en equipos físicos. No se garantiza un
tiempo de apertura sin medirlo en el equipo objetivo. Office se identifica por
productos/versiones del registro; no se verifica su activación. El proveedor
SecurityCenter2 puede no existir en Windows Server. En RAID, USB y VM el sistema
puede reportar tipo de disco desconocido.

## Autodetección en la interfaz (2.1.0)

- **Office:** nombres como Microsoft 365 para negocios, Microsoft Office Hogar y
  Empresas 2021 o Microsoft Office LTSC Pro Plus 2021. La compilación técnica
  `16.0...` aparece aparte. No se verifica activación ni titular de licencia.
- **Antivirus:** SecurityCenter2; como respaldo en Windows, Microsoft Defender
  mediante `Get-MpComputerStatus` si informa servicio y antivirus habilitados.
  Una respuesta vacía se presenta como **No detectado**, no como “no instalado”.
- **Equipo:** modelo/fabricante virtual, tipo de SO, chasis y PCSystemType.
  Una VM Windows Server se muestra como **Virtual**.
- **Almacenamiento:** HDD, SSD, SSD NVMe o combinación de los discos detectados.
  SATA es un bus y no determina si un disco es HDD o SSD. QEMU/RAID/USB pueden
  mostrarse como **No determinado**; los bytes y detalles originales se conservan.
- **Fuentes:** la vista JSON incluye `office_evidence`, `office_detection_source`,
  `antivirus_detection_source` y los valores detectados. `field_sources` registra
  el origen de los campos de formulario al guardar.

## Completar datos faltantes al guardar (2.3.0)

Si algún dato no pudo detectarse, **Guardar y enviar** abre una ventana con los
campos que necesitan revisión y el resultado previo de cada consulta.

- Escribe el modelo, número de serie u otro dato que corresponda.
- Puedes escribir **No aplica** cuando el dato no corresponda (por ejemplo,
  una VM sin número de serie), o **No instalado** para Office/antivirus ausentes.
- Una IP debe tener formato válido; la IP pública no puede ser privada. Si
  desactivaste su consulta, no se te solicita.
- **Aplicar y guardar** valida y guarda el registro. **Cancelar**, Escape o
  cerrar la ventana regresa al formulario sin crear una nueva captura.
- El registro conserva `automatic_originals` y marca las correcciones con
  `field_sources: manual`. Los datos corregidos se muestran en la vista de datos
  y en el Excel, incluida RAM/capacidad corregidas.
- La ventana tiene desplazamiento para revisar todos los campos faltantes.
