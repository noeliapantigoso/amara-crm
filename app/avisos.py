"""Recordatorios por Telegram: pocos, cortos y sin presión.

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
from datetime import datetime

from .servicio import CRM, LIMA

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
