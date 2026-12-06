"""Carga una semilla (JSON con las colecciones) en el almacén configurado.

    python scripts/cargar.py datos_demo/semilla.json            # archivo local
    CRM_ALMACEN=firestore python scripts/cargar.py RUTA.json    # Firestore

Reemplaza las colecciones que trae la semilla. Pide confirmación si ya hay datos.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.almacen import crear_almacen  # noqa: E402


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    semilla = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    almacen = crear_almacen()
    hay = len(almacen.listar("empresas"))
    if hay and "--si" not in sys.argv:
        if input(f"Ya hay {hay} empresas en {type(almacen).__name__}. ¿Reemplazar? [s/N] ").lower() != "s":
            sys.exit("Sin cambios.")
    almacen.cargar_todo(semilla)
    print({k: len(v) for k, v in semilla.items()}, "→", type(almacen).__name__)


if __name__ == "__main__":
    main()
