# Architecture: a CRM operated by an agent

## The idea

A classic CRM is a database someone has to fill in. This one is a database with two
doors: a screen for the person and an MCP server for an agent. The agent writes down
what happens (meetings, stage changes, follow-ups), remembers what it learns and
prepares the next step. The person sees every move live and decides.

```
                 ┌──────────────────────────── Claude ────────────────────────────┐
                 │  (Claude Code or claude.ai, on the user's own account)         │
                 │                                                                │
  meeting      ──┤  meetings MCP       mail MCP         CRM MCP  ◄── this repo     │
  transcriber    │  (local)            (connector)      (HTTP)                    │
                 └───────────────────────────────────────┬────────────────────────┘
                                                         │ tools
   Screen (browser) ──────── HTTP API ───┐               │
                                         ▼               ▼
                                  ┌──────────────────────────────┐
                                  │  servicio.py — CRM rules      │  every write leaves
                                  │  (a single implementation)    │  a signed event
                                  └──────────────┬───────────────┘
                                                 ▼
                                  Firestore (own cloud) or local JSON
```

Decisions:

1. **The server calls no model.** The reasoning comes from Claude, on the account of
   whoever uses it, over MCP. The CRM costs what a small web service that shuts down
   when idle costs, and the data does not leave the owner's cloud for a model
   provider through a hidden integration.
2. **One layer of rules.** The screen and the agent go through the same functions
   (`app/servicio.py`). There is nothing the agent can do that the person cannot,
   or the other way round.
3. **Everything is signed.** Each write produces an event with an author (`noelia`
   or `agente`). The Activity tab shows them live; the agent's in another colour.
4. **Nothing goes out without a person.** The agent writes inside the CRM freely
   (it is reversible and visible). Anything outbound, such as an email, a message or
   a proposal, is prepared as a draft and becomes a task.

## Data model

| Collection | What it holds |
|---|---|
| `empresas` | Account: type, segment, stage, next step with a date, amount. |
| `contactos` | People, with their role in the decision. |
| `interacciones` | Meetings, calls, emails, messages, notes. Summary, agreements, follow-ups. |
| `tareas` | Follow-ups. The actions of the 90-day plan are tasks with `semana_plan`. |
| `propuestas` | What was offered, at what price, in what state. |
| `publicaciones` | Drafts of public posts, each with its sources and its review state. |
| `ciclos` | Notes the agent leaves at the end of each autonomous cycle. |
| `metas` | Goals: target, deadline and the measure that counts them. |
| `experimentos` | Changes to how the company works, tested one at a time: hypothesis, measure, deadline, result. |
| `hechos` | The memory (see below). |
| `plan` | Weeks, targets, prices, cadence and rules of the commercial plan. |
| `prospectos` | Waiting list: not in the pipeline yet. |
| `eventos` | Change log, with author. |

The plan and the CRM share objects: a plan action is a task, it can hang from a
company, and the plan's targets are computed from CRM data (companies contacted in
the segment, calls logged, proposals sent, sales). Ticking an action or logging a
call moves the plan's numbers with no double entry.

Pipeline stages: `identificado → contactado → demo → decisor → propuesta →
negociacion → ganado | perdido | pausado` (identified, contacted, demo, decision
maker, proposal, negotiation, won, lost, paused). "Decision maker" is a stage of
its own because that was the measured bottleneck: conversations that stay with the
technical user.

## Agent memory

Two things are stored, nothing else:

| What | Where | Rule |
|---|---|---|
| **What happened** (meetings, messages, changes) | `interacciones`, `eventos` | Append only; never edited. |
| **What is known** (one fact per idea) | `hechos` | Replaced, never deleted. |

The agent literature talks about four memories: episodic, semantic, procedural and
working. Here they are those two tables seen four ways, not four systems: episodic
is "what happened"; semantic is "what is known"; procedural is the facts whose
subject is the business itself (rules, prices, decisions) plus the plan; and working
memory is not stored: it is the packet that `ver_empresa` or `que_toca_hoy` builds
on the spot.

Each fact carries:

```json
{
  "sujeto": "company id | amara | mercado",
  "tipo": "dolor | objecion | preferencia | precio | decision | competidor | aprendizaje | regla | riesgo | oportunidad",
  "texto": "One idea, understandable without reading the source.",
  "fecha": "2026-12-01",
  "fuente": "which meeting, email or person it came from",
  "confianza": "alta | media | baja",
  "generado_por": "agente | noelia",
  "verificado": {"por": "noelia", "el": "…"},
  "vigente": true,
  "reemplaza": "id of the earlier fact, if this one corrects it"
}
```

- **Provenance is mandatory.** With a source you can go back to the transcript.
  Transcripts contain mishearings and the confidence field reflects that.
- **What the agent writes starts unverified.** A person confirms it with one click;
  what the person writes starts verified.
- **Nothing is deleted: it is replaced.** Prices changed several times in two
  months; what was said to whom matters as much as the current price.

### The graph: Open Knowledge Format

The memory is projected to [OKF v0.2](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md),
Google Cloud's open format for knowledge that agents read and maintain: a directory
of markdown files with YAML frontmatter where the links between files are the edges
of the graph (`app/okf.py`).

```
index.md                 entry point; the agent follows links down (progressive disclosure)
log.md                   log by day
empresas/<id>.md         situation, people, what we know, proposals, history
personas/<name>.md       links to their company
historial/<date>-<id>.md   one meeting or message; links to its companies
amara/{reglas,precios,decisiones,…}.md   procedural memory (type: Playbook)
mercado/…                what is known about the market
plan/plan-90-dias.md     weeks, actions linked to companies, targets
```

| Fact field | OKF field |
|---|---|
| `fuente` | `sources` + a footnote per claim |
| `generado_por` | `generated.by` (`amara-crm-agente/claude`, `human:noelia`, `process:…`) |
| `verificado` | `verified` → *human-reviewed* trust level |
| `vigente: false` | not exported; lost company → `status: deprecated` |

The database remains the source of truth (that is where filtering, counting and
rule-checked writes happen) and the bundle is generated on demand. The agent walks
it with the `memoria_okf(ruta)` tool; the person downloads it as a zip from the
Memory tab, and `scripts/exportar_okf.py` writes it to a folder to version it in git
or hand it to another agent. `datos_demo/okf/` contains an example bundle.

What is missing to close the loop: importing an edited bundle (today it only
exports), `stale_after` for facts that expire (launch prices) and a periodic
consolidation that merges duplicates and flags contradictions.

## Publications: drafted by the agent, approved by a person

Public posts (LinkedIn first) go through the same two doors. The agent drafts with
`guardar_publicacion` and must say where each claim comes from: every source is a
pair of *where it comes from* (a meeting and its date, a fact in memory, own data,
a link) and *what part of the text it supports*. The person reads the text next to
its sources and approves, asks for changes with a note the agent reads back, or
discards.

```
borrador → por-aprobar → aprobada → publicada
               ↑   ↓
              cambios            (descartada from any open state)
```

Rules enforced in `servicio.py`, not left to the prompt:

- No sources, no review: a post cannot enter the queue without at least one.
- Only a person approves or marks as published. The agent's writes are rejected.
- If the agent edits the text of an approved post, it goes back to review.
- Nothing is posted by the system. Publishing is manual and then recorded.

This is the public/private boundary of the whole design in one feature: sources
point into private material (transcripts, client facts), the post is what leaves.
The review screen shows both so a person decides what crosses.

## Experiments: feedback built into the workflow

Improvements to how the company runs are not adopted on faith. Each one is an
experiment with a hypothesis ("if we do X, Y happens"), the number that decides it
and a deadline. It cannot start without a measure and cannot close without the
measured result. The agent logs progress from the CRM's own data; what worked stays
as a rule in memory, what did not is recorded and dropped.

## Goals and the daily list

Goals are not hard-coded. A goal is a record with a target number, a deadline and a
**measure**, which is a small declarative query the rules layer evaluates on read:

```json
{"modo": "cuenta", "de": "interacciones", "donde": {"tipo": ["reunion", "llamada"]}}
{"modo": "cuenta", "de": "propuestas", "donde": {"estado": "aceptada"}, "suma": "monto"}
{"modo": "cuenta", "de": "tareas", "donde": {"hecha": true, "area": "fondos"}}
{"modo": "manual"}
```

The screen offers a few ready-made measures; the agent can write any other with
`guardar_meta`. Tasks carry an optional `area`, so work outside sales (funding,
product) is counted by the same mechanism. One goal is marked as the main one.

`que_toca_hoy` returns a single ranked list. The ranking is also data: the person
reorders or switches off the criteria, picks the tie-break and can pin an item to
the top (`ajustes/prioridades`). Screen and agent read the same order.

## The autonomous loop

Tools alone make an assistant; a loop with a goal makes an agent. The loop runs
outside the server: a scheduled Claude (hourly, on the owner's subscription) with
the prompt in [`agente/ciclo.md`](../agente/ciclo.md).

```
          ┌──────────── every hour ────────────┐
          ▼                                    │
  contexto_agente          observe: goals with their pace, today's ranked list,
          │                what moved, what was already said, notes of past cycles
          ▼
   the model decides       one thing that moves the main goal
          │
          ▼
  CRM tools                act: draft the follow-up as a task, fix a vague next
          │                step, log progress, open an experiment
          ▼
  cerrar_ciclo(nota, aviso)   leave a note for the next cycle; optionally message
          │                   the person on Telegram
          └────────────────────────────────────┘
```

- **The goal is data.** Each goal reports `falta`, `esperado_hoy`, `por_semana` and
  `ritmo` (on track or behind), so the agent reasons about pace, not just lists.
- **Continuity without model memory.** Every cycle ends with a note stored in the
  CRM; the next cycle reads the last ones. The Agent tab shows them to the person.
- **Hard limits live in code** (`app/avisos.py`): messages per day, minimum gap,
  working hours, length. The model may be stricter, never looser. Silence is a
  valid outcome and is recorded too.
- **It prepares, the person sends.** Nothing leaves towards a client.
- **Fallback without a model.** `POST /interno/aviso`, called by any scheduler,
  builds a plain reminder with rules from the same list.

## MCP tools

Read: `que_toca_hoy`, `resumen_pipeline`, `buscar`, `ver_empresa`, `ver_plan`,
`listar_tareas`, `listar_metas`, `listar_publicaciones`, `listar_experimentos`, `buscar_memoria`, `memoria_okf`, `contexto_agente`.

Write: `guardar_empresa`, `mover_etapa`, `guardar_contacto`,
`registrar_interaccion` (its follow-ups become tasks), `guardar_tarea`,
`guardar_propuesta`, `guardar_publicacion` (draft only), `guardar_experimento`, `guardar_meta`, `recordar`, `olvidar`, `cerrar_ciclo`.

Few tools, named with business verbs: the agent does not build queries, it asks for
what a person would ask for.

## Security

- Screen: password and a signed session cookie, `HttpOnly`, `SameSite=Strict`.
- MCP: 256-bit token, in the `Authorization` header or in the path for clients that
  do not send headers. Constant-time comparison.
- Secrets in Secret Manager; a dedicated service account with access only to the
  database and its three secrets.
- Real data is not in the repository: it lives in the database. The repository
  ships made-up data (`datos_demo/`) and the `privado/` folder is ignored.

## What comes next

| Connection | How | Status |
|---|---|---|
| Meetings | The local transcriber already exposes MCP. Flow: new transcript → the agent extracts → `registrar_interaccion` + `recordar`. | Manual; still needs to fire on its own when a recording ends. |
| Email | Claude's mail connector next to the CRM's MCP: follow-up drafts on the cadence; replies get logged. | Next. |
| Proposals | A `preparar_propuesta` tool: takes the company record, the price list and the rules in memory and builds the draft. | Next. |
| LinkedIn posts | The agent drafts with sources; the person approves in the Publications tab and posts by hand. | Done. |
| LinkedIn messages | No messaging API: the agent drafts, the person sends, it gets logged. | Later. |
| Market data | A short report on a prospect's portfolio from our own registrations and imports database. | Later. |
| Daily routine | Scheduled task: `que_toca_hoy` every morning and memory consolidation every week. | Later. |
