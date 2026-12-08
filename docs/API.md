# API para distribuir clientes sin claves administrativas

`server.py` implementa un servicio intermediario con dos operaciones:

- `GET /health`: lectura real de Firestore.
- `PUT /inventory/{submission_id}`: escritura idempotente en la colección configurada.

El servidor conserva la clave administrativa; el `.exe` usa HTTPS y un token.
Es una API básica para despliegue interno: el token compartido permite consultar
salud y enviar inventarios, no consultar/exportar toda la colección. Para revocación
individual por dispositivo, sustituye el token compartido por identidad por equipo.

## Preparar servidor Linux

En una VM/servidor con conectividad a Firestore, desde el repositorio:

```bash
python3 -m venv .venv-api
source .venv-api/bin/activate
python -m pip install -r requirements-api.txt
```

Configura un archivo fuera del repositorio, por ejemplo `/etc/inventario/config.json`:

```json
{
  "firebase_credentials": "/etc/inventario/service-account.json",
  "firebase_project": "ID_REAL_DEL_PROYECTO",
  "collection": "inventario_equipos_pruebas",
  "health_document": "_diagnostics/connectivity"
}
```

Genera un token y guárdalo en el gestor de secretos/configuración de tu servidor:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Establece variables para el proceso (el siguiente token es un marcador, reemplázalo):

```bash
export INVENTARIO_CONFIG=/etc/inventario/config.json
export INVENTARIO_SERVER_TOKEN='REEMPLAZAR_CON_TOKEN_GENERADO'
uvicorn server:app --host 127.0.0.1 --port 8000
```

Instala un proxy HTTPS (Caddy/nginx o el que ya uses) delante de `127.0.0.1:8000`,
con certificado válido para tu dominio. Ejecuta Uvicorn como servicio persistente
con un usuario dedicado y lectura de las credenciales. Configura en el proxy
límite de cuerpo de 128 KB, tiempos de espera y límites de peticiones apropiados.
El código también limita el tamaño del cuerpo recibido.

## Probar localmente

Con el servidor iniciado y las variables anteriores:

```bash
curl --fail -H "Authorization: Bearer $INVENTARIO_SERVER_TOKEN" http://127.0.0.1:8000/health
```

Debe devolver `status: ok` y latencia si Firestore respondió.
Un token incorrecto devuelve 401; falta de configuración o acceso remoto devuelve 503.

## Configurar cada cliente

En su directorio de datos crea `config.json`:

```json
{
  "api_url": "https://inventario.tu-dominio.example",
  "api_token": "TOKEN_REAL",
  "health_interval_seconds": 60
}
```

Reinicia la aplicación. Nunca configures `api_url` con HTTP remoto: el cliente solo
permite HTTP para localhost durante pruebas. No distribuyas el JSON de cuenta de
servicio en los equipos cliente.

Para exportar desde Firestore usa `excel.py --source firestore` en una estación
administradora con credenciales directas; el servicio no publica un endpoint de exportación.
