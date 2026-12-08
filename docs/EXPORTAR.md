# Exportar un inventario fácil de entender

El script `excel.py` genera un libro Excel listo para abrir en Excel o LibreOffice.
No modifica ni elimina los registros originales.

## Qué contiene el archivo

| Hoja | Para qué sirve |
|---|---|
| **Resumen** | Ver el origen, cantidad de capturas, pendientes y registros por agencia. |
| **Equipos** | Consultar persona, agencia, equipo, Office, antivirus, RAM, capacidad y estado. |
| **Discos** | Ver cada disco por separado, su tipo y capacidad. |
| **Avisos** | Revisar errores de detección, correcciones manuales y datos que requieren atención. |
| **Cómo leer el reporte** | Explicaciones de los términos y de los datos faltantes. |

Los encabezados están en español, con filtros y filas alternadas. Los encabezados
y las primeras columnas de Equipos permanecen visibles al desplazarse.
Los envíos pendientes se resaltan en amarillo.

## 1. Preparar la estación que exportará

En tu VM Windows, cierra Excel si tienes abierto un reporte que vas a reemplazar:

```powershell
cd C:\dev\Inventario_GP
git pull --ff-only
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Esta estación necesita Python. Las personas que reciben el `.xlsx` solo necesitan
Excel, LibreOffice u otro lector compatible; no necesitan Python.
No es necesario recompilar el ejecutable de captura para usar el exportador.

## 2. Exportar todos los registros de Firebase (recomendado)

Comprueba que `%LOCALAPPDATA%\InventarioGP\config.json` contiene:

- La ruta de tu clave de cuenta de servicio en `firebase_credentials`.
- El proyecto correcto en `firebase_project`.
- La colección deseada en `collection`, por ejemplo `Inventario_Equipos_Nuevos`.

Se usa esa colección exactamente, respetando mayúsculas y guiones bajos.
La API de captura no ofrece exportación: usa credenciales directas en esta estación.

Ejecuta:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\exportar-reporte.ps1
```

Se generará un archivo en la carpeta actual con un nombre como:

```text
Inventario_2026-12-08_10-30-00.xlsx
```

El script muestra el proyecto y la colección consultados para evitar confusiones.
Cada exportación remota realiza lecturas de Firestore, sujetas a su facturación.

Para escoger el nombre del archivo:

```powershell
.\.venv\Scripts\python.exe excel.py --source firestore --output "Inventario para Administracion.xlsx"
```

## 3. Exportar solamente los registros locales del `.exe`

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\exportar-reporte.ps1 -Origen local
```

Lee `%LOCALAPPDATA%\InventarioGP\inventory.db` del usuario que ejecuta el script.
Incluye registros enviados y pendientes de ese perfil, no los de todos los equipos.
Si la aplicación fue ejecutada como otro usuario, su base está en el perfil de ese usuario.

Para leer una copia de la base de otro equipo:

```powershell
.\.venv\Scripts\python.exe excel.py --source local --input "C:\Reportes\inventory.db" --output "Reporte local.xlsx"
```

Cierra la aplicación antes de copiar su base para obtener una copia consistente.

## 4. Convertir un CSV generado por el `.exe`

En la aplicación pulsa **Exportar CSV local**. Después:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\exportar-reporte.ps1 -Origen csv -Entrada "C:\Reportes\inventario.csv"
```

También funciona directamente:

```powershell
.\.venv\Scripts\python.exe excel.py --source csv --input "C:\Reportes\inventario.csv" --output "Reporte entendible.xlsx"
```

El lector acepta el CSV separado por comas generado por la aplicación. Los campos
de discos/avisos se convierten en tablas y texto; no se muestran como bloques JSON.
Es preferible usar el archivo original de la aplicación, antes de editarlo con Excel.

## 5. Cómo leer los resultados

1. Abre **Resumen** y confirma de dónde provienen los datos.
2. Abre **Equipos** y filtra por agencia o persona.
3. Consulta **Discos** para equipos con varios dispositivos.
4. Revisa **Avisos** antes de interpretar un dato faltante como una falla.

### Criterios del reporte

- Una fila de Equipos es una captura. Si registraste el mismo equipo varias veces,
  aparecerán varias filas: se conserva el historial, no se suman como equipos únicos.
- Las correcciones manuales de Office, antivirus, tipo de equipo y almacenamiento
  tienen prioridad para la presentación.
- Los detalles de cada disco siguen reflejando lo detectado, aunque se haya corregido
  manualmente el tipo general de almacenamiento.
- `No informado` significa que el origen no incluye ese dato; `No detectado` no
  significa necesariamente que el programa o componente no esté instalado.
- Una IP privada guardada antiguamente como pública se marca como **No confirmada**
  y se explica en Avisos; no se modifica el documento de Firebase.
- La capacidad se presenta en GB y GiB, conservando los valores reales.
- Registros antiguos sin desglose de discos mantienen la capacidad que tenían
  guardada. No se inventan discos ni versiones de programas.
- Las fechas con zona horaria se convierten a `America/Mexico_City`. Las fechas antiguas
  sin zona se conservan como **hora original**. Puedes elegir otra zona:

```powershell
.\.venv\Scripts\python.exe excel.py --source firestore --timezone America/Mazatlan --output "Inventario Mazatlan.xlsx"
```

## Problemas frecuentes

- **No existe la base local:** usa `--source firestore` para los registros remotos
  o selecciona la copia correcta con `--input`.
- **No se puede guardar:** cierra el archivo en Excel y revisa permisos y carpeta de salida.
- **Firebase no configurado:** revisa `config.json`; el exportador no usa claves dentro del repositorio automáticamente.
- **Colección vacía:** se genera un reporte con encabezados y la indicación “No se encontraron registros”.
- **La exportación local tiene menos filas que Firebase:** cada origen tiene un alcance diferente.
