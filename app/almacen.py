"""Almacén de datos del CRM.

Dos implementaciones con la misma interfaz:

- `AlmacenArchivo`: un JSON en disco. Para desarrollo y para la demo pública.
- `AlmacenFirestore`: Firestore en la nube propia. Guarda todo en memoria y solo
  vuelve a leer cuando otro proceso cambió algo (un documento contador), de modo
  que el sondeo de la pantalla cuesta una lectura y no cientos.

El volumen es de un CRM de una persona (cientos de documentos), así que las
consultas se resuelven en memoria.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

COLECCIONES = (
    "empresas", "contactos", "interacciones", "propuestas",
    "tareas", "hechos", "eventos", "prospectos", "plan", "publicaciones", "experimentos", "ajustes", "metas", "ciclos",
)
MAX_EVENTOS = 500


class Almacen:
    def __init__(self) -> None:
        self._datos: dict[str, dict[str, dict]] = {c: {} for c in COLECCIONES}
        self._candado = threading.RLock()

    # --- lectura -----------------------------------------------------------
    def refrescar(self) -> None:  # pragma: no cover - lo redefine Firestore
        pass

    def listar(self, coleccion: str) -> list[dict]:
        with self._candado:
            return [dict(d) for d in self._datos[coleccion].values()]

    def obtener(self, coleccion: str, id_: str) -> dict | None:
        with self._candado:
            d = self._datos[coleccion].get(id_)
            return dict(d) if d else None

    # --- escritura ---------------------------------------------------------
    def guardar(self, coleccion: str, id_: str, doc: dict) -> dict:
        doc = dict(doc, id=id_)
        with self._candado:
            self._datos[coleccion][id_] = doc
            self._persistir(coleccion, id_, doc)
        return dict(doc)

    def borrar(self, coleccion: str, id_: str) -> None:
        with self._candado:
            self._datos[coleccion].pop(id_, None)
            self._persistir(coleccion, id_, None)

    def cargar_todo(self, datos: dict[str, list[dict]]) -> None:
        """Carga masiva (semilla). Reemplaza las colecciones que vienen."""
        with self._candado:
            for col, docs in datos.items():
                if col not in self._datos:
                    continue
                self._datos[col] = {d["id"]: d for d in docs}
            self._persistir_todo(list(datos))

    def _persistir(self, coleccion: str, id_: str, doc: dict | None) -> None:
        raise NotImplementedError

    def _persistir_todo(self, colecciones: list[str]) -> None:
        raise NotImplementedError


class AlmacenArchivo(Almacen):
    def __init__(self, ruta: str | Path) -> None:
        super().__init__()
        self.ruta = Path(ruta)
        if self.ruta.exists():
            crudo = json.loads(self.ruta.read_text(encoding="utf-8"))
            for col in COLECCIONES:
                self._datos[col] = {d["id"]: d for d in crudo.get(col, [])}

    def _escribir(self) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({c: list(v.values()) for c, v in self._datos.items()},
                       ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        tmp.replace(self.ruta)

    def _persistir(self, coleccion, id_, doc) -> None:
        self._escribir()

    def _persistir_todo(self, colecciones) -> None:
        self._escribir()


class AlmacenMemoria(Almacen):
    """Para las pruebas."""

    def _persistir(self, coleccion, id_, doc) -> None:
        pass

    def _persistir_todo(self, colecciones) -> None:
        pass


class AlmacenFirestore(Almacen):
    PREFIJO = "crm_"

    def __init__(self, proyecto: str | None = None) -> None:
        super().__init__()
        from google.cloud import firestore

        self._fs = firestore
        credenciales = None
        if os.environ.get("CRM_TOKEN_GOOGLE"):  # carga desde una laptop con `gcloud auth print-access-token`
            from google.oauth2.credentials import Credentials
            credenciales = Credentials(os.environ["CRM_TOKEN_GOOGLE"])
        self._db = firestore.Client(project=proyecto, credentials=credenciales)
        self._meta = self._db.collection(self.PREFIJO + "meta").document("estado")
        self._version: int | None = None
        self._ultima_revision = 0.0
        self.refrescar(forzar=True)

    def _col(self, nombre: str):
        return self._db.collection(self.PREFIJO + nombre)

    def refrescar(self, forzar: bool = False) -> None:
        ahora = time.monotonic()
        if not forzar and ahora - self._ultima_revision < 2.0:
            return
        with self._candado:
            self._ultima_revision = ahora
            snap = self._meta.get()
            remota = (snap.to_dict() or {}).get("v", 0) if snap.exists else 0
            if not forzar and remota == self._version:
                return
            for col in COLECCIONES:
                if col == "eventos":
                    q = self._col(col).order_by(
                        "ts", direction=self._fs.Query.DESCENDING).limit(MAX_EVENTOS)
                else:
                    q = self._col(col)
                self._datos[col] = {d.id: d.to_dict() for d in q.stream()}
            self._version = remota

    def _subir_version(self) -> None:
        self._meta.set({"v": self._fs.Increment(1)}, merge=True)
        if self._version is not None:
            self._version += 1

    def _persistir(self, coleccion, id_, doc) -> None:
        ref = self._col(coleccion).document(id_)
        if doc is None:
            ref.delete()
        else:
            ref.set(doc)
        self._subir_version()

    def _persistir_todo(self, colecciones) -> None:
        for col in colecciones:
            if col not in self._datos:
                continue
            existentes = {d.id for d in self._col(col).select([]).stream()}
            lote, n = self._db.batch(), 0
            for id_, doc in self._datos[col].items():
                lote.set(self._col(col).document(id_), doc)
                n += 1
                if n % 400 == 0:
                    lote.commit()
                    lote = self._db.batch()
            for id_ in existentes - set(self._datos[col]):
                lote.delete(self._col(col).document(id_))
                n += 1
                if n % 400 == 0:
                    lote.commit()
                    lote = self._db.batch()
            lote.commit()
        self._subir_version()


def crear_almacen() -> Almacen:
    """Firestore si `CRM_ALMACEN=firestore`; si no, un archivo local."""
    if os.environ.get("CRM_ALMACEN") == "firestore":
        return AlmacenFirestore(os.environ.get("GOOGLE_CLOUD_PROJECT"))
    raiz = Path(__file__).resolve().parent.parent
    ruta = os.environ.get("CRM_ARCHIVO")
    if ruta:
        return AlmacenArchivo(ruta)
    privado = raiz / "privado" / "datos.json"
    if privado.exists():
        return AlmacenArchivo(privado)
    # Sin datos propios: copia de trabajo de la demo (no se pisa el ejemplo).
    trabajo = raiz / ".demo_local.json"
    if not trabajo.exists():
        trabajo.write_text((raiz / "datos_demo" / "semilla.json").read_text(encoding="utf-8"),
                           encoding="utf-8")
    return AlmacenArchivo(trabajo)
