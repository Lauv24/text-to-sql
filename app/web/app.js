'use strict';
const $ = s => document.querySelector(s);
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
// Everything from the model or the database goes through esc() before it reaches the page.
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ESC[c]);

/* ---------- formatting ---------- */
// The database holds Brazilian reais (R$). Amounts are converted to rupees here, for display only.
let money = null;
const currency = fetch('/api/currency').then(r => r.json()).then(c => { money = c; });
function fmt(v, unit = '') {
  if (v === null || v === undefined) return 'none';
  if (typeof v === 'boolean') return v ? 'yes' : 'no';
  if (typeof v !== 'number') return String(v);
  if (unit === 'R$') v *= money.rate;
  const digits = unit === 'R$' ? (Math.abs(v) >= 1000 ? [0, 0] : [2, 2]) : [0, 2];  // whole rupees above 1,000, paise below
  const n = v.toLocaleString('en-IN', { minimumFractionDigits: digits[0], maximumFractionDigits: digits[1] });
  return unit === '%' ? `${n}%` : unit === 'R$' ? `₹${n}` : unit === 'days' ? `${n} days` : n;
}
// A cell of a column that mixes money with other figures carries its own unit.
const cell = (c, unit) => c && typeof c === 'object' ? (c.unit === '?' ? `${fmt(c.value)} (reais if money)` : fmt(c.value, c.unit)) : typeof c === 'string' ? label(c) : fmt(c, unit);
const label = s => /^[0-9a-f]{32}$/.test(s) ? s.slice(0, 8) + '…' : /^[a-z0-9]+(_[a-z0-9]+)+$/.test(s) ? s.replace(/_/g, ' ') : s;
const KEYWORDS = /\b(SELECT|FROM|WHERE|GROUP BY|ORDER BY|HAVING|LIMIT|JOIN|LEFT|INNER|CROSS|ON|USING|WITH|AS|AND|OR|NOT|IN|IS|NULL|CASE|WHEN|THEN|ELSE|END|DISTINCT|FILTER|OVER|PARTITION BY|QUALIFY|BETWEEN|UNION|ALL|DESC|ASC|CAST|INTERVAL|DATE|TIMESTAMP|EXTRACT|NULLS|FIRST|LAST)\b/g;
function sqlHtml(sql) {
  // Split out quoted text first, so a keyword inside quotes is not coloured.
  return sql.split(/('(?:[^']|'')*')/).map((part, i) => i % 2 ? `<em>${esc(part)}</em>` : esc(part).replace(KEYWORDS, '<i>$1</i>')).join('');
}
const pre = sql => `<pre tabindex="0">${sqlHtml(sql)}</pre>`;

/* ---------- table map ---------- */
const NODES = {
  customers: [8, 10, 'customer_unique_id'], orders: [138, 92, 'order_id'], payments: [268, 10, 'payment_value'],
  reviews: [268, 92, 'review_score'], order_items: [138, 182, 'price'], products: [8, 262, 'product_id'],
  sellers: [268, 262, 'seller_id'], category_names: [8, 338, 'english name'], geolocation: [268, 338, 'zip_code_prefix']
};
const EDGES = [['customers', 'orders'], ['payments', 'orders'], ['reviews', 'orders'], ['orders', 'order_items'], ['order_items', 'products'], ['order_items', 'sellers'], ['products', 'category_names'], ['sellers', 'geolocation']];
function drawMap(used) {
  const mid = k => [NODES[k][0] + 62, NODES[k][1] + 23];
  $('#map').innerHTML = EDGES.map(([a, b]) => {
    const [x1, y1] = mid(a), [x2, y2] = mid(b);
    return `<path class="edge ${used.includes(a) && used.includes(b) ? 'on' : ''}" d="M${x1} ${y1}L${x2} ${y2}"/>`;
  }).join('') + Object.entries(NODES).map(([k, [x, y, c]]) =>
    `<g class="node ${used.includes(k) ? 'on' : ''}"><rect x="${x}" y="${y}" width="124" height="46" rx="6"/><text x="${x + 9}" y="${y + 19}">${k}</text><text class="col" x="${x + 9}" y="${y + 36}">${c}</text></g>`).join('');
  $('#map').setAttribute('aria-label', used.length ? `Tables used: ${used.join(', ')}` : 'Map of the database tables, none used');
}

/* ---------- one answer ---------- */
function viewHtml(v, sql) {
  if (v.kind === 'number') {
    // A label the query found, such as a month or a state, is part of the answer. One the model typed into the SQL is not.
    const found = v.label && !sql.includes(`'${v.label}'`);
    const name = found ? `<div class="big ${v.label.length > 12 ? 'long' : ''}">${esc(label(v.label))}</div>` : '';
    return `${name}<div class="big ${found ? 'second' : fmt(v.value, v.unit).length > 10 ? 'wide' : ''}">${esc(fmt(v.value, v.unit))}</div>`;
  }
  if (v.kind === 'bars') {
    const max = Math.max(...v.rows.map(r => r[1])) || 1;
    return `<div class="bars">${v.rows.map(([n, x]) => `<div class="bar"><span title="${esc(n)}">${esc(label(n))}</span><div><div style="width:${(x / max * 100).toFixed(1)}%"></div></div><span>${esc(fmt(x, v.unit))}</span></div>`).join('')}</div>`;
  }
  const note = v.more ? `<p class="note">Showing the first ${v.rows.length} rows${v.total ? ` of ${v.total.toLocaleString('en-IN')}` : ''}.</p>` : '';
  return `<div class="scroll data"><table><thead><tr>${v.columns.map(c => `<th>${esc(c.replace(/_/g, ' '))}</th>`).join('')}</tr></thead><tbody>${v.rows.map(r => `<tr>${r.map((c, i) => `<td title="${esc(typeof c === 'string' ? c : '')}">${esc(cell(c, v.units[i]))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>${note}`;
}
function definitionsHtml(defs) {
  if (!defs.length) return '';
  const d = defs[0];
  const unit = (d.example.match(/\((%|R\$|days)\)/) || [])[1] || '';
  return `<section class="b"><h3>Why the definition matters</h3><p class="note">${esc(d.example.replace(/ \((%|R\$|days)\)/, ''))}, measured on this data</p><div class="versus">
      <div><span class="who">With the definition</span><b>${esc(fmt(d.right_value, unit))}</b><p>${esc(d.term)}</p></div>
      <div><span class="who">A common mistake</span><b>${esc(fmt(d.wrong_value, unit))}</b><p>${esc(d.mistake)}</p></div></div></section>
    <section class="b"><h3>Definitions used</h3><dl>${defs.map(x => `<dt>${esc(x.term)}</dt><dd>${esc(x.meaning)}</dd>`).join('')}</dl></section>`;
}
const checks = a => `<ul class="checks">${a.map(([ok, t]) => `<li class="${ok ? '' : 'x'}">${t}</li>`).join('')}</ul>`;
const PASSED = [[1, 'One SELECT only'], [1, 'Known tables only'], [1, 'Read-only'], [1, 'Row limit'], [1, 'Finished in time']];
// Amounts the model mentions in its own words are in reais too.
const inRupees = text => String(text).replace(/R\$\s*(\d[\d,]*(?:\.\d+)?)/g, (_, n) => fmt(Number(n.replace(/,/g, '')), 'R$'));
function moneyNote(a) {
  const shown = a.view.unit === 'R$' || (a.view.units || []).includes('R$') || (a.view.rows || []).some(r => r.some(c => c?.unit === 'R$')), used = a.limits || [];
  const limit = used.length ? `The query compared amounts with ${used.map(x => `${fmt(x, 'R$')} (R$ ${x.toLocaleString('en-IN')})`).join(' and ')}. ` : '';
  const unclear = used.length && !/₹|R\$|\b(rs|inr|rupees?|reais|real|brl)\b/i.test(`${a.question} ${a.reply || ''}`);
  const warn = unclear ? `<p class="warn">No currency was given, so ${used.map(x => x.toLocaleString('en-IN')).join(' and ')} was read as Brazilian reais. For rupees, write ₹${used[0].toLocaleString('en-IN')}.</p>` : '';
  return shown || limit ? `${warn}<p class="saved">${esc(limit)}Converted from Brazilian reais at R$ 1 = ₹${money.rate}, the average for ${esc(money.period)}. The SQL works in reais.</p>` : '';
}
let current = null;

function show(a, saved) {
  current = a;
  const q = `<p class="q">${esc(a.question)}${a.reply ? ` <span class="reply">${esc(a.reply)}</span>` : ''}</p>`;
  const live = saved ? `<p class="saved">Saved answer from ${esc(saved)}. <button class="link" data-live>Ask it again now</button></p>` : '';
  let html = '', map = '', decided = '';
  if (a.decision === 'answer') {
    decided = 'Can be answered';
    map = a.tables.length ? 'The query read the highlighted tables.' : 'The query did not need a table.';
    html = `<span class="tag t-ok">Answered</span>${q}${viewHtml(a.view, a.sql)}<p class="say">${esc(inRupees(a.message))}</p>${moneyNote(a)}${live}${definitionsHtml(a.definitions)}
      <section class="b"><h3>The query that ran</h3>${pre(a.sql)}${checks(PASSED)}</section>`;
  } else if (a.decision === 'clarify') {
    decided = 'Needs one detail'; map = 'None yet. No query runs until the question is clear.';
    html = `<span class="tag t-ask">Needs one detail</span>${q}<h2 class="head">${esc(a.message)}</h2><p class="say">Different meanings give different answers, so the app asks first.</p>
      <form class="ask small" id="followup"><input id="reply" aria-label="Your reply" placeholder="For example: total spend" autocomplete="off" maxlength="200" required><button>Reply</button></form>${live}`;
  } else if (a.decision === 'blocked') {
    decided = 'Blocked'; map = 'None. The query was stopped before it reached the database.';
    html = `<span class="tag t-no">Blocked</span>${q}<h2 class="head">Nothing was changed.</h2><p class="say">${esc(a.message)}</p>${live}
      ${a.sql ? `<section class="b"><h3>The query that was stopped</h3>${pre(a.sql)}${checks([[0, 'One SELECT only'], [1, 'Database is read-only, as a second barrier']])}</section>` : ''}`;
  } else if (a.decision === 'refuse') {
    decided = 'Not answered'; map = 'None. No query was needed.';
    html = `<span class="tag t-no">Not answered</span>${q}<h2 class="head">This can’t be answered here.</h2><p class="say">${esc(a.message)}</p>${live}`;
  } else {
    decided = 'No working query'; map = 'None.';
    html = `<span class="tag t-no">No answer</span>${q}<h2 class="head">I couldn’t write a query that works.</h2><p class="say">Three attempts failed, so there is no number to show. Try wording the question another way.</p>${live}`;
  }
  $('#answer').innerHTML = html;
  $('#maptext').textContent = map;
  drawMap(a.tables);
  const steps = [['Decided', decided], ['Queries tried', a.queries]];
  if (a.errors.length) steps.push(['Errors fixed', a.decision === 'answer' ? a.errors.length : 0]);
  if (a.decision === 'answer') steps.push(['Self-check', a.revised ? 'Corrected the first answer' : 'Kept the answer']);
  steps.push(['Time', `${a.seconds} s`], ['Model', (a.model || '').split('/').pop()]);
  $('#steps').innerHTML = steps.map(([k, v]) => `<li><b>${k}</b><span>${esc(v)}</span></li>`).join('');
}

/* ---------- asking ---------- */
let samples = { answers: [], saved: '' }, busy = false;
function press(question) {
  document.querySelectorAll('#samples button').forEach(b => b.setAttribute('aria-pressed', b.textContent === question));
}
async function send(body) {
  if (busy) return;
  busy = true; $('#go').disabled = true; press(body.question);
  $('#answer').innerHTML = `<p class="q">${esc(body.question)}</p><h2 class="head wait">Writing the SQL and checking it</h2><p class="say">This usually takes a few seconds.</p>`;
  $('#maptext').textContent = 'Waiting for the query.'; $('#steps').innerHTML = ''; drawMap([]);
  try {
    await currency;
    const r = await fetch('/api/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const out = await r.json();
    if (!r.ok) throw new Error(out.error);
    show(out);
  } catch (e) {
    const text = e instanceof TypeError || e instanceof SyntaxError ? 'The app could not be reached. Check your connection and try again.' : e.message;
    $('#answer').innerHTML = `<span class="tag t-no">No answer</span><p class="q">${esc(body.question)}</p><h2 class="head">That didn’t go through.</h2><p class="say">${esc(text)}</p>`;
    $('#maptext').textContent = 'None.';
  } finally { busy = false; $('#go').disabled = false; }
}
function ask(question) {
  const hit = samples.answers.find(a => a.question.toLowerCase() === question.toLowerCase());
  $('#in').value = question;
  if (hit) { press(hit.question); show(hit, samples.saved); } else send({ question });
}
document.addEventListener('submit', e => {
  e.preventDefault();
  if (busy) return;
  if (e.target.id === 'form') ask($('#in').value.trim());
  if (e.target.id === 'followup') send({ question: current.question, asked: current.message, reply: $('#reply').value.trim() });
});
document.addEventListener('click', e => {
  const s = e.target.closest('#samples button'), f = e.target.closest('#filters button');
  if (s && !busy) ask(s.textContent);
  if (e.target.closest('[data-live]')) send({ question: current.question });
  if (f) { filter = f.dataset.f; drawQuestions(); }
});

/* ---------- results ---------- */
const GIVEN = { A: 'Table and column names', B: 'Names and business definitions', C: 'Names and example queries', D: 'Names, definitions and examples' };
const OUTCOME = { correct: 'Correct', confident_wrong: 'Confident and wrong', did_not_ask: 'Did not ask', declined_wrongly: 'Declined wrongly', failed: 'Failed' };
let results = null, filter = 'wrong';
async function loadResults() {
  if (results) return;
  results = await (await fetch('/api/results')).json();
  const total = (s, k) => results.summary.filter(r => r.setup === s).reduce((n, r) => n + r[k], 0);
  $('#finding').textContent = `Without business definitions, ${total('A', 'confident_wrong')} of ${total('A', 'n')} answers were confidently wrong. With them, ${total('B', 'confident_wrong')} of ${total('B', 'n')} were. The app uses setup B.`;
  $('#summary').innerHTML = `<thead><tr><th>Model</th><th>Setup</th><th>What it is given</th><th>Correct</th><th>Confident and wrong</th><th>Refused when it should</th></tr></thead><tbody>${results.summary.map(r =>
    `<tr class="${r.setup === 'B' ? 'lead' : ''}"><td>${esc(r.model)}</td><td><b>${r.setup}</b></td><td>${GIVEN[r.setup]}</td><td class="n" data-l="Correct">${r.correct} of ${r.n}</td><td class="n" data-l="Confident and wrong">${r.confident_wrong}</td><td class="n" data-l="Refused when it should">${r.refused[0]} of ${r.refused[1]}</td></tr>`).join('')}</tbody>`;
  drawQuestions();
}
const FILTERS = { wrong: ['Any mistake', q => q.answers.some(a => a.outcome !== 'correct')], b: ['Mistakes with definitions (B)', q => q.answers.some(a => a.setup === 'B' && a.outcome !== 'correct')], all: ['All questions', () => true] };
function drawQuestions() {
  $('#filters').innerHTML = Object.entries(FILTERS).map(([k, [t, f]]) => `<button data-f="${k}" aria-pressed="${k === filter}">${t} (${results.questions.filter(f).length})</button>`).join('');
  $('#questions').innerHTML = results.questions.filter(FILTERS[filter][1]).map(q => {
    const wrong = q.answers.filter(a => a.outcome !== 'correct').length;
    return `<details data-id="${q.id}"><summary><span>${esc(q.question)}</span><span class="count">${q.answers.length - wrong} of ${q.answers.length} right</span></summary><div class="inside"></div></details>`;
  }).join('');
}
const rowsHtml = (rows, more) => rows.length ? `<p class="rows">${rows.map(r => esc(r.map(v => label(typeof v === 'number' ? fmt(v) : /^-?\d+\.\d{3,}$/.test(v) ? Number(v).toFixed(2) : /^\d{5,}$/.test(v) ? Number(v).toLocaleString('en-IN') : String(v ?? 'none'))).join(', '))).join('<br>')}${more ? '<br>and more rows' : ''}</p>` : '';
document.addEventListener('toggle', e => {
  const box = e.target.matches?.('details[data-id]') && e.target.open && e.target.querySelector('.inside');
  if (!box || box.innerHTML) return;
  const q = results.questions.find(x => x.id === e.target.dataset.id);
  const expected = q.expect === 'answer' ? rowsHtml(q.gold) : q.expect === 'refuse' ? `<p>Refuse. ${esc(q.reason)}.</p>` : `<p>Ask which is meant: ${esc(q.readings.join(' or ').toLowerCase())}.</p>`;
  box.innerHTML = `<h3>Expected</h3>${expected}${q.sql ? pre(q.sql) : ''}` + q.answers.map(a =>
    `<div class="given ${a.outcome === 'correct' ? '' : 'bad'}"><h3>${esc(a.model)}, setup ${a.setup} <span class="tag ${a.outcome === 'correct' ? 't-ok' : 't-no'}">${OUTCOME[a.outcome]}</span></h3>${a.decision === 'answer' ? rowsHtml(a.rows, a.more) + `<details class="sql"><summary>SQL</summary>${pre(a.sql)}</details>` : `<p>${esc(a.message)}</p>`}</div>`).join('');
}, true);

/* ---------- definitions ---------- */
let defsLoaded = false;
async function loadDefs() {
  if (defsLoaded) return;
  await currency;
  $('#rate').textContent = `R$ 1 = ₹${money.rate}`;
  const d = await (await fetch('/api/definitions')).json();
  defsLoaded = true;
  $('#defs').innerHTML = `<thead><tr><th>Term</th><th>Definition</th><th>Checked on</th><th>Result</th><th>With a common mistake</th></tr></thead><tbody>${d.definitions.map(x => {
    const unit = (x.example.match(/\((%|R\$|days)\)/) || [])[1] || '';
    return `<tr><td><b>${esc(x.term)}</b></td><td>${esc(x.meaning)}</td><td class="stack" data-l="Checked on">${esc(x.example.replace(/ \((%|R\$|days)\)/, ''))}</td><td class="n" data-l="Result"><b>${esc(fmt(x.right_value, unit))}</b></td><td class="stack" data-l="With a common mistake"><b class="badnum">${esc(fmt(x.wrong_value, unit))}</b> ${esc(x.mistake)}</td></tr>`;
  }).join('')}</tbody>`;
  $('#unavailable').innerHTML = d.unavailable.map(x => `<li>${esc(x)}</li>`).join('');
}

/* ---------- pages ---------- */
function page() {
  const p = ['ask', 'results', 'data'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'ask';
  ['ask', 'results', 'data'].forEach(x => { $('#' + x).hidden = x !== p; });
  document.querySelectorAll('nav a').forEach(a => a.hash === '#' + p ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  scrollTo(0, 0);
  if (p === 'results') loadResults();
  if (p === 'data') loadDefs();
}
addEventListener('hashchange', page);
page();
drawMap([]);
Promise.all([fetch('/api/samples').then(r => r.json()), currency]).then(([s]) => {
  samples = s;
  $('#samples').innerHTML = s.answers.map(a => `<button>${esc(a.question)}</button>`).join('');
  if (!busy && !current) ask(s.answers[0].question);
});
