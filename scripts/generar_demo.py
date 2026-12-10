"""Genera `datos_demo/semilla.json`: datos INVENTADOS para probar el CRM sin datos reales.

    python scripts/generar_demo.py
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

hoy = date.today()
d = lambda n: (hoy + timedelta(days=n)).isoformat()  # noqa: E731
ts = f"{hoy.isoformat()}T09:00:00.000000-05:00"

empresas = [
    ("biofrut-labs", "BioFrut Labs", "prospecto", "startup-biotech", "Chile", "propuesta",
     "Biofungicida para uva de mesa. Sin equipo regulatorio.", "Llamada de decisión con la fundadora", d(2)),
    ("andes-coat", "Andes Coat", "cliente", "startup-biotech", "Argentina", "ganado",
     "Recubrimiento poscosecha para palta. Primer cliente de ruta regulatoria.", "Entregar el informe", d(5)),
    ("verde-micro", "Verde Micro", "prospecto", "startup-biotech", "Colombia", "contactado",
     "Bioestimulante de microalgas.", "Enviar la página gratuita de categoría y ensayos", d(-1)),
    ("agroinsumos-del-sur", "Agroinsumos del Sur", "prospecto", "peruana-mediana", "Perú", "demo",
     "Titular con 40 registros; tres moléculas en cola.", "Pedir 20 minutos con el gerente general", d(3)),
    ("consultora-ejemplo", "Consultora Ejemplo", "aliado", "consultor", "Perú", "demo",
     "Consultora de registros; canal de referidos.", "Acordar comisión por referido", None),
    ("fondo-semilla", "Fondo Semilla", "aliado", "fondo", "Argentina", "identificado",
     "Fondo con 30 startups de agro.", "Proponer charla de 30 minutos", None),
    ("nutri-raiz", "Nutri Raíz", "prospecto", "startup-biotech", "México", "identificado",
     "Biocontrol para arándano.", "Enviar el mensaje base al fundador", None),
]
semilla = {
    "empresas": [{"id": i, "nombre": n, "tipo": t, "segmento": s, "pais": p, "etapa": e,
                  "descripcion": desc, "proximo_paso": paso, "fecha_proximo_paso": f,
                  "ultima_interaccion": d(-3) if e not in ("identificado",) else None,
                  "productos_interes": [], "creado": ts}
                 for i, n, t, s, p, e, desc, paso, f in empresas],
    "contactos": [
        {"id": "ct-1", "nombre": "Ana Ejemplo", "empresa_id": "biofrut-labs", "cargo": "Fundadora", "es_decisor": True},
        {"id": "ct-2", "nombre": "Luis Muestra", "empresa_id": "agroinsumos-del-sur", "cargo": "Jefe de registros",
         "notas": "Campeón técnico; no decide la compra."},
    ],
    "interacciones": [
        {"id": "in-1", "fecha": d(-3), "tipo": "llamada", "empresa_ids": ["biofrut-labs"],
         "participantes": ["Ana Ejemplo"], "titulo": "Primera llamada con la fundadora",
         "resumen": "Quieren lanzar en Perú en la campaña de uva. No saben en qué categoría cae su producto.",
         "acuerdos": ["Enviar propuesta de ruta regulatoria en 24 horas"], "pendientes": [], "fuente": "demo"},
        {"id": "in-2", "fecha": d(-3), "tipo": "reunion", "empresa_ids": ["agroinsumos-del-sur"],
         "participantes": ["Luis Muestra"], "titulo": "Demo de la plataforma",
         "resumen": "Le interesó la trazabilidad a la fuente. Objeción: igual tiene que revisar todo.",
         "acuerdos": [], "pendientes": [], "fuente": "demo"},
    ],
    "propuestas": [
        {"id": "pr-1", "empresa_id": "biofrut-labs", "fecha": d(-2), "titulo": "Ruta regulatoria Perú",
         "monto": 900, "moneda": "USD", "modalidad": "Precio cerrado, 50/50", "estado": "enviada",
         "resumen": "Categoría del producto, ensayos que pide la autoridad, plazos, costos y riesgos."},
        {"id": "pr-2", "empresa_id": "andes-coat", "fecha": d(-6), "titulo": "Ruta regulatoria Perú",
         "monto": 1000, "moneda": "USD", "modalidad": "Precio cerrado, 50/50", "estado": "aceptada",
         "resumen": "Informe regulatorio y consulta a la autoridad."},
    ],
    "tareas": [
        {"id": "ta-1", "texto": "Mensaje al fundador de Nutri Raíz", "empresa_id": "nutri-raiz",
         "semana_plan": 1, "orden": 0, "hecha": False, "responsable": "amara"},
        {"id": "ta-2", "texto": "Escribir la oferta fija de una página", "semana_plan": 1, "orden": 1,
         "hecha": True, "hecha_el": d(-1), "responsable": "amara"},
        {"id": "ta-3", "texto": "Caso de éxito de una página", "empresa_id": "andes-coat",
         "semana_plan": 2, "orden": 0, "hecha": False, "responsable": "amara"},
        {"id": "ta-4", "texto": "Enviar mini-informe de portafolio", "empresa_id": "agroinsumos-del-sur",
         "fecha": d(1), "hecha": False, "responsable": "amara"},
    ],
    "hechos": [
        {"id": "he-1", "sujeto": "amara", "tipo": "regla", "vigente": True, "fecha": d(-10), "confianza": "alta",
         "texto": "Las propuestas se envían dentro de las 24 horas siguientes a la llamada.", "fuente": "demo"},
        {"id": "he-2", "sujeto": "amara", "tipo": "precio", "vigente": True, "fecha": d(-10), "confianza": "alta",
         "texto": "Ruta regulatoria: precio cerrado, 50 % al iniciar y 50 % contra entrega.", "fuente": "demo"},
        {"id": "he-3", "sujeto": "agroinsumos-del-sur", "tipo": "objecion", "vigente": True, "fecha": d(-3),
         "confianza": "alta", "texto": "«Igual tengo que revisar todo»: valora la trazabilidad, no la velocidad.",
         "fuente": "demo"},
        {"id": "he-4", "sujeto": "mercado", "tipo": "aprendizaje", "vigente": True, "fecha": d(-8),
         "confianza": "media", "texto": "En startups decide el fundador; en empresas medianas, el gerente general.",
         "fuente": "demo"},
    ],
    "publicaciones": [
        {"id": "pu-1", "canal": "linkedin", "estado": "por-aprobar", "creado": ts, "creado_por": "agente",
         "titulo": "Quién decide la compra", "semana_plan": 1,
         "texto": "En las startups con las que hablamos decide el fundador.\nEn las empresas medianas, el gerente "
                  "general.\n\nPor eso cambiamos a quién le escribimos primero.",
         "fuentes": [{"de": "Memoria: hecho he-4 (mercado)", "aporta": "Quién decide en cada tipo de empresa"},
                     {"de": "Llamada del demo in-1", "aporta": "El ejemplo de la startup, sin nombrarla"}]},
        {"id": "pu-2", "canal": "linkedin", "estado": "cambios", "creado": ts, "creado_por": "agente",
         "titulo": "Trazabilidad antes que velocidad",
         "texto": "«Igual tengo que revisar todo.»\n\nLo que más valora un equipo de registros no es ir más "
                  "rápido: es poder volver a la fuente de cada dato.",
         "fuentes": [{"de": "Memoria: hecho he-3", "aporta": "La objeción citada"}],
         "nota_revision": "No cites la frase textual: es de una reunión. Cuenta la idea."},
    ],
    "metas": [
        {"id": "me-1", "nombre": "Cerrar 2 ventas", "objetivo": 2, "principal": True, "plantilla": "ventas",
         "medida": {"modo": "cuenta", "de": "propuestas", "donde": {"estado": "aceptada"}},
         "desde": "2026-01-01", "fecha": "2026-03-31", "creado": "2026-01-01T09:00:00+00:00"},
        {"id": "me-2", "nombre": "Reuniones con fundadores", "objetivo": 10, "plantilla": "reuniones",
         "medida": {"modo": "cuenta", "de": "interacciones", "donde": {"tipo": ["reunion", "llamada"]}},
         "desde": "2026-01-01", "fecha": "2026-03-31", "creado": "2026-01-01T09:00:00+00:00"},
        {"id": "me-3", "nombre": "Postulaciones a fondos", "objetivo": 2, "plantilla": "tareas",
         "medida": {"modo": "cuenta", "de": "tareas", "donde": {"hecha": True, "area": "fondos"}},
         "desde": "2026-01-01", "fecha": "2026-03-31", "creado": "2026-01-01T09:00:00+00:00"},
    ],
    "experimentos": [
        {"id": "ex-1", "estado": "en-curso", "creado": ts, "creado_por": "agente", "duracion_dias": 14,
         "inicio": d(-4), "fin": d(10), "origen": "Ejemplo",
         "titulo": "Propuesta en 24 horas", "hipotesis": "Si la propuesta sale en 24 horas, responden más.",
         "que_hacer": "Toda propuesta se envía al día siguiente de la llamada.",
         "medida": "Propuestas respondidas en 7 días sobre propuestas enviadas.",
         "avances": [{"fecha": d(-1), "nota": "2 enviadas en plazo, 1 respondida.", "por": "agente"}]},
        {"id": "ex-2", "estado": "por-probar", "creado": ts, "creado_por": "noelia", "duracion_dias": 21,
         "origen": "Ejemplo", "titulo": "Resumen de los lunes hecho por el agente",
         "hipotesis": "Si el agente arma el resumen semanal, la revisión baja de 30 a 10 minutos.",
         "que_hacer": "Cada lunes el agente prepara pipeline, pendientes y metas.",
         "medida": "Minutos de la revisión del lunes.", "avances": []},
    ],
    "prospectos": [
        {"id": "titular-uno", "nombre": "Titular Uno S.A.C.", "lista": "Titulares", "pais": "Perú",
         "segmento": "peruana-mediana", "registros": 58, "personas": [], "notas": "Cinco altas en 12 meses."},
        {"id": "titular-dos", "nombre": "Titular Dos S.A.", "lista": "Titulares", "pais": "Perú",
         "segmento": "peruana-mediana", "registros": 21, "personas": [], "notas": "Registra sin importar."},
    ],
    "plan": [{
        "id": "principal", "titulo": "Plan comercial de 90 días (ejemplo)", "inicio": d(-7),
        "resumen": "Plan de ejemplo: tres tramos de trabajo comercial sobre un segmento.",
        "segmentos_meta": ["startup-biotech"],
        "metas": [{"clave": "contactadas", "nombre": "Startups contactadas", "meta": 30},
                  {"clave": "llamadas", "nombre": "Llamadas con fundadores", "meta": 10},
                  {"clave": "propuestas", "nombre": "Propuestas enviadas", "meta": 6},
                  {"clave": "ventas", "nombre": "Ventas", "meta": 4},
                  {"clave": "ingreso", "nombre": "Ventas cerradas", "meta": 8000, "meta_texto": "US$ 8,000"}],
        "semanas": [{"n": n, "desde": d(-3 + 7 * (n - 1)), "hasta": d(3 + 7 * (n - 1)), "foco": foco,
                     "entregable": ent, "decision": None}
                    for n, foco, ent in [(1, "Oferta y primeros mensajes", "Oferta en una página"),
                                         (2, "Material", "Caso listo"), (3, "Primeras llamadas", "3 llamadas")]],
        "precios": [{"producto": "Ruta regulatoria", "precio": "US$ 900", "incluye": "Informe en 10 días hábiles."}],
        "cadencia": [{"dia": "0", "que": "Resumen de 5 líneas con el siguiente paso.", "canal": "Correo",
                      "objetivo": "Que quede por escrito"}],
        "reglas": ["Ninguna reunión termina sin la siguiente agendada."],
        "intocables": [], "segmentos": [], "oferta": [],
    }],
    "eventos": [{"id": "ev-0", "ts": ts, "actor": "carga", "accion": "cargó", "entidad": "crm",
                 "entidad_id": "demo", "empresa_id": None, "resumen": "Datos de ejemplo cargados"}],
}
(RAIZ / "datos_demo" / "semilla.json").write_text(
    json.dumps(semilla, ensure_ascii=False, indent=1), encoding="utf-8")
print({k: len(v) for k, v in semilla.items()})
