/* LabelLens front-end.
   Talks to the Flask server through fetch('/api/...').
   If the server is off (or you open index.html directly), it switches to DEMO MODE:
   the same screens work, data is kept in this browser only, and label reading is disabled. */

const $ = id => document.getElementById(id);
const store = {get: k => { try { return localStorage.getItem(k); } catch (e) { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* storage blocked */ } }, del: k => { try { localStorage.removeItem(k); } catch (e) { /* ignore */ } }};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const CATS = ['Dairy', 'Bakery', 'Snacks', 'Beverages', 'Grocery', 'Medicine', 'Personal Care', 'Other'];
const LB = {green: 'Safe', yellow: 'Expiring soon', red: 'Urgent', expired: 'Expired'};
const HEX = {green: '#22c55e', yellow: '#eab308', red: '#dc2626', expired: '#475569'};
const KEYS = ['dash', 'add', 'inv', 'alerts', 'disc', 'low', 'staff', 'rep'];
const ICON = {dash: '📊', add: '➕', inv: '📦', alerts: '⏰', disc: '🏷️', low: '📉', staff: '👥', rep: '📈'};
const ALLOWED = {Owner: KEYS, Manager: ['dash', 'add', 'inv', 'alerts', 'disc', 'low', 'rep'], Staff: ['dash', 'add', 'inv', 'alerts', 'low']};
const TK = 'dash add inv alerts disc low staff rep out total safe soon urg lowt exp'.split(' ');
const TXT = {
  en: 'Dashboard|Add Product|Inventory|Expiry Alerts|Smart Discount|Low Stock|Staff|Reports|Log out|Total Products|Safe Products|Expiring Soon|Urgent Products|Low Stock|Expired Products',
  kn: 'ಡ್ಯಾಶ್‌ಬೋರ್ಡ್|ಉತ್ಪನ್ನ ಸೇರಿಸಿ|ದಾಸ್ತಾನು|ಮುಕ್ತಾಯ ಎಚ್ಚರಿಕೆ|ಸ್ಮಾರ್ಟ್ ರಿಯಾಯಿತಿ|ಕಡಿಮೆ ದಾಸ್ತಾನು|ಸಿಬ್ಬಂದಿ|ವರದಿಗಳು|ಲಾಗ್ ಔಟ್|ಒಟ್ಟು ಉತ್ಪನ್ನಗಳು|ಸುರಕ್ಷಿತ|ಶೀಘ್ರ ಮುಕ್ತಾಯ|ತುರ್ತು|ಕಡಿಮೆ ದಾಸ್ತಾನು|ಮುಕ್ತಾಯಗೊಂಡ',
  hi: 'डैशबोर्ड|उत्पाद जोड़ें|स्टॉक|एक्सपायरी अलर्ट|स्मार्ट डिस्काउंट|कम स्टॉक|स्टाफ|रिपोर्ट|लॉग आउट|कुल उत्पाद|सुरक्षित|जल्द एक्सपायर|तत्काल|कम स्टॉक|एक्सपायर्ड'
};
const TITLES = {dash: 'Dashboard', add: 'Add Product', inv: 'Inventory', alerts: 'Expiry Alerts', disc: 'Smart Discount', low: 'Low Stock', staff: 'Staff', rep: 'Reports'};

let lang = store.get('ll_lang') || 'en';
const t = k => (TXT[lang] || TXT.en).split('|')[TK.indexOf(k)];
let S = {products: [], staff: [], log: [], sales: [], reorders: [], user: null};
let view = 'dash', actor = null, editId = null, LOCAL = location.protocol === 'file:', onClose = null;
let token = store.get('ll_token');
const inv = {q: '', cat: 'All', sort: 'exp'};

/* ---------- small helpers ---------- */
const today0 = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };
const isoLocal = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const days = p => Math.round((new Date(p.exp + 'T00:00:00') - today0()) / 864e5);
const status = p => { const d = days(p); return d < 0 ? 'expired' : d < 7 ? 'red' : d <= 30 ? 'yellow' : 'green'; };
const left = p => { const d = days(p); return d < 0 ? `${-d} day(s) ago` : d === 0 ? 'today' : `${d} day(s)`; };
const inr = n => '₹' + Number(n || 0).toLocaleString('en-IN', {maximumFractionDigits: 0});
const badge = p => `<span class="bd ${status(p)}">${LB[status(p)]}</span>`;
const me = () => (actor != null && S.staff.find(s => s.id == actor)) || {n: 'Owner', r: 'Owner'};
const wa = (ph, text) => { const d = String(ph || '').replace(/\D/g, ''); return `https://wa.me/${d.length === 10 ? '91' + d : d}?text=${encodeURIComponent(text)}`; };
const lowList = () => S.products.filter(p => p.qty < p.min);
const run = async fn => { try { await fn(); } catch (e) { say(e.message || 'Something went wrong'); } };
function say(m) { const el = $('toast'); el.textContent = m; el.classList.add('on'); clearTimeout(say.t); say.t = setTimeout(() => el.classList.remove('on'), 3000); }
function openM(html, close) { $('mc').innerHTML = html; $('modal').hidden = false; onClose = close || null; }
function closeM() { $('modal').hidden = true; if (onClose) { onClose(); onClose = null; } $('mc').innerHTML = ''; }

/* ---------- talking to the server (or the demo fallback) ---------- */
function goLocal() {
  if (LOCAL) return;
  LOCAL = true; token = null;
  say('Server not reachable - DEMO MODE (data stays in this browser).');
}
async function api(method, path, body, isForm) {
  if (!LOCAL) {
    try {
      const h = {'X-Actor': encodeURIComponent(`${me().n} (${me().r})`), 'X-Role': me().r};
      if (token) h.Authorization = 'Bearer ' + token;
      if (body && !isForm) h['Content-Type'] = 'application/json';
      const r = await fetch('/api' + path, {method, headers: h, body: body ? (isForm ? body : JSON.stringify(body)) : undefined});
      const j = await r.json().catch(() => ({}));
      if (r.status === 401 && path !== '/login') { token = null; store.del('ll_token'); showAuth(); throw new Error(j.error || 'Please log in again.'); }
      if (!r.ok) throw new Error(j.error || 'Error ' + r.status);
      return j;
    } catch (e) {
      if (e.name !== 'TypeError') throw e;
      goLocal();
    }
  }
  return localApi(method, path, body);
}

/* ---------- DEMO MODE backend (browser only) ---------- */
function seedLocal() {
  const d = n => isoLocal(new Date(Date.now() + n * 864e5));
  const R = [['Amul Milk 500ml', 'Dairy', '8901262010012', 24, 24, 28, 10, -3, 2, 'Amul Distributor', '919845000001'], ['Britannia Bread', 'Bakery', '8901063010011', 8, 30, 40, 5, -4, 1, 'Britannia Depot', '919845000002'],
    ['Curd 400g', 'Dairy', '8901262020013', 15, 22, 30, 8, -10, 6, 'Nandini Dairy', '919845000003'], ['Parle-G Biscuits', 'Snacks', '8901719101010', 60, 8, 10, 20, -90, 40, 'City Wholesale', '919845000004'],
    ['Paracetamol 500mg', 'Medicine', '8901234500011', 5, 12, 18, 10, -200, 18, 'MedPlus Supplier', '919845000005'], ['Fresh Paneer 200g', 'Dairy', '8901262030014', 6, 62, 80, 6, -8, -1, 'Nandini Dairy', '919845000003'],
    ['Maggi Noodles', 'Snacks', '8901058851013', 40, 12, 14, 15, -60, 90, 'City Wholesale', '919845000004'], ['Tata Salt 1kg', 'Grocery', '8904043901014', 35, 20, 25, 10, -100, 300, 'City Wholesale', '919845000004']];
  return {next: 100, products: R.map((r, i) => ({id: i + 1, name: r[0], cat: r[1], bc: r[2], qty: r[3], buy: r[4], sell: r[5], min: r[6], mfd: d(r[7]), exp: d(r[8]), sup: r[9], ph: r[10]})),
    staff: [{id: 1, n: 'Ravi', r: 'Manager'}, {id: 2, n: 'Meena', r: 'Staff'}], log: [], sales: [], reorders: []};
}
function lload() {
  let d = null;
  try { d = JSON.parse(store.get('ll_local')); } catch (e) { /* ignore */ }
  return d || {users: [{name: 'Demo Owner', shop: 'Sri Lakshmi Stores', phone: '9845000000', email: 'demo@labellens.in', pass: 'demo123'}], data: {'demo@labellens.in': seedLocal()}, cur: null};
}
function checkLocal(b) {
  if (!String(b.name || '').trim()) return 'Product name is required.';
  if (!b.exp) return 'Expiry date is required.';
  if (b.mfd && b.mfd > b.exp) return 'Manufacture date cannot be after the expiry date.';
  if ([b.qty, b.buy, b.sell, b.min].some(v => Number(v || 0) < 0)) return 'Quantity and prices cannot be negative.';
  return null;
}
async function localApi(method, path, b) {
  b = b || {};
  const d = lload(), save = () => store.set('ll_local', JSON.stringify(d));
  const pub = u => ({name: u.name, shop: u.shop, phone: u.phone, email: u.email});
  if (path === '/login') {
    const id = String(b.id || '').trim().toLowerCase(), u = d.users.find(x => (x.email === id || x.phone === id) && x.pass === b.password);
    if (!u) throw new Error('Wrong mobile/email or password.');
    d.cur = u.email; save(); return {token: 'local', user: pub(u)};
  }
  if (path === '/register') {
    if (!(b.name && b.shop && String(b.phone).length === 10 && b.email && String(b.password).length >= 6)) throw new Error('Fill every field correctly.');
    const email = b.email.toLowerCase();
    if (d.users.some(x => x.email === email || x.phone === b.phone)) throw new Error('An account with this mobile or email already exists.');
    d.users.push({name: b.name, shop: b.shop, phone: b.phone, email, pass: b.password});
    d.data[email] = {next: 1, products: [], staff: [], log: [], sales: [], reorders: []}; d.cur = email; save();
    return {token: 'local', user: pub(d.users[d.users.length - 1])};
  }
  const u = d.users.find(x => x.email === d.cur);
  if (!u) { showAuth(); throw new Error('Demo mode: please log in again.'); }
  const D = d.data[u.email], p = path.split('/').filter(Boolean), id = Number(p[1]);
  const find = () => { const x = D.products.find(q => q.id === id); if (!x) throw new Error('Product not found.'); return x; };
  const log = m => { D.log.unshift({m, by: `${me().n} (${me().r})`, at: new Date().toLocaleString('en-IN', {day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit'})}); D.log.length = Math.min(D.log.length, 40); };
  const num = o => ({name: String(o.name).trim(), cat: o.cat, bc: o.bc || '', qty: +o.qty || 0, buy: +o.buy || 0, sell: +o.sell || 0, min: +o.min || 0, mfd: o.mfd || '', exp: o.exp, sup: o.sup || '', ph: String(o.ph || '').replace(/\D/g, '')});
  let out = {ok: true};
  if (path === '/logout') d.cur = null;
  else if (path === '/state') out = {user: pub(u), products: [...D.products].sort((a, c) => a.exp.localeCompare(c.exp)), staff: D.staff, log: D.log, sales: D.sales, reorders: D.reorders};
  else if (path === '/products' && method === 'POST') {
    const e = checkLocal(b); if (e) throw new Error(e);
    if (!b.dup_ok && D.products.some(x => x.name.toLowerCase() === b.name.trim().toLowerCase() && x.exp === b.exp)) throw new Error("This product with the same expiry date already exists. Tick 'allow duplicate' to add it anyway.");
    D.products.push({id: D.next++, ...num(b)}); log(`Added product: ${b.name}`);
  } else if (p[0] === 'products' && p[2] === 'adjust') { const x = find(); const n = Math.max(0, x.qty + (+b.delta || 0)); log(`Stock of ${x.name}: ${x.qty} -> ${n}`); x.qty = n; }
  else if (p[0] === 'products' && p[2] === 'sell') {
    const x = find(); if (x.exp < isoLocal(new Date())) throw new Error('This product has expired and cannot be sold.');
    if (x.qty < 1) throw new Error('Out of stock.');
    x.qty--; D.sales.unshift({n: x.name, amt: x.sell, cost: x.buy, at: isoLocal(new Date())}); log(`Sold 1 x ${x.name}`);
  } else if (p[0] === 'products' && method === 'PUT') { const e = checkLocal(b); if (e) throw new Error(e); Object.assign(find(), num(b)); log(`Edited product: ${b.name}`); }
  else if (p[0] === 'products' && method === 'DELETE') {
    if (me().r === 'Staff') throw new Error('Staff members cannot delete products.');
    const x = find(); D.products = D.products.filter(q => q !== x); log(`Deleted product: ${x.name}`);
  } else if (path === '/staff' && method === 'POST') { if (me().r !== 'Owner') throw new Error('Only the owner can manage staff.'); D.staff.push({id: D.next++, n: b.n, r: b.r}); log(`Added staff: ${b.n}`); }
  else if (p[0] === 'staff' && method === 'DELETE') { if (me().r !== 'Owner') throw new Error('Only the owner can manage staff.'); D.staff = D.staff.filter(s => s.id !== id); log('Removed a staff member'); }
  else if (path === '/log') log(String(b.m || '').slice(0, 200));
  else if (path === '/reorder') { const x = D.products.find(q => q.id === Number(b.product_id)); if (!x) throw new Error('Product not found.'); const qty = Math.max(1, +b.qty || x.min * 2 - x.qty); D.reorders.unshift({id: D.next++, product_id: x.id, n: x.name, qty, status: 'requested', at: isoLocal(new Date())}); log(`Reorder requested: ${qty} x ${x.name}`); }
  else if (p[0] === 'reorders') {
    const r = D.reorders.find(q => q.id === id), nxt = {requested: 'ordered', ordered: 'received'};
    if (!r || nxt[r.status] !== b.status) throw new Error('That status change is not allowed.');
    r.status = b.status; if (b.status === 'received') { const x = D.products.find(q => q.id === r.product_id); if (x) x.qty += r.qty; } log(`Reorder of ${r.n} marked ${b.status}`);
  } else if (path === '/parse-label' || path === '/ocr' || path === '/barcode') throw new Error('Label reading needs the Flask server. Start it with: python app.py');
  else throw new Error('Not available in demo mode.');
  save(); return out;
}

/* ---------- login / screens ---------- */
function showAuth() { $('app').hidden = true; $('auth').hidden = false; $('modal').hidden = true; }
function tab(i) { $('lf').hidden = !!i; $('rf').hidden = !i; $('tl').classList.toggle('on', !i); $('tr').classList.toggle('on', !!i); }
function forgot() { say('Password reset: please ask the shop owner / administrator.'); }
async function login(e) {
  e.preventDefault();
  run(async () => { const j = await api('POST', '/login', {id: $('li').value, password: $('lp').value}); if (!LOCAL) { token = j.token; store.set('ll_token', token); } view = 'dash'; await enter(); });
  return false;
}
async function reg(e) {
  e.preventDefault();
  run(async () => {
    const j = await api('POST', '/register', {name: $('rn').value.trim(), shop: $('rs').value.trim(), phone: $('rm').value.trim(), email: $('re').value.trim(), password: $('rp').value});
    if (!LOCAL) { token = j.token; store.set('ll_token', token); }
    view = 'add'; await enter(); say('Account created. Add your first product.');
  });
  return false;
}
async function logout() { try { await api('POST', '/logout'); } catch (e) { /* ignore */ } token = null; store.del('ll_token'); actor = null; showAuth(); }
async function refresh() { S = await api('GET', '/state'); if (actor != null && !S.staff.some(s => s.id == actor)) actor = null; }
async function enter() { await refresh(); $('auth').hidden = true; $('app').hidden = false; buildChrome(); render(); }
function setLang(v) { lang = v; store.set('ll_lang', v); $('lg').value = v; $('al').value = v; if (!$('app').hidden) { buildChrome(); render(); } }
function setWho(v) { actor = v || null; buildChrome(); render(); }
function go(k) { view = k; editId = null; buildChrome(); render(); }
function buildChrome() {
  if (!ALLOWED[me().r].includes(view)) view = 'dash';
  $('nav').innerHTML = ALLOWED[me().r].map(k => `<a class="${k === view ? 'on' : ''}" onclick="go('${k}')">${ICON[k]} ${esc(t(k))}</a>`).join('');
  document.querySelector('.out').textContent = t('out');
  $('who').innerHTML = '<option value="">Shopkeeper (Owner)</option>' + S.staff.map(s => `<option value="${s.id}" ${actor == s.id ? 'selected' : ''}>${esc(s.n)} (${esc(s.r)})</option>`).join('');
  $('lg').value = lang; $('al').value = lang;
}
function render() {
  $('ttl').textContent = lang === 'en' ? TITLES[view] : t(view);
  const sub = `<p class="mut">${esc(S.user.shop)} ${LOCAL ? '<span class="bd yellow">Demo mode - server off</span>' : ''}</p>`;
  $('main').innerHTML = sub + V[view]();
  if (AFTER[view]) AFTER[view]();
  window.scrollTo(0, 0);
}
const counts = () => { const c = {green: 0, yellow: 0, red: 0, expired: 0}; S.products.forEach(p => c[status(p)]++); return c; };

/* ---------- the 8 views ---------- */
const V = {}, AFTER = {};

V.dash = () => {
  const c = counts(), tile = (cls, n, label, v) => `<div class="tile ${cls}" onclick="go('${v}')"><b>${n}</b><span>${esc(label)}</span></div>`;
  const sorted = [...S.products].sort((a, b) => days(a) - days(b)).slice(0, 6), urgent = sorted.filter(p => status(p) !== 'green').slice(0, 5);
  return `<div class="welcome"><h2>Hello, ${esc(S.user.name)} 👋</h2><p class="mut">Here is what needs attention today.</p></div>
  ${c.expired ? `<div class="banner">⚠️ ${c.expired} expired product(s) must be removed from sale.<a onclick="go('alerts')">View</a></div>` : ''}
  <div class="tiles">${tile('t-n', S.products.length, t('total'), 'inv')}${tile('t-g', c.green, t('safe'), 'alerts')}${tile('t-y', c.yellow, t('soon'), 'alerts')}${tile('t-r', c.red, t('urg'), 'alerts')}${tile('t-b', lowList().length, t('lowt'), 'low')}${tile('t-x', c.expired, t('exp'), 'alerts')}</div>
  <div class="split"><div class="card"><h3>Next to expire</h3>${sorted.map(p => `<div class="hb"><span>${esc(p.name.slice(0, 16))}</span><i style="width:${Math.max(3, Math.min(100, days(p) / 1.2))}%;background:${HEX[status(p)]}"></i><span class="mut">${left(p)}</span></div>`).join('') || '<p class="mut">No products yet.</p>'}</div>
  <div class="card"><h3>Recent alerts</h3>${urgent.map(p => `<div class="row"><div class="bar ${status(p)}"></div><div class="n"><b>${esc(p.name)}</b><small>${p.qty} in stock</small></div>${badge(p)}</div>`).join('') || '<p class="mut">All good - nothing urgent.</p>'}</div></div>`;
};

V.add = () => {
  const v = (editId && S.products.find(p => p.id == editId)) || {}, f = (id, label, val, type = 'text', extra = '') => `<label>${label}<input id="${id}" type="${type}" value="${esc(val ?? '')}" ${extra}></label>`;
  return `<div class="split"><div>
  <div class="card"><h3>1. Scan or type the barcode</h3><div class="tb"><input id="f_bc" placeholder="Type, scan with a USB scanner, or use the buttons" value="${esc(v.bc || '')}" onchange="lookupBc()" onkeydown="if(event.key==='Enter'){event.preventDefault();lookupBc();$('f_name').focus();}" inputmode="numeric" autocomplete="off"><button class="btn s" type="button" onclick="scanBc()">📷 Scan</button><label class="btn s" style="margin:0;display:inline-block;cursor:pointer">🖼 From photo<input type="file" accept="image/*" hidden onchange="scanPhoto(this)"></label></div><div id="found" class="mut">Type or scan a known barcode to fill details automatically.</div></div>
  <div class="card"><h3>2. Read the expiry from the label (OCR)</h3>
   <label>Photo of the label<input id="lbl_file" type="file" accept="image/*" capture="environment"></label>
   <button class="btn" type="button" onclick="readImg()">🔍 Read photo</button>
   <label style="margin-top:14px">...or paste the label text<textarea id="lbl_text" placeholder="e.g. MFD 01/2026  EXP 12/2026"></textarea></label>
   <button class="btn s" type="button" onclick="readTxt()">Read text</button><div id="lbl_res"></div></div></div>
  <form class="card" onsubmit="return saveProduct(event)"><h3>${editId ? 'Edit product' : '3. Product details'}</h3><div class="fg">
   ${f('f_name', 'Product name', v.name, 'text', 'required')}
   <label>Category<select id="f_cat">${CATS.map(c => `<option ${v.cat === c ? 'selected' : ''}>${c}</option>`).join('')}</select></label>
   ${f('f_qty', 'Quantity', v.qty ?? 1, 'number', 'min="0" required')}${f('f_min', 'Low-stock level', v.min ?? 5, 'number', 'min="0"')}
   ${f('f_buy', 'Buying price (₹)', v.buy ?? 0, 'number', 'min="0" step="0.01"')}${f('f_sell', 'Selling price (₹)', v.sell ?? 0, 'number', 'min="0" step="0.01"')}
   ${f('f_mfd', 'Manufacture date', v.mfd, 'date')}${f('f_exp', 'Expiry date', v.exp, 'date', 'required')}
   ${f('f_sup', 'Supplier', v.sup)}${f('f_ph', 'Supplier WhatsApp', v.ph, 'tel')}</div>
   ${editId ? '' : '<label style="font-weight:400"><input id="f_dup" type="checkbox" style="width:auto;margin-right:6px">Allow duplicate (same name and expiry)</label>'}
   <button class="btn full">${editId ? 'Save changes' : 'Save product'}</button>${editId ? '<a class="lnk" onclick="go(\'inv\')">Cancel</a>' : ''}</form></div>`;
};
function lookupBc() {
  const bc = $('f_bc').value.trim(), m = bc && S.products.find(p => p.bc === bc);
  if (!m) { $('found').textContent = bc ? 'New barcode - fill in the details below.' : ''; return; }
  const set = (id, val) => { if (!$(id).value || $(id).value === '0') $(id).value = val; };
  if (!editId) { set('f_name', m.name); $('f_cat').value = m.cat; set('f_buy', m.buy); set('f_sell', m.sell); set('f_min', m.min); set('f_sup', m.sup); set('f_ph', m.ph); }
  $('found').innerHTML = `<b>${esc(m.name)}</b> is already stocked: ${m.qty} units, expires ${esc(m.exp)} ${badge(m)}`;
}
/* ---------- barcode scanning: works on any browser ----------
   Order tried: 1) browser's built-in detector (Chrome Android/Mac)  2) bundled ZXing scanner (every browser)
   3) photo of the barcode (read in the browser, then by the server)  4) type it, or use a USB/Bluetooth scanner */
let zxingLoading = null;
function loadScript(src) { return new Promise((ok, bad) => { const sc = document.createElement('script'); sc.src = src; sc.onload = ok; sc.onerror = () => { sc.remove(); bad(new Error('load failed')); }; document.head.appendChild(sc); }); }
function loadZXing() {
  if (window.ZXing) return Promise.resolve();
  if (!zxingLoading) zxingLoading = loadScript('zxing.min.js').catch(() => loadScript('https://cdn.jsdelivr.net/npm/@zxing/library@0.21.3/umd/index.min.js'))
    .catch(() => { zxingLoading = null; throw new Error('Could not load the scanner files.'); });
  return zxingLoading;
}
function camError(e) {
  if (e.name === 'NotAllowedError' || e.name === 'SecurityError') return 'Camera blocked. Click the lock/camera icon next to the web address, choose Allow, then try again. Or use "From photo".';
  if (e.name === 'NotFoundError' || e.name === 'OverconstrainedError') return 'No usable camera found. Use "From photo" or type the barcode.';
  if (e.name === 'NotReadableError') return 'The camera is being used by another app. Close it and try again.';
  return 'Scanner problem (' + (e.name || 'error') + '): ' + (e.message || '');
}
function gotBarcode(code) { $('f_bc').value = code; lookupBc(); say('Barcode read: ' + code); }
function makeReader() {
  const F = ZXing.BarcodeFormat, hints = new Map();
  hints.set(ZXing.DecodeHintType.POSSIBLE_FORMATS, [F.EAN_13, F.EAN_8, F.UPC_A, F.UPC_E, F.CODE_128, F.CODE_39, F.ITF, F.QR_CODE]);
  hints.set(ZXing.DecodeHintType.TRY_HARDER, true);
  return new ZXing.BrowserMultiFormatReader(hints, 250);
}
async function getStream() {
  try { return await navigator.mediaDevices.getUserMedia({video: {facingMode: 'environment', width: {ideal: 1280}, height: {ideal: 720}}}); }
  catch (e) { if (e.name === 'NotAllowedError' || e.name === 'SecurityError') throw e; return navigator.mediaDevices.getUserMedia({video: true}); }  // laptop webcam
}
async function nativeScan(vid, found, setStop) {  // fast path where the browser has its own barcode detector
  const detector = new BarcodeDetector({formats: ['ean_13', 'ean_8', 'upc_a', 'upc_e', 'code_128', 'code_39', 'itf', 'qr_code']});
  const stream = await getStream();
  let live = true; setStop(() => { live = false; stream.getTracks().forEach(x => x.stop()); });
  vid.srcObject = stream; await vid.play();
  const tick = async () => { if (!live) return; try { const r = await detector.detect(vid); if (r.length) { found(r[0].rawValue); return; } } catch (e) { /* keep trying */ } setTimeout(tick, 250); };
  tick();
}
async function scanBc() {
  if (!window.isSecureContext || !navigator.mediaDevices) return say('Live camera only works on https:// or http://127.0.0.1. Use "From photo" (works everywhere) or type the barcode.');
  let stop = () => {};
  const found = code => { closeM(); gotBarcode(code); };
  try {
    openM('<h3>Point the camera at the barcode</h3><video id="cam" autoplay playsinline muted></video><p class="mut">Hold the barcode flat, about 15-40 cm away, bright light, no glare. If it will not focus, close this and use "From photo".</p>', () => stop());
    const vid = $('cam');
    if ('BarcodeDetector' in window) { try { await nativeScan(vid, found, s => { stop = s; }); return; } catch (e) { stop(); if (e.name === 'NotAllowedError') throw e; } }
    await loadZXing();
    const reader = makeReader(); stop = () => reader.reset();
    const done = res => { if (res) found(res.getText()); };
    try { await reader.decodeFromConstraints({video: {facingMode: 'environment', width: {ideal: 1280}, height: {ideal: 720}}}, 'cam', done); }
    catch (e1) { if (e1.name === 'NotAllowedError') throw e1; await reader.decodeFromConstraints({video: true}, 'cam', done); }
  } catch (e) { closeM(); say(camError(e)); }
}
async function scanPhoto(inp) {  // works on every device, no live camera needed
  const f = inp.files[0]; inp.value = ''; if (!f) return;
  say('Reading barcode photo...');
  try { await loadZXing(); const url = URL.createObjectURL(f); try { return gotBarcode((await makeReader().decodeFromImageUrl(url)).getText()); } finally { URL.revokeObjectURL(url); } } catch (e) { /* try the server next */ }
  try { const fd = new FormData(); fd.append('image', f); gotBarcode((await api('POST', '/barcode', fd, true)).code); }
  catch (e) { say(e.message && !/fetch|network/i.test(e.message) ? e.message : 'No barcode found in that photo. Get closer, keep it sharp, or type the number.'); }
}
function showParse(r) {
  const mark = (id, val) => { if (val) { const el = $(id); el.value = val; el.classList.add('hl'); el.oninput = () => el.classList.remove('hl'); } };
  mark('f_exp', r.exp); mark('f_mfd', r.mfd);
  const head = {ok: `✓ Expiry read as <b>${esc(r.exp)}</b>. Please check it against the pack.`, review: `⚠ Best guess: expiry <b>${esc(r.exp)}</b>. Please confirm before saving.`, not_found: '✗ No expiry date found. Type it in by hand.'}[r.status];
  $('lbl_res').innerHTML = `<div class="res ${r.status}">${head}${r.mfd ? `<br>Manufacture: <b>${esc(r.mfd)}</b>` : ''}${r.notes.length ? `<ul>${r.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul>` : ''}</div>`;
}
function readImg() {
  const f = $('lbl_file').files[0]; if (!f) return say('Choose or take a photo first.');
  run(async () => { say('Reading the label...'); const fd = new FormData(); fd.append('image', f); const j = await api('POST', '/ocr', fd, true); $('lbl_text').value = j.text; showParse(j.result); });
}
function readTxt() {
  const tx = $('lbl_text').value.trim(); if (!tx) return say('Paste or type the label text first.');
  run(async () => showParse(await api('POST', '/parse-label', {text: tx})));
}
function saveProduct(e) {
  e.preventDefault();
  const g = id => $(id).value, o = {bc: g('f_bc').trim(), name: g('f_name').trim(), cat: g('f_cat'), qty: g('f_qty'), buy: g('f_buy'), sell: g('f_sell'), mfd: g('f_mfd'), exp: g('f_exp'), min: g('f_min'), sup: g('f_sup').trim(), ph: g('f_ph').trim(), dup_ok: !!($('f_dup') && $('f_dup').checked)};
  run(async () => { if (editId) await api('PUT', '/products/' + editId, o); else await api('POST', '/products', o); say('Product saved.'); await refresh(); go('inv'); });
  return false;
}

V.inv = () => `<div class="card"><div class="tb"><input placeholder="Search name or barcode" value="${esc(inv.q)}" oninput="inv.q=this.value;drawInv()">
  <select onchange="inv.cat=this.value;drawInv()"><option>All</option>${CATS.map(c => `<option ${inv.cat === c ? 'selected' : ''}>${c}</option>`).join('')}</select>
  <select onchange="inv.sort=this.value;drawInv()"><option value="exp" ${inv.sort === 'exp' ? 'selected' : ''}>Sort: expiry</option><option value="name" ${inv.sort === 'name' ? 'selected' : ''}>Sort: name</option><option value="qty" ${inv.sort === 'qty' ? 'selected' : ''}>Sort: quantity</option></select></div><div id="invt"></div></div>`;
AFTER.inv = drawInv;
function drawInv() {
  const k = inv.sort, v = x => typeof x[k] === 'string' ? x[k].toLowerCase() : x[k];
  const r = S.products.filter(p => (inv.cat === 'All' || p.cat === inv.cat) && (p.name + p.bc).toLowerCase().includes(inv.q.toLowerCase())).sort((a, b) => v(a) > v(b) ? 1 : v(a) < v(b) ? -1 : 0);
  $('invt').innerHTML = r.length ? `<div class="tw"><table><tr><th>Product</th><th>Qty</th><th>Expiry</th><th>Status</th><th></th></tr>${r.map(p => `<tr><td><b>${esc(p.name)}</b><br><span class="mut">${esc(p.cat)} · ${esc(p.bc)}</span></td>
   <td><span class="q"><button onclick="adj(${p.id},-1)">−</button><b>${p.qty}</b><button onclick="adj(${p.id},1)">+</button></span></td><td>${esc(p.exp)}<br><span class="mut">${left(p)}</span></td><td>${badge(p)}</td>
   <td><div class="acts"><button class="btn sm s" onclick="edit(${p.id})">Edit</button><button class="btn sm" onclick="sell(${p.id})">Sell 1</button>${me().r === 'Staff' ? '' : `<button class="btn sm d" onclick="del(${p.id})">Delete</button>`}</div></td></tr>`).join('')}</table></div>` : '<p class="mut">No products found. Use Add Product to create one.</p>';
}
function edit(id) { view = 'add'; editId = id; buildChrome(); render(); }
const mutate = (fn, msg) => run(async () => { await fn(); await refresh(); if (view === 'inv') drawInv(); else render(); if (msg) say(msg); });
const adj = (id, d) => mutate(() => api('POST', `/products/${id}/adjust`, {delta: d}));
const sell = id => mutate(() => api('POST', `/products/${id}/sell`, {}), 'Sold 1 unit.');
const del = id => { if (confirm('Delete this product?')) mutate(() => api('DELETE', '/products/' + id), 'Product deleted.'); };

V.alerts = () => {
  const row = p => `<div class="row"><div class="bar ${status(p)}"></div><div class="n"><b>${esc(p.name)}</b><small>${p.qty} in stock · expires ${esc(p.exp)} (${left(p)})</small></div>${badge(p)}</div>`;
  const grp = s => S.products.filter(p => status(p) === s).sort((a, b) => days(a) - days(b));
  const sec = (s, title) => `<div class="card"><h3>${title} (${grp(s).length})</h3>${grp(s).map(row).join('') || '<p class="mut">None.</p>'}</div>`;
  return `<p class="mut"><span class="bd green">Safe: more than 30 days</span> <span class="bd yellow">Expiring soon: 7-30 days</span> <span class="bd red">Urgent: under 7 days</span></p>${sec('expired', '⛔ Expired - remove from shelf')}${sec('red', '🔴 Urgent')}${sec('yellow', '🟡 Expiring soon')}${sec('green', '🟢 Safe')}`;
};

V.disc = () => {
  const items = S.products.filter(p => ['red', 'yellow'].includes(status(p))).sort((a, b) => days(a) - days(b));
  return `<div class="card"><h3>Clear near-expiry stock with an offer</h3>${items.map(p => { const pc = status(p) === 'red' ? 30 : 15;
    return `<div class="row"><div class="bar ${status(p)}"></div><div class="n"><b>${esc(p.name)}</b><small>${p.qty} left · expires in ${left(p)} · now ${inr(p.sell)}</small></div>
    <label style="margin:0;width:90px">Discount %<input id="pc_${p.id}" type="number" min="5" max="70" step="5" value="${pc}"></label><button class="btn sm" onclick="poster(${p.id})">Create poster</button></div>`; }).join('') || '<p class="mut">No near-expiry products right now.</p>'}</div>`;
};
function drawPoster(cv, p, pc) {
  const x = cv.getContext('2d'), np = Math.round(p.sell * (1 - pc / 100));
  x.fillStyle = '#17264a'; x.fillRect(0, 0, 600, 600); x.strokeStyle = '#facc15'; x.lineWidth = 4; x.strokeRect(24, 24, 552, 552);
  x.textAlign = 'center'; x.textBaseline = 'middle';
  const line = (txt, y, size, col) => { while (size > 16) { x.font = `700 ${size}px system-ui, "Noto Sans Kannada", sans-serif`; if (x.measureText(txt).width <= 520) break; size -= 4; } x.font = `700 ${size}px system-ui, "Noto Sans Kannada", sans-serif`; x.fillStyle = col; x.fillText(txt, 300, y); };
  line('SPECIAL OFFER', 90, 44, '#facc15'); line(p.name, 190, 52, '#fff'); line(`${pc}% OFF`, 300, 96, '#22c55e');
  line(`Now ${inr(np)}`, 400, 60, '#fff'); line(`was ${inr(p.sell)}`, 455, 30, '#94a3b8'); line(`Offer ends ${p.exp}`, 510, 28, '#fecaca'); line(S.user.shop, 555, 22, '#94a3b8');
}
function poster(id) {
  const p = S.products.find(q => q.id === id), pc = Math.min(70, Math.max(5, +$('pc_' + id).value || 15)); if (!p) return;
  const text = `🏷️ ${pc}% OFF on ${p.name}! Now ${inr(Math.round(p.sell * (1 - pc / 100)))} (was ${inr(p.sell)}). Hurry, offer ends ${p.exp}. - ${S.user.shop}`;
  openM(`<h3>Offer poster</h3><canvas id="pcv" width="600" height="600"></canvas><div class="acts" style="margin-top:12px"><button class="btn" onclick="dlPoster('${esc(p.name)}')">⬇ Download image</button><a class="btn w" target="_blank" href="${wa('', text)}">Share on WhatsApp</a></div>`);
  drawPoster($('pcv'), p, pc);
  api('POST', '/log', {m: `Offer poster created: ${p.name} ${pc}%`}).then(refresh).catch(() => {});
}
function dlPoster(n) { const a = document.createElement('a'); a.href = $('pcv').toDataURL('image/png'); a.download = n.replace(/\W+/g, '_') + '_offer.png'; a.click(); }

V.low = () => {
  const items = lowList(), open = p => S.reorders.find(r => r.product_id === p.id && r.status !== 'received');
  const msg = p => `Hello ${p.sup || ''}, please send ${Math.max(p.min * 2 - p.qty, 1)} x ${p.name} for ${S.user.shop}. Thank you.`;
  return `<div class="card"><h3>Running low (${items.length})</h3>${items.length ? `<div class="tw"><table><tr><th>Product</th><th>Available</th><th>Minimum</th><th>Reorder</th></tr>${items.map(p => { const r = open(p);
    return `<tr><td><b>${esc(p.name)}</b><br><span class="mut">${esc(p.sup)}</span></td><td>${p.qty}</td><td>${p.min}</td><td><div class="acts">${r ? `<span class="chip ${r.status}">${r.status} (${r.qty})</span>
    <button class="btn sm s" onclick="step(${r.id},'${r.status === 'requested' ? 'ordered' : 'received'}')">${r.status === 'requested' ? 'Mark ordered' : 'Mark received'}</button>` : `<a class="btn sm w" target="_blank" href="${wa(p.ph, msg(p))}" onclick="reorder(${p.id})">Reorder on WhatsApp</a>`}</div></td></tr>`; }).join('')}</table></div>` : '<p class="mut">All products are above their low-stock level. 🎉</p>'}</div>`;
};
const reorder = id => { const p = S.products.find(q => q.id === id); mutate(() => api('POST', '/reorder', {product_id: id, qty: Math.max(p.min * 2 - p.qty, 1)})); };
const step = (id, st) => mutate(() => api('PATCH', '/reorders/' + id, {status: st}), st === 'received' ? 'Stock updated.' : 'Status saved.');

V.staff = () => `<div class="split"><div class="card"><h3>Team</h3>${S.staff.map(s => `<div class="row"><div class="n"><b>${esc(s.n)}</b><small>${esc(s.r)}</small></div><button class="btn sm d" onclick="rmStaff(${s.id})">Remove</button></div>`).join('') || '<p class="mut">No staff yet.</p>'}
  <form onsubmit="return addStaff(event)" style="margin-top:14px"><label>Name<input id="sn" required></label><label>Role<select id="sr"><option>Staff</option><option>Manager</option></select></label><button class="btn">Add staff</button></form></div>
  <div class="card"><h3>Activity log</h3>${S.log.map(l => `<div class="row"><div class="n">${esc(l.m)}<small>${esc(l.by)} · ${esc(l.at)}</small></div></div>`).join('') || '<p class="mut">Nothing yet.</p>'}</div></div>`;
const addStaff = e => { e.preventDefault(); mutate(() => api('POST', '/staff', {n: $('sn').value.trim(), r: $('sr').value}), 'Staff added.'); return false; };
const rmStaff = id => { if (confirm('Remove this staff member?')) mutate(() => api('DELETE', '/staff/' + id)); };

V.rep = () => {
  const c = counts(), tot = S.products.length || 1, sold = S.sales.length, rev = S.sales.reduce((a, s) => a + s.amt, 0), prof = S.sales.reduce((a, s) => a + s.amt - s.cost, 0);
  const near = S.products.filter(p => ['red', 'yellow'].includes(status(p))), nearVal = near.reduce((a, p) => a + p.qty * p.buy, 0), expQty = S.products.filter(p => status(p) === 'expired').reduce((a, p) => a + p.qty, 0);
  const stat = (n, l) => `<div class="card stat"><b>${n}</b><span>${l}</span></div>`;
  return `<div class="grid">${stat(sold, 'Units sold')}${stat(inr(rev), 'Sales value')}${stat(inr(prof), 'Profit on sales')}${stat(expQty, 'Expired units on shelf')}${stat(inr(nearVal), 'Stock value at risk (near expiry)')}</div>
  <div class="split"><div class="card"><h3>Products by status</h3>${Object.keys(LB).map(s => `<div class="hb"><span>${LB[s]}</span><i style="width:${Math.max(1, c[s] / tot * 70)}%;background:${HEX[s]}"></i><b>${c[s]}</b></div>`).join('')}</div>
  <div class="card"><h3>Download</h3><p class="mut">Open the stock list in Excel or Google Sheets.</p><button class="btn" onclick="csv()">⬇ Download stock list (CSV)</button></div></div>`;
};
function csv() {
  const q = v => '"' + String(v ?? '').replace(/"/g, '""') + '"', head = ['Name', 'Category', 'Barcode', 'Qty', 'Min', 'Buy', 'Sell', 'Expiry', 'Status', 'Supplier'];
  const rows = S.products.map(p => [p.name, p.cat, p.bc, p.qty, p.min, p.buy, p.sell, p.exp, LB[status(p)], p.sup].map(q).join(','));
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['\ufeff' + [head.join(','), ...rows].join('\n')], {type: 'text/csv'})); a.download = 'labellens_stock.csv'; a.click();
}

/* ---------- start ---------- */
(async function boot() {
  $('al').value = lang; $('lg').value = lang;
  if (token || (LOCAL && lload().cur)) { try { await enter(); } catch (e) { showAuth(); } }
})();
