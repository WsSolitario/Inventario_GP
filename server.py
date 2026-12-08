"""Optional gateway. Run on a server; never package its credentials in the client."""

import hmac
import os
import re
import threading

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from inventario_app.cloud import Cloud
from inventario_app.config import load_config

app = FastAPI(title="Inventario GP API", docs_url=None, redoc_url=None)
bearer = HTTPBearer(auto_error=False)
lock = threading.Lock()
cloud = None


def authenticate(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    expected = os.environ.get("INVENTARIO_SERVER_TOKEN", "")
    if not expected:
        raise HTTPException(503, "Servidor sin configurar")
    if credentials is None or not hmac.compare_digest(
        credentials.credentials.encode(), expected.encode()
    ):
        raise HTTPException(401, "No autorizado")


def get_cloud():
    global cloud
    with lock:
        if cloud is None:
            config = load_config()
            config["api_url"] = ""  # Never recursively call this API.
            cloud = Cloud(config)
            cloud.database()
    return cloud


@app.get("/health", dependencies=[Depends(authenticate)])
def health():
    try:
        latency = get_cloud().health()
        return {"status": "ok", "firestore_latency_ms": latency}
    except Exception:
        raise HTTPException(503, "Firestore no disponible") from None


@app.put("/inventory/{submission_id}", dependencies=[Depends(authenticate)])
async def save(submission_id: str, request: Request):
    if not re.fullmatch(r"[a-f0-9]{32}", submission_id):
        raise HTTPException(422, "Identificador inválido")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 128_000:
            raise HTTPException(413, "Registro demasiado grande")
    import json
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(422, "JSON inválido") from None
    if not isinstance(data, dict) or data.get("submission_id") != submission_id:
        raise HTTPException(422, "Registro inválido")
    if any(not isinstance(data.get(k), str) or not data[k].strip() or len(data[k]) > 200
           for k in ("agencia", "nombre_usuario", "area", "device_id")):
        raise HTTPException(422, "Campos requeridos inválidos")
    # Keep blocking gRPC operations off the ASGI event loop.
    from starlette.concurrency import run_in_threadpool
    def persist():
        get_cloud().send(submission_id, data)
    try:
        await run_in_threadpool(persist)
    except Exception:
        raise HTTPException(503, "No se pudo confirmar el registro") from None
    return {"status": "ok", "id": submission_id}
