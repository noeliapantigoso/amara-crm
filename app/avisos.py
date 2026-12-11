"""La voz del agente: mensajes por Telegram, pocos y sin presión, y el ciclo que los decide.

El ciclo del agente (un Claude programado, con la cuenta de quien usa el CRM):
  observar   contexto_agente(): metas con su ritmo, la lista de hoy, lo que cambió,
             lo que ya se dijo hoy y las notas de los ciclos anteriores
  decidir    lo hace el modelo, fuera de este servidor
  actuar     con las herramientas del CRM (dejar borradores, tareas, avances) y
             cerrar_ciclo(nota, aviso): deja la nota para el siguiente ciclo y, si
             hay algo que decir, manda el mensaje
Los topes de mensajes viven aquí, en código: el modelo no puede saltárselos.

Si no hay modelo programado, `componer` arma el mensaje con reglas (plan B):

El servidor no llama a ningún modelo. Un programador externo (Cloud Scheduler) toca
`/interno/aviso` unas veces al día; aquí se decide con reglas si vale la pena
escribir y qué decir, a partir de la misma lista de Hoy que ve la pantalla.

  mañana    siempre: las tres primeras cosas de la lista
  mediodía  solo si hoy no se ha movido nada; si hubo movimiento, silencio
  tarde     cierre del día: lo que se movió, o que no pasa nada si no se movió

Variables de entorno: TELEGRAM_TOKEN (del bot) y TELEGRAM_CHAT (a quién escribe).
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timedelta

from .servicio import CRM, LIMA, ErrorCRM, _nuevo_id

MAX_AL_DIA = int(os.environ.get("AVISOS_MAX_AL_DIA", "3"))
MINUTOS_ENTRE = int(os.environ.get("AVISOS_MINUTOS_ENTRE", "120"))
HORA_DESDE, HORA_HASTA = 8, 19          # hora de Lima; fuera de eso, silencio
LARGO_MAXIMO = 700

SALUDOS = ["¿Qué fue, manito?", "¡Habla, manito!", "Buenas, manito.", "¿Qué tal, manito?"]
CIERRES_MANANA = [
    "Con la primera ya ganaste el día.",
    "Si solo sale una, que sea la primera. El resto no se va a ningún lado.",
    "Una a la vez, sin correr.",
    "Empieza por la más fácil si quieres; nadie está mirando.",
]
MEDIODIA = [
    "Paso a saludar nomás. Si después del almuerzo te provoca, esta sigue ahí:",
    "No vengo a apurar. Solo te dejo a la mano la primera de hoy:",
    "Pausa de medio día. Cuando quieras, esta es la que más rinde:",
]
MEDIODIA_FIN = ["Y si hoy no sale, tampoco pasa nada.", "Son cinco minutos, y luego café.", "Sin apuro."]
TARDE_BIEN = ["Bien ahí.", "Eso suma.", "Día que cuenta.", "Así se avanza, de a pocos."]
TARDE_NADA = [
    "Hoy no se movió nada por aquí, y está bien: hay días así.",
    "Hoy el CRM descansó. Tú también puedes.",
    "Día tranquilo por aquí. No pasa nada.",
]


def _elige(opciones: list[str], ahora: datetime, sal: int = 0) -> str:
    return opciones[(ahora.toordinal() + sal) % len(opciones)]


def _linea(x: dict, largo: int = 110) -> str:
    texto = x["texto"] if len(x["texto"]) <= largo else x["texto"][:largo].rsplit(" ", 1)[0] + "…"
    return f"{x['titulo']}: {texto}" if x.get("titulo") else texto


def _movimientos(crm: CRM, dia: str) -> int:
    """Si hoy se movió algo: cosas hechas por una persona o por el agente, sin contar avisos."""
    return sum(1 for e in crm.a.listar("eventos")
               if e.get("ts", "")[:10] == dia and e.get("actor") in ("noelia", "agente")
               and e.get("entidad") not in ("aviso", "ajustes"))


def _cerradas(crm: CRM, dia: str) -> int:
    """Pendientes que se cerraron hoy."""
    return sum(1 for t in crm.a.listar("tareas") if t.get("hecha") and t.get("hecha_el") == dia)


def momento_de(ahora: datetime) -> str:
    return "manana" if ahora.hour < 11 else "mediodia" if ahora.hour < 16 else "tarde"


def componer(crm: CRM, momento: str | None = None, ahora: datetime | None = None) -> str | None:
    """El texto del aviso, o None si lo mejor es no escribir."""
    ahora = ahora or datetime.now(LIMA)
    momento = momento or momento_de(ahora)
    toca = crm.que_toca()
    lista = toca["prioridades"]
    movidas = _movimientos(crm, ahora.date().isoformat())
    meta = next((g for g in toca.get("metas", []) if g.get("principal")), None)
    rumbo = ""
    if meta:
        dias = f", quedan {meta['dias']} días" if meta.get("dias") is not None and meta["dias"] >= 0 else ""
        rumbo = f"\n\n{meta['nombre']}: {meta['valor']:g} de {meta['objetivo']:g}{dias}."

    if momento == "manana":
        if not lista:
            return f"{_elige(SALUDOS, ahora)} Hoy no hay nada urgente en la lista. Día libre para prospectar, o para respirar."
        cosas = "\n".join(f"{n}. {_linea(x)}" for n, x in enumerate(lista[:3], 1))
        cuantas = {1: "una cosita", 2: "dos cositas", 3: "tres cositas"}[min(len(lista), 3)]
        return f"{_elige(SALUDOS, ahora)} Hoy solo {cuantas}:\n\n{cosas}\n\n{_elige(CIERRES_MANANA, ahora)}"

    if momento == "mediodia":
        if movidas or not lista:
            return None
        return f"{_elige(MEDIODIA, ahora)}\n\n{_linea(lista[0])}\n\n{_elige(MEDIODIA_FIN, ahora)}"

    if movidas:
        n = _cerradas(crm, ahora.date().isoformat())
        hecho = ("hoy cerraste un pendiente" if n == 1 else f"hoy cerraste {n} pendientes") if n else "hoy hubo movimiento en el CRM"
        return f"Cierre del día: {hecho}. {_elige(TARDE_BIEN, ahora)}{rumbo}\n\nA descansar."
    manana = f"\n\nMañana empezamos con una sola:\n{_linea(lista[0])}" if lista else ""
    return f"{_elige(TARDE_NADA, ahora)}{manana}"


def configurado() -> bool:
    return bool(os.environ.get("TELEGRAM_TOKEN") and os.environ.get("TELEGRAM_CHAT"))


def enviar(texto: str) -> None:
    cuerpo = json.dumps({"chat_id": os.environ["TELEGRAM_CHAT"], "text": texto,
                         "disable_web_page_preview": True}).encode()
    pedido = urllib.request.Request(
        f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage", cuerpo,
        {"Content-Type": "application/json"})
    with urllib.request.urlopen(pedido, timeout=10) as r:
        if r.status != 200:
            raise RuntimeError(f"Telegram respondió {r.status}")


# ------------------------------------------------------------ topes y ciclo
def avisos_de_hoy(crm: CRM, ahora: datetime | None = None) -> list[dict]:
    dia = (ahora or datetime.now(LIMA)).date().isoformat()
    xs = [e for e in crm.a.listar("eventos") if e.get("entidad") == "aviso" and e.get("ts", "")[:10] == dia]
    return [{"hora": e["ts"][11:16], "texto": e["resumen"]} for e in sorted(xs, key=lambda e: e["ts"])]


def puede_enviar(crm: CRM, ahora: datetime | None = None) -> tuple[bool, str]:
    """Los límites duros. Devuelve (sí o no, por qué no)."""
    ahora = ahora or datetime.now(LIMA)
    if ahora.weekday() >= 5:
        return False, "Es fin de semana"
    if not HORA_DESDE <= ahora.hour < HORA_HASTA:
        return False, f"Fuera de horario ({HORA_DESDE}:00 a {HORA_HASTA}:00)"
    hoy = avisos_de_hoy(crm, ahora)
    if len(hoy) >= MAX_AL_DIA:
        return False, f"Ya se enviaron {MAX_AL_DIA} mensajes hoy"
    if hoy:
        h, m = map(int, hoy[-1]["hora"].split(":"))
        ultimo = ahora.replace(hour=h, minute=m, second=0, microsecond=0)
        if ahora - ultimo < timedelta(minutes=MINUTOS_ENTRE):
            return False, f"El último mensaje salió hace menos de {MINUTOS_ENTRE} minutos"
    return True, ""


def mandar(crm: CRM, actor: str, texto: str, ahora: datetime | None = None) -> dict:
    """Envía un mensaje si los topes lo permiten y lo deja anotado."""
    texto = (texto or "").strip()
    if not texto:
        return {"enviado": False, "motivo": "Sin texto"}
    if len(texto) > LARGO_MAXIMO:
        return {"enviado": False, "motivo": f"Muy largo: máximo {LARGO_MAXIMO} caracteres"}
    ok, motivo = puede_enviar(crm, ahora)
    if not ok:
        return {"enviado": False, "motivo": motivo}
    if not configurado():
        return {"enviado": False, "motivo": "Faltan TELEGRAM_TOKEN y TELEGRAM_CHAT", "texto": texto}
    enviar(texto)
    crm._evento(actor, "envió", "aviso", "telegram", texto)
    return {"enviado": True, "texto": texto}


def contexto_agente(crm: CRM, ahora: datetime | None = None) -> dict:
    """Todo lo que el agente necesita mirar al empezar un ciclo, en una sola llamada."""
    ahora = ahora or datetime.now(LIMA)
    dia = ahora.date().isoformat()
    toca = crm.que_toca()
    ok, motivo = puede_enviar(crm, ahora)
    ciclos = sorted(crm.a.listar("ciclos"), key=lambda c: c["ts"], reverse=True)[:6]
    cambios = [e for e in crm.a.listar("eventos")
               if e.get("ts", "")[:10] == dia and e.get("entidad") not in ("aviso", "ajustes", "ciclo")]
    return {
        "ahora": ahora.isoformat(timespec="minutes"),
        "dia_semana": ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"][ahora.weekday()],
        "metas": [{k: g.get(k) for k in ("id", "nombre", "principal", "valor", "objetivo", "falta", "dias",
                                         "esperado_hoy", "ritmo", "por_semana") if g.get(k) is not None}
                  for g in crm.listar_metas()],
        "lista_de_hoy": toca["prioridades"][:8],
        "pendientes_en_total": len(toca["prioridades"]),
        "movimiento_de_hoy": [{"hora": e["ts"][11:16], "quien": e.get("actor"), "que": e.get("resumen")}
                              for e in sorted(cambios, key=lambda e: e["ts"])][-15:],
        "pendientes_cerrados_hoy": _cerradas(crm, dia),
        "mensajes_de_hoy": avisos_de_hoy(crm, ahora),
        "puedo_escribir": ok, "por_que_no": motivo,
        "preferencias": [h["texto"] for h in crm.buscar_memoria("", "amara", "preferencia")],
        "ciclos_anteriores": [{"cuando": c["ts"][:16], "nota": c["nota"], "mensaje": c.get("aviso")} for c in ciclos],
    }


def cerrar_ciclo(crm: CRM, actor: str, nota: str, aviso: str | None = None) -> dict:
    """Cierra un ciclo: guarda qué vio y decidió el agente y, si trae mensaje, lo manda."""
    if not (nota or "").strip():
        raise ErrorCRM("El ciclo necesita una nota: qué viste y qué decidiste, aunque sea callar.")
    envio = mandar(crm, actor, aviso) if aviso else {"enviado": False, "motivo": "El agente decidió no escribir"}
    cid = _nuevo_id("ci")
    crm.a.guardar("ciclos", cid, {"ts": datetime.now(LIMA).isoformat(timespec="seconds"), "actor": actor,
                                  "nota": nota.strip()[:1200], "aviso": aviso if envio["enviado"] else None,
                                  "no_enviado": None if envio["enviado"] or not aviso else envio["motivo"]})
    crm._evento(actor, "cerró", "ciclo", cid, f"Ciclo del agente: {nota.strip()[:140]}")
    viejos = sorted(crm.a.listar("ciclos"), key=lambda c: c["ts"])[:-200]
    for c in viejos:
        crm.a.borrar("ciclos", c["id"])
    return {"ciclo": cid, **envio}
