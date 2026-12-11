import json

from starlette.testclient import TestClient

from app.almacen import AlmacenMemoria
from app.servicio import CRM, ErrorCRM


def nuevo():
    return CRM(AlmacenMemoria())


def test_empresa_etapa_y_evento():
    c = nuevo()
    e = c.guardar_empresa("noelia", {"nombre": "Bio Ejemplo S.A."})
    assert e["id"] == "bio-ejemplo-s-a" and e["etapa"] == "identificado"
    c.mover_etapa("agente", e["id"], "demo", "Vieron la demo")
    ficha = c.ficha_empresa(e["id"])
    assert ficha["empresa"]["etapa"] == "demo"
    assert ficha["interacciones"][0]["titulo"] == "Pasa a demo"
    assert any(ev["actor"] == "agente" for ev in c.a.listar("eventos"))


def test_pendientes_se_vuelven_tareas():
    c = nuevo()
    c.guardar_empresa("noelia", {"nombre": "Acme"})
    c.registrar_interaccion("agente", {
        "tipo": "reunion", "titulo": "Demo", "resumen": "x", "empresa_ids": ["acme"],
        "fecha": "2026-12-01",
        "pendientes": [{"texto": "Enviar propuesta", "fecha": "2026-12-02"}]})
    t = c.a.listar("tareas")
    assert len(t) == 1 and t[0]["empresa_id"] == "acme"
    assert c.a.obtener("empresas", "acme")["ultima_interaccion"] == "2026-12-01"
    c.guardar_tarea("noelia", {"id": t[0]["id"], "hecha": True})
    assert c.a.listar("tareas")[0]["hecha_el"]


def test_memoria_reemplazo():
    c = nuevo()
    a = c.recordar("agente", {"texto": "El dossier cuesta 300", "tipo": "precio"})
    b = c.recordar("agente", {"texto": "El dossier cuesta 600", "tipo": "precio",
                              "reemplaza": a["id"]})
    vigentes = c.buscar_memoria("dossier")
    assert [h["id"] for h in vigentes] == [b["id"]]


def test_errores():
    c = nuevo()
    for f in (lambda: c.ficha_empresa("nada"),
              lambda: c.guardar_empresa("x", {"nombre": "A", "etapa": "inventada"}),
              lambda: c.recordar("x", {"texto": "t", "sujeto": "no-existe"})):
        try:
            f()
            assert False
        except ErrorCRM:
            pass


def test_api_y_mcp(monkeypatch, tmp_path):
    monkeypatch.setenv("CRM_ARCHIVO", str(tmp_path / "d.json"))
    monkeypatch.setenv("CRM_CLAVE", "secreta")
    monkeypatch.setenv("CRM_TOKEN_MCP", "t" * 32)
    import importlib
    import app.main as m
    m = importlib.reload(m)
    with TestClient(m.app, base_url="https://crm.example.run.app") as cl:
        assert cl.get("/api/estado").status_code == 401
        assert cl.post("/api/entrar", json={"clave": "secreta"}).status_code == 200
        assert cl.post("/api/empresas", json={"nombre": "Acme"}).json()["id"] == "acme"
        cab = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        llamada = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": "mover_etapa",
                              "arguments": {"empresa_id": "acme", "etapa": "contactado"}}}
        assert cl.post("/mcp", json=llamada, headers=cab).status_code == 401
        r = cl.post("/mcp/" + "t" * 32, json=llamada, headers=cab)
        assert r.status_code == 200, r.text
        r2 = cl.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                     headers={**cab, "Authorization": "Bearer " + "t" * 32})
        assert r2.status_code == 200 and "que_toca_hoy" in r2.text
        est = cl.get("/api/estado").json()
        assert est["empresas"][0]["etapa"] == "contactado"
        assert est["eventos"][0]["actor"] == "agente"


def test_okf_bundle():
    import re
    from app import okf
    c = nuevo()
    c.guardar_empresa("noelia", {"nombre": "Acme", "descripcion": "Prueba"})
    c.guardar_contacto("noelia", {"nombre": "Ana Pérez", "empresa_id": "acme"})
    h = c.recordar("agente", {"sujeto": "acme", "tipo": "objecion", "texto": "Caro", "fuente": "llamada.txt"})
    c.recordar("noelia", {"tipo": "regla", "texto": "Propuestas en 24 horas"})
    b = okf.generar(c)
    emp = b["empresas/acme.md"]
    assert emp.startswith("---\ntype: \"Empresa\"") and "[^f1]: llamada.txt" in emp
    assert "verified" not in emp                       # lo escribió el agente y nadie lo revisó
    assert "verified" in b["amara/reglas.md"]          # lo escribió una persona
    c.verificar("noelia", h["id"])
    assert '"human:noelia"' in okf.generar(c)["empresas/acme.md"]
    for texto in b.values():                           # todo enlace interno apunta a un concepto
        for destino in re.findall(r"\]\((/[^)]+\.md)\)", texto):
            assert destino[1:] in b, destino
    assert "index.md" in b and "log.md" in b


def test_publicacion_la_aprueba_una_persona():
    c = nuevo()
    try:
        c.guardar_publicacion("agente", {"texto": "Hola", "estado": "por-aprobar"})
        raise AssertionError("sin fuentes no se pide aprobación")
    except ErrorCRM:
        pass
    p = c.guardar_publicacion("agente", {
        "texto": "Hola", "estado": "por-aprobar",
        "fuentes": ["Reunión de ejemplo", {"de": "Hecho he-1", "aporta": "el dato"}]})
    assert p["canal"] == "linkedin" and p["fuentes"][0] == {"de": "Reunión de ejemplo", "aporta": ""}
    for intento in (lambda: c.guardar_publicacion("agente", {"id": p["id"], "estado": "aprobada"}),
                    lambda: c.decidir_publicacion("agente", p["id"], "aprobar")):
        try:
            intento()
            raise AssertionError("el agente no aprueba")
        except ErrorCRM:
            pass
    assert c.que_toca()["publicaciones"]["por_aprobar"] == 1
    c.decidir_publicacion("noelia", p["id"], "cambios", nota="Más corto")
    assert c.que_toca()["publicaciones"]["con_cambios_pedidos"][0]["nota_revision"] == "Más corto"
    c.guardar_publicacion("agente", {"id": p["id"], "texto": "Hola.", "estado": "por-aprobar"})
    assert c.decidir_publicacion("noelia", p["id"], "aprobar")["aprobado"]["por"] == "noelia"
    # si el agente toca el texto de una aprobada, vuelve a revisión
    assert c.guardar_publicacion("agente", {"id": p["id"], "texto": "Otro"})["estado"] == "por-aprobar"
    c.decidir_publicacion("noelia", p["id"], "aprobar")
    assert c.decidir_publicacion("noelia", p["id"], "publicada", url="x")["estado"] == "publicada"


def test_experimento_empieza_con_medida_y_cierra_con_resultado():
    c = nuevo()
    x = c.guardar_experimento("agente", {"titulo": "Prueba", "hipotesis": "Si X, entonces Y"})
    assert x["estado"] == "por-probar"
    for malo in ({"estado": "en-curso"}, {"estado": "funciono"}):
        try:
            c.guardar_experimento("noelia", {"id": x["id"], **malo})
            raise AssertionError(malo)
        except ErrorCRM:
            pass
    x = c.guardar_experimento("noelia", {"id": x["id"], "medida": "respuestas", "estado": "en-curso"})
    assert x["inicio"] and x["fin"] > x["inicio"]
    x = c.guardar_experimento("agente", {"id": x["id"], "avance": "3 de 5"})
    assert x["avances"][0]["nota"] == "3 de 5" and x["estado"] == "en-curso"
    assert c.que_toca()["experimentos"]["en_curso"][0]["id"] == x["id"]
    x = c.guardar_experimento("noelia", {"id": x["id"], "estado": "funciono", "resultado": "4 de 5"})
    assert x["cerrado"]


def test_hoy_es_una_lista_ordenada_por_cercania_a_la_venta():
    c = nuevo()
    c.guardar_empresa("noelia", {"nombre": "Lejos", "etapa": "contactado",
                                 "proximo_paso": "Escribirle", "fecha_proximo_paso": "2026-01-01"})
    c.guardar_empresa("noelia", {"nombre": "Cerca", "etapa": "propuesta",
                                 "proximo_paso": "Llamar al decisor", "fecha_proximo_paso": "2026-01-05"})
    c.guardar_tarea("noelia", {"texto": "Tarea vencida", "fecha": "2026-01-02"})
    c.guardar_tarea("noelia", {"texto": "Tarea futura", "fecha": "2999-01-01"})
    p = c.que_toca()["prioridades"]
    assert [x["texto"] for x in p] == ["Llamar al decisor", "Escribirle", "Tarea vencida"]
    assert p[0]["empresa_id"] == "cerca" and "propuesta" in p[0]["motivo"]


def test_prioridades_las_ordena_la_persona():
    c = nuevo()
    c.guardar_empresa("noelia", {"nombre": "Cerca", "etapa": "propuesta",
                                 "proximo_paso": "Llamar", "fecha_proximo_paso": "2026-01-05"})
    c.guardar_tarea("noelia", {"texto": "Tarea vencida", "fecha": "2026-01-02"})
    t2 = c.guardar_tarea("noelia", {"texto": "Otra vencida", "fecha": "2026-01-09"})
    textos = lambda: [x["texto"] for x in c.que_toca()["prioridades"]]  # noqa: E731
    assert textos() == ["Llamar", "Tarea vencida", "Otra vencida"]
    orden = c.ajustes_prioridades()["orden"]
    orden.remove("tareas-vencidas")
    c.guardar_prioridades("noelia", {"orden": ["tareas-vencidas"] + orden})
    assert textos() == ["Tarea vencida", "Otra vencida", "Llamar"]
    c.guardar_prioridades("noelia", {"fijadas": [f"tarea:{t2['id']}"]})
    assert textos()[0] == "Otra vencida"
    c.guardar_prioridades("noelia", {"apagados": ["empresas-vencidas"]})
    assert "Llamar" not in textos()
    try:
        c.guardar_prioridades("noelia", {"orden": ["plan"]})
        assert False
    except ErrorCRM:
        pass


def test_metas_se_miden_solas_o_a_mano():
    c = nuevo()
    c.guardar_empresa("noelia", {"nombre": "Acme"})
    g = c.guardar_meta("agente", {"nombre": "Reuniones", "objetivo": 2, "plantilla": "reuniones",
                                  "desde": "2026-12-01", "fecha": "2999-01-01", "principal": True})
    assert g["valor"] == 0 and g["dias"] > 0
    c.registrar_interaccion("noelia", {"tipo": "reunion", "titulo": "a", "resumen": "x",
                                       "empresa_ids": ["acme"], "fecha": "2026-12-05"})
    c.registrar_interaccion("noelia", {"tipo": "correo", "titulo": "b", "resumen": "x",
                                       "empresa_ids": ["acme"], "fecha": "2026-12-05"})
    c.registrar_interaccion("noelia", {"tipo": "reunion", "titulo": "vieja", "resumen": "x",
                                       "empresa_ids": ["acme"], "fecha": "2026-11-01"})
    assert c.listar_metas()[0]["valor"] == 1
    f = c.guardar_meta("noelia", {"nombre": "Fondos", "objetivo": 2, "plantilla": "tareas", "area": "Fondos"})
    t = c.guardar_tarea("noelia", {"texto": "Postular", "area": "Fondos"})
    c.guardar_tarea("noelia", {"texto": "Otra cosa"})
    c.guardar_tarea("noelia", {"id": t["id"], "hecha": True})
    assert [x["valor"] for x in c.listar_metas() if x["id"] == f["id"]] == [1]
    m = c.guardar_meta("noelia", {"nombre": "Canal", "objetivo": 5, "principal": True})
    assert c.guardar_meta("noelia", {"id": m["id"], "sumar": 2})["valor"] == 2
    assert [x["nombre"] for x in c.listar_metas() if x.get("principal")] == ["Canal"]
    try:
        c.guardar_meta("noelia", {"id": g["id"], "sumar": 1})
        assert False
    except ErrorCRM:
        pass
    assert c.que_toca()["metas"][0]["nombre"] == "Canal"


def test_avisos_cortos_y_callados_si_ya_hubo_movimiento():
    from datetime import datetime

    from app import avisos
    from app.servicio import LIMA
    c = nuevo()
    ahora = datetime.now(LIMA)
    assert "nada urgente" in avisos.componer(c, "manana", ahora)
    c.a.guardar("empresas", "cerca", {"id": "cerca", "nombre": "Cerca", "etapa": "propuesta",
                                      "proximo_paso": "Llamar al decisor", "fecha_proximo_paso": "2026-01-05"})
    assert "Cerca: Llamar al decisor" in avisos.componer(c, "manana", ahora)
    assert "Llamar al decisor" in avisos.componer(c, "mediodia", ahora)
    assert "Mañana empezamos" in avisos.componer(c, "tarde", ahora)
    c.guardar_tarea("noelia", {"texto": "Algo"})
    assert avisos.componer(c, "mediodia", ahora) is None
    assert "hubo movimiento" in avisos.componer(c, "tarde", ahora)
    c.guardar_tarea("noelia", {"id": c.a.listar("tareas")[0]["id"], "hecha": True})
    assert "cerraste un pendiente" in avisos.componer(c, "tarde", ahora)


def test_ciclo_del_agente_observa_actua_y_respeta_los_topes(monkeypatch):
    from datetime import datetime

    from app import avisos
    from app.servicio import LIMA
    c = nuevo()
    c.guardar_meta("noelia", {"nombre": "Reuniones", "objetivo": 10, "plantilla": "reuniones",
                              "desde": "2020-01-01", "fecha": "2999-01-01", "principal": True})
    ctx = avisos.contexto_agente(c)
    assert ctx["metas"][0]["ritmo"] == "atrasada" and ctx["metas"][0]["falta"] == 10
    assert ctx["ciclos_anteriores"] == []
    enviados = []
    monkeypatch.setattr(avisos, "configurado", lambda: True)
    monkeypatch.setattr(avisos, "enviar", enviados.append)
    lunes = datetime(2026, 12, 14, 10, 0, tzinfo=LIMA)
    assert avisos.puede_enviar(c, lunes) == (True, "")
    c.a.guardar("eventos", "ev-x", {"ts": "2026-12-14T09:30:00-05:00", "entidad": "aviso", "resumen": "hola"})
    assert "menos de" in avisos.mandar(c, "agente", "otra", lunes)["motivo"]
    assert avisos.mandar(c, "agente", "otra", lunes.replace(hour=12))["enviado"] is True
    assert avisos.mandar(c, "agente", "x", lunes.replace(hour=22))["motivo"].startswith("Fuera")
    assert avisos.mandar(c, "agente", "x", datetime(2026, 12, 12, 10, 0, tzinfo=LIMA))["motivo"] == "Es fin de semana"
    assert avisos.mandar(c, "agente", "y" * 800, lunes)["motivo"].startswith("Muy largo")
    assert enviados == ["otra"]
    r = avisos.cerrar_ciclo(c, "agente", "Vi la meta atrasada; dejé un borrador y no escribí.")
    assert r["enviado"] is False
    assert avisos.contexto_agente(c)["ciclos_anteriores"][0]["nota"].startswith("Vi la meta")
    try:
        avisos.cerrar_ciclo(c, "agente", "")
        assert False
    except ErrorCRM:
        pass
