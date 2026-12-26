/* ============================================================
   ALFAGR — الفجر ميديكال | واجهة المستخدم
   واجهة واحدة (SPA) بدون مكتبات خارجية، RTL، mobile-first.
   ============================================================ */
'use strict';

/* ---------- أدوات عامة ---------- */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const bdi = v => `<bdi>${esc(v)}</bdi>`;
const today = () => new Date().toLocaleDateString('en-CA');
const monthStart = () => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1).toLocaleDateString('en-CA'); };
const fmt = (v, d = 2) => v == null || v === '' ? '—' : Number(v).toLocaleString('en-US', {minimumFractionDigits: d, maximumFractionDigits: d});
const fmtDate = v => v ? String(v).slice(0, 10) : '—';
const dt = v => v ? String(v).replace('T', ' ').slice(0, 16) : '';

const DOC_LABEL = {IPC:'مستخلص', FINAL_IPC:'مستخلص ختامي', SUP_INV:'فاتورة مورد', RECEIPT:'سند قبض',
  PAYMENT:'سند صرف', JV:'قيد يومية', PR:'طلب شراء', PO:'أمر شراء', GRN:'إذن استلام', TASHWIN:'تشوينات',
  ISSUE:'صرف مخزني', CONTRACT:'عقد', MFG_CONVERT:'تحميل أجور تصنيع', MFG_RECEIPT:'استلام إنتاج تام'};
const DOC_STATUS = {draft:'مسودة', approved:'معتمد', posted:'مرحّل'};
const ROLE_LABEL = {admin:'مدير النظام', finance_mgr:'مدير مالي', accountant:'محاسب', site_eng:'مهندس موقع',
  procurement:'مشتريات', storekeeper:'أمين مخزن', legal:'قانوني', tax:'ضرائب'};
const PARTY_KIND = {client:'عميل', supplier:'مورد', subcontractor:'مقاول باطن', bank:'بنك', employee:'موظف'};
const VATS = [['standard_14','ض.ق.م 14%'],['transitional','انتقالي'],['exempt','معفى']];

/* ---------- أيقونات (SVG مضمّنة) ---------- */
const ico = {
  home:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 10.5 12 3l9 7.5"/><path d="M5.5 9.5V21h13V9.5"/><path d="M9.5 21v-6h5v6"/></svg>',
  docs:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4"/><path d="M10 12h5M10 16h5"/></svg>',
  reports:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20V4"/><path d="M4 20h16"/><path d="M8 16v-5M12.5 16V7M17 16v-8"/></svg>',
  cart:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 4h2l2.2 10.2a2 2 0 0 0 2 1.6h7.4a2 2 0 0 0 2-1.6L21 7H6"/><circle cx="10" cy="20" r="1.4"/><circle cx="18" cy="20" r="1.4"/></svg>',
  box:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 3 3 7.5v9L12 21l9-4.5v-9z"/><path d="M3 7.5 12 12l9-4.5"/><path d="M12 12v9"/></svg>',
  tree:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M5 4v14a2 2 0 0 0 2 2h12"/><path d="M5 9h6M5 14h9M5 19h5"/><rect x="3" y="2.5" width="4" height="4" rx="1"/></svg>',
  master:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/><path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/></svg>',
  settings:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-2.7 1.1 2 2 0 1 1-4 0 1.6 1.6 0 0 0-2.7-1.1l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.6 1.6 0 0 0 3 15a2 2 0 1 1 0-4 1.6 1.6 0 0 0 1.1-2.7l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.6 1.6 0 0 0 9.6 4.4a2 2 0 1 1 4 0 1.6 1.6 0 0 0 2.7 1.1l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1A1.6 1.6 0 0 0 20.4 11a2 2 0 1 1 0 4z"/></svg>',
  plus:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 5v14M5 12h14"/></svg>',
  search:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
  back:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 6l6 6-6 6"/></svg>',
  check:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m5 13 4 4L19 7"/></svg>',
  post:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 12h13"/><path d="m13 6 6 6-6 6"/></svg>',
  users:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="9" cy="8" r="3.2"/><path d="M3.5 20c0-3 2.5-5 5.5-5s5.5 2 5.5 5"/><path d="M17 11a3 3 0 1 0 0-6"/><path d="M17.5 20c0-2.2-1-3.8-2.5-4.6"/></svg>',
  logout:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 8l-4 4 4 4"/><path d="M6 12h9"/></svg>',
  doc:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4"/></svg>',
  clock:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>',
  cash:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3" y="6" width="18" height="12" rx="2"/><circle cx="12" cy="12" r="2.6"/></svg>',
  trend:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 17l5-5 3 3 8-8"/><path d="M15 7h5v5"/></svg>',
  project:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M3 20h18"/><path d="M6 20V9l6-5 6 5v11"/><path d="M10 20v-5h4v5"/></svg>',
  empty:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M4 7h16v12H4z"/><path d="M4 7l2-3h12l2 3"/><path d="M9 12h6"/></svg>',
  edit:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 20h4l10-10-4-4L4 16z"/><path d="M13.5 5.5 18 10"/></svg>'
};

/* ---------- الحالة ---------- */
const S = {
  token: sessionStorage.getItem('alfagr-token') || '',
  role: '', look: null, me: null, toast: null
};

/* ---------- API ---------- */
async function api(path, {method = 'GET', body} = {}) {
  let r;
  try {
    r = await fetch(path, {
      method, headers: {'Content-Type': 'application/json', ...(S.token && {Authorization: 'Bearer ' + S.token})},
      body: body ? JSON.stringify(body) : undefined
    });
  } catch { throw new Error('لا يوجد اتصال بالسيرفر — تحقق من الشبكة'); }
  const data = await r.json().catch(() => ({}));
  if (r.status === 401) { logout(); throw new Error('انتهت الجلسة — سجّل الدخول من جديد'); }
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'تعذر تنفيذ العملية');
  return data;
}

/* ---------- تنبيه عائم ---------- */
let toastTimer = null;
function toast(msg, kind = 'ok') {
  const el = $('#toast');
  if (!el) return;
  el.textContent = msg;
  el.className = 'toast show ' + kind;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = 'toast'; }, 3200);
}

/* ---------- عناصر مشتركة ---------- */
const chip = s => `<span class="chip ${s}">${esc(DOC_STATUS[s] || s)}</span>`;
const kpi = (label, value, hint, icon, tone = '') => `
  <div class="card kpi ${tone}">
    <div class="ico">${icon}</div>
    <div class="label">${esc(label)}</div>
    <div class="value">${value}</div>
    ${hint ? `<div class="hint">${esc(hint)}</div>` : ''}
  </div>`;
const emptyState = (msg, sub) => `<div class="card empty">${ico.empty}<div>${esc(msg)}</div>${sub ? `<div class="tag">${esc(sub)}</div>` : ''}</div>`;

/* ---------- الدخول ---------- */
function loginScreen(err = '') {
  document.body.innerHTML = `
    <div class="login-wrap">
      <form class="login-card" id="loginform">
        <img class="logo" src="logo.png" alt="ALFAGR Medical">
        <h2>الفجر ميديكال</h2>
        <p>ALFAGR Medical — إدارة المشروعات والمستندات والحسابات</p>
        ${err ? `<div class="alert err">${esc(err)}</div>` : ''}
        <label class="field"><span>اسم المستخدم</span>
          <input name="u" autocomplete="username" required autofocus></label>
        <label class="field"><span>كلمة المرور</span>
          <input name="p" type="password" autocomplete="current-password" required></label>
        <button class="btn block" type="submit">دخول</button>
      </form>
    </div>`;
  $('#loginform').onsubmit = async e => {
    e.preventDefault();
    const f = e.target;
    try {
      const r = await api('/login', {method: 'POST', body: {username: f.u.value.trim(), password: f.p.value}});
      S.token = r.token; sessionStorage.setItem('alfagr-token', r.token);
      sessionStorage.setItem('alfagr-user', f.u.value.trim());
      await boot();
    } catch (x) { loginScreen(x.message); }
  };
}

function logout() {
  S.token = ''; S.look = null; sessionStorage.removeItem('alfagr-token');
  loginScreen();
}

/* ---------- الهيكل العام ---------- */
const NAV = [
  {hash: '#/', key: 'home', label: 'الرئيسية', icon: ico.home},
  {hash: '#/projects', key: 'projects', label: 'المشروعات', icon: ico.project},
  {hash: '#/documents', key: 'documents', label: 'المستندات', icon: ico.docs},
  {hash: '#/purchasing', key: 'purchasing', label: 'المشتريات', icon: ico.cart},
  {hash: '#/stock', key: 'stock', label: 'المخزون', icon: ico.box},
  {hash: '#/manufacturing', key: 'manufacturing', label: 'التصنيع', icon: ico.box},
  {hash: '#/tech', key: 'tech', label: 'المكتب الفني', icon: ico.docs},
  {hash: '#/plan', key: 'plan', label: 'التخطيط', icon: ico.clock},
  {hash: '#/accounts', key: 'accounts', label: 'الحسابات', icon: ico.tree},
  {hash: '#/tax', key: 'tax', label: 'الضرائب', icon: ico.cash},
  {hash: '#/treasury', key: 'treasury', label: 'الخزينة', icon: ico.trend},
  {hash: '#/accounting', key: 'accounting', label: 'المحاسبة', icon: ico.clock},
  {hash: '#/sales', key: 'sales', label: 'المبيعات', icon: ico.trend},
  {hash: '#/contracts', key: 'contracts', label: 'المقاولات', icon: ico.project},
  {hash: '#/assistant', key: 'assistant', label: 'المساعد', icon: ico.doc},
  {hash: '#/reports', key: 'reports', label: 'التقارير', icon: ico.reports},
  {hash: '#/master/parties', key: 'master', label: 'البيانات الأساسية', icon: ico.master},
  {hash: '#/settings', key: 'settings', label: 'الإعدادات', icon: ico.settings}
];

function shell(activeKey, toolbar, content) {
  const initials = (S.me?.username || '?').slice(0, 1).toUpperCase();
  document.body.innerHTML = `
    <header class="mainnav">
      <div class="bar">
        <a class="brand" href="#/">
          <img src="logo.png" alt="ALFAGR">
          <div><b>الفجر ميديكال</b><span>ALFAGR Medical</span></div>
        </a>
        <nav class="links">
          ${NAV.map(n => `<a href="${n.hash}" class="${n.key === activeKey ? 'on' : ''}">${n.icon}${esc(n.label)}</a>`).join('')}
        </nav>
        <div class="who">
          <span class="avatar">${esc(initials)}</span>
          <div style="line-height:1.1">
            <div style="font-weight:700;color:var(--ink)">${esc(S.me?.username || '')}</div>
            <div>${esc(ROLE_LABEL[S.role] || S.role)}</div>
          </div>
          <button class="icon-btn" id="logout" title="خروج" style="background:var(--bg);color:var(--muted)">${ico.logout}</button>
        </div>
      </div>
    </header>
    ${toolbar ? `<div class="toolbar-bar"><div class="inner">${toolbar}</div></div>` : ''}
    <main class="wrap" id="view">${content}</main>
    <div class="toast" id="toast"></div>`;
  $('#logout').onclick = logout;
}

/* ---------- التوجيه ---------- */
function route() {
  const h = location.hash || '#/';
  const parts = h.replace(/^#\/?/, '').split('/').filter(Boolean);
  const [a, b] = parts;
  try {
    if (!a) return screenDashboard();
    if (a === 'documents' && b) return screenDocDetail(b).then(() => {
      const host = document.createElement('div');
      host.id = 'att-document';
      const view = document.getElementById('view');
      if (view) { view.appendChild(host); attachmentsPanel('document', +b, host); }
    });
    if (a === 'documents') return screenDocuments();
    if (a === 'new') return screenDocForm(null, b);
    if (a === 'purchasing') return screenPurchasing(b || 'PR');
    if (a === 'stock') return screenStock(b || 'balances');
    if (a === 'manufacturing') return screenManufacturing(b || 'orders');
    if (a === 'tech') return screenTechOffice(b || 'drawings');
    if (a === 'plan') return screenPlan(b || 'gantt');
    if (a === 'price' && b) return screenPrice(b);
    if (a === 'projects' && b) return screenBoq(b);
    if (a === 'projects') return screenProjects();
    if (a === 'master') return screenMaster(b || 'parties');
    if (a === 'accounts') return screenAccounts();
    if (a === 'tax') return screenTax(b || 'VAT');
    if (a === 'treasury') return screenTreasury(b || 'cashflow');
    if (a === 'accounting') return screenAccounting(b || 'journal');
    if (a === 'sales') return screenSales();
    if (a === 'contracts') return screenContracts(b || 'guarantees');
    if (a === 'assistant') return screenAssistant();
    if (a === 'reports') return screenReports();
    if (a === 'users') return screenUsers();
    if (a === 'settings') return screenSettings();
    return screenDashboard();
  } catch (e) {
    shell('', '', `<div class="alert err">${esc(e.message)}</div>`);
  }
}
window.addEventListener('hashchange', route);

/* ============================================================
   لوحة التحكم
   ============================================================ */
async function screenDashboard() {
  shell('home', `<div class="title">لوحة التحكم <small>نظرة سريعة على النشاط</small></div>`,
    `<div class="grid kpis" id="kpis">
      ${kpi('المشروعات', '—', '', ico.project)}
      ${kpi('مستنية اعتماد', '—', '', ico.clock)}
      ${kpi('إيراد الشهر', '—', '', ico.trend)}
      ${kpi('صافي ربح الشهر', '—', '', ico.cash)}
     </div>
     <div class="section-title">إجراءات سريعة</div>
     <div class="card pad"><div class="btn-row">
       <a class="btn" href="#/new">${ico.plus} مستند جديد</a>
       <a class="btn soft" href="#/documents">${ico.docs} كل المستندات</a>
       <a class="btn ghost" href="#/reports">${ico.reports} التقارير</a>
     </div></div>
     <div class="section-title">آخر الحركات <small>أحدث المستندات</small></div>
     <div id="recent"><div class="card pad"><div class="skeleton"></div></div></div>`);

  const [docs, is] = await Promise.all([
    api('/api/documents').catch(() => ({documents: [], summary: {}})),
    api(`/reports/income-statement?date_from=${monthStart()}&date_to=${today()}`).catch(() => null)
  ]);
  const sm = docs.summary || {};
  const revenue = is ? (is.lines || []).find(l => l.section === 'revenue')?.amount : null;
  const net = is ? is.net_profit : null;
  $('#kpis').innerHTML = [
    kpi('المشروعات', fmt(sm.projects, 0), 'إجمالي المشروعات المسجلة', ico.project),
    kpi('مستنية اعتماد', fmt(sm.pending, 0), 'مسودات تحتاج اعتماد', ico.clock),
    kpi('إيراد الشهر', revenue == null ? '—' : fmt(revenue), is ? 'من قائمة الدخل لهذا الشهر' : 'للمحاسب والمدير المالي', ico.trend),
    kpi('صافي ربح الشهر', net == null ? '—' : fmt(net), is ? 'بعد التكاليف والمصروفات' : 'للمحاسب والمدير المالي', ico.cash)
  ].join('');

  const recent = (docs.documents || []).slice(0, 5);
  $('#recent').innerHTML = recent.length ? `<div class="card rows">${recent.map(d => `
    <a class="row-item" href="#/documents/${d.id}" style="border-bottom:1px solid var(--line)">
      <div class="row-top">
        <div class="row-title">${esc(DOC_LABEL[d.doc_type] || d.doc_type)} — ${bdi(d.doc_no)}</div>
        ${chip(d.status)}
      </div>
      <div class="row-meta">
        <span>${esc(d.project || 'بدون مشروع')}</span>
        <span>${bdi(fmtDate(d.doc_date))}</span>
        ${+d.total ? `<span class="row-amount">${bdi(fmt(d.total))}</span>` : ''}
      </div>
    </a>`).join('')}</div>` : emptyState('لا توجد مستندات بعد', 'ابدأ بـ«مستند جديد»');
}

/* ============================================================
   المستندات — قائمة
   ============================================================ */
const docState = {q: '', status: '', type: '', from: '', to: '', sort: 'new', page: 1, per: 10, rows: [], summary: {}};

async function screenDocuments() {
  shell('documents',
    `<div class="title">المستندات <small>${docState.rows.length ? docState.rows.length + ' مستند' : ''}</small></div>
     <div class="search">${ico.search}<input id="q" placeholder="ابحث برقم المستند أو المشروع أو الطرف" value="${esc(docState.q)}"></div>
     <select class="compact" id="f-status">
       <option value="">كل الحالات</option>
       ${Object.entries(DOC_STATUS).map(([k, v]) => `<option value="${k}" ${docState.status === k ? 'selected' : ''}>${v}</option>`).join('')}
     </select>
     <select class="compact" id="f-type"><option value="">كل الأنواع</option></select>
     <select class="compact" id="f-sort">
       <option value="new" ${docState.sort === 'new' ? 'selected' : ''}>الأحدث</option>
       <option value="old" ${docState.sort === 'old' ? 'selected' : ''}>الأقدم</option>
       <option value="amount" ${docState.sort === 'amount' ? 'selected' : ''}>الأعلى قيمة</option>
     </select>
     <a class="btn sm" href="#/new">${ico.plus} جديد</a>`,
    `<div id="doclist"><div class="card pad"><div class="skeleton"></div></div></div>`);

  const bind = () => {
    $('#q').oninput = e => { docState.q = e.target.value; docState.page = 1; renderDocList(); };
    $('#f-status').onchange = e => { docState.status = e.target.value; docState.page = 1; renderDocList(); };
    $('#f-type').onchange = e => { docState.type = e.target.value; docState.page = 1; renderDocList(); };
    $('#f-sort').onchange = e => { docState.sort = e.target.value; renderDocList(); };
  };
  bind();

  const d = await api('/api/documents');
  docState.rows = d.documents || [];
  docState.summary = d.summary || {};
  const types = [...new Set(docState.rows.map(x => x.doc_type))].sort();
  $('#f-type').innerHTML = '<option value="">كل الأنواع</option>' +
    types.map(t => `<option value="${t}" ${docState.type === t ? 'selected' : ''}>${esc(DOC_LABEL[t] || t)}</option>`).join('');
  renderDocList();
}

function filteredDocs() {
  const q = docState.q.trim().toLowerCase();
  let rows = docState.rows.filter(x =>
    (!docState.status || x.status === docState.status) &&
    (!docState.type || x.doc_type === docState.type) &&
    (!docState.from || x.doc_date >= docState.from) &&
    (!docState.to || x.doc_date <= docState.to) &&
    (!q || [x.doc_no, x.project, x.party, DOC_LABEL[x.doc_type]].some(v => String(v || '').toLowerCase().includes(q))));
  rows.sort((a, b) => docState.sort === 'old' ? a.id - b.id : docState.sort === 'amount' ? (+b.total || 0) - (+a.total || 0) : b.id - a.id);
  return rows;
}

function renderDocList() {
  const rows = filteredDocs();
  const total = rows.length;
  const pages = Math.max(1, Math.ceil(total / docState.per));
  if (docState.page > pages) docState.page = pages;
  const start = (docState.page - 1) * docState.per;
  const pageRows = rows.slice(start, start + docState.per);

  if (!docState.rows.length) {
    $('#doclist').innerHTML = emptyState('لا توجد مستندات بعد', 'اضغط «جديد» لإنشاء أول مستند');
    return;
  }
  if (!total) {
    $('#doclist').innerHTML = emptyState('لا توجد نتائج مطابقة', 'جرّب تغيير كلمة البحث أو الفلاتر');
    return;
  }
  $('#doclist').innerHTML = `
    <div class="card table-wrap">
      <table class="data docs-table">
        <thead><tr><th>النوع</th><th>الرقم</th><th class="hide-sm">المشروع</th><th class="hide-sm">التاريخ</th><th>القيمة</th><th>الحالة</th></tr></thead>
        <tbody>
        ${pageRows.map(d => `
          <tr onclick="location.hash='#/documents/${d.id}'" style="cursor:pointer">
            <td>${esc(DOC_LABEL[d.doc_type] || d.doc_type)}</td>
            <td>${bdi(d.doc_no)}<span class="chip-inline">${chip(d.status)}</span></td>
            <td class="hide-sm">${esc(d.project || '—')}</td>
            <td class="hide-sm">${bdi(fmtDate(d.doc_date))}</td>
            <td class="num">${+d.total ? bdi(fmt(d.total)) : '—'}</td>
            <td class="hide-sm">${chip(d.status)}</td>
          </tr>`).join('')}
        </tbody>
      </table>
    </div>
    <div class="btn-row" style="justify-content:space-between;align-items:center;margin-top:10px">
      <span class="tag">${start + 1}–${Math.min(start + docState.per, total)} من ${total}</span>
      <span class="btn-row">
        <button class="btn sm ghost" id="prev" ${docState.page === 1 ? 'disabled' : ''}>السابق</button>
        <button class="btn sm ghost" id="next" ${docState.page === pages ? 'disabled' : ''}>التالي</button>
      </span>
    </div>`;
  $('#prev').onclick = () => { docState.page--; renderDocList(); };
  $('#next').onclick = () => { docState.page++; renderDocList(); };
}

/* ============================================================
   تفاصيل المستند (شاشة سجل)
   ============================================================ */
async function screenDocDetail(id) {
  shell('documents', `<div class="title"><a href="#/documents" class="btn sm ghost">${ico.back} رجوع</a></div>`,
    `<div class="card pad"><div class="skeleton"></div></div>`);
  const d = await api('/documents/' + id);
  const x = d.document || {};
  const canApprove = x.status === 'draft' && ['finance_mgr', 'admin'].includes(S.role);
  const canPost = x.status === 'approved' && ['finance_mgr', 'accountant', 'admin'].includes(S.role);
  const lines = d.lines || [];
  const je = d.journal || [];
  const jl = d.journal_lines || [];

  shell('documents', `
    <div class="title">
      <a href="#/documents" class="btn sm ghost">${ico.back} رجوع</a>
      <span>${esc(DOC_LABEL[x.doc_type] || x.doc_type)} — ${bdi(x.doc_no)}</span>
      ${chip(x.status)}
    </div>
    <div class="btn-row">
      ${canApprove ? `<button class="btn sm" id="act-approve">${ico.check} اعتماد</button>` : ''}
      ${canPost ? `<button class="btn sm" id="act-post">${ico.post} ترحيل</button>` : ''}
      ${['IPC','FINAL_IPC'].includes(x.doc_type) ? `<button class="btn sm soft" id="act-print">طباعة المستخلص</button>` : ''}
      ${x.doc_type === 'PO' ? `<button class="btn sm soft" id="act-grn">${ico.box} إنشاء استلام</button>` : ''}
      ${x.doc_type === 'GRN' ? `<button class="btn sm soft" id="act-inv">${ico.docs} إنشاء فاتورة مورد</button>` : ''}
    </div>`,
    `<div class="grid" style="grid-template-columns:1fr;gap:12px">
      <div class="card pad">
        <div class="section-title" style="margin-top:0">بيانات المستند</div>
        <div class="grid" style="grid-template-columns:1fr 1fr;gap:6px 14px;font-size:13.5px">
          <div><span class="tag">المشروع</span><div>${esc(x.project_name || '—')}</div></div>
          <div><span class="tag">الطرف</span><div>${esc(x.party_name || '—')}</div></div>
          <div><span class="tag">التاريخ</span><div>${bdi(fmtDate(x.doc_date))}</div></div>
          <div><span class="tag">القيمة</span><div>${bdi(fmt(lines.reduce((s, l) => s + (+l.qty || 0) * (+l.unit_price || 0), 0)))}</div></div>
          <div><span class="tag">أنشأه</span><div>${esc(x.created_by_name || '—')}</div></div>
          <div><span class="tag">اعتمده</span><div>${esc(x.approved_by || '—')}</div></div>
          <div><span class="tag">رحّله</span><div>${esc(x.posted_by || '—')}</div></div>
          <div><span class="tag">ض.ق.م المستخلص</span><div>${x.project_vat_inclusive ? 'شاملة (تُستخرج من الإجمالي)' : 'غير شاملة (تُضاف)'}</div></div>
          ${x.notes ? `<div style="grid-column:1/-1"><span class="tag">ملاحظات</span><div>${esc(x.notes)}</div></div>` : ''}
        </div>
      </div>
      <div class="card">
        <div class="section-title" style="margin:0;padding:12px 14px 6px">بنود المستند</div>
        <div class="table-wrap"><table class="data">
          <thead><tr><th>البند</th><th>الكمية</th><th>سعر الوحدة</th><th>الإجمالي</th><th>مدين</th><th>دائن</th></tr></thead>
          <tbody>${lines.map(l => `<tr>
            <td>${esc(l.item_name || l.item_code || l.account_code || '—')}</td>
            <td class="num">${l.qty != null ? bdi(l.qty) : '—'}</td>
            <td class="num">${l.unit_price != null ? bdi(fmt(l.unit_price)) : '—'}</td>
            <td class="num">${l.line_total ? bdi(fmt(l.line_total)) : '—'}</td>
            <td class="num">${l.debit ? bdi(fmt(l.debit)) : '—'}</td>
            <td class="num">${l.credit ? bdi(fmt(l.credit)) : '—'}</td></tr>`).join('') || '<tr><td colspan="6">لا توجد بنود</td></tr>'}</tbody>
        </table></div>
      </div>
      ${(d.deductions || []).length ? `<div class="card">
        <div class="section-title" style="margin:0;padding:12px 14px 6px">الاستقطاعات</div>
        <div class="table-wrap"><table class="data">
          <thead><tr><th>النوع</th><th>الحساب</th><th>النسبة</th><th>سابق</th><th>حالي</th><th>كلي</th></tr></thead>
          <tbody>${d.deductions.map(x => `<tr>
            <td>${esc(x.type_name)}</td>
            <td>${bdi(x.account_code || '—')}</td>
            <td class="num">${x.calc === 'percent' ? bdi(x.rate) + '%' : 'مبلغ ثابت'}</td>
            <td class="num">${+x.prev_amount ? bdi(fmt(x.prev_amount)) : '—'}</td>
            <td class="num">${+x.cur_amount ? bdi(fmt(x.cur_amount)) : '—'}</td>
            <td class="num">${+x.total_amount ? bdi(fmt(x.total_amount)) : '—'}</td>
          </tr>`).join('')}
          <tr style="font-weight:700">
            <td colspan="4">إجمالي الاستقطاعات (حالي)</td>
            <td class="num">${bdi(fmt(d.deductions_total))}</td>
            <td class="num">صافي المستحق: ${bdi(fmt(d.net_amount))}</td>
          </tr>
          ${(d.totals && +d.totals.vat > 0) ? `<tr style="font-weight:700">
            <td colspan="4">ض.ق.م ${bdi(fmt((+d.totals.rate || 0) * 100, 0))}% (تُضاف على المستخلص)</td>
            <td class="num">${bdi(fmt(d.totals.vat))}</td>
            <td class="num">الإجمالي المستحق: ${bdi(fmt(d.totals.total_due))}</td>
          </tr>` : ''}
          ${(d.totals && +d.totals.vat === 0 && d.document.doc_type === 'IPC') ? `<tr>
            <td colspan="6" class="muted">بدون ض.ق.م — يتحملها المقاول العام طبقاً للنظام القديم</td>
          </tr>` : ''}</tbody>
        </table></div>
      </div>` : ''}
      <div class="card pad">
        <div class="section-title" style="margin-top:0">سلسلة المستند</div>
        <div style="font-size:13.5px;display:grid;gap:6px">
          <div><span class="tag">المصدر</span> ${(d.source_docs || []).length
            ? d.source_docs.map(sd => `<a href="#/documents/${sd.id}">${esc(DOC_LABEL[sd.doc_type] || sd.doc_type)} ${bdi(sd.doc_no)}</a>`).join(' • ')
            : '<span class="muted">— لا يوجد (مستند أساسي)</span>'}</div>
          <div><span class="tag">المستندات المتفرعة</span> ${(d.derived_docs || []).length
            ? d.derived_docs.map(dd => `<a href="#/documents/${dd.id}">${esc(DOC_LABEL[dd.doc_type] || dd.doc_type)} ${bdi(dd.doc_no)}</a>`).join(' • ')
            : '<span class="muted">— لا يوجد</span>'}</div>
        </div>
      </div>
      <div class="card">
        <div class="section-title" style="margin:0;padding:12px 14px 6px">القيد المحاسبي</div>
        ${je.length ? je.map(e => `<div style="padding:0 14px 6px" class="tag">قيد #${e.id} — ${bdi(fmtDate(e.entry_date))} — ${esc(e.status)}${e.posted_by ? ' • رحّله ' + esc(e.posted_by) : ''}${e.posted_at ? ' • ' + bdi(dt(e.posted_at)) : ''}</div>`).join('') +
          `<div class="table-wrap"><table class="data"><thead><tr><th>الحساب</th><th>مدين</th><th>دائن</th></tr></thead>
           <tbody>${jl.map(l => `<tr><td>${bdi(l.account_code)} — ${esc(l.account_name || '')}</td><td class="num">${bdi(fmt(l.debit))}</td><td class="num">${bdi(fmt(l.credit))}</td></tr>`).join('')}</tbody></table></div>`
        : '<div class="empty">لا يوجد قيد محاسبي — المستند لم يُرحّل بعد</div>'}
      </div>
    </div>`);

  if (canApprove) $('#act-approve').onclick = async () => {
    try { await api(`/documents/${id}/approve`, {method: 'POST'}); toast('تم اعتماد المستند'); route(); }
    catch (e) { toast(e.message, 'err'); }
  };
  const makeFrom = (target, lines) => {
    sessionStorage.setItem('alfagr-src', JSON.stringify({
      target_type: target, id: x.id, doc_no: x.doc_no, doc_type: x.doc_type,
      project_id: x.project_id, party_id: x.party_id,
      lines: lines.map(l => ({item_code: l.item_code, qty: +l.qty, unit_price: +l.unit_price, source_line: l.id}))
    }));
    W = null;
    location.hash = '#/new/' + target;
  };
  if ($('#act-print')) $('#act-print').onclick = () => printIpc(d, x);
  if ($('#act-grn')) $('#act-grn').onclick = () => makeFrom('GRN', lines);
  if ($('#act-inv')) $('#act-inv').onclick = () => makeFrom('SUP_INV', lines);
  if (canPost) $('#act-post').onclick = async () => {
    try { await api(`/documents/${id}/post`, {method: 'POST'}); toast('تم ترحيل المستند'); route(); }
    catch (e) { toast(e.message, 'err'); }
  };
}

/* ============================================================
   إنشاء مستند — معالج خطوة بخطوة
   ============================================================ */
const DOC_META = {
  IPC: {project: 1, lines: 'items', deductions: 1},
  FINAL_IPC: {project: 1, lines: 'items', deductions: 1},
  SUP_INV: {project: 1, party: 'supplier', lines: 'items'},
  PR: {project: 1, lines: 'items'},
  PO: {project: 1, party: 'supplier', lines: 'items'},
  GRN: {project: 1, party: 'supplier', lines: 'items', warehouse: 1},
  ISSUE: {project: 1, lines: 'items', warehouse: 1},
  RECEIPT: {project: 1, party: 'client', cash: 1, contra: 'ar', amount: 1},
  PAYMENT: {project: 1, party: 'supplier', cash: 1, contra: 'ap', amount: 1},
  JV: {lines: 'jv'}
};
const DRAFT_KEY = 'alfagr-draft';
let W = null;

const loadDraft = () => { try { return JSON.parse(localStorage.getItem(DRAFT_KEY) || 'null'); } catch { return null; } };
const saveDraft = () => { try { localStorage.setItem(DRAFT_KEY, JSON.stringify(W)); } catch {} };
const clearDraft = () => { try { localStorage.removeItem(DRAFT_KEY); } catch {} };

function newWizard(type) {
  const types = availableDocTypes();
  const w = {
    step: 1,
    type: type && types.includes(type) ? type : null,
    header: {doc_date: today(), project_id: '', party_id: '', cash_account: '', contra_account: '', amount: ''},
    lines: [{item_code: '', qty: 1, unit_price: ''}],
    ts: Date.now()
  };
  if (w.type) w.step = 2;
  const meta = DOC_META[w.type];
  if (meta && meta.deductions) {
    w.deds = (S.look?.deduction_types || []).filter(t => t.is_active).map(t => ({
      type_code: t.code, name: t.name, calc: t.calc, rate: +t.rate || 0,
      prev_amount: '', cur_amount: ''
    }));
  }
  const raw = sessionStorage.getItem('alfagr-src');
  if (raw && type) {
    try {
      const src = JSON.parse(raw);
      if (src && src.target_type === type) {
        w.source = {id: src.id, doc_no: src.doc_no, doc_type: src.doc_type};
        w.header.project_id = src.project_id || '';
        w.header.party_id = src.party_id || '';
        if (src.lines && src.lines.length) w.lines = src.lines;
        sessionStorage.removeItem('alfagr-src');
      }
    } catch (e) {}
  }
  return w;
}
function availableDocTypes() {
  return ((S.look?.doc_types) || []).filter(t => DOC_META[t]);
}

function screenDocForm(_x, type) {
  const draft = loadDraft();
  if (!W) {
    if (draft && draft.header && !type) {
      shell('documents', `<div class="title">مستند جديد</div>`, `
        <div class="card pad">
          <div class="alert info">لديك مسودة غير محفوظة (${esc(DOC_LABEL[draft.type] || 'مستند')} — ${bdi(fmtDate(draft.header.doc_date))}).</div>
          <div class="btn-row">
            <button class="btn" id="resume">استكمال المسودة</button>
            <button class="btn ghost" id="fresh">بدء مستند جديد</button>
          </div>
        </div>`);
      $('#resume').onclick = () => { W = draft; renderWizard(); };
      $('#fresh').onclick = () => { clearDraft(); W = newWizard(type); renderWizard(); };
      return;
    }
    W = draft && !type ? draft : newWizard(type);
  }
  if (type && W.type !== type && !W.header.amount && W.lines.length <= 1 && !W.lines[0].item_code) { W = newWizard(type); }
  renderWizard();
}

function stepBar() {
  return `<div class="stepper">${[1, 2, 3, 4].map(i => `<div class="${W.step >= i ? 'on' : ''}"></div>`).join('')}</div>`;
}

function wizardCanNext() {
  if (W.step === 1) return !!W.type;
  if (W.step === 3 && W.lines && W.lines.some(l => l.boq_line_id)) return W.lines.some(l => +l.qty > 0);
  if (W.step === 2) {
    const m = DOC_META[W.type];
    if (m.amount && !(+W.header.amount > 0)) return false;
    if (['IPC', 'PR'].includes(W.type) && !W.header.project_id) return false;
    if (m.party && !W.header.party_id) return false;
    if (m.cash && !W.header.cash_account) return false;
    return true;
  }
  return true;
}
function syncNext() { const b = $('#w-next'); if (b) b.disabled = !wizardCanNext(); }


/* بطاقة استقطاعات المستخلص: كل نوع بنسبته، والحالي يقدر المستخدم يعدّله */
function dedAmount(d, gross) {
  if (d.calc === 'percent') return Math.round((+gross || 0) * (+d.rate || 0)) / 100;
  return +d.cur_amount || 0;
}
function deductionCard(gross) {
  const rows = (W.deds || []).map((d, i) => `
    <tr>
      <td>${esc(d.name)}</td>
      <td class="num">${d.calc === 'percent' ? `<input type="number" step="0.01" min="0" style="width:80px" data-d="rate" data-i="${i}" value="${esc(d.rate)}"> %` : `<input type="number" step="0.01" min="0" style="width:110px" data-d="cur_amount" data-i="${i}" value="${esc(d.cur_amount)}">`}</td>
      <td class="num">${d.calc === 'percent' ? `<input type="number" step="0.01" min="0" style="width:120px" data-d="cur_amount" data-i="${i}" value="${esc(d.cur_amount === '' ? dedAmount(d, gross) : d.cur_amount)}">` : '—'}</td>
      <td class="num"><input type="number" step="0.01" min="0" style="width:120px" data-d="prev_amount" data-i="${i}" value="${esc(d.prev_amount)}"></td>
    </tr>`).join('');
  const curTotal = (W.deds || []).reduce((s, d) => s + (+(d.cur_amount === '' ? dedAmount(d, gross) : d.cur_amount) || 0), 0);
  return `<div class="card pad" style="margin-top:12px">
    <div class="section-title" style="margin-top:0">الاستقطاعات</div>
    <div class="table-wrap"><table class="data">
      <thead><tr><th>النوع</th><th>النسبة</th><th>المبلغ الحالي</th><th>السابق</th></tr></thead>
      <tbody>${rows || '<tr><td colspan="4">لا توجد أنواع استقطاعات معرّفة — تُعرَّف من الإعدادات</td></tr>'}</tbody>
    </table></div>
    <div class="btn-row" style="margin-top:8px">
      <span class="tag">إجمالي الاستقطاعات: <b>${bdi(fmt(curTotal))}</b></span>
      <span class="tag" style="margin-inline-start:auto">صافي المستحق: <b>${bdi(fmt((+gross || 0) - curTotal))}</b></span>
    </div></div>`;
}
function renderWizard() {
  saveDraft();
  const types = availableDocTypes();
  if (!types.length) {
    shell('documents', `<div class="title">مستند جديد</div>`,
      `<div class="alert err">دورك لا يملك صلاحية إنشاء مستندات — تُنشأ بحساب المحاسب أو مهندس الموقع وتُعتمد من المدير المالي.</div>`);
    return;
  }
  const m = W.type ? DOC_META[W.type] : null;
  let body = '';

  if (W.step === 1) {
    body = `<div class="card pad">
      <div class="section-title" style="margin-top:0">نوع المستند</div>
      <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(150px,1fr))">
        ${types.map(t => `<button class="btn ${W.type === t ? '' : 'soft'}" data-type="${t}" style="justify-content:flex-start">${ico.doc} ${esc(DOC_LABEL[t] || t)}</button>`).join('')}
      </div></div>`;
  } else if (W.step === 2) {
    const partyPool = (S.look.parties || []).filter(p => p.kind === m.party);
    body = `<div class="card pad">
      <div class="section-title" style="margin-top:0">بيانات ${esc(DOC_LABEL[W.type])}</div>
      <div class="grid" style="grid-template-columns:1fr;gap:0 14px" id="formgrid">
        <label class="field"><span>التاريخ <b class="req">*</b></span>
          <input type="date" id="h-date" value="${esc(W.header.doc_date)}" required></label>
        ${m.project ? `<label class="field"><span>المشروع ${W.type === 'IPC' || W.type === 'PR' ? '<b class="req">*</b>' : ''}</span>
          <select id="h-project"><option value="">— بدون —</option>
          ${(S.look.projects || []).map(p => `<option value="${p.id}" ${String(W.header.project_id) === String(p.id) ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}</select></label>` : ''}
        ${m.party ? `<label class="field"><span>${esc(PARTY_KIND[m.party])} <b class="req">*</b></span>
          <select id="h-party"><option value="">— اختر —</option>
          ${partyPool.map(p => `<option value="${p.id}" ${String(W.header.party_id) === String(p.id) ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}</select></label>` : ''}
        ${m.cash ? `<label class="field"><span>حساب النقدية/البنك <b class="req">*</b></span>
          <select id="h-cash">${(S.look.cash_accounts || []).map(a => `<option value="${esc(a.code)}" ${W.header.cash_account === a.code ? 'selected' : ''}>${esc(a.code)} — ${esc(a.name)}</option>`).join('')}</select></label>` : ''}
        ${m.contra ? `<label class="field"><span>الحساب المقابل <b class="req">*</b></span>
          <select id="h-contra">${((m.contra === 'ar' ? S.look.ar_accounts : S.look.ap_accounts) || []).map(a => `<option value="${esc(a.code)}" ${W.header.contra_account === a.code ? 'selected' : ''}>${esc(a.code)} — ${esc(a.name)}</option>`).join('')}</select></label>` : ''}
        ${m.amount ? `<label class="field"><span>المبلغ <b class="req">*</b></span>
          <input type="number" min="0.01" step="0.01" id="h-amount" value="${esc(W.header.amount)}" placeholder="0.00"></label>` : ''}
      </div></div>`;
  } else if (W.step === 3) {
    const rows = W.lines.map((l, i) => l.boq_line_id ? `
      <tr>
        <td>${esc(l.description)}${l.uom ? ` <span class="tag">${esc(l.uom)}</span>` : ''}</td>
        <td class="num">${bdi(fmt(l.contract_qty))}</td>
        <td class="num">${bdi(fmt(l.prev_qty || 0))}</td>
        <td class="num"><input type="number" min="0" step="0.001" style="width:110px" data-f="qty" data-i="${i}" value="${esc(l.qty)}"></td>
        <td class="num"><input type="number" min="0" step="0.001" style="width:100px" data-f="tashwinat" data-i="${i}" value="${esc(l.tashwinat ?? '')}"></td>
        <td class="num">${bdi(fmt(l.unit_price))}</td>
        <td class="num">${bdi(fmt((+l.qty || 0) * (+l.unit_price || 0)))}</td>
      </tr>` : m.lines === 'jv' ? `
      <div class="card pad" style="margin-bottom:8px" data-row="${i}">
        <label class="field"><span>الحساب</span><select data-f="account_code" data-i="${i}">
          ${(S.look.accounts || []).map(a => `<option value="${esc(a.code)}" ${l.account_code === a.code ? 'selected' : ''}>${esc(a.code)} — ${esc(a.name)}</option>`).join('')}</select></label>
        <div class="field-row">
          <label class="field"><span>مدين</span><input type="number" step="0.01" min="0" data-f="debit" data-i="${i}" value="${esc(l.debit ?? '')}"></label>
          <label class="field"><span>دائن</span><input type="number" step="0.01" min="0" data-f="credit" data-i="${i}" value="${esc(l.credit ?? '')}"></label>
        </div>
        ${W.lines.length > 2 ? `<button class="btn sm ghost" data-del="${i}">حذف البند</button>` : ''}
      </div>` : `
      <div class="card pad" style="margin-bottom:8px" data-row="${i}">
        <label class="field"><span>الصنف</span><select data-f="item_code" data-i="${i}">
          ${(S.look.items || []).map(it => `<option value="${esc(it.code)}" ${l.item_code === it.code ? 'selected' : ''}>${esc(it.name)} (${esc(it.uom)})</option>`).join('')}</select></label>
        <div class="field-row">
          <label class="field"><span>الكمية</span><input type="number" min="0.001" step="0.001" data-f="qty" data-i="${i}" value="${esc(l.qty ?? 1)}"></label>
          <label class="field"><span>سعر الوحدة</span><input type="number" min="0" step="0.01" data-f="unit_price" data-i="${i}" value="${esc(l.unit_price ?? '')}"></label>
        </div>
        ${W.type === 'ISSUE' ? `<label class="field"><span>بند التكلفة <b class="req">*</b></span>
          <select data-f="cost_code" data-i="${i}">
            <option value="">— اختر بند التكلفة —</option>
            ${(S.look.cost_codes || []).filter(c => c.is_active && String(c.project_id) === String(W.header.project_id)).map(c => `<option value="${esc(c.code)}" ${l.cost_code === c.code ? 'selected' : ''}>${esc(c.code)} — ${esc(c.name)}</option>`).join('')}
          </select></label>` : ''}
        ${m.warehouse ? `<label class="field"><span>المخزن <b class="req">*</b></span>
          <select data-f="warehouse_id" data-i="${i}">
            ${(S.look.warehouses || []).map(w => `<option value="${w.id}" ${String(l.warehouse_id) === String(w.id) ? 'selected' : ''}>${esc(w.name)}</option>`).join('')}
          </select></label>` : ''}
        ${W.lines.length > 1 ? `<button class="btn sm ghost" data-del="${i}">حذف البند</button>` : ''}
      </div>`).join('');
    const total = m.lines === 'jv' ? null : W.lines.reduce((s, l) => s + (+l.qty || 0) * (+l.unit_price || 0), 0);
    const boqMode = W.lines.some(l => l.boq_line_id);
    body = `<div class="card pad">
      <div class="section-title" style="margin-top:0">${boqMode ? 'بيان الأعمال (من المقايسة)' : 'البنود'}</div>
      ${boqMode ? `<div class="table-wrap"><table class="data">
        <thead><tr><th>بيان البند</th><th>الكمية التعاقدية</th><th>المنفذ سابقًا</th><th>المنفذ حاليًا</th><th>التشوينات</th><th>سعر الوحدة</th><th>القيمة الحالية</th></tr></thead>
        <tbody>${rows}</tbody></table></div>` : rows}
      <div class="btn-row">
        ${boqMode ? '' : `<button class="btn soft" id="addline">${ico.plus} إضافة بند</button>`}
        ${total != null ? `<span class="tag" style="margin-inline-start:auto">الإجمالي: <b>${bdi(fmt(total))}</b></span>` : ''}
      </div></div>
      ${m.deductions ? deductionCard(total) : ''}`;
  } else {
    const h = W.header;
    const proj = (S.look.projects || []).find(p => String(p.id) === String(h.project_id));
    const party = (S.look.parties || []).find(p => String(p.id) === String(h.party_id));
    const total = m.amount ? (+h.amount || 0) : W.lines.reduce((s, l) => s + (+l.qty || 0) * (+l.unit_price || 0), 0);
    body = `<div class="card pad">
      <div class="section-title" style="margin-top:0">مراجعة وحفظ</div>
      <div class="grid" style="grid-template-columns:1fr 1fr;gap:6px 14px;font-size:13.5px">
        <div><span class="tag">النوع</span><div>${esc(DOC_LABEL[W.type])}</div></div>
        <div><span class="tag">التاريخ</span><div>${bdi(fmtDate(h.doc_date))}</div></div>
        <div><span class="tag">المشروع</span><div>${esc(proj?.name || '—')}</div></div>
        <div><span class="tag">الطرف</span><div>${esc(party?.name || '—')}</div></div>
        ${m.cash ? `<div><span class="tag">النقدية</span><div>${bdi(h.cash_account || '—')}</div></div>` : ''}
        ${m.contra ? `<div><span class="tag">المقابل</span><div>${bdi(h.contra_account || '—')}</div></div>` : ''}
        <div><span class="tag">القيمة</span><div><b>${bdi(fmt(total))}</b></div></div>
        <div><span class="tag">عدد البنود</span><div>${m.amount ? 1 : W.lines.length}</div></div>
      </div>
      <div class="alert info" style="margin-top:12px">سيُحفظ المستند كمسودة، ثم يُعتمد من المدير المالي، وبعدها يُرحّل.</div>
    </div>`;
  }

  const canNext = wizardCanNext();

  shell('documents', `
    <div class="title"><a href="#/documents" class="btn sm ghost">${ico.back} إلغاء</a>
      <span>مستند جديد ${W.type ? '— ' + esc(DOC_LABEL[W.type]) : ''}</span></div>`,
    `${stepBar()}
     <div id="wizard">${body}</div>
     <div class="card pad" style="position:sticky;bottom:8px;margin-top:12px;display:flex;gap:8px;justify-content:space-between">
       <button class="btn ghost" id="w-back" ${W.step === 1 ? 'disabled' : ''}>السابق</button>
       ${W.step < 4 ? `<button class="btn" id="w-next" ${canNext ? '' : 'disabled'}>التالي</button>`
                    : `<button class="btn" id="w-save">${ico.check} حفظ كمسودة</button>`}
     </div>`);

  // ربط الأحداث
  $$('#wizard [data-type]').forEach(b => b.onclick = () => { W.type = b.dataset.type; W.step = 2; renderWizard(); });
  if (W.step === 2) {
    const bind = (id, key, cast = v => v) => { const el = $('#' + id); if (el) el.onchange = () => { W.header[key] = cast(el.value); saveDraft(); syncNext(); }; };
    bind('h-date', 'doc_date'); bind('h-project', 'project_id'); bind('h-party', 'party_id');
    bind('h-cash', 'cash_account'); bind('h-contra', 'contra_account'); bind('h-amount', 'amount');
    if (m.contra && !W.header.contra_account) {
      W.header.contra_account = ((m.contra === 'ar' ? S.look.ar_accounts : S.look.ap_accounts) || [])[0]?.code || '';
    }
    if (m.cash && !W.header.cash_account) W.header.cash_account = (S.look.cash_accounts || [])[0]?.code || '';
  }
  if (W.step === 3) {
    $$('#wizard [data-f]').forEach(el => el.onchange = () => {
      const i = +el.dataset.i, f = el.dataset.f;
      W.lines[i][f] = el.value; saveDraft();
      if (W.lines[i].boq_line_id) renderWizard();
    });
    $$('#wizard [data-del]').forEach(b => b.onclick = () => { W.lines.splice(+b.dataset.del, 1); renderWizard(); });
    if ($('#addline')) $('#addline').onclick = () => {
      W.lines.push(DOC_META[W.type].lines === 'jv' ? {account_code: '', debit: '', credit: ''} : {item_code: '', qty: 1, unit_price: ''});
      renderWizard();
    };
    $$('#wizard [data-d]').forEach(el => el.onchange = () => {
      const i = +el.dataset.i, f = el.dataset.d;
      W.deds[i][f] = el.value; saveDraft(); renderWizard();
    });
  }
  $('#w-back').onclick = () => { W.step--; renderWizard(); };
  const nx = $('#w-next'); if (nx) nx.onclick = async () => {
    if (W.step === 2 && ['IPC', 'FINAL_IPC'].includes(W.type) && W.header.project_id && !W.boqLoaded) {
      try {
        const b = await api('/api/boq?project_id=' + W.header.project_id);
        const lines = (b.lines || []).filter(x => +x.contract_qty > 0 || +x.done_qty > 0);
        if (lines.length) {
          W.lines = lines.map(x => ({
            boq_line_id: x.id, description: x.description, uom: x.uom,
            contract_qty: +x.contract_qty, unit_price: +x.unit_price,
            prev_qty: +x.done_qty, qty: '', item_code: null
          }));
        }
        W.boqLoaded = true;
      } catch (e) { toast('تعذر تحميل المقايسة: ' + e.message, 'err'); }
    }
    if (W.step === 3) {
      const jv = DOC_META[W.type].lines === 'jv';
      const keep = W.lines.filter(l => jv ? ((+l.debit > 0) || (+l.credit > 0)) : ((+l.qty > 0) && (+l.unit_price > 0)));
      if (!keep.length) { toast('أضف بنداً واحداً على الأقل بقيمة أكبر من صفر'); return; }
      W.lines = keep;
    }
    W.step++; renderWizard();
  };
  const sv = $('#w-save'); if (sv) sv.onclick = () => saveWizard();
}

async function saveWizard() {
  const m = DOC_META[W.type];
  const body = {doc_type: W.type, doc_no: W.type + '-' + Date.now(), doc_date: W.header.doc_date, lines: []};
  if (W.header.project_id) body.project_id = +W.header.project_id;
  if (W.header.party_id) body.party_id = +W.header.party_id;
  if (m.cash) body.cash_account = W.header.cash_account;
  if (m.contra) body.contra_account = W.header.contra_account;
  if (m.deductions && (W.deds || []).length) {
    const gross = W.lines.reduce((s, l) => s + (+l.qty || 0) * (+l.unit_price || 0), 0);
    body.deductions = W.deds
      .map(d => {
        const cur = +(d.cur_amount === '' ? dedAmount(d, gross) : d.cur_amount) || 0;
        const prev = +d.prev_amount || 0;
        return {type_code: d.type_code, rate: +d.rate || 0, base_amount: gross, prev_amount: prev,
                cur_amount: cur, total_amount: prev + cur};
      })
      .filter(d => true);
  }
  if (m.amount) body.lines.push({qty: 1, unit_price: +W.header.amount});
  else W.lines.forEach(l => {
    if (m.lines === 'jv') body.lines.push({account_code: l.account_code || (S.look.accounts || [])[0]?.code, debit: +(l.debit || 0), credit: +(l.credit || 0)});
    else {
      const row = {item_code: l.item_code || (S.look.items || [])[0]?.code, qty: +(l.qty || 1), unit_price: +(l.unit_price || 0), project_id: body.project_id};
      if (m.warehouse) row.warehouse_id = +(l.warehouse_id || (S.look.warehouses || [])[0]?.id || 0) || null;
      if (W.type === 'ISSUE') row.cost_code = l.cost_code || null;
      if (l.source_line) row.source_line = +l.source_line;
      if (l.boq_line_id) {
        row.boq_line_id = +l.boq_line_id;
        row.cur_qty = +l.qty || 0;
        row.prev_qty = +l.prev_qty || 0;
        row.total_qty = (+l.prev_qty || 0) + (+l.qty || 0);
        if (l.tashwinat !== '' && l.tashwinat != null) row.tashwinat = +l.tashwinat;
        row.prev_pct = +l.contract_qty ? Math.round(((+l.prev_qty || 0) / +l.contract_qty) * 10000) / 100 : 0;
        row.cur_pct = +l.contract_qty ? Math.round((((+l.prev_qty || 0) + (+l.qty || 0)) / +l.contract_qty) * 10000) / 100 : 0;
      }
      body.lines.push(row);
    }
  });
  try {
    const r = await api('/documents', {method: 'POST', body});
    clearDraft(); W = null;
    toast('تم حفظ المستند كمسودة');
    location.hash = '#/documents/' + r.id;
  } catch (e) { toast(e.message, 'err'); }
}

/* ============================================================
   المشروعات
   ============================================================ */
async function screenProjects() {
  shell('projects',
    `<div class="title">المشروعات <small>العقود وحالتها</small></div>
     ${(S.look.can_edit_master) ? `<a class="btn sm" href="#/master/projects">${ico.plus} مشروع</a>` : ''}`,
    `<div id="plist"><div class="card pad"><div class="skeleton"></div></div></div>`);
  const rows = await api('/projects');
  if (!rows.length) { $('#plist').innerHTML = emptyState('لا توجد مشروعات', 'أضف مشروعًا من البيانات الأساسية'); return; }
  const canApproveContract = ['admin', 'finance_mgr'].includes(S.role);
  $('#plist').innerHTML = `<div class="rows">${rows.map(p => `
    <div class="card pad">
      <div class="row-top">
        <div class="row-title">${bdi(p.code)} — ${esc(p.name)}</div>
        ${p.contract_status === 'approved' ? '<span class="chip posted">العقد معتمد</span>' : '<span class="chip draft">العقد تحت المراجعة</span>'}
      </div>
      <div class="row-meta">
        <span>${esc(p.client_name || 'بدون عميل')}</span>
        <span>القيمة: <b>${bdi(fmt(p.contract_value))}</b></span>
        <span>${bdi(fmtDate(p.contract_date))}</span>
      </div>
      <div class="btn-row" style="margin-top:8px">
        ${p.contract_status !== 'approved' && canApproveContract ? `<button class="btn sm" data-approve-contract="${p.id}">${ico.check} اعتماد العقد</button>` : ''}
        ${S.look.can_edit_master ? `<button class="btn sm ghost" data-edit-project="${p.id}">${ico.edit} تعديل</button>` : ''}
        <button class="btn sm soft" data-att-contract="${p.id}">مرفقات العقد</button>
      </div>
      <div id="att-contract-${p.id}"></div>
    </div>`).join('')}</div>`;
  $$('#plist [data-approve-contract]').forEach(b => b.onclick = async () => {
    try { await api(`/projects/${b.dataset.approveContract}/approve-contract`, {method: 'POST'}); toast('تم اعتماد العقد'); route(); }
    catch (e) { toast(e.message, 'err'); }
  });
  $$('#plist [data-edit-project]').forEach(b => b.onclick = () => location.hash = '#/master/projects');
  $$('#plist [data-att-contract]').forEach(b => b.onclick = () => {
    const box = document.getElementById('att-contract-' + b.dataset.attContract);
    if (box && box.dataset.open === '1') { box.innerHTML = ''; box.dataset.open = '0'; return; }
    if (box) box.dataset.open = '1';
    attachmentsPanel('contract', +b.dataset.attContract, box);
  });
}

/* ============================================================
   البيانات الأساسية
   ============================================================ */
const MD = {
  parties: {title: 'العملاء والموردون', path: '/parties', key: 'id',
    fields: [{n: 'kind', l: 'النوع', t: 'select', r: 1, o: () => Object.entries(PARTY_KIND)},
             {n: 'name', l: 'الاسم', r: 1}, {n: 'tax_id', l: 'الرقم الضريبي'}, {n: 'phone', l: 'الهاتف'},
             {n: 'email', l: 'البريد الإلكتروني', t: 'email'}, {n: 'address', l: 'العنوان', t: 'textarea'}],
    label: r => `${PARTY_KIND[r.kind] || r.kind} — ${r.name}`,
    cols: [['kind', 'النوع', r => PARTY_KIND[r.kind] || r.kind], ['name', 'الاسم', r => r.name], ['phone', 'الهاتف', r => r.phone || '—'], ['tax_id', 'الرقم الضريبي', r => r.tax_id || '—']]},
  projects: {title: 'المشروعات', path: '/projects', key: 'id',
    fields: [{n: 'code', l: 'الكود', r: 1}, {n: 'name', l: 'اسم المشروع', r: 1},
             {n: 'client_id', l: 'العميل', t: 'select', r: 1, o: () => (S.look.clients || []).map(c => [c.id, c.name])},
             {n: 'contract_value', l: 'قيمة العقد', t: 'number', r: 1, step: '0.01', min: '0'},
             {n: 'contract_date', l: 'تاريخ العقد', t: 'date', r: 1},
             {n: 'vat_regime', l: 'النظام الضريبي', t: 'select', r: 1, o: () => VATS},
             {n: 'retention_pct', l: 'نسبة المحتجزات %', t: 'number', step: '0.01', min: '0', max: '100'},
             {n: 'tashwin_pct', l: 'نسبة التشوينات %', t: 'number', step: '0.01', min: '0', max: '100'},
             {n: 'site_location', l: 'موقع العمل'},
             {n: 'ipc_vat_mode', l: 'ض.ق.م على المستخلص', t: 'select', r: 1,
              o: () => [['none', 'بدون ض.ق.م — يتحملها المقاول العام'], ['standard_14', 'ض.ق.م 14% تُضاف على المستخلص']]},
             {n: 'ipc_vat_base', l: 'وعاء الضريبة (لو فيه ض.ق.م)', t: 'select',
              o: () => [['gross', 'الإجمالي قبل الاستقطاعات'], ['net', 'الصافي بعد الاستقطاعات']]},
             {n: 'ipc_vat_inclusive', l: 'مبالغ المستخلص شاملة الضريبة', t: 'check'}],
    label: r => `${r.code} — ${r.name}`,
    cols: [['code', 'الكود', r => r.code], ['name', 'المشروع', r => r.name], ['client_name', 'العميل', r => r.client_name || '—'],
           ['contract_value', 'القيمة', r => fmt(r.contract_value)], ['contract_status', 'العقد', r => r.contract_status === 'approved' ? 'معتمد' : 'تحت المراجعة'],
           ['ipc_vat_mode', 'ض.ق.م المستخلص', r => r.ipc_vat_mode === 'standard_14'
              ? (r.ipc_vat_inclusive ? 'شاملة (تُستخرج)' : (r.ipc_vat_base === 'net' ? '14% على الصافي' : '14% على الإجمالي'))
              : 'بدون — على المقاول العام']]},
  items: {title: 'الأصناف', path: '/items', key: 'code',
    fields: [{n: 'code', l: 'الكود', r: 1}, {n: 'name', l: 'الاسم', r: 1}, {n: 'uom', l: 'وحدة القياس', r: 1},
             {n: 'category', l: 'المجموعة', list: 'categories'},
             {n: 'stock_account', l: 'حساب المخزون', t: 'select', empty: 1, o: () => (S.look.inventory_accounts || []).map(a => [a.code, a.code + ' — ' + a.name])}],
    label: r => `${r.code} — ${r.name}`,
    cols: [['code', 'الكود', r => r.code], ['name', 'الصنف', r => r.name], ['uom', 'الوحدة', r => r.uom], ['category', 'المجموعة', r => r.category || '—']]},
  warehouses: {title: 'المخازن', path: '/warehouses', key: 'id',
    fields: [{n: 'name', l: 'اسم المخزن', r: 1},
             {n: 'project_id', l: 'المشروع (اتركه فاضي للمخزن الرئيسي)', t: 'select', empty: 1, o: () => (S.look.projects || []).map(p => [p.id, p.name])}],
    label: r => r.name,
    cols: [['name', 'المخزن', r => r.name], ['project_name', 'المشروع', r => r.project_name || 'المخزن الرئيسي']]}
};
let mdKind = 'parties', mdRows = [], mdEdit = null;

async function screenMaster(kind) {
  mdKind = MD[kind] ? kind : 'parties';
  const meta = MD[mdKind];
  shell('master', `
    <div class="title">البيانات الأساسية <small>${esc(meta.title)}</small></div>
    <select class="compact" id="md-kind">${Object.entries(MD).map(([k, v]) => `<option value="${k}" ${k === mdKind ? 'selected' : ''}>${esc(v.title)}</option>`).join('')}</select>
    <div class="search">${ico.search}<input id="md-q" placeholder="بحث"></div>
    ${S.look.can_edit_master ? `<button class="btn sm" id="md-add">${ico.plus} إضافة</button>` : ''}`,
    `<div id="md-list"><div class="card pad"><div class="skeleton"></div></div></div>`);
  $('#md-kind').onchange = e => location.hash = '#/master/' + e.target.value;
  $('#md-q').oninput = () => renderMaster();
  if (S.look.can_edit_master) $('#md-add').onclick = () => masterSheet(null);
  await loadMaster();
}

async function loadMaster() {
  S.look = await api('/api/lookups');
  mdRows = await api(MD[mdKind].path);
  renderMaster();
}

function renderMaster() {
  const meta = MD[mdKind];
  const q = ($('#md-q')?.value || '').trim().toLowerCase();
  const rows = mdRows.filter(r => !q || meta.label(r).toLowerCase().includes(q));
  if (!mdRows.length) {
    $('#md-list').innerHTML = emptyState('لا توجد بيانات بعد', S.look.can_edit_master ? 'اضغط «إضافة» لبدء الإدخال' : 'الإضافة للمدير أو المدير المالي');
    return;
  }
  $('#md-list').innerHTML = `<div class="card table-wrap"><table class="data">
    <thead><tr>${meta.cols.map(c => `<th>${esc(c[1])}</th>`).join('')}<th></th></tr></thead>
    <tbody>${rows.map(r => `<tr>
      ${meta.cols.map(c => `<td>${c[2](r) == null ? '—' : (typeof c[2](r) === 'number' ? bdi(fmt(c[2](r))) : esc(c[2](r)))}</td>`).join('')}
      <td>${S.look.can_edit_master ? `<button class="btn sm ghost" data-edit="${esc(r[meta.key])}">${ico.edit}</button>` : ''}</td>
    </tr>`).join('')}</tbody></table></div>`;
  $$('#md-list [data-edit]').forEach(b => b.onclick = () => {
    const row = mdRows.find(r => String(r[meta.key]) === String(b.dataset.edit));
    if (row) masterSheet(row);
  });
}

function masterSheet(row) {
  const meta = MD[mdKind];
  mdEdit = row;
  const f = (x) => {
    const val = row && row[x.n] != null ? row[x.n] : '';
    const req = x.r ? 'required' : '';
    if (x.t === 'select') {
      const opts = (x.o() || []).map(([v, l]) => `<option value="${esc(v)}" ${String(v) === String(val) ? 'selected' : ''}>${esc(l)}</option>`).join('');
      return `<label class="field"><span>${x.l}${x.r ? ' *' : ''}</span><select name="${x.n}" ${req}>${x.empty ? '<option value="">— بدون —</option>' : ''}${opts}</select></label>`;
    }
    if (x.t === 'textarea') return `<label class="field"><span>${x.l}</span><textarea name="${x.n}" rows="2">${esc(val)}</textarea></label>`;
    if (x.t === 'check') return `<label class="field"><span>${x.l}</span><select name="${x.n}"><option value="false" ${!val ? 'selected' : ''}>غير شاملة (تُضاف على الإجمالي)</option><option value="true" ${val ? 'selected' : ''}>شاملة (تُستخرج من الإجمالي)</option></select></label>`;
    return `<label class="field"><span>${x.l}${x.r ? ' *' : ''}</span><input name="${x.n}" type="${x.t || 'text'}" value="${esc(val)}" ${x.step ? `step="${x.step}"` : ''} ${x.min ? `min="${x.min}"` : ''} ${req}></label>`;
  };
  const host = document.createElement('div');
  host.className = 'sheet';
  host.innerHTML = `<form class="inner" id="mdsheet">
      <div class="section-title" style="margin-top:0">${row ? 'تعديل' : 'إضافة'} — ${esc(meta.title)}</div>
      ${meta.fields.map(f).join('')}
      <div class="btn-row" style="justify-content:flex-end">
        <button type="button" class="btn ghost" id="md-cancel">إلغاء</button>
        <button class="btn" type="submit">حفظ</button>
      </div></form>`;
  document.body.appendChild(host);
  $('#md-cancel').onclick = () => host.remove();
  $('#mdsheet').onsubmit = async e => {
    e.preventDefault();
    const form = e.target, body = {};
    for (const x of meta.fields) {
      let v = form[x.n] ? form[x.n].value : '';
      if (x.t === 'number') { if (v === '') continue; v = Number(v); }
      else if (x.t === 'check') v = v === 'true';
      else if (x.n === 'client_id' || x.n === 'project_id') v = v === '' ? null : Number(v);
      body[x.n] = v;
    }
    try {
      const url = row ? `${meta.path}/${encodeURIComponent(row[meta.key])}` : meta.path;
      await api(url, {method: row ? 'PUT' : 'POST', body});
      host.remove(); toast('تم الحفظ'); await loadMaster();
    } catch (e2) { toast(e2.message, 'err'); }
  };
}

/* ============================================================
   التقارير
   ============================================================ */
let rpKind = 'tb', rpCsv = null, rpPeriods = [];

async function screenReports() {
  shell('reports',
    `<div class="title">التقارير <small>الفترة المالية</small></div>
     <select class="compact" id="rp-period"><option value="">— حسب التواريخ —</option></select>
     <input type="date" class="compact" id="rp-from" title="من">
     <input type="date" class="compact" id="rp-to" title="إلى">
     <select class="compact" id="rp-kind">
       <option value="tb" ${rpKind === 'tb' ? 'selected' : ''}>ميزان المراجعة</option>
       <option value="is" ${rpKind === 'is' ? 'selected' : ''}>قائمة الدخل</option>
       <option value="bs" ${rpKind === 'bs' ? 'selected' : ''}>الميزانية العمومية</option>
     </select>
     <button class="btn sm ghost" id="rp-csv">تصدير CSV</button>`,
    `<div id="rp-out"><div class="card pad"><div class="skeleton"></div></div></div>`);

  try {
    rpPeriods = await api('/reports/periods');
    const sel = $('#rp-period');
    sel.innerHTML = '<option value="">— حسب التواريخ —</option>' +
      rpPeriods.map(p => `<option value="${p.id}">من ${p.start_date} إلى ${p.end_date}</option>`).join('');
    const cur = rpPeriods.find(p => p.start_date <= today() && p.end_date >= today()) || rpPeriods[0];
    if (cur) sel.value = String(cur.id);
    sel.onchange = () => runReport();
    $('#rp-from').onchange = () => { $('#rp-period').value = ''; runReport(); };
    $('#rp-to').onchange = () => { $('#rp-period').value = ''; runReport(); };
    $('#rp-kind').onchange = e => { rpKind = e.target.value; runReport(); };
    $('#rp-csv').onclick = exportCsv;
    await runReport();
  } catch (e) {
    $('#rp-out').innerHTML = `<div class="alert err">${esc(e.message)}</div>`;
  }
}

async function runReport() {
  const pid = $('#rp-period').value, from = $('#rp-from').value, to = $('#rp-to').value;
  const qs = pid ? ('period_id=' + pid) : (from && to ? `date_from=${from}&date_to=${to}` : '');
  $('#rp-out').innerHTML = '<div class="card pad"><div class="skeleton"></div></div>';
  try {
    if (rpKind === 'tb') {
      const r = await api('/reports/trial-balance' + (qs ? '?' + qs : ''));
      const rows = r.rows || [];
      rpCsv = [['كود', 'الحساب', 'افتتاحي مدين', 'افتتاحي دائن', 'حركة مدين', 'حركة دائن', 'ختامي مدين', 'ختامي دائن']];
      $('#rp-out').innerHTML = `<div class="card">
        <div class="section-title" style="margin:0;padding:12px 14px 4px">ميزان المراجعة <small>من ${bdi(r.period.start_date)} إلى ${bdi(r.period.end_date)}</small></div>
        <div class="table-wrap"><table class="data">
          <thead><tr><th>كود</th><th>الحساب</th><th>افتتاحي مدين</th><th>افتتاحي دائن</th><th>حركة مدين</th><th>حركة دائن</th><th>ختامي مدين</th><th>ختامي دائن</th></tr></thead>
          <tbody>${rows.map(x => `<tr><td>${bdi(x.account_code)}</td><td>${esc(x.account_name)}</td>
            <td class="num">${fmt(x.opening_debit)}</td><td class="num">${fmt(x.opening_credit)}</td>
            <td class="num">${fmt(x.period_debit)}</td><td class="num">${fmt(x.period_credit)}</td>
            <td class="num">${fmt(x.closing_debit)}</td><td class="num">${fmt(x.closing_credit)}</td></tr>`).join('') ||
            '<tr><td colspan="8">لا توجد حركة في الفترة</td></tr>'}</tbody>
          <tfoot><tr><td colspan="2">الإجمالي</td><td></td><td></td>
            <td class="num">${fmt(r.totals.period_debit)}</td><td class="num">${fmt(r.totals.period_credit)}</td>
            <td class="num">${fmt(r.totals.closing_debit)}</td><td class="num">${fmt(r.totals.closing_credit)}</td></tr></tfoot>
        </table></div></div>`;
      rows.forEach(x => rpCsv.push([x.account_code, x.account_name, x.opening_debit, x.opening_credit, x.period_debit, x.period_credit, x.closing_debit, x.closing_credit]));
      rpCsv.push(['', 'الإجمالي', '', '', r.totals.period_debit, r.totals.period_credit, r.totals.closing_debit, r.totals.closing_credit]);
    } else if (rpKind === 'is') {
      const r = await api('/reports/income-statement' + (qs ? '?' + qs : ''));
      const rows = r.lines || [];
      rpCsv = [['البند', 'المبلغ']];
      $('#rp-out').innerHTML = `<div class="card">
        <div class="section-title" style="margin:0;padding:12px 14px 4px">قائمة الدخل <small>من ${bdi(r.period.start_date)} إلى ${bdi(r.period.end_date)}</small></div>
        <div class="table-wrap"><table class="data">
          <thead><tr><th>البند</th><th>المبلغ</th></tr></thead>
          <tbody>${rows.map(x => `<tr${['gross', 'net'].includes(x.section) ? ' style="font-weight:700"' : ''}>
            <td>${esc(x.label)}</td><td class="num">${fmt(x.amount)}</td></tr>`).join('') || '<tr><td colspan="2">لا توجد بيانات</td></tr>'}</tbody>
        </table></div></div>`;
      rows.forEach(x => rpCsv.push([x.label, x.amount]));
    } else {
      const q = pid ? ('period_id=' + pid) : (to ? ('as_of=' + to) : '');
      const r = await api('/reports/balance-sheet' + (q ? '?' + q : ''));
      const rows = r.rows || [];
      rpCsv = [['القسم', 'الكود', 'البند', 'المبلغ']];
      $('#rp-out').innerHTML = `<div class="card">
        <div class="section-title" style="margin:0;padding:12px 14px 4px">الميزانية العمومية <small>كما في ${bdi(r.as_of)}</small></div>
        <div class="table-wrap"><table class="data">
          <thead><tr><th>البند</th><th>المبلغ</th></tr></thead>
          <tbody>${rows.map(x => `<tr${x.level === 1 ? ' style="font-weight:700"' : ''}>
            <td style="padding-inline-start:${6 + (x.level || 1) * 12}px">${esc(x.name)}</td>
            <td class="num">${fmt(x.amount)}</td></tr>`).join('') || '<tr><td colspan="2">لا توجد بيانات</td></tr>'}</tbody>
          <tfoot><tr><td>الفرق (يجب أن يكون صفرًا)</td><td class="num">${fmt(r.totals.difference)}</td></tr></tfoot>
        </table></div></div>`;
      rows.forEach(x => rpCsv.push([x.section, x.code, x.name, x.amount]));
    }
  } catch (e) {
    $('#rp-out').innerHTML = `<div class="alert err">${esc(e.message)}</div>`;
    rpCsv = null;
  }
}

function exportCsv() {
  if (!rpCsv) { toast('لا يوجد تقرير للتصدير', 'err'); return; }
  const csv = '\uFEFF' + rpCsv.map(r => r.map(c => {
    const v = c == null ? '' : String(c);
    return /[",\n;]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
  }).join(',')).join('\n');
  const blob = new Blob([csv], {type: 'text/csv;charset=utf-8'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `report-${rpKind}-${today()}.csv`;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

/* ============================================================
   المستخدمون
   ============================================================ */
async function screenUsers() {
  if (S.role !== 'admin') {
    shell('settings', `<div class="title">المستخدمون</div>`, `<div class="alert err">إدارة المستخدمين لمدير النظام فقط.</div>`);
    return;
  }
  shell('settings',
    `<div class="title">المستخدمون <small>إضافة وتفعيل الحسابات</small></div>
     <button class="btn sm" id="u-add">${ico.plus} مستخدم</button>`,
    `<div id="ulist"><div class="card pad"><div class="skeleton"></div></div></div>`);
  const rows = await api('/admin/users');
  $('#ulist').innerHTML = `<div class="card table-wrap"><table class="data">
    <thead><tr><th>المستخدم</th><th>الدور</th><th>الحالة</th></tr></thead>
    <tbody>${rows.map(u => `<tr><td>${esc(u.username)}</td><td>${esc(ROLE_LABEL[u.role] || u.role)}</td>
      <td>${u.is_active ? '<span class="chip posted">مفعّل</span>' : '<span class="chip muted">موقوف</span>'}</td></tr>`).join('')}</tbody>
  </table></div>`;
  $('#u-add').onclick = () => {
    const host = document.createElement('div');
    host.className = 'sheet';
    host.innerHTML = `<form class="inner" id="usheet">
      <div class="section-title" style="margin-top:0">مستخدم جديد</div>
      <label class="field"><span>اسم المستخدم *</span><input name="username" required autocomplete="off"></label>
      <label class="field"><span>كلمة المرور *</span><input name="password" type="password" required autocomplete="new-password"></label>
      <label class="field"><span>الدور *</span><select name="role" required>
        ${Object.entries(ROLE_LABEL).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select></label>
      <div class="btn-row" style="justify-content:flex-end">
        <button type="button" class="btn ghost" id="u-cancel">إلغاء</button>
        <button class="btn" type="submit">حفظ</button>
      </div></form>`;
    document.body.appendChild(host);
    $('#u-cancel').onclick = () => host.remove();
    $('#usheet').onsubmit = async e => {
      e.preventDefault();
      const f = e.target;
      try {
        await api('/admin/users', {method: 'POST', body: {username: f.username.value.trim(), password: f.password.value, role: f.role.value}});
        host.remove(); toast('تمت إضافة المستخدم'); route();
      } catch (e2) { toast(e2.message, 'err'); }
    };
  };
}

/* ============================================================
   الإعدادات
   ============================================================ */
async function loadBackups() {
  try {
    const d = await api('/api/backups');
    const rows = d.backups || [];
    $('#bak-list').innerHTML = rows.length ? `<div class="table-wrap"><table class="data docs-table">
      <thead><tr><th>التاريخ</th><th>النوع</th><th>الحجم</th><th class="hide-sm">جداول</th><th class="hide-sm">صفوف</th><th></th></tr></thead>
      <tbody>${rows.map(b => `<tr>
        <td>${bdi(dt(b.created_at))}</td>
        <td>${b.kind === 'manual' ? 'يدوية' : b.kind === 'nightly' ? 'تلقائية' : esc(b.kind)}</td>
        <td class="num">${bdi((b.size_bytes / 1024).toFixed(0))} ك.ب</td>
        <td class="num hide-sm">${b.table_count}</td>
        <td class="num hide-sm">${b.row_count}</td>
        <td><a class="btn sm soft" href="/api/backups/${b.id}/download">تنزيل</a></td>
      </tr>`).join('')}</tbody></table></div>
      <div class="tag" style="margin-top:6px">${esc(d.storage)} — يُحفظ آخر ${d.keep} نسخة.</div>`
      : `<div class="tag">لا توجد نسخ بعد — اضغط «نسخة احتياطية الآن».</div>`;
    if (d.auto_created) toast('أُنشئت نسخة تلقائية لهذا اليوم');
  } catch (e) { $('#bak-list').innerHTML = `<div class="alert err">${esc(e.message)}</div>`; }
}

function screenSettings() {
  shell('settings', `<div class="title">الإعدادات <small>الحساب والنظام</small></div>`, `
    <div class="card pad">
      <div class="section-title" style="margin-top:0">حسابي</div>
      <ul class="list-plain">
        <li><span>المستخدم</span><b>${esc(S.me?.username || '')}</b></li>
        <li><span>الدور</span><b>${esc(ROLE_LABEL[S.role] || S.role)}</b></li>
      </ul>
      <div class="btn-row" style="margin-top:12px">
        ${S.role === 'admin' ? `<a class="btn soft" href="#/users">${ico.users} إدارة المستخدمين</a>` : ''}
        <button class="btn ghost" id="set-logout">${ico.logout} خروج</button>
      </div>
    </div>
    <div class="card pad" style="margin-top:12px">
      <div class="section-title" style="margin-top:0">أنواع استقطاعات المستخلصات</div>
      <div id="ded-list"><div class="skeleton"></div></div>
      <div class="btn-row" style="margin-top:10px">
        <button class="btn soft" id="ded-add">${ico.plus} نوع جديد</button>
      </div>
    </div>
    <div class="card pad" style="margin-top:12px">
      <div class="section-title" style="margin-top:0">بنود التكلفة (مراكز التكلفة)</div>
      <div class="tag">كل بند تكلفة تابع لمشروع. الصرف المخزني والمصروفات بتطلب بند تكلفة عشان التكلفة تتوزع صح.</div>
      <div id="cc-list" style="margin-top:8px"><div class="skeleton"></div></div>
      <div class="btn-row" style="margin-top:10px">
        <button class="btn soft" id="cc-add">${ico.plus} بند تكلفة جديد</button>
      </div>
    </div>
    <div class="card pad" style="margin-top:12px">
      <div class="section-title" style="margin-top:0">النسخ الاحتياطي</div>
      <div class="tag">النسخ تُحفظ داخل قاعدة البيانات نفسها، فتبقى بعد أي إعادة نشر أو إعادة تشغيل للخدمة.</div>
      <div id="bak-list" style="margin-top:8px"><div class="skeleton"></div></div>
      <div class="btn-row" style="margin-top:10px">
        <button class="btn" id="bak-new">نسخة احتياطية الآن</button>
      </div>
    </div>
    <div class="card pad" style="margin-top:12px">
      <div class="section-title" style="margin-top:0">عن النظام</div>
      <ul class="list-plain">
        <li><span>الشركة</span><b>ALFAGR Medical</b></li>
        <li><span>الإصدار</span><b>النسخة المدموجة — المرحلة 1</b></li>
        <li><span>الاستضافة</span><b>Render</b></li>
      </ul>
    </div>`);
  $('#set-logout').onclick = logout;
  loadDeductionTypes();
  loadCostCodes();
  if ($('#bak-list')) {
    loadBackups();
    $('#bak-new').onclick = async () => {
      try {
        const r = await api('/api/backup', {method: 'POST', body: {note: 'نسخة يدوية'}});
        toast('تم إنشاء نسخة — ' + (r.size_bytes / 1024).toFixed(0) + ' كيلوبايت');
        loadBackups();
      } catch (e) { toast(e.message, 'err'); }
    };
  }
}

async function loadDeductionTypes() {
  const box = $('#ded-list');
  if (!box) return;
  let types = [];
  try { types = (await api('/api/deduction-types')).types || []; } catch (e) { box.innerHTML = `<div class="alert err">${esc(e.message)}</div>`; return; }
  S.look.deduction_types = types;
  const canEdit = ['admin', 'finance_mgr'].includes(S.role);
  box.innerHTML = `<div class="table-wrap"><table class="data">
    <thead><tr><th>الكود</th><th>الاسم</th><th>النوع</th><th>النسبة</th><th>الحساب المدين</th><th></th></tr></thead>
    <tbody>${types.map(t => `<tr>
      <td>${bdi(t.code)}</td>
      <td>${esc(t.name)}</td>
      <td>${t.calc === 'percent' ? 'نسبة' : 'مبلغ ثابت'}</td>
      <td class="num">${t.calc === 'percent' ? bdi(t.rate) + '%' : '—'}</td>
      <td>${bdi(t.account_code || '—')} ${esc(t.account_name || '')}</td>
      <td>${canEdit ? `<button class="btn sm ghost" data-ded="${esc(t.code)}">تعديل</button>` : ''}</td>
    </tr>`).join('')}</tbody></table></div>`;
  $$('[data-ded]').forEach(b => b.onclick = () => deductionSheet(types.find(t => t.code === b.dataset.ded)));
  const add = $('#ded-add');
  if (add) add.onclick = () => deductionSheet(null);
}

async function deductionSheet(t) {
  const accs = (S.look.accounts || []);
  const accOptions = (await api('/api/accounts')).accounts || accs;
  const sheet = document.createElement('div');
  sheet.className = 'sheet';
  sheet.innerHTML = `<div class="inner">
    <div class="section-title" style="margin-top:0">${t ? 'تعديل نوع استقطاع' : 'نوع استقطاع جديد'}</div>
    <label class="field"><span>الكود *</span><input name="code" value="${esc(t?.code || '')}" ${t ? 'disabled' : ''}></label>
    <label class="field"><span>الاسم *</span><input name="name" value="${esc(t?.name || '')}"></label>
    <div class="field-row">
      <label class="field"><span>الطريقة</span><select name="calc">
        <option value="percent" ${t?.calc === 'percent' ? 'selected' : ''}>نسبة من قيمة الأعمال</option>
        <option value="fixed" ${t?.calc === 'fixed' ? 'selected' : ''}>مبلغ ثابت</option></select></label>
      <label class="field"><span>النسبة %</span><input type="number" step="0.01" min="0" name="rate" value="${esc(t?.rate ?? 0)}"></label>
    </div>
    <label class="field"><span>الحساب المدين</span><select name="account_code">
      <option value="">— بدون —</option>
      ${accOptions.filter(a => a.is_postable).map(a => `<option value="${esc(a.code)}" ${t?.account_code === a.code ? 'selected' : ''}>${esc(a.code)} — ${esc(a.name)}</option>`).join('')}
    </select></label>
    <label class="field"><span>الترتيب</span><input type="number" name="sort_order" value="${esc(t?.sort_order ?? 10)}"></label>
    <div class="btn-row" style="margin-top:12px">
      <button class="btn" id="ded-save">حفظ</button>
      <button class="btn ghost" id="ded-cancel">إلغاء</button>
    </div></div>`;
  document.body.appendChild(sheet);
  sheet.querySelector('#ded-cancel').onclick = () => sheet.remove();
  sheet.querySelector('#ded-save').onclick = async () => {
    const g = n => sheet.querySelector(`[name=${n}]`).value;
    try {
      await api('/api/deduction-types', {method: 'POST', body: {
        code: g('code').trim().toUpperCase(), name: g('name').trim(), calc: g('calc'),
        rate: +g('rate') || 0, account_code: g('account_code') || null,
        sort_order: +g('sort_order') || 0, is_active: true
      }});
      sheet.remove(); toast('تم الحفظ'); loadDeductionTypes();
    } catch (e) { toast(e.message, 'err'); }
  };
}

async function loadCostCodes() {
  const box = $('#cc-list');
  if (!box) return;
  let rows = [];
  try { rows = (await api('/api/cost-codes')).cost_codes || []; }
  catch (e) { box.innerHTML = `<div class="alert err">${esc(e.message)}</div>`; return; }
  S.look.cost_codes = rows;
  const canEdit = ['admin', 'finance_mgr'].includes(S.role);
  if (!rows.length) {
    box.innerHTML = `<div class="tag">لا توجد بنود تكلفة — أضف بندًا لكل مشروع (مثل: خامات، مصنعية، نقل).</div>`;
  } else {
    box.innerHTML = `<div class="table-wrap"><table class="data">
      <thead><tr><th>المشروع</th><th>الكود</th><th>الاسم</th><th class="num">الموازنة</th><th>الحالة</th><th></th></tr></thead>
      <tbody>${rows.map(c => `<tr>
        <td>${esc(c.project_name || '')}</td>
        <td>${bdi(c.code)}</td>
        <td>${esc(c.name)}</td>
        <td class="num">${bdi(fmt(c.budget))}</td>
        <td>${c.is_active ? 'نشط' : '<span class="tag">موقوف</span>'}</td>
        <td>${canEdit ? `<button class="btn sm ghost" data-cc="${esc(c.project_id)}|${esc(c.code)}">تعديل</button>` : ''}</td>
      </tr>`).join('')}</tbody></table></div>`;
    $$('[data-cc]').forEach(b => b.onclick = () => {
      const [pid, code] = b.dataset.cc.split('|');
      costCodeSheet(rows.find(c => String(c.project_id) === pid && c.code === code));
    });
  }
  const add = $('#cc-add');
  if (add) add.onclick = () => costCodeSheet(null);
}

function costCodeSheet(c) {
  const projects = (S.look.projects || []);
  const sheet = document.createElement('div');
  sheet.className = 'sheet';
  sheet.innerHTML = `<div class="inner">
    <div class="section-title" style="margin-top:0">${c ? 'تعديل بند تكلفة' : 'بند تكلفة جديد'}</div>
    <label class="field"><span>المشروع *</span><select name="project_id" ${c ? 'disabled' : ''}>
      ${projects.map(p => `<option value="${p.id}" ${String(c?.project_id) === String(p.id) ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}
    </select></label>
    <div class="field-row">
      <label class="field"><span>الكود *</span><input name="code" value="${esc(c?.code || '')}" ${c ? 'disabled' : ''} placeholder="C01"></label>
      <label class="field"><span>الموازنة</span><input type="number" min="0" step="0.01" name="budget" value="${esc(c?.budget ?? 0)}"></label>
    </div>
    <label class="field"><span>الاسم *</span><input name="name" value="${esc(c?.name || '')}" placeholder="خامات وتركيب"></label>
    <label class="field" style="display:flex;align-items:center;gap:8px"><input type="checkbox" name="is_active" ${c?.is_active === false ? '' : 'checked'} style="width:auto"> <span>نشط</span></label>
    <div class="btn-row" style="margin-top:12px">
      <button class="btn" id="cc-save">حفظ</button>
      <button class="btn ghost" id="cc-cancel">إلغاء</button>
    </div></div>`;
  document.body.appendChild(sheet);
  sheet.querySelector('#cc-cancel').onclick = () => sheet.remove();
  sheet.querySelector('#cc-save').onclick = async () => {
    const g = n => sheet.querySelector(`[name=${n}]`);
    const payload = {name: g('name').value.trim(), budget: +g('budget').value || 0, is_active: g('is_active').checked};
    try {
      if (c) await api(`/api/cost-codes/${c.project_id}/${encodeURIComponent(c.code)}`, {method: 'PUT', body: payload});
      else await api('/api/cost-codes', {method: 'POST', body: {
        project_id: +g('project_id').value, code: g('code').value.trim().toUpperCase(),
        name: payload.name, budget: payload.budget, is_active: payload.is_active}});
      sheet.remove(); toast('تم الحفظ'); loadCostCodes();
    } catch (e) { toast(e.message, 'err'); }
  };
}

/* ============================================================
   بدء التشغيل
   ============================================================ */
async function boot() {
  if (!S.token) return loginScreen();
  try {
    S.look = await api('/api/lookups');
    try { S.look.warehouses = await api('/warehouses'); } catch (e) { S.look.warehouses = []; }
    try { S.look.deduction_types = (await api('/api/deduction-types')).types || []; } catch (e) { S.look.deduction_types = []; }
    try { S.look.cost_codes = (await api('/api/cost-codes')).cost_codes || []; } catch (e) { S.look.cost_codes = []; }
    S.role = S.look.role;
    S.me = {username: sessionStorage.getItem('alfagr-user') || ''};
    if (!S.me.username) {
      // اسم المستخدم غير متاح من الـlookups؛ نعرضه من شاشة الدخول إن وُجد
      S.me.username = S.role === 'admin' ? 'admin' : (sessionStorage.getItem('alfagr-user') || 'مستخدم');
    }
    if (!location.hash) location.hash = '#/';
    route();
  } catch (e) {
    loginScreen(e.message);
  }
}

/* حفظ اسم المستخدم بعد الدخول لعرضه في الشريط */
const _api = api;
window.addEventListener('DOMContentLoaded', boot);

/* ============================================================
   المشتريات — من طلب الشراء حتى فاتورة المورد
   ============================================================ */
const PURCH_TABS = [['PR', 'طلبات شراء'], ['PO', 'أوامر شراء'], ['GRN', 'استلامات'], ['SUP_INV', 'فواتير موردين'], ['IMPORT', 'الاستيراد والتكلفة']];
const purState = {q: ''};

async function screenPurchasing(kind) {
  const tab = PURCH_TABS.some(t => t[0] === kind) ? kind : 'PR';
  if (tab === 'IMPORT') return screenImport();
  shell('purchasing', `
    <div class="title">المشتريات <small>من الطلب حتى فاتورة المورد</small></div>
    <div class="btn-row">${tab === 'IMPORT' ? '' : `<a class="btn" href="#/new/${tab}">${ico.plus} ${esc(DOC_LABEL[tab])}</a>`}</div>`,
    `<div class="card pad" style="margin-bottom:10px">
      <div class="btn-row">
        ${PURCH_TABS.map(t => `<a class="btn sm ${t[0] === tab ? '' : 'soft'}" href="#/purchasing/${t[0]}">${esc(t[1])}</a>`).join('')}
      </div>
    </div>
    <div class="card pad" style="margin-bottom:10px">
      <label class="field"><span>بحث</span>
        <input id="p-q" placeholder="رقم المستند أو الطرف أو المشروع" value="${esc(purState.q)}"></label>
    </div>
    <div id="plist"><div class="card pad"><div class="skeleton"></div></div></div>`);

  const d = await api('/api/documents');
  const all = (d.documents || []).filter(x => x.doc_type === tab);
  const draw = () => {
    const q = purState.q.trim().toLowerCase();
    const rows = all.filter(x => !q || [x.doc_no, x.party, x.project, x.source_doc_no].some(v => String(v || '').toLowerCase().includes(q)));
    if (!rows.length) {
      $('#plist').innerHTML = emptyState('لا توجد مستندات في هذا النوع', 'اضغط الزر في الأعلى لإنشاء أول مستند');
      return;
    }
    $('#plist').innerHTML = `
      <div class="card table-wrap"><table class="data docs-table">
        <thead><tr><th>الرقم</th><th class="hide-sm">الطرف</th><th class="hide-sm">المشروع</th><th>التاريخ</th><th>القيمة</th><th class="hide-sm">المصدر</th><th>الحالة</th></tr></thead>
        <tbody>${rows.map(x => `<tr onclick="location.hash='#/documents/${x.id}'" style="cursor:pointer">
          <td>${bdi(x.doc_no)}<span class="chip-inline">${chip(x.status)}</span>${+x.attachments ? `<span class="chip-inline" title="مرفقات">📎 ${+x.attachments}</span>` : ''}</td>
          <td class="hide-sm">${esc(x.party || '—')}</td>
          <td class="hide-sm">${esc(x.project || '—')}</td>
          <td>${bdi(fmtDate(x.doc_date))}</td>
          <td class="num">${+x.total ? bdi(fmt(x.total)) : '—'}</td>
          <td class="hide-sm">${x.source_doc_id ? `<a href="#/documents/${x.source_doc_id}">${bdi(x.source_doc_no)}</a>` : '—'}</td>
          <td class="hide-sm">${chip(x.status)}</td>
        </tr>`).join('')}</tbody>
      </table></div>`;
  };
  $('#p-q').oninput = e => { purState.q = e.target.value; draw(); };
  draw();
}

/* ============================================================
   المخزون — أرصدة وحركات
   ============================================================ */
const STOCK_TABS = [['balances', 'أرصدة الأصناف'], ['movements', 'حركات المخزن'], ['stores', 'تشوينات الموقع']];
const stState = {q: '', wh: ''};

async function screenStock(kind) {
  const tab = STOCK_TABS.some(t => t[0] === kind) ? kind : 'balances';
  shell('stock', `
    <div class="title">المخزون <small>الأرصدة وحركات المخزن</small></div>
    <div class="btn-row">
      <a class="btn sm ${tab === 'balances' ? '' : 'soft'}" href="#/stock/balances">أرصدة الأصناف</a>
      <a class="btn sm ${tab === 'movements' ? '' : 'soft'}" href="#/stock/movements">حركات المخزن</a>
      <a class="btn sm ghost" href="#/new/GRN">${ico.plus} استلام</a>
      <a class="btn sm ghost" href="#/new/ISSUE">${ico.plus} صرف</a>
    </div>`,
    `<div class="card pad" style="margin-bottom:10px">
      <div class="field-row">
        <label class="field"><span>بحث بالصنف</span><input id="s-q" placeholder="اسم الصنف أو الكود" value="${esc(stState.q)}"></label>
        <label class="field"><span>المخزن</span><select id="s-wh"><option value="">كل المخازن</option></select></label>
      </div>
    </div>
    <div id="slist"><div class="card pad"><div class="skeleton"></div></div></div>`);

  if (tab === 'stores') return screenSiteStores();
  const data = tab === 'balances' ? await api('/api/stock/balances') : await api('/api/stock/movements');
  const whs = data.warehouses || [];
  $('#s-wh').innerHTML = '<option value="">كل المخازن</option>' +
    whs.map(w => `<option value="${w.id}" ${String(stState.wh) === String(w.id) ? 'selected' : ''}>${esc(w.name)}</option>`).join('');

  const draw = () => {
    const q = stState.q.trim().toLowerCase();
    if (tab === 'balances') {
      const rows = (data.balances || []).filter(b =>
        (!stState.wh || String(b.warehouse_id) === String(stState.wh)) &&
        (!q || [b.item_name, b.item_code].some(v => String(v || '').toLowerCase().includes(q))));
      if (!rows.length) { $('#slist').innerHTML = emptyState('لا توجد أرصدة', 'الأرصدة تظهر بعد ترحيل الاستلامات والصرف'); return; }
      $('#slist').innerHTML = `<div class="card table-wrap"><table class="data docs-table">
        <thead><tr><th>الصنف</th><th class="hide-sm">الكود</th><th class="hide-sm">الوحدة</th><th>المخزن</th><th>الرصيد</th><th>القيمة</th></tr></thead>
        <tbody>${rows.map(b => `<tr>
          <td>${esc(b.item_name || '—')}</td>
          <td class="hide-sm">${bdi(b.item_code || '—')}</td>
          <td class="hide-sm">${esc(b.uom || '—')}</td>
          <td>${esc(b.warehouse_name || '—')}</td>
          <td class="num">${bdi(fmt(b.qty))}</td>
          <td class="num">${bdi(fmt(b.value))}</td>
        </tr>`).join('')}</tbody></table></div>`;
    } else {
      const rows = (data.movements || []).filter(m =>
        (!stState.wh || String(m.warehouse_id) === String(stState.wh)) &&
        (!q || [m.item_name, m.item_code, m.doc_no].some(v => String(v || '').toLowerCase().includes(q))));
      if (!rows.length) { $('#slist').innerHTML = emptyState('لا توجد حركات', 'الحركات تُسجَّل من الاستلامات والصرف المرحّلة'); return; }
      $('#slist').innerHTML = `<div class="card table-wrap"><table class="data docs-table">
        <thead><tr><th>التاريخ</th><th>المستند</th><th>الصنف</th><th class="hide-sm">المخزن</th><th>داخل</th><th>خارج</th><th class="hide-sm">المشروع</th></tr></thead>
        <tbody>${rows.map(m => `<tr>
          <td>${bdi(fmtDate(m.doc_date))}</td>
          <td><a href="#/documents/${m.document_id}">${bdi(m.doc_no)}</a></td>
          <td>${esc(m.item_name || m.item_code || '—')}</td>
          <td class="hide-sm">${esc(m.warehouse_name || '—')}</td>
          <td class="num">${+m.signed_qty > 0 ? bdi(fmt(m.signed_qty)) : '—'}</td>
          <td class="num">${+m.signed_qty < 0 ? bdi(fmt(-m.signed_qty)) : '—'}</td>
          <td class="hide-sm">${esc(m.project_name || '—')}</td>
        </tr>`).join('')}</tbody></table></div>`;
    }
  };
  $('#s-q').oninput = e => { stState.q = e.target.value; draw(); };
  $('#s-wh').onchange = e => { stState.wh = e.target.value; draw(); };
  draw();
}


/* ============================================================
   مقايسة المشروع (BOQ)
   ============================================================ */
async function screenBoq(pid) {
  const projects = await api('/projects');
  const p = (projects || []).find(x => String(x.id) === String(pid));
  shell('projects', `
    <div class="title"><a href="#/projects" class="btn sm ghost">${ico.back} رجوع</a>
      <span>مقايسة المشروع — ${esc(p?.name || '')}</span></div>
    <div class="btn-row">
      <button class="btn sm" id="boq-add">${ico.plus} بند جديد</button>
      <button class="btn sm soft" id="boq-import">استيراد CSV</button>
      <a class="btn sm soft" href="#/price/${pid}">تحليل الأسعار</a>
    </div>`,
    `<div class="card pad" style="margin-bottom:10px">
      <div class="btn-row"><span class="tag">قيمة العقد: <b>${bdi(fmt(p?.contract_value || 0))}</b></span>
      <span class="tag" id="boq-total">إجمالي المقايسة: —</span></div>
    </div>
    <div id="boq-list"><div class="card pad"><div class="skeleton"></div></div></div>`);

  const draw = async () => {
    const d = await api('/api/boq?project_id=' + pid);
    const lines = d.lines || [];
    const t = $('#boq-total');
    if (t) t.innerHTML = `إجمالي المقايسة: <b>${bdi(fmt(d.total || 0))}</b>` +
      (p && +p.contract_value ? ` <span class="tag">${((+d.total / +p.contract_value) * 100).toFixed(1)}% من العقد</span>` : '');
    if (!lines.length) {
      $('#boq-list').innerHTML = emptyState('لا توجد بنود مقايسة', 'أضف بندًا أو استورد ملف CSV');
      return;
    }
    $('#boq-list').innerHTML = `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>م</th><th>بيان البند</th><th class="hide-sm">الوحدة</th><th>الكمية</th><th class="hide-sm">سعر الوحدة</th><th>الإجمالي</th><th class="hide-sm">المنفذ</th><th></th></tr></thead>
      <tbody>${lines.map(l => `<tr>
        <td>${bdi(l.line_no || '—')}</td>
        <td>${esc(l.description)}</td>
        <td class="hide-sm">${esc(l.uom || '—')}</td>
        <td class="num">${bdi(fmt(l.contract_qty))}</td>
        <td class="hide-sm num">${bdi(fmt(l.unit_price))}</td>
        <td class="num">${bdi(fmt(l.contract_total))}</td>
        <td class="hide-sm num">${+l.done_qty ? bdi(fmt(l.done_qty)) : '—'}</td>
        <td><button class="btn sm ghost" data-boqedit="${l.id}">تعديل</button></td>
      </tr>`).join('')}</tbody></table></div>`;
    $$('[data-boqedit]').forEach(b => b.onclick = () => boqSheet(pid, lines.find(x => String(x.id) === b.dataset.boqedit)));
  };

  $('#boq-add').onclick = () => boqSheet(pid, null);
  $('#boq-import').onclick = () => boqImportSheet(pid);
  await draw();
}

function boqSheet(pid, line) {
  const host = document.createElement('div');
  host.className = 'sheet';
  host.innerHTML = `<form class="inner" id="boqsheet">
    <div class="section-title" style="margin-top:0">${line ? 'تعديل بند مقايسة' : 'بند مقايسة جديد'}</div>
    <div class="field-row">
      <label class="field"><span>رقم البند</span><input name="line_no" value="${esc(line?.line_no || '')}"></label>
      <label class="field"><span>الوحدة</span><input name="uom" value="${esc(line?.uom || '')}"></label>
    </div>
    <label class="field"><span>بيان البند *</span><input name="description" required value="${esc(line?.description || '')}"></label>
    <div class="field-row">
      <label class="field"><span>الكمية التعاقدية</span><input type="number" step="0.001" min="0" name="contract_qty" value="${esc(line?.contract_qty ?? 0)}"></label>
      <label class="field"><span>سعر الوحدة</span><input type="number" step="0.01" min="0" name="unit_price" value="${esc(line?.unit_price ?? 0)}"></label>
    </div>
    <label class="field"><span>الترتيب</span><input type="number" name="sort_order" value="${esc(line?.sort_order ?? 10)}"></label>
    <div class="btn-row" style="justify-content:flex-end">
      <button type="button" class="btn ghost" id="boq-cancel">إلغاء</button>
      <button class="btn" type="submit">حفظ</button>
    </div></form>`;
  document.body.appendChild(host);
  host.querySelector('#boq-cancel').onclick = () => host.remove();
  host.querySelector('#boqsheet').onsubmit = async e => {
    e.preventDefault();
    const f = e.target;
    try {
      await api('/api/boq', {method: 'POST', body: {
        id: line?.id || null, project_id: +pid, line_no: f.line_no.value.trim() || null,
        description: f.description.value.trim(), uom: f.uom.value.trim() || null,
        contract_qty: +f.contract_qty.value || 0, unit_price: +f.unit_price.value || 0,
        sort_order: +f.sort_order.value || 0
      }});
      host.remove(); toast('تم الحفظ'); screenBoq(pid);
    } catch (e2) { toast(e2.message, 'err'); }
  };
}

function boqImportSheet(pid) {
  const host = document.createElement('div');
  host.className = 'sheet';
  host.innerHTML = `<div class="inner">
    <div class="section-title" style="margin-top:0">استيراد مقايسة من CSV</div>
    <div class="alert info">الترتيب: رقم البند، البيان، الوحدة، الكمية، سعر الوحدة (سطر لكل بند).</div>
    <label class="field"><span>الصق محتوى CSV</span><textarea name="csv" rows="8"></textarea></label>
    <div class="btn-row" style="justify-content:flex-end">
      <button type="button" class="btn ghost" id="imp-cancel">إلغاء</button>
      <button class="btn" id="imp-save">استيراد</button>
    </div></div>`;
  document.body.appendChild(host);
  host.querySelector('#imp-cancel').onclick = () => host.remove();
  host.querySelector('#imp-save').onclick = async () => {
    try {
      const r = await api('/api/boq/import', {method: 'POST', body: {project_id: +pid, csv: host.querySelector('[name=csv]').value}});
      host.remove(); toast('تم استيراد ' + r.added + ' بند'); screenBoq(pid);
    } catch (e) { toast(e.message, 'err'); }
  };
}


/* ============================================================
   طباعة المستخلص — ورقة A4 بنفس هيكل المستخلص الورقي
   ============================================================ */
function printIpc(d, x) {
  const lines = d.lines || [];
  const deds = d.deductions || [];
  const gross = lines.reduce((s, l) => s + (+l.qty || 0) * (+l.unit_price || 0), 0);
  const dedTotal = deds.reduce((s, l) => s + (+l.cur_amount || 0), 0);
  const prevGross = lines.reduce((s, l) => s + (+l.prev_qty || 0) * (+l.unit_price || 0), 0);
  const net = gross - dedTotal;

  const itemRows = lines.map((l, i) => `<tr>
    <td>${i + 1}</td>
    <td class="txt">${esc(l.boq_description || l.item_name || l.item_code || '—')}</td>
    <td>${esc(l.boq_uom || l.uom || '')}</td>
    <td>${bdi(fmt(l.boq_contract_qty || ''))}</td>
    <td>${bdi(fmt(l.boq_unit_price || l.unit_price))}</td>
    <td>${bdi(fmt((+l.boq_contract_qty || 0) * (+l.boq_unit_price || +l.unit_price || 0)))}</td>
    <td>${l.prev_pct != null ? bdi(l.prev_pct) + '%' : '—'}</td>
    <td>${l.cur_pct != null ? bdi(l.cur_pct) + '%' : '—'}</td>
    <td>${l.prev_qty != null ? bdi(fmt(l.prev_qty)) : '—'}</td>
    <td>${l.cur_qty != null ? bdi(fmt(l.cur_qty)) : bdi(fmt(l.qty))}</td>
    <td>${l.total_qty != null ? bdi(fmt(l.total_qty)) : '—'}</td>
    <td>${l.tashwinat != null ? bdi(fmt(l.tashwinat)) : '—'}</td>
    <td>${bdi(fmt((+l.prev_qty || 0) * (+l.unit_price || 0)))}</td>
    <td>${bdi(fmt((+l.qty || 0) * (+l.unit_price || 0)))}</td>
    <td>${bdi(fmt((+l.prev_qty || 0) * (+l.unit_price || 0) + (+l.qty || 0) * (+l.unit_price || 0)))}</td>
  </tr>`).join('');

  const allTypes = (S.look?.deduction_types || []).slice();
  const merged = allTypes.length
    ? allTypes.map(t => deds.find(x => x.type_code === t.code) || {
        type_code: t.code, type_name: t.name, calc: t.calc, rate: t.rate,
        prev_amount: 0, cur_amount: 0, total_amount: 0
      })
    : deds;
  const dedRows = merged.map(t => `<tr>
    <td class="txt">${esc(t.type_name)}</td>
    <td>${t.calc === 'percent' ? bdi(t.rate) + '%' : 'مبلغ ثابت'}</td>
    <td>${+t.prev_amount ? bdi(fmt(t.prev_amount)) : '—'}</td>
    <td>${+t.cur_amount ? bdi(fmt(t.cur_amount)) : '—'}</td>
    <td>${+t.total_amount ? bdi(fmt(t.total_amount)) : '—'}</td>
  </tr>`).join('');

  const host = document.createElement('div');
  host.className = 'print-sheet';
  host.innerHTML = `
    <div class="ps-head">
      <div>
        <div class="ps-title">مستخلص ${esc(DOC_LABEL[x.doc_type] || '')} — ${bdi(x.doc_no)}</div>
        <div class="ps-sub">${esc(x.project_name || '')}</div>
        <div class="ps-sub">${esc(x.party_name || '')}</div>
      </div>
      <div class="ps-meta">
        <div>التاريخ: ${bdi(fmtDate(x.doc_date))}</div>
        <div>الفترة: حتى ${bdi(fmtDate(x.doc_date))}</div>
        <div>الحالة: ${esc(DOC_STATUS[x.status] || x.status)}</div>
      </div>
    </div>
    <table class="ps-table">
      <thead><tr>
        <th>م</th><th>بيان البند</th><th>الوحدة</th><th>الكمية</th><th>سعر الوحدة</th><th>الإجمالي</th>
        <th>نسبة سابقة</th><th>نسبة حالية</th><th>منفذ سابق</th><th>منفذ حالي</th><th>منفذ إجمالي</th>
        <th>التشوينات</th><th>إجمالي سابق</th><th>إجمالي حالي</th><th>إجمالي كلي</th>
      </tr></thead>
      <tbody>${itemRows || '<tr><td colspan="15">لا توجد بنود</td></tr>'}
        <tr class="ps-total"><td colspan="12">إجمالي المستخلص</td>
          <td>${bdi(fmt(prevGross))}</td><td>${bdi(fmt(gross))}</td><td>${bdi(fmt(prevGross + gross))}</td></tr>
      </tbody>
    </table>
    <table class="ps-table" style="margin-top:10px">
      <thead><tr><th>الاستقطاعات</th><th>النسبة</th><th>سابق</th><th>حالي</th><th>كلي</th></tr></thead>
      <tbody>${dedRows || '<tr><td colspan="5">لا توجد استقطاعات</td></tr>'}
        <tr class="ps-total"><td colspan="2">إجمالي الاستقطاعات</td>
          <td>${bdi(fmt(merged.reduce((s, t) => s + (+t.prev_amount || 0), 0)))}</td>
          <td>${bdi(fmt(merged.reduce((s, t) => s + (+t.cur_amount || 0), 0)))}</td>
          <td>${bdi(fmt(merged.reduce((s, t) => s + (+t.total_amount || 0), 0)))}</td></tr>
      </tbody>
    </table>
    <div class="ps-net">صافي المستحق: <b>${bdi(fmt(net))}</b> ج.م</div>
    ${(d.totals && +d.totals.vat > 0) ? `<div class="ps-net" style="margin-top:4px">
      ض.ق.م ${bdi(fmt((+d.totals.rate || 0) * 100, 0))}%: <b>${bdi(fmt(d.totals.vat))}</b> ج.م —
      الإجمالي المستحق: <b>${bdi(fmt(d.totals.total_due))}</b> ج.م</div>` : ''}
    <div class="ps-actions">
      <button class="btn" onclick="window.print()">طباعة / حفظ PDF</button>
      <button class="btn ghost" onclick="this.closest('.print-sheet').remove()">إغلاق</button>
    </div>`;
  document.body.appendChild(host);
}


/* ============================================================
   شجرة الحسابات + كشف حركة حساب
   ============================================================ */
const accState = {q: '', open: new Set(['1', '2', '3', '4', '5', '6']), rows: [], sel: null};

async function screenAccounts() {
  shell('accounts', `<div class="title">دليل الحسابات <small>شجرة قابلة للفتح — اضغط أي حساب لعرض حركته</small></div>
    <div class="btn-row"><button class="btn sm ghost" id="acc-expand">فتح الكل</button>
      <button class="btn sm ghost" id="acc-collapse">قفل الكل</button></div>`,
    `<div class="card pad" style="margin-bottom:10px">
      <label class="field"><span>بحث بالكود أو الاسم</span><input id="acc-q" placeholder="مثال: 127 أو محتجزات" value="${esc(accState.q)}"></label>
    </div>
    <div id="acc-tree"><div class="card pad"><div class="skeleton"></div></div></div>
    <div id="acc-ledger" style="margin-top:12px"></div>`);

  const d = await api('/api/accounts');
  accState.rows = d.accounts || [];

  const draw = () => {
    const q = accState.q.trim().toLowerCase();
    const byParent = {};
    accState.rows.forEach(r => {
      const p = r.parent_code || '__root__';
      (byParent[p] = byParent[p] || []).push(r);
    });
    const matches = r => !q || r.code.includes(q) || (r.name || '').toLowerCase().includes(q);
    const subtreeHas = code => accState.rows.some(r => (r.code === code || r.code.startsWith(code)) && matches(r));
    const renderNode = (r, depth) => {
      const kids = (byParent[r.code] || []).filter(k => !q || subtreeHas(k.code));
      const self = matches(r);
      if (q && !self && !kids.length) return '';
      const open = accState.open.has(r.code) || !!q;
      const pad = 10 + depth * 18;
      return `<div class="acc-node" data-code="${esc(r.code)}" style="padding:7px 12px;padding-inline-start:${pad}px;
          display:flex;gap:8px;align-items:center;border-bottom:1px solid var(--line);cursor:pointer">
        ${kids.length ? `<span style="width:14px;color:var(--muted)">${open ? '▾' : '▸'}</span>` : '<span style="width:14px"></span>'}
        <span class="tag">${bdi(r.code)}</span>
        <span style="flex:1">${esc(r.name)}</span>
        ${r.is_postable ? '' : '<span class="tag">رئيسي</span>'}
      </div>` + (open ? kids.map(k => renderNode(k, depth + 1)).join('') : '');
    };
    const roots = (byParent['__root__'] || []);
    $('#acc-tree').innerHTML = `<div class="card" style="padding:0">${roots.map(r => renderNode(r, 0)).join('')}</div>`;
    $$('#acc-tree .acc-node').forEach(el => el.onclick = () => {
      const code = el.dataset.code;
      const row = accState.rows.find(r => r.code === code);
      const kids = accState.rows.filter(r => r.parent_code === code);
      if (kids.length && !accState.q) {
        if (accState.open.has(code)) accState.open.delete(code); else accState.open.add(code);
        draw();
        return;
      }
      showLedger(code, row);
    });
  };

  const showLedger = async (code, row) => {
    $('#acc-ledger').innerHTML = `<div class="card pad"><div class="skeleton"></div></div>`;
    const from = today().slice(0, 4) + '-01-01';
    const to = today();
    try {
      const d2 = await api(`/api/account-ledger?code=${encodeURIComponent(code)}&date_from=${from}&date_to=${to}`);
      const lines = d2.lines || [];
      $('#acc-ledger').innerHTML = `
        <div class="card pad">
          <div class="section-title" style="margin-top:0">كشف حساب ${bdi(code)} — ${esc(row?.name || '')}</div>
          <div class="btn-row" style="margin-bottom:8px">
            <span class="tag">رصيد افتتاحي: <b>${bdi(fmt(d2.opening))}</b></span>
            <span class="tag">مدين الفترة: <b>${bdi(fmt(d2.period_debit))}</b></span>
            <span class="tag">دائن الفترة: <b>${bdi(fmt(d2.period_credit))}</b></span>
            <span class="tag">رصيد ختامي: <b>${bdi(fmt(d2.closing))}</b></span>
          </div>
          ${lines.length ? `<div class="table-wrap"><table class="data">
            <thead><tr><th>التاريخ</th><th>قيد</th><th>المشروع</th><th>الطرف</th><th>مدين</th><th>دائن</th></tr></thead>
            <tbody>${lines.map(l => `<tr>
              <td>${bdi(fmtDate(l.entry_date))}</td>
              <td>#${l.entry_id}</td>
              <td>${esc(l.project_name || '—')}</td>
              <td>${esc(l.party_name || '—')}</td>
              <td class="num">${+l.debit ? bdi(fmt(l.debit)) : '—'}</td>
              <td class="num">${+l.credit ? bdi(fmt(l.credit)) : '—'}</td>
            </tr>`).join('')}</tbody></table></div>` : '<div class="empty">لا توجد حركات مرحّلة في هذه الفترة</div>'}
        </div>`;
    } catch (e) {
      $('#acc-ledger').innerHTML = `<div class="alert err">${esc(e.message)}</div>`;
    }
  };

  $('#acc-q').oninput = e => { accState.q = e.target.value; draw(); };
  $('#acc-expand').onclick = () => { accState.rows.forEach(r => accState.open.add(r.code)); draw(); };
  $('#acc-collapse').onclick = () => { accState.open.clear(); draw(); };
  draw();
}

/* ============================================================
   الضرائب
   ============================================================ */
const taxState = {year: new Date().getFullYear(), open: null, lines: null};
const TAX_ST = {settled: ['posted', 'مسدد'], due: ['approved', 'مستحق'], late: ['draft', 'متأخر'],
  filed: ['draft', 'مقدم'], paid: ['posted', 'مسدد'], none: ['muted', 'لا حركة']};
const taxChip = st => { const [c, l] = TAX_ST[st] || ['muted', st]; return `<span class="chip ${c}">${l}</span>`; };
const mLabel = v => { const [y, m] = String(v).split('-'); return `${m}/${y}`; };

async function screenTax(kind) {
  const year = taxState.year;
  const d = await api(`/api/tax/summary?year=${year}`);
  const types = d.taxes || [];
  const cur = types.find(t => t.key === kind) || types[0];
  const years = [year - 1, year, year + 1];
  const lateList = types.filter(t => t.periods.some(p => p.status === 'late'));
  const dueList = types.flatMap(t => t.periods.filter(p => p.status === 'due')
    .map(p => ({...p, name: t.name, key: t.key}))).sort((a, b) => a.due_date.localeCompare(b.due_date));
  const outstanding = types.reduce((s, t) => s + Math.max(0, t.outstanding), 0);
  let alerts = {alerts: [], overdue: 0, soon: 0};
  try { alerts = await api('/api/tax/alerts?days=14'); } catch (e) {}
  const alertBox = alerts.alerts.length ? `<div class="card pad" style="margin-bottom:10px">
      <div class="section-title" style="margin-top:0">تنبيهات الاستحقاق
        <small>${alerts.overdue} متأخر • ${alerts.soon} خلال ١٤ يوم</small></div>
      ${alerts.alerts.slice(0, 8).map(a => `<div class="row-item" style="display:flex;gap:8px;align-items:center;padding:6px 0;flex-wrap:wrap">
        <span class="chip ${a.status === 'late' ? 'draft' : 'approved'}">${a.status === 'late' ? 'متأخر' : 'قريب'}</span>
        <b>${esc(a.name)}</b>
        <span class="tag">${bdi(fmtDate(a.from))} — ${bdi(fmtDate(a.to))}</span>
        <span class="tag">الاستحقاق ${bdi(fmtDate(a.due_date))}${a.days_left < 0 ? ' (متأخر ' + Math.abs(a.days_left) + ' يوم)' : ' (باقي ' + a.days_left + ' يوم)'}</span>
        <span class="tag">الرصيد ${bdi(fmt(a.balance))}</span>
      </div>`).join('')}
    </div>` : '';

  shell('tax', `<div class="title">الضرائب <small>الإقرارات والمستحق وتاريخ الاستحقاق</small></div>
    <div class="btn-row"><label class="field" style="margin:0;min-width:110px"><span>السنة</span>
      <select id="tax-year">${years.map(y => `<option ${y === year ? 'selected' : ''}>${y}</option>`).join('')}</select></label></div>`,
    `${alertBox}<div class="kpis">
      ${kpi('إجمالي المستحق', bdi(fmt(outstanding)), 'على كل أنواع الضرائب', ico.cash, outstanding > 0 ? 'warn' : '')}
      ${kpi('إقرارات متأخرة', String(lateList.length), lateList.map(t => t.name).join('، ') || 'لا يوجد', ico.clock, lateList.length ? 'bad' : '')}
      ${kpi('أقرب استحقاق', dueList[0] ? bdi(fmtDate(dueList[0].due_date)) : '—', dueList[0] ? dueList[0].name : 'لا يوجد مستحق', ico.trend)}
    </div>
    <div class="btn-row" style="margin-bottom:10px">
      ${types.map(t => `<a class="btn sm ${t.key === cur.key ? '' : 'soft'}" href="#/tax/${t.key}">${esc(t.name)}</a>`).join('')}
    </div>
    <div class="card pad" style="margin-bottom:10px">
      <div class="section-title" style="margin-top:0">${esc(cur.name)} <span class="tag">${esc(cur.form)}</span></div>
      <div class="tag">الاستحقاق: ${cur.rule.period_type === 'monthly' ? 'شهري' : cur.rule.period_type === 'quarterly' ? 'ربع سنوي' : 'سنوي'}
        — يوم ${cur.rule.due_day || 'آخر الشهر'} بعد ${cur.rule.month_offset} شهر</div>
      ${cur.rule.notes ? `<div class="tag" style="margin-top:6px">${esc(cur.rule.notes)}</div>` : ''}
      <div class="tag" style="margin-top:6px">الحسابات: ${cur.accounts.payable.map(c => bdi(c)).join('، ')}${cur.accounts.offset.length ? ' — مقابل: ' + cur.accounts.offset.map(c => bdi(c)).join('، ') : ''}
        ${cur.rule.rate ? ' — النسبة: ' + (Number(cur.rule.rate) * 100).toFixed(2) + '%' : ''}
        ${cur.rule.due_days_after ? ' — الاستحقاق بعد ' + cur.rule.due_days_after + ' يوم من نهاية الفترة' : ''}</div>
      <div class="btn-row" style="margin-top:8px">
        <button class="btn sm soft" id="tax-rule-edit">تعديل القاعدة والحسابات</button>
      </div>
      <div id="tax-rule-form"></div>
    </div>
    ${cur.has_data ? '' : `<div class="alert" style="margin-bottom:10px">لا توجد قيود على حسابات هذا الإقرار بعد — الإقرار يظهر بأصفار.
      ${cur.reason ? '<br><b>' + esc(cur.reason) + '</b>' : ''}
      ${cur.needs.length ? '<br>المطلوب في الموديل: ' + cur.needs.map(esc).join(' • ') : ''}</div>`}
    <div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>الفترة</th><th>الاستحقاق</th><th>المستحق عن الفترة</th><th class="hide-sm">المسدد</th><th>الرصيد</th><th>الحالة</th><th>الإقرار</th></tr></thead>
      <tbody>${cur.periods.map((p, i) => `<tr class="tax-row" data-i="${i}" style="cursor:pointer">
        <td>${bdi(mLabel(p.from))}${cur.rule.period_type !== 'monthly' ? ' — ' + bdi(mLabel(p.to)) : ''}</td>
        <td>${bdi(fmtDate(p.due_date))}</td>
        <td class="num">${bdi(fmt(p.net))}</td>
        <td class="num hide-sm">${bdi(fmt(p.paid))}</td>
        <td class="num"><b>${bdi(fmt(p.balance))}</b></td>
        <td>${taxChip(p.status)}</td>
        <td style="white-space:nowrap">${p.filing ? `<span class="chip-inline">${p.filing.filed_on ? 'مقدم' : ''}${p.filing.paid_on ? ' / مسدد' : ''}</span>` : ''}
          <button class="btn sm soft" data-file="${i}">${p.filing ? 'تعديل' : 'تسجيل'}</button></td>
      </tr>`).join('')}</tbody>
    </table></div>
    <div id="tax-detail" style="margin-top:12px"></div>`);

  $('#tax-year').onchange = e => { taxState.year = +e.target.value; route(); };
  if ($('#tax-rule-edit')) $('#tax-rule-edit').onclick = () => taxRuleForm(cur);
  $$('[data-file]').forEach(b => b.onclick = ev => {
    ev.stopPropagation();
    taxFilingForm(cur, cur.periods[+b.dataset.file]);
  });
  $$('.tax-row').forEach(tr => tr.onclick = () => {
    const p = cur.periods[+tr.dataset.i];
    showTaxDetail(cur, p);
  });
}

async function showTaxDetail(t, p) {
  const host = $('#tax-detail');
  host.innerHTML = `<div class="card pad"><div class="skeleton"></div></div>`;
  const d = await api(`/api/tax/details?key=${encodeURIComponent(t.key)}&date_from=${p.from}&date_to=${p.to}`);
  const lines = d.lines || [];
  host.innerHTML = `<div class="card pad">
    <div class="section-title" style="margin-top:0">تفصيل ${esc(t.name)} — ${bdi(mLabel(p.from))}${p.from !== p.to ? ' إلى ' + bdi(mLabel(p.to)) : ''}</div>
    <div class="btn-row" style="margin-bottom:8px">
      <span class="tag">مدين: <b>${bdi(fmt(d.totals.debit))}</b></span>
      <span class="tag">دائن: <b>${bdi(fmt(d.totals.credit))}</b></span>
    </div>
    ${lines.length ? `<div class="table-wrap"><table class="data">
      <thead><tr><th>التاريخ</th><th>المستند</th><th>الحساب</th><th>الطرف</th><th>مدين</th><th>دائن</th></tr></thead>
      <tbody>${lines.map(l => `<tr>
        <td>${bdi(fmtDate(l.entry_date))}</td>
        <td>${l.document_id ? `<a href="#/documents/${l.document_id}">${bdi(l.doc_no || '—')}</a>` : '—'}</td>
        <td>${bdi(l.account_code)} ${esc(l.account_name || '')}</td>
        <td>${esc(l.party_name || '—')}</td>
        <td class="num">${+l.debit ? bdi(fmt(l.debit)) : '—'}</td>
        <td class="num">${+l.credit ? bdi(fmt(l.credit)) : '—'}</td>
      </tr>`).join('')}</tbody></table></div>`
      : emptyState('لا توجد حركات على حسابات هذا الإقرار في الفترة', 'الحركات تظهر بعد ترحيل المستندات المرتبطة')}
  </div>`;
}

/* ============================================================
   الخزينة: التدفقات النقدية — الشيكات — الموازنة
   ============================================================ */
const trState = {year: new Date().getFullYear(), dir: '', status: '', form: false,
  project: null, bmonth: today().slice(0, 7), rows: []};
const TREASURY_TABS = [['cashflow', 'التدفقات النقدية'], ['cheques', 'الشيكات'], ['budget', 'الموازنة الشهرية']];
const CHQ_STATUS = {under_collection: ['approved', 'تحت التحصيل'], collected: ['posted', 'محصَّل'],
  bounced: ['draft', 'مرتدة'], cancelled: ['muted', 'ملغى'], issued: ['approved', 'صادر'],
  paid: ['posted', 'مدفوع']};

async function screenTreasury(kind) {
  const tab = TREASURY_TABS.some(t => t[0] === kind) ? kind : 'cashflow';
  shell('treasury', `<div class="title">الخزينة <small>النقد والتدفقات والشيكات والموازنة</small></div>
    <div class="btn-row">${TREASURY_TABS.map(t =>
      `<a class="btn sm ${tab === t[0] ? '' : 'soft'}" href="#/treasury/${t[0]}">${esc(t[1])}</a>`).join('')}</div>`,
    `<div id="tr-body"><div class="card pad"><div class="skeleton"></div></div></div>`);
  if (tab === 'cashflow') return treasuryCashflow();
  if (tab === 'cheques') return treasuryCheques();
  return treasuryBudget();
}

async function treasuryCashflow() {
  const year = trState.year;
  const d = await api(`/api/reports/cash-flow?year=${year}`);
  const t = d.totals || {};
  $('#tr-body').innerHTML = `
    <div class="card pad" style="margin-bottom:10px"><label class="field" style="margin:0;max-width:150px"><span>السنة</span>
      <select id="cf-year">${[year - 1, year, year + 1].map(y => `<option ${y === year ? 'selected' : ''}>${y}</option>`).join('')}</select></label></div>
    <div class="kpis">
      ${kpi('رصيد النقد أول الفترة', bdi(fmt(d.opening)), fmtDate(d.date_from), ico.cash)}
      ${kpi('المتحصل', bdi(fmt((t.operating_in || 0) + (t.investing_in || 0) + (t.financing_in || 0))), 'كل الأنشطة', ico.trend, 'ok')}
      ${kpi('المدفوع', bdi(fmt((t.operating_out || 0) + (t.investing_out || 0) + (t.financing_out || 0))), 'كل الأنشطة', ico.trend)}
      ${kpi('صافي الحركة', bdi(fmt(t.net)), 'آخر الفترة ' + fmt(d.closing), ico.cash, (t.net || 0) < 0 ? 'bad' : 'ok')}
    </div>
    <div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>الشهر</th><th>تشغيلي</th><th>استثماري</th><th class="hide-sm">تمويلي</th><th>صافي</th><th>الرصيد</th></tr></thead>
      <tbody>${(d.months || []).map(m => `<tr>
        <td>${bdi(mLabel(m.month))}</td>
        <td class="num">${bdi(fmt(m.operating_net))}</td>
        <td class="num">${bdi(fmt(m.investing_net))}</td>
        <td class="num hide-sm">${bdi(fmt(m.financing_net))}</td>
        <td class="num"><b>${bdi(fmt(m.net))}</b></td>
        <td class="num">${bdi(fmt(m.closing))}</td>
      </tr>`).join('')}</tbody>
      <tfoot><tr><td>الإجمالي</td><td class="num">${bdi(fmt((t.operating_in || 0) - (t.operating_out || 0)))}</td>
        <td class="num">${bdi(fmt((t.investing_in || 0) - (t.investing_out || 0)))}</td>
        <td class="num hide-sm">${bdi(fmt((t.financing_in || 0) - (t.financing_out || 0)))}</td>
        <td class="num">${bdi(fmt(t.net))}</td><td class="num">${bdi(fmt(d.closing))}</td></tr></tfoot>
    </table></div>
    <div class="tag" style="margin-top:8px">${esc(d.note || '')}</div>`;
  $('#cf-year').onchange = e => { trState.year = +e.target.value; route(); };
}

async function treasuryCheques() {
  const q = new URLSearchParams({direction: trState.dir, status: trState.status});
  const d = await api('/api/cheques?' + q);
  trState.rows = d.cheques || [];
  const s = d.summary || {};
  const dirBtn = (v, l) => `<button class="btn sm ${trState.dir === v ? '' : 'soft'}" data-dir="${v}">${l}</button>`;
  $('#tr-body').innerHTML = `
    <div class="kpis">
      ${kpi('تحت التحصيل', bdi(fmt(s.in_under_collection)), 'شيكات واردة لم تُحصَّل', ico.clock)}
      ${kpi('محصَّلة', bdi(fmt(s.in_collected)), 'دخلت الخزينة', ico.check, 'ok')}
      ${kpi('صادرة مستحقة', bdi(fmt(s.out_issued)), (s.out_overdue_count || 0) + ' شيك متأخر بمبلغ ' + fmt(s.out_overdue), ico.cash, (s.out_overdue_count || 0) ? 'bad' : '')}
      ${kpi('مرتدة', bdi(fmt(s.in_bounced)), 'شيكات واردة مرتجعة', ico.trend, s.in_bounced ? 'bad' : '')}
    </div>
    <div class="btn-row" style="margin-bottom:10px">
      ${dirBtn('', 'الكل')} ${dirBtn('in', 'واردة')} ${dirBtn('out', 'صادرة')}
      <button class="btn sm ghost" id="chq-new">${ico.plus} شيك جديد</button>
    </div>
    <div id="chq-form"></div>
    ${trState.rows.length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>الاستحقاق</th><th>النوع</th><th>رقم الشيك</th><th class="hide-sm">البنك</th><th>الطرف</th>
        <th>المبلغ</th><th>الحالة</th><th></th></tr></thead>
      <tbody>${trState.rows.map((c, i) => {
        const [cls, lbl] = CHQ_STATUS[c.status] || ['muted', c.status];
        const act = c.direction === 'in'
          ? (c.status === 'under_collection' ? `<button class="btn sm soft" data-set="${i}" data-st="collected">تحصيل</button>
             <button class="btn sm soft" data-set="${i}" data-st="bounced">ارتداد</button>` : '')
          : (c.status === 'issued' ? `<button class="btn sm soft" data-set="${i}" data-st="paid">سداد</button>` : '');
        return `<tr>
          <td>${bdi(fmtDate(c.due_date))}</td>
          <td>${c.direction === 'in' ? 'واردة' : 'صادرة'}</td>
          <td>${bdi(c.cheque_no)}</td>
          <td class="hide-sm">${esc(c.bank_name || '—')}</td>
          <td>${esc(c.party_name || '—')}</td>
          <td class="num">${bdi(fmt(c.amount))}</td>
          <td><span class="chip ${cls}">${lbl}</span></td>
          <td>${act}</td>
        </tr>`;
      }).join('')}</tbody></table></div>`
      : emptyState('لا توجد شيكات مسجلة', 'أضف شيكاً واردا أو صادرا من الزر أعلاه')}`;

  $$('[data-dir]').forEach(b => b.onclick = () => { trState.dir = b.dataset.dir; route(); });
  $('#chq-new').onclick = () => chequeForm(d);
  $$('[data-set]').forEach(b => b.onclick = async () => {
    const c = trState.rows[+b.dataset.set];
    try {
      await api(`/api/cheques/${c.id}`, {method: 'PUT', body: {
        direction: c.direction, cheque_no: c.cheque_no, bank_name: c.bank_name, party_id: c.party_id,
        project_id: c.project_id, amount: c.amount, issue_date: fmtDate(c.issue_date),
        due_date: fmtDate(c.due_date), status: b.dataset.st, notes: c.notes}});
      toast('تم تحديث حالة الشيك'); route();
    } catch (e) { toast(e.message, 'err'); }
  });
}

function chequeForm(d) {
  const host = $('#chq-form');
  host.innerHTML = `<div class="card pad" style="margin-bottom:10px">
    <div class="section-title" style="margin-top:0">شيك جديد</div>
    <div class="field-row">
      <label class="field"><span>النوع</span><select id="c-dir"><option value="in">وارد</option><option value="out">صادر</option></select></label>
      <label class="field"><span>رقم الشيك</span><input id="c-no" placeholder="123456"></label>
      <label class="field"><span>البنك</span><input id="c-bank" placeholder="اسم البنك"></label>
    </div>
    <div class="field-row">
      <label class="field"><span>الطرف</span><select id="c-party"><option value="">—</option>
        ${(d.parties || []).map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join('')}</select></label>
      <label class="field"><span>المشروع</span><select id="c-proj"><option value="">—</option>
        ${(d.projects || []).map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join('')}</select></label>
    </div>
    <div class="field-row">
      <label class="field"><span>المبلغ</span><input id="c-amt" type="number" step="0.01" min="0" inputmode="decimal"></label>
      <label class="field"><span>تاريخ الإصدار</span><input id="c-issue" type="date" value="${today()}"></label>
      <label class="field"><span>تاريخ الاستحقاق</span><input id="c-due" type="date" value="${today()}"></label>
    </div>
    <label class="field"><span>ملاحظات</span><input id="c-notes" placeholder="اختياري"></label>
    <div class="btn-row"><button class="btn" id="c-save">حفظ الشيك</button>
      <button class="btn soft" id="c-cancel">إلغاء</button></div>
  </div>`;
  $('#c-cancel').onclick = () => { host.innerHTML = ''; };
  $('#c-save').onclick = async () => {
    const body = {
      direction: $('#c-dir').value, cheque_no: $('#c-no').value.trim(), bank_name: $('#c-bank').value.trim() || null,
      party_id: $('#c-party').value ? +$('#c-party').value : null,
      project_id: $('#c-proj').value ? +$('#c-proj').value : null,
      amount: Number($('#c-amt').value || 0), issue_date: $('#c-issue').value, due_date: $('#c-due').value,
      notes: $('#c-notes').value.trim() || null
    };
    if (!body.cheque_no) return toast('رقم الشيك مطلوب', 'err');
    if (!(body.amount > 0)) return toast('المبلغ لازم يكون أكبر من صفر', 'err');
    try { await api('/api/cheques', {method: 'POST', body}); toast('تم حفظ الشيك'); route(); }
    catch (e) { toast(e.message, 'err'); }
  };
}

async function treasuryBudget() {
  const projs = await api('/api/lookups');
  const list = projs.projects || [];
  const pid = trState.project || (list[0] && list[0].id);
  trState.project = pid;
  if (!pid) { $('#tr-body').innerHTML = emptyState('لا توجد مشروعات', 'أضف مشروعاً أولاً'); return; }
  const d = await api(`/api/budget?project_id=${pid}&year=${trState.year}`);
  const t = d.totals || {};
  const monthRows = d.rows.filter(r => r.month === trState.bmonth);
  $('#tr-body').innerHTML = `
    <div class="card pad" style="margin-bottom:10px"><div class="field-row">
      <label class="field"><span>المشروع</span><select id="b-proj">${list.map(p =>
        `<option value="${p.id}" ${p.id === pid ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}</select></label>
      <label class="field"><span>السنة</span><select id="b-year">${[trState.year - 1, trState.year, trState.year + 1]
        .map(y => `<option ${y === trState.year ? 'selected' : ''}>${y}</option>`).join('')}</select></label>
      <label class="field"><span>الشهر</span><select id="b-month">${Array.from({length: 12}, (_, i) => {
        const m = `${trState.year}-${String(i + 1).padStart(2, '0')}`;
        return `<option value="${m}" ${m === trState.bmonth ? 'selected' : ''}>${mLabel(m)}</option>`;}).join('')}</select></label>
    </div></div>
    <div class="kpis">
      ${kpi('التقديري للسنة', bdi(fmt(t.estimated)), 'موازنة ' + trState.year, ico.reports)}
      ${kpi('الفعلي للسنة', bdi(fmt(t.actual)), 'من القيود المرحّلة', ico.trend, 'ok')}
      ${kpi('الفرق', bdi(fmt(t.variance)), t.pct == null ? 'لا توجد موازنة' : 'نسبة الصرف ' + fmt(t.pct, 1) + '%',
        ico.cash, (t.variance || 0) > 0 ? 'bad' : 'ok')}
    </div>
    <div class="card table-wrap" style="margin-bottom:12px"><table class="data docs-table">
      <thead><tr><th>الشهر</th><th>تقديري</th><th>فعلي</th><th>الفرق</th></tr></thead>
      <tbody>${(d.months || []).map(m => `<tr>
        <td>${bdi(mLabel(m.month))}</td><td class="num">${bdi(fmt(m.estimated))}</td>
        <td class="num">${bdi(fmt(m.actual))}</td>
        <td class="num">${bdi(fmt(m.variance))}</td></tr>`).join('')}</tbody></table></div>
    <div class="card pad" style="margin-bottom:10px">
      <div class="section-title" style="margin-top:0">بنود ${bdi(mLabel(trState.bmonth))}</div>
      <div class="field-row">
        <label class="field"><span>الحساب</span><select id="b-acc">${(d.accounts || []).map(a =>
          `<option value="${a.code}">${bdi(a.code)} — ${esc(a.name)}</option>`).join('')}</select></label>
        <label class="field"><span>المبلغ التقديري</span><input id="b-amt" type="number" step="0.01" inputmode="decimal" placeholder="0 = حذف"></label>
      </div>
      <button class="btn sm" id="b-save">حفظ البند</button>
    </div>
    ${monthRows.length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>الحساب</th><th>تقديري</th><th>فعلي</th><th>الفرق</th><th class="hide-sm">%</th></tr></thead>
      <tbody>${monthRows.map(r => `<tr>
        <td>${bdi(r.account_code)} ${esc(r.account_name)}</td>
        <td class="num">${bdi(fmt(r.estimated))}</td>
        <td class="num">${bdi(fmt(r.actual))}</td>
        <td class="num">${bdi(fmt(r.variance))}</td>
        <td class="num hide-sm">${r.pct == null ? '—' : bdi(fmt(r.pct, 1))}</td></tr>`).join('')}</tbody></table></div>`
      : emptyState('لا توجد بنود في هذا الشهر', 'أدخل المبلغ التقديري للحساب لحفظه')}`;
  $('#b-proj').onchange = e => { trState.project = +e.target.value; route(); };
  $('#b-year').onchange = e => { trState.year = +e.target.value; route(); };
  $('#b-month').onchange = e => { trState.bmonth = e.target.value; route(); };
  $('#b-save').onclick = async () => {
    try {
      await api('/api/budget', {method: 'POST', body: {
        project_id: pid, account_code: $('#b-acc').value, period_month: trState.bmonth + '-01',
        amount: Number($('#b-amt').value || 0)}});
      toast('تم حفظ الموازنة'); route();
    } catch (e) { toast(e.message, 'err'); }
  };
}

/* ============================================================
   المحاسبة: دفتر اليومية — الأستاذ العام — الإقفال الشهري
   ============================================================ */
const accState2 = {from: today().slice(0, 4) + '-01-01', to: today(), q: '', status: '', code: '', open: null};
const ACC_TABS = [['journal', 'دفتر اليومية'], ['ledger', 'الأستاذ العام'], ['closing', 'الإقفال الشهري']];

async function screenAccounting(kind) {
  const tab = ACC_TABS.some(t => t[0] === kind) ? kind : 'journal';
  shell('accounting', `<div class="title">المحاسبة <small>القيود والأستاذ والإقفال</small></div>
    <div class="btn-row">${ACC_TABS.map(t =>
      `<a class="btn sm ${tab === t[0] ? '' : 'soft'}" href="#/accounting/${t[0]}">${esc(t[1])}</a>`).join('')}</div>`,
    `<div id="ac-body"><div class="card pad"><div class="skeleton"></div></div></div>`);
  if (tab === 'journal') return accountingJournal();
  if (tab === 'ledger') return accountingLedger();
  return accountingClosing();
}

async function accountingJournal() {
  const qs = new URLSearchParams({date_from: accState2.from, date_to: accState2.to,
    q: accState2.q, status: accState2.status});
  const d = await api('/api/journal?' + qs);
  const rows = d.entries || [];
  $('#ac-body').innerHTML = `
    <div class="card pad" style="margin-bottom:10px">
      <div class="field-row">
        <label class="field"><span>من تاريخ</span><input id="j-from" type="date" value="${accState2.from}"></label>
        <label class="field"><span>إلى تاريخ</span><input id="j-to" type="date" value="${accState2.to}"></label>
        <label class="field"><span>بحث</span><input id="j-q" placeholder="رقم المستند أو البيان" value="${esc(accState2.q)}"></label>
        <label class="field"><span>الحالة</span><select id="j-status">
          <option value="">الكل</option>
          ${['draft', 'approved', 'posted'].map(s => `<option value="${s}" ${accState2.status === s ? 'selected' : ''}>${DOC_STATUS[s]}</option>`).join('')}
        </select></label>
      </div>
    </div>
    <div class="btn-row" style="margin-bottom:8px">
      <span class="tag">إجمالي مدين: <b>${bdi(fmt(d.totals.debit))}</b></span>
      <span class="tag">إجمالي دائن: <b>${bdi(fmt(d.totals.credit))}</b></span>
      <span class="tag">عدد القيود: ${rows.length}</span>
    </div>
    ${rows.length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>التاريخ</th><th>القيد</th><th>المستند</th><th class="hide-sm">المشروع</th><th>المبلغ</th><th>الحالة</th></tr></thead>
      <tbody>${rows.map(e => `<tr class="j-row" data-id="${e.id}" style="cursor:pointer">
        <td>${bdi(fmtDate(e.entry_date))}</td>
        <td>#${e.id}</td>
        <td><a href="#/documents/${e.document_id}">${bdi(e.doc_no || '—')}</a> <span class="tag">${esc(DOC_LABEL[e.doc_type] || e.doc_type)}</span></td>
        <td class="hide-sm">${esc(e.project_name || '—')}</td>
        <td class="num">${bdi(fmt(e.total))}</td>
        <td>${chip(e.status)}</td>
      </tr>`).join('')}</tbody></table></div>`
      : emptyState('لا توجد قيود في الفترة', 'تظهر القيود بعد إنشاء المستندات وترحيلها')}
    <div id="j-detail" style="margin-top:12px"></div>`;
  const reload = () => {
    accState2.from = $('#j-from').value; accState2.to = $('#j-to').value;
    accState2.q = $('#j-q').value.trim(); accState2.status = $('#j-status').value; route();
  };
  $('#j-from').onchange = reload; $('#j-to').onchange = reload;
  $('#j-status').onchange = reload;
  $('#j-q').onkeydown = e => { if (e.key === 'Enter') reload(); };
  $$('.j-row').forEach(tr => tr.onclick = () => journalDetail(+tr.dataset.id));
}

async function journalDetail(id) {
  const host = $('#j-detail');
  host.innerHTML = `<div class="card pad"><div class="skeleton"></div></div>`;
  const d = await api(`/api/journal/${id}`);
  const e = d.entry, lines = d.lines || [];
  host.innerHTML = `<div class="card pad">
    <div class="section-title" style="margin-top:0">قيد #${e.id} — ${bdi(fmtDate(e.entry_date))} ${chip(e.status)}</div>
    <div class="btn-row" style="margin-bottom:8px">
      <span class="tag">المستند: ${bdi(e.doc_no || '—')}</span>
      <span class="tag">مدين: <b>${bdi(fmt(d.totals.debit))}</b></span>
      <span class="tag">دائن: <b>${bdi(fmt(d.totals.credit))}</b></span>
      ${e.project_name ? `<span class="tag">${esc(e.project_name)}</span>` : ''}
    </div>
    <div class="table-wrap"><table class="data">
      <thead><tr><th>الحساب</th><th class="hide-sm">الطرف</th><th class="hide-sm">المشروع</th><th>مدين</th><th>دائن</th></tr></thead>
      <tbody>${lines.map(l => `<tr>
        <td>${bdi(l.account_code)} ${esc(l.account_name)}</td>
        <td class="hide-sm">${esc(l.party_name || '—')}</td>
        <td class="hide-sm">${esc(l.project_name || '—')}</td>
        <td class="num">${+l.debit ? bdi(fmt(l.debit)) : '—'}</td>
        <td class="num">${+l.credit ? bdi(fmt(l.credit)) : '—'}</td>
      </tr>`).join('')}</tbody>
      <tfoot><tr><td colspan="${3}" class="hide-sm">الإجمالي</td><td colspan="1" class="num">${bdi(fmt(d.totals.debit))}</td>
        <td class="num">${bdi(fmt(d.totals.credit))}</td></tr></tfoot>
    </table></div>
    <div class="btn-row" style="margin-top:8px"><a class="btn sm soft" href="#/documents/${e.document_id}">فتح المستند</a></div>
  </div>`;
}

async function accountingLedger() {
  const accs = await api('/api/accounts');
  const list = (accs.accounts || []).filter(a => a.is_postable);
  const code = accState2.code || list[0]?.code || '';
  accState2.code = code;
  const from = accState2.from, to = accState2.to;
  const d = await api(`/api/account-ledger?code=${encodeURIComponent(code)}&date_from=${from}&date_to=${to}`);
  const lines = d.lines || [];
  $('#ac-body').innerHTML = `
    <div class="card pad" style="margin-bottom:10px">
      <div class="field-row">
        <label class="field"><span>الحساب</span><select id="l-code">${list.map(a =>
          `<option value="${a.code}" ${a.code === code ? 'selected' : ''}>${bdi(a.code)} — ${esc(a.name)}</option>`).join('')}</select></label>
        <label class="field"><span>من</span><input id="l-from" type="date" value="${from}"></label>
        <label class="field"><span>إلى</span><input id="l-to" type="date" value="${to}"></label>
      </div>
    </div>
    <div class="card pad" style="margin-bottom:10px">
      <div class="section-title" style="margin-top:0">${bdi(code)} — ${esc(d.account?.name || '')}</div>
      <div class="btn-row">
        <span class="tag">افتتاحي: <b>${bdi(fmt(d.opening))}</b></span>
        <span class="tag">مدين: <b>${bdi(fmt(d.period_debit))}</b></span>
        <span class="tag">دائن: <b>${bdi(fmt(d.period_credit))}</b></span>
        <span class="tag">ختامي: <b>${bdi(fmt(d.closing))}</b></span>
      </div>
    </div>
    ${lines.length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>التاريخ</th><th>قيد</th><th class="hide-sm">المشروع</th><th class="hide-sm">الطرف</th><th>مدين</th><th>دائن</th></tr></thead>
      <tbody>${lines.map(l => `<tr>
        <td>${bdi(fmtDate(l.entry_date))}</td><td>#${l.entry_id}</td>
        <td class="hide-sm">${esc(l.project_name || '—')}</td>
        <td class="hide-sm">${esc(l.party_name || '—')}</td>
        <td class="num">${+l.debit ? bdi(fmt(l.debit)) : '—'}</td>
        <td class="num">${+l.credit ? bdi(fmt(l.credit)) : '—'}</td></tr>`).join('')}</tbody></table></div>`
      : emptyState('لا توجد حركات على هذا الحساب في الفترة', 'جرّب توسيع المدة')}`;
  const reload = () => {
    accState2.code = $('#l-code').value; accState2.from = $('#l-from').value;
    accState2.to = $('#l-to').value; route();
  };
  $('#l-code').onchange = reload; $('#l-from').onchange = reload; $('#l-to').onchange = reload;
}

async function accountingClosing() {
  const d = await api('/api/periods');
  const rows = d.periods || [];
  $('#ac-body').innerHTML = `
    <div class="alert" style="margin-bottom:10px">الإقفال يمنع الترحيل داخل الفترة. لا يُقفل فترة فيها قيود غير مرحّلة.</div>
    ${rows.length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>الفترة</th><th>من</th><th>إلى</th><th>قيود</th><th class="hide-sm">غير مرحّل</th><th>الحالة</th><th></th></tr></thead>
      <tbody>${rows.map(p => `<tr>
        <td>#${p.id}</td>
        <td>${bdi(fmtDate(p.start_date))}</td>
        <td>${bdi(fmtDate(p.end_date))}</td>
        <td class="num">${p.entries}</td>
        <td class="num hide-sm">${p.unposted}</td>
        <td>${p.is_open ? '<span class="chip approved">مفتوحة</span>' : '<span class="chip posted">مقفلة</span>'}</td>
        <td>${p.is_open
          ? `<button class="btn sm soft" data-close="${p.id}" ${p.unposted ? 'disabled' : ''}>إقفال</button>`
          : `<button class="btn sm soft" data-open="${p.id}">فتح</button>`}</td>
      </tr>`).join('')}</tbody></table></div>`
      : emptyState('لا توجد فترات مالية', 'تُنشأ الفترات تلقائياً عند التهيئة')}`;
  $$('[data-close]').forEach(b => b.onclick = async () => {
    try { await api(`/api/periods/${b.dataset.close}/close`, {method: 'POST'}); toast('تم إقفال الفترة'); route(); }
    catch (e) { toast(e.message, 'err'); }
  });
  $$('[data-open]').forEach(b => b.onclick = async () => {
    try { await api(`/api/periods/${b.dataset.open}/open`, {method: 'POST'}); toast('تم فتح الفترة'); route(); }
    catch (e) { toast(e.message, 'err'); }
  });
}

/* ============================================================
   تشوينات الموقع (محضر تشوينات)
   ============================================================ */
const storeState = {project: null, form: false, data: null};
const qfmt = v => { const n = Number(v || 0); return fmt(n, Number.isInteger(n) ? 0 : 3); };
const dmy = v => { const [y, m, d] = String(v || '').slice(0, 10).split('-'); return y ? `${+d}/${+m}/${y}` : '—'; };

async function screenSiteStores() {
  const projs = await api('/api/lookups');
  const list = projs.projects || [];
  const pid = storeState.project || (list[0] && list[0].id);
  storeState.project = pid;
  const d = await api('/api/site-stores' + (pid ? '?project_id=' + pid : ''));
  storeState.data = d;
  const t = d.totals || {};
  shell('stock', `<div class="title">تشوينات الموقع <small>محاضر التشوين وأرصدة مواد الموقع</small></div>
    <div class="btn-row">
      <a class="btn sm soft" href="#/stock/balances">أرصدة الأصناف</a>
      <a class="btn sm soft" href="#/stock/movements">حركات المخزن</a>
      <a class="btn sm" href="#/stock/stores">تشوينات الموقع</a>
      <button class="btn sm ghost" id="tsw-new">${ico.plus} محضر تشوين</button>
    </div>`,
    `<div class="card pad" style="margin-bottom:10px">
      <label class="field" style="margin:0"><span>المشروع</span><select id="tsw-proj">${list.map(p =>
        `<option value="${p.id}" ${p.id === pid ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}</select></label>
    </div>
    <div class="kpis">
      ${kpi('قيمة التشوينات', bdi(fmt(t.value)), (t.items || 0) + ' صنف في الموقع', ico.box)}
      ${kpi('عدد المحاضر', String(t.docs || 0), 'محضر تشوين مسجّل', ico.docs)}
      ${kpi('إجمالي الكميات', bdi(fmt(t.qty, 3)), 'مجموع الوارد للموقع', ico.trend)}
    </div>
    <div id="tsw-form"></div>
    <div class="card table-wrap" style="margin-bottom:12px"><table class="data docs-table">
      <thead><tr><th>الصنف</th><th>الوحدة</th><th>وارد</th><th>مصروف</th><th>المتبقي</th>
        <th class="hide-sm">متوسط السعر</th><th>القيمة</th></tr></thead>
      <tbody>${(d.items || []).length ? d.items.map(r => `<tr>
        <td>${esc(r.name)}${r.item_code ? ` <span class="tag">${bdi(r.item_code)}</span>` : ''}</td>
        <td>${esc(r.uom || '—')}</td>
        <td class="num">${bdi(qfmt(r.received))}</td>
        <td class="num">${r.consumed ? bdi(qfmt(r.consumed)) : '—'}</td>
        <td class="num"><b>${bdi(qfmt(r.remaining))}</b></td>
        <td class="num hide-sm">${bdi(fmt(r.avg_price))}</td>
        <td class="num">${bdi(fmt(r.value))}</td>
      </tr>`).join('') : `<tr><td colspan="7">${emptyState('لا توجد تشوينات لهذا المشروع', 'اضغط «محضر تشوين» لإضافة أول محضر')}</td></tr>`}</tbody>
    </table></div>
    <div class="section-title">محاضر التشوين</div>
    ${(d.docs || []).length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>المحضر</th><th>التاريخ</th><th>المستلم</th><th class="hide-sm">الجهة</th>
        <th class="hide-sm">بنود</th><th>الكمية</th><th>القيمة</th><th></th></tr></thead>
      <tbody>${d.docs.map(x => `<tr>
        <td>${bdi(x.doc_no || ('#' + x.id))}</td>
        <td>${bdi(fmtDate(x.doc_date))}</td>
        <td>${esc(x.recipient)}</td>
        <td class="hide-sm">${esc(x.entity || '—')}</td>
        <td class="hide-sm">${x.line_count}</td>
        <td class="num">${bdi(qfmt(x.total_qty))}</td>
        <td class="num">${bdi(fmt(x.total_value))}</td>
        <td><button class="btn sm soft" data-print="${x.id}">طباعة</button></td>
      </tr>`).join('')}</tbody></table></div>`
      : emptyState('لا توجد محاضر', 'أنشئ محضر تشوين جديد من الزر أعلاه')}`);
  $('#tsw-proj').onchange = e => { storeState.project = +e.target.value; route(); };
  $('#tsw-new').onclick = () => siteStoreForm(pid, d);
  $$('[data-print]').forEach(b => b.onclick = () => printTashwin(+b.dataset.print));
}

function siteStoreForm(pid, d) {
  const host = $('#tsw-form');
  const lineRow = (i) => `<tr>
    <td><input class="tsw-desc" placeholder="بيان الصنف" style="min-width:190px"></td>
    <td><input class="tsw-uom" placeholder="متر" style="width:80px"></td>
    <td><input class="tsw-qty" type="number" step="0.001" min="0" inputmode="decimal" style="width:95px"></td>
    <td><input class="tsw-price" type="number" step="0.01" min="0" inputmode="decimal" style="width:100px" placeholder="0"></td>
    <td><input class="tsw-note" placeholder="ملاحظات" style="width:130px"></td>
    <td><button type="button" class="btn sm ghost tsw-del">حذف</button></td>
  </tr>`;
  host.innerHTML = `<div class="card pad" style="margin-bottom:10px">
    <div class="section-title" style="margin-top:0">محضر تشوين جديد</div>
    <div class="field-row">
      <label class="field"><span>التاريخ</span><input id="tsw-date" type="date" value="${today()}"></label>
      <label class="field"><span>اسم المستلم</span><input id="tsw-recipient" placeholder="شركة جرين موديننج للمقاولات - GMC"></label>
    </div>
    <label class="field"><span>الجهة المستلمة</span><input id="tsw-entity" placeholder="مستشفى هيفين 6 اكتوبر"></label>
    <div class="table-wrap" style="margin:10px 0"><table class="data">
      <thead><tr><th>البيان</th><th>الوحدة</th><th>الكمية</th><th>سعر الوحدة</th><th>ملاحظات</th><th></th></tr></thead>
      <tbody id="tsw-lines">${lineRow(0)}</tbody>
    </table></div>
    <div class="btn-row">
      <button class="btn sm soft" id="tsw-add">${ico.plus} بند</button>
      <button class="btn" id="tsw-save">حفظ وطباعة</button>
      <button class="btn ghost" id="tsw-cancel">إلغاء</button>
    </div>
  </div>`;
  const bindDel = () => $$('#tsw-lines .tsw-del').forEach(b => b.onclick = () => { b.closest('tr').remove(); });
  bindDel();
  $('#tsw-add').onclick = () => { $('#tsw-lines').insertAdjacentHTML('beforeend', lineRow(0)); bindDel(); };
  $('#tsw-cancel').onclick = () => { host.innerHTML = ''; };
  $('#tsw-save').onclick = async () => {
    const lines = $$('#tsw-lines tr').map(tr => ({
      description: tr.querySelector('.tsw-desc').value.trim(),
      uom: tr.querySelector('.tsw-uom').value.trim() || null,
      qty: Number(tr.querySelector('.tsw-qty').value || 0),
      unit_price: Number(tr.querySelector('.tsw-price').value || 0),
      notes: tr.querySelector('.tsw-note').value.trim() || null
    })).filter(l => l.description && l.qty > 0);
    if (!lines.length) return toast('أضف بنداً واحداً على الأقل بكمية', 'err');
    if (!$('#tsw-recipient').value.trim()) return toast('اسم المستلم مطلوب', 'err');
    try {
      const r = await api('/api/site-stores', {method: 'POST', body: {
        doc_date: $('#tsw-date').value, project_id: pid,
        recipient: $('#tsw-recipient').value.trim(),
        entity: $('#tsw-entity').value.trim() || null, lines}});
      toast('تم حفظ المحضر ' + r.doc_no);
      host.innerHTML = '';
      await screenSiteStores();
      printTashwin(r.id);
    } catch (e) { toast(e.message, 'err'); }
  };
}

async function printTashwin(id) {
  let payload;
  try { payload = await api('/api/site-stores/' + id); }
  catch (e) { return toast(e.message, 'err'); }
  const x = payload.doc, lines = x.lines || [];
  const rows = lines.map((l, i) => `<tr>
    <td>${i + 1}</td>
    <td class="txt">${esc(l.item_name || l.description)}</td>
    <td>${esc(l.uom || '')}</td>
    <td>${bdi(qfmt(l.qty))}</td>
    <td class="txt">${esc(l.notes || '')}</td>
  </tr>`).join('');
  const host = document.createElement('div');
  host.className = 'print-sheet portrait';
  host.innerHTML = `
    <div class="ps-logo">
      <img src="logo.png" alt="ALFAGR">
      <div class="ps-co">شركة الفجر ميديكال<small>ALFAGR MEDICAL COMPANY — MEDICAL EQUIPMENT SUPPLY &amp; SUPPORT</small></div>
    </div>
    <hr class="ps-hr">
    <div class="ps-h1">محضر تشوينات</div>
    <div class="ps-line">التاريخ: <b>${bdi(dmy(x.doc_date))}</b></div>
    <div class="ps-line">اسم المستلم: <b>${esc(x.recipient)}</b></div>
    <div class="ps-line">الجهة المستلمه: <b>${esc(x.entity || x.project_name || '—')}</b></div>
    <div class="ps-body">نحيط علم سيادتكم بأنه تم تشوين الأصناف التالية والخاصة ${esc(x.entity || x.project_name || '')}
      بتاريخ ${bdi(dmy(x.doc_date))} ومحتواها كالآتي:-</div>
    <table class="ps-table">
      <thead><tr><th style="width:34px">م</th><th>البيان</th><th style="width:70px">الوحدة</th><th style="width:90px">الكمية</th><th style="width:130px">ملاحظات</th></tr></thead>
      <tbody>${rows || '<tr><td colspan="5">لا توجد بنود</td></tr>'}</tbody>
    </table>
    <div class="ps-sign">
      <div>المستلم: ........................................</div>
      <div>التوقيع: ........................................</div>
    </div>
    <div class="ps-stamp"><img src="logo.png" alt="ختم"></div>
    <div class="ps-foot">
      Add.: 7 Omar Toussoun Sphinx Sq., Al-Agouza - Post code 12655 · Tel/Fax: 33461396 ·
      GSM: 01116116090 / 01224531921 · E-mail: info@alfagrmedical.com · www.alfagrmedical.com<br>
      محضر رقم ${bdi(x.doc_no || '#' + x.id)} — ${esc(x.project_name || '')}
    </div>
    <div class="ps-actions">
      <button class="btn" onclick="window.print()">طباعة / حفظ PDF</button>
      <button class="btn ghost" onclick="this.closest('.print-sheet').remove()">إغلاق</button>
    </div>`;
  document.body.appendChild(host);
}

/* ============================================================
   المبيعات والعملاء
   ============================================================ */
const salesState = {party: null, from: today().slice(0, 4) + '-01-01', to: today()};

async function screenSales() {
  const d = await api('/api/customers');
  const inv = await api(`/api/sales-invoices?date_from=${salesState.from}&date_to=${salesState.to}`);
  const t = d.totals || {};
  shell('sales', `<div class="title">المبيعات والعملاء <small>أرصدة العملاء والمستخلصات المفوترة</small></div>`,
    `<div class="kpis">
      ${kpi('المستحق على العملاء', bdi(fmt(t.receivable)), 'مستخلصات غير محصّلة (12201)', ico.cash, t.receivable > 0 ? 'warn' : '')}
      ${kpi('محتجزات لدى العملاء', bdi(fmt(t.retention)), 'تُسترد بعد الضمان (12202)', ico.clock)}
      ${kpi('إجمالي المفوتر', bdi(fmt(t.invoiced)), 'إيراد مستخلصات مرحّل', ico.trend)}
      ${kpi('المحصَّل', bdi(fmt(t.collected)), 'من العملاء', ico.check, 'ok')}
    </div>
    <div class="section-title">العملاء</div>
    <div class="card table-wrap" style="margin-bottom:12px"><table class="data docs-table">
      <thead><tr><th>العميل</th><th class="hide-sm">الهاتف</th><th>المستحق</th><th class="hide-sm">محتجزات</th>
        <th>المفوتر</th><th class="hide-sm">المحصَّل</th><th class="hide-sm">آخر حركة</th></tr></thead>
      <tbody>${(d.customers || []).map(c => `<tr class="cus-row" data-id="${c.id}" style="cursor:pointer">
        <td>${esc(c.name)}</td>
        <td class="hide-sm">${bdi(c.phone || '—')}</td>
        <td class="num"><b>${bdi(fmt(c.receivable))}</b></td>
        <td class="num hide-sm">${bdi(fmt(c.retention))}</td>
        <td class="num">${bdi(fmt(c.invoiced))}</td>
        <td class="num hide-sm">${bdi(fmt(c.collected))}</td>
        <td class="hide-sm">${bdi(fmtDate(c.last_move))}</td>
      </tr>`).join('')}</tbody></table></div>
    <div id="cus-stmt"></div>
    <div class="section-title">فواتير البيع (المستخلصات) ${bdi(salesState.from)} → ${bdi(salesState.to)}</div>
    ${(inv.invoices || []).length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>التاريخ</th><th>المستند</th><th class="hide-sm">المشروع</th><th class="hide-sm">العميل</th>
        <th>الإجمالي</th><th>الاستقطاعات</th><th>الحالة</th></tr></thead>
      <tbody>${inv.invoices.map(x => `<tr>
        <td>${bdi(fmtDate(x.doc_date))}</td>
        <td><a href="#/documents/${x.id}">${bdi(x.doc_no)}</a> <span class="tag">${esc(DOC_LABEL[x.doc_type] || x.doc_type)}</span></td>
        <td class="hide-sm">${esc(x.project_name || '—')}</td>
        <td class="hide-sm">${esc(x.party_name || '—')}</td>
        <td class="num">${bdi(fmt(x.gross))}</td>
        <td class="num">${bdi(fmt(x.deductions))}</td>
        <td>${chip(x.status)}</td></tr>`).join('')}</tbody>
      <tfoot><tr><td colspan="4">الإجمالي</td><td class="num">${bdi(fmt(inv.totals.gross))}</td>
        <td class="num">${bdi(fmt(inv.totals.deductions))}</td><td></td></tr></tfoot>
    </table></div>` : emptyState('لا توجد فواتير في الفترة', 'المستخلصات تظهر بعد إنشائها')}`);
  $$('.cus-row').forEach(tr => tr.onclick = () => customerStatement(+tr.dataset.id));
}

async function customerStatement(partyId) {
  const host = $('#cus-stmt');
  host.innerHTML = `<div class="card pad"><div class="skeleton"></div></div>`;
  const d = await api(`/api/customer-statement?party_id=${partyId}&date_from=${salesState.from}&date_to=${salesState.to}`);
  const lines = d.lines || [];
  host.innerHTML = `<div class="card pad">
    <div class="section-title" style="margin-top:0">كشف حساب ${esc(d.party.name)}</div>
    <div class="btn-row" style="margin-bottom:8px">
      <span class="tag">افتتاحي: <b>${bdi(fmt(d.opening))}</b></span>
      <span class="tag">مدين: <b>${bdi(fmt(d.period_debit))}</b></span>
      <span class="tag">دائن: <b>${bdi(fmt(d.period_credit))}</b></span>
      <span class="tag">ختامي: <b>${bdi(fmt(d.closing))}</b></span>
    </div>
    ${lines.length ? `<div class="table-wrap"><table class="data">
      <thead><tr><th>التاريخ</th><th>المستند</th><th class="hide-sm">الحساب</th><th class="hide-sm">المشروع</th>
        <th>مدين</th><th>دائن</th><th>الرصيد</th></tr></thead>
      <tbody>${lines.map(l => `<tr>
        <td>${bdi(fmtDate(l.entry_date))}</td>
        <td>${l.document_id ? `<a href="#/documents/${l.document_id}">${bdi(l.doc_no || '—')}</a>` : '#' + l.entry_id}</td>
        <td class="hide-sm">${bdi(l.account_code)}</td>
        <td class="hide-sm">${esc(l.project_name || '—')}</td>
        <td class="num">${+l.debit ? bdi(fmt(l.debit)) : '—'}</td>
        <td class="num">${+l.credit ? bdi(fmt(l.credit)) : '—'}</td>
        <td class="num"><b>${bdi(fmt(l.running))}</b></td></tr>`).join('')}</tbody></table></div>`
      : emptyState('لا توجد حركات في الفترة', 'جرّب توسيع المدة')}
  </div>`;
  host.scrollIntoView({behavior: 'smooth', block: 'start'});
}

/* ============================================================
   المقاولات: خطابات الضمان — التغييرية — فروق الأسعار
   ============================================================ */
const conState = {tab: 'guarantees', project: '', form: false};
const CON_TABS = [['guarantees', 'خطابات الضمان'], ['variation', 'أوامر تغييرية'], ['price', 'فروق أسعار']];

async function screenContracts(kind) {
  const tab = CON_TABS.some(t => t[0] === kind) ? kind : 'guarantees';
  shell('contracts', `<div class="title">المقاولات <small>الضمانات والتغييرية وفروق الأسعار</small></div>
    <div class="btn-row">${CON_TABS.map(t =>
      `<a class="btn sm ${tab === t[0] ? '' : 'soft'}" href="#/contracts/${t[0]}">${esc(t[1])}</a>`).join('')}</div>`,
    `<div id="con-body"><div class="card pad"><div class="skeleton"></div></div></div>`);
  if (tab === 'guarantees') return contractsGuarantees();
  return contractsDocs(tab);
}

async function contractsGuarantees() {
  const d = await api('/api/guarantees');
  const t = d.totals || {};
  const rows = d.guarantees || [];
  $('#con-body').innerHTML = `
    <div class="kpis">
      ${kpi('خطابات سارية', String(t.active || 0), 'بمبلغ ' + fmt(t.active_amount), ico.doc)}
      ${kpi('تنتهي خلال 60 يوم', String(t.expiring || 0), 'تحتاج تجديد أو إفراج', ico.clock, t.expiring ? 'warn' : '')}
      ${kpi('غطاء نقدي', bdi(fmt(t.margin)), 'المحتجز لدى البنوك', ico.cash)}
    </div>
    <div class="btn-row" style="margin-bottom:10px">
      <button class="btn sm ghost" id="g-new">${ico.plus} خطاب ضمان</button>
    </div>
    <div id="g-form"></div>
    ${rows.length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>رقم الخطاب</th><th>المشروع</th><th class="hide-sm">البنك</th><th>النوع</th>
        <th>المبلغ</th><th class="hide-sm">الغطاء</th><th>الانتهاء</th><th class="hide-sm">متبقي</th><th>الحالة</th><th></th></tr></thead>
      <tbody>${rows.map(g => `<tr>
        <td>${bdi(g.letter_no || '—')}</td>
        <td>${esc(g.project_name || '—')}</td>
        <td class="hide-sm">${esc(g.bank_name || '—')}</td>
        <td>${esc(d.kinds[g.kind] || g.kind)}</td>
        <td class="num">${bdi(fmt(g.amount))}</td>
        <td class="num hide-sm">${bdi(fmt(g.cash_margin))}</td>
        <td>${bdi(fmtDate(g.expiry_date))}</td>
        <td class="hide-sm">${g.days_left == null ? '—' : bdi(g.days_left)}</td>
        <td><span class="chip ${g.status === 'active' ? 'approved' : g.status === 'expired' ? 'draft' : 'posted'}">${esc(d.statuses[g.status] || g.status)}</span></td>
        <td style="white-space:nowrap">${g.status === 'active' ? `<button class="btn sm soft" data-rel="${g.id}">إفراج</button>` : ''}
          <button class="btn sm soft" data-att-g="${g.id}">مرفقات${+g.attachments ? ' (' + g.attachments + ')' : ''}</button></td>
      </tr>`).join('')}</tbody></table></div><div id="att-guarantee"></div>`
      : emptyState('لا توجد خطابات ضمان', 'أضف خطاباً جديداً من الزر أعلاه')}`;
  $('#g-new').onclick = () => guaranteeForm(d);
  $$('[data-att-g]').forEach(b => b.onclick = () => attachmentsPanel('guarantee', +b.dataset.attG, '#att-guarantee'));
  $$('[data-rel]').forEach(b => b.onclick = async () => {
    const g = rows.find(x => x.id === +b.dataset.rel);
    try {
      await api(`/api/guarantees/${g.id}`, {method: 'PUT', body: {
        project_id: g.project_id, bank_id: g.bank_id, kind: g.kind, amount: g.amount,
        cash_margin: g.cash_margin, expiry_date: fmtDate(g.expiry_date),
        issue_date: g.issue_date ? fmtDate(g.issue_date) : null, letter_no: g.letter_no,
        status: 'released', notes: g.notes}});
      toast('تم الإفراج عن الخطاب'); route();
    } catch (e) { toast(e.message, 'err'); }
  });
}

function guaranteeForm(d) {
  const host = $('#g-form');
  host.innerHTML = `<div class="card pad" style="margin-bottom:10px">
    <div class="section-title" style="margin-top:0">خطاب ضمان جديد</div>
    <div class="field-row">
      <label class="field"><span>المشروع</span><select id="g-proj">${(d.projects || []).map(p =>
        `<option value="${p.id}">${esc(p.name)}</option>`).join('')}</select></label>
      <label class="field"><span>البنك</span><select id="g-bank">${(d.banks || []).length
        ? d.banks.map(b => `<option value="${b.id}">${esc(b.name)}</option>`).join('')
        : '<option value="">— أضف بنكاً من البيانات الأساسية —</option>'}</select></label>
    </div>
    <div class="field-row">
      <label class="field"><span>النوع</span><select id="g-kind">${Object.entries(d.kinds).map(([k, v]) =>
        `<option value="${k}">${esc(v)}</option>`).join('')}</select></label>
      <label class="field"><span>رقم الخطاب</span><input id="g-no" placeholder="رقم خطاب البنك"></label>
    </div>
    <div class="field-row">
      <label class="field"><span>المبلغ</span><input id="g-amt" type="number" step="0.01" min="0" inputmode="decimal"></label>
      <label class="field"><span>الغطاء النقدي</span><input id="g-margin" type="number" step="0.01" min="0" inputmode="decimal" placeholder="0"></label>
    </div>
    <div class="field-row">
      <label class="field"><span>تاريخ الإصدار</span><input id="g-issue" type="date" value="${today()}"></label>
      <label class="field"><span>تاريخ الانتهاء</span><input id="g-exp" type="date"></label>
    </div>
    <div class="btn-row"><button class="btn" id="g-save">حفظ</button>
      <button class="btn ghost" id="g-cancel">إلغاء</button></div>
  </div>`;
  $('#g-cancel').onclick = () => { host.innerHTML = ''; };
  $('#g-save').onclick = async () => {
    const body = {
      project_id: +$('#g-proj').value, bank_id: +$('#g-bank').value, kind: $('#g-kind').value,
      amount: Number($('#g-amt').value || 0), cash_margin: Number($('#g-margin').value || 0),
      expiry_date: $('#g-exp').value, issue_date: $('#g-issue').value || null,
      letter_no: $('#g-no').value.trim() || null, status: 'active'
    };
    if (!body.bank_id) return toast('أضف بنكاً أولاً من البيانات الأساسية', 'err');
    if (!(body.amount > 0)) return toast('المبلغ مطلوب', 'err');
    if (!body.expiry_date) return toast('تاريخ الانتهاء مطلوب', 'err');
    try { await api('/api/guarantees', {method: 'POST', body}); toast('تم حفظ الخطاب'); route(); }
    catch (e) { toast(e.message, 'err'); }
  };
}

async function contractsDocs(tab) {
  const type = tab === 'variation' ? 'VARIATION' : 'PRICE_DIFF';
  const label = tab === 'variation' ? 'أمر تغييري' : 'فرق أسعار';
  const d = await api(`/api/sales-invoices?date_from=${today().slice(0, 4)}-01-01&date_to=${today()}`);
  const rows = (d.invoices || []).filter(x => x.doc_type === type);
  $('#con-body').innerHTML = `
    <div class="btn-row" style="margin-bottom:10px">
      <a class="btn sm ghost" href="#/new/${type}">${ico.plus} ${label} جديد</a>
    </div>
    ${rows.length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>التاريخ</th><th>المستند</th><th class="hide-sm">المشروع</th><th>القيمة</th><th>الحالة</th></tr></thead>
      <tbody>${rows.map(x => `<tr>
        <td>${bdi(fmtDate(x.doc_date))}</td>
        <td><a href="#/documents/${x.id}">${bdi(x.doc_no)}</a></td>
        <td class="hide-sm">${esc(x.project_name || '—')}</td>
        <td class="num">${bdi(fmt(x.gross))}</td>
        <td>${chip(x.status)}</td></tr>`).join('')}</tbody></table></div>`
      : emptyState('لا توجد ' + label + ' هذا العام', 'أنشئ واحدة من الزر أعلاه — تُضاف على إيراد العميل عند الترحيل')}`;
}

/* ============================================================
   الاستيراد وتكلفة الوصول (Landed cost)
   ============================================================ */
const impState = {open: null, form: false};

async function screenImport() {
  const d = await api('/api/import-shipments');
  const t = d.totals || {};
  const rows = d.shipments || [];
  shell('purchasing', `<div class="title">الاستيراد والتكلفة <small>تكلفة الوصول لكل شحنة</small></div>
    <div class="btn-row">
      ${PURCH_TABS.map(x => `<a class="btn sm ${x[0] === 'IMPORT' ? '' : 'soft'}" href="#/purchasing/${x[0]}">${esc(x[1])}</a>`).join('')}
    </div>`,
    `<div class="kpis">
      ${kpi('قيمة الشحنات', bdi(fmt(t.goods)), 'بضاعة بسعر الشراء', ico.box)}
      ${kpi('تكاليف الاستيراد', bdi(fmt(t.costs)), 'شحن/جمارك/تخليص/نقل', ico.trend)}
      ${kpi('التكلفة النهائية', bdi(fmt(t.landed)), (t.goods ? 'نسبة التكاليف ' + fmt(t.costs / t.goods * 100, 1) + '%' : '—'), ico.cash)}
    </div>
    <div class="btn-row" style="margin-bottom:10px">
      <button class="btn sm ghost" id="imp-new">${ico.plus} شحنة استيراد</button>
    </div>
    <div id="imp-form"></div>
    ${rows.length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>الشحنة</th><th>المورد</th><th class="hide-sm">الوصول</th><th class="hide-sm">العملة</th>
        <th>قيمة البضاعة</th><th class="hide-sm">التكاليف</th><th>التكلفة النهائية</th><th class="hide-sm">%</th><th>الحالة</th><th></th></tr></thead>
      <tbody>${rows.map(x => `<tr>
        <td>${bdi(x.shipment_no)}</td>
        <td>${esc(x.supplier_name || '—')}</td>
        <td class="hide-sm">${bdi(fmtDate(x.arrival_date || x.ship_date))}</td>
        <td class="hide-sm">${esc(x.currency)} @ ${bdi(fmt(x.fx_rate, 4))}</td>
        <td class="num">${bdi(fmt(x.goods_egp))}</td>
        <td class="num hide-sm">${bdi(fmt(x.costs_egp))}</td>
        <td class="num"><b>${bdi(fmt(x.landed_egp))}</b></td>
        <td class="num hide-sm">${x.cost_ratio == null ? '—' : bdi(fmt(x.cost_ratio, 1))}</td>
        <td><span class="chip ${x.status === 'posted' ? 'posted' : x.status === 'approved' ? 'approved' : x.status === 'void' ? 'muted' : 'draft'}">${esc(IMP_STATUS[x.status] || x.status)}</span></td>
        <td><button class="btn sm soft" data-open="${x.id}">فتح</button></td>
      </tr>`).join('')}</tbody></table></div>`
      : emptyState('لا توجد شحنات استيراد', 'أضف شحنة وبنود تكلفتها لحساب تكلفة الوصول')}
    <div id="imp-detail" style="margin-top:12px"></div>`);
  $('#imp-new').onclick = () => importForm(d);
  $$('[data-open]').forEach(b => b.onclick = () => importDetail(+b.dataset.open));
}

const IMP_STATUS = {draft: 'مسودة', approved: 'معتمدة', posted: 'مرحّلة', void: 'ملغاة'};
const BASIS_LABEL = {value: 'بالقيمة', qty: 'بالكمية', weight: 'بالوزن'};

function importForm(d) {
  const host = $('#imp-form');
  const items = (S.look && S.look.items) || [];
  const lineRow = () => `<tr>
    <td><select class="il-item" style="min-width:150px"><option value="">— صنف حر —</option>
      ${items.map(i => `<option value="${i.code}">${esc(i.name)}</option>`).join('')}</select></td>
    <td><input class="il-desc" placeholder="بيان الصنف" style="min-width:150px"></td>
    <td><input class="il-uom" placeholder="متر" style="width:70px"></td>
    <td><input class="il-qty" type="number" step="0.001" min="0" inputmode="decimal" style="width:90px"></td>
    <td><input class="il-price" type="number" step="0.0001" min="0" inputmode="decimal" style="width:95px"></td>
    <td><input class="il-weight" type="number" step="0.001" min="0" inputmode="decimal" style="width:90px" placeholder="0"></td>
    <td><input class="il-sell" type="number" step="0.01" min="0" inputmode="decimal" style="width:95px" placeholder="اختياري"></td>
    <td><button type="button" class="btn sm ghost il-del">حذف</button></td></tr>`;
  const costRow = (ct) => `<tr>
    <td><select class="ic-type">${ct.map(x => `<option value="${x.code}" data-basis="${x.alloc_basis}">${esc(x.name)}</option>`).join('')}</select></td>
    <td><input class="ic-desc" placeholder="وصف (اختياري)" style="min-width:120px"></td>
    <td><input class="ic-amt" type="number" step="0.01" min="0" inputmode="decimal" style="width:100px"></td>
    <td><select class="ic-cur"><option>EGP</option><option>USD</option><option>EUR</option></select></td>
    <td><input class="ic-fx" type="number" step="0.0001" min="0" inputmode="decimal" style="width:80px" value="1"></td>
    <td><select class="ic-basis"><option value="">حسب الشحنة</option><option value="value">بالقيمة</option><option value="qty">بالكمية</option><option value="weight">بالوزن</option></select></td>
    <td><button type="button" class="btn sm ghost ic-del">حذف</button></td></tr>`;
  host.innerHTML = `<div class="card pad" style="margin-bottom:10px">
    <div class="section-title" style="margin-top:0">شحنة استيراد جديدة</div>
    <div class="field-row">
      <label class="field"><span>رقم الشحنة</span><input id="im-no" placeholder="IMP-2026-01"></label>
      <label class="field"><span>المورد الأجنبي</span><select id="im-sup">${(d.suppliers || []).map(x =>
        `<option value="${x.id}">${esc(x.name)}</option>`).join('')}</select></label>
    </div>
    <div class="field-row">
      <label class="field"><span>العملة</span><select id="im-cur"><option>USD</option><option>EUR</option><option>EGP</option></select></label>
      <label class="field"><span>سعر الصرف</span><input id="im-fx" type="number" step="0.0001" min="0" inputmode="decimal" value="1"></label>
      <label class="field"><span>المخزن</span><select id="im-wh">${(d.warehouses || []).map(w =>
        `<option value="${w.id}">${esc(w.name)}</option>`).join('')}</select></label>
    </div>
    <div class="field-row">
      <label class="field"><span>أساس التعاقد (Incoterm)</span><select id="im-term">${(d.incoterms || []).map(x =>
        `<option value="${x.term}" ${x.term === 'CIF' ? 'selected' : ''}>${esc(x.name_ar)}</option>`).join('')}</select></label>
      <label class="field"><span>مرجع عقد الشحن / الوكيل</span><input id="im-fwd" placeholder="رقم عقد الشحن أو الوكيل"></label>
    </div>
    <div class="field-row">
      <label class="field"><span>تاريخ الشحن</span><input id="im-ship" type="date" value="${today()}"></label>
      <label class="field"><span>تاريخ الوصول</span><input id="im-arr" type="date"></label>
      <label class="field"><span>أساس التوزيع</span><select id="im-basis">
        <option value="value">بالقيمة (افتراضي)</option><option value="qty">بالكمية</option><option value="weight">بالوزن</option></select></label>
    </div>
    <div class="section-title">الأصناف</div>
    <div class="table-wrap"><table class="data"><thead><tr><th>الصنف</th><th>البيان</th><th>الوحدة</th><th>الكمية</th>
      <th>سعر الوحدة بالعملة</th><th>الوزن</th><th>سعر البيع</th><th></th></tr></thead>
      <tbody id="im-lines">${lineRow()}</tbody></table></div>
    <button class="btn sm soft" id="im-addline" style="margin-top:6px">${ico.plus} صنف</button>
    <div class="section-title">بنود التكلفة</div>
    <div class="table-wrap"><table class="data"><thead><tr><th>البند</th><th>الوصف</th><th>المبلغ</th>
      <th>العملة</th><th>سعر الصرف</th><th>التوزيع</th><th></th></tr></thead>
      <tbody id="im-costs">${costRow(d.cost_types || [])}</tbody></table></div>
    <div class="btn-row" style="margin-top:6px">
      <button class="btn sm soft" id="im-addcost">${ico.plus} بند تكلفة</button>
      <button class="btn sm ghost" id="im-newtype">+ نوع بند جديد</button>
    </div>
    <div class="btn-row" style="margin-top:10px">
      <button class="btn" id="im-save">حفظ الشحنة</button>
      <button class="btn ghost" id="im-cancel">إلغاء</button>
    </div>
  </div>`;
  const bind = () => {
    $$('#im-lines .il-del').forEach(b => b.onclick = () => b.closest('tr').remove());
    $$('#im-costs .ic-del').forEach(b => b.onclick = () => b.closest('tr').remove());
  };
  bind();
  $$('#im-lines .il-item').forEach(sel => sel.onchange = () => {
    const tr = sel.closest('tr'), d2 = tr.querySelector('.il-desc');
    if (!d2.value && sel.selectedOptions[0] && sel.value) d2.value = sel.selectedOptions[0].text;
  });
  $('#im-addline').onclick = () => { $('#im-lines').insertAdjacentHTML('beforeend', lineRow()); bind();
    $$('#im-lines .il-item').forEach(sel => sel.onchange = () => {
      const tr = sel.closest('tr'), d2 = tr.querySelector('.il-desc');
      if (!d2.value && sel.selectedOptions[0] && sel.value) d2.value = sel.selectedOptions[0].text;
    }); };
  $('#im-addcost').onclick = () => { $('#im-costs').insertAdjacentHTML('beforeend', costRow(d.cost_types || [])); bind(); };
  $('#im-cancel').onclick = () => { host.innerHTML = ''; };
  $('#im-newtype').onclick = async () => {
    const name = prompt('اسم بند التكلفة الجديد (مثال: أرضيات وتخزين)');
    if (!name) return;
    try {
      await api('/api/import-cost-types', {method: 'POST', body: {
        code: name.trim(), name: name.trim(), alloc_basis: 'value'}});
      toast('تمت إضافة النوع'); screenImport();
    } catch (e) { toast(e.message, 'err'); }
  };
  $('#im-save').onclick = async () => {
    const lines = $$('#im-lines tr').map(tr => ({
      item_code: tr.querySelector('.il-item') ? (tr.querySelector('.il-item').value || null) : null,
      description: tr.querySelector('.il-desc').value.trim()
        || (tr.querySelector('.il-item') && tr.querySelector('.il-item').selectedOptions[0]
            ? tr.querySelector('.il-item').selectedOptions[0].text : ''),
      uom: tr.querySelector('.il-uom').value.trim() || null,
      qty: Number(tr.querySelector('.il-qty').value || 0),
      unit_price_fx: Number(tr.querySelector('.il-price').value || 0),
      weight: Number(tr.querySelector('.il-weight').value || 0),
      sell_price: tr.querySelector('.il-sell').value ? Number(tr.querySelector('.il-sell').value) : null
    })).filter(l => l.description && l.qty > 0);
    const costs = $$('#im-costs tr').map(tr => ({
      cost_type: tr.querySelector('.ic-type').value,
      description: tr.querySelector('.ic-desc').value.trim() || null,
      amount: Number(tr.querySelector('.ic-amt').value || 0),
      currency: tr.querySelector('.ic-cur').value,
      fx_rate: Number(tr.querySelector('.ic-fx').value || 1),
      alloc_basis: tr.querySelector('.ic-basis').value || null
    })).filter(c => c.amount > 0);
    if (!lines.length) return toast('أضف صنفاً واحداً على الأقل', 'err');
    try {
      const r = await api('/api/import-shipments', {method: 'POST', body: {
        shipment_no: $('#im-no').value.trim() || ('IMP-' + Date.now().toString().slice(-6)),
        supplier_id: +$('#im-sup').value, currency: $('#im-cur').value,
        fx_rate: Number($('#im-fx').value || 1), ship_date: $('#im-ship').value || null,
        arrival_date: $('#im-arr').value || null, warehouse_id: $('#im-wh').value ? +$('#im-wh').value : null,
        alloc_basis: $('#im-basis').value, incoterm: $('#im-term').value,
        forwarder_ref: $('#im-fwd').value.trim() || null, lines, costs}});
      host.innerHTML = ''; toast('تم حفظ الشحنة'); screenImport();
      importDetail(r.id);
    } catch (e) { toast(e.message, 'err'); }
  };
}

async function importDetail(id) {
  const host = $('#imp-detail');
  host.innerHTML = `<div class="card pad"><div class="skeleton"></div></div>`;
  const d = await api('/api/import-shipments/' + id);
  const x = d.shipment, alloc = d.alloc || [], t = d.totals || {};
  host.innerHTML = `<div class="card pad">
    <div class="section-title" style="margin-top:0">شحنة ${bdi(x.shipment_no)} — ${esc(x.supplier_name || '')}
      <span class="chip ${x.status === 'posted' ? 'posted' : x.status === 'approved' ? 'approved' : x.status === 'void' ? 'muted' : 'draft'}">${esc(IMP_STATUS[x.status] || x.status)}</span></div>
    <div class="btn-row" style="margin-bottom:8px">
      <span class="tag">${esc(x.currency)} @ ${bdi(fmt(x.fx_rate, 4))}</span>
      <span class="tag">قيمة البضاعة: <b>${bdi(fmt(t.goods))}</b></span>
      <span class="tag">التكاليف: <b>${bdi(fmt(t.costs))}</b>${t.ratio == null ? '' : ' (' + fmt(t.ratio, 1) + '%)'}</span>
      <span class="tag">التكلفة النهائية: <b>${bdi(fmt(t.landed))}</b></span>
    </div>
    <div class="table-wrap"><table class="data docs-table">
      <thead><tr><th>الصنف</th><th>الكمية</th><th>قيمة الشراء</th><th>تكلفة موزعة</th>
        <th>إجمالي التكلفة</th><th>تكلفة الوحدة</th><th class="hide-sm">سعر الشراء/وحدة</th><th class="hide-sm">سعر البيع</th></tr></thead>
      <tbody>${alloc.map(a => `<tr>
        <td>${esc(a.description)}</td>
        <td class="num">${bdi(fmt(a.qty, 3))} ${esc(a.uom || '')}</td>
        <td class="num">${bdi(fmt(a.goods_egp))}</td>
        <td class="num">${bdi(fmt(a.cost_egp))}</td>
        <td class="num"><b>${bdi(fmt(a.landed_egp))}</b></td>
        <td class="num"><b>${bdi(fmt(a.unit_landed))}</b></td>
        <td class="num hide-sm">${bdi(fmt(a.unit_purchase))}</td>
        <td class="num hide-sm">${a.sell_price == null ? '—' : bdi(fmt(a.sell_price))}</td>
      </tr>`).join('')}</tbody>
      <tfoot><tr><td>الإجمالي</td><td></td><td class="num">${bdi(fmt(t.goods))}</td>
        <td class="num">${bdi(fmt(t.costs))}</td><td class="num">${bdi(fmt(t.landed))}</td>
        <td colspan="3">${t.top_item ? 'أعلى صنف تأثر: ' + esc(t.top_item) + ' (' + fmt(t.top_cost) + ')' : ''}</td></tr></tfoot>
    </table></div>
    <div class="section-title">أساس التعاقد: ${esc((d.incoterm || {}).name_ar || x.incoterm)}
      ${x.forwarder_ref ? `<span class="tag">مرجع الشحن: ${esc(x.forwarder_ref)}</span>` : ''}</div>
    <div class="field-row">
      <div class="card pad" style="flex:1">
        <div class="tag">داخل سعر المورد (لا تُوزّع)</div>
        ${(d.costs_included || []).length ? (d.costs_included || []).map(c => `<div style="font-size:13px;padding:3px 0">
          ${esc(c.type_name || c.cost_type)} — ${bdi(fmt(c.amount))} ${esc(c.currency)}</div>`).join('')
          : `<div class="tag" style="margin-top:6px">لا شيء — كل التكاليف علينا</div>`}
      </div>
      <div class="card pad" style="flex:1">
        <div class="tag">تكاليف علينا (تُوزّع على الأصناف)</div>
        ${(d.costs_ours || []).length ? (d.costs_ours || []).map(c => `<div style="font-size:13px;padding:3px 0">
          ${esc(c.type_name || c.cost_type)} — ${bdi(fmt(c.amount_egp))} ج.م
          <span class="tag">${esc(BASIS_LABEL[c.alloc_basis] || 'حسب الشحنة')}</span></div>`).join('')
          : `<div class="tag" style="margin-top:6px">لا توجد تكاليف إضافية</div>`}
      </div>
    </div>
    <div class="btn-row" style="margin-top:10px">
      <button class="btn sm soft" id="imp-print">طباعة ملف الشحنة</button>
      ${x.status === 'draft' ? `<button class="btn sm" id="imp-approve">اعتماد</button>` : ''}
      ${x.status === 'approved' ? `<button class="btn sm" id="imp-post">ترحيل ورفع المخزون</button>` : ''}
      ${x.status === 'posted' ? `<button class="btn sm ghost" id="imp-void">إلغاء وعكس القيد</button>` : ''}
    </div>
  </div>
  <div id="att-shipment"></div>`;
  attachmentsPanel('shipment', id, '#att-shipment');
  $('#imp-print').onclick = () => printImport(d);
  if ($('#imp-approve')) $('#imp-approve').onclick = async () => {
    try { await api(`/api/import-shipments/${id}/approve`, {method: 'POST'}); toast('تم الاعتماد'); screenImport(); importDetail(id); }
    catch (e) { toast(e.message, 'err'); }
  };
  if ($('#imp-post')) $('#imp-post').onclick = async () => {
    try { const r = await api(`/api/import-shipments/${id}/post`, {method: 'POST'});
      toast('تم الترحيل — قيد #' + r.entry_id); screenImport(); importDetail(id); }
    catch (e) { toast(e.message, 'err'); }
  };
  if ($('#imp-void')) $('#imp-void').onclick = async () => {
    if (!confirm('إلغاء الشحنة يعكس القيد ويخرج الكميات من المخزن. متأكد؟')) return;
    try { const r = await api(`/api/import-shipments/${id}/void`, {method: 'POST'});
      toast('تم الإلغاء — قيد عكسي #' + r.entry_id); screenImport(); importDetail(id); }
    catch (e) { toast(e.message, 'err'); }
  };
  host.scrollIntoView({behavior: 'smooth', block: 'start'});
}

function printImport(d) {
  const x = d.shipment, alloc = d.alloc || [], t = d.totals || {};
  const host = document.createElement('div');
  host.className = 'print-sheet';
  host.innerHTML = `
    <div class="ps-head">
      <div>
        <div class="ps-title">ملف شحنة استيراد — ${bdi(x.shipment_no)}</div>
        <div class="ps-sub">${esc(x.supplier_name || '')}</div>
        <div class="ps-sub">${esc(x.warehouse_name || '')}</div>
      </div>
      <div class="ps-meta">
        <div>الشحن: ${bdi(fmtDate(x.ship_date))}</div>
        <div>الوصول: ${bdi(fmtDate(x.arrival_date))}</div>
        <div>${esc(x.currency)} @ ${bdi(fmt(x.fx_rate, 4))} — ${esc(IMP_STATUS[x.status] || x.status)}</div>
        <div>${esc((d.incoterm || {}).name_ar || x.incoterm || '')}${x.forwarder_ref ? ' — مرجع ' + esc(x.forwarder_ref) : ''}</div>
      </div>
    </div>
    <table class="ps-table">
      <thead><tr><th>م</th><th>الصنف</th><th>الوحدة</th><th>الكمية</th><th>قيمة الشراء</th>
        <th>تكلفة موزعة</th><th>إجمالي التكلفة</th><th>تكلفة الوحدة</th><th>سعر البيع</th></tr></thead>
      <tbody>${alloc.map((a, i) => `<tr><td>${i + 1}</td><td class="txt">${esc(a.description)}</td>
        <td>${esc(a.uom || '')}</td><td>${bdi(fmt(a.qty, 3))}</td><td>${bdi(fmt(a.goods_egp))}</td>
        <td>${bdi(fmt(a.cost_egp))}</td><td>${bdi(fmt(a.landed_egp))}</td>
        <td>${bdi(fmt(a.unit_landed))}</td><td>${a.sell_price == null ? '—' : bdi(fmt(a.sell_price))}</td></tr>`).join('')}
      </tbody>
      <tfoot><tr class="ps-total"><td colspan="4">الإجمالي</td><td>${bdi(fmt(t.goods))}</td>
        <td>${bdi(fmt(t.costs))}</td><td>${bdi(fmt(t.landed))}</td><td colspan="2"></td></tr></tfoot>
    </table>
    <table class="ps-table" style="margin-top:8px">
      <thead><tr><th>بند التكلفة</th><th>المبلغ</th><th>بالجنيه</th><th>أساس التوزيع</th><th>التحميل</th></tr></thead>
      <tbody>${(d.costs || []).map(c => `<tr><td class="txt">${esc(c.type_name || c.cost_type)}</td>
        <td>${bdi(fmt(c.amount))} ${esc(c.currency)}</td><td>${bdi(fmt(c.amount_egp))}</td>
        <td>${esc(BASIS_LABEL[c.alloc_basis] || 'حسب الشحنة')}</td>
        <td>${c.ours === false ? 'داخل سعر المورد' : 'علينا'}</td></tr>`).join('')}</tbody>
    </table>
    <div class="ps-net">التكلفة النهائية للشحنة: <b>${bdi(fmt(t.landed))}</b> ج.م
      ${t.ratio == null ? '' : ' — نسبة التكاليف ' + fmt(t.ratio, 1) + '%'}</div>
    <div class="ps-actions">
      <button class="btn" onclick="window.print()">طباعة / حفظ PDF</button>
      <button class="btn ghost" onclick="this.closest('.print-sheet').remove()">إغلاق</button>
    </div>`;
  document.body.appendChild(host);
}

/* ============================================================
   المساعد الذكي — قراءة فقط
   ============================================================ */
const asState = {checks: null, tool: null, thread: null, msgs: []};

async function screenAssistant() {
  const st = await api('/api/assistant/status');
  shell('assistant', `<div class="title">المساعد <small>أسئلة على بياناتك — قراءة فقط</small></div>`,
    `<div class="alert ${st.enabled ? 'info' : ''}" style="margin-bottom:10px">
      ${st.enabled
        ? `المساعد مفعّل (${esc(st.provider)}) — يقرأ بياناتك ويجيب بالعربي.`
        : `المساعد لسه غير مفعّل: مفتاح الـAPI لم يُضبط على السيرفر. الشاشة و«فحص النظام» والأدوات شغالين من غير مفتاح، والنداء للموديل هيتفعّل أول ما المفتاح يوصل.`}
      <br><span class="tag">${esc(st.note || '')}</span>
    </div>
    <div class="card pad" style="margin-bottom:10px">
      <div class="section-title" style="margin-top:0">فحص النظام</div>
      <div class="btn-row"><button class="btn" id="as-checks">تشغيل الفحص</button></div>
      <div id="as-findings" style="margin-top:10px"></div>
    </div>
    <div class="card pad" style="margin-bottom:10px">
      <div class="section-title" style="margin-top:0">أسئلة جاهزة (أدوات قراءة)</div>
      <div class="btn-row">${(st.tools || []).map(t =>
        `<button class="btn sm soft" data-tool="${t.name}">${esc(t.title)}</button>`).join('')}</div>
      <div id="as-tool" style="margin-top:10px"></div>
    </div>
    <div class="card pad">
      <div class="section-title" style="margin-top:0">محادثة</div>
      <div id="as-msgs" style="display:grid;gap:8px;margin-bottom:10px">
        ${asState.msgs.map(m => `<div style="padding:8px 10px;border-radius:10px;background:${m.role === 'user' ? 'var(--info-bg)' : 'var(--bg)'}">
          <b>${m.role === 'user' ? 'أنت' : 'المساعد'}:</b> ${esc(m.body)}</div>`).join('')
          || `<div class="tag">لا توجد رسائل بعد.</div>`}
      </div>
      <label class="field"><span>سؤالك</span>
        <input id="as-q" placeholder="${st.enabled ? 'مثال: إيه أرصدة العملاء المتأخرة؟' : 'غير مفعّل حتى يصل مفتاح الـAPI'}" ${st.enabled ? '' : 'disabled'}></label>
      <div class="btn-row" style="margin-top:8px">
        <button class="btn" id="as-send" ${st.enabled ? '' : 'disabled'}>إرسال</button>
      </div>
    </div>`);

  $('#as-checks').onclick = async () => {
    $('#as-findings').innerHTML = `<div class="skeleton"></div>`;
    try {
      const d = await api('/api/assistant/checks');
      const rows = d.checks || [];
      $('#as-findings').innerHTML = `
        <div class="btn-row" style="margin-bottom:8px">
          <span class="tag">فحوصات: ${rows.length}</span>
          <span class="tag">فيها ملاحظات: <b>${d.findings}</b></span>
          <span class="tag">خطيرة: <b>${d.high}</b></span>
        </div>
        ${rows.map(c => `<div class="card pad" style="margin-bottom:8px;border-inline-start:4px solid ${
            c.count === 0 ? 'var(--ok)' : c.severity === 'high' ? 'var(--danger)' : c.severity === 'medium' ? 'var(--warn)' : 'var(--line)'}">
          <div style="display:flex;justify-content:space-between;gap:8px;align-items:center">
            <b>${esc(c.title)}</b>
            <span class="tag">${c.count === 0 ? 'سليم' : c.count + ' حالة'}${c.amount != null ? ' — ' + fmt(c.amount) : ''}</span>
          </div>
          ${c.count ? `<div class="tag" style="margin-top:4px">${esc(c.hint || '')}</div>
            <div class="table-wrap" style="margin-top:6px"><table class="data"><tbody>
              ${c.items.map(it => `<tr>${Object.entries(it).map(([k, v]) =>
                `<td>${v == null ? '—' : esc(typeof v === 'number' ? fmt(v) : v)}</td>`).join('')}</tr>`).join('')}
            </tbody></table></div>` : ''}
        </div>`).join('')}`;
    } catch (e) { $('#as-findings').innerHTML = `<div class="alert err">${esc(e.message)}</div>`; }
  };

  $$('[data-tool]').forEach(b => b.onclick = async () => {
    const host = $('#as-tool');
    host.innerHTML = `<div class="skeleton"></div>`;
    try {
      const d = await api('/api/assistant/tool/' + b.dataset.tool);
      const rows = d.rows || [];
      host.innerHTML = rows.length ? `<div class="table-wrap"><table class="data docs-table">
        <thead><tr>${Object.keys(rows[0]).map(k => `<th>${esc(k)}</th>`).join('')}</tr></thead>
        <tbody>${rows.map(r => `<tr>${Object.values(r).map(v =>
          `<td class="num">${v == null ? '—' : esc(typeof v === 'number' ? fmt(v) : v)}</td>`).join('')}</tr>`).join('')}
        </tbody></table></div>` : `<div class="tag">لا توجد بيانات.</div>`;
    } catch (e) { host.innerHTML = `<div class="alert err">${esc(e.message)}</div>`; }
  });

  if ($('#as-send')) $('#as-send').onclick = async () => {
    const q = $('#as-q').value.trim();
    if (!q) return;
    asState.msgs.push({role: 'user', body: q});
    try {
      await api('/api/assistant/ask', {method: 'POST', body: {question: q, thread_id: asState.thread}});
    } catch (e) {
      asState.msgs.push({role: 'assistant', body: e.message});
    }
    route();
  };
}

/* ============================================================
   التصنيع — قوائم المكونات وأوامر التشغيل
   ============================================================ */
const MFG_TABS = [['orders', 'أوامر التشغيل'], ['boms', 'قوائم المكونات']];
const mfState = {items: null, projects: null, whs: null, form: null, bomEdit: null, bomNew: false};

async function mfgLookups() {
  if (!mfState.items) mfState.items = await api('/items');
  if (!mfState.projects) mfState.projects = await api('/projects');
  if (!mfState.whs) mfState.whs = await api('/warehouses');
}

async function screenManufacturing(kind) {
  const tab = MFG_TABS.some(t => t[0] === kind) ? kind : 'orders';
  shell('manufacturing', `
    <div class="title">التصنيع <small>من أمر التشغيل إلى الإنتاج التام</small></div>
    <div class="btn-row">${MFG_TABS.map(t =>
      `<a class="btn sm ${t[0] === tab ? '' : 'soft'}" href="#/manufacturing/${t[0]}">${esc(t[1])}</a>`).join('')}
      <button class="btn sm ghost" id="mf-new">${ico.plus} ${tab === 'boms' ? 'قائمة مكونات' : 'أمر تشغيل'}</button>
    </div>`,
    `<div id="mf-new-form"></div><div id="mf-body"><div class="card pad"><div class="skeleton"></div></div></div>`);
  try { await mfgLookups(); } catch (e) { $('#mf-body').innerHTML = `<div class="alert err">${esc(e.message)}</div>`; return; }
  if (tab === 'boms') return mfgBoms();
  return mfgOrders();
}

/* ---------- أوامر التشغيل ---------- */
async function mfgOrders() {
  const d = await api('/api/manufacturing/work-orders');
  const rows = d.work_orders || [];
  const open = rows.filter(w => !w.is_closed);
  const wip = open.reduce((a, w) => a + Number(w.wip_cost || 0), 0);
  const drawn = rows.reduce((a, w) => a + Number(w.produced_qty || 0), 0);
  $('#mf-body').innerHTML = `
    <div class="kpis">
      ${kpi('أوامر مفتوحة', bdi(open.length), 'قيد التشغيل الآن', ico.clock)}
      ${kpi('تكلفة تحت التشغيل', bdi(fmt(wip)), 'خامات وأجور لم تُستلم بعد', ico.cash)}
      ${kpi('إنتاج تام مستلم', bdi(fmt(drawn)), 'وحدات دخلت المخزن', ico.box, 'ok')}
      ${kpi('أوامر مغلقة', bdi(rows.length - open.length), 'اكتملت واستُلمت', ico.check)}
    </div>
    ${rows.length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>الأمر</th><th>المنتج</th><th class="hide-sm">المشروع</th><th>مخطط</th>
        <th class="hide-sm">مصروف</th><th>مستلم</th><th>تحت التشغيل</th><th>الحالة</th></tr></thead>
      <tbody>${rows.map(w => `<tr data-wo="${w.id}" style="cursor:pointer">
        <td>${bdi(w.wo_no)}${+w.drafts ? '<span class="chip-inline">مسودات</span>' : ''}</td>
        <td>${esc(w.product || w.product_code)}</td>
        <td class="hide-sm">${esc(w.project || '—')}</td>
        <td class="num">${bdi(fmt(w.planned_qty, 0))}</td>
        <td class="num hide-sm">${bdi(fmt(w.issued_units, 0))}</td>
        <td class="num">${bdi(fmt(w.produced_qty, 0))}</td>
        <td class="num">${bdi(fmt(w.wip_cost))}</td>
        <td>${w.is_closed ? '<span class="chip posted">مغلق</span>' : '<span class="chip approved">مفتوح</span>'}</td>
      </tr>`).join('')}</tbody></table></div>` : emptyState('لا توجد أوامر تشغيل', 'ابدأ من «أمر تشغيل» في الأعلى بعد تعريف قائمة مكونات')}
    <div id="mf-action"></div>`;

  $('#mf-new').onclick = () => mfgWoForm();
  $$('#mf-body [data-wo]').forEach(tr => tr.onclick = () => {
    const w = rows.find(x => String(x.id) === tr.dataset.wo);
    mfgActionPanel(w);
  });
}

function mfgWoForm() {
  const opts = mfState.items.filter(i => i.stock_account === '12305');
  $('#mf-new-form').innerHTML = `<div class="card pad" style="margin-bottom:10px">
    <div class="section-title" style="margin-top:0">أمر تشغيل جديد</div>
    ${opts.length ? `<div class="field-row">
      <label class="field"><span>المنتج</span><select id="wo-prod">
        ${opts.map(i => `<option value="${esc(i.code)}">${esc(i.name)}</option>`).join('')}</select></label>
      <label class="field"><span>الكمية المخططة</span><input id="wo-qty" type="number" min="0.001" step="any" value="1"></label>
      <label class="field"><span>المشروع (اختياري)</span><select id="wo-prj"><option value="">—</option>
        ${mfState.projects.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join('')}</select></label>
    </div>
    <div class="btn-row"><button class="btn" id="wo-save">${ico.check} إنشاء</button>
      <button class="btn soft" id="wo-cancel">إلغاء</button></div>`
    : `<div class="alert err">لا يوجد منتج معرّف كإنتاج تام. اذهب إلى «قوائم المكونات» وعرّف مكونات المنتج أولًا.</div>`}
  </div>`;
  if ($('#wo-cancel')) $('#wo-cancel').onclick = () => { $('#mf-new-form').innerHTML = ''; };
  if ($('#wo-save')) $('#wo-save').onclick = async () => {
    try {
      const r = await api('/api/manufacturing/work-orders', {method: 'POST', body: {
        product_code: $('#wo-prod').value, planned_qty: +$('#wo-qty').value,
        project_id: $('#wo-prj').value ? +$('#wo-prj').value : null}});
      toast('تم إنشاء أمر التشغيل ' + r.wo_no);
      route();
    } catch (e) { toast(e.message, 'err'); }
  };
}

function mfgActionPanel(w) {
  const host = $('#mf-action');
  if (!host) return;
  if (!w || w.is_closed) {
    host.innerHTML = w ? `<div class="card pad"><div class="tag">أمر التشغيل ${esc(w.wo_no)} مغلق — تم استلام إنتاجه بالكامل.</div></div>` : '';
    return;
  }
  const remain = Math.max(0, Number(w.planned_qty) - Number(w.produced_qty || 0));
  host.innerHTML = `<div class="card pad" style="margin-top:10px">
    <div class="section-title" style="margin-top:0">${esc(w.wo_no)} — ${esc(w.product || w.product_code)}
      <small>الاعتماد والترحيل يحتاجان مستخدمًا آخر بدور مدير مالي (لا يعتمد المنشئ مستنده)</small></div>
    <div class="btn-row" style="margin-bottom:8px">
      <button class="btn sm" data-act="issue">صرف خامات</button>
      <button class="btn sm" data-act="convert">تحميل أجور</button>
      <button class="btn sm" data-act="receive">استلام إنتاج</button>
      <button class="btn sm soft" data-act="close">إغلاق الأمر</button>
    </div>
    <div id="mf-act-form"></div></div>`;

  $$('#mf-action [data-act]').forEach(b => b.onclick = async () => {
    const act = b.dataset.act;
    if (act === 'close') {
      if (!confirm('إغلاق أمر التشغيل ' + w.wo_no + '؟')) return;
      try { await api(`/api/manufacturing/work-orders/${w.id}/close`, {method: 'POST'}); toast('تم إغلاق الأمر'); route(); }
      catch (e) { toast(e.message, 'err'); }
      return;
    }
    const whOpts = mfState.whs.map(x => `<option value="${x.id}">${esc(x.name)}</option>`).join('');
    const f = $('#mf-act-form');
    if (act === 'issue') {
      f.innerHTML = `<div class="field-row">
        <label class="field"><span>الكمية (المتبقي ${fmt(Math.max(0, Number(w.planned_qty) - Number(w.issued_units || 0)), 0)})</span>
          <input id="af-qty" type="number" step="any" min="0.001" value="${Math.max(0, Number(w.planned_qty) - Number(w.issued_units || 0))}"></label>
        <label class="field"><span>المخزن</span><select id="af-wh">${whOpts}</select></label></div>
        <button class="btn sm" id="af-go">${ico.check} إنشاء إذن صرف (مسودة)</button>`;
      f.querySelector('#af-go').onclick = async () => {
        try {
          const r = await api(`/api/manufacturing/work-orders/${w.id}/issue`, {method: 'POST',
            body: {qty: +f.querySelector('#af-qty').value, warehouse_id: +f.querySelector('#af-wh').value}});
          toast('إذن صرف مسودة #' + r.document_id + ' — اعتمده ورحّله من شاشة المستند');
          mfgOrders();
        } catch (e) { toast(e.message, 'err'); }
      };
    } else if (act === 'convert') {
      f.innerHTML = `<div class="field-row">
        <label class="field"><span>الساعات</span><input id="af-h" type="number" step="any" min="0.01" value="1"></label>
        <label class="field"><span>معدل الساعة</span><input id="af-r" type="number" step="any" min="0.01" value="100"></label>
        <label class="field"><span>الإجمالي</span><input id="af-t" readonly value="100"></label></div>
        <button class="btn sm" id="af-go">${ico.check} تحميل التكلفة (مسودة)</button>`;
      const upd = () => { f.querySelector('#af-t').value = (f.querySelector('#af-h').value * f.querySelector('#af-r').value).toFixed(2); };
      f.querySelector('#af-h').oninput = upd; f.querySelector('#af-r').oninput = upd;
      f.querySelector('#af-go').onclick = async () => {
        try {
          const r = await api(`/api/manufacturing/work-orders/${w.id}/convert`, {method: 'POST',
            body: {hours: +f.querySelector('#af-h').value, rate: +f.querySelector('#af-r').value}});
          toast('قيد تحميل أجور مسودة #' + r.document_id + ' بقيمة ' + fmt(r.value));
          mfgOrders();
        } catch (e) { toast(e.message, 'err'); }
      };
    } else {
      f.innerHTML = `<div class="field-row">
        <label class="field"><span>كمية سليمة</span><input id="af-good" type="number" step="any" min="0.001" value="${remain || 1}"></label>
        <label class="field"><span>تالف غير طبيعي</span><input id="af-bad" type="number" step="any" min="0" value="0"></label>
        <label class="field"><span>المخزن</span><select id="af-wh">${whOpts}</select></label></div>
        <button class="btn sm" id="af-go">${ico.check} إنشاء استلام إنتاج (مسودة)</button>`;
      f.querySelector('#af-go').onclick = async () => {
        try {
          const r = await api(`/api/manufacturing/work-orders/${w.id}/receive`, {method: 'POST',
            body: {good_qty: +f.querySelector('#af-good').value, abnormal_qty: +f.querySelector('#af-bad').value,
                   warehouse_id: +f.querySelector('#af-wh').value}});
          toast('استلام إنتاج مسودة #' + r.document_id);
          mfgOrders();
        } catch (e) { toast(e.message, 'err'); }
      };
    }
  });
}

/* ---------- قوائم المكونات ---------- */
async function mfgBoms() {
  const d = await api('/api/manufacturing/boms');
  const rows = d.boms || [];
  $('#mf-body').innerHTML = `
    <div class="kpis">
      ${kpi('منتجات لها قائمة مكونات', bdi(rows.length), 'جاهزة لأوامر التشغيل', ico.box)}
      ${kpi('إجمالي المكونات', bdi(rows.reduce((a, r) => a + Number(r.components || 0), 0)), 'سطور عبر كل القوائم', ico.docs)}
      ${kpi('متوسط تكلفة الوحدة', bdi(fmt(rows.length ? rows.reduce((a, r) => a + Number(r.unit_cost || 0), 0) / rows.length : 0)), 'بمتوسط تكلفة المخزن', ico.cash)}
    </div>
    ${rows.length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>المنتج</th><th class="hide-sm">الكود</th><th>مكونات</th><th>تكلفة الوحدة</th><th>النوع</th></tr></thead>
      <tbody>${rows.map(r => `<tr data-bom="${esc(r.code)}" style="cursor:pointer">
        <td>${esc(r.name)}</td><td class="hide-sm">${bdi(r.code)}</td>
        <td class="num">${bdi(fmt(r.components, 0))}</td><td class="num">${bdi(fmt(r.unit_cost))}</td>
        <td>${r.stock_account === '12305' ? '<span class="chip posted">منتج مصنّع</span>' : '<span class="chip">غير معرّف</span>'}</td>
      </tr>`).join('')}</tbody></table></div>`
      : emptyState('لا توجد قوائم مكونات', 'عرّف مكونات أول منتج لتتمكن من إنشاء أمر تشغيل')}
    <div id="mf-bom-edit"></div>`;
  $('#mf-new').onclick = () => mfgBomEditor(null, true);
  $$('#mf-body [data-bom]').forEach(tr => tr.onclick = () => mfgBomEditor(tr.dataset.bom, false));
}

async function mfgBomEditor(code, isNew) {
  const host = $('#mf-bom-edit');
  let prod = null, lines = [];
  if (!isNew) {
    const d = await api('/api/manufacturing/boms/' + encodeURIComponent(code));
    prod = d.product; lines = d.lines || [];
  }
  const itemOpts = sel => mfState.items.map(i =>
    `<option value="${esc(i.code)}" ${sel === i.code ? 'selected' : ''}>${esc(i.name)} (${esc(i.code)})</option>`).join('');
  host.innerHTML = `<div class="card pad" style="margin-top:10px">
    <div class="section-title" style="margin-top:0">${isNew ? 'قائمة مكونات جديدة' : 'مكونات: ' + esc(prod.name)}</div>
    ${isNew ? `<label class="field"><span>المنتج</span><select id="bom-prod">${itemOpts('')}</select></label>` : ''}
    <div id="bom-lines">${lines.map((l, ix) => `
      <div class="field-row" data-line="${ix}" style="align-items:end">
        <label class="field"><span>المكوّن</span><select data-c>${itemOpts(l.component_code)}</select></label>
        <label class="field" style="max-width:130px"><span>لكل وحدة</span><input data-q type="number" step="any" min="0.0001" value="${l.qty_per_unit}"></label>
        <button class="btn sm soft" data-del="${ix}">حذف</button>
      </div>`).join('')}</div>
    <div class="btn-row" style="margin-top:8px">
      <button class="btn sm ghost" id="bom-add">${ico.plus} مكوّن</button>
      <label class="field" style="max-width:220px"><span>النوع</span>
        <select id="bom-made"><option value="1" ${prod && prod.stock_account === '12305' ? 'selected' : ''}>منتج مصنّع (إنتاج تام)</option>
        <option value="0" ${prod && prod.stock_account !== '12305' ? 'selected' : ''}>صنف عادي</option></select></label>
    </div>
    <div class="btn-row" style="margin-top:8px">
      <button class="btn" id="bom-save">${ico.check} حفظ</button>
      ${isNew ? '' : `<button class="btn soft" id="bom-del">حذف القائمة</button>`}
      <button class="btn soft" id="bom-cancel">إلغاء</button>
    </div></div>`;

  const addRow = (c = '', q = 1) => {
    const wrap = host.querySelector('#bom-lines');
    const div = document.createElement('div');
    div.className = 'field-row';
    div.style.alignItems = 'end';
    div.innerHTML = `<label class="field"><span>المكوّن</span><select data-c>${itemOpts(c)}</select></label>
      <label class="field" style="max-width:130px"><span>لكل وحدة</span><input data-q type="number" step="any" min="0.0001" value="${q}"></label>
      <button class="btn sm soft" data-delx>حذف</button>`;
    div.querySelector('[data-delx]').onclick = () => div.remove();
    wrap.appendChild(div);
  };
  host.querySelector('#bom-add').onclick = () => addRow();
  host.querySelectorAll('[data-del]').forEach(b => b.onclick = () => b.closest('[data-line]').remove());
  host.querySelector('#bom-cancel').onclick = () => { host.innerHTML = ''; };
  if (host.querySelector('#bom-del')) host.querySelector('#bom-del').onclick = async () => {
    if (!confirm('حذف قائمة مكونات ' + prod.name + '؟')) return;
    try { await api('/api/manufacturing/boms/' + encodeURIComponent(code), {method: 'DELETE'}); toast('تم الحذف'); mfgBoms(); }
    catch (e) { toast(e.message, 'err'); }
  };
  host.querySelector('#bom-save').onclick = async () => {
    const product = isNew ? host.querySelector('#bom-prod').value : code;
    const lines = Array.from(host.querySelectorAll('#bom-lines .field-row')).map(r => ({
      component_code: r.querySelector('[data-c]').value, qty_per_unit: +r.querySelector('[data-q]').value}));
    if (!lines.length) return toast('أضف مكوّنًا واحدًا على الأقل', 'err');
    try {
      await api('/api/manufacturing/boms/' + encodeURIComponent(product), {method: 'PUT',
        body: {lines, make_manufactured: host.querySelector('#bom-made').value === '1'}});
      toast('تم حفظ القائمة');
      mfState.items = null;
      mfgBoms();
    } catch (e) { toast(e.message, 'err'); }
  };
}

/* ============================================================
   المرفقات — مكوّن واحد يخدم المستند والعقد والضمان والشحنة والتشوينات
   ============================================================ */
const ATT_LABEL = {document: 'مرفقات المستند', contract: 'مرفقات العقد', guarantee: 'مرفقات خطاب الضمان',
  shipment: 'مرفقات الشحنة', tashwin: 'مرفقات محضر التشوينات'};

async function apiUpload(path, formData) {
  let r;
  try {
    r = await fetch(path, {method: 'POST', headers: S.token ? {Authorization: 'Bearer ' + S.token} : {}, body: formData});
  } catch { throw new Error('لا يوجد اتصال بالسيرفر — تحقق من الشبكة'); }
  const data = await r.json().catch(() => ({}));
  if (r.status === 401) { logout(); throw new Error('انتهت الجلسة — سجّل الدخول من جديد'); }
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'تعذر رفع الملف');
  return data;
}

async function apiBlob(path) {
  const r = await fetch(path, {headers: S.token ? {Authorization: 'Bearer ' + S.token} : {}});
  if (r.status === 401) { logout(); throw new Error('انتهت الجلسة'); }
  if (!r.ok) throw new Error('تعذر فتح الملف');
  return r.blob();
}

const fileSize = n => !n ? '—' : n >= 1048576 ? (n / 1048576).toFixed(1) + ' م.ب' : Math.max(1, Math.round(n / 1024)) + ' ك.ب';
const canPreview = m => /^(image\/|application\/pdf)/.test(m || '');

async function attachmentsPanel(entityType, entityId, hostSel) {
  const host = typeof hostSel === 'string' ? $(hostSel) : hostSel;
  if (!host) return;
  host.innerHTML = `<div class="card pad" style="margin-top:10px"><div class="skeleton"></div></div>`;
  let data;
  try { data = await api(`/api/attachments?entity_type=${encodeURIComponent(entityType)}&entity_id=${entityId}`); }
  catch (e) { host.innerHTML = `<div class="alert err">${esc(e.message)}</div>`; return; }
  const rows = data.attachments || [];
  host.innerHTML = `
    <div class="card pad" style="margin-top:10px">
      <div class="section-title" style="margin-top:0">${esc(ATT_LABEL[entityType] || 'المرفقات')}
        <small>${rows.length} ملف — محفوظة في قاعدة البيانات وتبقى بعد أي نشر</small></div>
      <div class="btn-row" style="margin-bottom:8px">
        <label class="btn sm" style="cursor:pointer">${ico.plus} إضافة ملف
          <input type="file" id="att-input" multiple style="display:none"></label>
        <span class="tag">حتى 15 م.ب للملف</span>
      </div>
      ${rows.length ? `<div class="table-wrap"><table class="data docs-table">
        <thead><tr><th>الملف</th><th class="hide-sm">الحجم</th><th class="hide-sm">رفعه</th><th>التاريخ</th><th></th></tr></thead>
        <tbody>${rows.map(f => `<tr>
          <td><span class="att-ico">${ico.doc}</span> ${esc(f.filename)}</td>
          <td class="hide-sm">${fileSize(f.size_bytes)}</td>
          <td class="hide-sm">${esc(f.uploaded_by || '—')}</td>
          <td>${bdi(dt(f.uploaded_at))}</td>
          <td class="num" style="white-space:nowrap">
            <button class="btn sm soft" data-dl="${f.id}">تنزيل</button>
            ${canPreview(f.mime_type) ? `<button class="btn sm soft" data-pv="${f.id}">معاينة</button>` : ''}
            <button class="btn sm soft" data-del="${f.id}">حذف</button>
          </td></tr>`).join('')}</tbody></table></div>`
        : `<div class="tag">لا توجد مرفقات بعد — اضغط «إضافة ملف».</div>`}
    </div>`;

  host.querySelector('#att-input').onchange = async e => {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;
    let done = 0, failed = [];
    for (const f of files) {
      const fd = new FormData();
      fd.append('entity_type', entityType);
      fd.append('entity_id', entityId);
      fd.append('file', f);
      try { await apiUpload('/api/attachments', fd); done++; }
      catch (err) { failed.push(f.name + ': ' + err.message); }
    }
    if (done) toast(`تم رفع ${done} ملف`);
    if (failed.length) toast(failed[0], 'err');
    attachmentsPanel(entityType, entityId, host);
  };

  host.querySelectorAll('[data-dl]').forEach(b => b.onclick = async () => {
    try {
      const blob = await apiBlob(`/api/attachments/${b.dataset.dl}/file`);
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = (rows.find(x => String(x.id) === b.dataset.dl) || {}).filename || 'file';
      document.body.appendChild(a); a.click(); a.remove();
    } catch (e) { toast(e.message, 'err'); }
  });

  host.querySelectorAll('[data-pv]').forEach(b => b.onclick = async () => {
    try {
      const blob = await apiBlob(`/api/attachments/${b.dataset.pv}/file?inline=1`);
      const url = URL.createObjectURL(blob);
      window.open(url, '_blank');
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) { toast(e.message, 'err'); }
  });

  host.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
    const f = rows.find(x => String(x.id) === b.dataset.del) || {};
    if (!confirm('حذف المرفق «' + (f.filename || '') + '»؟')) return;
    try {
      await api('/api/attachments/' + b.dataset.del, {method: 'DELETE'});
      toast('تم حذف المرفق');
      attachmentsPanel(entityType, entityId, host);
    } catch (e) { toast(e.message, 'err'); }
  });
}

/* ============================================================
   المكتب الفني — سجلات اللوحات والاعتمادات والاستفسارات وحصر الكميات والمراسلات وطلبات المواد والفحص
   ============================================================ */
const TECH_TABS = [
  ['drawings', 'اللوحات'], ['submittals', 'الاعتمادات'], ['rfis', 'الاستفسارات'],
  ['takeoff', 'حصر الكميات'], ['correspondence', 'المراسلات'],
  ['material_requests', 'طلبات المواد'], ['inspections', 'طلبات الفحص'], ['variations', 'أوامر تغييرية']
];
const TECH_DISC = [['mechanical', 'ميكانيكا'], ['electrical', 'كهرباء'], ['plumbing', 'صحي'], ['architectural', 'معماري']];
const TECH_DRAW_STATUS = [['prep', 'تحت الإعداد'], ['submitted', 'مقدمة'], ['approved', 'معتمدة'],
  ['approved_notes', 'معتمدة بملاحظات'], ['rejected', 'مرفوضة'], ['reference', 'مرجعية']];
const TECH_SUB_STATUS = [['pending', 'معلق'], ['approved', 'معتمد'], ['rejected', 'مرفوض']];
const TECH_RFI_STATUS = [['open', 'مفتوح'], ['answered', 'تم الرد'], ['closed', 'مغلق']];
const TECH_MR_STATUS = [['pending', 'معلق'], ['approved', 'معتمد'], ['issued', 'تم الصرف'], ['rejected', 'مرفوض']];
const TECH_IR_RESULT = [['approved', 'معتمد'], ['notes', 'ملاحظات'], ['rejected', 'مرفوض']];
const TECH_DIR = [['out', 'صادر'], ['in', 'وارد']];
const optMap = arr => Object.fromEntries(arr);
const opts = (arr, sel) => arr.map(([v, l]) => `<option value="${esc(v)}" ${String(sel) === String(v) ? 'selected' : ''}>${esc(l)}</option>`).join('');

const TECH = {
  drawings: {label: 'لوحة', fields: [
    {n: 'drawing_no', l: 'رقم اللوحة', r: 1}, {n: 'title', l: 'الوصف'},
    {n: 'project_id', l: 'المشروع', t: 'select', r: 1, o: () => (techState.projects || []).map(p => [p.id, p.name])},
    {n: 'discipline', l: 'التخصص', t: 'select', o: () => TECH_DISC},
    {n: 'revision', l: 'الإصدار'}, {n: 'status', l: 'الحالة', t: 'select', o: () => TECH_DRAW_STATUS},
    {n: 'drawing_date', l: 'التاريخ', t: 'date'}],
    cols: [['drawing_no', 'رقم اللوحة'], ['title', 'الوصف'], ['project_name', 'المشروع'],
      ['discipline', 'التخصص', optMap(TECH_DISC)], ['revision', 'الإصدار'],
      ['status', 'الحالة', optMap(TECH_DRAW_STATUS)], ['drawing_date', 'التاريخ', fmtDate]]},
  submittals: {label: 'اعتماد', fields: [
    {n: 'title', l: 'المادة / ورقة البيانات', r: 1}, {n: 'spec_ref', l: 'المرجع'},
    {n: 'project_id', l: 'المشروع', t: 'select', o: () => (techState.projects || []).map(p => [p.id, p.name])},
    {n: 'submitted_on', l: 'تاريخ التقديم', t: 'date'}, {n: 'approved_on', l: 'تاريخ الاعتماد', t: 'date'},
    {n: 'status', l: 'الحالة', t: 'select', o: () => TECH_SUB_STATUS}, {n: 'notes', l: 'ملاحظات', t: 'textarea'}],
    cols: [['title', 'المادة'], ['project_name', 'المشروع'], ['submitted_on', 'التقديم', fmtDate],
      ['approved_on', 'الاعتماد', fmtDate], ['status', 'الحالة', optMap(TECH_SUB_STATUS)]]},
  rfis: {label: 'استفسار', fields: [
    {n: 'rfi_no', l: 'الرقم'}, {n: 'subject', l: 'الموضوع', r: 1},
    {n: 'project_id', l: 'المشروع', t: 'select', o: () => (techState.projects || []).map(p => [p.id, p.name])},
    {n: 'to_party', l: 'الجهة المرسل إليها'}, {n: 'sent_on', l: 'تاريخ الإرسال', t: 'date'},
    {n: 'reply_due', l: 'تاريخ الرد المستهدف', t: 'date'},
    {n: 'status', l: 'الحالة', t: 'select', o: () => TECH_RFI_STATUS}, {n: 'notes', l: 'ملاحظات', t: 'textarea'}],
    cols: [['rfi_no', 'الرقم'], ['subject', 'الموضوع'], ['project_name', 'المشروع'], ['to_party', 'الجهة'],
      ['sent_on', 'الإرسال', fmtDate], ['reply_due', 'الرد المستهدف', fmtDate],
      ['status', 'الحالة', optMap(TECH_RFI_STATUS)]]},
  takeoff: {label: 'بند حصر', fields: [
    {n: 'description', l: 'البند', r: 1},
    {n: 'project_id', l: 'المشروع', t: 'select', o: () => (techState.projects || []).map(p => [p.id, p.name])},
    {n: 'qty', l: 'الكمية', t: 'number'}, {n: 'uom', l: 'الوحدة'},
    {n: 'boq_line_id', l: 'رقم بند المقايسة (اختياري)', t: 'number'}, {n: 'notes', l: 'ملاحظات', t: 'textarea'}],
    cols: [['description', 'البند'], ['project_name', 'المشروع'], ['qty', 'الكمية', v => fmt(v, 3)],
      ['uom', 'الوحدة'], ['boq_line_id', 'بند المقايسة'], ['notes', 'ملاحظات']]},
  correspondence: {label: 'مراسلة', fields: [
    {n: 'direction', l: 'الاتجاه', t: 'select', r: 1, o: () => TECH_DIR}, {n: 'ref_no', l: 'الرقم'},
    {n: 'letter_date', l: 'التاريخ', t: 'date'}, {n: 'party', l: 'الجهة'},
    {n: 'subject', l: 'الموضوع', r: 1},
    {n: 'project_id', l: 'المشروع', t: 'select', o: () => (techState.projects || []).map(p => [p.id, p.name])},
    {n: 'notes', l: 'ملاحظات', t: 'textarea'}],
    cols: [['direction', 'الاتجاه', optMap(TECH_DIR)], ['ref_no', 'الرقم'], ['letter_date', 'التاريخ', fmtDate],
      ['party', 'الجهة'], ['subject', 'الموضوع'], ['project_name', 'المشروع']]},
  material_requests: {label: 'طلب مواد', fields: [
    {n: 'mr_no', l: 'الرقم'},
    {n: 'project_id', l: 'المشروع', t: 'select', o: () => (techState.projects || []).map(p => [p.id, p.name])},
    {n: 'requested_on', l: 'تاريخ الطلب', t: 'date'},
    {n: 'status', l: 'الحالة', t: 'select', o: () => TECH_MR_STATUS}, {n: 'notes', l: 'ملاحظات', t: 'textarea'}],
    cols: [['mr_no', 'الرقم'], ['project_name', 'المشروع'], ['requested_on', 'التاريخ', fmtDate],
      ['status', 'الحالة', optMap(TECH_MR_STATUS)]]},
  inspections: {label: 'طلب فحص', fields: [
    {n: 'ir_no', l: 'الرقم'},
    {n: 'project_id', l: 'المشروع', t: 'select', o: () => (techState.projects || []).map(p => [p.id, p.name])},
    {n: 'activity', l: 'البند / النشاط', r: 1}, {n: 'inspection_date', l: 'التاريخ', t: 'date'},
    {n: 'party', l: 'الجهة (الاستشاري/المالك)'},
    {n: 'result', l: 'النتيجة', t: 'select', o: () => TECH_IR_RESULT}, {n: 'notes', l: 'ملاحظات', t: 'textarea'}],
    cols: [['ir_no', 'الرقم'], ['activity', 'البند'], ['project_name', 'المشروع'],
      ['inspection_date', 'التاريخ', fmtDate], ['party', 'الجهة'],
      ['result', 'النتيجة', optMap(TECH_IR_RESULT)]]},
};
const techState = {projects: null, items: null, editing: null, form: null};

async function screenTechOffice(kind) {
  const tab = TECH_TABS.some(t => t[0] === kind) ? kind : 'drawings';
  shell('tech', `<div class="title">المكتب الفني <small>اللوحات والاعتمادات والاستفسارات والمراسلات</small></div>
    <div class="btn-row">${TECH_TABS.map(t =>
      `<a class="btn sm ${t[0] === tab ? '' : 'soft'}" href="#/tech/${t[0]}">${esc(t[1])}</a>`).join('')}</div>`,
    `<div id="tech-kpis" class="kpis"></div><div id="tech-new"></div>
     <div id="tech-body"><div class="card pad"><div class="skeleton"></div></div></div>
     <div id="tech-att"></div>`);
  try {
    const [sum, prj] = await Promise.all([api('/api/tech/summary'), api('/projects')]);
    techState.projects = prj;
    $('#tech-kpis').innerHTML = `
      ${kpi('لوحات معتمدة', String(sum.drawings_approved || 0), 'من إجمالي ' + (sum.drawings_all || 0) + ' لوحة', ico.docs, 'ok')}
      ${kpi('اعتمادات معلقة', String(sum.submittals_pending || 0), 'في انتظار رد الاستشاري', ico.clock, sum.submittals_pending ? 'warn' : '')}
      ${kpi('استفسارات مفتوحة', String(sum.rfis_open || 0), 'RFI بدون رد', ico.doc, sum.rfis_open ? 'warn' : '')}
      ${kpi('مراسلات آخر ٣٠ يوم', String(sum.corr_30d || 0), 'صادر ووارد', ico.trend)}`;
  } catch (e) { $('#tech-body').innerHTML = `<div class="alert err">${esc(e.message)}</div>`; return; }
  if (tab === 'variations') return techVariations();
  techRegister(tab);
}

async function techVariations() {
  const d = await api('/api/documents');
  const rows = (d.documents || []).filter(x => ['VARIATION', 'PRICE_DIFF'].includes(x.doc_type));
  $('#tech-body').innerHTML = `
    <div class="btn-row" style="margin-bottom:10px">
      <a class="btn sm" href="#/new/VARIATION">${ico.plus} أمر تغييري</a>
      <a class="btn sm soft" href="#/contracts/variation">كل أوامر التغيير في قسم المقاولات</a>
    </div>
    ${rows.length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>الرقم</th><th>المشروع</th><th>التاريخ</th><th>القيمة</th><th>الحالة</th></tr></thead>
      <tbody>${rows.map(x => `<tr onclick="location.hash='#/documents/${x.id}'" style="cursor:pointer">
        <td>${bdi(x.doc_no)}</td><td>${esc(x.project || '—')}</td><td>${bdi(fmtDate(x.doc_date))}</td>
        <td class="num">${bdi(fmt(x.total))}</td><td>${chip(x.status)}</td></tr>`).join('')}</tbody></table></div>`
      : emptyState('لا توجد أوامر تغييرية', 'أوامر التغيير تُنشأ من قسم المقاولات وتظهر هنا')}`;
}

async function techRegister(kind) {
  const cfg = TECH[kind];
  const d = await api('/api/tech/' + kind);
  const rows = d.rows || [];
  const lines = d.lines || [];
  const cell = (row, c) => {
    const v = row[c[0]];
    if (v == null || v === '') return '—';
    if (c[2] instanceof Function) return esc(c[2](v));
    if (c[2]) return esc(c[2][v] || v);
    return esc(v);
  };
  $('#tech-body').innerHTML = `
    <div class="btn-row" style="margin-bottom:10px">
      <button class="btn sm" id="tech-add">${ico.plus} ${esc(cfg.label)} جديد</button>
      <span class="tag">اضغط أي سطر لعرض تفاصيله ومرفقاته</span>
    </div>
    ${rows.length ? `<div class="card table-wrap"><table class="data docs-table">
      <thead><tr>${cfg.cols.map(c => `<th>${esc(c[1])}</th>`).join('')}<th>مرفقات</th></tr></thead>
      <tbody>${rows.map(r => `<tr data-tech="${r.id}" style="cursor:pointer">
        ${cfg.cols.map(c => `<td>${cell(r, c)}</td>`).join('')}
        <td>${+r.attachments ? '📎 ' + r.attachments : '—'}</td></tr>`).join('')}</tbody></table></div>`
      : emptyState('لا توجد سجلات', 'أضف أول ' + cfg.label + ' من الزر أعلاه')}
    <div id="tech-form"></div>`;
  $('#tech-add').onclick = () => techForm(kind, null, lines);
  $$('#tech-body [data-tech]').forEach(tr => tr.onclick = () => {
    const row = rows.find(r => String(r.id) === tr.dataset.tech);
    techForm(kind, row, lines);
  });
}

function techForm(kind, row, allLines) {
  const cfg = TECH[kind];
  const host = $('#tech-form');
  const val = n => row && row[n] != null ? row[n] : '';
  host.innerHTML = `<div class="card pad" style="margin-bottom:10px">
    <div class="section-title" style="margin-top:0">${row ? 'تعديل' : 'إضافة'} — ${esc(cfg.label)}</div>
    <div class="field-row">${cfg.fields.map(f => {
      const v = val(f.n);
      if (f.t === 'select') return `<label class="field"><span>${esc(f.l)}${f.r ? ' *' : ''}</span>
        <select data-f="${f.n}"><option value="">—</option>${opts(f.o(), v)}</select></label>`;
      if (f.t === 'textarea') return `<label class="field"><span>${esc(f.l)}</span>
        <input data-f="${f.n}" value="${esc(v)}"></label>`;
      return `<label class="field"><span>${esc(f.l)}${f.r ? ' *' : ''}</span>
        <input data-f="${f.n}" type="${f.t || 'text'}" value="${esc(f.t === 'date' ? fmtDate(v) : v)}"></label>`;
    }).join('')}</div>
    ${kind === 'material_requests' ? `<div class="section-title">الأصناف</div>
      <div id="mr-lines">${(row ? allLines.filter(l => l.mr_id === row.id) : []).map(l => mrLineRow(l)).join('')}</div>
      <button class="btn sm ghost" id="mr-add-line">${ico.plus} صنف</button>` : ''}
    <div class="btn-row" style="margin-top:8px">
      <button class="btn" id="tech-save">${ico.check} حفظ</button>
      ${row ? `<button class="btn soft" id="tech-del">حذف</button>` : ''}
      <button class="btn soft" id="tech-cancel">إلغاء</button>
    </div>
  </div>`;

  const payload = () => {
    const out = {};
    cfg.fields.forEach(f => {
      const el = host.querySelector(`[data-f="${f.n}"]`);
      if (el) out[f.n] = el.value === '' ? null : (f.t === 'number' ? +el.value : el.value);
    });
    if (kind === 'material_requests') {
      out.lines = Array.from(host.querySelectorAll('#mr-lines .field-row')).map(r => ({
        item_code: r.querySelector('[data-item]').value, qty: +r.querySelector('[data-qty]').value}))
        .filter(l => l.item_code && l.qty);
    }
    return out;
  };

  if (kind === 'material_requests') {
    const addLine = () => {
      const box = host.querySelector('#mr-lines');
      const div = document.createElement('div');
      div.className = 'field-row';
      div.style.alignItems = 'end';
      div.innerHTML = `<label class="field"><span>الصنف</span><select data-item>${(techState.items || []).map(i =>
        `<option value="${esc(i.code)}">${esc(i.name)}</option>`).join('')}</select></label>
        <label class="field" style="max-width:120px"><span>الكمية</span><input data-qty type="number" step="any" min="0.001" value="1"></label>
        <button class="btn sm soft" data-rm>حذف</button>`;
      div.querySelector('[data-rm]').onclick = () => div.remove();
      box.appendChild(div);
    };
    if (!techState.items) api('/items').then(it => { techState.items = it; });
    host.querySelector('#mr-add-line').onclick = addLine;
    host.querySelectorAll('[data-rm]').forEach(b => b.onclick = () => b.closest('.field-row').remove());
  }

  host.querySelector('#tech-cancel').onclick = () => { host.innerHTML = ''; $('#tech-att').innerHTML = ''; };
  host.querySelector('#tech-save').onclick = async () => {
    try {
      const body = payload();
      if (row) await api(`/api/tech/${kind}/${row.id}`, {method: 'PUT', body});
      else await api('/api/tech/' + kind, {method: 'POST', body});
      toast('تم الحفظ');
      techRegister(kind);
    } catch (e) { toast(e.message, 'err'); }
  };
  if (row) host.querySelector('#tech-del').onclick = async () => {
    if (!confirm('حذف هذا السجل؟')) return;
    try { await api(`/api/tech/${kind}/${row.id}`, {method: 'DELETE'}); toast('تم الحذف'); techRegister(kind); }
    catch (e) { toast(e.message, 'err'); }
  };
  if (row) {
    attachmentsPanel('tech_' + kind, row.id, '#tech-att');
    if (kind === 'drawings') techDrawingActions(row);
  } else { $('#tech-att').innerHTML = ''; }
}

function mrLineRow(l) {
  return `<div class="field-row" style="align-items:end">
    <label class="field"><span>الصنف</span><input value="${esc(l.item_name || l.item_code || '')}" readonly></label>
    <label class="field" style="max-width:120px"><span>الكمية</span><input value="${esc(l.qty)}" readonly></label>
    <button class="btn sm soft" data-rm>حذف</button></div>`;
}

function techDrawingActions(row) {
  const host = $('#tech-att');
  const map = optMap(TECH_DRAW_STATUS);
  host.insertAdjacentHTML('afterbegin', `<div class="card pad" style="margin-top:10px">
    <div class="section-title" style="margin-top:0">إرسال للاعتماد — ${esc(row.drawing_no)}
      <small>${esc(map[row.status] || row.status)}${row.transmittal_no ? ' — إرسالية ' + esc(row.transmittal_no) : ''}</small></div>
    <div class="field-row">
      <label class="field"><span>رقم الإرسالية</span><input id="dt-no" value="${esc(row.transmittal_no || '')}"></label>
      <label class="field"><span>تاريخ الإرسال</span><input id="dt-date" type="date" value="${esc(fmtDate(row.transmittal_date || today()))}"></label>
      <button class="btn sm" id="dt-send">${ico.post} إرسال</button>
    </div>
    <div class="field-row">
      <label class="field"><span>نتيجة الاعتماد</span><select id="dt-status">${opts(TECH_DRAW_STATUS.filter(s => !['prep','submitted'].includes(s[0])), row.status)}</select></label>
      <label class="field"><span>تاريخ الاعتماد</span><input id="dt-approve-date" type="date" value="${esc(fmtDate(row.approval_date || today()))}"></label>
      <label class="field"><span>ملاحظات</span><input id="dt-notes" value="${esc(row.approval_notes || '')}"></label>
      <button class="btn sm soft" id="dt-save">${ico.check} تسجيل النتيجة</button>
    </div></div>`);
  host.querySelector('#dt-send').onclick = async () => {
    try {
      await api(`/api/tech/drawings/${row.id}/transmit`, {method: 'POST', body: {
        transmittal_no: host.querySelector('#dt-no').value,
        transmittal_date: host.querySelector('#dt-date').value,
        notes: host.querySelector('#dt-notes').value || null}});
      toast('تم تسجيل الإرسالية'); techRegister('drawings');
    } catch (e) { toast(e.message, 'err'); }
  };
  host.querySelector('#dt-save').onclick = async () => {
    try {
      await api(`/api/tech/drawings/${row.id}/result`, {method: 'POST', body: {
        status: host.querySelector('#dt-status').value,
        approval_date: host.querySelector('#dt-approve-date').value,
        notes: host.querySelector('#dt-notes').value || null}});
      toast('تم تسجيل نتيجة الاعتماد'); techRegister('drawings');
    } catch (e) { toast(e.message, 'err'); }
  };
}

/* ============================================================
   التخطيط — أنشطة المشروع، جدول زمني (Gantt)، وخط أساس للمقارنة
   ============================================================ */
const planState = {projects: null, pid: null, rows: null, view: 'gantt'};

async function screenPlan(kind) {
  planState.view = kind === 'table' ? 'table' : 'gantt';
  shell('plan', `<div class="title">التخطيط <small>الجدول الزمني ونسبة الإنجاز</small></div>
    <div class="btn-row">
      <a class="btn sm ${planState.view === 'gantt' ? '' : 'soft'}" href="#/plan/gantt">جدول زمني</a>
      <a class="btn sm ${planState.view === 'table' ? '' : 'soft'}" href="#/plan/table">قائمة الأنشطة</a>
    </div>`,
    `<div class="card pad" style="margin-bottom:10px"><label class="field" style="margin:0;max-width:320px">
        <span>المشروع</span><select id="plan-proj"></select></label></div>
     <div id="plan-kpis" class="kpis"></div>
     <div id="plan-new"></div>
     <div id="plan-body"><div class="card pad"><div class="skeleton"></div></div></div>
     <div id="plan-att"></div>`);
  try {
    if (!planState.projects) planState.projects = (await api('/api/plan/projects')).projects || [];
  } catch (e) { $('#plan-body').innerHTML = `<div class="alert err">${esc(e.message)}</div>`; return; }
  const sel = $('#plan-proj');
  sel.innerHTML = planState.projects.map(p =>
    `<option value="${p.id}" ${String(planState.pid) === String(p.id) ? 'selected' : ''}>${esc(p.code)} — ${esc(p.name)} (${p.activities})</option>`).join('');
  if (!planState.pid && planState.projects.length) planState.pid = planState.projects[0].id;
  sel.value = planState.pid;
  sel.onchange = () => { planState.pid = +sel.value; route(); };
  if (!planState.pid) { $('#plan-body').innerHTML = emptyState('لا توجد مشروعات', 'أضف مشروعًا أولًا'); return; }
  await planLoad();
}

async function planLoad() {
  const d = await api('/api/plan/activities?project_id=' + planState.pid);
  const rows = d.activities || [];
  planState.rows = rows;
  const s = d.summary || {};
  $('#plan-kpis').innerHTML = `
    ${kpi('نسبة الإنجاز الكلية', fmt(s.progress, 1) + '%', 'مرجّحة بمدة الأنشطة', ico.trend, s.progress >= 100 ? 'ok' : '')}
    ${kpi('أنشطة متأخرة', String(s.late || 0), 'انتهى تاريخها ولم تكتمل', ico.clock, s.late ? 'bad' : 'ok')}
    ${kpi('النهاية المخططة', bdi(fmtDate(s.planned_end)), s.has_baseline ? 'الخط الأساسي: ' + fmtDate(s.baseline_end) : 'لم يُحفظ خط أساس', ico.project)}
    ${kpi('النهاية المتوقعة', bdi(fmtDate(s.forecast_end)), s.delay_days == null ? 'الأنشطة ' + (s.count || 0) : (s.delay_days > 0 ? 'تأخير ' + s.delay_days + ' يوم عن الأساسي' : 'في الموعد أو أسرع'), ico.cash, (s.delay_days || 0) > 0 ? 'warn' : 'ok')}`;
  $('#plan-new').innerHTML = `<div class="btn-row" style="margin-bottom:10px">
      <button class="btn sm" id="plan-add">${ico.plus} نشاط</button>
      <button class="btn sm soft" id="plan-baseline">حفظ خط الأساس</button>
      ${s.has_baseline ? `<span class="tag">الخط الأساسي محفوظ — المقارنة تعمل</span>` : ''}
    </div>`;
  $('#plan-add').onclick = () => planForm(null);
  $('#plan-baseline').onclick = async () => {
    if (!confirm('حفظ الخط الأساسي من التواريخ الحالية؟ (يُستخدم للمقارنة لاحقًا)')) return;
    try { const r = await api(`/api/plan/${planState.pid}/baseline`, {method: 'POST'}); toast('تم حفظ خط الأساس لـ ' + r.activities + ' نشاط'); planLoad(); }
    catch (e) { toast(e.message, 'err'); }
  };
  if (planState.view === 'table') return planTable(rows);
  return planGantt(rows);
}

function planTable(rows) {
  $('#plan-body').innerHTML = rows.length ? `<div class="card table-wrap"><table class="data docs-table">
    <thead><tr><th>الكود</th><th>النشاط</th><th>المدة</th><th>البداية</th><th>النهاية</th>
      <th class="hide-sm">التبعية</th><th>الإنجاز</th><th class="hide-sm">المسؤول</th><th>مرفقات</th></tr></thead>
    <tbody>${rows.map(a => `<tr data-plan="${a.id}" style="cursor:pointer">
      <td>${bdi(a.code || '—')}</td>
      <td>${esc(a.name)}</td>
      <td class="num">${bdi(a.duration_days)}</td>
      <td>${bdi(fmtDate(a.start_date))}</td>
      <td>${bdi(fmtDate(a.end_date))}${a.end_date && a.end_date < today() && +a.progress < 100 ? ' <span class="chip draft">متأخر</span>' : ''}</td>
      <td class="hide-sm">${esc(a.predecessor_name || '—')}</td>
      <td class="num">${bdi(fmt(a.progress, 0))}%</td>
      <td class="hide-sm">${esc(a.owner || '—')}</td>
      <td>${+a.attachments ? '📎 ' + a.attachments : '—'}</td></tr>`).join('')}</tbody></table></div>`
    : emptyState('لا توجد أنشطة', 'أضف أول نشاط من الزر أعلاه');
  $$('#plan-body [data-plan]').forEach(tr => tr.onclick = () =>
    planForm(rows.find(r => String(r.id) === tr.dataset.plan)));
}

function planGantt(rows) {
  if (!rows.length) { $('#plan-body').innerHTML = emptyState('لا توجد أنشطة', 'أضف أول نشاط لعرض الجدول الزمني'); return; }
  const dates = [];
  rows.forEach(a => { if (a.start_date) dates.push(new Date(a.start_date)); if (a.end_date) dates.push(new Date(a.end_date)); });
  const min = new Date(Math.min(...dates));
  const max = new Date(Math.max(...dates));
  const day = 86400000;
  const total = Math.max(1, Math.round((max - min) / day) + 1);
  const W = Math.max(680, total * 14);
  const months = [];
  for (let d = new Date(min.getFullYear(), min.getMonth(), 1); d <= max; d = new Date(d.getFullYear(), d.getMonth() + 1, 1)) {
    months.push({label: d.toLocaleDateString('ar-EG', {month: 'short', year: '2-digit'}),
      left: Math.max(0, Math.round((d - min) / day)) * 14});
  }
  $('#plan-body').innerHTML = `<div class="card pad">
    <div style="overflow-x:auto;direction:ltr">
      <div style="min-width:${W}px;position:relative">
        <div style="position:relative;height:22px;border-bottom:1px solid var(--line);margin-bottom:6px">
          ${months.map(m => `<span style="position:absolute;left:${m.left}px;font-size:11px;color:var(--muted)">${esc(m.label)}</span>`).join('')}
        </div>
        ${rows.map(a => {
          const st = a.start_date ? new Date(a.start_date) : null;
          const en = a.end_date ? new Date(a.end_date) : null;
          if (!st || !en) return '';
          const left = Math.round((st - min) / day) * 14;
          const width = Math.max(10, (Math.round((en - st) / day) + 1) * 14);
          const p = Math.min(100, Math.max(0, +a.progress || 0));
          const late = en < new Date(today()) && p < 100;
          return `<div style="display:flex;align-items:center;gap:6px;margin:3px 0">
            <div style="width:150px;flex:0 0 150px;font-size:12px;text-align:right;direction:rtl;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(a.name)}</div>
            <div style="position:relative;flex:1;height:20px;background:var(--bg);border-radius:4px">
              <div style="position:absolute;left:${left}px;width:${width}px;height:20px;border-radius:4px;
                background:${late ? '#f6d5d5' : '#dbe7f6'};border:1px solid ${late ? '#d99' : '#9bb6d6'}">
                <div style="height:100%;width:${p}%;background:${late ? '#c96a6a' : '#5b8fc9'};border-radius:3px"></div>
              </div>
              <span style="position:absolute;left:${left + width + 4}px;top:2px;font-size:11px;color:var(--muted)">${p}%</span>
            </div>
          </div>`;
        }).join('')}
      </div>
    </div>
    <div class="tag" style="margin-top:8px">الشريط الفاتح = المدة المخططة، الملون = نسبة الإنجاز. الأحمر = نشاط متأخر.</div>
  </div>`;
}

function planForm(row) {
  const host = $('#plan-new');
  const v = n => row && row[n] != null ? row[n] : '';
  host.innerHTML = `<div class="card pad" style="margin-bottom:10px">
    <div class="section-title" style="margin-top:0">${row ? 'تعديل نشاط' : 'نشاط جديد'}</div>
    <div class="field-row">
      <label class="field"><span>الكود</span><input id="pa-code" value="${esc(v('code'))}"></label>
      <label class="field"><span>اسم النشاط *</span><input id="pa-name" value="${esc(v('name'))}"></label>
      <label class="field"><span>المدة (أيام)</span><input id="pa-days" type="number" min="1" value="${esc(v('duration_days') || 1)}"></label>
      <label class="field"><span>تاريخ البداية</span><input id="pa-start" type="date" value="${esc(fmtDate(v('start_date')) || today())}"></label>
    </div>
    <div class="field-row">
      <label class="field"><span>التبعية (النشاط السابق)</span><select id="pa-pred"><option value="">—</option>
        ${(planState.rows || []).filter(a => !row || a.id !== row.id).map(a =>
          `<option value="${a.id}" ${row && row.predecessor_id === a.id ? 'selected' : ''}>${esc(a.name)}</option>`).join('')}</select></label>
      <label class="field"><span>نسبة الإنجاز %</span><input id="pa-progress" type="number" min="0" max="100" value="${esc(v('progress') || 0)}"></label>
      <label class="field"><span>المسؤول</span><input id="pa-owner" value="${esc(v('owner'))}"></label>
    </div>
    <div class="btn-row">
      <button class="btn" id="pa-save">${ico.check} حفظ</button>
      ${row ? `<button class="btn soft" id="pa-del">حذف</button>` : ''}
      <button class="btn soft" id="pa-cancel">إلغاء</button>
    </div></div>`;
  host.querySelector('#pa-cancel').onclick = () => { host.innerHTML = ''; };
  host.querySelector('#pa-save').onclick = async () => {
    const body = {
      project_id: planState.pid,
      code: host.querySelector('#pa-code').value || null,
      name: host.querySelector('#pa-name').value,
      duration_days: +host.querySelector('#pa-days').value || 1,
      start_date: host.querySelector('#pa-start').value || null,
      predecessor_id: host.querySelector('#pa-pred').value ? +host.querySelector('#pa-pred').value : null,
      progress: +host.querySelector('#pa-progress').value || 0,
      owner: host.querySelector('#pa-owner').value || null,
    };
    if (!body.name) return toast('اكتب اسم النشاط', 'err');
    try {
      if (row) await api('/api/plan/activities/' + row.id, {method: 'PUT', body});
      else await api('/api/plan/activities', {method: 'POST', body});
      toast('تم الحفظ'); planState.projects = null; planLoad();
    } catch (e) { toast(e.message, 'err'); }
  };
  if (row) host.querySelector('#pa-del').onclick = async () => {
    if (!confirm('حذف النشاط؟')) return;
    try { await api('/api/plan/activities/' + row.id, {method: 'DELETE'}); toast('تم الحذف'); planLoad(); }
    catch (e) { toast(e.message, 'err'); }
  };
}

/* ---------- نموذج تعديل قاعدة الضريبة ---------- */
async function taxRuleForm(t) {
  const host = $('#tax-rule-form');
  if (!host) return;
  let rules = [];
  try { rules = (await api('/api/tax/rules')).rules || []; } catch (e) { toast(e.message, 'err'); return; }
  const r = rules.find(x => x.tax_key === t.key) || {};
  const acc = (arr) => (arr || []).join(', ');
  host.innerHTML = `<div class="card pad" style="margin-top:8px;background:var(--bg)">
    <div class="section-title" style="margin-top:0">قاعدة ${esc(t.name)}</div>
    <div class="field-row">
      <label class="field"><span>الدورة</span><select id="tr-period">
        ${[['monthly', 'شهري'], ['quarterly', 'ربع سنوي'], ['annual', 'سنوي']].map(([v, l]) =>
          `<option value="${v}" ${r.period_type === v ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
      <label class="field"><span>النسبة %</span><input id="tr-rate" type="number" step="0.01" min="0" max="100"
        value="${r.rate ? (Number(r.rate) * 100).toFixed(2) : ''}"></label>
      <label class="field"><span>الاستحقاق بعد (يوم من نهاية الفترة)</span><input id="tr-days" type="number" min="0" max="365"
        value="${r.due_days_after != null ? r.due_days_after : ''}" placeholder="اتركه فارغًا لاستخدام يوم/شهر"></label>
    </div>
    <div class="field-row">
      <label class="field"><span>يوم الاستحقاق (0 = آخر الشهر)</span><input id="tr-due" type="number" min="0" max="31" value="${r.due_day != null ? r.due_day : 0}"></label>
      <label class="field"><span>بعد كم شهر</span><input id="tr-offset" type="number" min="0" max="12" value="${r.month_offset != null ? r.month_offset : 1}"></label>
    </div>
    <div class="field-row">
      <label class="field"><span>حسابات المستحق (مفصولة بفاصلة)</span><input id="tr-pay" value="${esc(acc(r.payable_accounts))}"></label>
      <label class="field"><span>حسابات المقابل/المدخلات</span><input id="tr-off" value="${esc(acc(r.offset_accounts))}"></label>
      <label class="field"><span>حساب التسوية/السداد</span><input id="tr-settle" value="${esc(r.settle_account || '')}"></label>
    </div>
    <label class="field"><span>ملاحظات</span><input id="tr-notes" value="${esc(r.notes || '')}"></label>
    <div class="btn-row">
      <button class="btn sm" id="tr-save">${ico.check} حفظ القاعدة</button>
      <button class="btn sm soft" id="tr-cancel">إلغاء</button>
    </div></div>`;
  const list = v => v.split(',').map(x => x.trim()).filter(Boolean);
  host.querySelector('#tr-cancel').onclick = () => { host.innerHTML = ''; };
  host.querySelector('#tr-save').onclick = async () => {
    try {
      await api('/api/tax/rules', {method: 'POST', body: {
        tax_key: t.key,
        period_type: host.querySelector('#tr-period').value,
        due_day: +host.querySelector('#tr-due').value || 0,
        month_offset: +host.querySelector('#tr-offset').value || 0,
        due_days_after: host.querySelector('#tr-days').value === '' ? null : +host.querySelector('#tr-days').value,
        rate: host.querySelector('#tr-rate').value === '' ? null : (+host.querySelector('#tr-rate').value / 100),
        payable_accounts: list(host.querySelector('#tr-pay').value),
        offset_accounts: list(host.querySelector('#tr-off').value),
        settle_account: host.querySelector('#tr-settle').value || null,
        notes: host.querySelector('#tr-notes').value || null}});
      toast('تم حفظ قاعدة الضريبة'); route();
    } catch (e) { toast(e.message, 'err'); }
  };
}

/* ---------- نموذج تقديم/سداد إقرار لفترة ---------- */
function taxFilingForm(t, p) {
  const host = $('#tax-detail');
  if (!host) return;
  const f = p.filing || {};
  host.innerHTML = `<div class="card pad">
    <div class="section-title" style="margin-top:0">إقرار ${esc(t.name)} — ${bdi(fmtDate(p.from))} إلى ${bdi(fmtDate(p.to))}
      <small>الاستحقاق ${bdi(fmtDate(p.due_date))} — الرصيد ${bdi(fmt(p.balance))}</small></div>
    <div class="field-row">
      <label class="field"><span>تاريخ التقديم</span><input id="tf-filed" type="date" value="${esc(fmtDate(f.filed_on) || '')}"></label>
      <label class="field"><span>رقم الإيصال/المستند</span><input id="tf-receipt" value="${esc(f.receipt_no || '')}"></label>
      <label class="field"><span>تاريخ السداد</span><input id="tf-paid" type="date" value="${esc(fmtDate(f.paid_on) || '')}"></label>
      <label class="field"><span>المبلغ المسدد</span><input id="tf-amount" type="number" step="0.01" min="0" value="${f.amount_paid != null ? f.amount_paid : ''}"></label>
    </div>
    <label class="field"><span>ملاحظات</span><input id="tf-notes" value="${esc(f.notes || '')}"></label>
    <div class="btn-row">
      <button class="btn sm" id="tf-save">${ico.check} حفظ الإقرار</button>
      ${f.id ? `<button class="btn sm soft" id="tf-del">حذف</button>` : ''}
    </div>
    <div id="tf-att"></div>
  </div>`;
  if (f.id) attachmentsPanel('tax_filing', f.id, '#tf-att');
  host.querySelector('#tf-save').onclick = async () => {
    const val = id => host.querySelector(id).value;
    try {
      await api('/api/tax/filings', {method: 'POST', body: {
        tax_key: t.key, period_start: p.from, period_end: p.to,
        filed_on: val('#tf-filed') || null, receipt_no: val('#tf-receipt') || null,
        paid_on: val('#tf-paid') || null,
        amount_paid: val('#tf-amount') === '' ? null : +val('#tf-amount'),
        notes: val('#tf-notes') || null}});
      toast('تم حفظ الإقرار'); route();
    } catch (e) { toast(e.message, 'err'); }
  };
  if (f.id) host.querySelector('#tf-del').onclick = async () => {
    if (!confirm('حذف بيانات الإقرار؟')) return;
    try { await api('/api/tax/filings/' + f.id, {method: 'DELETE'}); toast('تم الحذف'); route(); }
    catch (e) { toast(e.message, 'err'); }
  };
}

/* ============================================================
   تحليل الأسعار على المقايسة — نفس منطق ملف فاضل
   ============================================================ */
const priceState = {pid: null, data: null, form: false};

async function screenPrice(pid) {
  priceState.pid = +pid;
  shell('projects', `<div class="title">
      <a href="#/projects/${pid}" class="btn sm ghost">${ico.back} المقايسة</a>
      <span>تحليل الأسعار <small>معاملات التكلفة ومقارنة سعر التحليل بسعر التعاقد</small></span>
    </div>`,
    `<div id="price-body"><div class="card pad"><div class="skeleton"></div></div></div>`);
  await priceLoad();
}

async function priceLoad() {
  const d = await api('/api/price/' + priceState.pid);
  priceState.data = d;
  const t = d.totals || {};
  const facs = d.factors || [];
  const rows = d.rows || [];
  const loss = +t.losses || 0;
  $('#price-body').innerHTML = `
    <div class="kpis">
      ${kpi('إجمالي التعاقد', bdi(fmt(t.contract)), 'حسب المقايسة', ico.cash)}
      ${kpi('إجمالي التكلفة', bdi(fmt(t.cost)), 'بعد كل المعاملات', ico.cart)}
      ${kpi('الربح المتوقع', bdi(fmt(t.profit)), 'نسبة ' + fmt(t.profit_pct, 1) + '%', ico.trend, +t.profit >= 0 ? 'ok' : 'bad')}
      ${kpi('بنود خاسرة', String(loss), loss ? 'سعر التحليل أعلى من التعاقد' : 'كل البنود رابحة', ico.clock, loss ? 'bad' : 'ok')}
    </div>
    <div class="card pad" style="margin-bottom:10px">
      <div class="section-title" style="margin-top:0">المعاملات
        <small>المعامل الإجمالي: ${bdi(t.coefficient ? fmt(t.coefficient, 4) : '—')} × سعر شراء الخامة</small></div>
      <div class="field-row">
        <label class="field" style="max-width:180px"><span>هامش الربح % (لهذا المشروع)</span>
          <input id="pr-margin" type="number" step="0.01" min="0" value="${d.margin_pct}"></label>
        <button class="btn sm" id="pr-margin-save">حفظ الهامش</button>
        <a class="btn sm soft" href="/api/price/${priceState.pid}/export.xlsx" id="pr-export">تصدير Excel</a>
        <button class="btn sm ghost" id="pr-add">${ico.plus} إضافة بند تكلفة</button>
      </div>
      <div id="pr-factor-form"></div>
      <div class="table-wrap"><table class="data docs-table">
        <thead><tr><th>المعامل</th><th>النسبة %</th><th>الأساس</th><th></th></tr></thead>
        <tbody>${facs.map(f => `<tr>
          <td>${esc(f.name)}${f.is_builtin ? '' : ' <span class="chip-inline">مخصص</span>'}</td>
          <td class="num"><input data-fpct="${f.id}" type="number" step="0.01" min="0" value="${f.pct}" style="width:90px"></td>
          <td><select data-fbase="${f.id}">${Object.entries(d.bases).map(([v, l]) =>
            `<option value="${v}" ${f.base === v ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></td>
          <td>${f.is_builtin ? '' : `<button class="btn sm soft" data-fdel="${f.id}">حذف</button>`}</td>
        </tr>`).join('')}</tbody></table></div>
      <div class="btn-row" style="margin-top:8px"><button class="btn sm" id="pr-factors-save">${ico.check} حفظ المعاملات</button></div>
    </div>
    <div class="card table-wrap"><table class="data docs-table">
      <thead><tr><th>م</th><th>البند</th><th>الوحدة</th><th>الكمية</th><th>سعر التعاقد</th>
        <th>سعر شراء الخامة</th>${facs.map(f => `<th class="hide-sm">${esc(f.name.split(' ')[0])}</th>`).join('')}
        <th>إجمالي الخامات</th><th class="hide-sm">التكلفة المباشرة</th><th>إجمالي التكاليف</th>
        <th class="hide-sm">الهامش</th><th>سعر التحليل</th><th>إجمالي بعد التحليل</th><th class="hide-sm">إجمالي التعاقد</th><th>الزيادة %</th></tr></thead>
      <tbody>${rows.map((r, i) => `<tr ${r.loss ? 'style="background:#fdf0f0"' : ''}>
        <td>${bdi(r.line_no || (i + 1))}</td>
        <td>${esc(r.description)}</td>
        <td>${esc(r.uom || '—')}</td>
        <td class="num">${bdi(fmt(r.contract_qty, 3))}</td>
        <td class="num">${bdi(fmt(r.unit_price))}</td>
        <td class="num"><input data-mat="${r.boq_line_id}" type="number" step="0.01" min="0"
          value="${r.material_cost != null ? r.material_cost : ''}" style="width:100px" placeholder="—"></td>
        ${facs.map(f => `<td class="num hide-sm">${bdi(fmt(r.values[f.id], 2))}</td>`).join('')}
        <td class="num">${bdi(fmt(r.materials_total))}</td>
        <td class="num hide-sm">${bdi(fmt(r.direct_cost))}</td>
        <td class="num">${bdi(fmt(r.total_cost))}</td>
        <td class="num hide-sm">${bdi(fmt(r.margin))}</td>
        <td class="num"><b>${bdi(fmt(r.unit_after))}</b>${r.loss ? ' <span class="chip draft">خاسر</span>' : ''}</td>
        <td class="num">${bdi(fmt(r.after_total))}</td>
        <td class="num hide-sm">${bdi(fmt(r.contract_total))}</td>
        <td class="num">${r.increase_pct == null ? '—' : bdi(fmt(r.increase_pct, 1)) + '%'}</td>
      </tr>`).join('')}</tbody>
      <tfoot><tr><td colspan="5">الإجمالي</td><td></td>
        ${facs.map(() => '<td class="hide-sm"></td>').join('')}
        <td colspan="3"></td><td class="hide-sm"></td>
        <td>الربح ${bdi(fmt(t.profit))}</td><td class="num">${bdi(fmt(t.after))}</td>
        <td class="num hide-sm">${bdi(fmt(t.contract))}</td><td></td></tr></tfoot>
    </table></div>
    <div class="tag" style="margin-top:8px">سعر شراء الخامة قابل للتعديل لكل بند — الحساب يتحدث فورًا بعد الحفظ.</div>`;

  $('#pr-margin-save').onclick = async () => {
    try { await api(`/api/price/${priceState.pid}/margin`, {method: 'PUT', body: {margin_pct: +$('#pr-margin').value}});
      toast('تم حفظ الهامش'); priceLoad(); } catch (e) { toast(e.message, 'err'); }
  };
  $('#pr-export').onclick = async ev => {
    ev.preventDefault();
    try {
      const blob = await apiBlob(`/api/price/${priceState.pid}/export.xlsx`);
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob); a.download = 'price-analysis.xlsx';
      document.body.appendChild(a); a.click(); a.remove();
    } catch (e) { toast(e.message, 'err'); }
  };
  $('#pr-add').onclick = () => priceFactorForm();
  $('#pr-factors-save').onclick = async () => {
    try {
      for (const f of facs) {
        const pct = $(`[data-fpct="${f.id}"]`).value;
        const base = $(`[data-fbase="${f.id}"]`).value;
        if (String(pct) !== String(f.pct) || base !== f.base) {
          await api(`/api/price/${priceState.pid}/factors/${f.id}`, {method: 'PUT',
            body: {name: f.name, pct: +pct, base}});
        }
      }
      toast('تم حفظ المعاملات'); priceLoad();
    } catch (e) { toast(e.message, 'err'); }
  };
  $$('[data-fdel]').forEach(b => b.onclick = async () => {
    if (!confirm('حذف بند التكلفة؟ سيُعاد حساب الجدول.')) return;
    try { await api(`/api/price/${priceState.pid}/factors/${b.dataset.fdel}`, {method: 'DELETE'}); toast('تم الحذف'); priceLoad(); }
    catch (e) { toast(e.message, 'err'); }
  });
  $$('[data-mat]').forEach(inp => inp.onchange = async () => {
    try {
      await api(`/api/price/${priceState.pid}/line`, {method: 'PUT', body: {
        boq_line_id: +inp.dataset.mat, material_cost: inp.value === '' ? null : +inp.value}});
      priceLoad();
    } catch (e) { toast(e.message, 'err'); }
  });
}

function priceFactorForm() {
  const host = $('#pr-factor-form');
  const bases = priceState.data.bases;
  host.innerHTML = `<div class="card pad" style="background:var(--bg);margin-bottom:8px">
    <div class="field-row">
      <label class="field"><span>اسم بند التكلفة</span><input id="pf-name" placeholder="مثال: تأمين موقع"></label>
      <label class="field" style="max-width:120px"><span>النسبة %</span><input id="pf-pct" type="number" step="0.01" min="0" value="5"></label>
      <label class="field"><span>الأساس</span><select id="pf-base">${Object.entries(bases).map(([v, l]) =>
        `<option value="${v}">${esc(l)}</option>`).join('')}</select></label>
      <button class="btn sm" id="pf-save">${ico.check} إضافة</button>
      <button class="btn sm soft" id="pf-cancel">إلغاء</button>
    </div></div>`;
  host.querySelector('#pf-cancel').onclick = () => { host.innerHTML = ''; };
  host.querySelector('#pf-save').onclick = async () => {
    const name = host.querySelector('#pf-name').value.trim();
    if (!name) return toast('اكتب اسم البند', 'err');
    try {
      await api(`/api/price/${priceState.pid}/factors`, {method: 'POST', body: {
        name, pct: +host.querySelector('#pf-pct').value, base: host.querySelector('#pf-base').value}});
      toast('تمت الإضافة'); priceLoad();
    } catch (e) { toast(e.message, 'err'); }
  };
}
