# Pruebas y criterios de aceptación

## Automatizadas

```bash
python -m pip check
python -m ruff check .
python -m pytest -q
```

Las pruebas usan bases temporales, respuestas simuladas y ningún proyecto real.
Verifican reintentos tras escritura confirmada remotamente pero respuesta perdida,
persistencia entre reinicios, varios discos y capacidades de 2 TB, hardware con
timeout, IP pública inválida, filtrado de interfaces, comprobación real de lectura,
propagación de permisos denegados, HTTPS, rutas de configuración y exportaciones.

Prueba GUI local (requiere sesión gráfica; en Windows se usa Tk nativo):

```bash
python scripts/smoke_gui.py
```

Prueba opcional del servicio API:

```bash
python -m pip install -r requirements-api.txt httpx
python -m pytest -q tests/test_api.py
```

## Matriz manual Windows

| Caso | Resultado esperado |
|---|---|
| VM limpia sin Python | Paquete completo abre sin instalar dependencias |
| Sin `wmic` | CPU/modelo/serie detectados por CIM |
| VM con disco virtual | Capacidad real; medio desconocido si el proveedor no lo informa |
| SSD + HDD / NVMe físico | Todos los discos, capacidad individual y bus separado |
| RAM instalada vs reservada | Valores diferenciados |
| Office Click-to-Run / MSI / ausente | Producto y versión o “No detectado” |
| Antivirus / Windows Server | Detección o advertencia parcial |
| VPN + Ethernet/Wi-Fi | Lista de interfaces y dirección elegida por ruta |
| Sin internet al arrancar | UI operativa y estado sin confirmación |
| Guardar sin red, cerrar y abrir | Pendiente conservado en SQLite |
| Reconectar | Reintento y documento confirmado |
| Respuesta perdida después de escritura | Mismo ID en el reintento |
| Credencial inválida / IAM denegado | Error visible; pendiente conservado |
| Lectura permitida y escritura denegada | No anunciar envío exitoso |
| Usuario estándar, carpeta protegida del ejecutable | Datos en perfil de usuario |
| Acentos y nombres con espacios | Guardado y CSV/Excel correctos |
| Cerrar durante detección/envío | Cierra sin bloquear; pendientes reintentables |
| Paquete onedir / onefile | Registrar tiempos de apertura en el mismo equipo |

Las capturas manuales nuevas crean historial. No se deduplican inventarios distintos
del mismo equipo; `device_id` sirve para relacionarlos.

## Credenciales y compilación

Antes de publicar, comprueba que no se incluyen claves, datos reales o logs:

```bash
git ls-files
```

Por defecto el `.spec` incorpora únicamente el script de consulta PowerShell como dato adicional.
Al utilizar explícitamente `-CredentialsFile`, también incorpora la clave y los
ajustes de conexión. El build estándar de GitHub no usa esa opción.
El icono se utiliza al compilar Windows. Los antiguos Excel, JSON de servicio,
ejecutables y la copia antigua del script se conservan localmente y están ignorados.

## Estado de validación

Validación inicial en Fedora, Python 3.14.10:

- `pip check`: sin dependencias incompatibles.
- Ruff: sin errores.
- pytest: 14 pruebas aprobadas, incluidas las 3 del servicio API.
- La biblioteca Starlette emitió una advertencia de deprecación de su integración
  de pruebas con httpx; no afectó a los resultados.
- Interfaz real desde código: abierta y detección completada.
- Scripts PowerShell: sintaxis comprobada con el parser de PowerShell.
- Empaquetado Linux con PyInstaller 6.22.3: correcto.
- Ejecutable Linux `--smoke-test`: interfaz, hardware parcial, configuración ausente
  y guardado local correctos. UI creada en 565 ms en esa ejecución; no incluye
  el tiempo de arranque del bootloader ni es una medición Windows.
- Se corrigió la inclusión de `PIL._tkinter_finder`, necesaria para iniciar el
  paquete con las versiones de Pillow/Tk de este entorno.

La compilación Windows, precisión de CIM/registro en hardware físico y latencia
real de Firebase requieren Windows y un proyecto de prueba configurado. No se
escribieron registros de prueba en los proyectos Firebase originales.

Actualización 2.0.1:

- 18 pruebas aprobadas, con casos adicionales de error TLS, selección del almacén
  de Windows y mensajes diferenciados de configuración.
- Ruff, `pip check`, empaquetado Linux y prueba gráfica del ejecutable: correctos.
- La confianza en la CA corporativa real debe comprobarse en la VM Windows;
  las pruebas locales simulan la selección del almacén y los fallos de certificados.

Actualización 2.1.0:

- 37 pruebas aprobadas. Nuevos casos para ediciones comerciales de Office con la
  misma versión 16.0, aplicaciones instaladas, directorios sin edición identificable,
  varios discos, NVMe, medios desconocidos y tipos de equipo.
- Prueba GUI real: consola oculta inicialmente, conservación de logs, alternancia
  mostrar/ocultar, autocompletado, conservación de correcciones manuales,
  restauración de valores detectados y origen de los campos guardados.
- Parser PowerShell: sintaxis correcta del colector actualizado.
- En Windows se debe verificar la edición con Aplicaciones instaladas y las claves
  ClickToRun reales; las pruebas de normalización usan evidencias simuladas.

Exportación legible:

- 44 pruebas aprobadas, incluidas 7 nuevas para generación y lectura del Excel,
  conversión de fechas, múltiples discos, correcciones manuales, campos antiguos,
  datos vacíos, texto que podría interpretarse como fórmula y equivalencia CSV/local.
- Exportación local en modo SQLite de solo lectura; una ruta inexistente produce
  un error sin crear una base vacía.
- Ruff y parser del script PowerShell de exportación: correctos.
- Las pruebas generan libros con datos ficticios; no consultan colecciones reales.

Actualización 2.1.2 (prueba posterior al build):

- 48 pruebas aprobadas; nuevos casos verifican cierre de conexiones SQLite,
  rollback y cierre ante errores, diagnóstico sin stdout/stderr y sustitución de
  resultados antiguos.
- Prueba gráfica desde código y desde el paquete Linux: aprobadas (1,11 y 1,03
  segundos respectivamente en esta ejecución). No son mediciones del arranque normal.
- El diagnóstico se escribe fuera del directorio temporal y captura fallos sin
  abrir un diálogo modal de error de PyInstaller.
- La corrección debe verificarse en la VM Windows que reportó el timeout; ese
  mensaje no contenía el traceback de la causa original.

Actualización 2.2.0 (conexión integrada opcional):

- 53 pruebas aprobadas, con casos de configuración integrada, prioridad de ajustes
  externos, aislamiento de la prueba automática y validación de los archivos de build.
- Compilación Linux `onefile` con una credencial ficticia: correcta. Se verificó
  que contiene el JSON y el proyecto/colección esperados.
- Prueba gráfica de ese paquete: aprobada, comprobando que sus credenciales
  integradas se desactivan durante el diagnóstico. No se usaron claves reales.
- El paquete Windows con la clave real se debe generar y probar en la VM.

Actualización 2.3.0 (corrección de datos antes de guardar):

- 64 pruebas aprobadas: campos ausentes, valores genéricos de fabricante, capacidad
  parcialmente detectada, validación de IP, excepciones explícitas “No aplica”,
  conservación de originales y prioridad de correcciones en el reporte.
- Prueba gráfica: abre la ventana de corrección con modelo/serie ausentes,
  cancela sin crear registros, completa los campos y comprueba persistencia y
  origen manual del modelo y número de serie.
