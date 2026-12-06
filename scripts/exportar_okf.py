"""Escribe la memoria como bundle OKF (carpeta de markdown) en el destino indicado.

    python scripts/exportar_okf.py datos_demo/okf
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import okf  # noqa: E402
from app.almacen import crear_almacen  # noqa: E402
from app.servicio import CRM  # noqa: E402

destino = Path(sys.argv[1] if len(sys.argv) > 1 else "okf")
if destino.exists():
    shutil.rmtree(destino)
bundle = okf.generar(CRM(crear_almacen()))
for ruta, texto in bundle.items():
    (destino / ruta).parent.mkdir(parents=True, exist_ok=True)
    (destino / ruta).write_text(texto, encoding="utf-8")
print(len(bundle), "archivos en", destino)
