# Amara CRM

Un CRM comercial pensado para que lo opere un agente y lo supervise una persona.

Es lo que uso para llevar mi empresa, [Amara Labs](https://amaralabs.io). Lo conecto
a mis reuniones (un transcriptor local que también habla MCP) y a la información de
la empresa —propuestas, plan comercial, lista de prospectos— y Claude gestiona el
CRM por mí: registra cada conversación, mueve las etapas, crea los pendientes y
recuerda lo que aprende de cada cliente. Yo reviso y decido.

Llevo un tiempo trabajando así y lo publico para que otros founders con la misma
infraestructura (una suscripción de Claude y una cuenta de Google Cloud) lo puedan
usar tal cual: no hay modelo que pagar en el servidor ni servicios de terceros.
Este repositorio trae solo el código y datos inventados; los datos de mi empresa
no están aquí.

- **Pantalla**: pipeline, empresas, plan comercial de 90 días, propuestas, memoria y
  actividad en vivo.
- **Servidor MCP**: Claude (Claude Code o claude.ai) lee y escribe el CRM con
  herramientas de negocio: `que_toca_hoy`, `ver_empresa`, `registrar_interaccion`,
  `mover_etapa`, `recordar`…
- **Memoria**: hechos con sujeto, tipo, fuente, confianza y vigencia, exportables
  como grafo en [Open Knowledge Format](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md)
  (ejemplo en `datos_demo/okf/`). Ver [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).
- **Sin modelo en el servidor**: el razonamiento lo pone Claude desde la cuenta de
  quien lo usa. El servidor solo guarda, valida y registra quién hizo qué.

Lo que haga el agente aparece en la pantalla en segundos, firmado y en otro color.

## Probarlo en local

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8080
```

Abre <http://localhost:8080>. Sin configuración arranca con datos inventados
(`datos_demo/semilla.json`) en un archivo local, sin clave.

Conectar Claude Code al MCP local:

```bash
claude mcp add --transport http amara-crm http://localhost:8080/mcp
```

Y luego, en Claude: «¿qué toca hoy?», «acabo de hablar con BioFrut Labs: aceptaron;
regístralo y mueve la etapa».

## Estructura

```
app/almacen.py       Firestore o JSON local, misma interfaz
app/servicio.py      reglas del CRM; única capa que escribe
app/okf.py           memoria como bundle Open Knowledge Format
app/mcp_servidor.py  herramientas MCP
app/main.py          API de la pantalla, sesión y puerta del MCP
static/              pantalla (HTML, CSS y JS sin dependencias)
scripts/cargar.py    carga una semilla en el almacén
datos_demo/          datos inventados
tests/               pytest
```

## Desplegar (Google Cloud Run + Firestore)

```bash
gcloud run deploy amara-crm --source . --region us-central1 --allow-unauthenticated \
  --set-env-vars CRM_ALMACEN=firestore \
  --set-secrets CRM_CLAVE=CRM_CLAVE:latest,CRM_SECRETO=CRM_SECRETO:latest,CRM_TOKEN_MCP=CRM_TOKEN_MCP:latest \
  --min-instances 0
```

| Variable | Para qué |
|---|---|
| `CRM_ALMACEN=firestore` | Usa Firestore. Sin ella, un JSON local. |
| `CRM_CLAVE` | Clave de la pantalla. |
| `CRM_SECRETO` | Firma de la cookie de sesión. |
| `CRM_TOKEN_MCP` | Token del MCP (`Authorization: Bearer …` o `/mcp/<token>`). |

## Datos

El repositorio no contiene datos reales. Empresas, personas, reuniones y memoria
viven en la base; la carpeta `privado/` está en `.gitignore`.

## Pruebas

```bash
.venv/bin/pip install pytest httpx && .venv/bin/python -m pytest -q
```

## Licencia

MIT. Úsalo, cámbialo y adáptalo a tu empresa.
