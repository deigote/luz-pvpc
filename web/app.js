const zone = 'Europe/Madrid';
const $ = (id) => document.getElementById(id);
const number = new Intl.NumberFormat('es-ES', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const dayKey = (date) => new Intl.DateTimeFormat('sv-SE', {timeZone: zone, year:'numeric', month:'2-digit', day:'2-digit'}).format(date);
const clock = (date) => new Intl.DateTimeFormat('es-ES', {timeZone:zone, hour:'2-digit', minute:'2-digit', hourCycle:'h23'}).format(date);
let selected = 0, request = 0, loaded = null;
function targetDay() {
  const today = dayKey(new Date());
  const midday = new Date(`${today}T12:00:00Z`);
  midday.setUTCDate(midday.getUTCDate() + selected);
  return dayKey(midday);
}
async function read(url) {
  const response = await fetch(url, {cache:'no-cache'});
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}
function render(data) {
  loaded = data;
  const now = Date.now();
  const active = data.hours.find(h => +new Date(h.start) <= now && now < +new Date(h.end));
  const prices = data.hours.map(h => h.price);
  const min = Math.min(...prices), max = Math.max(...prices);
  const cheapest = data.hours.find(h => h.price === min);
  $('headline').textContent = active ? `Ahora · ${clock(new Date(active.start))}–${clock(new Date(active.end))}` : 'La hora más barata';
  $('price').textContent = number.format((active || cheapest).price * 100);
  $('summary').textContent = active ? `Más barata: ${clock(new Date(cheapest.start))} · ${number.format(min * 100)} cts/kWh` : `${clock(new Date(cheapest.start))}–${clock(new Date(cheapest.end))} · ${data.date === targetDay() ? (selected ? 'mañana' : 'hoy') : data.date}`;
  $('date').textContent = new Intl.DateTimeFormat('es-ES', {timeZone:zone, day:'numeric',month:'short'}).format(new Date(`${data.date}T12:00:00Z`));
  const counts = new Map();
  for (const h of data.hours) { const label = clock(new Date(h.start)); counts.set(label, (counts.get(label) || 0) + 1); }
  $('hours').replaceChildren(...data.hours.map(h => {
    const li = document.createElement('li');
    li.className = `hour${h === active ? ' current' : ''}`;
    const t = max === min ? 0 : (h.price - min) / (max - min);
    const stops = [[185,238,208],[239,242,162],[255,186,172]];
    const a = stops[t <= .5 ? 0 : 1], b = stops[t <= .5 ? 1 : 2], mix = t <= .5 ? t * 2 : (t - .5) * 2;
    li.style.backgroundColor = `rgb(${a.map((v,i) => Math.round(v + (b[i]-v)*mix)).join(',')})`;
    const time = document.createElement('time'); time.dateTime = h.start;
    let label = clock(new Date(h.start));
    if (counts.get(label) > 1) label += h.start.endsWith('+02:00') ? ' A' : ' B';
    time.textContent = label;
    const value = document.createElement('strong'); value.textContent = number.format(h.price * 100);
    li.setAttribute('aria-label', `${label}, ${value.textContent} céntimos por kWh${h === active ? ', hora actual' : ''}${h.price === min ? ', precio mínimo' : ''}${h.price === max ? ', precio máximo' : ''}`);
    if (h === active) li.setAttribute('aria-current','time');
    li.append(time, value); return li;
  }));
  $('updated').textContent = `Datos: ${new Intl.DateTimeFormat('es-ES', {timeZone:zone,day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}).format(new Date(data.updated))}`;
}
async function load() {
  const id = ++request;
  loaded = null;
  const day = targetDay();
  $('status').textContent = 'Cargando precios…';
  $('hours').replaceChildren(); $('price').textContent = '—';
  $('headline').textContent = 'Precio de la luz por horas'; $('summary').textContent = 'Península · sin impuestos';
  $('date').textContent = ''; $('updated').textContent = '';
  try {
    const data = await read(`./datos/${day}.json`);
    if (id !== request) return;
    render(data); $('status').textContent = '';
  } catch {
    if (id !== request) return;
    if (selected === 1) {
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
  selected = Number(button.dataset.day);
  document.querySelectorAll('[data-day]').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
  load();
}));
let lastDay = dayKey(new Date());
setInterval(() => {
  const today = dayKey(new Date());
  if (today !== lastDay) { lastDay = today; load(); }
  else if (loaded) render(loaded);
}, 30000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) load(); });
load();
