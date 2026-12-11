"""Servidor MCP del CRM: las manos del agente.

El CRM no llama a ningún modelo. Quien piensa es Claude (Claude Code o
claude.ai, con la cuenta de la usuaria) y entra por aquí. Cada escritura queda
firmada como `agente` y aparece en vivo en la pestaña Actividad.
"""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from . import okf
from . import avisos
from .servicio import CRM, ETAPAS, TIPOS_HECHO, TIPOS_INTERACCION, ErrorCRM

INSTRUCCIONES = f"""CRM comercial de Amara Labs. Eres el agente comercial de Noelia.

Antes de responder sobre una empresa llama a ver_empresa: ahí está su historia,
sus contactos, lo pendiente y lo que la memoria sabe de ella. Para empezar el día,
que_toca_hoy. Para reglas de precios y de propuestas, buscar_memoria con
sujeto="amara" y tipo="regla" o "precio".

Escribe en el CRM todo lo que pase (reuniones, mensajes, cambios de etapa,
pendientes) y guarda en la memoria lo que convenga recordar la próxima vez, un
hecho por idea y con su fuente. No inventes correos, montos ni fechas.
Nunca envíes nada a un cliente por tu cuenta: prepara el borrador y deja la tarea.

Ciclo autónomo (cuando corres programado, sin nadie escribiéndote): empieza con
contexto_agente, deja trabajo hecho con las demás herramientas y termina con
cerrar_ciclo. El objetivo del ciclo es que las metas del periodo se cumplan.

Metas: listar_metas dice qué persigue la empresa ahora, cuánto lleva y cuántos días
quedan. Todo lo que propongas hacer se ordena por la meta principal. Si la persona
fija una meta nueva, créala con guardar_meta y elige una medida que el CRM pueda
contar solo; usa "manual" solo cuando no haya dato que la mida.

Experimentos: las mejoras a la forma de trabajar se prueban, no se asumen. Cada uno
tiene hipótesis, medida y plazo; anota avances con datos del propio CRM y, al cerrar,
el número medido.

Publicaciones (LinkedIn y otros canales): tú redactas con guardar_publicacion y
dices de dónde sale cada dato o idea en `fuentes`; sin fuentes no se puede pedir
aprobación. Aprobar y publicar es de la persona, en la pantalla. Si pidió cambios,
la nota está en listar_publicaciones(estado="cambios"). No pongas en un texto
público nombres de clientes, precios ni nada dicho en una reunión sin que conste
permiso: usa el dato agregado o el aprendizaje, no el caso.

Etapas: {', '.join(ETAPAS)}.
Tipos de interacción: {', '.join(TIPOS_INTERACCION)}.
Tipos de hecho: {', '.join(TIPOS_HECHO)}.
Los ids de empresa son slugs (ej. "andes-coat"); usa buscar si no lo sabes."""

ACTOR = "agente"


def crear_mcp(crm: CRM) -> MCPServer:
    mcp = MCPServer("amara-crm", instructions=INSTRUCCIONES)

    def _seguro(f, *a, **k):
        crm.a.refrescar()
        try:
            return f(*a, **k)
        except ErrorCRM as e:
            return {"error": str(e)}

    # ------------------------------------------------------------- lectura
    @mcp.tool()
    def que_toca_hoy() -> dict:
        """Resumen del día: próximos pasos vencidos, empresas sin contacto hace 14 días,
        tareas de la semana del plan de 90 días y tareas con fecha cercana."""
        return _seguro(crm.que_toca)

    @mcp.tool()
    def resumen_pipeline() -> dict:
        """Empresas por etapa con su próximo paso, y el avance contra las metas del plan."""
        return _seguro(crm.resumen_pipeline)

    @mcp.tool()
    def buscar(consulta: str) -> list | dict:
        """Busca en empresas, contactos, reuniones, propuestas y prospectos."""
        return _seguro(crm.buscar, consulta)

    @mcp.tool()
    def ver_empresa(empresa_id: str) -> dict:
        """Ficha completa de una empresa: datos, contactos, historial, tareas, propuestas
        y lo que la memoria sabe de ella."""
        return _seguro(crm.ficha_empresa, empresa_id)

    @mcp.tool()
    def ver_plan(semana: int | None = None) -> dict:
        """Plan comercial de 90 días. Sin `semana` devuelve la actual, las metas con su
        avance y la lista de precios; con `semana` (1-13), esa semana y sus acciones."""
        def _f():
            plan = crm.plan()
            s = next((x for x in plan.get("semanas", []) if x["n"] == semana), None) \
                if semana else crm.semana_actual()
            acciones = [t for t in crm.a.listar("tareas")
                        if s and t.get("semana_plan") == s["n"]]
            return {"semana": s, "acciones": acciones, "metricas": crm.metricas_plan(),
                    "precios": plan.get("precios"), "reglas": plan.get("reglas"),
                    "cadencia": plan.get("cadencia"), "intocables": plan.get("intocables")}
        return _seguro(_f)

    @mcp.tool()
    def listar_tareas(solo_abiertas: bool = True, empresa_id: str | None = None) -> list | dict:
        """Tareas, con filtro opcional por empresa."""
        def _f():
            ts = crm.a.listar("tareas")
            if solo_abiertas:
                ts = [t for t in ts if not t.get("hecha")]
            if empresa_id:
                ts = [t for t in ts if t.get("empresa_id") == empresa_id]
            return sorted(ts, key=lambda t: t.get("fecha") or "9999")
        return _seguro(_f)

    @mcp.tool()
    def buscar_memoria(consulta: str = "", sujeto: str | None = None,
                       tipo: str | None = None) -> list | dict:
        """Hechos vigentes de la memoria. `sujeto`: id de empresa, "amara" (reglas y
        decisiones propias) o "mercado". `tipo`: dolor, objecion, precio, regla, etc."""
        return _seguro(crm.buscar_memoria, consulta, sujeto, tipo)

    @mcp.tool()
    def memoria_okf(ruta: str = "index") -> str:
        """La memoria como grafo navegable (Open Knowledge Format): cada empresa, persona,
        reunión o cuaderno de reglas es un documento markdown enlazado con los demás.
        Empieza en "index" y sigue los enlaces, p. ej. "empresas/index" o "amara/precios"."""
        crm.a.refrescar()
        return okf.leer(crm, ruta)

    # ----------------------------------------------------------- escritura
    @mcp.tool()
    def guardar_empresa(
        nombre: str | None = None, id: str | None = None, tipo: str | None = None,
        segmento: str | None = None, pais: str | None = None, sector: str | None = None,
        descripcion: str | None = None, etapa: str | None = None,
        productos_interes: list[str] | None = None, monto_estimado: float | None = None,
        moneda: str | None = None, modalidad: str | None = None,
        proximo_paso: str | None = None, fecha_proximo_paso: str | None = None,
        web: str | None = None, notas: str | None = None,
    ) -> dict:
        """Crea una empresa (con `nombre`) o actualiza los campos indicados de una
        existente (con `id`). Fechas en formato AAAA-MM-DD."""
        datos = {k: v for k, v in locals().items() if k not in ("crm", "mcp", "_seguro")}
        return _seguro(crm.guardar_empresa, ACTOR, datos)

    @mcp.tool()
    def mover_etapa(empresa_id: str, etapa: str, motivo: str = "") -> dict:
        """Cambia la etapa de una empresa en el pipeline y deja el motivo en su historial."""
        return _seguro(crm.mover_etapa, ACTOR, empresa_id, etapa, motivo)

    @mcp.tool()
    def guardar_contacto(
        nombre: str | None = None, empresa_id: str | None = None, id: str | None = None,
        cargo: str | None = None, email: str | None = None, telefono: str | None = None,
        linkedin: str | None = None, es_decisor: bool | None = None, notas: str | None = None,
    ) -> dict:
        """Crea un contacto (nombre + empresa_id) o actualiza uno existente (id)."""
        datos = {k: v for k, v in locals().items() if k not in ("crm", "mcp", "_seguro")}
        return _seguro(crm.guardar_contacto, ACTOR, datos)

    @mcp.tool()
    def registrar_interaccion(
        tipo: str, titulo: str, resumen: str, empresa_ids: list[str],
        fecha: str | None = None, participantes: list[str] | None = None,
        acuerdos: list[str] | None = None, pendientes: list[dict] | None = None,
        fuente: str | None = None,
    ) -> dict:
        """Registra una reunión, llamada, correo, mensaje o nota. `pendientes` es una lista
        de {texto, responsable ("amara" o "contraparte"), fecha}: cada uno se vuelve tarea.
        Para reuniones internas usa empresa_ids=["amara"]."""
        datos = {k: v for k, v in locals().items() if k not in ("crm", "mcp", "_seguro")}
        return _seguro(crm.registrar_interaccion, ACTOR, datos)

    @mcp.tool()
    def guardar_tarea(
        texto: str | None = None, id: str | None = None, empresa_id: str | None = None,
        fecha: str | None = None, responsable: str | None = None,
        hecha: bool | None = None, semana_plan: int | None = None, area: str | None = None,
    ) -> dict:
        """Crea una tarea (texto) o actualiza una (id); `hecha=true` la completa.
        `semana_plan` (1-13) la cuelga de esa semana del plan de 90 días.
        `area` la clasifica fuera de lo comercial (ej. "fondos", "producto") y permite
        que una meta cuente las tareas hechas de esa área."""
        datos = {k: v for k, v in locals().items() if k not in ("crm", "mcp", "_seguro")}
        return _seguro(crm.guardar_tarea, ACTOR, datos)

    @mcp.tool()
    def guardar_propuesta(
        empresa_id: str | None = None, id: str | None = None, titulo: str | None = None,
        fecha: str | None = None, monto: float | None = None, moneda: str | None = None,
        modalidad: str | None = None, estado: str | None = None,
        resumen: str | None = None, archivo: str | None = None,
    ) -> dict:
        """Registra una propuesta (empresa_id + titulo) o actualiza una (id).
        Estados: borrador, enviada, aceptada, rechazada, sin-respuesta."""
        datos = {k: v for k, v in locals().items() if k not in ("crm", "mcp", "_seguro")}
        return _seguro(crm.guardar_propuesta, ACTOR, datos)

    @mcp.tool()
    def contexto_agente() -> dict:
        """Empieza aquí cada ciclo autónomo. Devuelve en una llamada: las metas con su ritmo
        (cuánto falta, cuánto por semana, si va atrasada), la lista de hoy, qué se movió hoy,
        los mensajes ya enviados, si puedes escribir ahora y las notas de tus ciclos anteriores."""
        return _seguro(avisos.contexto_agente, crm)

    @mcp.tool()
    def cerrar_ciclo(nota: str, aviso: str | None = None) -> dict:
        """Termina aquí cada ciclo autónomo. `nota`: qué viste y qué decidiste (la leerás en
        el siguiente ciclo; callar también se anota). `aviso`: mensaje para la persona por
        Telegram, opcional. Hay topes en el servidor (por día, por separación y por horario):
        si no se pudo enviar, la respuesta dice por qué."""
        return _seguro(avisos.cerrar_ciclo, crm, ACTOR, nota, aviso)

    @mcp.tool()
    def listar_metas() -> list | dict:
        """Las metas de la empresa con su avance de hoy, los días que quedan y cuál es la
        principal. Úsalas para decidir qué importa antes de proponer qué hacer."""
        return _seguro(crm.listar_metas)

    @mcp.tool()
    def guardar_meta(
        nombre: str | None = None, id: str | None = None, objetivo: float | None = None,
        fecha: str | None = None, desde: str | None = None, principal: bool | None = None,
        plantilla: str | None = None, area: str | None = None, medida: dict | None = None,
        sumar: float | None = None, archivada: bool | None = None,
    ) -> dict:
        """Crea una meta (nombre) o cambia una (id). `objetivo` es el número a alcanzar y
        `fecha` el límite. Qué cuenta: `plantilla` (reuniones, contactadas, propuestas,
        ventas, ingreso, publicadas, tareas, manual) o una `medida` propia:
        {"modo":"cuenta","de":"interacciones","donde":{"tipo":["reunion"]},"sin":{...},"suma":campo}.
        Con plantilla "tareas", `area` cuenta solo las tareas hechas de esa área.
        `sumar` agrega a una meta manual. Solo una meta es `principal`."""
        datos = {k: v for k, v in locals().items() if k not in ("crm", "mcp", "_seguro")}
        return _seguro(crm.guardar_meta, ACTOR, datos)

    @mcp.tool()
    def listar_experimentos(estado: str | None = None) -> list | dict:
        """Mejoras a probar en la empresa, con hipótesis, medida, avances y resultado.
        Estados: por-probar, en-curso, funciono, no-funciono, descartado."""
        return _seguro(crm.listar_experimentos, estado)

    @mcp.tool()
    def guardar_experimento(
        titulo: str | None = None, id: str | None = None, hipotesis: str | None = None,
        que_hacer: str | None = None, medida: str | None = None,
        duracion_dias: int | None = None, origen: str | None = None,
        estado: str | None = None, avance: str | None = None, resultado: str | None = None,
    ) -> dict:
        """Propone un experimento (titulo + hipotesis) o actualiza uno (id).
        `hipotesis`: "si hacemos X, pasa Y". `medida`: el número que lo decide.
        `avance` agrega una nota fechada. `estado="en-curso"` lo empieza;
        "funciono" o "no-funciono" lo cierra y exige `resultado`."""
        datos = {k: v for k, v in locals().items() if k not in ("crm", "mcp", "_seguro")}
        return _seguro(crm.guardar_experimento, ACTOR, datos)

    @mcp.tool()
    def listar_publicaciones(estado: str | None = None) -> list | dict:
        """Publicaciones con su texto, fuentes, estado y la nota de revisión.
        Estados: borrador, por-aprobar, cambios, aprobada, publicada, descartada."""
        return _seguro(crm.listar_publicaciones, estado)

    @mcp.tool()
    def guardar_publicacion(
        texto: str | None = None, id: str | None = None, titulo: str | None = None,
        canal: str | None = None, fuentes: list[dict] | None = None,
        fecha_programada: str | None = None, semana_plan: int | None = None,
        pedir_aprobacion: bool = False,
    ) -> dict:
        """Redacta una publicación (texto) o edita una (id). No la publica.
        `fuentes`: lista de {"de": de dónde sale (reunión y fecha, hecho de la memoria,
        dato propio, enlace), "aporta": qué parte del texto sostiene}.
        `pedir_aprobacion=true` la deja en la cola de revisión; exige fuentes."""
        datos = {"texto": texto, "id": id, "titulo": titulo, "canal": canal, "fuentes": fuentes,
                 "fecha_programada": fecha_programada, "semana_plan": semana_plan,
                 "estado": "por-aprobar" if pedir_aprobacion else None}
        return _seguro(crm.guardar_publicacion, ACTOR, datos)

    @mcp.tool()
    def recordar(
        texto: str, tipo: str = "aprendizaje", sujeto: str = "amara",
        fuente: str | None = None, confianza: str = "media", reemplaza: str | None = None,
    ) -> dict:
        """Guarda un hecho en la memoria: una sola idea, entendible sin contexto.
        `sujeto`: id de empresa, "amara" o "mercado". Si corrige a un hecho anterior,
        pasa su id en `reemplaza` y aquel deja de estar vigente."""
        datos = {k: v for k, v in locals().items() if k not in ("crm", "mcp", "_seguro")}
        return _seguro(crm.recordar, ACTOR, datos)

    @mcp.tool()
    def olvidar(hecho_id: str, motivo: str = "") -> dict:
        """Marca un hecho como no vigente (no se borra: queda el rastro)."""
        return _seguro(crm.olvidar, ACTOR, hecho_id, motivo)

    return mcp


def app_mcp(mcp: MCPServer):
    """App ASGI del MCP por HTTP, sin estado (sirve en Cloud Run con cero instancias)."""
    return mcp.streamable_http_app(
        streamable_http_path="/mcp", stateless_http=True, json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
