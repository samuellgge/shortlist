'use strict';
/* ---- Things you will want to edit ---- */
// Towns in the menu: name, latitude, longitude
const TOWNS = [['Gonzales 93926', 36.5066, -121.4444], ['Chualar 93925', 36.5705, -121.5186], ['Soledad 93960', 36.4247, -121.3263], ['Greenfield 93927', 36.3208, -121.2438], ['King City 93930', 36.2127, -121.126], ['Salinas 93901', 36.6777, -121.6555], ['Monterey 93940', 36.6002, -121.8947], ['Hollister 95023', 36.8525, -121.4016]];
// Stores: name, town, latitude, longitude, words that tie a product to it, website
const STORES = {
  sf: ['Santa Fe Foods', 'Gonzales', 36.5148, -121.4364, /santa fe foods/i, ''],
  st: ['Star Market', 'Salinas', 36.656, -121.6591, /star market/i, ''],
  nh: ['Nob Hill Foods', 'Salinas', 36.6554, -121.6616, /nob hill|raley/i, 'raleys.com'],
  fc: ['Foods Co.', 'Salinas', 36.6714, -121.626, /foods ?co\b|\bkroger\b|simple truth/i, 'foodsco.net'],
  tj: ["Trader Joe's", 'Monterey', 36.5966, -121.8944, /trader joe/i, 'traderjoes.com'],
  wf: ['Whole Foods Market', 'Monterey', 36.5834, -121.9004, /whole foods|\b365\b/i, 'wholefoodsmarket.com'],
  cc: ['Cornucopia Community Market', 'Carmel', 36.5433, -121.9038, /cornucopia/i, '']
};
const AZURE = 'azurestandard.com';
const AVOID = {
  sugar: ['Added sugar', /sugar|syrup|honey|molasses|cane juice|dextrose|fructose|maltodextrin/i],
  pres: ['Preservatives', /sorbate|benzoate|propionate|sorbic|edta|\bbh[at]\b|nitrite/i],
  flav: ['Added flavors', /flavou?r/i],
  gum: ['Gums and emulsifiers', /\bgum\b|lecithin|carrageenan|glycerides|polysorbate/i],
  oil: ['Seed oils', /canola|rapeseed|soybean oil|sunflower oil|safflower|cottonseed|corn oil|grapeseed/i]
};
const AISLES = {
  'Produce': 'Spinach,Carrots,Apples,Avocados,Berries,Potatoes,Onions,Broccoli,Lettuce',
  'Dairy and eggs': 'Eggs,Milk,Yogurt,Butter,Cheddar cheese,Cream cheese,Sour cream,Cottage cheese,Kefir',
  'Bakery': 'Bread,Tortillas,Bagels,English muffins,Pita,Hamburger buns',
  'Meat and fish': 'Chicken breast,Ground beef,Bacon,Sausage,Salmon,Tuna,Turkey',
  'Pantry': 'Peanut butter,Pasta,Pasta sauce,Rice,Black beans,Flour,Olive oil,Tomatoes,Broth,Vinegar',
  'Condiments': 'Ketchup,Mustard,Mayonnaise,Salsa,Hot sauce,Dressing,Jam,Soy sauce,Pickles',
  'Breakfast': 'Oats,Granola,Cereal,Pancake mix,Maple syrup',
  'Snacks': 'Crackers,Tortilla chips,Popcorn,Nuts,Dried fruit,Bars,Dark chocolate,Hummus',
  'Frozen': 'Frozen fruit,Frozen vegetables,Pizza,Ice cream,Burrito,Waffles',
  'Drinks': 'Coffee,Tea,Almond milk,Oat milk,Orange juice,Kombucha,Sparkling water,Protein powder',
  'Baby and special diets': 'Baby food,Gluten free bread,Vegan cheese,Tofu,Bone broth'
};
const FIRST = 'peanut butter';
/* -------------------------------------- */

const $ = i => document.getElementById(i);
const esc = t => String(t ?? '').replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
const PAGE = 40, BATCH = 24; // cards per page, product files read at a time

// Same word rules as scripts/build_data.py: keep them in step
const STOP = new Set('and with the of in for a an or to from by en'.split(' '));
const stem = w => w.length > 4 && w.endsWith('ies') ? w.slice(0, -3) + 'y' : w.length > 4 && /(oes|sses|shes|ches|xes)$/.test(w) ? w.slice(0, -2) : w.length > 3 && w.endsWith('s') && !/(ss|us|is)$/.test(w) ? w.slice(0, -1) : w;
const words = t => (t.toLowerCase().replace(/’/g, "'").normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/'s/g, '').match(/[a-z0-9]+/g) || []).filter(w => w.length > 1 && !STOP.has(w)).map(stem);

const DEF = { q: FIRST, aisle: 'Pantry', town: 0, here: null, max: 6, rad: 30, org: true, near: false, paid: false, avoid: ['sugar', 'pres', 'flav'], sort: 'b', list: [] };
let S = { ...DEF }, meta = null, found = [], queue = [], total = 0, read = 0, shown = PAGE, run = 0, state = 'load', note = '';
try { S = { ...DEF, ...JSON.parse(localStorage.getItem('short-list') || '{}') }; } catch (e) { /* private mode */ }
if (!AISLES[S.aisle]) S.aisle = 'Pantry';
if (!TOWNS[S.town]) S.town = 0;
S.q = new URLSearchParams(location.search).get('q')?.slice(0, 60) || S.q || FIRST;
const save = () => { try { localStorage.setItem('short-list', JSON.stringify(S)); } catch (e) { /* private mode */ } };

const cache = new Map();
const get = path => {
  if (!cache.has(path)) cache.set(path, fetch('data/' + meta.v + '/' + path).then(r => {
    if (r.status === 404 && path[0] === 'i') return {};
    if (!r.ok) throw Error(r.status);
    // a missing file can come back as a page rather than a 404
    return r.json();
  }).catch(e => { cache.delete(path); throw e; }));
  return cache.get(path);
};

const at = () => S.here || TOWNS[S.town].slice(1);
const away = (c, d) => { const r = Math.PI / 180, [a, b] = at(), h = Math.sin((c - a) * r / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin((d - b) * r / 2) ** 2; return 7917.5 * Math.asin(Math.sqrt(h)); };
const miles = k => away(STORES[k][2], STORES[k][3]);
const say = m => m < 1 ? 'under 1 mi' : Math.round(m).toLocaleString() + ' mi';
const mi = k => say(miles(k));
const nearest = p => Math.min(Infinity, ...p.at.filter(k => miles(k) <= S.rad).map(miles));

const unpack = (r, terms) => {
  const [code, name, brand, size, org, ing, cat, stores, year, scans, n, paid, guess] = r;
  const nw = words(name), all = new Set([...nw, ...words(brand), ...words(cat)]);
  if (!terms.every(t => t.some(x => all.has(x)))) return null;
  const inName = terms.filter(t => t.some(x => nw.includes(x))).length;
  const last = terms[terms.length - 1].includes(nw[nw.length - 1]), kinds = cat.split(' / ').map(words);
  // "goat milk cheeses" is a kind of cheese, not of milk: the last word has to match too
  const isIt = kinds.some(k => terms.every(t => t.some(x => k.includes(x))) && terms.some(t => t.includes(k[k.length - 1])));
  return { code, name, brand, size, org, ing, n, cat, year, scans, paid: paid || [], guess: guess || null, at: Object.keys(STORES).filter(k => STORES[k][4].test(brand + ' ' + stores + ' ' + (paid || []).map(x => x[2]).join(' '))), fit: (isIt ? 3 : 0) + (inName === terms.length ? 2 : 0) + (last ? 1 : 0) };
};

async function search(q, push) {
  const id = ++run;
  S.q = q.trim().slice(0, 60);
  found = []; queue = []; total = read = 0; shown = PAGE; state = 'busy'; note = '';
  if (push) history.pushState(null, '', '?q=' + encodeURIComponent(S.q));
  draw();
  try {
    if (!meta) {
      const r = await fetch('data/meta.json', { cache: 'no-cache' });
      if (!r.ok) throw Error(r.status);
      meta = await r.json();
      $('dl').href = 'data/' + meta.v + '/short-list-products.csv.gz';
    }
    const want = [...new Set(words(S.q))];
    if (!want.length) { state = 'done'; if (id === run) draw(); return; }
    // each word: exact match, or else every indexed word that starts with it
    const terms = await Promise.all(want.map(async w => {
      const g = await get('i/' + w.slice(0, 2) + '.json');
      const keys = Object.hasOwn(g, w) ? [w] : Object.keys(g).filter(k => k.startsWith(w)).slice(0, 40);
      const chunks = {};
      for (const k of keys) for (const c in g[k]) chunks[c] = (chunks[c] || 0) + g[k][c];
      return { keys, chunks };
    }));
    if (id !== run) return;
    const both = Object.keys(terms[0].chunks).filter(c => terms.every(t => t.chunks[c]));
    queue = both.sort((a, b) => Math.min(...terms.map(t => t.chunks[b])) - Math.min(...terms.map(t => t.chunks[a])));
    total = queue.length;
    queue.terms = terms.map(t => t.keys);
    await load(id);
  } catch (e) { if (id === run) { state = 'fail'; draw(); } }
}
async function load(id = run) {
  state = 'busy'; draw();
  // keep reading until there is a page of matches that pass the filters
  try {
    const { terms } = queue, goal = passing().length + PAGE;
    while (queue.length && id === run) {
      const now = queue.splice(0, BATCH), parts = await Promise.all(now.map(c => get('p/' + c + '.json')));
      if (id !== run) return;
      for (const part of parts) for (const r of part) { const p = unpack(r, terms); if (p) found.push(p); }
      read += now.length;
      if (passing().length >= goal) break;
      draw();
    }
    if (id === run) { state = 'done'; draw(); }
  } catch (e) { if (id === run) { state = 'fail'; draw(); } }
}

const why = p => {
  const r = [];
  if (S.org && !p.org) r.push('Not marked organic');
  if (p.n > S.max) r.push(p.n + ' ingredients, over your limit of ' + S.max);
  for (const k of S.avoid) { if (k === 'sugar' && p.n === 1) continue; /* pure honey or maple syrup has nothing added */ const m = p.ing.filter(i => AVOID[k][1].test(i)); if (m.length) r.push(AVOID[k][0] + ': ' + m.join(', ')); }
  if (S.paid && !p.paid.length) r.push('No price reported by a shopper');
  if (S.near && nearest(p) === Infinity) r.push('Not tied to a store in range');
  return r;
};
const blocks = p => [S.org && !p.org && 'org', p.n > S.max && 'max', S.paid && !p.paid.length && 'paid', S.near && nearest(p) === Infinity && 'near',
  ...S.avoid.filter(k => !(k === 'sugar' && p.n === 1) && p.ing.some(i => AVOID[k][1].test(i)))].filter(Boolean);
const LIFT = { org: ['Include products not marked organic', () => { S.org = false; }], max: ['Allow up to 20 ingredients', () => { S.max = 20; }], paid: ['Include estimated prices', () => { S.paid = false; }], near: ['Include products from any store', () => { S.near = false; }], all: ['Clear every filter', () => { Object.assign(S, { org: false, near: false, paid: false, avoid: [], max: 20 }); }] };
const passing = () => found.filter(p => !why(p).length);

/* ---- prices: see scripts/prices.py for where each kind comes from ---- */
const money = n => '$' + n.toFixed(2);
const round = n => n < 2 ? money(n) : money(Math.round(n * 4) / 4).replace('.00', '');
const month = d => new Date(d + 'T12:00').toLocaleDateString(undefined, { month: 'short', year: 'numeric' });
// the closest store that has a price, then the newest
const best = p => [...p.paid].sort((a, b) => (a[4] == null ? 1e9 : away(a[4], a[5])) - (b[4] == null ? 1e9 : away(b[4], b[5])) || (a[1] < b[1] ? 1 : -1))[0];
// one number for sorting and totals; null when only a per-ounce figure is known
const value = p => p.paid.length ? best(p)[0] : p.guess && p.guess[2] !== 'o' ? (p.guess[0] + (p.guess[1] || p.guess[0])) / 2 : null;
const price = p => {
  if (p.paid.length) {
    const [v, d, shop, town, lat, lon, sale] = best(p), rest = p.paid.map(x => x[0]), lo = Math.min(...rest), hi = Math.max(...rest);
    return [money(v), `${sale ? 'Sale price' : 'Paid'} at ${shop}${town ? ', ' + town : ''}${lat == null ? '' : ' (' + say(away(lat, lon)) + ')'}, ${month(d)}` + (rest.length > 1 ? `. ${lo === hi ? 'Same' : money(lo) + ' to ' + money(hi)} across ${rest.length} stores` : ''), 1];
  }
  if (!p.guess) return ['Price not known', 'No comparable product to estimate from yet'];
  const [lo, hi, how, n] = p.guess, a = round(lo), b = round(hi);
  if (how === 's') return [a === b ? 'About ' + a : a + ' to ' + b, `Estimate: what shoppers paid for ${n} similar products`];
  if (how === 'w') return [a + ' to ' + b, `Very rough estimate: the usual range for this whole category, from ${n} products`];
  if (how === 'u') return ['About ' + round(lo), 'Rough estimate: USDA average for this kind of food, organic or not'];
  return [`About ${lo < 1 ? Math.max(1, Math.round(lo * 100)) + '¢' : money(lo)} per ounce`, 'Rough estimate: USDA average for this kind of food. Package size not listed'];
};
const sorts = {
  b: (a, b) => b.fit - a.fit || a.n - b.n || b.scans - a.scans,
  n: (a, b) => a.n - b.n || b.fit - a.fit || b.scans - a.scans,
  d: (a, b) => { const x = nearest(a), y = nearest(b); return x === y ? sorts.b(a, b) : x - y; },
  p: (a, b) => (value(a) ?? 1e9) - (value(b) ?? 1e9) || sorts.b(a, b),
  y: (a, b) => b.year - a.year || sorts.b(a, b)
};
const web = (site, p) => 'https://www.google.com/search?q=' + encodeURIComponent('site:' + site + ' ' + p.brand + ' ' + p.name);

$('town').innerHTML = TOWNS.map((t, i) => `<option value="${i}">${t[0]}</option>`).join('') + '<option value="here" hidden>My location</option>';
$('aisle').innerHTML = Object.keys(AISLES).map(a => `<option>${a}</option>`).join('');
$('avoid').innerHTML = Object.entries(AVOID).map(([k, v]) => `<label class="ck"><input id="av-${k}" data-k="${k}" type="checkbox"><span>${v[0]}</span></label>`).join('');
$('q').value = S.q;

const card = p => {
  const cost = price(p), n = p.n, on = S.list.some(x => x.code === p.code), close = p.at.filter(k => miles(k) <= S.rad).sort((a, b) => miles(a) - miles(b));
  const shops = Object.keys(STORES).filter(k => STORES[k][5] && miles(k) <= S.rad);
  return `<article class="card"><div class="tag"><span class="num">${n}</span>${n === 1 ? 'ingredient' : 'ingredients'}</div><div class="body">
<h3>${esc(p.name)}</h3><small>${esc([p.brand, p.org ? 'organic' : '', p.size].filter(Boolean).join(', '))}</small>
<p class="ing">${esc(p.ing.join(', '))}</p>
<p class="price${cost[2] ? ' real' : ''}"><b>${esc(cost[0])}</b> <small>${esc(cost[1])}</small></p>
<div class="meta"><span>${close.length ? 'Likely at ' + close.map(k => esc(STORES[k][0]) + ' (' + mi(k) + ')').join(', ') : 'Store not known'}</span><small>${p.year ? 'Label record from ' + p.year : 'Label date not known'}</small></div>
<div class="links"><span class="ck">Look for it at</span>${[...shops.map(k => [STORES[k][5], STORES[k][0]]), [AZURE, 'Azure Standard']].map(([s, t]) => `<a href="${esc(web(s, p))}" target="_blank" rel="noopener">${esc(t)}</a>`).join('')}</div>
<div class="acts"><button type="button" class="add" data-a="${esc(p.code)}" aria-pressed="${on}">${on ? 'On my list' : 'Add to list'}</button><a href="https://world.openfoodfacts.org/product/${esc(p.code)}" target="_blank" rel="noopener">See the label record</a></div></div></article>`;
};
function draw() {
  save();
  const here = !!S.here;
  $('town').lastElementChild.hidden = !here; $('town').value = here ? 'here' : S.town;
  $('aisle').value = S.aisle; $('sort').value = S.sort; $('org').checked = S.org; $('near').checked = S.near; $('paid').checked = S.paid;
  $('max').value = S.max; $('maxo').textContent = S.max; $('rad').value = S.rad; $('rado').textContent = S.rad;
  for (const k in AVOID) $('av-' + k).checked = S.avoid.includes(k);
  $('quick').innerHTML = AISLES[S.aisle].split(',').map(t => `<button type="button" data-q="${t}" aria-pressed="${t.toLowerCase() === S.q.toLowerCase()}">${t}</button>`).join('');
  const ks = Object.keys(STORES).sort((a, b) => miles(a) - miles(b)), inRange = ks.filter(k => miles(k) <= S.rad);
  $('stores').innerHTML = inRange.map(k => `<div class="li"><span>${esc(STORES[k][0])}<br><small>${STORES[k][1]}, ${mi(k)}</small></span></div>`).join('') || '<p class="s">No listed store is in range. The store list covers the Salinas Valley and Monterey so far.</p>';

  const ok = passing().sort(sorts[S.sort]), no = found.filter(p => why(p).length).sort((a, b) => b.fit - a.fit || a.n - b.n);
  const busy = state === 'busy' || state === 'load', left = queue.length;
  $('head').textContent = state === 'fail' ? 'The product data did not load' : busy && !ok.length ? 'Searching for ' + S.q : `${ok.length.toLocaleString()}${left ? '+' : ''} ${ok.length === 1 && !left ? 'match' : 'matches'} for ${S.q}`;
  $('note').textContent = note || (meta ? `Searching ${meta.products.toLocaleString()} US products, updated ${new Date(meta.built).toLocaleDateString(undefined, { month: 'long', day: 'numeric', year: 'numeric' })}.` : '');
  $('out').innerHTML = ok.slice(0, shown).map(card).join('') || (busy ? '' : `<div class="empty"><h3>${state === 'fail' ? 'Something went wrong' : found.length ? 'Nothing passes your filters' : 'Nothing found'}</h3><p>${state === 'fail' ? 'Reload the page to try again.' : found.length ? 'Raise the ingredient limit, or see what was left out below.' : 'Try a simpler word, or check the spelling.'}</p></div>`);
  // too strict? say which single filter is hiding the most, and offer to lift it
  let tip = null;
  if (state === 'done' && ok.length < 5) {
    const freed = {};
    for (const p of found) { const w = blocks(p); if (w.length === 1) freed[w[0]] = (freed[w[0]] || 0) + 1; }
    tip = Object.entries(freed).sort((a, b) => b[1] - a[1])[0] || (!ok.length && found.length ? ['all', found.length] : null);
  }
  $('tip').hidden = !tip;
  if (tip) { const l = LIFT[tip[0]] || ['Allow ' + AVOID[tip[0]][0].toLowerCase()]; $('tip').dataset.lift = tip[0]; $('tip').textContent = `${l[0]}: ${tip[1].toLocaleString()} more`; }
  $('more').hidden = state === 'fail' || (ok.length <= shown && !left); $('more').disabled = busy;
  $('more').textContent = busy ? 'Searching' : 'Show more';
  $('hid').hidden = !no.length; $('hids').textContent = no.length.toLocaleString() + ' left out, and why';
  $('hidl').innerHTML = no.slice(0, 60).map(p => `<li>${esc(p.name)} <small>${esc(p.brand)}</small><span>${why(p).map(esc).join('. ')}</span></li>`).join('') + (no.length > 60 ? `<li>And ${(no.length - 60).toLocaleString()} more</li>` : '');
  const sum = S.list.reduce((t, p) => t + (p.v || 0), 0), un = S.list.filter(p => !p.v).length;
  $('list').innerHTML = S.list.length ? S.list.map(p => `<div class="li"><span>${esc(p.name)}<br><small>${esc([p.brand, p.size, p.cost].filter(Boolean).join(', '))}</small></span><button type="button" data-a="${esc(p.code)}" aria-label="Remove ${esc(p.name)}">&times;</button></div>`).join('') + `<div class="tot"><span>Rough total${un ? `, ${un} without a price` : ''}</span><span>${money(sum)}</span></div><button type="button" class="plain" id="copy">Copy list</button>` : '<p class="s">Add products to build a shopping list.</p>';
}

const flip = (a, v) => a.includes(v) ? a.filter(x => x !== v) : [...a, v];
$('form').addEventListener('submit', e => { e.preventDefault(); if ($('q').value.trim()) search($('q').value, true); });
$('more').addEventListener('click', () => { shown += PAGE; passing().length < shown && queue.length ? load() : draw(); });
$('aisle').addEventListener('change', e => { S.aisle = e.target.value; draw(); });
for (const i of ['max', 'rad']) $(i).addEventListener('input', e => { S[i] = +e.target.value; draw(); });
for (const i of ['org', 'near', 'paid']) $(i).addEventListener('change', e => { S[i] = e.target.checked; draw(); refill(); });
$('max').addEventListener('change', () => refill());
$('tip').addEventListener('click', e => { const k = e.target.dataset.lift; LIFT[k] ? LIFT[k][1]() : S.avoid = S.avoid.filter(x => x !== k); draw(); refill(); });
$('sort').addEventListener('change', e => { S.sort = e.target.value; draw(); });
$('avoid').addEventListener('change', e => { S.avoid = flip(S.avoid, e.target.dataset.k); draw(); refill(); });
$('town').addEventListener('change', e => { if (e.target.value !== 'here') { S.here = null; S.town = +e.target.value; } draw(); });
$('here').addEventListener('click', () => {
  if (!navigator.geolocation) { note = 'This browser cannot share a location. Pick a town instead.'; return draw(); }
  note = 'Finding your location'; draw();
  // rounded to about half a mile: enough for distances, and never sent anywhere
  navigator.geolocation.getCurrentPosition(p => { S.here = [+p.coords.latitude.toFixed(2), +p.coords.longitude.toFixed(2)]; note = ''; draw(); },
    () => { note = 'Location was not shared. Pick a town instead.'; draw(); }, { timeout: 15000, maximumAge: 600000 });
});
// a filter change can leave too few results while product files are still unread
const refill = () => { if (state === 'done' && queue.length && passing().length < PAGE) load(); };
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-q],[data-a],#copy');
  if (!b) return;
  if (b.id === 'copy') {
    try { await navigator.clipboard.writeText(S.list.map(p => '- ' + [p.name, p.brand, p.size, p.cost].filter(Boolean).join(', ')).join('\n')); b.textContent = 'Copied'; } catch (x) { b.textContent = 'Copy was blocked'; }
  } else if (b.dataset.q) { $('q').value = b.dataset.q.toLowerCase(); search(b.dataset.q.toLowerCase(), true); }
  else {
    const c = b.dataset.a, p = found.find(x => x.code === c);
    S.list = S.list.some(x => x.code === c) ? S.list.filter(x => x.code !== c) : p ? [...S.list, { code: p.code, name: p.name, brand: p.brand, size: p.size, v: value(p), cost: price(p)[0] }] : S.list;
    draw(); document.querySelector(`.add[data-a="${CSS.escape(c)}"]`)?.focus({ preventScroll: true });
  }
});
addEventListener('popstate', () => { const q = new URLSearchParams(location.search).get('q') || FIRST; $('q').value = q; search(q); });
search(S.q);
