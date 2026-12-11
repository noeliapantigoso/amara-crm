/* CRM de Amara Labs — pantalla. Sin dependencias ni paso de compilación. */
'use strict';

const $ = (s, r = document) => r.querySelector(s);
const esc = (t) => String(t ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const E = { datos: null, vista: location.hash.slice(1) || 'hoy', marca: '', vistos: new Set(), nuevos: new Set(), cajon: null, filtros: {} };

const VISTAS = [
  ['hoy', 'Hoy'], ['prioridades', 'Prioridades'], ['metas', 'Metas'], ['pipeline', 'Pipeline'], ['empresas', 'Empresas'], ['plan', 'Plan 90 días'],
  ['propuestas', 'Propuestas'], ['publicaciones', 'Publicaciones'], ['prospectos', 'Prospectos'], null,
  ['experimentos', 'Experimentos'],
  ['memoria', 'Memoria'], ['actividad', 'Actividad'], ['agente', 'Agente y conexión'],
];
const NOMBRE_ETAPA = { identificado: 'Identificado', contactado: 'Contactado', demo: 'Demo', decisor: 'Con decisor', propuesta: 'Propuesta', negociacion: 'Negociación', ganado: 'Ganado', perdido: 'Perdido', pausado: 'En pausa' };
const NOMBRE_SEG = { 'startup-biotech': 'Startup biotech', 'peruana-chica': 'Peruana chica', 'peruana-mediana': 'Peruana mediana', consultor: 'Consultor', 'fabricante-extranjero': 'Fabricante extranjero', multinacional: 'Multinacional', fondo: 'Fondo', distribuidor: 'Distribuidor', otro: 'Otro' };

/* ------------------------------------------------------------------ red */
async function api(ruta, cuerpo) {
  const r = await fetch('/api/' + ruta, cuerpo === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo),
  });
  if (r.status === 401 && ruta !== 'entrar') { mostrarEntrada(); throw new Error('Sesión vencida'); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || 'No se pudo completar');
  return j;
}
async function guardar(ruta, cuerpo, mensaje) {
  try { const r = await api(ruta, cuerpo); await cargar(); if (mensaje) aviso(mensaje); return r; }
  catch (e) { aviso(e.message, 'mal'); return null; }
}
function aviso(texto, clase = '') {
  const d = document.createElement('div');
  d.className = 'aviso ' + clase; d.textContent = texto;
  $('#avisos').append(d); setTimeout(() => d.remove(), 5200);
}

/* --------------------------------------------------------------- fechas */
const hoyISO = () => E.datos?.toca?.hoy || new Date().toISOString().slice(0, 10);
function fecha(iso) {
  if (!iso) return '';
  const [a, m, d] = iso.slice(0, 10).split('-').map(Number);
  return new Date(a, m - 1, d).toLocaleDateString('es-PE', { day: 'numeric', month: 'short' });
}
function hora(ts) {
  const d = new Date(ts);
  const mismo = ts.slice(0, 10) === hoyISO();
  return (mismo ? '' : fecha(ts) + ' ') + d.toLocaleTimeString('es-PE', { hour: '2-digit', minute: '2-digit' });
}
const vencida = (iso) => iso && iso.slice(0, 10) <= hoyISO();
const chipFecha = (iso) => iso ? `<span class="chip ${vencida(iso) ? 'rojo' : ''}">${esc(fecha(iso))}</span>` : '';
const emp = (id) => E.datos.empresas.find((e) => e.id === id);
const enlaceEmp = (id) => { const e = emp(id); return e ? `<button class="lk" data-empresa="${esc(id)}">${esc(e.nombre)}</button>` : ''; };
const chipActor = (a) => `<span class="chip ${a === 'agente' ? 'violeta' : 'verde'}">${a === 'agente' ? 'Agente' : a === 'carga' ? 'Carga' : 'Tú'}</span>`;

/* ---------------------------------------------------------------- carga */
async function cargar() {
  E.datos = await api('estado');
  const ev = E.datos.eventos;
  if (E.vistos.size) ev.forEach((e) => { if (!E.vistos.has(e.id)) { E.nuevos.add(e.id); if (e.empresa_id) E.nuevos.add(e.empresa_id); } });
  ev.forEach((e) => E.vistos.add(e.id));
  E.marca = ev[0]?.ts || '';
  pintar();
  if (E.cajon) abrirEmpresa(E.cajon, true);
  setTimeout(() => E.nuevos.clear(), 3600);
}
async function pulso() {
  if (document.hidden || !E.datos) return;
  try {
    const { marca } = await api('pulso');
    $('#vivo').classList.remove('caido');
    if (marca && marca !== E.marca) {
      const antes = new Set(E.vistos);
      await cargar();
      E.datos.eventos.filter((e) => !antes.has(e.id) && e.actor === 'agente').slice(0, 3).reverse()
        .forEach((e) => aviso('Agente: ' + e.resumen, 'agente'));
    }
  } catch { $('#vivo').classList.add('caido'); }
}

/* -------------------------------------------------------------- pintado */
function pintar() {
  const d = E.datos, t = d.toca;
  const urgentes = t.pasos_vencidos.length + t.tareas_proximas.filter((x) => vencida(x.fecha)).length;
  const cuentas = { hoy: urgentes, pipeline: d.empresas.filter((e) => d.catalogos.etapas.slice(0, 6).includes(e.etapa) && esComercial(e)).length, empresas: d.empresas.length, propuestas: d.propuestas.length, prospectos: d.prospectos.length, publicaciones: d.publicaciones.filter((p) => p.estado === 'por-aprobar').length, memoria: d.hechos.filter((h) => h.vigente !== false).length, experimentos: d.experimentos.filter((x) => x.estado === 'en-curso').length };
  $('#nav').innerHTML = VISTAS.map((v) => v === null ? '<hr>' :
    `<button data-vista="${v[0]}" ${E.vista === v[0] ? 'aria-current="page"' : ''}>${v[1]}${cuentas[v[0]] ? `<span class="cuenta ${['hoy', 'publicaciones'].includes(v[0]) ? 'alerta' : ''}">${cuentas[v[0]]}</span>` : ''}</button>`).join('');
  $('#titulo').textContent = (VISTAS.find((v) => v && v[0] === E.vista) || VISTAS[0])[1];
  const f = { hoy: vHoy, prioridades: vPrioridades, metas: vMetas, pipeline: vPipeline, empresas: vEmpresas, plan: vPlan, propuestas: vPropuestas, publicaciones: vPublicaciones, experimentos: vExperimentos, prospectos: vProspectos, memoria: vMemoria, actividad: vActividad, agente: vAgente }[E.vista] || vHoy;
  const arriba = $('#vista').scrollTop;
  $('#vista').innerHTML = f();
  $('#vista').scrollTop = arriba;
  if (E.vista === 'agente') pintarConexion();
}
const esComercial = (e) => ['prospecto', 'cliente'].includes(e.tipo);

const numero = (n) => Number(n || 0).toLocaleString('es-PE');
const plazo = (g) => g.dias == null ? '' : g.dias < 0 ? `venció hace ${-g.dias} días` : g.dias === 0 ? 'vence hoy' : `quedan ${g.dias} días`;
function metaHTML(g, botones = '') {
  const pct = Math.min(100, Math.round(100 * g.valor / (g.objetivo || 1)));
  return `<div class="meta ${g.principal ? 'principal' : ''} ${g.cumplida ? 'cumplida' : ''}"><b>${numero(g.valor)} <span>/ ${numero(g.objetivo)}</span></b>
    <small>${esc(g.nombre)}</small><div class="progreso"><i style="width:${pct}%"></i></div>
    <small class="tenue">${g.principal ? 'Meta principal · ' : ''}${esc(plazo(g))}${g.ritmo === 'atrasada' ? ` · <span class="chip ambar">atrasada${g.por_semana ? `: ${numero(g.por_semana)} por semana` : ''}</span>` : g.ritmo === 'al día' ? ' · <span class="chip verde">al día</span>' : ''}</small>${botones}</div>`;
}
function metasHTML() {
  const propias = (E.datos.metas || []).filter((g) => !g.archivada);
  if (propias.length) return `<div class="metas">${propias.map((g) => metaHTML(g)).join('')}</div>`;
  const m = E.datos.metricas;
  return `<div class="metas">${m.metas.map((x) => {
    const pct = Math.min(100, Math.round(100 * x.valor / (x.meta || 1)));
    const v = x.clave === 'ingreso' ? 'US$ ' + x.valor.toLocaleString('es-PE') : x.valor;
    return `<div class="meta"><b>${v} <span>/ ${esc(x.meta_texto || x.meta)}</span></b><small>${esc(x.nombre)}</small><div class="progreso"><i style="width:${pct}%"></i></div></div>`;
  }).join('')}</div>`;
}
const queCuenta = (g) => { const m = g.medida || {}, P = E.datos.plantillas_meta;
  if (m.modo !== 'cuenta') return P.manual;
  return (P[g.plantilla] || 'Medida propia del agente') + (m.donde?.area ? `: ${m.donde.area}` : ''); };
function vMetas() {
  const xs = E.datos.metas || [], vivas = xs.filter((g) => !g.archivada), viejas = xs.filter((g) => g.archivada);
  const b = (g, accion, texto) => `<button class="btn chico" data-meta="${esc(g.id)}" data-accion="${accion}">${texto}</button>`;
  const tarjeta = (g) => metaHTML(g, `<small class="tenue">Cuenta: ${esc(queCuenta(g))}${g.desde ? ` · desde ${fecha(g.desde)}` : ''}</small>
    <div class="acciones">${g.medida?.modo === 'manual' ? b(g, 'sumar', '+1') : ''}${g.principal ? '' : b(g, 'principal', 'Hacer principal')}${b(g, 'editar', 'Editar')}${b(g, 'archivar', 'Archivar')}</div>`);
  return `<div class="barra-sec"><p class="tenue">Cada meta dice qué cuenta y hasta cuándo. Las que cuentan datos del CRM se actualizan solas; el agente también puede crearlas y medirlas a su manera.</p>
    <button class="btn primario" id="nueva-meta">+ Meta</button></div>
    ${vivas.length ? `<div class="metas grandes">${vivas.map(tarjeta).join('')}</div>` : '<div class="vacio">Aún no hay metas. Crea la primera o pídele al agente que te proponga las de este mes.</div>'}
    ${viejas.length ? `<h3 class="grupo">Archivadas</h3><div class="metas">${viejas.map((g) => metaHTML(g, `<div class="acciones">${b(g, 'restaurar', 'Restaurar')}</div>`)).join('')}</div>` : ''}`;
}
function modalMeta(g) {
  const P = E.datos.plantillas_meta;
  modal(g ? 'Editar meta' : 'Nueva meta', [
    { n: 'nombre', t: 'Meta', req: true, v: g?.nombre },
    { n: 'objetivo', t: 'Número a alcanzar', tipo: 'number', req: true, v: g?.objetivo ?? 1 },
    { n: 'fecha', t: 'Fecha límite', tipo: 'date', v: g?.fecha },
    { n: 'desde', t: 'Se cuenta desde', tipo: 'date', v: g?.desde || hoyISO() },
    { n: 'plantilla', t: 'Qué cuenta', ops: Object.entries(P), v: g?.plantilla || 'manual' },
    { n: 'area', t: 'Área (solo si cuentas tareas: fondos, producto…)', v: g?.medida?.donde?.area },
  ], (d) => guardar('metas', { ...d, id: g?.id, objetivo: Number(d.objetivo) }, 'Meta guardada'));
}
function tareaLI(t) {
  return `<li class="${t.hecha ? 'hecha' : ''}"><input type="checkbox" data-tarea="${esc(t.id)}" ${t.hecha ? 'checked' : ''} aria-label="Completar">
    <div class="cuerpo">${esc(t.texto)}<div class="fila">${t.empresa_id ? enlaceEmp(t.empresa_id) : ''}${chipFecha(t.fecha)}${t.responsable && t.responsable !== 'amara' ? `<span class="chip">${esc(t.responsable)}</span>` : ''}</div></div></li>`;
}
function eventoHTML(e) {
  return `<div class="ev ${E.nuevos.has(e.id) ? 'nuevo' : ''}"><div class="quien">${chipActor(e.actor)}</div>
    <div class="que">${esc(e.resumen)} ${e.empresa_id && emp(e.empresa_id) ? '· ' + enlaceEmp(e.empresa_id) : ''}</div><time>${esc(hora(e.ts))}</time></div>`;
}

function vHoy() {
  const xs = E.datos.toca.prioridades || [], MAX = 5;
  if (!xs.length) return '<div class="foco"><div class="vacio">Nada urgente hoy. Usa el día para prospectar.</div></div>';
  const item = (x, i) => {
    const marca = x.tipo === 'tarea'
      ? `<input type="checkbox" data-tarea="${esc(x.tarea_id)}" aria-label="Completar">`
      : `<span class="num">${i + 1}</span>`;
    const destino = x.tipo === 'publicaciones' ? 'data-vista="publicaciones"' : x.tipo === 'experimento' ? 'data-vista="experimentos"' : x.empresa_id && emp(x.empresa_id) ? `data-empresa="${esc(x.empresa_id)}"` : '';
    return `<li class="${i === 0 ? 'primero' : ''}">${marca}<div class="cuerpo" ${destino} ${destino ? 'role="button" tabindex="0"' : ''}>
      <div class="que">${esc(x.texto)}</div>
      <div class="tenue">${x.titulo ? `<b>${esc(x.titulo)}</b> · ` : ''}${esc(x.motivo)}</div></div></li>`;
  };
  const mp = (E.datos.metas || []).find((g) => g.principal && !g.archivada);
  return `<div class="foco">${mp ? `<button class="rumbo" data-vista="metas"><b>${esc(mp.nombre)}</b> · ${numero(mp.valor)} de ${numero(mp.objetivo)} · ${esc(plazo(mp))}</button>` : ''}<h2>Lo más importante hoy</h2>
    <ol>${xs.slice(0, MAX).map(item).join('')}</ol>
    ${xs.length > MAX ? `<p class="tenue">Y ${xs.length - MAX} más abajo en la lista. Termina estas primero.</p>` : ''}</div>`;
}

function vPrioridades() {
  const g = E.datos.prioridades, xs = E.datos.toca.prioridades || [];
  const b = (accion, clave, texto, extra = '') => `<button class="btn chico" data-prio="${accion}" data-clave="${esc(clave)}" ${extra}>${texto}</button>`;
  const criterio = (c, i) => { const off = g.apagados.includes(c);
    return `<li class="${off ? 'apagado' : ''}"><span class="num">${off ? '–' : g.orden.filter((x) => !g.apagados.includes(x)).indexOf(c) + 1}</span>
      <div class="cuerpo">${esc(g.criterios[c])} <span class="chip">${xs.filter((x) => x.grupo === c).length}</span></div>
      ${b('subir', c, '↑', i === 0 ? 'disabled' : '')}${b('bajar', c, '↓', i === g.orden.length - 1 ? 'disabled' : '')}${b('alternar', c, off ? 'Incluir' : 'Quitar')}</li>`; };
  const item = (x, i) => `${i === 5 ? '<li class="corte">Hasta aquí se ve en Hoy</li>' : ''}<li class="${x.fijada ? 'fijada' : ''}"><span class="num">${i + 1}</span>
    <div class="cuerpo"><div class="que">${esc(x.texto)}</div>
      <div class="tenue">${x.titulo ? `<b>${esc(x.titulo)}</b> · ` : ''}${esc(x.motivo)} · <i>${x.fijada ? 'Fijada por ti' : esc(g.criterios[x.grupo])}</i></div></div>
    ${b('fijar', x.clave, x.fijada ? 'Soltar' : 'Fijar arriba')}</li>`;
  return `<div class="prio">
    <div class="tarjeta"><h3>Qué va primero</h3>
      <p class="tenue">Sube o baja cada criterio. Lo que quites no aparece en Hoy.</p>
      <ol class="orden">${g.orden.map(criterio).join('')}</ol>
      <p class="tenue">Dentro de un mismo criterio, primero:
        ${Object.entries(g.desempates).map(([k, v]) => `<button class="btn chico ${g.desempate === k ? 'activo' : ''}" data-prio="desempate" data-clave="${k}">${esc(v)}</button>`).join(' ')}</p></div>
    <div class="tarjeta"><h3>Tu lista completa <span class="chip">${xs.length}</span></h3>
      <p class="tenue">Así queda ordenada con lo de arriba. Si algo debería ir primero, fíjalo.</p>
      ${xs.length ? `<ol class="orden">${xs.map(item).join('')}</ol>` : '<div class="vacio">No hay nada pendiente con estos criterios.</div>'}</div>
  </div>`;
}

function tarjetaK(e) {
  return `<div class="kt ${E.nuevos.has(e.id) ? 'nuevo' : ''}" draggable="true" data-empresa="${esc(e.id)}" tabindex="0" role="button">
    <strong>${esc(e.nombre)}</strong>
    ${e.proximo_paso ? `<p>${esc(e.proximo_paso)}</p>` : '<p class="tenue">Sin próximo paso</p>'}
    <div class="pie"><span class="chip">${esc(NOMBRE_SEG[e.segmento] || e.segmento || '')}</span>${chipFecha(e.fecha_proximo_paso)}${e.monto_estimado ? `<span class="chip verde">${esc(e.moneda || 'US$')} ${Number(e.monto_estimado).toLocaleString('es-PE')}</span>` : ''}</div></div>`;
}
function vPipeline() {
  const et = E.datos.catalogos.etapas, seg = E.filtros.seg || '';
  const lista = E.datos.empresas.filter((e) => esComercial(e) && (!seg || e.segmento === seg));
  const col = (k) => { const xs = lista.filter((e) => (e.etapa || 'identificado') === k).sort((a, b) => (a.fecha_proximo_paso || '9').localeCompare(b.fecha_proximo_paso || '9'));
    return `<div class="col" data-etapa="${k}"><h4>${NOMBRE_ETAPA[k]} <span>${xs.length}</span></h4>${xs.map(tarjetaK).join('')}</div>`; };
  return `<div class="filtros"><select id="f-seg" aria-label="Segmento"><option value="">Todos los segmentos</option>${E.datos.catalogos.segmentos.map((s) => `<option value="${s}" ${seg === s ? 'selected' : ''}>${NOMBRE_SEG[s]}</option>`).join('')}</select>
    <span class="tenue">Arrastra una tarjeta para cambiarla de etapa.</span></div>
    <div class="tablero">${et.slice(0, 6).map(col).join('')}</div>
    <div class="tablero cerradas">${et.slice(6).map(col).join('')}</div>`;
}

function vEmpresas() {
  const q = (E.filtros.q || '').toLowerCase(), tipo = E.filtros.tipo || '';
  const xs = E.datos.empresas.filter((e) => (!tipo || e.tipo === tipo) && (!q || (e.nombre + ' ' + (e.descripcion || '')).toLowerCase().includes(q)))
    .sort((a, b) => (b.ultima_interaccion || '').localeCompare(a.ultima_interaccion || '') || a.nombre.localeCompare(b.nombre));
  const tipos = [...new Set(E.datos.empresas.map((e) => e.tipo))].sort();
  return `<div class="filtros"><input id="f-q" placeholder="Filtrar…" value="${esc(E.filtros.q || '')}" aria-label="Filtrar">
    <select id="f-tipo" aria-label="Tipo"><option value="">Todos los tipos</option>${tipos.map((t) => `<option ${tipo === t ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select></div>
  <table><thead><tr><th>Empresa</th><th>Tipo</th><th>Etapa</th><th>Próximo paso</th><th>Último contacto</th></tr></thead><tbody>
  ${xs.map((e) => `<tr class="clic ${E.nuevos.has(e.id) ? 'nuevo' : ''}" data-empresa="${esc(e.id)}"><td><b>${esc(e.nombre)}</b><div class="tenue">${esc(e.pais || '')}${e.segmento && e.segmento !== 'otro' ? ' · ' + esc(NOMBRE_SEG[e.segmento]) : ''}</div></td>
    <td><span class="chip">${esc(e.tipo)}</span></td><td><span class="chip verde">${esc(NOMBRE_ETAPA[e.etapa] || '')}</span></td>
    <td>${esc(e.proximo_paso || '')} ${chipFecha(e.fecha_proximo_paso)}</td><td>${esc(fecha(e.ultima_interaccion))}</td></tr>`).join('')}
  </tbody></table>`;
}

function vPlan() {
  const p = E.datos.plan, m = E.datos.metricas, h = hoyISO();
  if (!p.semanas) return '<div class="vacio">Aún no hay un plan cargado.</div>';
  const tareas = E.datos.tareas.filter((t) => t.semana_plan);
  const semana = (s) => {
    const ts = tareas.filter((t) => t.semana_plan === s.n).sort((a, b) => (a.orden || 0) - (b.orden || 0));
    const hechas = ts.filter((t) => t.hecha).length, actual = s.desde <= h && h <= s.hasta;
    return `<details class="semana ${actual ? 'actual' : s.hasta < h ? 'pasada' : ''}" ${actual || E.filtros['s' + s.n] ? 'open' : ''} data-semana="${s.n}">
      <summary><span class="num">S${s.n}</span><span class="foco">${esc(s.foco)}</span><span class="tenue">${esc(fecha(s.desde))} – ${esc(fecha(s.hasta))}</span><span class="chip ${ts.length && hechas === ts.length ? 'verde' : ''}">${hechas}/${ts.length}</span></summary>
      <div class="dentro"><ul class="lista">${ts.map(tareaLI).join('')}</ul>
        <div class="entregable"><b>Entregable:</b> ${esc(s.entregable)}</div>
        ${s.decision ? `<div class="entregable" style="background:var(--violeta-f)"><b>Punto de decisión:</b> ${esc(s.decision)}</div>` : ''}
        <form class="agregar" data-agregar="${s.n}"><input name="texto" placeholder="Agregar acción a la semana ${s.n}…" required aria-label="Nueva acción"><button class="btn">Agregar</button></form></div></details>`;
  };
  const lista = (t, xs) => xs?.length ? `<div class="tarjeta"><h3>${t}</h3><ul class="lista">${xs.map((x) => `<li><div class="cuerpo">${esc(x)}</div></li>`).join('')}</ul></div>` : '';
  return `${metasHTML()}
  <div class="rejilla dos">
    <div><p class="tenue" style="margin-top:0">${esc(p.resumen || '')} Acciones: ${m.acciones.hechas} de ${m.acciones.total}. Los números de arriba salen del CRM: suben solos al registrar contactos, llamadas y propuestas.</p>
      ${p.semanas.map(semana).join('')}</div>
    <div class="rejilla" style="align-self:start">
      ${p.precios?.length ? `<div class="tarjeta"><h3>Lista de precios</h3><table><tbody>${p.precios.map((x) => `<tr><td><b>${esc(x.producto)}</b><div class="tenue">${esc(x.incluye)}</div></td><td style="white-space:nowrap">${esc(x.precio)}</td></tr>`).join('')}</tbody></table></div>` : ''}
      ${p.oferta?.length ? lista('Oferta para startups biotech', p.oferta) : ''}
      ${p.cadencia?.length ? `<div class="tarjeta"><h3>Cadencia después de la demo</h3><table><tbody>${p.cadencia.map((x) => `<tr><td style="white-space:nowrap"><b>Día ${esc(x.dia)}</b></td><td>${esc(x.que)}<div class="tenue">${esc(x.canal)} · ${esc(x.objetivo)}</div></td></tr>`).join('')}</tbody></table></div>` : ''}
      ${lista('No se toca aunque algo se atrase', p.intocables)}
      ${lista('Reglas', p.reglas)}
      ${lista('Segmentos, en orden', p.segmentos)}
    </div>
  </div>`;
}

function vPropuestas() {
  const xs = [...E.datos.propuestas].sort((a, b) => (b.fecha || '').localeCompare(a.fecha || ''));
  const color = { enviada: 'ambar', aceptada: 'verde', rechazada: 'rojo', 'sin-respuesta': 'rojo' };
  if (!xs.length) return '<div class="vacio">Sin propuestas registradas.</div>';
  return `<table><thead><tr><th>Fecha</th><th>Empresa</th><th>Propuesta</th><th>Monto</th><th>Estado</th></tr></thead><tbody>
  ${xs.map((p) => `<tr><td style="white-space:nowrap">${esc(fecha(p.fecha))}</td><td>${enlaceEmp(p.empresa_id)}</td>
    <td><b>${esc(p.titulo || '')}</b><div class="tenue">${esc(p.modalidad || '')}</div><div>${esc(p.resumen || '')}</div></td>
    <td style="white-space:nowrap">${p.monto ? esc((p.moneda || 'USD') + ' ' + Number(p.monto).toLocaleString('es-PE')) : '—'}</td>
    <td><select data-propuesta="${esc(p.id)}" aria-label="Estado">${['borrador', 'enviada', 'aceptada', 'rechazada', 'sin-respuesta'].map((s) => `<option ${p.estado === s ? 'selected' : ''}>${s}</option>`).join('')}</select>
    <span class="chip ${color[p.estado] || ''}">${esc(p.estado)}</span></td></tr>`).join('')}</tbody></table>`;
}

const NOMBRE_PUB = { borrador: 'Borrador', 'por-aprobar': 'Por aprobar', cambios: 'Cambios pedidos', aprobada: 'Aprobada', publicada: 'Publicada', descartada: 'Descartada' };
const COLOR_PUB = { 'por-aprobar': 'ambar', cambios: 'rojo', aprobada: 'verde', publicada: 'verde' };
const NOMBRE_CANAL = { linkedin: 'LinkedIn', blog: 'Blog', boletin: 'Boletín', otro: 'Otro' };
const pub = (id) => E.datos.publicaciones.find((p) => p.id === id);
function publicacionHTML(p) {
  const b = (accion, texto, clase = '') => `<button class="btn chico ${clase}" data-pub="${esc(p.id)}" data-accion="${accion}">${texto}</button>`;
  const abierta = !['publicada', 'descartada'].includes(p.estado);
  return `<article class="tarjeta pub ${p.estado}">
    <div class="fila"><span class="chip ${COLOR_PUB[p.estado] || ''}">${NOMBRE_PUB[p.estado] || esc(p.estado)}</span><span class="chip">${esc(NOMBRE_CANAL[p.canal] || p.canal)}</span>${chipActor(p.creado_por)}
      ${p.semana_plan ? `<span class="chip">Semana ${esc(p.semana_plan)} del plan</span>` : ''}${p.fecha_programada ? `<span class="chip">Para el ${esc(fecha(p.fecha_programada))}</span>` : ''}
      <span class="tenue" style="margin-left:auto">${p.texto.length.toLocaleString('es-PE')} caracteres</span></div>
    ${p.titulo ? `<h3>${esc(p.titulo)}</h3>` : ''}
    <div class="pub-texto" id="pub-${esc(p.id)}">${esc(p.texto)}</div>
    <div class="pub-fuentes"><b>De dónde sale</b>${p.fuentes?.length ? `<ul>${p.fuentes.map((f) => `<li><span class="mono">${esc(f.de)}</span>${f.aporta ? `<div class="tenue">${esc(f.aporta)}</div>` : ''}</li>`).join('')}</ul>` : '<div class="tenue">Sin fuentes: no se puede pedir aprobación así.</div>'}</div>
    ${p.nota_revision ? `<div class="entregable"><b>Tu nota:</b> ${esc(p.nota_revision)}</div>` : ''}
    ${p.aprobado ? `<div class="tenue">Aprobada el ${esc(fecha(p.aprobado.el))}${p.publicado_el ? ' · publicada el ' + esc(fecha(p.publicado_el)) : ''}${p.url ? ` · <a href="${esc(/^https?:\/\//.test(p.url) ? p.url : 'https://' + p.url)}" target="_blank" rel="noopener noreferrer">ver</a>` : ''}</div>` : ''}
    <div class="fila pub-acciones">${p.estado === 'aprobada' ? b('publicada', 'Ya la publiqué', 'primario') : abierta ? b('aprobar', 'Aprobar', 'primario') : ''}
      ${abierta ? b('cambios', 'Pedir cambios') + b('editar', 'Editar') : ''}<button class="btn chico" data-copiar="pub-${esc(p.id)}">Copiar texto</button>
      ${abierta ? b('descartar', 'Descartar') : ''}</div></article>`;
}
function vPublicaciones() {
  const f = E.filtros.pe || '';
  const orden = ['por-aprobar', 'cambios', 'aprobada', 'borrador', 'publicada', 'descartada'];
  const xs = E.datos.publicaciones.filter((p) => f ? p.estado === f : p.estado !== 'descartada')
    .sort((a, b) => orden.indexOf(a.estado) - orden.indexOf(b.estado));
  return `<div class="filtros"><select id="f-pe" aria-label="Estado"><option value="">Todas menos descartadas</option>${E.datos.catalogos.estados_publicacion.map((s) => `<option value="${s}" ${f === s ? 'selected' : ''}>${NOMBRE_PUB[s]}</option>`).join('')}</select>
    <button class="btn" id="nueva-pub">+ Publicación</button>
    <span class="tenue">El agente redacta y dice de dónde sacó cada cosa. Nada se publica solo: tú apruebas, publicas y lo marcas aquí.</span></div>
  <div class="rejilla pubs">${xs.map(publicacionHTML).join('') || '<div class="vacio">Sin publicaciones. Pídele al agente: «prepárame la publicación de LinkedIn de esta semana».</div>'}</div>`;
}
const fuentesATexto = (fs) => (fs || []).map((f) => f.de + (f.aporta ? ' | ' + f.aporta : '')).join('\n');
const textoAFuentes = (t) => (t || '').split('\n').map((l) => l.trim()).filter(Boolean).map((l) => { const [de, ...r] = l.split('|'); return { de: de.trim(), aporta: r.join('|').trim() }; });
function modalPublicacion(p) {
  modal(p ? 'Editar publicación' : 'Nueva publicación', [
    { n: 'titulo', t: 'Título interno (no se publica)', v: p?.titulo },
    { n: 'canal', t: 'Canal', ops: E.datos.catalogos.canales.map((c) => [c, NOMBRE_CANAL[c]]), v: p?.canal || 'linkedin' },
    { n: 'texto', t: 'Texto', tipo: 'area', filas: 10, req: true, v: p?.texto },
    { n: 'fuentes', t: 'De dónde sale (una fuente por línea; opcional: « | qué aporta»)', tipo: 'area', filas: 3, v: fuentesATexto(p?.fuentes) },
    { n: 'fecha_programada', t: 'Fecha prevista', tipo: 'date', v: p?.fecha_programada },
  ], (d) => guardar('publicaciones', { ...d, id: p?.id, fuentes: textoAFuentes(d.fuentes), fecha_programada: d.fecha_programada || '' }, 'Guardada'));
}

const NOMBRE_EXP = { 'por-probar': 'Por probar', 'en-curso': 'En curso', funciono: 'Funcionó', 'no-funciono': 'No funcionó', descartado: 'Descartado' };
const COLOR_EXP = { 'en-curso': 'ambar', funciono: 'verde', 'no-funciono': 'rojo' };
const expe = (id) => E.datos.experimentos.find((x) => x.id === id);
function experimentoHTML(x) {
  const b = (accion, texto, clase = '') => `<button class="btn chico ${clase}" data-exp="${esc(x.id)}" data-accion="${accion}">${texto}</button>`;
  const campo = (t, v) => v ? `<div><b>${t}</b> ${esc(v)}</div>` : '';
  return `<article class="tarjeta pub ${x.estado === 'en-curso' ? 'por-aprobar' : ''}">
    <div class="fila"><span class="chip ${COLOR_EXP[x.estado] || ''}">${NOMBRE_EXP[x.estado]}</span>${chipActor(x.creado_por)}
      ${x.estado === 'en-curso' ? `<span class="chip ${vencida(x.fin) ? 'rojo' : ''}">Hasta el ${esc(fecha(x.fin))}</span>` : `<span class="chip">${esc(x.duracion_dias)} días</span>`}
      ${x.origen ? `<span class="tenue" style="margin-left:auto">${esc(x.origen)}</span>` : ''}</div>
    <h3>${esc(x.titulo)}</h3>
    ${campo('Hipótesis:', x.hipotesis)}${campo('Qué hacemos:', x.que_hacer)}${campo('Cómo se mide:', x.medida)}
    ${x.avances?.length ? `<div class="pub-fuentes"><b>Avances</b><ul>${x.avances.map((a) => `<li><span class="tenue">${esc(fecha(a.fecha))}</span> ${esc(a.nota)}</li>`).join('')}</ul></div>` : ''}
    ${x.resultado ? `<div class="entregable"><b>Resultado:</b> ${esc(x.resultado)}</div>` : ''}
    <div class="fila pub-acciones">${x.estado === 'por-probar' ? b('empezar', 'Empezar', 'primario') : ''}
      ${x.estado === 'en-curso' ? b('avance', 'Anotar avance', 'primario') + b('cerrar', 'Cerrar con resultado') : ''}
      ${b('editar', 'Editar')}${['por-probar', 'en-curso'].includes(x.estado) ? b('descartar', 'Descartar') : ''}</div></article>`;
}
function vExperimentos() {
  const xs = E.datos.experimentos, grupo = (t, es) => { const g = xs.filter((x) => es.includes(x.estado));
    return g.length ? `<h3 class="grupo">${t} <span class="chip">${g.length}</span></h3><div class="rejilla pubs">${g.map(experimentoHTML).join('')}</div>` : ''; };
  return `<div class="filtros"><button class="btn" id="nuevo-exp">+ Experimento</button>
    <span class="tenue">Cosas que deberíamos implementar, probadas de a una: hipótesis, medida y plazo. Lo que funciona se queda; lo que no, se anota y se suelta.</span></div>
    ${grupo('En curso', ['en-curso']) + grupo('Por probar', ['por-probar']) + grupo('Cerrados', ['funciono', 'no-funciono']) || '<div class="vacio">Sin experimentos.</div>'}`;
}
function modalExperimento(x) {
  modal(x ? 'Editar experimento' : 'Nuevo experimento', [
    { n: 'titulo', t: 'Título', req: true, v: x?.titulo },
    { n: 'hipotesis', t: 'Hipótesis («si hacemos X, pasa Y»)', tipo: 'area', filas: 2, req: true, v: x?.hipotesis },
    { n: 'que_hacer', t: 'Qué hacemos, en concreto', tipo: 'area', filas: 3, v: x?.que_hacer },
    { n: 'medida', t: 'Cómo se mide (el número que lo decide)', tipo: 'area', filas: 2, v: x?.medida },
    { n: 'duracion_dias', t: 'Duración en días', tipo: 'number', v: x?.duracion_dias || 14 },
    { n: 'origen', t: 'De dónde salió la idea', v: x?.origen },
  ], (d) => guardar('experimentos', { ...d, id: x?.id, duracion_dias: Number(d.duracion_dias) || 14 }, 'Guardado'));
}

function vProspectos() {
  const q = (E.filtros.pq || '').toLowerCase();
  const xs = E.datos.prospectos.filter((p) => !q || JSON.stringify(p).toLowerCase().includes(q)).sort((a, b) => (a.prioridad || 99) - (b.prioridad || 99) || (b.registros || 0) - (a.registros || 0));
  return `<div class="filtros"><input id="f-pq" placeholder="Filtrar prospectos…" value="${esc(E.filtros.pq || '')}" aria-label="Filtrar">
    <span class="tenue">Lista de espera: aún no son parte del pipeline. «Pasar al pipeline» crea la empresa en Identificado.</span></div>
  <table><thead><tr><th>Prospecto</th><th>Lista</th><th>Contacto</th><th>Notas</th><th></th></tr></thead><tbody>
  ${xs.slice(0, 300).map((p) => `<tr><td><b>${esc(p.nombre)}</b><div class="tenue">${esc(p.pais || '')}${p.registros ? ' · ' + p.registros + ' registros' : ''}</div></td>
    <td><span class="chip">${esc(p.lista || '')}</span></td>
    <td>${esc(p.correo || '')}<div class="tenue">${esc((p.personas || []).slice(0, 2).map((x) => x.nombre + (x.cargo ? ' (' + x.cargo + ')' : '')).join('; '))}</div></td>
    <td>${esc((p.notas || '').slice(0, 220))}</td>
    <td>${emp(p.id) ? enlaceEmp(p.id) : `<button class="btn chico" data-promover="${esc(p.id)}">Pasar al pipeline</button>`}</td></tr>`).join('')}</tbody></table>`;
}

function hechoHTML(h, conSujeto) {
  return `<div class="hecho"><div class="fila"><span class="chip violeta">${esc(h.tipo)}</span>${conSujeto ? (emp(h.sujeto) ? enlaceEmp(h.sujeto) : `<span class="chip">${esc(h.sujeto)}</span>`) : ''}
    <span class="tenue">${esc(fecha(h.fecha))} · confianza ${esc(h.confianza || 'media')}</span>
    ${h.verificado ? '<span class="chip verde" title="Confirmado por una persona">Confirmado</span>' : `<button class="btn chico" data-verificar="${esc(h.id)}" style="margin-left:auto" title="Lo revisé y es correcto">Confirmar</button>`}
    <button class="btn chico" data-olvidar="${esc(h.id)}" ${h.verificado ? 'style="margin-left:auto"' : ''} title="Marcar como no vigente">Ya no vale</button></div>
    <div>${esc(h.texto)}</div>${h.fuente ? `<div class="tenue mono">${esc(h.fuente)}</div>` : ''}</div>`;
}
function vMemoria() {
  const f = E.filtros, q = (f.mq || '').toLowerCase();
  const xs = E.datos.hechos.filter((h) => h.vigente !== false && (!f.mt || h.tipo === f.mt) && (!f.ms || h.sujeto === f.ms) && (!q || h.texto.toLowerCase().includes(q)))
    .sort((a, b) => (b.fecha || '').localeCompare(a.fecha || ''));
  const sujetos = [...new Set(E.datos.hechos.map((h) => h.sujeto))].sort();
  return `<div class="filtros"><input id="f-mq" placeholder="Buscar en la memoria…" value="${esc(f.mq || '')}" aria-label="Buscar">
    <select id="f-mt" aria-label="Tipo"><option value="">Todos los tipos</option>${E.datos.catalogos.tipos_hecho.map((t) => `<option ${f.mt === t ? 'selected' : ''}>${t}</option>`).join('')}</select>
    <select id="f-ms" aria-label="Sujeto"><option value="">Todos los sujetos</option>${sujetos.map((s) => `<option value="${esc(s)}" ${f.ms === s ? 'selected' : ''}>${esc(emp(s)?.nombre || s)}</option>`).join('')}</select>
    <button class="btn" id="nuevo-hecho">+ Hecho</button><a class="btn" href="/api/okf.zip" title="La memoria como archivos markdown enlazados (Open Knowledge Format)">Descargar OKF</a><span class="tenue">${xs.length} hechos vigentes</span></div>
  <div class="tarjeta">${xs.slice(0, 250).map((h) => hechoHTML(h, true)).join('') || '<div class="vacio">Nada con ese filtro.</div>'}</div>`;
}

function vActividad() {
  const a = E.filtros.actor || '';
  const xs = E.datos.eventos.filter((e) => !a || e.actor === a);
  return `<div class="filtros"><select id="f-actor" aria-label="Autor"><option value="">Todos</option><option value="agente" ${a === 'agente' ? 'selected' : ''}>Solo el agente</option><option value="noelia" ${a === 'noelia' ? 'selected' : ''}>Solo yo</option></select>
    <span class="tenue">Cada cambio queda firmado. Lo que hace el agente por MCP aparece aquí en segundos, en violeta.</span></div>
  <div class="tarjeta">${xs.map(eventoHTML).join('') || '<div class="vacio">Sin movimientos.</div>'}</div>`;
}

function vAgente() {
  return `<div class="rejilla dos"><div class="rejilla">
    <div class="tarjeta"><h3>Conectar Claude a este CRM</h3>
      <p>El CRM no gasta en modelos: quien piensa es Claude con tu propia cuenta, y entra por MCP. Todo lo que haga queda en Actividad.</p>
      <div id="conexion" class="tenue">Cargando…</div></div>
    <div class="tarjeta"><h3>Qué pedirle</h3><ul class="lista">
      ${['«¿Qué toca hoy?»', '«Acabo de hablar con [empresa]: [lo que pasó]. Regístralo, deja los pendientes y mueve la etapa.»', '«Lee la última transcripción de reuniones y cárgala al CRM.»', '«Prepárame el mensaje de la semana para las startups que faltan contactar.»', '«¿Qué sabemos de [empresa] antes de la reunión?»', '«Prepárame la publicación de LinkedIn de esta semana y dime de dónde sale cada dato.»', '«¿Cómo vamos contra el plan de 90 días?»'].map((x) => `<li><div class="cuerpo">${esc(x)}</div></li>`).join('')}</ul></div>
  </div>
  <div class="rejilla" style="align-self:start"><div class="tarjeta"><h3>Ciclos del agente <span class="chip">${(E.datos.ciclos || []).length}</span></h3>
    <p class="tenue">Cada vez que el agente corre solo deja aquí qué vio, qué decidió y si te escribió.</p>
    ${(E.datos.ciclos || []).map((c) => `<div class="ciclo"><small class="tenue">${esc(hora(c.ts))}</small><div>${esc(c.nota)}</div>${c.aviso ? `<div class="dicho">${esc(c.aviso)}</div>` : `<small class="tenue">${esc(c.no_enviado ? 'Quiso escribir y no pudo: ' + c.no_enviado : 'No te escribió.')}</small>`}</div>`).join('') || '<div class="vacio">Todavía no ha corrido ningún ciclo.</div>'}</div>
  <div class="tarjeta"><h3>Conexiones</h3><ul class="lista">
    ${[['CRM por MCP', 'Activo', 'verde', 'Leer y escribir empresas, reuniones, tareas, plan y memoria.'],
      ['Transcriptor de reuniones', 'Activo en tu Mac', 'verde', 'El MCP «reuniones» ya está en Claude Code: el agente lee la transcripción y la registra aquí.'],
      ['Correo (Gmail)', 'Siguiente', 'ambar', 'Con el conector de Gmail de Claude: borradores de seguimiento y registro de respuestas. Sin envío automático.'],
      ['Propuestas comerciales', 'Siguiente', 'ambar', 'Generar la propuesta con la lista de precios y las reglas guardadas en Memoria.'],
      ['Publicaciones de LinkedIn', 'Activo', 'verde', 'El agente redacta con sus fuentes; tú apruebas en la pestaña Publicaciones y publicas a mano.'],
      ['Mensajes de LinkedIn', 'Después', '', 'Sin API oficial para mensajes: el agente redacta, tú envías, y se registra.'],
      ['Datos de mercado (SENASA × SUNAT)', 'Después', '', 'Mini-informe del portafolio de cada prospecto desde la base propia.']]
      .map(([n, e, c, d]) => `<li><div class="cuerpo"><b>${n}</b> <span class="chip ${c}">${e}</span><div class="tenue">${d}</div></div></li>`).join('')}</ul></div></div></div>`;
}
async function pintarConexion() {
  try {
    const c = await api('conexion');
    const cmd = c.token ? `claude mcp add --transport http --scope user amara-crm ${c.url} --header "Authorization: Bearer ${c.token}"` : `claude mcp add --transport http --scope user amara-crm ${c.url}`;
    const caja = $('#conexion'); if (!caja) return;
    caja.classList.remove('tenue');
    caja.innerHTML = `<b>Claude Code</b> (pega esto en tu terminal, una sola vez):<pre class="codigo" id="cmd-cc">${esc(cmd)}</pre><button class="btn chico" data-copiar="cmd-cc">Copiar</button>
      <p style="margin-top:14px"><b>claude.ai</b> (web, escritorio o celular): Configuración → Conectores → Agregar conector personalizado, y pega esta dirección:</p>
      <pre class="codigo" id="cmd-web">${esc(c.url_con_token)}</pre><button class="btn chico" data-copiar="cmd-web">Copiar</button>
      <p class="tenue" style="margin-top:12px">Esa dirección lleva la llave: no la compartas ni la subas a un repositorio.</p>`;
  } catch { /* la sesión venció: ya se muestra la entrada */ }
}

/* ---------------------------------------------------------------- cajón */
async function abrirEmpresa(id, silencioso) {
  let f;
  try { f = await api('empresas/' + encodeURIComponent(id)); } catch (e) { if (!silencioso) aviso(e.message, 'mal'); return; }
  const foco = document.activeElement?.name;
  E.cajon = id;
  const e = f.empresa, c = E.datos.catalogos;
  const op = (xs, v, n = (x) => x) => xs.map((x) => `<option value="${esc(x)}" ${x === v ? 'selected' : ''}>${esc(n(x))}</option>`).join('');
  $('#cajon').innerHTML = `<header><button class="cerrar" data-cerrar aria-label="Cerrar">×</button><h2>${esc(e.nombre)}</h2>
      <div class="fila" style="margin-top:6px"><span class="chip">${esc(e.tipo)}</span><span class="chip verde">${esc(NOMBRE_ETAPA[e.etapa])}</span>${e.pais ? `<span class="chip">${esc(e.pais)}</span>` : ''}${e.web ? `<a href="${esc(/^https?:\/\//.test(e.web) ? e.web : 'https://' + e.web)}" target="_blank" rel="noopener noreferrer">${esc(e.web)}</a>` : ''}</div></header>
  <div class="contenido">
    ${e.descripcion ? `<div>${esc(e.descripcion)}</div>` : ''}
    <form class="tarjeta" id="form-empresa"><h3>Seguimiento <button class="btn chico primario">Guardar</button></h3><div class="campos">
      <div><label>Etapa</label><select name="etapa">${op(c.etapas, e.etapa, (x) => NOMBRE_ETAPA[x])}</select></div>
      <div><label>Segmento</label><select name="segmento">${op(c.segmentos, e.segmento, (x) => NOMBRE_SEG[x])}</select></div>
      <div class="ancho"><label>Próximo paso</label><input name="proximo_paso" value="${esc(e.proximo_paso || '')}"></div>
      <div><label>Fecha del próximo paso</label><input type="date" name="fecha_proximo_paso" value="${esc(e.fecha_proximo_paso || '')}"></div>
      <div><label>Tipo</label><select name="tipo">${op(['prospecto', 'cliente', 'aliado', 'proveedor', 'inversor', 'institucion', 'competidor', 'otro'], e.tipo)}</select></div>
      <div><label>Monto estimado</label><input type="number" step="any" name="monto_estimado" value="${esc(e.monto_estimado ?? '')}"></div>
      <div><label>Moneda</label><select name="moneda">${op(['USD', 'PEN'], e.moneda || 'USD')}</select></div>
      <div class="ancho"><label>Notas</label><textarea name="notas">${esc(e.notas || '')}</textarea></div></div></form>
    <div class="tarjeta"><h3>Personas <button class="btn chico" data-nuevo-contacto>+ Persona</button></h3>
      ${f.contactos.length ? `<ul class="lista">${f.contactos.map((p) => `<li><div class="cuerpo"><b>${esc(p.nombre)}</b> ${p.es_decisor ? '<span class="chip verde">Decide</span>' : ''} <span class="tenue">${esc(p.cargo || '')}</span>
        <div>${[p.email, p.telefono, p.linkedin].filter(Boolean).map(esc).join(' · ')}</div>${p.notas ? `<div class="tenue">${esc(p.notas)}</div>` : ''}</div></li>`).join('')}</ul>` : '<div class="vacio">Sin personas registradas.</div>'}</div>
    <div class="tarjeta"><h3>Tareas <button class="btn chico" data-nueva-tarea>+ Tarea</button></h3>
      ${f.tareas.length ? `<ul class="lista">${f.tareas.map(tareaLI).join('')}</ul>` : '<div class="vacio">Sin tareas.</div>'}</div>
    ${f.propuestas.length ? `<div class="tarjeta"><h3>Propuestas</h3><ul class="lista">${f.propuestas.map((p) => `<li><div class="cuerpo"><b>${esc(p.titulo || '')}</b> <span class="chip">${esc(p.estado)}</span> <span class="tenue">${esc(fecha(p.fecha))}</span><div>${esc(p.resumen || '')}</div></div></li>`).join('')}</ul></div>` : ''}
    <div class="tarjeta"><h3>Historial <button class="btn chico" data-registrar>+ Registrar</button></h3>
      ${f.interacciones.length ? `<div class="linea-t">${f.interacciones.map((i) => `<article><h4>${esc(i.titulo)}</h4><div class="tenue">${esc(fecha(i.fecha))} · ${esc(i.tipo)}${i.participantes?.length ? ' · ' + esc(i.participantes.join(', ')) : ''}</div>
        <p>${esc(i.resumen)}</p>${i.acuerdos?.length ? `<b>Acuerdos</b><ul>${i.acuerdos.map((a) => `<li>${esc(a)}</li>`).join('')}</ul>` : ''}${i.fuente ? `<div class="tenue mono">${esc(i.fuente)}</div>` : ''}</article>`).join('')}</div>` : '<div class="vacio">Sin historial.</div>'}</div>
    <div class="tarjeta"><h3>Lo que la memoria sabe <button class="btn chico" data-nuevo-hecho>+ Hecho</button></h3>
      ${f.hechos.length ? f.hechos.map((h) => hechoHTML(h, false)).join('') : '<div class="vacio">Sin hechos guardados.</div>'}</div>
  </div>`;
  $('#cajon').hidden = false; $('#velo').hidden = false;
  if (silencioso && foco) $(`#cajon [name="${foco}"]`)?.focus();
}
function cerrarCajon() { E.cajon = null; $('#cajon').hidden = true; $('#velo').hidden = true; }

/* ---------------------------------------------------------------- modal */
function modal(titulo, campos, alGuardar) {
  const m = $('#modal');
  m.innerHTML = `<form><h2>${esc(titulo)}</h2>${campos.map((c) => `<div><label for="m-${c.n}">${esc(c.t)}</label>${
    c.tipo === 'area' ? `<textarea id="m-${c.n}" name="${c.n}" ${c.req ? 'required' : ''} rows="${c.filas || 4}">${esc(c.v || '')}</textarea>` :
    c.ops ? `<select id="m-${c.n}" name="${c.n}">${c.ops.map((o) => { const [v, n] = Array.isArray(o) ? o : [o, o]; return `<option value="${esc(v)}" ${v === c.v ? 'selected' : ''}>${esc(n)}</option>`; }).join('')}</select>` :
    `<input id="m-${c.n}" name="${c.n}" type="${c.tipo || 'text'}" value="${esc(c.v || '')}" ${c.req ? 'required' : ''}>`}</div>`).join('')}
    <div class="pie"><button type="button" class="btn" data-cancelar>Cancelar</button><button class="btn primario">Guardar</button></div></form>`;
  m.hidden = false;
  m.querySelector('input,textarea,select')?.focus();
  m.querySelector('form').onsubmit = async (ev) => {
    ev.preventDefault();
    const datos = Object.fromEntries([...new FormData(ev.target)].map(([k, v]) => [k, v === '' ? null : v]));
    m.hidden = true; await alGuardar(datos);
  };
}
const opcionesEmpresa = () => [['', '— Ninguna —'], ...E.datos.empresas.map((e) => [e.id, e.nombre]).sort((a, b) => a[1].localeCompare(b[1]))];
function modalRegistrar(empresaId) {
  modal('Registrar lo que pasó', [
    { n: 'empresa', t: 'Empresa', ops: opcionesEmpresa(), v: empresaId || '' },
    { n: 'tipo', t: 'Tipo', ops: E.datos.catalogos.tipos_interaccion, v: 'llamada' },
    { n: 'fecha', t: 'Fecha', tipo: 'date', v: hoyISO() },
    { n: 'titulo', t: 'Título', req: true },
    { n: 'resumen', t: 'Qué pasó', tipo: 'area', filas: 5 },
    { n: 'pendientes', t: 'Pendientes (uno por línea; se vuelven tareas)', tipo: 'area', filas: 3 },
  ], (d) => guardar('interacciones', { tipo: d.tipo, fecha: d.fecha, titulo: d.titulo, resumen: d.resumen || '', empresa_ids: d.empresa ? [d.empresa] : ['amara'],
    pendientes: (d.pendientes || '').split('\n').map((x) => x.trim()).filter(Boolean).map((texto) => ({ texto })) }, 'Registrado'));
}
function modalHecho(sujeto) {
  modal('Guardar en la memoria', [
    { n: 'sujeto', t: 'Sobre', ops: [['amara', 'Amara Labs (reglas y decisiones)'], ['mercado', 'El mercado'], ...opcionesEmpresa().slice(1)], v: sujeto || 'amara' },
    { n: 'tipo', t: 'Tipo', ops: E.datos.catalogos.tipos_hecho, v: 'aprendizaje' },
    { n: 'texto', t: 'Hecho (una sola idea, entendible sin contexto)', tipo: 'area', req: true },
  ], (d) => guardar('hechos', { ...d, confianza: 'alta', fuente: 'Noelia' }, 'Guardado en la memoria'));
}

/* -------------------------------------------------------------- eventos */
document.addEventListener('click', async (ev) => {
  const t = ev.target.closest('[data-vista],[data-pub],#nueva-pub,[data-exp],#nuevo-exp,[data-prio],[data-meta],#nueva-meta,[data-empresa],[data-cerrar],[data-cancelar],[data-promover],[data-olvidar],[data-verificar],[data-copiar],[data-nuevo-contacto],[data-nueva-tarea],[data-registrar],[data-nuevo-hecho],#nueva-empresa,#nueva-nota,#nuevo-hecho,#salir,#velo');
  if (!ev.target.closest('.buscador')) $('#resultados').hidden = true;
  if (!t || ev.target.matches('input[type=checkbox]')) return;
  const d = t.dataset;
  if (d.vista) { E.vista = d.vista; location.hash = d.vista; cerrarCajon(); pintar(); $('#vista').scrollTop = 0; }
  else if (d.pub) { const p = pub(d.pub), decidir = (x, m) => guardar(`publicaciones/${p.id}/decidir`, x, m);
    if (d.accion === 'aprobar') decidir({ decision: 'aprobar' }, 'Aprobada');
    else if (d.accion === 'descartar') decidir({ decision: 'descartar' }, 'Descartada');
    else if (d.accion === 'editar') modalPublicacion(p);
    else if (d.accion === 'cambios') modal('Pedir cambios', [{ n: 'nota', t: 'Qué hay que cambiar (el agente lo lee)', tipo: 'area', req: true }], (x) => decidir({ decision: 'cambios', nota: x.nota }, 'Cambios pedidos'));
    else if (d.accion === 'publicada') modal('Marcar como publicada', [{ n: 'url', t: 'Enlace a la publicación (opcional)' }], (x) => decidir({ decision: 'publicada', url: x.url }, 'Marcada como publicada')); }
  else if (t.id === 'nueva-pub') modalPublicacion();
  else if (d.exp) { const x = expe(d.exp), g = (c, m) => guardar('experimentos', { id: x.id, ...c }, m);
    if (d.accion === 'empezar') g({ estado: 'en-curso' }, 'Experimento en curso');
    else if (d.accion === 'descartar') g({ estado: 'descartado' }, 'Descartado');
    else if (d.accion === 'editar') modalExperimento(x);
    else if (d.accion === 'avance') modal('Anotar avance', [{ n: 'avance', t: 'Qué pasó y qué número llevas', tipo: 'area', req: true }], (r) => g(r, 'Avance anotado'));
    else if (d.accion === 'cerrar') modal('Cerrar experimento', [{ n: 'estado', t: '¿Funcionó?', ops: [['funciono', 'Funcionó: se queda'], ['no-funciono', 'No funcionó: se suelta']] }, { n: 'resultado', t: 'Resultado medido y qué aprendimos', tipo: 'area', req: true }], (r) => g(r, 'Experimento cerrado')); }
  else if (t.id === 'nuevo-exp') modalExperimento();
  else if (d.meta) { const g = E.datos.metas.find((x) => x.id === d.meta), m = (c, msg) => guardar('metas', { id: g.id, ...c }, msg);
    if (d.accion === 'sumar') m({ sumar: 1 }, 'Sumado');
    else if (d.accion === 'principal') m({ principal: true }, 'Es la meta principal');
    else if (d.accion === 'archivar') m({ archivada: true }, 'Archivada');
    else if (d.accion === 'restaurar') m({ archivada: false }, 'Restaurada');
    else if (d.accion === 'editar') modalMeta(g); }
  else if (t.id === 'nueva-meta') modalMeta();
  else if (d.prio) { const g = E.datos.prioridades, c = d.clave, manda = (x) => guardar('prioridades', x);
    if (d.prio === 'subir' || d.prio === 'bajar') { const o = [...g.orden], i = o.indexOf(c), j = i + (d.prio === 'subir' ? -1 : 1);
      if (j >= 0 && j < o.length) { [o[i], o[j]] = [o[j], o[i]]; manda({ orden: o }); } }
    else if (d.prio === 'alternar') manda({ apagados: g.apagados.includes(c) ? g.apagados.filter((x) => x !== c) : [...g.apagados, c] });
    else if (d.prio === 'desempate') manda({ desempate: c });
    else if (d.prio === 'fijar') manda({ fijadas: g.fijadas.includes(c) ? g.fijadas.filter((x) => x !== c) : [...g.fijadas, c] }); }
  else if (d.empresa) { $('#resultados').hidden = true; abrirEmpresa(d.empresa); }
  else if ('cerrar' in d || t.id === 'velo') cerrarCajon();
  else if ('cancelar' in d) $('#modal').hidden = true;
  else if (d.promover) { const p = E.datos.prospectos.find((x) => x.id === d.promover);
    const r = await guardar('empresas', { id: p.id, nombre: p.nombre, pais: p.pais, web: p.web, segmento: p.segmento || 'otro', descripcion: p.descripcion || null, notas: p.notas }, 'En el pipeline');
    if (r) for (const x of p.personas || []) await api('contactos', { nombre: x.nombre, cargo: x.cargo, empresa_id: p.id, email: null }); if (r) { await cargar(); abrirEmpresa(p.id); } }
  else if (d.verificar) guardar(`hechos/${d.verificar}/verificar`, {}, 'Confirmado');
  else if (d.olvidar) guardar(`hechos/${d.olvidar}/olvidar`, {}, 'Marcado como no vigente');
  else if (d.copiar) { await navigator.clipboard.writeText($('#' + d.copiar).textContent); aviso('Copiado'); }
  else if ('nuevoContacto' in d) modal('Nueva persona', [{ n: 'nombre', t: 'Nombre', req: true }, { n: 'cargo', t: 'Cargo' }, { n: 'email', t: 'Correo', tipo: 'email' }, { n: 'telefono', t: 'Teléfono' }, { n: 'linkedin', t: 'LinkedIn' }, { n: 'es_decisor', t: '¿Decide la compra?', ops: [['', 'No'], ['1', 'Sí']] }, { n: 'notas', t: 'Notas', tipo: 'area', filas: 2 }],
    (x) => guardar('contactos', { ...x, es_decisor: !!x.es_decisor, empresa_id: E.cajon }, 'Persona agregada'));
  else if ('nuevaTarea' in d) modal('Nueva tarea', [{ n: 'texto', t: 'Qué hay que hacer', req: true }, { n: 'fecha', t: 'Fecha', tipo: 'date' }], (x) => guardar('tareas', { ...x, empresa_id: E.cajon }, 'Tarea creada'));
  else if ('registrar' in d) modalRegistrar(E.cajon);
  else if ('nuevoHecho' in d) modalHecho(E.cajon);
  else if (t.id === 'nuevo-hecho') modalHecho();
  else if (t.id === 'nueva-nota') modalRegistrar(E.cajon);
  else if (t.id === 'nueva-empresa') modal('Nueva empresa', [{ n: 'nombre', t: 'Nombre', req: true }, { n: 'tipo', t: 'Tipo', ops: ['prospecto', 'cliente', 'aliado', 'proveedor', 'inversor', 'otro'] }, { n: 'segmento', t: 'Segmento', ops: E.datos.catalogos.segmentos.map((s) => [s, NOMBRE_SEG[s]]), v: 'startup-biotech' }, { n: 'pais', t: 'País' }, { n: 'web', t: 'Web' }, { n: 'descripcion', t: 'Quiénes son y por qué importan', tipo: 'area', filas: 3 }, { n: 'proximo_paso', t: 'Próximo paso' }, { n: 'fecha_proximo_paso', t: 'Fecha', tipo: 'date' }],
    async (x) => { const r = await guardar('empresas', x, 'Empresa creada'); if (r) abrirEmpresa(r.id); });
  else if (t.id === 'salir') { await api('salir', {}); location.reload(); }
});
document.addEventListener('keydown', (ev) => {
  if (ev.key === 'Escape') { if (!$('#modal').hidden) $('#modal').hidden = true; else cerrarCajon(); }
  if (ev.key === 'Enter' && ev.target.matches('.kt')) abrirEmpresa(ev.target.dataset.empresa);
});
document.addEventListener('change', (ev) => {
  const t = ev.target;
  if (t.dataset.tarea) guardar('tareas', { id: t.dataset.tarea, hecha: t.checked });
  else if (t.dataset.propuesta) guardar('propuestas', { id: t.dataset.propuesta, estado: t.value }, 'Propuesta actualizada');
  else if (t.id?.startsWith('f-') && t.tagName === 'SELECT') { E.filtros[{ 'f-seg': 'seg', 'f-tipo': 'tipo', 'f-mt': 'mt', 'f-ms': 'ms', 'f-actor': 'actor', 'f-pe': 'pe' }[t.id]] = t.value; pintar(); }
});
document.addEventListener('input', (ev) => {
  const t = ev.target, k = { 'f-q': 'q', 'f-pq': 'pq', 'f-mq': 'mq' }[t.id];
  if (k) { E.filtros[k] = t.value; const pos = t.selectionStart; pintar(); const n = $('#' + t.id); n.focus(); n.setSelectionRange(pos, pos); }
});
document.addEventListener('toggle', (ev) => { const s = ev.target.dataset?.semana; if (s) E.filtros['s' + s] = ev.target.open; }, true);
document.addEventListener('submit', (ev) => {
  const f = ev.target;
  if (f.id === 'form-empresa') { ev.preventDefault(); const d = Object.fromEntries(new FormData(f));
    guardar('empresas', { id: E.cajon, ...d, monto_estimado: d.monto_estimado === '' ? null : Number(d.monto_estimado), fecha_proximo_paso: d.fecha_proximo_paso || '' }, 'Guardado'); }
  else if (f.dataset.agregar) { ev.preventDefault(); const n = Number(f.dataset.agregar); E.filtros['s' + n] = true;
    guardar('tareas', { texto: f.texto.value, semana_plan: n, orden: Date.now() }, 'Acción agregada'); }
});
/* arrastrar en el pipeline */
document.addEventListener('dragstart', (ev) => { const k = ev.target.closest?.('.kt'); if (k) ev.dataTransfer.setData('text/plain', k.dataset.empresa); });
document.addEventListener('dragover', (ev) => { const c = ev.target.closest?.('.col'); if (c) { ev.preventDefault(); c.classList.add('sobre'); } });
document.addEventListener('dragleave', (ev) => ev.target.closest?.('.col')?.classList.remove('sobre'));
document.addEventListener('drop', (ev) => { const c = ev.target.closest?.('.col'); if (!c) return; ev.preventDefault(); c.classList.remove('sobre');
  const id = ev.dataTransfer.getData('text/plain'), e = emp(id);
  if (e && e.etapa !== c.dataset.etapa) guardar('empresas', { id, etapa: c.dataset.etapa }, `${e.nombre} → ${NOMBRE_ETAPA[c.dataset.etapa]}`); });
/* buscador */
let espera;
$('#buscar').addEventListener('input', (ev) => {
  clearTimeout(espera); const q = ev.target.value.trim(), caja = $('#resultados');
  if (q.length < 2) { caja.hidden = true; return; }
  espera = setTimeout(async () => {
    const xs = await api('buscar?q=' + encodeURIComponent(q)).catch(() => []);
    const nombres = { empresas: 'Empresa', contactos: 'Persona', interacciones: 'Historial', propuestas: 'Propuesta', prospectos: 'Prospecto' };
    caja.innerHTML = xs.length ? xs.map((x) => `<button ${x.empresa_id && emp(x.empresa_id) ? `data-empresa="${esc(x.empresa_id)}"` : 'data-vista="prospectos"'}><span class="chip">${nombres[x.coleccion]}</span> <b>${esc(x.titulo)}</b><small>${esc(x.extracto)}</small></button>`).join('') : '<div class="vacio">Sin resultados</div>';
    caja.hidden = false;
  }, 220);
});
window.addEventListener('hashchange', () => { const v = location.hash.slice(1); if (v && v !== E.vista) { E.vista = v; pintar(); } });

/* --------------------------------------------------------------- inicio */
function mostrarEntrada() { $('#app').hidden = true; $('#entrada').hidden = false; $('#clave').focus(); }
$('#form-entrada').addEventListener('submit', async (ev) => {
  ev.preventDefault(); $('#entrada-error').textContent = '';
  try { await api('entrar', { clave: $('#clave').value }); $('#clave').value = ''; iniciar(); }
  catch (e) { $('#entrada-error').textContent = e.message; }
});
async function iniciar() {
  const s = await api('sesion');
  if (!s.dentro) return mostrarEntrada();
  $('#entrada').hidden = true; $('#app').hidden = false;
  await cargar();
}
iniciar();
setInterval(pulso, 6000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) pulso(); });
