"""CRM de Amara Labs: API para la pantalla + servidor MCP para el agente.

Variables de entorno:
  CRM_ALMACEN=firestore   usa Firestore (si falta, un JSON local)
  CRM_CLAVE               clave de la pantalla (si falta, entra sin clave: solo local)
  CRM_SECRETO             firma de la cookie de sesión
  CRM_TOKEN_MCP           token del MCP (si falta, MCP abierto: solo local)
  TELEGRAM_TOKEN, TELEGRAM_CHAT   bot y chat de los recordatorios (opcional)
"""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import os
import re
import time
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import avisos, okf
from .almacen import crear_almacen
from .mcp_servidor import app_mcp, crear_mcp
from .servicio import CRM, ErrorCRM

RAIZ = Path(__file__).resolve().parent.parent
CLAVE = os.environ.get("CRM_CLAVE", "")
SECRETO = os.environ.get("CRM_SECRETO", "solo-local").encode()
TOKEN_MCP = os.environ.get("CRM_TOKEN_MCP", "")
COOKIE = "crm_sesion"
DIAS_SESION = 30

crm = CRM(crear_almacen())
mcp = crear_mcp(crm)
_mcp_asgi = app_mcp(mcp)


@contextlib.asynccontextmanager
async def _vida(_: FastAPI):
    async with mcp.session_manager.run():
        yield


api = FastAPI(title="Amara CRM", lifespan=_vida, docs_url=None, redoc_url=None, openapi_url=None)


# ------------------------------------------------------------------ sesión
def _firmar(vence: int) -> str:
    firma = hmac.new(SECRETO, str(vence).encode(), hashlib.sha256).hexdigest()
    return f"{vence}.{firma}"


def _sesion_valida(valor: str | None) -> bool:
    if not CLAVE:
        return True
    try:
        vence, _ = (valor or "").split(".")
        return int(vence) > time.time() and hmac.compare_digest(valor, _firmar(int(vence)))
    except ValueError:
        return False


@api.middleware("http")
async def _puerta(request: Request, call_next):
    ruta = request.url.path
    if ruta.startswith("/api/") and ruta not in ("/api/entrar", "/api/sesion"):
        if not _sesion_valida(request.cookies.get(COOKIE)):
            return JSONResponse({"detail": "Sesión vencida"}, status_code=401)
        crm.a.refrescar()
    respuesta = await call_next(request)
    if ruta.startswith("/api/"):
        respuesta.headers["Cache-Control"] = "no-store"
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["X-Frame-Options"] = "DENY"
    respuesta.headers["Referrer-Policy"] = "no-referrer"
    return respuesta


@api.exception_handler(ErrorCRM)
async def _error_crm(_: Request, e: ErrorCRM):
    return JSONResponse({"detail": str(e)}, status_code=400)


@api.get("/api/sesion")
def sesion(request: Request):
    return {"dentro": _sesion_valida(request.cookies.get(COOKIE)), "pide_clave": bool(CLAVE)}


@api.post("/api/entrar")
def entrar(response: Response, cuerpo: dict = Body(...)):
    if not hmac.compare_digest(str(cuerpo.get("clave", "")).encode(), CLAVE.encode()):
        time.sleep(1.5)
        raise HTTPException(401, "Clave incorrecta")
    vence = int(time.time()) + DIAS_SESION * 86400
    response.set_cookie(COOKIE, _firmar(vence), max_age=DIAS_SESION * 86400, httponly=True,
                        secure=bool(CLAVE), samesite="strict")
    return {"dentro": True}


@api.post("/api/salir")
def salir(response: Response):
    response.delete_cookie(COOKIE)
    return {"dentro": False}


# -------------------------------------------------------------------- datos
ACTOR = "noelia"


@api.get("/api/estado")
def estado():
    return crm.estado()


@api.get("/api/pulso")
def pulso():
    """Barato: la pantalla lo consulta para saber si algo cambió."""
    return {"marca": crm.ultimo_evento()}


@api.get("/api/empresas/{empresa_id}")
def ficha(empresa_id: str):
    return crm.ficha_empresa(empresa_id)


@api.post("/api/empresas")
def guardar_empresa(datos: dict = Body(...)):
    return crm.guardar_empresa(ACTOR, datos)


@api.post("/api/contactos")
def guardar_contacto(datos: dict = Body(...)):
    return crm.guardar_contacto(ACTOR, datos)


@api.post("/api/interacciones")
def registrar_interaccion(datos: dict = Body(...)):
    return crm.registrar_interaccion(ACTOR, datos)


@api.post("/api/tareas")
def guardar_tarea(datos: dict = Body(...)):
    return crm.guardar_tarea(ACTOR, datos)


@api.post("/api/propuestas")
def guardar_propuesta(datos: dict = Body(...)):
    return crm.guardar_propuesta(ACTOR, datos)


@api.post("/api/publicaciones")
def guardar_publicacion(datos: dict = Body(...)):
    return crm.guardar_publicacion(ACTOR, datos)


@api.post("/api/publicaciones/{pub_id}/decidir")
def decidir_publicacion(pub_id: str, datos: dict = Body(...)):
    return crm.decidir_publicacion(ACTOR, pub_id, datos.get("decision", ""),
                                   datos.get("nota") or "", datos.get("url") or "")


@api.post("/api/experimentos")
def guardar_experimento(datos: dict = Body(...)):
    return crm.guardar_experimento(ACTOR, datos)


@api.post("/api/metas")
def guardar_meta(datos: dict = Body(...)):
    return crm.guardar_meta(ACTOR, datos)


@api.post("/api/prioridades")
def guardar_prioridades(datos: dict = Body(...)):
    return crm.guardar_prioridades(ACTOR, datos)


@api.post("/api/hechos")
def recordar(datos: dict = Body(...)):
    return crm.recordar(ACTOR, datos)


@api.post("/api/hechos/{hecho_id}/olvidar")
def olvidar(hecho_id: str, datos: dict = Body(default={})):
    return crm.olvidar(ACTOR, hecho_id, datos.get("motivo", ""))


@api.post("/api/hechos/{hecho_id}/verificar")
def verificar(hecho_id: str):
    return crm.verificar(ACTOR, hecho_id)


@api.get("/api/okf.zip")
def okf_zip():
    """La memoria como bundle Open Knowledge Format (markdown + frontmatter)."""
    return Response(okf.como_zip(crm), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="memoria-okf.zip"'})


@api.get("/api/buscar")
def buscar(q: str = ""):
    return crm.buscar(q)


@api.get("/api/conexion")
def conexion(request: Request):
    """Datos para conectar Claude al MCP (solo con sesión abierta)."""
    base = str(request.base_url).rstrip("/")
    if request.headers.get("x-forwarded-proto") == "https":
        base = base.replace("http://", "https://")
    return {"url": f"{base}/mcp", "token": TOKEN_MCP,
            "url_con_token": f"{base}/mcp/{TOKEN_MCP}" if TOKEN_MCP else f"{base}/mcp"}


@api.post("/interno/aviso")
def aviso(request: Request, momento: str | None = None, probar: bool = False):
    """Lo llama el programador (Cloud Scheduler) unas veces al día. Decide si hay algo
    que decir y lo manda por Telegram. Con `probar` devuelve el texto sin enviarlo."""
    token = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if TOKEN_MCP and not hmac.compare_digest(token.encode(), TOKEN_MCP.encode()):
        raise HTTPException(401, "Token inválido")
    if momento not in (None, "manana", "mediodia", "tarde"):
        raise HTTPException(400, "momento: manana, mediodia o tarde")
    crm.a.refrescar()
    texto = avisos.componer(crm, momento)
    if texto is None:
        return {"enviado": False, "motivo": "Ya hubo movimiento hoy: mejor no escribir"}
    if probar or not avisos.configurado():
        return {"enviado": False, "texto": texto,
                "motivo": "prueba" if probar else "Faltan TELEGRAM_TOKEN y TELEGRAM_CHAT"}
    avisos.enviar(texto)
    crm._evento("agente", "envió", "aviso", momento or "auto", f"Recordatorio por Telegram: {texto[:90]}")
    return {"enviado": True, "texto": texto}


@api.get("/")
def inicio():
    return FileResponse(RAIZ / "static" / "index.html", headers={"Cache-Control": "no-cache"})


api.mount("/static", StaticFiles(directory=RAIZ / "static"), name="static")


# ------------------------------------------------------------ puerta del MCP
_RUTA_MCP = re.compile(r"^/mcp(?:/([A-Za-z0-9_\-]{16,}))?/?$")


class Puerta:
    """Despacha /mcp al servidor MCP (con token) y todo lo demás a la API.

    El token va en `Authorization: Bearer …` (Claude Code) o en la ruta
    `/mcp/<token>` (conector personalizado de claude.ai, que no manda cabeceras).
    """

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            m = _RUTA_MCP.match(scope["path"])
            if m:
                token = m.group(1) or ""
                if not token:
                    cab = dict(scope["headers"]).get(b"authorization", b"").decode()
                    token = cab[7:] if cab.lower().startswith("bearer ") else ""
                if TOKEN_MCP and not hmac.compare_digest(token.encode(), TOKEN_MCP.encode()):
                    await send({"type": "http.response.start", "status": 401,
                                "headers": [(b"content-type", b"application/json")]})
                    await send({"type": "http.response.body",
                                "body": b'{"error":"token invalido"}'})
                    return
                scope = dict(scope, path="/mcp", raw_path=b"/mcp")
                return await _mcp_asgi(scope, receive, send)
        return await api(scope, receive, send)


app = Puerta()
