const zone = 'Europe/Madrid';
const $ = (id) => document.getElementById(id);
const number = new Intl.NumberFormat('es-ES', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const dayKey = (date) => new Intl.DateTimeFormat('sv-SE', {timeZone: zone, year:'numeric', month:'2-digit', day:'2-digit'}).format(date);
const clock = (date) => new Intl.DateTimeFormat('es-ES', {timeZone:zone, hour:'2-digit', minute:'2-digit', hourCycle:'h23'}).format(date);
let selected = 0, request = 0, loaded = null, tomorrowRequest = 0;
const tomorrowButton = document.querySelector('[data-day="1"]');
function targetDay(offset = selected) {
  const today = dayKey(new Date());
  const midday = new Date(`${today}T12:00:00Z`);
  midday.setUTCDate(midday.getUTCDate() + offset);
  return dayKey(midday);
}
async function read(url) {
  const response = await fetch(url, {cache:'no-cache', signal: AbortSignal.timeout(12000)});
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}
const dayRequests = new Map();
const officialSource = 'https://api.esios.ree.es/archives/70/download_json?locale=es&date=';
function dayBounds(day) {
  // Local midnight precedes the DST transition in Madrid (which happens at 03/02h).
  const midnight = key => {
    const utc = new Date(`${key}T00:00:00Z`);
    const [hour, minute] = clock(utc).split(':').map(Number);
    return +utc - (hour * 60 + minute) * 60000;
  };
  const next = new Date(`${day}T12:00:00Z`);
  next.setUTCDate(next.getUTCDate() + 1);
  const begin = midnight(day), end = midnight(dayKey(next));
  return {begin, end};
}
function officialDay(payload, day) {
  const {begin, end} = dayBounds(day);
  const count = (end - begin) / 3600000;
  const rows = payload.PVPC;
  if (!Array.isArray(rows) || rows.length !== count) throw new Error('Día incompleto');
  const sourceDate = day.split('-').reverse().join('/');
  const hours = rows.map((row, i) => {
    const start = new Date(begin + i * 3600000), finish = new Date(+start + 3600000);
    const expectedHour = count === 25 ? i : Number(clock(start).split(':')[0]);
    const price = typeof row.PCB === 'string' && row.PCB.trim() ? Number(row.PCB.replace(',', '.')) / 1000 : NaN;
    if (row.Dia !== sourceDate || Number(row.Hora?.split('-')[0]) !== expectedHour || !Number.isFinite(price)) {
      throw new Error('Datos oficiales inválidos');
    }
    return {start: start.toISOString(), end: finish.toISOString(), price};
  });
  return {date:day, region:'Península', unit:'EUR/kWh', taxes:false,
    source:officialSource + day, hours, updated:new Date().toISOString()};
}
function readDay(day) {
  // One shared request when the current view and tomorrow check need the same day.
  if (dayRequests.has(day)) return dayRequests.get(day);
  const pending = (async () => {
    try {
      const data = await read(`./datos/${day}.json`);
      const {begin, end} = dayBounds(day);
      if (data.date !== day || data.unit !== 'EUR/kWh' || !Array.isArray(data.hours) || data.hours.length !== (end - begin) / 3600000 ||
          !data.hours.every((h,i) => Number.isFinite(h.price) && +new Date(h.start) === begin + i * 3600000 && +new Date(h.end) === begin + (i + 1) * 3600000)) {
        throw new Error('Datos publicados inválidos');
      }
      return data;
    } catch {
      // Pages stays the primary source; ESIOS rescues a missed scheduled update.
      return officialDay(await read(officialSource + day), day);
    }
  })().finally(() => dayRequests.delete(day));
  dayRequests.set(day, pending);
  return pending;
}
function priceColor(price, min, max) {
  const t = max === min ? 0 : (price - min) / (max - min);
  const stops = [[185,238,208],[239,242,162],[255,186,172]];
  const a = stops[t <= .5 ? 0 : 1], b = stops[t <= .5 ? 1 : 2], mix = t <= .5 ? t * 2 : (t - .5) * 2;
  return `rgb(${a.map((v,i) => Math.round(v + (b[i]-v)*mix)).join(',')})`;
}
function savingIcon(exceptional) {
  const icon = document.createElement('span');
  icon.className = `saving${exceptional ? ' exceptional' : ''}`;
  icon.setAttribute('aria-hidden', 'true');
  icon.title = exceptional ? 'Especialmente barata' : 'Una de las tres horas más baratas';
  icon.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="10" cy="14" r="7"/><path d="M12 11.5c-3-2-6 3-2 5 .7.3 1.4.2 2-.2M6.5 13.5h4M6.5 15h3"/>${exceptional ? '<path d="m18 1 1.2 3.8L23 6l-3.8 1.2L18 11l-1.2-3.8L13 6l3.8-1.2Z"/>' : ''}</svg>`;
  return icon;
}
function setTomorrowAvailable(available) {
  tomorrowButton.setAttribute('aria-disabled', String(!available));
  tomorrowButton.setAttribute('aria-label', available ? 'Mañana' : 'Mañana, aún sin datos');
  tomorrowButton.title = available ? '' : 'Aún sin datos. Se comprueba cada 5 minutos.';
}
async function checkTomorrow() {
  const id = ++tomorrowRequest;
  const day = targetDay(1);
  try {
    await readDay(day);
    if (id === tomorrowRequest && day === targetDay(1)) setTomorrowAvailable(true);
  } catch {
    if (id === tomorrowRequest && day === targetDay(1)) setTomorrowAvailable(false);
  }
}
function render(data) {
  loaded = data;
  const now = Date.now();
  const active = data.hours.find(h => +new Date(h.start) <= now && now < +new Date(h.end));
  const prices = data.hours.map(h => h.price);
  const min = Math.min(...prices), max = Math.max(...prices);
  const cheapest = data.hours.find(h => h.price === min);
  const ranked = [...data.hours].sort((a,b) => a.price - b.price);
  const bargains = new Set(ranked.slice(0,3));
  // A standout must beat the next cheapest hour by both 20% and 2 cts/kWh.
  const exceptional = ranked.length > 1 && ranked[1].price - min >= Math.max(.02, Math.abs(ranked[1].price) * .2) ? ranked[0] : null;
  $('headline').textContent = active ? `Ahora · ${clock(new Date(active.start))}–${clock(new Date(active.end))}` : 'La hora más barata';
  $('headline').classList.add('has-color');
  $('headline').style.setProperty('--price-color', priceColor((active || cheapest).price, min, max));
  $('price').textContent = number.format((active || cheapest).price * 100);
  $('summary').textContent = active ? `Más barata: ${clock(new Date(cheapest.start))} · ${number.format(min * 100)} cts/kWh` : `${clock(new Date(cheapest.start))}–${clock(new Date(cheapest.end))} · ${data.date === targetDay() ? (selected ? 'mañana' : 'hoy') : data.date}`;
  $('date').textContent = new Intl.DateTimeFormat('es-ES', {timeZone:zone, day:'numeric',month:'short'}).format(new Date(`${data.date}T12:00:00Z`));
  const counts = new Map();
  const occurrences = new Map();
  for (const h of data.hours) { const label = clock(new Date(h.start)); counts.set(label, (counts.get(label) || 0) + 1); }
  $('hours').replaceChildren(...data.hours.map(h => {
    const li = document.createElement('li');
    li.className = `hour${h === active ? ' current' : ''}`;
    li.style.backgroundColor = priceColor(h.price, min, max);
    const time = document.createElement('time'); time.dateTime = h.start;
    let label = clock(new Date(h.start));
    if (counts.get(label) > 1) {
      const occurrence = (occurrences.get(label) || 0) + 1;
      occurrences.set(label, occurrence);
      label += occurrence === 1 ? ' A' : ' B';
    }
    time.textContent = label;
    const value = document.createElement('strong'); value.textContent = number.format(h.price * 100);
    li.setAttribute('aria-label', `${label}, ${value.textContent} céntimos por kWh${h === active ? ', hora actual' : ''}${h.price === min ? ', precio mínimo' : ''}${h.price === max ? ', precio máximo' : ''}${bargains.has(h) ? ', una de las tres horas más baratas' : ''}${h === exceptional ? ', especialmente barata' : ''}`);
    if (h === active) li.setAttribute('aria-current','time');
    li.append(time, value);
    if (bargains.has(h)) li.append(savingIcon(h === exceptional));
    return li;
  }));
  const dateLabel = new Intl.DateTimeFormat('es-ES', {timeZone:zone,day:'numeric',month:'short'});
  $('updated').textContent = `Precios del ${dateLabel.format(new Date(`${data.date}T12:00:00Z`))}`;
  $('updated').title = `Descargados: ${new Intl.DateTimeFormat('es-ES', {timeZone:zone,day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}).format(new Date(data.updated))}`;
}
async function load({quiet = false} = {}) {
  const id = ++request;
  const day = targetDay();
  if (!quiet) {
    loaded = null;
    $('status').textContent = 'Cargando precios…';
    $('hours').replaceChildren(); $('price').textContent = '—';
    $('headline').textContent = 'Precio de la luz por horas'; $('summary').textContent = 'Península · sin impuestos';
    $('headline').classList.remove('has-color');
    $('date').textContent = ''; $('updated').textContent = '';
  }
  try {
    const data = await readDay(day);
    if (id !== request) return;
    if (selected === 1) setTomorrowAvailable(true);
    render(data); $('status').textContent = '';
  } catch {
    if (id !== request) return;
    if (selected === 1) {
      setTomorrowAvailable(false);
      $('status').textContent = 'Los precios de mañana aún no están disponibles. Vuelve más tarde.';
      return;
    }
    try {
      const latest = await read('./datos/latest.json');
      if (id !== request) return;
      render(latest);
      $('status').textContent = `Todavía no tenemos los precios de hoy. Mostramos los últimos disponibles (${latest.date}).`;
    } catch { if (id === request) $('status').textContent = 'No se han podido cargar los precios. Comprueba tu conexión y vuelve a intentarlo.'; }
  }
}
document.querySelectorAll('[data-day]').forEach(button => button.addEventListener('click', () => {
  if (button.getAttribute('aria-disabled') === 'true') return;
  selected = Number(button.dataset.day);
  document.querySelectorAll('[data-day]').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
  load();
}));
let lastDay = dayKey(new Date());
setInterval(() => {
  const today = dayKey(new Date());
  if (today !== lastDay) { lastDay = today; setTomorrowAvailable(false); load(); checkTomorrow(); }
  else if (loaded) render(loaded);
}, 30000);
function refresh() {
  if (!document.hidden) { load({quiet: true}); checkTomorrow(); }
}
setInterval(refresh, 5 * 60 * 1000);
document.addEventListener('visibilitychange', refresh);
window.addEventListener('pageshow', event => { if (event.persisted) refresh(); });
window.addEventListener('online', refresh);
setTomorrowAvailable(false);
load();
checkTomorrow();
