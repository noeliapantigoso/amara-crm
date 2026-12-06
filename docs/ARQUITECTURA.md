# Arquitectura: un CRM que opera un agente

## La idea

Un CRM clásico es una base de datos que alguien tiene que llenar. Este es una base
de datos con dos puertas: una pantalla para la persona y un servidor MCP para un
agente. El agente escribe lo que pasa (reuniones, cambios de etapa, pendientes),
recuerda lo que aprende y prepara el siguiente paso. La persona ve cada movimiento
en vivo y decide.

```
                 ┌──────────────────────────── Claude ────────────────────────────┐
                 │  (Claude Code o claude.ai, con la cuenta de la usuaria)        │
                 │                                                                │
  transcriptor ──┤  MCP reuniones      MCP correo       MCP CRM  ◄── este repo     │
  de reuniones   │  (local)            (conector)       (HTTP)                    │
                 └───────────────────────────────────────┬────────────────────────┘
                                                         │ herramientas
   Pantalla (navegador) ──── API HTTP ───┐               │
                                         ▼               ▼
                                  ┌──────────────────────────────┐
                                  │  servicio.py — reglas del CRM │  cada escritura deja
                                  │  (una sola implementación)    │  un evento firmado
                                  └──────────────┬───────────────┘
                                                 ▼
                                  Firestore (nube propia) o JSON local
```

Decisiones:

1. **El servidor no llama a ningún modelo.** El razonamiento lo pone Claude desde la
   cuenta de quien lo usa, por MCP. El CRM cuesta lo que cuesta un servicio web
   pequeño que se apaga cuando nadie lo usa, y los datos no salen de la nube propia
   hacia un proveedor de modelos por una integración escondida.
2. **Una sola capa de reglas.** La pantalla y el agente pasan por las mismas
   funciones (`app/servicio.py`). No hay nada que el agente pueda hacer y la persona
   no, ni al revés.
3. **Todo queda firmado.** Cada escritura genera un evento con autor (`noelia` o
   `agente`). La pestaña Actividad los muestra en vivo; lo del agente, en otro color.
4. **Nada sale sin una persona.** El agente escribe dentro del CRM con libertad
   (es reversible y queda a la vista). Lo que va hacia afuera —un correo, un mensaje,
   una propuesta— se prepara como borrador y se convierte en tarea.

## Modelo de datos

| Colección | Qué guarda |
|---|---|
| `empresas` | Cuenta: tipo, segmento, etapa, próximo paso con fecha, monto. |
| `contactos` | Personas, con su rol en la decisión. |
| `interacciones` | Reuniones, llamadas, correos, mensajes, notas. Resumen, acuerdos, pendientes. |
| `tareas` | Pendientes. Las acciones del plan de 90 días son tareas con `semana_plan`. |
| `propuestas` | Qué se ofreció, a qué precio, en qué estado. |
| `hechos` | La memoria (ver abajo). |
| `plan` | Semanas, metas, precios, cadencia y reglas del plan comercial. |
| `prospectos` | Lista de espera: aún no entran al pipeline. |
| `eventos` | Bitácora de cambios, con autor. |

El plan y el CRM comparten objetos: una acción del plan es una tarea, puede colgar
de una empresa, y las metas del plan se calculan con los datos del CRM (empresas
contactadas del segmento, llamadas registradas, propuestas enviadas, ventas).
Marcar una acción o registrar una llamada mueve los números del plan sin doble
digitación.

Etapas del pipeline: `identificado → contactado → demo → decisor → propuesta →
negociacion → ganado | perdido | pausado`. «Decisor» es una etapa propia porque el
cuello de botella medido fue ese: conversaciones que se quedan en el usuario técnico.

## Memoria del agente

Se guardan dos cosas, nada más:

| Qué | Dónde | Regla |
|---|---|---|
| **Lo que pasó** (reuniones, mensajes, cambios) | `interacciones`, `eventos` | Solo se agrega; no se edita. |
| **Lo que se sabe** (un hecho por idea) | `hechos` | Se reemplaza, no se borra. |

La literatura de agentes habla de cuatro memorias: episódica, semántica,
procedimental y de trabajo. Aquí son esas dos tablas vistas de cuatro maneras, no
cuatro sistemas: la episódica es «lo que pasó»; la semántica es «lo que se sabe»;
la procedimental son los hechos cuyo sujeto es el propio negocio (reglas, precios,
decisiones) más el plan; y la de trabajo no se guarda: es el paquete que
`ver_empresa` o `que_toca_hoy` arma en el momento.

Cada hecho lleva:

```json
{
  "sujeto": "id-de-empresa | amara | mercado",
  "tipo": "dolor | objecion | preferencia | precio | decision | competidor | aprendizaje | regla | riesgo | oportunidad",
  "texto": "Una idea, entendible sin leer la fuente.",
  "fecha": "2026-12-01",
  "fuente": "de qué reunión, correo o persona salió",
  "confianza": "alta | media | baja",
  "generado_por": "agente | noelia",
  "verificado": {"por": "noelia", "el": "…"},
  "vigente": true,
  "reemplaza": "id del hecho anterior, si lo corrige"
}
```

- **Procedencia obligatoria.** Con fuente se puede volver a la transcripción. Las
  transcripciones tienen errores de oído y la confianza lo refleja.
- **Lo del agente nace sin verificar.** Una persona lo confirma con un clic; lo que
  escribe la persona nace verificado.
- **No se borra: se reemplaza.** Los precios cambiaron varias veces en dos meses;
  qué se le dijo a quién importa tanto como el precio vigente.

### El grafo: Open Knowledge Format

La memoria se proyecta a [OKF v0.2](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md),
el formato abierto de Google Cloud para conocimiento que leen y mantienen agentes:
un directorio de markdown con frontmatter YAML donde los enlaces entre archivos
son las aristas del grafo (`app/okf.py`).

```
index.md                 entrada; el agente baja por enlaces (divulgación progresiva)
log.md                   bitácora por día
empresas/<id>.md         situación, personas, lo que sabemos, propuestas, historial
personas/<nombre>.md     enlaza a su empresa
historial/<fecha>-<id>.md  una reunión o mensaje; enlaza a sus empresas
amara/{reglas,precios,decisiones,…}.md   memoria procedimental (type: Playbook)
mercado/…                lo que se sabe del mercado
plan/plan-90-dias.md     semanas, acciones enlazadas a empresas, metas
```

| Campo del hecho | Campo de OKF |
|---|---|
| `fuente` | `sources` + nota al pie por afirmación |
| `generado_por` | `generated.by` (`amara-crm-agente/claude`, `human:noelia`, `process:…`) |
| `verificado` | `verified` → nivel de confianza *human-reviewed* |
| `vigente: false` | no se exporta; empresa perdida → `status: deprecated` |

La base sigue siendo la fuente de verdad (ahí se filtra, se cuenta y se escribe con
reglas) y el bundle se genera a pedido. El agente lo recorre con la herramienta
`memoria_okf(ruta)`; la persona lo descarga como zip desde la pestaña Memoria, y
`scripts/exportar_okf.py` lo escribe a una carpeta para versionarlo en git o
dárselo a otro agente. `datos_demo/okf/` trae un bundle de ejemplo.

Lo que falta para que sea un ciclo completo: importar un bundle editado (hoy solo se
exporta), `stale_after` para hechos que caducan (precios de lanzamiento) y una
consolidación periódica que fusione duplicados y marque contradicciones.

## Herramientas MCP

Lectura: `que_toca_hoy`, `resumen_pipeline`, `buscar`, `ver_empresa`, `ver_plan`,
`listar_tareas`, `buscar_memoria`, `memoria_okf`.

Escritura: `guardar_empresa`, `mover_etapa`, `guardar_contacto`,
`registrar_interaccion` (sus pendientes se vuelven tareas), `guardar_tarea`,
`guardar_propuesta`, `recordar`, `olvidar`.

Pocas herramientas y con verbos de negocio: el agente no arma consultas, pide lo
que una persona pediría.

## Seguridad

- Pantalla: clave y cookie de sesión firmada, `HttpOnly`, `SameSite=Strict`.
- MCP: token de 256 bits, por cabecera `Authorization` o en la ruta para clientes
  que no mandan cabeceras. Comparación en tiempo constante.
- Secretos en Secret Manager; cuenta de servicio propia con permiso solo a la base
  y a sus tres secretos.
- Los datos reales no están en el repositorio: viven en la base. El repositorio
  trae datos inventados (`datos_demo/`) y la carpeta `privado/` está ignorada.

## Lo que sigue

| Conexión | Cómo | Estado |
|---|---|---|
| Reuniones | El transcriptor local ya expone MCP. Flujo: transcripción nueva → el agente extrae → `registrar_interaccion` + `recordar`. | Manual; falta dispararlo solo al terminar una grabación. |
| Correo | Conector de correo de Claude junto al MCP del CRM: borradores de seguimiento según la cadencia; las respuestas se registran. | Siguiente. |
| Propuestas | Herramienta `preparar_propuesta`: toma la ficha, la lista de precios y las reglas de la memoria y arma el borrador. | Siguiente. |
| LinkedIn | Sin API de mensajes: el agente redacta, la persona envía, se registra. | Después. |
| Datos de mercado | Mini-informe del portafolio de un prospecto desde la base propia de registros e importaciones. | Después. |
| Rutina diaria | Tarea programada: `que_toca_hoy` cada mañana y consolidación de memoria cada semana. | Después. |
