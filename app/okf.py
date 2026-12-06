"""Proyección de la memoria del CRM a Open Knowledge Format (OKF v0.2).

OKF (Google Cloud, 2026) representa conocimiento como un directorio de archivos
markdown con frontmatter YAML; los enlaces entre archivos forman el grafo. Aquí
la base sigue siendo la fuente de verdad y el bundle se genera a pedido: una
empresa, una persona, una reunión o un cuaderno de reglas es un concepto, y los
enlaces empresa ↔ persona ↔ reunión son las aristas.

Correspondencia con los campos de OKF:
  fuente del hecho        → `sources` + nota al pie por afirmación
  quién lo escribió       → `generated.by` (convención de actores)
  confirmado por persona  → `verified` (nivel de confianza: human-reviewed)
  hecho reemplazado       → no se exporta; el concepto obsoleto va `deprecated`

Especificación: https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from collections import defaultdict

from .servicio import CRM, ahora, slug

ACTORES = {"agente": "amara-crm-agente/claude", "noelia": "human:noelia",
           "carga": "process:carga-inicial"}
TITULO_TIPO = {
    "regla": "Reglas", "precio": "Precios", "decision": "Decisiones", "aprendizaje": "Aprendizajes",
    "dolor": "Dolores", "objecion": "Objeciones", "preferencia": "Preferencias",
    "competidor": "Competidores", "riesgo": "Riesgos", "oportunidad": "Oportunidades",
}


def _actor(a: str | None) -> str:
    return ACTORES.get(a or "carga", f"human:{a}")


def _fecha_hora(f: str | None) -> str:
    f = f or ahora()
    return f if "T" in f else f + "T00:00:00-05:00"


def _yaml(meta: dict) -> str:
    """YAML mínimo: cada valor va como JSON, que es YAML válido."""
    lineas = [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in meta.items()
              if v not in (None, "", [], {})]
    return "---\n" + "\n".join(lineas) + "\n---\n\n"


def _una_linea(t: str | None, n: int = 160) -> str:
    t = re.sub(r"\s+", " ", t or "").strip()
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


class _Hechos:
    """Lista de hechos como viñetas con nota al pie hacia su fuente."""

    def __init__(self) -> None:
        self.fuentes: dict[str, str] = {}

    def _id(self, fuente: str | None) -> str | None:
        if not fuente:
            return None
        return self.fuentes.setdefault(fuente, f"f{len(self.fuentes) + 1}")

    def seccion(self, hechos: list[dict]) -> str:
        por_tipo = defaultdict(list)
        for h in sorted(hechos, key=lambda h: h.get("fecha") or "", reverse=True):
            por_tipo[h["tipo"]].append(h)
        partes = []
        for tipo, hs in por_tipo.items():
            partes.append(f"## {TITULO_TIPO.get(tipo, tipo.capitalize())}\n")
            for h in hs:
                fid = self._id(h.get("fuente"))
                marca = " ✔" if h.get("verificado") else ""
                partes.append(f"- {h['texto'].strip()} ({h.get('fecha') or 's/f'}, confianza "
                              f"{h.get('confianza', 'media')}{marca})" + (f"[^{fid}]" if fid else ""))
            partes.append("")
        return "\n".join(partes)

    def sources(self) -> list[dict]:
        return [{"id": i, "resource": f, "title": f} for f, i in self.fuentes.items()]

    def meta_confianza(self, hechos: list[dict]) -> dict:
        """`generated` y `verified` del concepto, a partir de sus hechos."""
        if not hechos:
            return {}
        ultimo = max(hechos, key=lambda h: h.get("creado") or h.get("fecha") or "")
        meta = {"generated": {"by": _actor(ultimo.get("generado_por")),
                              "at": _fecha_hora(ultimo.get("creado") or ultimo.get("fecha"))}}
        ver = [h["verificado"] for h in hechos if h.get("verificado")]
        if ver and len(ver) == len(hechos):  # solo si TODO el contenido fue revisado
            v = max(ver, key=lambda x: x["el"])
            meta["verified"] = [{"by": _actor(v["por"]), "at": _fecha_hora(v["el"])}]
        return meta


def generar(crm: CRM) -> dict[str, str]:
    """Devuelve el bundle como {ruta: contenido markdown}."""
    a = crm.a
    empresas = {e["id"]: e for e in a.listar("empresas")}
    vigentes = [h for h in a.listar("hechos") if h.get("vigente", True)]
    hechos_de = defaultdict(list)
    for h in vigentes:
        hechos_de[h["sujeto"]].append(h)
    contactos_de, inter_de, prop_de = defaultdict(list), defaultdict(list), defaultdict(list)
    for c in a.listar("contactos"):
        contactos_de[c.get("empresa_id")].append(c)
    interacciones = sorted(a.listar("interacciones"), key=lambda i: i.get("fecha") or "", reverse=True)
    for i in interacciones:
        for e in i.get("empresa_ids") or []:
            inter_de[e].append(i)
    for p in a.listar("propuestas"):
        prop_de[p.get("empresa_id")].append(p)

    ruta_emp = lambda id_: f"/empresas/{id_}.md"  # noqa: E731
    ruta_per = lambda c: f"/personas/{slug(c['nombre'])}-{c['id'][-3:]}.md"  # noqa: E731
    ruta_int = lambda i: f"/historial/{i.get('fecha') or 'sf'}-{i['id']}.md"  # noqa: E731
    enlace_emp = lambda id_: f"[{empresas[id_]['nombre']}]({ruta_emp(id_)})" if id_ in empresas else id_  # noqa: E731
    b: dict[str, str] = {}
    indice = defaultdict(list)

    # ---------------------------------------------------------- empresas
    for id_, e in sorted(empresas.items()):
        hs = _Hechos()
        cuerpo = [f"# Situación\n\n- Tipo: {e.get('tipo')} · segmento: {e.get('segmento')} · etapa: **{e.get('etapa')}**"]
        if e.get("proximo_paso"):
            cuerpo.append(f"- Próximo paso: {e['proximo_paso']}"
                          + (f" (para el {e['fecha_proximo_paso']})" if e.get("fecha_proximo_paso") else ""))
        if e.get("descripcion"):
            cuerpo.append(f"\n{e['descripcion']}")
        if contactos_de[id_]:
            cuerpo.append("\n# Personas\n\n" + "\n".join(
                f"- [{c['nombre']}]({ruta_per(c)})" + (f", {c['cargo']}" if c.get("cargo") else "")
                + (" · decide la compra" if c.get("es_decisor") else "") for c in contactos_de[id_]))
        if hechos_de[id_]:
            cuerpo.append("\n# Lo que sabemos\n\n" + hs.seccion(hechos_de[id_]))
        if prop_de[id_]:
            cuerpo.append("# Propuestas\n\n" + "\n".join(
                f"- {p.get('fecha')}: **{p.get('titulo')}** — {p.get('estado')}"
                + (f", {p.get('moneda') or 'USD'} {p['monto']:,.0f}" if p.get("monto") else "")
                + (f". {_una_linea(p.get('resumen'), 300)}" if p.get("resumen") else "") for p in prop_de[id_]))
        if inter_de[id_]:
            cuerpo.append("\n# Historial\n\n" + "\n".join(
                f"- {i.get('fecha')}: [{i['titulo']}]({ruta_int(i)}) ({i['tipo']})" for i in inter_de[id_]))
        notas = "".join(f"\n[^{i}]: {f}" for f, i in hs.fuentes.items())
        meta = {"type": "Empresa", "title": e["nombre"], "description": _una_linea(e.get("descripcion")),
                "resource": e.get("web"), "tags": [x for x in (e.get("tipo"), e.get("segmento"), e.get("etapa")) if x],
                "status": "deprecated" if e.get("etapa") == "perdido" else "stable",
                **(hs.meta_confianza(hechos_de[id_]) or {"generated": {"by": _actor("carga"), "at": _fecha_hora(e.get("creado"))}}),
                "sources": hs.sources()}
        b[ruta_emp(id_)[1:]] = _yaml(meta) + "\n".join(cuerpo) + ("\n" + notas if notas else "") + "\n"
        indice["empresas"].append((ruta_emp(id_), e["nombre"], f"{e.get('etapa')} · {_una_linea(e.get('descripcion'), 110)}"))

    # ---------------------------------------------------------- personas
    for c in a.listar("contactos"):
        emp = c.get("empresa_id")
        datos = [f"- Empresa: {enlace_emp(emp)}" if emp else None,
                 f"- Cargo: {c['cargo']}" if c.get("cargo") else None,
                 "- Decide la compra" if c.get("es_decisor") else None,
                 *(f"- {k.capitalize()}: {c[k]}" for k in ("email", "telefono", "linkedin") if c.get(k))]
        cuerpo = "# Datos\n\n" + "\n".join(x for x in datos if x)
        if c.get("notas"):
            cuerpo += f"\n\n# Notas\n\n{c['notas']}"
        b[ruta_per(c)[1:]] = _yaml({"type": "Persona", "title": c["nombre"],
                                    "description": _una_linea(" · ".join(x for x in (c.get("cargo"), empresas.get(emp, {}).get("nombre")) if x)),
                                    "generated": {"by": _actor("carga"), "at": _fecha_hora(c.get("creado"))}}) + cuerpo + "\n"
        indice["personas"].append((ruta_per(c), c["nombre"], _una_linea(c.get("cargo") or "", 90)))

    # --------------------------------------------------------- historial
    for i in interacciones:
        cuerpo = [f"# Resumen\n\n{i.get('resumen') or ''}",
                  "\n# Con\n\n" + "\n".join(f"- {enlace_emp(e)}" for e in i.get("empresa_ids") or [])]
        if i.get("participantes"):
            cuerpo.append("\n# Participantes\n\n" + "\n".join(f"- {p}" for p in i["participantes"]))
        if i.get("acuerdos"):
            cuerpo.append("\n# Acuerdos\n\n" + "\n".join(f"- {x}" for x in i["acuerdos"]))
        if i.get("pendientes"):
            cuerpo.append("\n# Pendientes\n\n" + "\n".join(
                f"- {p.get('texto') if isinstance(p, dict) else p}" for p in i["pendientes"]))
        b[ruta_int(i)[1:]] = _yaml({
            "type": "Interacción", "title": i["titulo"], "description": _una_linea(i.get("resumen")),
            "tags": [i["tipo"]], "generated": {"by": _actor("carga"), "at": _fecha_hora(i.get("creado") or i.get("fecha"))},
            "sources": [{"id": "f1", "resource": i["fuente"], "title": i["fuente"]}] if i.get("fuente") else None,
        }) + "\n".join(cuerpo) + "\n"
        indice["historial"].append((ruta_int(i), f"{i.get('fecha')} · {i['titulo']}", i["tipo"]))

    # ------------------------------------- reglas propias y mercado
    for sujeto, carpeta, tipo_okf in (("amara", "amara", "Playbook"), ("mercado", "mercado", "Reference")):
        por_tipo = defaultdict(list)
        for h in hechos_de[sujeto]:
            por_tipo[h["tipo"]].append(h)
        for tipo, lista in sorted(por_tipo.items()):
            hs = _Hechos()
            texto = hs.seccion(lista)
            notas = "".join(f"\n[^{i}]: {f}" for f, i in hs.fuentes.items())
            titulo = f"{TITULO_TIPO.get(tipo, tipo)} — {'Amara Labs' if sujeto == 'amara' else 'mercado'}"
            ruta = f"/{carpeta}/{slug(TITULO_TIPO.get(tipo, tipo))}.md"
            b[ruta[1:]] = _yaml({"type": tipo_okf, "title": titulo,
                                 "description": f"{len(lista)} hechos vigentes de tipo «{tipo}».",
                                 "tags": [tipo], **hs.meta_confianza(lista), "sources": hs.sources()}) \
                + texto + notas + "\n"
            indice[carpeta].append((ruta, titulo, f"{len(lista)} hechos"))

    # --------------------------------------------------------------- plan
    plan = crm.plan()
    if plan.get("semanas"):
        tareas = [t for t in a.listar("tareas") if t.get("semana_plan")]
        cuerpo = [plan.get("resumen") or "", "\n# Metas\n"]
        cuerpo += [f"- {m['nombre']}: {m['valor']} de {m.get('meta_texto') or m['meta']}"
                   for m in crm.metricas_plan()["metas"]]
        for s in plan["semanas"]:
            cuerpo.append(f"\n# Semana {s['n']}: {s['foco']} ({s['desde']} a {s['hasta']})\n")
            for t in sorted((t for t in tareas if t["semana_plan"] == s["n"]), key=lambda t: t.get("orden") or 0):
                cuerpo.append(f"- [{'x' if t.get('hecha') else ' '}] {t['texto']}"
                              + (f" → {enlace_emp(t['empresa_id'])}" if t.get("empresa_id") in empresas else ""))
            cuerpo.append(f"\nEntregable: {s['entregable']}")
        b["plan/plan-90-dias.md"] = _yaml({"type": "Plan", "title": plan.get("titulo"),
                                           "description": _una_linea(plan.get("resumen")),
                                           "generated": {"by": _actor("carga"), "at": _fecha_hora(None)}}) + "\n".join(cuerpo) + "\n"
        indice["plan"].append(("/plan/plan-90-dias.md", plan.get("titulo"), "Semanas, acciones y metas"))

    # ------------------------------------------------------ índices y log
    nombres = {"empresas": "Empresas", "personas": "Personas", "historial": "Historial",
               "amara": "Amara Labs: reglas, precios y decisiones", "mercado": "Mercado", "plan": "Plan"}
    raiz = ["# Memoria comercial\n", "Bundle OKF v0.2 generado desde el CRM. Empieza por la carpeta que "
            "corresponda y sigue los enlaces.\n"]
    for carpeta, items in indice.items():
        b[f"{carpeta}/index.md"] = f"# {nombres[carpeta]}\n\n" + "\n".join(
            f"- [{t}]({r}) — {d}" for r, t, d in items) + "\n"
        raiz.append(f"- [{nombres[carpeta]}](/{carpeta}/index.md) — {len(items)} conceptos")
    b["index.md"] = "\n".join(raiz) + "\n"
    por_dia = defaultdict(list)
    for ev in sorted(a.listar("eventos"), key=lambda e: e["ts"], reverse=True)[:300]:
        por_dia[ev["ts"][:10]].append(f"- {ev['ts'][11:16]} `{_actor(ev['actor'])}` {ev['resumen']}")
    b["log.md"] = "# Bitácora\n\n" + "\n\n".join(f"## {d}\n\n" + "\n".join(ls) for d, ls in por_dia.items()) + "\n"
    return b


def leer(crm: CRM, ruta: str = "index") -> str:
    """Un concepto del bundle por su ruta (con o sin `.md` y barra inicial)."""
    ruta = ruta.strip().lstrip("/")
    if not ruta.endswith(".md"):
        ruta += ".md"
    bundle = generar(crm)
    if ruta not in bundle:
        return f"No existe «{ruta}». Empieza por index.md.\n\n" + bundle["index.md"]
    return bundle[ruta]


def como_zip(crm: CRM) -> bytes:
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as z:
        for ruta, texto in generar(crm).items():
            z.writestr("memoria-okf/" + ruta, texto)
    return mem.getvalue()
