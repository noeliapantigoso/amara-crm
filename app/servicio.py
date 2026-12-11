"""Reglas del CRM. La pantalla (API) y el agente (MCP) pasan por aquí.

Toda escritura deja un evento con su autor (`noelia` desde la pantalla,
`agente` desde MCP): es lo que la pestaña Actividad muestra en vivo.
"""
from __future__ import annotations

import re
import unicodedata
import uuid
from datetime import date, datetime, timedelta, timezone

from .almacen import Almacen

LIMA = timezone(timedelta(hours=-5))

ETAPAS = ["identificado", "contactado", "demo", "decisor", "propuesta",
          "negociacion", "ganado", "perdido", "pausado"]
ETAPAS_ABIERTAS = ETAPAS[:6]
SEGMENTOS = ["startup-biotech", "peruana-chica", "peruana-mediana", "consultor",
             "fabricante-extranjero", "multinacional", "fondo", "distribuidor", "otro"]
TIPOS_HECHO = ["dolor", "objecion", "preferencia", "precio", "decision", "competidor",
               "aprendizaje", "regla", "riesgo", "oportunidad"]
TIPOS_INTERACCION = ["reunion", "llamada", "whatsapp", "correo", "linkedin",
                     "propuesta", "interna", "nota"]


CANALES = ["linkedin", "blog", "boletin", "otro"]
ESTADOS_PUBLICACION = ["borrador", "por-aprobar", "cambios", "aprobada", "publicada", "descartada"]
ESTADOS_EXPERIMENTO = ["por-probar", "en-curso", "funciono", "no-funciono", "descartado"]
CRITERIOS = {  # en el orden por defecto de la lista de Hoy
    "empresas-vencidas": "Próximos pasos vencidos de empresas",
    "tareas-vencidas": "Tareas vencidas o para hoy",
    "publicaciones": "Publicaciones que esperan tu aprobación",
    "experimentos": "Experimentos por cerrar",
    "plan": "Acciones de la semana del plan",
    "sin-contacto": "Empresas sin contacto hace 14 días o más",
}
DESEMPATES = {"etapa": "La más cerca de la venta", "atraso": "La que lleva más días esperando"}
# Metas: cada una dice qué cuenta. Estas son las medidas listas para elegir en la
# pantalla; el agente puede además escribir la suya con la misma forma:
#   {"modo": "cuenta", "de": colección, "donde": {campo: valor o lista}, "sin": {campo: lista},
#    "suma": campo}   o   {"modo": "manual"}
PLANTILLAS_META = {
    "reuniones": ("Reuniones y llamadas", {"modo": "cuenta", "de": "interacciones", "donde": {"tipo": ["reunion", "llamada"]}}),
    "contactadas": ("Empresas contactadas", {"modo": "cuenta", "de": "empresas", "sin": {"etapa": ["identificado", "pausado"]}}),
    "propuestas": ("Propuestas enviadas", {"modo": "cuenta", "de": "propuestas", "sin": {"estado": ["borrador"]}}),
    "ventas": ("Ventas cerradas", {"modo": "cuenta", "de": "propuestas", "donde": {"estado": "aceptada"}}),
    "ingreso": ("Dinero cerrado", {"modo": "cuenta", "de": "propuestas", "donde": {"estado": "aceptada"}, "suma": "monto"}),
    "publicadas": ("Publicaciones publicadas", {"modo": "cuenta", "de": "publicaciones", "donde": {"estado": "publicada"}}),
    "tareas": ("Tareas hechas de un área", {"modo": "cuenta", "de": "tareas", "donde": {"hecha": True}}),
    "manual": ("Lo anoto a mano", {"modo": "manual"}),
}
FECHA_DE = {"interacciones": ["fecha"], "propuestas": ["fecha"], "tareas": ["hecha_el"],
            "empresas": ["etapa_desde", "creado"], "publicaciones": ["publicada_el", "actualizado"],
            "experimentos": ["cerrado"], "contactos": ["creado"], "hechos": ["fecha"]}
SOLO_PERSONA = ("aprobada", "publicada")  # el agente propone; aprobar y publicar es de una persona


class ErrorCRM(ValueError):
    pass


def ahora() -> str:
    return datetime.now(LIMA).isoformat(timespec="seconds")


def hoy() -> str:
    return datetime.now(LIMA).date().isoformat()


def slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:60] or "sin-nombre"


def _plano(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return t.lower()


def _nuevo_id(prefijo: str) -> str:
    return f"{prefijo}-{datetime.now(LIMA):%y%m%d%H%M%S}-{uuid.uuid4().hex[:5]}"


class CRM:
    def __init__(self, almacen: Almacen) -> None:
        self.a = almacen

    # ------------------------------------------------------------------ base
    def _evento(self, actor: str, accion: str, entidad: str, id_: str, resumen: str,
                empresa_id: str | None = None) -> None:
        eid = _nuevo_id("ev")
        self.a.guardar("eventos", eid, {
            "ts": datetime.now(LIMA).isoformat(timespec="microseconds"), "actor": actor, "accion": accion, "entidad": entidad,
            "entidad_id": id_, "empresa_id": empresa_id, "resumen": resumen,
        })

    def _empresa(self, id_: str) -> dict:
        e = self.a.obtener("empresas", id_)
        if not e:
            raise ErrorCRM(f"No existe la empresa '{id_}'. Usa buscar() para hallar su id.")
        return e

    def _nombre(self, empresa_id: str | None) -> str:
        if not empresa_id:
            return ""
        e = self.a.obtener("empresas", empresa_id)
        return e["nombre"] if e else empresa_id

    # -------------------------------------------------------------- empresas
    def guardar_empresa(self, actor: str, datos: dict) -> dict:
        """Crea la empresa o actualiza los campos que vienen."""
        datos = {k: v for k, v in datos.items() if v is not None}
        id_ = datos.pop("id", None) or slug(datos.get("nombre", ""))
        if "etapa" in datos and datos["etapa"] not in ETAPAS:
            raise ErrorCRM(f"Etapa inválida. Opciones: {', '.join(ETAPAS)}")
        previa = self.a.obtener("empresas", id_)
        if previa is None:
            if not datos.get("nombre"):
                raise ErrorCRM("Para crear una empresa hace falta el nombre.")
            doc = {"tipo": "prospecto", "segmento": "otro", "etapa": "identificado",
                   "productos_interes": [], "creado": ahora(), **datos}
            accion, resumen = "creó", f"Nueva empresa: {datos['nombre']}"
        else:
            doc = {**previa, **datos}
            cambios = [k for k, v in datos.items() if previa.get(k) != v]
            if not cambios:
                return previa
            accion = "actualizó"
            if "etapa" in cambios:
                resumen = f"{previa['nombre']}: {previa.get('etapa')} → {datos['etapa']}"
                doc["etapa_desde"] = hoy()
            elif "proximo_paso" in cambios:
                resumen = f"{previa['nombre']}: próximo paso → {datos['proximo_paso']}"
            else:
                resumen = f"{previa['nombre']}: cambió {', '.join(cambios)}"
        doc["actualizado"] = ahora()
        doc = self.a.guardar("empresas", id_, doc)
        self._evento(actor, accion, "empresa", id_, resumen, id_)
        return doc

    def mover_etapa(self, actor: str, empresa_id: str, etapa: str, motivo: str = "") -> dict:
        self._empresa(empresa_id)
        doc = self.guardar_empresa(actor, {"id": empresa_id, "etapa": etapa})
        if motivo:
            self.registrar_interaccion(actor, {
                "tipo": "nota", "empresa_ids": [empresa_id],
                "titulo": f"Pasa a {etapa}", "resumen": motivo})
        return doc

    def ficha_empresa(self, empresa_id: str) -> dict:
        """Todo lo que se sabe de una empresa: el contexto que usa el agente."""
        e = self._empresa(empresa_id)
        de = lambda col, campo="empresa_id": [  # noqa: E731
            d for d in self.a.listar(col) if d.get(campo) == empresa_id]
        inter = [i for i in self.a.listar("interacciones")
                 if empresa_id in (i.get("empresa_ids") or [])]
        inter.sort(key=lambda i: i.get("fecha") or "", reverse=True)
        hechos = [h for h in self.a.listar("hechos")
                  if h.get("sujeto") == empresa_id and h.get("vigente", True)]
        return {
            "empresa": e, "contactos": de("contactos"), "interacciones": inter,
            "tareas": sorted(de("tareas"), key=lambda t: (t.get("hecha", False), t.get("fecha") or "9")),
            "propuestas": de("propuestas"), "hechos": hechos,
        }

    # ------------------------------------------------------------- contactos
    def guardar_contacto(self, actor: str, datos: dict) -> dict:
        datos = {k: v for k, v in datos.items() if v is not None}
        id_ = datos.pop("id", None)
        if id_:
            previa = self.a.obtener("contactos", id_)
            if not previa:
                raise ErrorCRM(f"No existe el contacto '{id_}'.")
            doc = {**previa, **datos}
            accion = "actualizó"
        else:
            if not datos.get("nombre"):
                raise ErrorCRM("El contacto necesita nombre.")
            if datos.get("empresa_id"):
                self._empresa(datos["empresa_id"])
            id_ = _nuevo_id("ct")
            doc = {"creado": ahora(), **datos}
            accion = "creó"
        doc = self.a.guardar("contactos", id_, doc)
        self._evento(actor, accion, "contacto", id_,
                     f"Contacto {doc['nombre']} ({self._nombre(doc.get('empresa_id'))})",
                     doc.get("empresa_id"))
        return doc

    # ---------------------------------------------------------- interacciones
    def registrar_interaccion(self, actor: str, datos: dict) -> dict:
        """Reunión, llamada, correo, mensaje o nota. Sus pendientes se vuelven tareas."""
        tipo = datos.get("tipo") or "nota"
        if tipo not in TIPOS_INTERACCION:
            raise ErrorCRM(f"Tipo inválido. Opciones: {', '.join(TIPOS_INTERACCION)}")
        empresas = datos.get("empresa_ids") or []
        for e in empresas:
            if e != "amara":
                self._empresa(e)
        id_ = _nuevo_id("in")
        pendientes = datos.get("pendientes") or []
        doc = {
            "fecha": datos.get("fecha") or hoy(), "tipo": tipo, "empresa_ids": empresas,
            "participantes": datos.get("participantes") or [],
            "titulo": datos.get("titulo") or tipo.capitalize(),
            "resumen": datos.get("resumen") or "", "acuerdos": datos.get("acuerdos") or [],
            "pendientes": pendientes, "fuente": datos.get("fuente"), "creado": ahora(),
        }
        doc = self.a.guardar("interacciones", id_, doc)
        for e in empresas:
            emp = self.a.obtener("empresas", e)
            if emp and (emp.get("ultima_interaccion") or "") < doc["fecha"]:
                self.a.guardar("empresas", e, {**emp, "ultima_interaccion": doc["fecha"]})
        principal = next((e for e in empresas if e != "amara"), None)
        self._evento(actor, "registró", "interaccion", id_,
                     f"{tipo.capitalize()}: {doc['titulo']}"
                     + (f" ({self._nombre(principal)})" if principal else ""), principal)
        for p in pendientes:
            texto = p.get("texto") if isinstance(p, dict) else str(p)
            if not texto:
                continue
            self.guardar_tarea(actor, {
                "texto": texto, "empresa_id": principal,
                "responsable": (p.get("responsable") if isinstance(p, dict) else None) or "amara",
                "fecha": p.get("fecha") if isinstance(p, dict) else None,
                "origen": id_})
        return doc

    # ---------------------------------------------------------------- tareas
    def guardar_tarea(self, actor: str, datos: dict) -> dict:
        datos = {k: v for k, v in datos.items() if v is not None}
        if "area" in datos:
            datos["area"] = slug(str(datos["area"]))
        id_ = datos.pop("id", None)
        if id_:
            previa = self.a.obtener("tareas", id_)
            if not previa:
                raise ErrorCRM(f"No existe la tarea '{id_}'.")
            doc = {**previa, **datos}
            if datos.get("hecha") and not previa.get("hecha"):
                doc["hecha_el"] = hoy()
                accion = "completó"
            elif "hecha" in datos and not datos["hecha"] and previa.get("hecha"):
                doc.pop("hecha_el", None)
                accion = "reabrió"
            else:
                accion = "actualizó"
        else:
            if not datos.get("texto"):
                raise ErrorCRM("La tarea necesita texto.")
            id_ = _nuevo_id("ta")
            doc = {"hecha": False, "responsable": "amara", "creado": ahora(), **datos}
            accion = "creó"
        doc = self.a.guardar("tareas", id_, doc)
        self._evento(actor, accion, "tarea", id_, f"Tarea: {doc['texto'][:110]}",
                     doc.get("empresa_id"))
        return doc

    # ------------------------------------------------------------ propuestas
    def guardar_propuesta(self, actor: str, datos: dict) -> dict:
        datos = {k: v for k, v in datos.items() if v is not None}
        id_ = datos.pop("id", None)
        if id_:
            previa = self.a.obtener("propuestas", id_)
            if not previa:
                raise ErrorCRM(f"No existe la propuesta '{id_}'.")
            doc, accion = {**previa, **datos}, "actualizó"
        else:
            self._empresa(datos.get("empresa_id") or "")
            id_ = _nuevo_id("pr")
            doc = {"estado": "borrador", "fecha": hoy(), "creado": ahora(), **datos}
            accion = "registró"
        doc = self.a.guardar("propuestas", id_, doc)
        self._evento(actor, accion, "propuesta", id_,
                     f"Propuesta {doc.get('estado')}: {doc.get('titulo') or ''} "
                     f"({self._nombre(doc.get('empresa_id'))})", doc.get("empresa_id"))
        return doc

    # ---------------------------------------------------------- publicaciones
    @staticmethod
    def _fuentes(valor) -> list[dict]:
        """Cada fuente dice de dónde sale (`de`) y qué aporta al texto (`aporta`)."""
        salida = []
        for f in valor or []:
            f = {"de": f} if isinstance(f, str) else dict(f)
            de = str(f.get("de") or "").strip()
            if de:
                salida.append({"de": de, "aporta": str(f.get("aporta") or "").strip()})
        return salida

    def guardar_publicacion(self, actor: str, datos: dict) -> dict:
        """Crea o edita el borrador de una publicación, con sus fuentes.

        El agente solo propone: no puede dejarla aprobada ni publicada, y si
        cambia el texto de una ya aprobada, vuelve a revisión.
        """
        datos = {k: v for k, v in datos.items() if v is not None}
        id_ = datos.pop("id", None)
        if "fuentes" in datos:
            datos["fuentes"] = self._fuentes(datos["fuentes"])
        estado = datos.get("estado")
        if estado and estado not in ESTADOS_PUBLICACION:
            raise ErrorCRM(f"Estado inválido. Opciones: {', '.join(ESTADOS_PUBLICACION)}")
        if estado in SOLO_PERSONA:
            raise ErrorCRM("Aprobar y marcar como publicada se hace desde la pantalla, "
                           "con decidir_publicacion.")
        if datos.get("canal") and datos["canal"] not in CANALES:
            raise ErrorCRM(f"Canal inválido. Opciones: {', '.join(CANALES)}")
        if id_:
            previa = self.a.obtener("publicaciones", id_)
            if not previa:
                raise ErrorCRM(f"No existe la publicación '{id_}'.")
            doc, accion = {**previa, **datos, "editado": ahora()}, "editó"
            cambio_texto = "texto" in datos and datos["texto"] != previa.get("texto")
            if cambio_texto and previa.get("estado") in SOLO_PERSONA and "estado" not in datos:
                if previa["estado"] == "publicada":
                    raise ErrorCRM("Ya está publicada: su texto no se cambia.")
                doc["estado"] = "por-aprobar"
                doc.pop("aprobado", None)
        else:
            if not str(datos.get("texto") or "").strip():
                raise ErrorCRM("La publicación necesita texto.")
            id_ = _nuevo_id("pu")
            doc = {"canal": "linkedin", "estado": "borrador", "fuentes": [],
                   "creado": ahora(), "creado_por": actor, **datos}
            accion = "redactó"
        if doc["estado"] == "por-aprobar" and not doc.get("fuentes"):
            raise ErrorCRM("Para pedir aprobación hay que decir de dónde sale la información: "
                           "al menos una fuente.")
        doc = self.a.guardar("publicaciones", id_, doc)
        self._evento(actor, accion, "publicacion", id_,
                     f"Publicación ({doc['canal']}, {doc['estado']}): "
                     f"{doc.get('titulo') or doc['texto'][:70]}")
        return doc

    def decidir_publicacion(self, actor: str, id_: str, decision: str,
                            nota: str = "", url: str = "") -> dict:
        """La revisión de una persona: aprobar, pedir cambios, descartar o marcar publicada."""
        if actor == "agente":
            raise ErrorCRM("Solo una persona decide sobre una publicación.")
        p = self.a.obtener("publicaciones", id_)
        if not p:
            raise ErrorCRM(f"No existe la publicación '{id_}'.")
        if decision == "aprobar":
            doc = {**p, "estado": "aprobada", "aprobado": {"por": actor, "el": ahora()}}
            verbo = "aprobó"
        elif decision == "cambios":
            if not nota.strip():
                raise ErrorCRM("Escribe qué hay que cambiar.")
            doc, verbo = {**p, "estado": "cambios"}, "pidió cambios en"
            doc.pop("aprobado", None)
        elif decision == "descartar":
            doc, verbo = {**p, "estado": "descartada"}, "descartó"
        elif decision == "publicada":
            if p.get("estado") != "aprobada":
                raise ErrorCRM("Primero hay que aprobarla.")
            doc = {**p, "estado": "publicada", "publicado_el": ahora(), "url": url or p.get("url")}
            verbo = "publicó"
        else:
            raise ErrorCRM("Decisión inválida. Opciones: aprobar, cambios, descartar, publicada.")
        if nota.strip():
            doc["nota_revision"] = nota.strip()
        doc = self.a.guardar("publicaciones", id_, doc)
        self._evento(actor, verbo, "publicacion", id_,
                     f"Publicación {doc['estado']}: {p.get('titulo') or p['texto'][:70]}")
        return doc

    def listar_publicaciones(self, estado: str | None = None) -> list[dict]:
        xs = [p for p in self.a.listar("publicaciones") if not estado or p.get("estado") == estado]
        return sorted(xs, key=lambda p: p.get("editado") or p.get("creado") or "", reverse=True)

    # ----------------------------------------------------------- experimentos
    def guardar_experimento(self, actor: str, datos: dict) -> dict:
        """Una mejora a probar: hipótesis, qué se hace, cómo se mide y por cuánto tiempo.

        Empezarlo fija inicio y fin; cerrarlo (funciono / no-funciono) exige el
        resultado medido. `avance` agrega una nota fechada sin tocar lo demás.
        """
        datos = {k: v for k, v in datos.items() if v is not None}
        id_ = datos.pop("id", None)
        avance = str(datos.pop("avance", "") or "").strip()
        estado = datos.get("estado")
        if estado and estado not in ESTADOS_EXPERIMENTO:
            raise ErrorCRM(f"Estado inválido. Opciones: {', '.join(ESTADOS_EXPERIMENTO)}")
        if id_:
            previo = self.a.obtener("experimentos", id_)
            if not previo:
                raise ErrorCRM(f"No existe el experimento '{id_}'.")
            doc, accion = {**previo, **datos}, "actualizó"
        else:
            if not datos.get("titulo") or not datos.get("hipotesis"):
                raise ErrorCRM("El experimento necesita título e hipótesis.")
            id_ = _nuevo_id("ex")
            doc = {"estado": "por-probar", "duracion_dias": 14, "avances": [],
                   "creado": ahora(), "creado_por": actor, **datos}
            previo, accion = {}, "propuso"
        if doc["estado"] == "en-curso" and previo.get("estado") != "en-curso":
            if not doc.get("medida"):
                raise ErrorCRM("Antes de empezar hay que decir cómo se mide.")
            doc["inicio"] = hoy()
            doc["fin"] = (date.fromisoformat(hoy())
                          + timedelta(days=int(doc.get("duracion_dias") or 14))).isoformat()
            accion = "empezó"
        if doc["estado"] in ("funciono", "no-funciono") and previo.get("estado") != doc["estado"]:
            if not str(doc.get("resultado") or "").strip():
                raise ErrorCRM("Para cerrarlo hay que escribir el resultado medido.")
            doc["cerrado"] = hoy()
            accion = "cerró"
        if avance:
            doc["avances"] = [*(doc.get("avances") or []),
                              {"fecha": hoy(), "nota": avance, "por": actor}]
            accion = "anotó avance en" if accion == "actualizó" else accion
        doc = self.a.guardar("experimentos", id_, doc)
        self._evento(actor, accion, "experimento", id_,
                     f"Experimento ({doc['estado']}): {doc['titulo']}")
        return doc

    def listar_experimentos(self, estado: str | None = None) -> list[dict]:
        xs = [x for x in self.a.listar("experimentos") if not estado or x.get("estado") == estado]
        return sorted(xs, key=lambda x: (x.get("orden") or 0, x.get("creado") or ""))

    # --------------------------------------------------------------- memoria
    def recordar(self, actor: str, datos: dict) -> dict:
        """Guarda un hecho. Si `reemplaza` trae el id de otro, ese deja de estar vigente."""
        tipo = datos.get("tipo") or "aprendizaje"
        if tipo not in TIPOS_HECHO:
            raise ErrorCRM(f"Tipo inválido. Opciones: {', '.join(TIPOS_HECHO)}")
        sujeto = datos.get("sujeto") or "amara"
        if sujeto not in ("amara", "mercado"):
            self._empresa(sujeto)
        if not datos.get("texto"):
            raise ErrorCRM("El hecho necesita texto.")
        id_ = _nuevo_id("he")
        doc = {"sujeto": sujeto, "tipo": tipo, "texto": datos["texto"],
               "fecha": datos.get("fecha") or hoy(), "fuente": datos.get("fuente"),
               "confianza": datos.get("confianza") or "media", "vigente": True,
               "creado": ahora(), "generado_por": actor}
        if actor != "agente":  # lo que escribe la persona nace revisado
            doc["verificado"] = {"por": actor, "el": ahora()}
        viejo_id = datos.get("reemplaza")
        if viejo_id:
            viejo = self.a.obtener("hechos", viejo_id)
            if viejo:
                self.a.guardar("hechos", viejo_id, {**viejo, "vigente": False,
                                                     "reemplazado_por": id_})
                doc["reemplaza"] = viejo_id
        doc = self.a.guardar("hechos", id_, doc)
        self._evento(actor, "recordó", "hecho", id_, f"Memoria ({tipo}): {doc['texto'][:110]}",
                     sujeto if sujeto not in ("amara", "mercado") else None)
        return doc

    def verificar(self, actor: str, hecho_id: str) -> dict:
        """Una persona confirma un hecho: sube su nivel de confianza."""
        h = self.a.obtener("hechos", hecho_id)
        if not h:
            raise ErrorCRM(f"No existe el hecho '{hecho_id}'.")
        doc = self.a.guardar("hechos", hecho_id, {
            **h, "verificado": {"por": actor, "el": ahora()}, "confianza": "alta"})
        self._evento(actor, "confirmó", "hecho", hecho_id, f"Confirmado: {h['texto'][:100]}",
                     h["sujeto"] if h["sujeto"] not in ("amara", "mercado") else None)
        return doc

    def olvidar(self, actor: str, hecho_id: str, motivo: str = "") -> dict:
        h = self.a.obtener("hechos", hecho_id)
        if not h:
            raise ErrorCRM(f"No existe el hecho '{hecho_id}'.")
        doc = self.a.guardar("hechos", hecho_id, {**h, "vigente": False, "motivo_baja": motivo})
        self._evento(actor, "retiró", "hecho", hecho_id, f"Ya no vigente: {h['texto'][:100]}")
        return doc

    def buscar_memoria(self, consulta: str = "", sujeto: str | None = None,
                       tipo: str | None = None, limite: int = 40) -> list[dict]:
        palabras = [p for p in _plano(consulta).split() if len(p) > 2]
        salida = []
        for h in self.a.listar("hechos"):
            if not h.get("vigente", True):
                continue
            if sujeto and h.get("sujeto") != sujeto:
                continue
            if tipo and h.get("tipo") != tipo:
                continue
            texto = _plano(h.get("texto")) + " " + _plano(h.get("sujeto"))
            puntos = sum(1 for p in palabras if p in texto)
            if palabras and not puntos:
                continue
            salida.append((puntos, h.get("fecha") or "", h))
        salida.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return [h for _, _, h in salida[:limite]]

    # -------------------------------------------------------------- búsqueda
    def buscar(self, consulta: str, limite: int = 25) -> list[dict]:
        palabras = [p for p in _plano(consulta).split() if len(p) > 1]
        if not palabras:
            return []
        campos = {
            "empresas": ("nombre", "descripcion", "notas", "proximo_paso", "pais", "sector"),
            "contactos": ("nombre", "cargo", "email", "notas"),
            "interacciones": ("titulo", "resumen"),
            "propuestas": ("titulo", "resumen"),
            "prospectos": ("nombre", "notas"),
        }
        salida = []
        for col, cs in campos.items():
            for d in self.a.listar(col):
                texto = " ".join(_plano(d.get(c)) for c in cs)
                titulo = _plano(d.get("nombre") or d.get("titulo"))
                puntos = sum((3 if p in titulo else 1) for p in palabras if p in texto)
                if puntos:
                    salida.append((puntos, {
                        "coleccion": col, "id": d["id"],
                        "titulo": d.get("nombre") or d.get("titulo"),
                        "empresa_id": d.get("empresa_id") or (d["id"] if col == "empresas" else None)
                        or ((d.get("empresa_ids") or [None])[0]),
                        "extracto": (d.get("descripcion") or d.get("resumen") or d.get("notas") or "")[:220],
                    }))
        salida.sort(key=lambda x: x[0], reverse=True)
        return [d for _, d in salida[:limite]]

    # ------------------------------------------------------------------ plan
    def plan(self) -> dict:
        return self.a.obtener("plan", "principal") or {}

    def semana_actual(self) -> dict | None:
        h = hoy()
        semanas = self.plan().get("semanas") or []
        for s in semanas:
            if s["desde"] <= h <= s["hasta"]:
                return s
        return None

    def metricas_plan(self) -> dict:
        """Avance contra las metas del plan, calculado con los datos del CRM."""
        plan = self.plan()
        inicio = plan.get("inicio") or "0000"
        empresas = self.a.listar("empresas")
        foco = [e for e in empresas if e.get("segmento") in (plan.get("segmentos_meta") or [])]
        orden = {e: i for i, e in enumerate(ETAPAS)}
        contactadas = [e for e in foco if e.get("etapa") not in ("identificado", "pausado")]
        ids_foco = {e["id"] for e in foco}
        llamadas = [i for i in self.a.listar("interacciones")
                    if i.get("tipo") in ("reunion", "llamada") and (i.get("fecha") or "") >= inicio
                    and ids_foco & set(i.get("empresa_ids") or [])]
        props = [p for p in self.a.listar("propuestas")
                 if (p.get("fecha") or "") >= inicio and p.get("estado") != "borrador"]
        ganadas = [p for p in self.a.listar("propuestas")
                   if p.get("estado") == "aceptada" and (p.get("fecha") or "") >= inicio]
        tareas = [t for t in self.a.listar("tareas") if t.get("semana_plan")]
        valores = {
            "contactadas": len(contactadas), "llamadas": len(llamadas),
            "propuestas": len(props), "ventas": len(ganadas),
            "ingreso": sum(p.get("monto") or 0 for p in ganadas if (p.get("moneda") or "USD") == "USD"),
        }
        metas = [dict(m, valor=valores.get(m["clave"], 0)) for m in plan.get("metas") or []]
        abiertas = [e for e in empresas if e.get("etapa") in ETAPAS_ABIERTAS]
        return {
            "metas": metas,
            "acciones": {"hechas": sum(1 for t in tareas if t.get("hecha")), "total": len(tareas)},
            "pipeline": {et: sum(1 for e in abiertas if e.get("etapa") == et)
                         for et in ETAPAS_ABIERTAS},
            "con_decisor": sum(1 for e in empresas if orden.get(e.get("etapa"), 0) >= orden["decisor"]
                               and e.get("etapa") in ETAPAS_ABIERTAS),
        }

    def que_toca(self) -> dict:
        """Lo que hay que mover hoy: vencidos, tareas y la semana del plan."""
        h = hoy()
        limite = (date.fromisoformat(h) + timedelta(days=7)).isoformat()
        empresas = [e for e in self.a.listar("empresas") if e.get("etapa") in ETAPAS_ABIERTAS]
        vencidos = sorted(
            [e for e in empresas if e.get("fecha_proximo_paso") and e["fecha_proximo_paso"] <= h],
            key=lambda e: e["fecha_proximo_paso"])
        sin_paso = [e for e in empresas
                    if e.get("etapa") != "identificado" and not e.get("proximo_paso")]
        frias = []
        for e in empresas:
            if e.get("etapa") in ("identificado",):
                continue
            ult = e.get("ultima_interaccion")
            if ult and (date.fromisoformat(h) - date.fromisoformat(ult[:10])).days >= 14:
                frias.append(dict(e, dias_sin_contacto=(date.fromisoformat(h) - date.fromisoformat(ult[:10])).days))
        frias.sort(key=lambda e: -e["dias_sin_contacto"])
        tareas = [t for t in self.a.listar("tareas") if not t.get("hecha")
                  and t.get("responsable", "amara") != "contraparte"]
        semana = self.semana_actual()
        de_semana = [t for t in tareas if semana and t.get("semana_plan") == semana["n"]]
        con_fecha = sorted([t for t in tareas if t.get("fecha") and t["fecha"] <= limite
                            and not t.get("semana_plan")], key=lambda t: t["fecha"])
        mini = lambda e: {k: e.get(k) for k in (  # noqa: E731
            "id", "nombre", "etapa", "proximo_paso", "fecha_proximo_paso",
            "ultima_interaccion", "dias_sin_contacto") if e.get(k) is not None}
        nombre = lambda t: dict(t, empresa=self._nombre(t.get("empresa_id")))  # noqa: E731
        pubs = self._publicaciones_pendientes()
        por_cerrar = [x for x in self.listar_experimentos("en-curso") if (x.get("fin") or "9999") <= h]
        return {
            "hoy": h, "semana": semana,
            "prioridades": self._prioridades(h, vencidos, frias, con_fecha, de_semana, pubs, por_cerrar),
            "metas": [{k: g.get(k) for k in ("id", "nombre", "valor", "objetivo", "fecha", "dias", "principal")}
                      for g in self.listar_metas()],
            "pasos_vencidos": [mini(e) for e in vencidos],
            "sin_proximo_paso": [mini(e) for e in sin_paso],
            "sin_contacto_14_dias": [mini(e) for e in frias],
            "tareas_semana_plan": [nombre(t) for t in de_semana],
            "tareas_proximas": [nombre(t) for t in con_fecha],
            "tareas_sin_fecha": len([t for t in tareas if not t.get("fecha") and not t.get("semana_plan")]),
            "publicaciones": pubs,
            "experimentos": {
                "en_curso": [{k: x.get(k) for k in ("id", "titulo", "medida", "fin")}
                             for x in self.listar_experimentos("en-curso")],
                "por_cerrar": [x["id"] for x in por_cerrar],
            },
        }

    # ------------------------------------------------------------------ metas
    def _medir(self, meta: dict) -> float:
        m = meta.get("medida") or {}
        if m.get("modo") != "cuenta":
            return meta.get("valor") or 0
        desde, hasta = meta.get("desde") or "", meta.get("fecha") or "9999"
        es = lambda v, pedido: v in pedido if isinstance(pedido, list) else v == pedido  # noqa: E731
        total = 0
        for x in self.a.listar(m["de"]):
            if any(not es(x.get(k), v) for k, v in (m.get("donde") or {}).items()):
                continue
            if any(es(x.get(k), v) for k, v in (m.get("sin") or {}).items()):
                continue
            f = next((str(x[c])[:10] for c in FECHA_DE.get(m["de"], []) if x.get(c)), "")
            if not (desde <= f <= hasta) and (desde or f):
                continue
            total += (x.get(m["suma"]) or 0) if m.get("suma") else 1
        return total

    def listar_metas(self, archivadas: bool = False) -> list[dict]:
        """Metas con su avance calculado ahora mismo."""
        h, xs = date.fromisoformat(hoy()), []
        for g in self.a.listar("metas"):
            if g.get("archivada") and not archivadas:
                continue
            valor = self._medir(g)
            objetivo = g.get("objetivo") or 0
            x = dict(g, valor=valor, cumplida=valor >= objetivo, falta=max(0, objetivo - valor),
                     dias=(date.fromisoformat(g["fecha"]) - h).days if g.get("fecha") else None)
            if g.get("fecha") and g.get("desde"):
                total = max(1, (date.fromisoformat(g["fecha"]) - date.fromisoformat(g["desde"])).days)
                pasados = min(total, max(0, (h - date.fromisoformat(g["desde"])).days))
                x["esperado_hoy"] = round(objetivo * pasados / total, 1)  # si se avanzara parejo
                x["ritmo"] = ("cumplida" if x["cumplida"] else "vencida" if x["dias"] < 0
                              else "al día" if valor >= x["esperado_hoy"] else "atrasada")
                if x["dias"] and x["dias"] > 0:
                    x["por_semana"] = round(x["falta"] / (x["dias"] / 7), 1)  # lo que hay que hacer cada semana
            xs.append(x)
        return sorted(xs, key=lambda g: (not g.get("principal"), g.get("fecha") or "9999", g.get("creado") or ""))

    def guardar_meta(self, actor: str, datos: dict) -> dict:
        """Una meta: nombre, objetivo (número), fecha límite y qué cuenta (`medida`).

        `plantilla` elige una medida lista; `area` la acota a tareas de esa área.
        `sumar` agrega a una meta manual. Solo una meta puede ser la principal.
        """
        datos = {k: v for k, v in datos.items() if v is not None}
        id_ = datos.pop("id", None)
        previa = self.a.obtener("metas", id_) if id_ else None
        if id_ and not previa:
            raise ErrorCRM(f"No existe la meta '{id_}'.")
        if not previa and not datos.get("nombre"):
            raise ErrorCRM("La meta necesita nombre.")
        if "objetivo" in datos:
            try:
                datos["objetivo"] = float(datos["objetivo"])
            except (TypeError, ValueError):
                raise ErrorCRM("El objetivo de la meta es un número.") from None
        plantilla, area = datos.get("plantilla"), datos.pop("area", None)
        if plantilla:
            if plantilla not in PLANTILLAS_META:
                raise ErrorCRM(f"Medida desconocida. Opciones: {', '.join(PLANTILLAS_META)}")
            datos["medida"] = dict(PLANTILLAS_META[plantilla][1])
        m = datos.get("medida")
        if m is not None:
            if m.get("modo") not in ("cuenta", "manual"):
                raise ErrorCRM('La medida es {"modo": "manual"} o {"modo": "cuenta", "de": colección, ...}.')
            if m["modo"] == "cuenta" and m.get("de") not in FECHA_DE:
                raise ErrorCRM(f"Se puede contar: {', '.join(FECHA_DE)}")
            if area and m.get("de") == "tareas":
                m["donde"] = {**(m.get("donde") or {}), "area": slug(str(area))}
        sumar = datos.pop("sumar", None)
        doc = {**(previa or {"creado": ahora(), "desde": hoy(), "objetivo": 1,
                             "medida": {"modo": "manual"}, "valor": 0}), **datos}
        if sumar:
            if doc["medida"].get("modo") != "manual":
                raise ErrorCRM("Esta meta se cuenta sola con los datos del CRM; no se suma a mano.")
            doc["valor"] = (doc.get("valor") or 0) + float(sumar)
        id_ = id_ or _nuevo_id("me")
        if doc.get("principal"):
            for otra in self.a.listar("metas"):
                if otra["id"] != id_ and otra.get("principal"):
                    self.a.guardar("metas", otra["id"], dict(otra, principal=False))
        doc = self.a.guardar("metas", id_, doc)
        self._evento(actor, "actualizó" if previa else "creó", "meta", id_, f"Meta: {doc['nombre'][:110]}")
        return next((g for g in self.listar_metas(True) if g["id"] == id_), doc)

    def ajustes_prioridades(self) -> dict:
        """Cómo quiere la persona que se ordene Hoy: qué criterios, en qué orden y qué va fijo arriba."""
        g = self.a.obtener("ajustes", "prioridades") or {}
        orden = [c for c in g.get("orden") or [] if c in CRITERIOS]
        orden += [c for c in CRITERIOS if c not in orden]
        return {"orden": orden,
                "apagados": [c for c in g.get("apagados") or [] if c in CRITERIOS],
                "desempate": g.get("desempate") if g.get("desempate") in DESEMPATES else "etapa",
                "fijadas": list(g.get("fijadas") or [])}

    def guardar_prioridades(self, actor: str, datos: dict) -> dict:
        g = self.ajustes_prioridades()
        if "orden" in datos:
            if sorted(datos["orden"]) != sorted(CRITERIOS):
                raise ErrorCRM(f"El orden debe traer cada criterio una vez: {', '.join(CRITERIOS)}")
            g["orden"] = list(datos["orden"])
        if "apagados" in datos:
            g["apagados"] = [c for c in datos["apagados"] if c in CRITERIOS]
        if "desempate" in datos:
            if datos["desempate"] not in DESEMPATES:
                raise ErrorCRM(f"Desempate inválido. Opciones: {', '.join(DESEMPATES)}")
            g["desempate"] = datos["desempate"]
        if "fijadas" in datos:
            g["fijadas"] = list(dict.fromkeys(datos["fijadas"]))
        self.a.guardar("ajustes", "prioridades", g)
        self._evento(actor, "actualizó", "ajustes", "prioridades", "Cambió el orden de prioridades de Hoy")
        return g

    def _prioridades(self, h, vencidos, frias, con_fecha, de_semana, pubs, por_cerrar) -> list[dict]:
        """Una sola lista, de lo más importante a lo menos: lo que hay que hacer hoy.
        El orden de los criterios y lo fijado arriba los decide la persona (ajustes)."""
        g = self.ajustes_prioridades()
        dias = lambda f: (date.fromisoformat(h) - date.fromisoformat(f[:10])).days  # noqa: E731
        atraso = lambda f: "Para hoy" if dias(f) == 0 else (  # noqa: E731
            "Vencido ayer" if dias(f) == 1 else f"Vencido hace {dias(f)} días")
        por_etapa = g["desempate"] == "etapa"
        dentro = lambda etapa, d: (ETAPAS.index(etapa) * 10 + min(d, 9)) if por_etapa else min(d, 900)  # noqa: E731
        xs = []

        def poner(grupo, puntos, clave, **x):
            if grupo not in g["apagados"]:
                xs.append(dict(x, clave=clave, grupo=grupo, _p=puntos))

        for e in vencidos:
            poner("empresas-vencidas", dentro(e["etapa"], dias(e["fecha_proximo_paso"])), f"empresa:{e['id']}",
                  tipo="empresa", empresa_id=e["id"], titulo=e["nombre"],
                  texto=e.get("proximo_paso") or "Definir el próximo paso",
                  motivo=f"{atraso(e['fecha_proximo_paso'])} · etapa {e['etapa']}")
        for t in con_fecha + de_semana:
            f = t.get("fecha")
            if f and f <= h:
                grupo, puntos, motivo = "tareas-vencidas", min(dias(f), 900), atraso(f)
            elif t.get("semana_plan"):
                grupo, puntos, motivo = "plan", 0, f"Plan, semana {t['semana_plan']}"
            else:
                continue
            poner(grupo, puntos, f"tarea:{t['id']}", tipo="tarea", tarea_id=t["id"],
                  empresa_id=t.get("empresa_id"), titulo=self._nombre(t.get("empresa_id")) or "",
                  texto=t["texto"], motivo=motivo)
        if pubs["por_aprobar"]:
            n = pubs["por_aprobar"]
            poner("publicaciones", 0, "publicaciones", tipo="publicaciones", titulo="",
                  texto="Revisar %d publicaci%s" % (n, "ón" if n == 1 else "ones"),
                  motivo="Esperan tu aprobación")
        for x in por_cerrar:
            poner("experimentos", 0, f"experimento:{x['id']}", tipo="experimento", titulo="",
                  texto=f"Cerrar el experimento: {x['titulo']}",
                  motivo="Terminó su plazo; falta anotar el resultado")
        for e in frias:
            poner("sin-contacto", dentro(e["etapa"], e["dias_sin_contacto"]), f"fria:{e['id']}",
                  tipo="empresa", empresa_id=e["id"], titulo=e["nombre"],
                  texto=e.get("proximo_paso") or "Retomar el contacto",
                  motivo=f"{e['dias_sin_contacto']} días sin contacto · etapa {e['etapa']}")
        fijas = {c: n for n, c in enumerate(g["fijadas"])}
        peso = {c: (len(g["orden"]) - n) * 1000 for n, c in enumerate(g["orden"])}
        for x in xs:
            x["fijada"] = x["clave"] in fijas
            x["_p"] = 10 ** 6 - fijas[x["clave"]] if x["fijada"] else peso[x["grupo"]] + x["_p"]
        xs.sort(key=lambda x: -x["_p"])
        salida, vistas = [], set()
        for x in xs:  # una línea por empresa: la más importante
            e = x.get("empresa_id")
            if e and e in vistas and not x["fijada"]:
                continue
            vistas.add(e)
            salida.append({k: v for k, v in x.items() if k != "_p"})
        return salida

    def _publicaciones_pendientes(self) -> dict:
        pubs = self.a.listar("publicaciones")
        mini = lambda p: {"id": p["id"], "titulo": p.get("titulo") or p["texto"][:70],  # noqa: E731
                          "nota_revision": p.get("nota_revision")}
        return {
            "por_aprobar": sum(1 for p in pubs if p.get("estado") == "por-aprobar"),
            "con_cambios_pedidos": [mini(p) for p in pubs if p.get("estado") == "cambios"],
            "aprobadas_sin_publicar": [mini(p) for p in pubs if p.get("estado") == "aprobada"],
        }

    # --------------------------------------------------------------- lectura
    def estado(self) -> dict:
        """Todo lo que pinta la pantalla."""
        ev = sorted(self.a.listar("eventos"), key=lambda e: e["ts"], reverse=True)
        return {
            "empresas": self.a.listar("empresas"), "contactos": self.a.listar("contactos"),
            "interacciones": self.a.listar("interacciones"),
            "propuestas": self.a.listar("propuestas"), "tareas": self.a.listar("tareas"),
            "hechos": self.a.listar("hechos"), "prospectos": self.a.listar("prospectos"),
            "publicaciones": self.listar_publicaciones(),
            "experimentos": self.listar_experimentos(),
            "plan": self.plan(), "eventos": ev[:200],
            "metricas": self.metricas_plan(), "toca": self.que_toca(),
            "prioridades": dict(self.ajustes_prioridades(), criterios=CRITERIOS, desempates=DESEMPATES),
            "metas": self.listar_metas(True),
            "ciclos": sorted(self.a.listar("ciclos"), key=lambda c: c["ts"], reverse=True)[:12],
            "plantillas_meta": {k: v[0] for k, v in PLANTILLAS_META.items()},
            "catalogos": {"etapas": ETAPAS, "segmentos": SEGMENTOS, "tipos_hecho": TIPOS_HECHO,
                          "tipos_interaccion": TIPOS_INTERACCION, "canales": CANALES,
                          "estados_publicacion": ESTADOS_PUBLICACION,
                          "estados_experimento": ESTADOS_EXPERIMENTO},
        }

    def ultimo_evento(self) -> str:
        ev = self.a.listar("eventos")
        return max((e["ts"] for e in ev), default="")

    def resumen_pipeline(self) -> dict:
        por_etapa: dict[str, list] = {e: [] for e in ETAPAS}
        for e in self.a.listar("empresas"):
            if e.get("tipo") not in ("prospecto", "cliente"):
                continue
            por_etapa.setdefault(e.get("etapa") or "identificado", []).append({
                "id": e["id"], "nombre": e["nombre"], "segmento": e.get("segmento"),
                "proximo_paso": e.get("proximo_paso"), "fecha": e.get("fecha_proximo_paso"),
                "monto": e.get("monto_estimado")})
        return {"por_etapa": {k: v for k, v in por_etapa.items() if v},
                "metricas": self.metricas_plan()}
