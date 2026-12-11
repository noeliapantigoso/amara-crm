# Amara CRM

A sales CRM built to be operated by an agent and supervised by a person.

**Automating a services company so it runs AI-native.** The CRM is the first
piece: the place where the agent and the person share the same state of the
business. Sales follow-up, proposals, publications and the experiments on how
the company works all go through it.

It is what I use to run my company, [Amara Labs](https://amaralabs.io). I connect
it to my meetings (a local transcriber that also speaks MCP) and to the company's
own information (proposals, the commercial plan, the prospect list), and Claude
manages the CRM for me: it logs every conversation, moves deals between stages,
creates the follow-ups and remembers what it learns about each client. I review
and decide.

I have been working this way for a while and I am publishing it so other founders
on the same infrastructure (a Claude subscription and a Google Cloud account) can
use it as is: there is no model to pay for on the server and no third-party
service. This repository contains only code and made-up data; my company's data
is not here.

- **Screen**: pipeline, companies, 90-day commercial plan, proposals, publications,
  memory and live activity.
- **Publications**: the agent drafts LinkedIn posts and lists where every claim
  comes from; a person approves, asks for changes or discards. Nothing is posted
  automatically.
- **Goals and priorities**: goals are data, not code. Each one says what it counts
  (meetings, proposals, sales, done tasks of an area, or a manual number) and by
  when; the agent can create them and define its own measure. The Today tab is
  one short ranked list, and the person chooses what goes first.
- **An autonomous loop**: a scheduled Claude runs every hour with one job, getting
  the declared goals met. It observes (`contexto_agente`), acts with the CRM tools,
  leaves a note for its next run and may send a short Telegram message. Limits on
  messages are enforced in code. The prompt is in [`agente/ciclo.md`](agente/ciclo.md).
- **Experiments**: changes to how the company works are tried one at a time, each
  with a hypothesis, a measure and a deadline, and closed with the measured result.
- **MCP server**: Claude (Claude Code or claude.ai) reads and writes the CRM with
  business-level tools: `que_toca_hoy` (what is due today), `ver_empresa`,
  `registrar_interaccion`, `mover_etapa`, `recordar`…
- **Memory**: facts with subject, type, source, confidence and validity, exportable
  as a graph in [Open Knowledge Format](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md)
  (example in `datos_demo/okf/`). See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
- **No model on the server**: the reasoning comes from Claude, on the account of
  whoever uses it. The server only stores, validates and records who did what.

Whatever the agent does shows up on screen within seconds, signed and in a
different colour.

The interface, the tool names and the identifiers in the code are in Spanish,
because that is the language I sell in.

## Try it locally

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8080
```

Open <http://localhost:8080>. With no configuration it starts with made-up data
(`datos_demo/semilla.json`) in a local file, with no password.

Connect Claude Code to the local MCP server:

```bash
claude mcp add --transport http amara-crm http://localhost:8080/mcp
```

Then, in Claude: "what is due today?", "I just spoke with BioFrut Labs and they
accepted; log it and move the stage".

## Layout

```
app/almacen.py       Firestore or local JSON, same interface
app/servicio.py      CRM rules; the only layer that writes
app/okf.py           memory as an Open Knowledge Format bundle
app/mcp_servidor.py  MCP tools
app/avisos.py        the agent's cycle, Telegram messages and their limits
agente/ciclo.md      prompt of the autonomous loop
app/main.py          screen API, session and the MCP gate
static/              screen (HTML, CSS and JS, no dependencies)
scripts/cargar.py    loads a seed file into the store
datos_demo/          made-up data
tests/               pytest
```

## Deploy (Google Cloud Run + Firestore)

```bash
gcloud run deploy amara-crm --source . --region us-central1 --allow-unauthenticated \
  --set-env-vars CRM_ALMACEN=firestore \
  --set-secrets CRM_CLAVE=CRM_CLAVE:latest,CRM_SECRETO=CRM_SECRETO:latest,CRM_TOKEN_MCP=CRM_TOKEN_MCP:latest \
  --min-instances 0
```

| Variable | Purpose |
|---|---|
| `CRM_ALMACEN=firestore` | Use Firestore. Without it, a local JSON file. |
| `CRM_CLAVE` | Password for the screen. |
| `CRM_SECRETO` | Signs the session cookie. |
| `CRM_TOKEN_MCP` | MCP token (`Authorization: Bearer …` or `/mcp/<token>`). |
| `TELEGRAM_TOKEN`, `TELEGRAM_CHAT` | Optional: bot and chat for the daily reminders (`POST /interno/aviso`). |

## Data

The repository contains no real data. Companies, people, meetings and memory live
in the database; the `privado/` folder is in `.gitignore`.

## Tests

```bash
.venv/bin/pip install pytest httpx && .venv/bin/python -m pytest -q
```

## License

MIT. Use it, change it and adapt it to your company.
