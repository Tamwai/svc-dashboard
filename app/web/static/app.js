
let timer = null, cfgList = [], editFile = null, editCfg = null, editInstance = null, editMode = 'form', globalRefreshMs = 5000;
let mergeCardId = null, mergeConflicts = [], mergeResolutions = {}, clientId = '';
/* ---------- 界面多语言：当前语言 → 中文兜底 → 原文 ---------- */
const I18N_CFG = window.__I18N__ || {languages:['zh-CN','zh-TW','en','ja','ko'], default:'zh-CN', messages:{}};
const I18N_DEFAULT = I18N_CFG.default || 'zh-CN';
const LANG_ALIASES = {'zh-cn':'zh-CN','zh-sg':'zh-CN','zh-my':'zh-CN',
                      'zh-hk':'zh-TW','zh-mo':'zh-TW','zh-tw':'zh-TW',
                      'zh-hans':'zh-CN','zh-hant':'zh-TW'};
let LANG_PREF = 'auto', CURRENT_LANG = I18N_DEFAULT;
function matchLanguage(value) {
  const list = Array.isArray(value) ? value : [value];
  const langs = list.map(x => String(x || '').replace('_', '-')).filter(Boolean);
  for (const raw of langs) {
    const norm = raw.toLowerCase();
    let hit = LANG_ALIASES[norm];
    if (!hit && norm.split('-').length > 2) hit = LANG_ALIASES[norm.split('-').slice(0,2).join('-')];
    if (hit) return hit;
  }
  for (const raw of langs) {
    const exact = (I18N_CFG.languages || []).find(l => l.toLowerCase() === raw.toLowerCase());
    if (exact) return exact;
  }
  for (const raw of langs) {
    const primary = raw.split('-')[0].toLowerCase();
    const hit = (I18N_CFG.languages || []).find(l => l.split('-')[0].toLowerCase() === primary);
    if (hit) return hit;
  }
  return I18N_DEFAULT;
}
function readLangPref() {
  try { return localStorage.getItem('svc-lang') || 'auto'; } catch (e) { return 'auto'; }
}
function resolveCurrentLanguage(pref) {
  if (pref && pref !== 'auto' && (I18N_CFG.languages || []).indexOf(pref) >= 0) return pref;
  let nav = [];
  try { nav = navigator.languages || [navigator.language]; } catch (e) {}
  return matchLanguage(nav);
}
LANG_PREF = readLangPref();
CURRENT_LANG = resolveCurrentLanguage(LANG_PREF);
function t(key, fallback) {
  const all = I18N_CFG.messages || {};
  const cur = all[CURRENT_LANG] || {};
  const def = all[I18N_DEFAULT] || {};
  if (cur[key] != null && cur[key] !== '') return cur[key];
  if (def[key] != null && def[key] !== '') return def[key];
  return fallback != null && fallback !== '' ? fallback : key;
}
function translatePattern(text) {
  if (CURRENT_LANG !== 'en') return null;
  let m;
  if ((m = text.match(/^已选 (\d+) \/ (\d+)$/))) return 'Selected ' + m[1] + ' / ' + m[2];
  if ((m = text.match(/^另有 (\d+) 项未显示$/))) return m[1] + ' more hidden';
  if ((m = text.match(/^(.+) 行 · (.+) 列$/))) return m[1] + ' rows · ' + m[2] + ' cols';
  if ((m = text.match(/^(.+) 张卡片$/))) return m[1] + ' cards';
  if ((m = text.match(/^(.+) 张卡片仍可运行$/))) return m[1] + ' cards still running';
  if ((m = text.match(/^(.+) 个未引用私有查询$/))) return m[1] + ' unused private queries';
  return null;
}
function translateSource(text) {
  const lead = (text.match(/^\s*/) || [''])[0];
  const trail = (text.match(/\s*$/) || [''])[0];
  const core = text.slice(lead.length, text.length - trail.length);
  if (!core) return text;
  const out = t(core, '');
  if (out && out !== core) return lead + out + trail;
  if (core.indexOf(' · ') >= 0) {
    let changed = false;
    const parts = core.split(' · ').map(part => {
      const key = part.trim();
      const val = t(key, '');
      if (val && val !== key) { changed = true; return val; }
      return key;
    });
    if (changed) return lead + parts.join(' · ') + trail;
  }
  const pat = translatePattern(core);
  return pat ? lead + pat + trail : text;
}
const I18N_SKIP = 'script,style,textarea,pre,code,.card-body,.i18n-skip';
function localizeDom(root) {
  if (!root || CURRENT_LANG === I18N_DEFAULT) return;
  const nodes = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      const text = node.nodeValue || '';
      if (!/[\u4e00-\u9fff]/.test(text)) return NodeFilter.FILTER_REJECT;
      const p = node.parentNode;
      if (!p || p.nodeType !== 1 || p.closest(I18N_SKIP)) return NodeFilter.FILTER_REJECT;
      return NodeFilter.FILTER_ACCEPT;
    }
  });
  while (walker.nextNode()) nodes.push(walker.currentNode);
  nodes.forEach(node => {
    const next = translateSource(node.nodeValue);
    if (next !== node.nodeValue) node.nodeValue = next;
  });
  const els = root.querySelectorAll ? root.querySelectorAll('[title],[placeholder],[aria-label]') : [];
  els.forEach(el => {
    if (el.closest(I18N_SKIP)) return;
    ['title', 'placeholder', 'aria-label'].forEach(attr => {
      const value = el.getAttribute(attr);
      if (!value) return;
      const next = translateSource(value);
      if (next !== value) el.setAttribute(attr, next);
    });
  });
}
function applyLanguagePreference(pref) {
  LANG_PREF = pref || 'auto';
  try { localStorage.setItem('svc-lang', LANG_PREF); } catch (e) {}
  location.reload();
}
let _i18nPending = false;
function initI18nDom() {
  localizeDom(document.body);
  if (CURRENT_LANG === I18N_DEFAULT) return;
  new MutationObserver(() => {
    if (_i18nPending) return;
    _i18nPending = true;
    requestAnimationFrame(() => { _i18nPending = false; localizeDom(document.body); });
  }).observe(document.documentElement, {childList: true, subtree: true});
}
// 真实浏览器始终携带 clientId；无 clientId 的脚本请求由服务端按匿名只读处理
const CLIENT_ID = (function () {
  let cid = '';
  try {
    const m = document.cookie.match(/(?:^|;\s*)svc_client=([^;]+)/);
    if (m) cid = decodeURIComponent(m[1]);
  } catch (e) {}
  if (!/^[A-Za-z0-9_-]{6,64}$/.test(cid)) {
    try { cid = localStorage.getItem('svc-client-id') || ''; } catch (e) {}
  }
  if (!/^[A-Za-z0-9_-]{6,64}$/.test(cid)) {
    cid = ('cl_' + Math.random().toString(36).slice(2) + Date.now().toString(36))
      .replace(/[^A-Za-z0-9_-]/g, '').slice(0, 48);
    try { localStorage.setItem('svc-client-id', cid); } catch (e) {}
  }
  return cid;
})();
const nativeFetch = window.fetch.bind(window);
window.fetch = function (input, init) {
  init = init || {};
  try {
    const headers = new Headers(init.headers || {});
    if (CLIENT_ID) headers.set('X-Client-Id', CLIENT_ID);
    if (CURRENT_LANG) headers.set('X-Svc-Lang', CURRENT_LANG);
    // P0-2：写请求回传 CSRF token（double-submit cookie），供统一写入准入校验。
    const method = String(init.method || (input && input.method) || 'GET').toUpperCase();
    if (method !== 'GET' && method !== 'HEAD' && method !== 'OPTIONS') {
      headers.set('X-Svc-Confirm', '1');
      const m = document.cookie.match(/(?:^|;\s*)svc_csrf=([^;]+)/);
      if (m) headers.set('X-Svc-CSRF', decodeURIComponent(m[1]));
    }
    init.headers = headers;
  } catch (e) {}
  return nativeFetch(input, init);
};
const $ = (id) => document.getElementById(id);
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c =>
    ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function dot(sts) { return '<span class="dot dot-' + sts + '"></span>'; }

function toneColor(t) { return 'color:var(--c-text-' + (t || 0) + ',var(--c-' + (t || 0) + '))'; }
// 用色模式：gradient=低→中→高平滑过渡（默认），level=按档位取三色，tone=直接用字段 tone 色
const PCT_LEVELS = ['low', 'mid', 'high'];
function pctLevel(pct, th) {
  const v = Math.max(0, Math.min(100, Number(pct) || 0));
  let warn = 50, bad = 80;
  if (th && typeof th === 'object') {
    const w = Number(th.warn), b = Number(th.bad);
    if (isFinite(w)) warn = w;
    if (isFinite(b)) bad = b;
  }
  return v >= bad ? 2 : (v >= warn ? 1 : 0);
}
// 用主题变量 --xxx-low/mid/high 做平滑插值，颜色完全由主题控制
function pctMix(pct, prefix) {
  const v = Math.max(0, Math.min(100, Number(pct) || 0));
  if (v <= 50) {
    const keep = 100 - Math.round(v / 50 * 100);
    return 'color-mix(in srgb, var(' + prefix + '-low) ' + keep + '%, var(' + prefix + '-mid))';
  }
  const keep = Math.round((v - 50) / 50 * 100);
  return 'color-mix(in srgb, var(' + prefix + '-high) ' + keep + '%, var(' + prefix + '-mid))';
}
function pctColor(pct, mode, prefix, tone, th) {
  prefix = prefix || '--bar';
  mode = mode || 'gradient';
  if (mode === 'level' || mode === 'tone') {
    const lv = mode === 'tone' ? Math.max(0, Math.min(2, Number(tone) || 0)) : pctLevel(pct, th);
    return 'var(' + prefix + '-' + PCT_LEVELS[lv] + ', var(--c-' + lv + '))';
  }
  return pctMix(pct, prefix);
}
function meterHtml(pct, mode, tone, th) {
  const v = Math.max(0, Math.min(100, Number(pct) || 0));
  return '<div class="meter"><i style="width:' + v + '%;background:var(--bar-low);background:' +
    pctColor(v, mode, '--bar', tone, th) + '"></i></div>';
}
function ringHtml(f, key, idx) {
  const pct = Math.max(0, Math.min(100, Number(f.bar) || 0));
  const unit = f.unit ? '<span class="ring-unit">' + esc(f.unit) + '</span>' : '';
  const path = 'M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831';
  const noTrack = f.ringTrack === false ? ' no-track' : '';
  const big = f.ringSize === 'lg' ? ' ring-lg' : (f.ringSize === 'sm' ? ' ring-sm' : '');
  const rk = String(key == null ? '' : key) + '|' + idx;
  const raw = String(f.value == null ? '' : f.value).trim();
  const num = /^-?\d+(\.\d+)?$/.test(raw) ? raw : '';
  const dec = num && num.indexOf('.') >= 0 ? num.split('.')[1].length : 0;
  const gid = 'ring-g' + (++ringSeq);
  const numAttr = num ? ' data-num="' + esc(num) + '" data-dec="' + dec + '"' : '';
  const mode = f.colorMode || 'gradient';
  const tone = Number(f.tone) || 0;
  const th = f.threshold && typeof f.threshold === 'object' ? f.threshold : null;
  const thAttr = th ? ' data-th="' + esc(JSON.stringify(th)) + '"' : '';
  const color = pctColor(pct, mode, '--ring', tone, th);
  return '<div class="ring-item' + big + '">' +
    '<div class="ring-wrap' + noTrack + big + '" data-rk="' + esc(rk) + '" data-pct="' + pct + '"' +
      ' data-cmode="' + esc(mode) + '" data-tone="' + tone + '"' + thAttr + numAttr +
      ' style="--ring-color:' + esc(color) + '">' +
      '<svg class="ring-svg" viewBox="0 0 36 36">' +
        '<defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="1" y2="1">' +
          '<stop offset="0" style="stop-color:var(--ring-color);' +
            'stop-color:color-mix(in srgb, var(--ring-color) 76%, #fff)"></stop>' +
          '<stop offset="1" style="stop-color:var(--ring-color);' +
            'stop-color:color-mix(in srgb, var(--ring-color) 82%, #000)"></stop>' +
        '</linearGradient></defs>' +
        '<path class="ring-bg" style="stroke:var(--ring-track)" d="' + path + '"></path>' +
        '<path class="ring-val" style="stroke:url(#' + gid + ')" stroke-dasharray="' + pct + ', 100" d="' + path + '"></path>' +
      '</svg>' +
      '<div class="ring-data"><b class="ring-num">' + esc(f.value) + '</b>' + unit + '</div>' +
    '</div><span class="ring-label">' + esc(f.label) + '</span></div>';
}
let ringSeq = 0;
function captureRings() {
  const m = {};
  document.querySelectorAll('.ring-wrap[data-rk]').forEach(w => {
    m[w.dataset.rk] = { pct: Number(w.dataset.pct) || 0,
                        num: w.hasAttribute('data-num') ? Number(w.dataset.num) : NaN };
  });
  return m;
}
// 刷新后从旧值平滑过渡到新值；数值文本与圆环同步补间，避免硬跳
function animateRings(prev) {
  document.querySelectorAll('.ring-wrap[data-rk]').forEach(w => {
    const val = w.querySelector('.ring-val');
    if (!val) return;
    const to = Number(w.dataset.pct) || 0;
    const old = prev[w.dataset.rk];
    const from = old ? old.pct : 0;
    const numEl = w.querySelector('.ring-num');
    const hasNum = w.hasAttribute('data-num');
    const toNum = hasNum ? Number(w.dataset.num) : NaN;
    const dec = Number(w.dataset.dec) || 0;
    const fromNum = hasNum ? (old && !isNaN(old.num) ? old.num : 0) : NaN;
    const mode = w.dataset.cmode || 'gradient';
    const tone = Number(w.dataset.tone) || 0;
    let th = null;
    if (w.dataset.th) { try { th = JSON.parse(w.dataset.th); } catch (e) {} }
    const applyPct = p => {
      val.setAttribute('stroke-dasharray', p.toFixed(2) + ', 100');
      val.style.opacity = p < 0.4 ? '0' : '';
      w.style.setProperty('--ring-color', pctColor(p, mode, '--ring', tone, th));
    };
    const applyNum = n => { if (numEl && hasNum) numEl.textContent = n.toFixed(dec); };
    if (Math.abs(to - from) < 0.05) { applyPct(to); applyNum(toNum); return; }
    applyPct(from); applyNum(fromNum);
    const t0 = performance.now(), dur = 620;
    const step = now => {
      const t = Math.min(1, (now - t0) / dur);
      const e = 1 - Math.pow(1 - t, 3);
      applyPct(from + (to - from) * e);
      applyNum(fromNum + (toNum - fromNum) * e);
      if (t < 1) requestAnimationFrame(step);
      else { applyPct(to); applyNum(toNum); }
    };
    requestAnimationFrame(step);
  });
}
function tableBlockHtml(t, p) {
  let filtered = t.rows;
  const hasKeys = t.rows.some(r => r.key != null);
  if (p.targets && Array.isArray(p.targets.selected) && hasKeys) {
    const picked = new Set(p.targets.selected.map(String));
    filtered = t.rows.filter(r => picked.has(String(r.key)));
  }
  const maxRows = Number(t.maxRows) || 0;
  const rows = maxRows > 0 ? filtered.slice(0, maxRows) : filtered;
  const cols = t.columns.map(c => {
    const w = c.width ? String(c.width).replace(/[^0-9a-zA-Z.%]/g, '') : '';
    return w ? '<col style="width:' + w + '">' : '<col>';
  }).join('');
  let h = '<div class="table-block">';
  if (t.title) h += '<div class="table-title">' + esc(t.title) + '</div>';
  h += '<table' + (t.compact ? ' class="dense"' : '') + '><colgroup>' + cols +
    '</colgroup><thead><tr>' + t.columns.map(c =>
    '<th' + (c.num ? ' class="num"' : '') + '>' + esc(c.label) + '</th>').join('') + '</tr></thead><tbody>';
  for (const row of rows) {
    h += '<tr>' + t.columns.map((c, i) => {
      const cell = row.cells[i] || {};
      const color = cell.tone ? ' style="' + toneColor(cell.tone) + '"' : '';
      return '<td' + (c.num ? ' class="num"' : '') + '>' +
        (c.dot ? dot(cell.tone || 0) : '') + '<span' + color + '>' + esc(cell.value) + '</span></td>';
    }).join('') + '</tr>';
  }
  h += '</tbody></table>';
  if (p.targets && Array.isArray(p.targets.selected) && hasKeys && !filtered.length) {
    h += '<div class="table-more">未选择显示目标，可在卡片设置中勾选</div>';
  } else if (rows.length < filtered.length) {
    h += '<div class="table-more">另有 ' + (filtered.length - rows.length) + ' 项未显示</div>';
  }
  return h + '</div>';
}
function panel(p, q) {
  const title = p.title || p.label || p.name;
  if (q && !String(title).toLowerCase().includes(q)) return '';
  const sts = p.online ? 0 : 2;
  const key = p.instanceId || p.name;
  const lo = layout[key] || {};
  let body = '';
  const fs = p.fields || [];
  if (fs.length) {
    const kvCls = p.layout === 'tiles' ? ' tiles' : (p.layout === 'inline' ? ' inline' : '');
    body += '<div class="kv' + kvCls + '">';
    for (let fi = 0; fi < fs.length; fi++) {
      const f = fs[fi];
      const ind = f.indicator || (f.bar != null ? 'bar' : 'none');
      if (ind === 'ring' && f.bar != null) { body += ringHtml(f, key, fi); continue; }
      const col = f.tone ? ' style="' + toneColor(f.tone) + '"' : '';
      const unit = f.unit ? '<span class="unit">' + esc(f.unit) + '</span>' : '';
      const dotHtml = f.dot ? dot(f.tone || 0) : '';
      const badCls = f.tone === 2 ? ' is-bad' : '';
      let meter = '';
      if (ind === 'bar' && f.bar != null) meter = meterHtml(f.bar, f.colorMode, f.tone, f.threshold);
      body += '<div class="' + badCls + '">' + dotHtml + '<span>' + esc(f.label) + '</span><b' + col + '>' + esc(f.value) + unit + '</b>' + meter + '</div>';
    }
    body += '</div>';
  }
  const tableList = Array.isArray(p.tables) && p.tables.length
    ? p.tables : (p.table ? [p.table] : []);
  for (const t of tableList) body += tableBlockHtml(t, p);
  if (p.subline && p.subline.length) {
    body += '<div class="subline">' + p.subline.map(s => '<span>' + esc(s) + '</span>').join('') + '</div>';
  }
  if (p.error) body += '<div class="err">' + esc(p.error) + '</div>';
  const collapsed = lo.collapsed ? ' collapsed' : '';
  const full = p.full && !lo.width && !lo.height ? ' full-card' : '';
  const css = [];
  if (p.color) css.push('--card-color:' + p.color);
  if (lo.width) css.push('width:' + Number(lo.width) + 'px');
  if (lo.height) css.push('height:' + Number(lo.height) + 'px');
  const alignVars = {
    left:   ['--card-justify:flex-start','--card-items:flex-start','--card-text:left','--card-text-tiles:left','--card-tiles-justify:start'],
    center: ['--card-justify:center','--card-items:center','--card-text:center','--card-text-tiles:center','--card-tiles-justify:center'],
    right:  ['--card-justify:flex-end','--card-items:flex-end','--card-text:right','--card-text-tiles:right','--card-tiles-justify:end']
  };
  if (alignVars[lo.align]) css.push(...alignVars[lo.align]);
  let metricHead = false;
  const hf = fs.find(f => f.headColor && f.bar != null);
  if (hf) {
    const v = Math.max(0, Math.min(100, Number(hf.bar) || 0));
    css.push('--head-color:' + pctColor(v, hf.colorMode, '--bar', hf.tone, hf.threshold));
    css.push('--head-soft:color-mix(in srgb, var(--head-color) 15%, var(--card))');
    css.push('--head-tag-fg:color-mix(in srgb, var(--head-color) 72%, var(--text-main))');
    metricHead = true;
  }
  const style = css.length ? ' style="' + css.join(';') + '"' : '';
  const orderKey = String(key);
  const picked = Array.isArray(lo.peekFields) ? lo.peekFields : [];
  let peek = '';
  if (picked.length) {
    const chosen = fs.filter(f => picked.indexOf(f.label) >= 0);
    peek = '<div class="card-peek">' + (chosen.length ? chosen.map(f =>
      '<span class="pk"><b>' + esc(f.label) + '</b>' + esc(f.value) +
      (f.unit ? esc(f.unit) : '') + '</span>').join('') : '<span class="pk">常驻字段暂无数据</span>') + '</div>';
  } else if (fs.length) {
    const txt = fs.map(f => '<span class="pk"><b>' + esc(f.label) + '</b>' + esc(f.value) +
      (f.unit ? esc(f.unit) : '') + '</span>').join('<span class="pk-sep">·</span>');
    peek = '<div class="card-peek ticker"><span class="tick-inner"><span class="tick-seg">' + txt +
      '</span><span class="tick-seg">' + txt + '</span></span></div>';
  }
  return '<div class="card cs-' + sts + collapsed + full + (metricHead ? ' metric-head' : '') +
    '" data-key="' + esc(key) +
    '" data-order="' + esc(orderKey) + '"' + style + '>' +
    '<div class="card-head" data-fold="' + esc(key) + '"><span><span class="grip" draggable="true" ' +
    'data-drag="' + esc(orderKey) + '" title="按住拖动排序">⠿</span>' + esc(title) +
    ' <span class="fold">▼</span></span>' +
    '<span class="head-tools"><span class="st">' + ['NORMAL','WARN','ERROR'][sts] + '</span>' +
    '<button class="card-menu" data-cardmenu="' + esc(orderKey) + '" title="更多操作">⋯</button>' +
    '</span></div>' +
    peek +
    '<div class="card-body">' + body + '</div><div class="resize" data-resize="' + esc(key) +
    '" title="' + (layoutMode === 'masonry' ? '上下拖改占行，左右拖改占列，双击复位' : '拖动改宽高，双击复位') +
    '"><span class="cols-tip"></span></div></div>';
}
let showBadOnly = false, pendingBadReload = false;
let _loading = false;
async function load(force) {
  if (_loading) return;
  _loading = true;
  try {
    const hard = force === true;
    const d = hard
      ? await (await fetch('/api/refresh', {method:'POST',
          headers:{'Content-Type':'application/json'}, body:'{}'})).json()
      : await (await fetch('/api/status', {cache:'no-store'})).json();
    const ps = d.plugins || [];
    statusMap = {};
    ps.forEach(p => { statusMap[String(p.instanceId || p.name)] = p; });
    pluginOrder = ps.map(p => String(p.instanceId || p.name));
    $('tag-time').querySelector('span').textContent = new Date().toLocaleTimeString(
      CURRENT_LANG === 'zh-CN' ? 'zh-CN' : CURRENT_LANG);
    const badList = ps.filter(p => !p.online || p.error);
    const bad = badList.length;
    $('tag-ok').querySelector('span').textContent = (ps.length - bad) + '/' + ps.length;
    $('tag-bad').querySelector('span').textContent = bad;
    $('tag-bad').className = 'tag ' + (bad ? 'bad' : 'ok') + (showBadOnly ? ' active' : '');
    const q = $('q').value.trim().toLowerCase();
    const visible = showBadOnly ? badList : ps;
    const cardsHtml = visible.map(p => panel(p, q)).join('');
    let emptyHtml = '';
    if (!cardsHtml) {
      const emptyText = !ps.length ? '无监控项'
        : (showBadOnly ? (bad ? '没有匹配的异常卡片' : '当前无异常卡片')
                       : '没有匹配的卡片');
      emptyHtml = '<div class="card empty-card"><div class="card-head">' + emptyText + '</div>' +
        (!ps.length ? '<div class="err">请在插件管理里启用或新增插件</div>' : '') + '</div>';
    }
    const prevRingValues = captureRings();
    closeCardMenu();
    $('board').innerHTML = cardsHtml || emptyHtml;
    $('footer').textContent = 'SERVICE MONITOR · ' + ps.length + ' ITEMS · DECLARATIVE PLUGINS';
    applyLayout();
    bindCardEvents();
    adjustTickers();
    animateRings(prevRingValues);
    if (cfgPopKey) {
      const b = Array.from(document.querySelectorAll('[data-cardmenu]'))
        .find(x => x.dataset.cardmenu === cfgPopKey);
      if (b) b.classList.add('active'); else closeCfgPop();
    }
  } catch (e) { $('footer').textContent = '读取失败：' + e.message; }
  finally {
    _loading = false;
    if (pendingBadReload) { pendingBadReload = false; load(); }
  }
}
function adjustTickers() {
  document.querySelectorAll('.card-peek.ticker').forEach(t => {
    const inner = t.querySelector('.tick-inner');
    if (!inner) return;
    const segs = inner.querySelectorAll('.tick-seg');
    if (segs.length < 2) return;
    const probe = segs[0].cloneNode(true);
    probe.style.cssText = 'position:absolute;visibility:hidden;white-space:nowrap;pointer-events:none;';
    t.appendChild(probe);
    const need = probe.getBoundingClientRect().width;
    probe.remove();
    const fits = need <= t.clientWidth + 1;
    segs[1].style.display = fits ? 'none' : '';
    inner.style.animation = fits ? 'none' : '';
    inner.style.gap = fits ? '0' : '';
  });
}
function schedule() {
  if (timer) clearInterval(timer);
  if ($('auto').checked) timer = setInterval(load, Number($('interval').value));
}

/* ---------- 主题本地、布局/方案服务端 ---------- */
let layout = {}, profiles = {}, schemes = [], currentScheme = null, schemeVersion = 0, savedLayout = {};
let currentProfile = '默认', pluginOrder = [], autoAlign = false, layoutMode = 'tidy';
let statusMap = {};
let relayoutTimer = null;
// 局域网 token：?t= 仅作一次性引导，读完立刻抹掉地址栏参数并换取 HttpOnly Cookie
let accessToken = '';
try {
  const _u = new URL(location.href);
  const _t = _u.searchParams.get('t');
  if (_t) {
    accessToken = _t;
    localStorage.setItem('svc-access-token', _t);
    _u.searchParams.delete('t');
    history.replaceState(null, '', _u.pathname + _u.search + _u.hash);
    // 让服务端种下 HttpOnly Cookie，之后导航与刷新都不再需要 ?t=
    fetch('/api/auth/verify', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({token:_t})}).catch(()=>{});
  } else {
    accessToken = localStorage.getItem('svc-access-token') || '';
  }
} catch (e) {}
function syncGuideLink() {
  const a = document.getElementById('plugin-guide-link');
  if (a) a.href = '/plugin-guide';
}
syncGuideLink();
const _rawFetch = window.fetch.bind(window);
window.fetch = function(input, init) {
  const url = typeof input === 'string' ? input : (input && input.url) || '';
  if (url.indexOf('/api/') >= 0 && accessToken) {
    init = init || {};
    const h = new Headers(init.headers || (typeof input !== 'string' ? input.headers : {}));
    if (!h.has('X-Access-Token')) h.set('X-Access-Token', accessToken);
    init.headers = h;
  }
  return _rawFetch(input, init).then(res => {
    if (res.status === 403 && location.pathname !== '/login') {
      localStorage.removeItem('svc-access-token');
      location.href = '/login';
    }
    return res;
  });
};
let LAN_ACCESS = false, REQUIRE_TOKEN = true, REMOTE_EDITS_ALLOWED = false, IS_LOCAL = true;
let ALLOW_LAN_RESTART = false, restarting = false, restartTimer = null, restartDeadline = 0, restartTries = 0, stopping = false;
let HAS_PASSWORD = false;
let pwAutoPrompted = false;  // 本机自动弹「设置访问密码」每会话只提醒一次
const REMOTE_BLOCK_TIP = t('远程更新已禁用，请在本机开启「允许远程修改插件和模板」');
const PW_BLOCK_TIP = t('访问密码只能在本机修改');
/* 远程且未开启远程写入时，置灰更新按钮；仍可点击，点了给出明确原因 */
function renderRemoteGuard() {
  const blocked = !IS_LOCAL && !REMOTE_EDITS_ALLOWED;
  document.querySelectorAll('[data-pupd],[data-tupd],[data-catalog-upd],[data-catalog-add],[data-theme-upd]')
    .forEach(b => {
      if (!b) return;
      b.classList.toggle('remote-blocked', blocked);
      b.setAttribute('aria-disabled', blocked ? 'true' : 'false');
      if (blocked) b.setAttribute('title', REMOTE_BLOCK_TIP);
      else b.removeAttribute('title');
    });
  const guard = document.getElementById('repo-remote-hint');
  if (guard) {
    guard.textContent = blocked ? REMOTE_BLOCK_TIP : '';
    guard.className = 'pm-hint' + (blocked ? ' warn' : '');
  }
  renderPwGuard();
}
/* 访问密码只能本机修改：远程一律置灰，与仓库页同一套交互 */
function renderPwGuard() {
  const blocked = !IS_LOCAL;
  document.querySelectorAll('[data-pw-mod]').forEach(b => {
    if (!b) return;
    b.classList.toggle('remote-blocked', blocked);
    b.setAttribute('aria-disabled', blocked ? 'true' : 'false');
    if (blocked) {
      // 记住置灰前的原始 title（可能是已翻译过的），以便恢复
      if (!b.hasAttribute('data-pw-title')) {
        b.setAttribute('data-pw-title', b.getAttribute('title') || '');
      }
      b.setAttribute('title', PW_BLOCK_TIP);
      b.setAttribute('data-block-tip', PW_BLOCK_TIP);
    } else if (b.hasAttribute('data-pw-title')) {
      b.setAttribute('title', b.getAttribute('data-pw-title'));
      b.removeAttribute('data-pw-title');
      b.removeAttribute('data-block-tip');
    }
  });
}
document.addEventListener('click', e => {
  const b = e.target && e.target.closest ? e.target.closest('.remote-blocked') : null;
  if (!b) return;
  e.preventDefault();
  e.stopPropagation();
  pmMsg(b.getAttribute('data-block-tip') || REMOTE_BLOCK_TIP, 'bad');
}, true);
function syncLanRestartUI() {
  const el = document.getElementById('allow-lan-restart');
  const row = document.getElementById('allow-lan-restart-row');
  const hint = document.getElementById('allow-lan-restart-hint');
  const btn = document.getElementById('svc-restart');
  const settingBlocked = !IS_LOCAL;
  const restartBlocked = !IS_LOCAL && (!LAN_ACCESS || !ALLOW_LAN_RESTART);
  if (el) {
    el.disabled = settingBlocked;
    el.setAttribute('aria-disabled', settingBlocked ? 'true' : 'false');
    if (ALLOW_LAN_RESTART !== undefined) el.checked = !!ALLOW_LAN_RESTART;
  }
  if (row) row.classList.toggle('opt-disabled', settingBlocked);
  if (hint) {
    hint.textContent = !IS_LOCAL
      ? (restartBlocked
          ? '远程重启已禁用：需本机开启「允许局域网访问」与「允许局域网/手机端重启服务」。'
          : '已允许远程重启：仍需访问密码与二次确认。')
      : (ALLOW_LAN_RESTART
          ? '本机可重启；局域网/手机端重启已开启（仍需密码与二次确认）。'
          : '本机可重启；如需局域网/手机端重启，请开启「允许局域网访问」并勾选此选项。');
    hint.className = 'pm-hint' + (restartBlocked ? ' warn' : '');
  }
  if (btn) {
    btn.disabled = restartBlocked || restarting;
    btn.classList.toggle('remote-blocked', restartBlocked);
    if (restartBlocked) {
      btn.setAttribute('title', '远程重启已禁用：需本机开启「允许局域网访问」与「允许局域网/手机端重启服务」');
    } else {
      btn.removeAttribute('title');
    }
  }
  const stopBtn = document.getElementById('svc-stop');
  if (stopBtn) {
    stopBtn.disabled = restartBlocked || stopping;
    stopBtn.classList.toggle('remote-blocked', restartBlocked);
    if (restartBlocked) stopBtn.setAttribute('title', '远程停止已禁用：需本机开启「允许局域网访问」与「允许局域网/手机端重启服务」');
    else stopBtn.removeAttribute('title');
  }
}
function svcRestartModeText() {
  return (ALLOW_LAN_RESTART && LAN_ACCESS)
    ? '当前设置：允许局域网/手机端重启（仍需密码与二次确认）'
    : '当前设置：仅本机可重启服务';
}
function updateRestartGo() {
  const go = document.getElementById('svc-restart-go');
  const needPwd = !IS_LOCAL;
  const ok = !!((document.getElementById('svc-restart-confirm') || {}).checked)
          && (!needPwd || !!(((document.getElementById('svc-restart-pwd') || {}).value || '').trim()));
  if (go) go.disabled = !ok;
}
function openRestartDialog() {
  const mask = document.getElementById('svc-restart-mask');
  if (!mask) return;
  const c = document.getElementById('svc-restart-confirm');
  const p = document.getElementById('svc-restart-pwd');
  const e = document.getElementById('svc-restart-err');
  const m = document.getElementById('svc-restart-mode');
  if (c) c.checked = false;
  if (p) p.value = '';
  if (e) e.textContent = '';
  if (m) m.textContent = svcRestartModeText();
  const prow = document.getElementById('svc-restart-pwd-row');
  if (prow) prow.style.display = IS_LOCAL ? 'none' : '';
  updateRestartGo();
  mask.style.display = 'flex';
  setTimeout(() => { try { if (p) p.focus(); } catch (err) {} }, 60);
}
function closeRestartDialog() {
  const mask = document.getElementById('svc-restart-mask');
  if (mask) mask.style.display = 'none';
}
function setRestartBusy(on, text) {
  const btn = document.getElementById('svc-restart');
  const hint = document.getElementById('svc-restart-hint');
  restarting = !!on;
  if (btn) {
    btn.disabled = !!on;
    btn.textContent = on ? '重启中…' : '重启服务';
  }
  if (hint && text) hint.textContent = text;
  if (!on) syncLanRestartUI();
}
async function verifyRestartPassword(pwd) {
  if (!HAS_PASSWORD) return true;
  try {
    const r = await fetch('/api/auth/verify', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({password:pwd})});
    const d = await r.json();
    return !!(d && d.ok);
  } catch (e) { return false; }
}
function stopRestartWatch() {
  if (restartTimer) { clearInterval(restartTimer); restartTimer = null; }
}
function tickRestart() {
  if (!restarting) return;
  const left = Math.max(0, Math.ceil((restartDeadline - Date.now()) / 1000));
  const hint = document.getElementById('svc-restart-hint');
  if (hint) hint.textContent = '正在停止旧进程并重新拉起（全程无窗口，剩余 ' + left + ' 秒）';
  if (Date.now() >= restartDeadline) {
    stopRestartWatch();
    restartTries++;
    setRestartBusy(false, '重启超时，请检查 logs/restart-*.log，服务可能未能拉起；必要时在服务器上双击 start-secure.bat');
    pmMsg('重启超时，请检查 logs/restart-*.log', 'bad');
    return;
  }
  fetch('/api/status', {cache:'no-store'}).then(async r => {
    if (!r.ok || !restarting) return;
    await r.json();
    if (!restarting) return;
    stopRestartWatch();
    setRestartBusy(false, '服务已重启成功，正在刷新页面…');
    pmMsg('服务已重启成功', 'ok');
    setTimeout(() => { try { location.reload(); } catch (e) {} }, 900);
  }).catch(() => {});
}
async function confirmRestart() {
  if (restartTries >= 3) { pmMsg('已连续 3 次重启失败，请人工检查 logs/restart-*.log', 'bad'); return; }
  const pwd = (document.getElementById('svc-restart-pwd') || {}).value || '';
  const err = document.getElementById('svc-restart-err');
  if (!((document.getElementById('svc-restart-confirm') || {}).checked)) { if (err) err.textContent = '请先勾选风险确认'; return; }
  if (!IS_LOCAL && !(await verifyRestartPassword(pwd))) { if (err) err.textContent = '访问密码不正确'; return; }
  closeRestartDialog();
  setRestartBusy(true, '正在停止旧进程并重新拉起（全程无窗口）');
  try {
    const r = await fetch('/api/service/restart', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({reason:'manual'})});
    const d = await r.json();
    if (!d || !d.ok) {
      const msg = (d && (d.error || d.msg)) || '重启请求被拒绝';
      setRestartBusy(false, msg);
      pmMsg(msg, 'bad');
      return;
    }
    restartDeadline = Date.now() + 60000;
    restartTimer = setInterval(tickRestart, 1000);
    tickRestart();
  } catch (e) {
    setRestartBusy(false, '重启请求未能发出：' + e.message);
  }
}

function updateStopGo() {
  const go = document.getElementById('svc-stop-go');
  const needPwd = !IS_LOCAL;
  const ok = !!((document.getElementById('svc-stop-confirm') || {}).checked)
          && (!needPwd || !!(((document.getElementById('svc-stop-pwd') || {}).value || '').trim()));
  if (go) go.disabled = !ok;
}
function openStopDialog() {
  const mask = document.getElementById('svc-stop-mask');
  if (!mask) return;
  const c = document.getElementById('svc-stop-confirm');
  const p = document.getElementById('svc-stop-pwd');
  const e = document.getElementById('svc-stop-err');
  const prow = document.getElementById('svc-stop-pwd-row');
  if (c) c.checked = false;
  if (p) p.value = '';
  if (e) e.textContent = '';
  if (prow) prow.style.display = IS_LOCAL ? 'none' : '';
  updateStopGo();
  mask.style.display = 'flex';
  setTimeout(() => { try { if (p) p.focus(); } catch (err) {} }, 60);
}
function closeStopDialog() {
  const mask = document.getElementById('svc-stop-mask');
  if (mask) mask.style.display = 'none';
}
async function confirmStop() {
  const err = document.getElementById('svc-stop-err');
  if (!((document.getElementById('svc-stop-confirm') || {}).checked)) { if (err) err.textContent = '请先勾选影响确认'; return; }
  const pwd = (document.getElementById('svc-stop-pwd') || {}).value || '';
  if (!IS_LOCAL && !(await verifyRestartPassword(pwd))) { if (err) err.textContent = '访问密码不正确'; return; }
  closeStopDialog();
  stopping = true;
  const btn = document.getElementById('svc-stop');
  if (btn) { btn.disabled = true; btn.textContent = '停止中…'; }
  try {
    const body = IS_LOCAL ? {} : {password: pwd};
    const r = await fetch('/api/service/stop', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const d = await r.json();
    if (!d || !d.ok) {
      stopping = false;
      if (btn) { btn.disabled = false; btn.textContent = '停止服务'; }
      const msg = (d && (d.error || d.msg)) || '停止请求被拒绝';
      pmMsg(msg, 'bad');
      return;
    }
    const hint = document.getElementById('svc-restart-hint');
    if (hint) hint.textContent = '服务已停止；重新启动请在服务器上双击 start-secure.bat';
    pmMsg('停止命令已发出，服务即将退出', 'ok');
  } catch (e) {
    stopping = false;
    if (btn) { btn.disabled = false; btn.textContent = '停止服务'; }
    pmMsg('停止请求未能发出：' + e.message, 'bad');
  }
}

function applySecurityUI(s) {
  const la = document.getElementById('lan-access');
  const rt = document.getElementById('require-token');
  const rp = document.getElementById('remote-plugin-edits');
  const ac = document.getElementById('allow-local-arbitrary-commands');
  LAN_ACCESS = !!s.lanAccess;
  if (s.allowLanRestart !== undefined) ALLOW_LAN_RESTART = !!s.allowLanRestart;
  REQUIRE_TOKEN = s.requireToken !== false;
  REMOTE_EDITS_ALLOWED = !!s.allowRemotePluginEdits;
  if (ac) ac.checked = !!s.allowLocalArbitraryCommands;
  if (s.isLocal !== undefined) IS_LOCAL = !!s.isLocal;
  if (s.hasPassword !== undefined) HAS_PASSWORD = !!s.hasPassword;
  if (la) la.checked = LAN_ACCESS;
  if (rt) rt.checked = REQUIRE_TOKEN;
  if (rp) rp.checked = REMOTE_EDITS_ALLOWED;
  const hint = document.getElementById('sec-hint');
  if (hint) hint.textContent = LAN_ACCESS
    ? (REQUIRE_TOKEN ? '局域网已开启，访问需在登录页输入访问密码' : '局域网已开启，无需密码（任意局域网设备可改配置）')
    : '仅本机可访问';
  if (rp) rp.title = REMOTE_EDITS_ALLOWED
    ? '关闭可防止远程设备写入命令或更新插件'
    : '仅本机可改；开启后远程设备可写命令和插件';
  // 访问身份提示 + 远程写入是否被禁用
  const who = document.getElementById('sec-who');
  if (who) {
    who.textContent = IS_LOCAL
      ? '当前访问：本机（可修改全部安全设置）'
      : '当前访问：远程设备（安全设置只能在本机修改）';
  }
  const remote = document.getElementById('sec-remote-hint');
  if (remote) {
    remote.textContent = REMOTE_EDITS_ALLOWED
      ? '远程写入已开启：远程设备可更新插件与主题。'
      : '远程写入已关闭：远程设备无法更新插件与主题。可在本机开启「允许远程修改插件和模板」。';
    remote.className = 'pm-hint' + (REMOTE_EDITS_ALLOWED ? '' : ' warn');
  }
  // 访问密码状态：只回「是否已设置」，原文永不回传
  const pw = document.getElementById('pw-status');
  if (pw) {
    const has = !!s.hasPassword;
    pw.textContent = has ? t('密码已设置') : t('未设置密码');
    pw.className = 'pm-hint' + (has ? '' : ' warn');
  }
  renderRemoteGuard();
  syncLanRestartUI();
}
async function saveSecurity() {
  const lrEl = document.getElementById('allow-lan-restart');
  const acEl = document.getElementById('allow-local-arbitrary-commands');
  const patch = {
    lanAccess: document.getElementById('lan-access').checked,
    requireToken: document.getElementById('require-token').checked,
    allowRemotePluginEdits: document.getElementById('remote-plugin-edits').checked,
    allowLocalArbitraryCommands: !!(acEl || {}).checked,
    allowLanRestart: !!(lrEl || {}).checked
  };
  const before = {
    lanAccess: LAN_ACCESS, requireToken: REQUIRE_TOKEN,
    allowRemotePluginEdits: REMOTE_EDITS_ALLOWED,
    allowLocalArbitraryCommands: !!(acEl || {}).checked,
    allowLanRestart: ALLOW_LAN_RESTART
  };
  const r = await saveSettings(patch);
  if (r.ok) {
    applySecurityUI({lanAccess:patch.lanAccess, requireToken:patch.requireToken,
                     allowRemotePluginEdits:patch.allowRemotePluginEdits,
                     allowLocalArbitraryCommands:patch.allowLocalArbitraryCommands,
                     allowLanRestart:patch.allowLanRestart,
                     hasPassword: HAS_PASSWORD});
    pmMsg('安全设置已保存', 'ok');
    // 开启「访问需要密码」但还没设密码：本机直接弹设置弹窗
    if (patch.requireToken && !HAS_PASSWORD && IS_LOCAL) {
      pwAutoPrompted = true;
      openPwDialog();
    }
  } else {
    // 保存失败：把复选框回滚到真实状态，避免界面与服务端不一致
    applySecurityUI(Object.assign({hasPassword: HAS_PASSWORD}, before));
    pmMsg(r.msg || r.error || '安全设置保存失败（只能在本机修改）', 'bad');
  }
  return r;
}
async function saveSettings(patch) {
  try {
    return await (await fetch('/api/settings', {method:'POST',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify(patch)})).json();
  } catch (e) { return {ok:false, msg:e.message}; }
}
// 主题定义由服务端从 config/themes/*.json 注入，前端只负责选择与本地记忆
const THEME_CFG = window.__THEME_CFG__ || {};
const THEME_NAMES = THEME_CFG.names || {};
function themeLocalName(id, fallback) {
  const byLang = THEME_NAMES[CURRENT_LANG] || THEME_NAMES[I18N_DEFAULT] || {};
  return byLang[id] || fallback || id;
}
const THEMES = Array.isArray(THEME_CFG.themes) && THEME_CFG.themes.length
  ? THEME_CFG.themes.map(v => [String(v[0]), themeLocalName(String(v[0]), String(v[1] || v[0])), v[2]])
  : [['ink', themeLocalName('ink', '墨黑'), 0.85]];
let DEFAULT_THEME = THEMES.some(v => v[0] === THEME_CFG.default) ? THEME_CFG.default : THEMES[0][0];
function themeName(t) { const x = THEMES.find(v => v[0] === t); return x ? x[1] : t; }
function themeFontScale(t) {
  const x = THEMES.find(v => v[0] === t);
  const v = (x && x[2] != null) ? x[2] : THEME_CFG.fontScale;
  return String(v == null ? 0.85 : v);
}
function localFontScale() {
  try { return localStorage.getItem('svc-font-scale'); } catch (e) { return null; }
}
function currentTheme() { return document.body.dataset.theme || DEFAULT_THEME; }
function setTheme(t, persist) {
  if (t === 'dark') t = DEFAULT_THEME;
  if (!THEMES.some(v => v[0] === t)) t = DEFAULT_THEME;
  document.body.dataset.theme = t;
  if ($('theme-sel')) $('theme-sel').value = t;
  if ($('theme')) $('theme').textContent = '主题：' + themeName(t);
  // 没有本机字号覆盖时，字号跟随所选主题文件
  if (!localFontScale()) setFontScale('', false);
  if (persist) { try { localStorage.setItem('svc-theme', t); } catch (e) {} }
  relayoutSoon();
}
function initThemeSelect() {
  const sel = $('theme-sel');
  if (!sel) return;
  sel.innerHTML = THEMES.map(v => '<option value="' + v[0] + '">' + v[1] + '</option>').join('');
  sel.onchange = () => setTheme(sel.value, true);
}
const FONT_STACKS = {
  '': '',
  yahei: "'Microsoft YaHei UI','Microsoft YaHei','微软雅黑','Segoe UI',Roboto,sans-serif",
  dengxian: "DengXian,'等线','Microsoft YaHei',sans-serif",
  simhei: "SimHei,'黑体','Microsoft YaHei',sans-serif",
  simsun: "SimSun,'宋体','Microsoft YaHei',serif",
  system: "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif",
  mono: "'Consolas','Cascadia Mono',ui-monospace,monospace"
};
function setFontScale(v, persist) {
  const follow = v === '' || v == null;
  const applied = follow ? themeFontScale(currentTheme()) : String(v);
  document.documentElement.style.setProperty('--font-scale', applied);
  if ($('font-scale')) $('font-scale').value = follow ? '' : applied;
  if (persist) { try { localStorage.setItem('svc-font-scale', follow ? '' : applied); } catch (e) {} }
  relayoutSoon();
}
function initFontScale() {
  // 空值表示跟随主题文件里的 fontScale；本机选择后以 localStorage 覆盖
  let v = localFontScale();
  if (v === null) v = '';
  setFontScale(v, false);
}
function setFontFamily(v, persist) {
  // 主题变量定义在 body[data-theme] 上；必须写 inline 到 body 才能覆盖，写 html 无效
  const host = document.body;
  const stack = FONT_STACKS[v] || '';
  if (stack) {
    host.style.setProperty('--font-ui', stack);
    host.style.setProperty('--font-mono', stack); // 全局切换：数值也跟随所选字体
  } else {
    host.style.removeProperty('--font-ui');
    host.style.removeProperty('--font-mono');
  }
  if ($('font-family')) $('font-family').value = v;
  if (persist) { try { localStorage.setItem('svc-font-family', v); } catch (e) {} }
  relayoutSoon();
}
function initFontFamily() {
  let v = '';
  try { v = localStorage.getItem('svc-font-family') || ''; } catch (e) {}
  setFontFamily(v, false);
}

/* ---------- 主题编辑 / 主题仓库 ---------- */
let themeList = [], themeRaw = {}, themeEditingId = '', themeIsNew = false, themeMode = 'form';
const THEME_VAR_META = {
  '--bg':['页面背景',1], '--card':['卡片背景',1], '--border':['边框',1],
  '--text-main':['主文字',1], '--text-sub':['次要文字',1],
  '--tag-bg':['标签背景',1], '--tag-border':['标签边框',1], '--bar-bg':['进度条背景',1],
  '--st-ink':['状态文字',1], '--c-0':['正常色',1], '--c-1':['警告色',1],
  '--c-2':['异常色',1], '--accent':['强调色',1], '--ring-track':['圆环轨道',1],
  '--c-text-0':['安全文字',1], '--c-text-1':['警告文字',1], '--c-text-2':['危险文字',1],
  '--bar-low':['进度条低',1], '--bar-mid':['进度条中',1], '--bar-high':['进度条高',1],
  '--ring-low':['圆环低',1], '--ring-mid':['圆环中',1], '--ring-high':['圆环高',1],
  '--card-glow':['卡片高光',1], '--shadow':['阴影',1],
  '--glow1':['光晕 1',1], '--glow2':['光晕 2',1],
  '--font-ui':['界面字体',2], '--font-mono':['等宽字体',2],
  '--head-fs':['卡片标题字号',2],
  '--card-bg':['卡片背景',3], '--card-border':['卡片边框',3],
  '--card-radius':['卡片圆角',3], '--card-padding':['卡片内边距',3],
  '--card-gap':['卡片间距',3], '--card-shadow':['卡片阴影',3],
  '--card-shadow-hover':['悬停阴影',3], '--card-hover-shift':['悬停位移',3],
  '--card-transition':['过渡动画',3], '--card-width':['卡片宽度',3],
  '--card-min-width':['最小宽度',3], '--card-collapsed-pb':['折叠底部内边距',3],
  '--card-peek-gap':['摘要间距',3], '--card-peek-pt':['摘要上内边距',3],
  '--card-peek-weight':['摘要字重',3], '--card-ticker-gap':['跑马灯间距',3],
  '--card-head-weight':['标题字重',3], '--card-head-ls':['标题字距',3],
  '--card-head-pb':['标题下内边距',3], '--card-head-gap':['标题元素间距',3],
  '--card-head-border':['标题分隔线',3], '--card-dot-size':['状态点大小',3],
  '--card-dot-gap':['状态点间距',3], '--card-accent-h':['顶部高亮高度',3],
  '--card-accent-glow':['顶部高亮光晕',3],
  '--head-l':['数值亮度',4]
};
const THEME_PREDEF = Object.keys(THEME_VAR_META);
function themeMsg(text, kind) {
  const el = $('theme-msg'); if (!el) return;
  el.textContent = text || '';
  el.className = 'pm-msg ' + (kind || '');
  cfgMsg(text, kind);
}
/* 消息可能来自插件编辑弹窗或看板配置面板，两处都要能看见 */
function cfgMsg(text, kind) {
  const el = $('cfg-msg'); if (!el) return;
  el.textContent = text || '';
  el.className = 'pm-msg cfg-msg ' + (kind || '');
}
async function apiPost(url, obj) {
  try {
    return await (await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify(obj)})).json();
  } catch (e) { return {ok:false, msg:e.message}; }
}
function themeVarGroup(k) { const m = THEME_VAR_META[k]; return m ? m[1] : 4; }
function themeVarLabel(k) { return THEME_VAR_META[k] ? THEME_VAR_META[k][0] : k; }
function themeVarRow(k, v) {
  const val = String(v == null ? '' : v);
  const isHex = /^#[0-9a-fA-F]{6}$/.test(val.trim());
  return '<div class="tv"><label title="' + esc(k) + '">' + esc(themeVarLabel(k)) + '</label>' +
    '<input type="text" data-tv="' + esc(k) + '" value="' + esc(val) + '" title="' + esc(k) + '">' +
    (isHex ? '<input type="color" data-tvc="' + esc(k) + '" value="' + esc(val) + '">' : '') + '</div>';
}
function renderThemeVars(vars) {
  const keys = Object.keys(vars || {});
  const ordered = THEME_PREDEF.filter(k => keys.indexOf(k) >= 0)
    .concat(keys.filter(k => THEME_PREDEF.indexOf(k) < 0).sort());
  const groups = {1:[], 2:[], 3:[], 4:[]};
  ordered.forEach(k => groups[themeVarGroup(k)].push(themeVarRow(k, vars[k])));
  const put = (id, arr, empty) => {
    const box = $(id); if (!box) return;
    box.innerHTML = arr.length ? arr.join('') : '<div class="pm-hint">' + empty + '</div>';
  };
  put('theme-colors', groups[1], '暂无颜色变量');
  put('theme-fonts', groups[2], '暂无字体变量');
  put('theme-cards', groups[3], '暂无卡片变量');
  put('theme-others', groups[4], '没有其他变量');
  document.querySelectorAll('#theme-form [data-tvc]').forEach(c => {
    c.oninput = () => {
      const t = document.querySelector('#theme-form [data-tv="' + c.dataset.tvc + '"]');
      if (t) t.value = c.value;
    };
  });
  document.querySelectorAll('#theme-form [data-tv]').forEach(t => {
    t.oninput = () => {
      const c = document.querySelector('#theme-form [data-tvc="' + t.dataset.tv + '"]');
      if (c && /^#[0-9a-fA-F]{6}$/.test(t.value.trim())) c.value = t.value.trim();
    };
  });
}
function addThemeVarRow() {
  const box = $('theme-others'); if (!box) return;
  if (box.querySelector('.pm-hint')) box.innerHTML = '';
  const div = document.createElement('div');
  div.className = 'tv added';
  div.innerHTML = '<input type="text" class="tv-key" placeholder="--变量名">' +
    '<input type="text" class="tv-val" placeholder="值">' +
    '<button type="button" class="tv-del" title="移除">×</button>';
  div.querySelector('.tv-del').onclick = () => div.remove();
  box.appendChild(div);
}
function collectThemeVars() {
  const out = {};
  document.querySelectorAll('#theme-form [data-tv]').forEach(inp => {
    const k = inp.dataset.tv, v = inp.value.trim();
    if (k && v !== '') out[k] = v;
  });
  document.querySelectorAll('#theme-others .tv.added').forEach(row => {
    let k = row.querySelector('.tv-key').value.trim();
    const v = row.querySelector('.tv-val').value.trim();
    if (k && !k.startsWith('--')) k = '--' + k;
    if (k && v !== '') out[k] = v;
  });
  return out;
}
function themeConfigFromForm() {
  const cfg = JSON.parse(JSON.stringify(themeRaw || {}));
  cfg.name = ($('theme-name').value || '').trim();
  cfg.fontScale = Number($('theme-font-scale').value);
  if (!isFinite(cfg.fontScale)) cfg.fontScale = 0.85;
  cfg.vars = collectThemeVars();
  if ($('theme-default').checked) cfg.default = true; else delete cfg.default;
  delete cfg.id; delete cfg._default; delete cfg._base;
  return cfg;
}
function fillThemeForm(cfg) {
  themeRaw = JSON.parse(JSON.stringify(cfg || {}));
  $('theme-name').value = cfg.name || '';
  $('theme-font-scale').value = (cfg.fontScale != null ? cfg.fontScale : 0.85);
  $('theme-default').checked = cfg.default === true;
  renderThemeVars(JSON.parse(JSON.stringify(cfg.vars || {})));
}
function renderThemeEditorSelect() {
  const sel = $('theme-edit-sel'); if (!sel) return;
  sel.innerHTML = (themeIsNew ? '<option value="">（新建主题）</option>' : '') +
    themeList.map(t => '<option value="' + esc(t.id) + '">' + esc(t.name || t.id) + '</option>').join('');
  sel.value = themeIsNew ? '' : themeEditingId;
}
function hideThemeEdit() { const m = $('theme-edit-mask'); if (m) m.classList.remove('show'); }
function openThemeEditor(id) {
  if (!themeList.length) return;
  const t = themeList.find(x => x.id === id) || themeList.find(x => x.id === currentTheme()) || themeList[0];
  themeIsNew = false;
  themeEditingId = t ? t.id : '';
  renderThemeEditorSelect();
  $('theme-id').value = themeEditingId;
  $('theme-id').disabled = !!themeEditingId;
  fillThemeForm(t || {name:'新主题', fontScale:0.85, vars:{}});
  setThemeMode('form', true);
  themeMsg('');
  $('theme-edit-title').textContent = '编辑主题 · ' + ((t && (t.name || t.id)) || '');
  if ($('theme-meta') && t) {
    $('theme-meta').textContent = '版本：' + (t.version || '未标注') + '　来源：' +
      (/^https?:\/\//i.test(t.source || '') ? '仓库' : '本地') +
      (t._hasDefault ? '　有创建默认快照' : '') + (t._hasPrevious ? '　可回滚上次更新' : '');
  }
  $('theme-edit-mask').classList.add('show');
}
function newThemeEditor() {
  const base = themeList.find(x => x.id === currentTheme()) || themeList[0] || {};
  themeIsNew = true; themeEditingId = '';
  renderThemeEditorSelect();
  $('theme-id').value = ''; $('theme-id').disabled = false;
  fillThemeForm({name:'新主题', fontScale: base.fontScale || 0.85,
    vars: JSON.parse(JSON.stringify(base.vars || {}))});
  setThemeMode('form', true);
  themeMsg('填好标识后保存即可创建新主题文件', 'ok');
  $('theme-edit-title').textContent = '新建主题';
  if ($('theme-meta')) $('theme-meta').textContent = '';
  $('theme-edit-mask').classList.add('show');
}
function setThemeMode(m, silent) {
  if (m === 'json' && !silent) {
    $('theme-json').value = JSON.stringify(themeConfigFromForm(), null, 2);
  } else if (m === 'form' && !silent) {
    try {
      const cfg = JSON.parse($('theme-json').value);
      if (!cfg || typeof cfg !== 'object' || Array.isArray(cfg)) throw new Error('必须是 JSON 对象');
      fillThemeForm(cfg);
    } catch (e) { themeMsg('JSON 解析失败：' + e.message, 'bad'); return; }
  }
  themeMode = m;
  $('theme-form').style.display = m === 'form' ? '' : 'none';
  $('theme-json-wrap').style.display = m === 'json' ? '' : 'none';
  $('theme-mode-form').classList.toggle('active', m === 'form');
  $('theme-mode-json').classList.toggle('active', m === 'json');
}
function applyThemeData(d) {
  if (!d || !Array.isArray(d.themes) || !d.themes.length) return;
  themeList = d.themes;
  DEFAULT_THEME = (d.default && themeList.some(t => t.id === d.default))
    ? d.default : (themeList[0] && themeList[0].id) || 'ink';
  THEMES.length = 0;
  themeList.forEach(t => THEMES.push([t.id, t.name || t.id, t.fontScale]));
  const st = $('theme-vars');
  if (st) {
    st.textContent = themeList.map(t => {
      const sel = t.id === DEFAULT_THEME ? ':root, body[data-theme="' + t.id + '"]'
        : 'body[data-theme="' + t.id + '"]';
      const decls = Object.keys(t.vars || {}).map(k => k + ':' + t.vars[k] + ';').join(' ');
      return '  ' + sel + ' { ' + decls + ' }';
    }).join('\n');
  }
  initThemeSelect();
  if (!THEMES.some(v => v[0] === currentTheme())) setTheme(DEFAULT_THEME, false);
  else if ($('theme-sel')) $('theme-sel').value = currentTheme();
  renderThemeList();
}
async function saveTheme() {
  let cfg;
  if (themeMode === 'json') {
    try { cfg = JSON.parse($('theme-json').value); }
    catch (e) { themeMsg('JSON 解析失败：' + e.message, 'bad'); return; }
    if (!cfg || typeof cfg !== 'object' || Array.isArray(cfg)) {
      themeMsg('主题必须是 JSON 对象', 'bad'); return;
    }
  } else cfg = themeConfigFromForm();
  const id = ($('theme-id').value || '').trim();
  if (!/^[A-Za-z0-9_-]{1,60}$/.test(id)) {
    themeMsg('标识只能用字母、数字、下划线、连字符（1-60 字符）', 'bad'); return;
  }
  if (!String(cfg.name || '').trim()) { themeMsg('名称不能为空', 'bad'); return; }
  const d = await apiPost('/api/theme/save', {id:id, config:cfg});
  themeMsg(d.msg || (d.ok ? '已保存' : '保存失败'), d.ok ? 'ok' : 'bad');
  if (!d.ok) return;
  themeIsNew = false; themeEditingId = id;
  applyThemeData(d);
  openThemeEditor(id);
  loadBackups();
  if (!localFontScale()) setFontScale('', false);
}
async function restoreTheme() {
  if (!themeEditingId) { themeMsg('请先选择一个已保存的主题', 'bad'); return; }
  if (!confirm('恢复主题「' + ($('theme-name').value || themeEditingId) + '」的默认配置？当前文件会先备份。')) return;
  const d = await apiPost('/api/theme/restore', {id:themeEditingId});
  themeMsg(d.msg || (d.ok ? '已恢复' : '恢复失败'), d.ok ? 'ok' : 'bad');
  if (!d.ok) return;
  applyThemeData(d);
  openThemeEditor(themeEditingId);
  loadBackups();
  if (!localFontScale()) setFontScale('', false);
}
let pluginUpdateCache = [], themeUpdateCache = [], lastUpdateCheck = 0;
function themeSource(t) {
  return /^https?:\/\//i.test(t.source || '') ? '仓库' : '本地';
}
function renderThemeList() {
  const box = $('theme-list'); if (!box) return;
  box.innerHTML = themeList.length ? themeList.map(t => {
    const upd = themeUpdateCache.find(u => u.id === t.id && (u.hasUpdate || u.new));
    const cur = t.id === currentTheme();
    return '<div class="pm-item"><span class="nm">' + esc(t.name || t.id) +
      (t.id === DEFAULT_THEME ? '（默认）' : '') + (cur ? '（使用中）' : '') + '</span>' +
      '<span class="ty">v' + esc(t.version || '未标注') + ' · ' + themeSource(t) + '</span>' +
      (upd ? '<span class="ty" style="color:var(--c-1)">可更新 → v' + esc(upd.remoteVersion) + '</span>' : '') +
      '<button data-theme-apply="' + esc(t.id) + '"' + (cur ? ' disabled' : '') + '>' +
      (cur ? '使用中' : '应用') + '</button>' +
      '<button data-theme-edit="' + esc(t.id) + '">编辑</button>' +
      (upd ? '<button data-theme-upd="' + esc(t.id) + '">更新</button>' : '') + '</div>';
  }).join('') : '<div class="pm-hint">还没有主题文件</div>';
  box.querySelectorAll('[data-theme-apply]').forEach(b => b.onclick = () => {
    setTheme(b.dataset.themeApply, true);
    renderThemeList();
  });
  box.querySelectorAll('[data-theme-edit]').forEach(b =>
    b.onclick = () => openThemeEditor(b.dataset.themeEdit));
  box.querySelectorAll('[data-theme-upd]').forEach(b => b.onclick = () => {
    const u = themeUpdateCache.find(x => x.id === b.dataset.themeUpd);
    if (u) applyThemeUpdate(u);
  });
  renderRemoteGuard();
}
function renderUpdateLists(errors) {
  const pbox = $('update-list'), tbox = $('theme-update-list');
  const errHtml = (errors && errors.length)
    ? '<div class="pm-hint">仓库读取失败：' + esc(errors.join('；')) + '</div>' : '';
  if (pbox) {
    pbox.innerHTML = errHtml + (pluginUpdateCache.length ? pluginUpdateCache.map((u, i) =>
      '<div class="pm-item"><span class="nm">' + esc(u.name || u.id) + (u.new ? '（新）' : '') + '</span>' +
      '<span class="ty">' + esc(u.localVersion) + ' → ' + esc(u.remoteVersion) + '</span>' +
      '<button data-pupd="' + i + '">' + (u.new ? '安装' : '更新') + '</button></div>').join('')
      : '<div class="pm-hint">没有插件更新</div>');
    pbox.querySelectorAll('[data-pupd]').forEach(b =>
      b.onclick = () => applyUpdate(pluginUpdateCache[+b.dataset.pupd]));
  }
  if (tbox) {
    tbox.innerHTML = errHtml + (themeUpdateCache.length ? themeUpdateCache.map((u, i) =>
      '<div class="pm-item"><span class="nm">' + esc(u.name || u.id) + (u.new ? '（新）' : '') + '</span>' +
      '<span class="ty">' + esc(u.localVersion) + ' → ' + esc(u.remoteVersion) + '</span>' +
      '<button data-tupd="' + i + '">' + (u.new ? '安装' : '更新') + '</button></div>').join('')
      : '<div class="pm-hint">没有主题更新</div>');
    tbox.querySelectorAll('[data-tupd]').forEach(b =>
      b.onclick = () => applyThemeUpdate(themeUpdateCache[+b.dataset.tupd]));
  }
  const sum = $('repo-update-summary');
  if (sum) sum.textContent = '检查结果：插件 ' + pluginUpdateCache.length +
    ' 项，主题 ' + themeUpdateCache.length + ' 项可安装/更新' +
    (lastUpdateCheck ? '（' + new Date(lastUpdateCheck).toLocaleTimeString() + '）' : '');
  renderRemoteGuard();
}
async function checkAllUpdates(silent) {
  if (!silent) {
    const sum = $('repo-update-summary');
    if (sum) sum.textContent = '检查中…';
  }
  try {
    const d = await (await fetch('/api/updates', {cache:'no-store'})).json();
    pluginUpdateCache = d.plugins || [];
    themeUpdateCache = d.themes || [];
    lastUpdateCheck = Date.now();
    renderUpdateLists(d.errors || []);
    renderList(); renderThemeList();
    return d;
  } catch (e) {
    const sum = $('repo-update-summary');
    if (sum) sum.textContent = '检查失败：' + e.message;
    if (!silent) pmMsg('检查更新失败：' + e.message, 'bad');
  }
}
function checkUpdates() { return checkAllUpdates(false); }
function checkThemeUpdates() { return checkAllUpdates(false); }
function askConflicts(conflicts, title) {
  const res = {};
  for (const c of conflicts) {
    const mine = c.mine == null ? '（空/删除）' : String(c.mine);
    const theirs = c.theirs == null ? '（空/删除）' : String(c.theirs);
    const base = c.base == null ? '（无）' : String(c.base);
    const ans = prompt((title ? title + '\n\n' : '') + '冲突：' + (c.label || c.path) +
      '\n基础：' + base + '\n本地：' + mine + '\n新版：' + theirs +
      '\n\n1=用新版   2=保留本地   3=手填（默认 2）', '2');
    if (ans === null) return null;
    let choice = 'mine', value;
    if (ans.trim() === '1') choice = 'theirs';
    else if (ans.trim() === '3') {
      value = prompt('输入自定义值（留空表示删除该项）：', '');
      if (value === null) return null;
      choice = 'custom';
    }
    res[c.path] = {choice: choice, value: value};
  }
  return res;
}
async function applyThemeUpdate(u) {
  if (!u) return;
  const preview = await apiPost('/api/theme/update',
    {id:u.id, url:u.url, version:u.remoteVersion, sha256:u.sha256, dryRun:true});
  if (!preview.ok) { themeMsg(preview.msg || preview.error || '预览失败', 'bad'); return; }
  const conflicts = preview.conflicts || [];
  let resolutions = {};
  if (conflicts.length) {
    const ans = askConflicts(conflicts, '主题「' + (u.name || u.id) + '」更新冲突');
    if (ans === null) return;
    resolutions = ans;
  }
  if (!confirm('应用' + (u.new ? '安装' : '更新') + '主题「' + (u.name || u.id) + '」？' +
    (conflicts.length ? '冲突按你的选择处理；' : '') + '当前文件会先备份。')) return;
  const d = await apiPost('/api/theme/update',
    {id:u.id, url:u.url, version:u.remoteVersion, sha256:u.sha256, resolutions:resolutions});
  themeMsg(d.msg || d.error || '', d.ok ? 'ok' : 'bad');
  if (!d.ok) return;
  applyThemeData(d);
  renderThemeList();
  loadBackups();
  if (!localFontScale()) setFontScale('', false);
  checkAllUpdates(true);
}
async function loadThemeCatalog() {
  const box = $('theme-catalog-list'); if (!box) return;
  box.innerHTML = '<div class="pm-hint">读取主题目录…</div>';
  try {
    const d = await (await fetch('/api/theme/catalog', {cache:'no-store'})).json();
    const list = d.themes || [];
    let html = '';
    if ((d.errors || []).length) html += '<div class="pm-hint">仓库读取失败：' + esc(d.errors.join('；')) + '</div>';
    html += list.length ? list.map((x, i) => {
      const state = x.hasUpdate ? ('有新版 ' + esc(x.localVersion) + ' → ' + esc(x.version)) :
                    (x.installed ? ('已装 ' + esc(x.localVersion)) : '未安装');
      const btn = x.hasUpdate ? '<button data-tcat-upd="' + i + '">更新</button>' :
                  (x.installed ? '<button disabled>已安装</button>' :
                   '<button data-tcat-add="' + i + '">安装</button>');
      return '<div class="pm-item"><span class="nm">' + esc(x.name) + '</span>' +
        '<span class="ty">' + esc(x.description || x.id) + ' · ' + state + '</span>' + btn + '</div>';
    }).join('') : '<div class="pm-hint">仓库里还没有主题</div>';
    box.innerHTML = html;
    box.querySelectorAll('[data-tcat-upd]').forEach(b =>
      b.onclick = () => applyThemeUpdate(list[+b.dataset.tcatUpd]));
    box.querySelectorAll('[data-tcat-add]').forEach(b =>
      b.onclick = () => applyThemeUpdate(list[+b.dataset.tcatAdd]));
  } catch (e) { box.innerHTML = '<div class="pm-hint">目录读取失败：' + esc(e.message) + '</div>'; }
}
async function loadThemesForEditor() {
  try {
    const d = await (await fetch('/api/themes', {cache:'no-store'})).json();
    applyThemeData(d);
    renderThemeList();
    loadBackups();
  } catch (e) { pmMsg('读取主题失败：' + e.message, 'bad'); }
}
function profileOptions() {
  const sel = $('profile');
  if (!sel) return;
  sel.innerHTML = Object.keys(profiles).map(n =>
    '<option value="' + esc(n) + '">' + esc(n) + '</option>').join('');
  sel.value = currentProfile;
}
function renderSchemeList() {
  const box = $('scheme-list');
  if (!box) return;
  if (!schemes.length) { box.innerHTML = '<div class="pm-hint">暂无方案</div>'; return; }
  const curId = currentScheme ? currentScheme.id : '';
  box.innerHTML = schemes.map(s => {
    const isCur = s.id === curId;
    const meta = [
      '来源：' + (s.clientLabel || s.clientId || '迁移'),
      '创建：' + (s.createdAt || '未知'),
      '主题：' + themeName(s.theme || 'ink'),
      (s.mode === 'masonry' ? '瀑布拼接' : '整齐对齐')
    ].join(' · ');
    return '<div class="pm-item scheme-row' + (isCur ? ' current' : '') + '">' +
      '<span class="nm">' + esc(s.name) + (isCur ? ' <span class="ty">当前</span>' : '') + '</span>' +
      '<span class="meta">' + esc(meta) + '</span>' +
      '<button data-scheme-use="' + esc(s.id) + '">' + (isCur ? '当前使用' : '切换') + '</button>' +
      '<button data-scheme-rename="' + esc(s.id) + '">重命名</button>' +
      '<button data-scheme-copy="' + esc(s.id) + '">复制为我的</button>' +
      '<button data-scheme-restore="' + esc(s.id) + '">恢复默认</button>' +
      '<button data-scheme-del="' + esc(s.id) + '" class="danger">删除</button>' +
      '</div>';
  }).join('');
  box.querySelectorAll('[data-scheme-use]').forEach(b => b.onclick = () => {
    const s = schemes.find(x => x.id === b.dataset.schemeUse);
    if (s) { applyProfile(s.name, true); renderSchemeList(); }
  });
  box.querySelectorAll('[data-scheme-rename]').forEach(b => b.onclick = () => renameScheme(b.dataset.schemeRename));
  box.querySelectorAll('[data-scheme-copy]').forEach(b => b.onclick = () => copyScheme(b.dataset.schemeCopy));
  box.querySelectorAll('[data-scheme-restore]').forEach(b => b.onclick = () => restoreScheme(b.dataset.schemeRestore));
  box.querySelectorAll('[data-scheme-del]').forEach(b => b.onclick = () => deleteScheme(b.dataset.schemeDel));
}
function applySchemeResult(r, deletedId) {
  if (r.profiles) profiles = r.profiles;
  if (Array.isArray(r.schemes)) schemes = r.schemes;
  if (deletedId && currentScheme && currentScheme.id === deletedId) {
    const next = schemes.find(s => clientId && s.clientId === clientId) || null;
    currentScheme = next;
    schemeVersion = next ? Number(next.version) || 1 : 0;
    if (next) {
      applyProfile(next.name, true);
    } else {
      currentProfile = '默认';
      layout = {}; savedLayout = {}; applyLayout();
    }
  } else if (currentScheme) {
    const cur = schemes.find(s => s.id === currentScheme.id);
    if (cur) {
      currentScheme = cur;
      schemeVersion = Number(cur.version) || 1;
      currentProfile = cur.name;
      try { localStorage.setItem('svc-profile', currentProfile); } catch (e) {}
    }
  }
  profileOptions();
  renderSchemeList();
}
async function renameScheme(id) {
  const s = schemes.find(x => x.id === id);
  if (!s) return;
  const name = prompt('方案名称', s.name);
  if (name == null) return;
  const r = await apiPost('/api/scheme/rename', {schemeId:id, name:name.trim()});
  pmMsg(r.msg || '', r.ok ? 'ok' : 'bad');
  if (!r.ok) return;
  applySchemeResult(r);
}
async function copyScheme(id) {
  const s = schemes.find(x => x.id === id);
  if (!s) return;
  const name = prompt('复制为我的方案，名称：', s.name + ' 副本');
  if (name == null || !name.trim()) return;
  const r = await apiPost('/api/scheme/create', {
    name:name.trim(), copyOf:id, theme:s.theme || 'ink', mode:s.mode || 'tidy',
    align:s.align === true
  });
  pmMsg(r.msg || '', r.ok ? 'ok' : 'bad');
  if (!r.ok) return;
  if (r.profiles) profiles = r.profiles;
  if (Array.isArray(r.schemes)) schemes = r.schemes;
  if (r.scheme) {
    currentScheme = r.scheme;
    schemeVersion = Number(r.scheme.version) || 1;
    applyProfile(r.scheme.name, true);
  }
  profileOptions();
  renderSchemeList();
}
async function restoreScheme(id) {
  const s = schemes.find(x => x.id === id);
  if (!s) return;
  if (!confirm('恢复方案「' + s.name + '」的默认布局与主题？\n恢复前会自动备份当前方案。')) return;
  const r = await apiPost('/api/scheme/restore', {schemeId:id});
  pmMsg(r.msg || '', r.ok ? 'ok' : 'bad');
  if (!r.ok) return;
  applySchemeResult(r);
  if (currentScheme && s.id === currentScheme.id) applyProfile(currentScheme.name, true);
}
async function deleteScheme(id) {
  const s = schemes.find(x => x.id === id);
  if (!s) return;
  const wasCurrent = currentScheme && currentScheme.id === id;
  if (!confirm('删除方案「' + s.name + '」？\n来源：' + (s.clientLabel || '未知') + '\n删除前会自动备份。')) return;
  const r = await apiPost('/api/scheme/delete', {schemeId:id});
  pmMsg(r.msg || '', r.ok ? 'ok' : 'bad');
  if (!r.ok) return;
  if (wasCurrent) {
    // 服务端会为当前浏览器补建方案；重新拉取后应用
    await refreshSchemeData();
    if (currentScheme) applyProfile(currentScheme.name, true);
    renderSchemeList();
  } else {
    applySchemeResult(r);
  }
}
async function refreshSchemeData() {
  try {
    const w = Math.max(320, Math.floor(window.innerWidth || 0));
    const d = await (await fetch('/api/settings?w=' + w, {cache:'no-store'})).json();
    schemes = Array.isArray(d.schemes) ? d.schemes : [];
    profiles = d.profiles && typeof d.profiles === 'object' ? d.profiles : {};
    clientId = d.clientId || clientId;
    setMasonryMinCol(d.masonryMinColWidth);
    currentScheme = d.scheme || null;
    schemeVersion = currentScheme ? (Number(currentScheme.version) || 1) : 0;
    profileOptions();
    renderSchemeList();
  } catch (e) { pmMsg('读取方案失败：' + e.message, 'bad'); }
}
function setLayoutMode(mode, persist) {
  layoutMode = mode === 'masonry' ? 'masonry' : 'tidy';
  document.body.dataset.layout = layoutMode;
  if ($('layout-mode')) $('layout-mode').value = layoutMode;
  if ($('align')) $('align').disabled = layoutMode !== 'tidy';
  document.querySelectorAll('[data-resize]').forEach(h => {
    h.title = layoutMode === 'masonry' ? '横向拖动改占列，双击复位' : '拖动改宽高，双击复位';
  });
  if (persist) persistProfile();
}
const MASONRY_ROW = 130, MASONRY_GAP = 22, MAX_CARD_COLS = 6;
let MASONRY_MIN_COL = 280;  // 瀑布最小列宽，来自 settings.masonryMinColWidth
function setMasonryMinCol(v) {
  const n = Number(v);
  MASONRY_MIN_COL = (isFinite(n) && n >= 220) ? Math.min(600, n) : 280;
}
// 当前窗口下网格实际可用的列数：最多 6 列，窄屏自动收缩，保证卡片不横向溢出
function gridColumns() {
  if (window.innerWidth <= 480) return 1;  // 手机宽度固定单列
  const board = $('board');
  const W = board ? board.getBoundingClientRect().width : 0;
  if (!W) return MAX_CARD_COLS;
  return Math.max(1, Math.min(MAX_CARD_COLS,
    Math.floor((W + MASONRY_GAP) / (MASONRY_MIN_COL + MASONRY_GAP))));
}
function colOptions(selected) {
  const cur = Number(selected) || 1;
  let html = '';
  for (let n = 1; n <= gridColumns(); n++)
    html += '<option value="' + n + '"' + (cur === n ? ' selected' : '') + '>' + n + ' 列</option>';
  return html;
}
function clampCols(v) { return Math.max(1, Math.min(gridColumns(), Number(v) || 1)); }
function clampSpan(v) { return Math.max(1, Math.min(5, Number(v) || 1)); }
function defaultSpan(key) { return /^system_info__/.test(String(key)) ? 2 : 1; }
function diffLayout(oldL, newL) {
  const out = {};
  const keys = new Set(Object.keys(oldL || {}).concat(Object.keys(newL || {})));
  keys.forEach(k => {
    if (JSON.stringify((oldL || {})[k]) !== JSON.stringify((newL || {})[k]))
      out[k] = (newL || {})[k] || null;
  });
  return out;
}
function applyProfile(name, withTheme) {
  const sc = schemes.find(s => s.name === name);
  if (sc) { currentScheme = sc; schemeVersion = Number(sc.version) || 1; }
  currentProfile = name;
  try { localStorage.setItem('svc-profile', name); } catch (e) {}
  const p = sc
    ? {theme:sc.theme, mode:sc.mode, align:sc.align, cardLayout:sc.cardLayout || {}}
    : (profiles[name] || {});
  layout = (p.cardLayout && typeof p.cardLayout === 'object')
    ? JSON.parse(JSON.stringify(p.cardLayout)) : {};
  savedLayout = JSON.parse(JSON.stringify(layout));
  autoAlign = p.align === true;
  setLayoutMode(p.mode || 'tidy', false);
  if ($('align')) $('align').checked = autoAlign;
  if (withTheme && p.theme) setTheme(p.theme, false);
  if ($('profile')) $('profile').value = name;
  applyLayout();
  renderPeekConfig();
  renderSpanConfig();
}
async function persistProfile() {
  profileOptions();
  if (!currentScheme) return {ok:false, msg:'当前方案未加载'};
  if (persistProfile._running) { persistProfile._queued = true; return persistProfile._running; }
  const run = async () => {
    let result = null;
    do {
      persistProfile._queued = false;
      const patches = diffLayout(savedLayout, layout);
      result = await apiPost('/api/scheme/save', {
        schemeId: currentScheme.id, version: schemeVersion, patches: patches,
        theme: currentTheme(), mode: layoutMode, align: autoAlign
      });
      if (result && result.ok) {
        schemeVersion = Number(result.version) || schemeVersion;
        if (result.scheme) currentScheme = result.scheme;
        currentScheme.version = schemeVersion;
        savedLayout = JSON.parse(JSON.stringify(layout));
        if (result.profiles) profiles = result.profiles;
        if (Array.isArray(result.schemes)) {
          schemes = result.schemes;
          const cur = schemes.find(s => s.id === currentScheme.id);
          if (cur) currentScheme = cur;
        }
        profiles[currentProfile] = {theme:currentTheme(), mode:layoutMode,
                                    align:autoAlign, cardLayout:layout};
        profileOptions();
      } else if (result && result.scheme) {
        schemeVersion = Number(result.version) || schemeVersion;
        currentScheme = Object.assign({}, currentScheme, {version:schemeVersion});
      }
    } while (persistProfile._queued);
    return result;
  };
  const p = run();
  persistProfile._running = p;
  try { return await p; } finally { persistProfile._running = null; }
}
function relayoutSoon() {
  if (layoutMode !== 'masonry' || !document.querySelector('.card[data-key]')) return;
  if (relayoutTimer) clearTimeout(relayoutTimer);
  relayoutTimer = setTimeout(() => { relayoutTimer = null; applyLayout(); }, 120);
}
window.addEventListener('resize', relayoutSoon);
if (document.fonts && document.fonts.ready) document.fonts.ready.then(relayoutSoon);
function applyLayout() {
  const masonry = layoutMode === 'masonry';
  const board = $('board');
  const cards = Array.from(document.querySelectorAll('.card[data-key]'));
  if (!cards.length) {
    board.style.removeProperty('height');
    return;
  }
  if (!masonry) {
    board.style.removeProperty('height');
    cards.forEach(card => {
      const lo = layout[card.dataset.key] || {};
      ['--span','--cols','position','left','top','height'].forEach(p => card.style.removeProperty(p));
      card.style.width = lo.width ? Number(lo.width) + 'px' : '';
      card.style.minHeight = '';
      if (lo.width || lo.height) card.classList.remove('full-card');
    });
    return;
  }
  const W = board.getBoundingClientRect().width;
  if (W < 40) return;
  const N = gridColumns();
  const colW = (W - (N - 1) * MASONRY_GAP) / N;
  // 第一遍：按目标列宽量自然内容高度（卡片已绝对定位，互不影响）
  const items = cards.map(card => {
    const lo = layout[card.dataset.key] || {};
    const cols = Math.min(N, clampCols(lo.cols || 1));
    const w = colW * cols + (cols - 1) * MASONRY_GAP;
    card.style.setProperty('width', w + 'px', 'important');
    card.style.setProperty('height', 'auto', 'important');
    card.style.minHeight = '0';
    const body = card.querySelector('.card-body');
    if (body) body.style.overflow = 'visible';
    const natural = card.getBoundingClientRect().height;
    if (body) body.style.removeProperty('overflow');
    const span = clampSpan(lo.span || defaultSpan(card.dataset.key));
    return { card, cols, w, span, natural, min: span * MASONRY_ROW + (span - 1) * MASONRY_GAP };
  });
  // 第二遍：每张卡放进当前最矮的连续列区间，空隙即被后续卡回填
  const tops = new Array(N).fill(0);
  items.forEach(it => {
    let best = 0, bestTop = Infinity;
    for (let s = 0; s <= N - it.cols; s++) {
      let t = 0;
      for (let c = s; c < s + it.cols; c++) t = Math.max(t, tops[c]);
      if (t < bestTop - 0.5) { bestTop = t; best = s; }
    }
    const h = it.card.classList.contains('collapsed') ? it.natural : Math.max(it.natural, it.min);
    const left = best * (colW + MASONRY_GAP);
    it.card.style.setProperty('left', left + 'px', 'important');
    it.card.style.setProperty('top', bestTop + 'px', 'important');
    it.card.style.setProperty('width', it.w + 'px', 'important');
    it.card.style.setProperty('height', h + 'px', 'important');
    it.card.style.setProperty('--span', it.span);
    it.card.style.setProperty('--cols', it.cols);
    it.card.classList.remove('full-card');
    for (let c = best; c < best + it.cols; c++) tops[c] = bestTop + h + MASONRY_GAP;
  });
  board.style.height = Math.max(0, Math.max.apply(null, tops) - MASONRY_GAP) + 'px';
}
let cfgPopKey = null;
function closeCfgPop() {
  const pop = $('cfg-pop'); if (!pop) return;
  pop.classList.remove('show'); cfgPopKey = null;
  document.querySelectorAll('[data-cardmenu].active').forEach(b => b.classList.remove('active'));
}
async function openCfgPop(btn, orderKey) {
  const pop = $('cfg-pop'); if (!pop) return;
  if (cfgPopKey === orderKey && pop.classList.contains('show')) { closeCfgPop(); return; }
  closeCfgPop();
  cfgPopKey = orderKey;
  btn.classList.add('active');
  if (!cfgList.length) {
    try {
      const d = await (await fetch('/api/plugins', {cache:'no-store'})).json();
      cfgList = d.plugins || []; globalRefreshMs = d.refreshMs || globalRefreshMs;
    } catch (e) {}
  }
  const r = findInst(orderKey);
  const cfg = r ? r.c : {};
  const inst = r ? r.inst : {};
  const key = inst.id || orderKey;
  pop.dataset.key = key;
  pop.dataset.name = inst.label || orderKey;
  $('cfgp-title').textContent = (inst.label || cfg.name || orderKey) + ' · 卡片设置';
  const fs = (cfg.fields || []).filter(f => f.show !== false && f.label);
  const picked = Array.isArray((layout[key] || {}).peekFields) ? layout[key].peekFields : [];
  $('cfgp-fields').innerHTML = fs.length
    ? fs.map(f => '<label><input type="checkbox" data-cfgp-field="' + esc(f.label) + '" value="' + esc(f.label) + '"' +
        (picked.indexOf(f.label) >= 0 ? ' checked' : '') + '>' + esc(f.label) + '</label>').join('')
    : '<label>该实例无可常驻字段</label>';
  const cols = clampCols((layout[key] || {}).cols || 1);
  const span = clampSpan(parseInt((layout[key] || {}).span || 0, 10) || defaultSpan(key));
  $('cfgp-cols').innerHTML = colOptions(cols);
  $('cfgp-span').innerHTML = [1,2,3,4,5].map(n => '<option value="' + n + '"' +
    (span === n ? ' selected' : '') + '>' + n + ' 行</option>').join('');
  const alignSel = $('cfgp-align');
  alignSel.value = ['left','center','right'].indexOf((layout[key] || {}).align) >= 0
    ? layout[key].align : 'default';
  alignSel.onchange = async () => {
    layout[key] = layout[key] || {};
    layout[key].align = alignSel.value;
    await persistProfile(); load();
  };
  pop.classList.add('show');
  $('cfgp-fields').querySelectorAll('[data-cfgp-field]').forEach(cb => cb.onchange = async () => {
    const set = new Set((layout[key] || {}).peekFields || []);
    if (cb.checked) set.add(cb.value); else set.delete(cb.value);
    layout[key] = layout[key] || {};
    layout[key].peekFields = fs.filter(f => set.has(f.label)).map(f => f.label);
    await persistProfile(); renderPeekConfig(); load();
  });
  $('cfgp-cols').onchange = async () => {
    layout[key] = layout[key] || {};
    layout[key].cols = clampCols($('cfgp-cols').value);
    await persistProfile(); renderSpanConfig(); load();
  };
  $('cfgp-span').onchange = async () => {
    layout[key] = layout[key] || {};
    layout[key].span = Number($('cfgp-span').value);
    await persistProfile(); renderSpanConfig(); load();
  };
}
let cardMenuKey = null;
function closeCardMenu() {
  const menu = $('card-menu');
  if (menu) menu.classList.remove('show');
  document.querySelectorAll('.card-menu.active').forEach(b => b.classList.remove('active'));
  cardMenuKey = null;
}
async function ensureCfgList() {
  if (cfgList.length) return;
  try {
    const d = await (await fetch('/api/plugins', {cache:'no-store'})).json();
    cfgList = d.plugins || []; globalRefreshMs = d.refreshMs || globalRefreshMs;
  } catch (e) {}
}
async function openCardEditorById(key) {
  await ensureCfgList();
  const r = findInst(key);
  if (!r) { $('footer').textContent = '未找到卡片配置：' + key; return; }
  openInstanceEdit(r.c, r.inst);
}
function openCardMenu(btn, key) {
  const menu = $('card-menu');
  if (!menu) return;
  if (cardMenuKey === key && menu.classList.contains('show')) { closeCardMenu(); return; }
  closeCardMenu();
  cardMenuKey = key;
  const r = btn.getBoundingClientRect();
  menu.style.left = Math.max(8, Math.min(window.innerWidth - 150, r.right - 140)) + 'px';
  menu.style.top = Math.min(window.innerHeight - 120, r.bottom + 6) + 'px';
  btn.classList.add('active');
  const instRow = findInst(key);
  const missing = !!(instRow && (instRow.c._missingTemplate || (instRow.inst.sync || {}).state === 'missing'));
  const saveTplBtn = menu.querySelector('[data-cm="save-tpl"]');
  if (saveTplBtn) saveTplBtn.style.display = missing ? '' : 'none';
  menu.querySelector('[data-cm="cfg"]').onclick = () => { closeCardMenu(); openCfgPop(btn, key); };
  menu.querySelector('[data-cm="edit"]').onclick = () => { closeCardMenu(); openCardEditorById(key); };
  menu.querySelector('[data-cm="copy"]').onclick = () => { closeCardMenu(); doCopyCard(key); };
  menu.querySelector('[data-cm="layout"]').onclick = () => { closeCardMenu(); doResetLayout(key); };
  menu.querySelector('[data-cm="default"]').onclick = () => { closeCardMenu(); doResetParams(key); };
  menu.querySelector('[data-cm="save-tpl"]').onclick = () => { closeCardMenu(); doSaveCardAsTemplate(key); };
  menu.querySelector('[data-cm="hide"]').onclick = () => hideCard(key);
  menu.querySelector('[data-cm="delete"]').onclick = () => { closeCardMenu(); doDeleteInstance(key); };
  menu.classList.add('show');
}
async function hideCard(key) {
  if (!confirm('隐藏此卡？\n隐藏与后台停用是同一状态，卡片会进入配置「已隐藏」区，不再取数，可随时恢复。')) return;
  closeCardMenu();
  const d = await apiPost('/api/instance/toggle', {instanceId:key, enabled:false});
  if (!d.ok) { $('footer').textContent = '隐藏失败：' + (d.msg || d.error || ''); return; }
  $('footer').textContent = '卡片已隐藏，可在配置 → 卡片 → 已隐藏的卡片中恢复';
  if ($('mask').classList.contains('show')) await reloadCfg();
  else await load();
}
function bindCardEvents() {
  bindDragSort();
  document.querySelectorAll('[data-cardmenu]').forEach(b => b.onclick = e => {
    e.stopPropagation();
    openCardMenu(b, b.dataset.cardmenu);
  });
  document.querySelectorAll('[data-fold]').forEach(h => h.onclick = () => {
    const key = h.dataset.fold;
    const card = h.closest('.card');
    card.classList.toggle('collapsed');
    layout[key] = layout[key] || {};
    layout[key].collapsed = card.classList.contains('collapsed');
    persistProfile();
    adjustTickers();
    relayoutSoon();
  });
  document.querySelectorAll('[data-resize]').forEach(h => {
    h.ondblclick = e => {
      e.stopPropagation();
      const key = h.dataset.resize;
      if (layout[key]) { delete layout[key].width; delete layout[key].height; delete layout[key].cols; delete layout[key].span; }
      const card = h.closest('.card');
      card.style.width = ''; card.style.height = ''; card.style.minHeight = '';
      card.classList.remove('full-card');
      persistProfile().then(load);
    };
    h.onpointerdown = e => {
      e.preventDefault(); e.stopPropagation();
      const card = h.closest('.card');
      const key = h.dataset.resize;
      const cardRect = card.getBoundingClientRect();
      const startX = e.clientX, startY = e.clientY;
      const startW = cardRect.width, startH = cardRect.height;
      h.setPointerCapture(e.pointerId);
      if (layoutMode === 'masonry') {
        const startCols = clampCols((layout[key] || {}).cols || 1);
        const startSpan = clampSpan(parseInt(card.style.getPropertyValue('--span'), 10) ||
                                    (layout[key] || {}).span || defaultSpan(key));
        const unit = Math.max(120, cardRect.width / startCols + 22);
        const tip = h.querySelector('.cols-tip');
        let cols = startCols, span = startSpan;
        h.classList.add('cols-drag');
        if (tip) tip.textContent = span + ' 行 · ' + cols + ' 列';
        h.onpointermove = ev => {
          const c = clampCols(startCols + Math.round((ev.clientX - startX) / unit));
          const s = clampSpan(startSpan + Math.round((ev.clientY - startY) / (MASONRY_ROW + MASONRY_GAP)));
          if (c !== cols || s !== span) {
            cols = c; span = s;
            layout[key] = layout[key] || {};
            layout[key].cols = cols; layout[key].span = span;
            applyLayout();
            if (tip) tip.textContent = span + ' 行 · ' + cols + ' 列';
          }
        };
        h.onpointerup = ev => {
          h.onpointermove = null; h.onpointerup = null;
          h.classList.remove('cols-drag');
          layout[key] = layout[key] || {};
          layout[key].cols = cols;
          layout[key].span = span;
          persistProfile();
          relayoutSoon();
        };
        return;
      }
      const colPeers = Array.from(document.querySelectorAll('.card[data-key]'))
        .filter(c => c !== card && !c.classList.contains('full-card') &&
                Math.abs(c.getBoundingClientRect().left - cardRect.left) <= 6)
        .map(c => c.getBoundingClientRect().width);
      const rowPeers = Array.from(document.querySelectorAll('.card[data-key]'))
        .filter(c => c !== card && Math.abs(c.getBoundingClientRect().top - cardRect.top) <= 6)
        .map(c => c.getBoundingClientRect().height);
      h.onpointermove = ev => {
        let w = startW + ev.clientX - startX;
        let hh = startH + ev.clientY - startY;
        const max = $('board').getBoundingClientRect().width;
        w = Math.max(280, Math.min(max, w));
        hh = Math.max(96, hh);
        let snapped = false;
        if (autoAlign) {
          const cw = colPeers.find(x => Math.abs(w - x) <= 12);
          if (cw != null) { w = cw; snapped = true; }
          const ch = rowPeers.find(x => Math.abs(hh - x) <= 12);
          if (ch != null) { hh = ch; snapped = true; }
        }
        card.style.width = w + 'px';
        card.style.height = hh + 'px';
        card.style.minHeight = '';
        card.classList.remove('full-card');
        card.classList.toggle('snapping', snapped);
      };
      h.onpointerup = ev => {
        h.onpointermove = null; h.onpointerup = null;
        card.classList.remove('snapping');
        layout[key] = layout[key] || {};
        layout[key].width = Math.round(card.getBoundingClientRect().width);
        layout[key].height = Math.round(card.getBoundingClientRect().height);
        persistProfile();
      };
    };
  });
}
let dragFrom = null, dragTarget = null;
function bindDragSort() {
  document.querySelectorAll('[data-drag]').forEach(h => {
    h.onclick = e => e.stopPropagation();
    h.ondragstart = e => {
      dragFrom = h.dataset.drag;
      e.dataTransfer.effectAllowed = 'move';
      try { e.dataTransfer.setData('text/plain', dragFrom); } catch (err) {}
      const c = h.closest('.card'); if (c) c.classList.add('dragging');
    };
    h.ondragend = () => {
      document.querySelectorAll('.card').forEach(c => c.classList.remove('dragging','drop-before','drop-after'));
      dragFrom = null; dragTarget = null;
    };
  });
  document.querySelectorAll('.card[data-order]').forEach(card => {
    card.ondragover = e => {
      if (!dragFrom) return;
      e.preventDefault(); e.dataTransfer.dropEffect = 'move';
      const r = card.getBoundingClientRect();
      const before = e.clientX < r.left + r.width / 2;
      document.querySelectorAll('.card').forEach(c => c.classList.remove('drop-before','drop-after'));
      card.classList.add(before ? 'drop-before' : 'drop-after');
      dragTarget = card.dataset.order;
      card._dropBefore = before;
    };
    card.ondragleave = () => card.classList.remove('drop-before','drop-after');
    card.ondrop = async e => {
      e.preventDefault();
      if (!dragFrom || !dragTarget || dragFrom === dragTarget) return;
      const order = pluginOrder.filter(k => k !== dragFrom);
      const idx = order.indexOf(dragTarget);
      if (idx < 0) return;
      order.splice(card._dropBefore ? idx : idx + 1, 0, dragFrom);
      try {
        const r = await (await fetch('/api/instance/order', {method:'POST',
          headers:{'Content-Type':'application/json'}, body:JSON.stringify({order:order})})).json();
        if (r.ok) { pluginOrder = order; load(); }
      } catch (err) {}
    };
  });
}
async function resetLayout() {
  layout = {};
  await persistProfile();
  load();
}

/* ---------- 插件管理 ---------- */
function pmMsg(text, kind) {
  const el = $('pm-msg'); if (el) { el.textContent = text || ''; el.className = 'pm-msg ' + (kind || ''); }
  cfgMsg(text, kind);
}
function stepSummary(c) {
  const steps = c.steps || [];
  if (!steps.length) return '无取数步骤';
  return steps.map(s => (s.type || 'http')).join(' → ');
}
async function loadRepos() {
  try {
    const d = await (await fetch('/api/repos', {cache:'no-store'})).json();
    renderRepos(d.repos || []);
  } catch (e) {}
}
function renderRepos(repos) {
  const box = $('repo-list'); if (!box) return;
  box.innerHTML = repos.length ? repos.map((u, i) =>
    '<div class="pm-item"><span class="nm">' + esc(u) + '</span>' +
    '<button data-repo-del="' + i + '">移除</button></div>').join('')
    : '<div class="pm-hint">还没有仓库地址，添加一个吧。</div>';
  box.querySelectorAll('[data-repo-del]').forEach(b => b.onclick = async () => {
    const u = repos[+b.dataset.repoDel];
    if (!confirm('移除仓库「' + u + '」？')) return;
    try {
      const d = await (await fetch('/api/repos', {method:'POST',
        headers:{'Content-Type':'application/json'}, body:JSON.stringify({action:'remove', url:u})})).json();
      pmMsg(d.msg, d.ok ? 'ok' : 'bad'); renderRepos(d.repos || []);
    } catch (e) { pmMsg('操作失败：' + e.message, 'bad'); }
  });
}
let updateCache = [];
async function checkUpdates() { return checkAllUpdates(false); }
async function applyUpdate(u) {
  if (!u) return;
  const post = async obj => await (await fetch('/api/plugin/update', {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(obj)})).json();
  const base = {file:u.file, url:u.url, version:u.remoteVersion, sha256:u.sha256, id:u.id};
  let d = await post(Object.assign({}, base, {dryRun:true}));
  if (!d.ok) { pmMsg(d.msg || d.error || '更新失败', 'bad'); return; }
  await continuePluginUpdate(base, d, post);
}
async function continuePluginUpdate(base, d, post) {
  let resolutions = {};
  if ((d.conflicts || []).length) {
    const ans = askConflicts(d.conflicts, '插件「' + (base.id || base.file) + '」更新冲突');
    if (ans === null) return;
    resolutions = ans;
  }
  if (!confirm('应用插件更新？' + ((d.conflicts || []).length ? '冲突按你的选择处理；' : '') +
    '当前文件会先备份。')) return;
  d = await post(Object.assign({}, base, {dryRun:false, resolutions}));
  pmMsg((d.msg || d.error || '更新失败') + ((d.conflicts || []).length ?
    '（冲突 ' + d.conflicts.length + ' 项已按你的选择处理）' : ''), d.ok ? 'ok' : 'bad');
  if (d.ok) {
    const d2 = await (await fetch('/api/plugins', {cache:'no-store'})).json();
    cfgList = d2.plugins || []; renderList(); renderPeekConfig(); renderSpanConfig(); load();
    loadBackups(); checkAllUpdates(true);
  }
}
async function loadCatalog() {
  const box = $('catalog-list'); if (!box) return;
  box.innerHTML = '<div class="pm-hint">读取插件目录…</div>';
  try {
    const d = await (await fetch('/api/plugin/catalog', {cache:'no-store'})).json();
    const list = d.plugins || [];
    let html = '';
    if ((d.errors || []).length) html += '<div class="pm-hint">仓库读取失败：' + esc(d.errors.join('；')) + '</div>';
    html += list.length ? list.map((x, i) => {
      const state = x.hasUpdate ? ('有新版 ' + esc(x.localVersion) + ' → ' + esc(x.version)) :
                    (x.installed ? ('已装 ' + esc(x.localVersion)) : '未安装');
      const btn = x.hasUpdate ? '<button data-catalog-upd="' + i + '">更新</button>' :
                  (x.installed ? '<button disabled>已安装</button>' :
                   '<button data-catalog-add="' + i + '">安装</button>');
      return '<div class="pm-item"><span class="nm">' + esc(x.name) + '</span>' +
        '<span class="ty">' + esc(x.description || x.category || x.id) + ' · ' + state + '</span>' + btn + '</div>';
    }).join('') : '<div class="pm-hint">仓库里还没有插件</div>';
    box.innerHTML = html;
    box.querySelectorAll('[data-catalog-upd]').forEach(b => b.onclick = () => applyUpdate(list[+b.dataset.catalogUpd]));
    box.querySelectorAll('[data-catalog-add]').forEach(b => b.onclick = () => applyUpdate(list[+b.dataset.catalogAdd]));
    renderRemoteGuard();
  } catch (e) { box.innerHTML = '<div class="pm-hint">目录读取失败：' + esc(e.message) + '</div>'; }
}
function instRows() {
  const rows = [];
  (cfgList || []).forEach((c, ti) => {
    (c._instances || []).forEach(inst => rows.push({c, ti, inst}));
  });
  return rows;
}
function findInst(id) {
  for (const c of (cfgList || [])) {
    const inst = (c._instances || []).find(x => x.id === id);
    if (inst) return {c, inst};
  }
  return null;
}
async function reloadCfg() {
  const d = await (await fetch('/api/plugins', {cache:'no-store'})).json();
  cfgList = d.plugins || []; globalRefreshMs = d.refreshMs || globalRefreshMs;
  renderList(); renderPeekConfig(); renderSpanConfig(); load();
}
function renderTemplateList() {
  if (!cfgList.length) {
    $('pm-list').innerHTML = '<div class="pm-hint">还没有模板，点下方「新增模板」。</div>';
    return;
  }
  let html = '';
  cfgList.forEach((c, ti) => {
    const err = c._error ? ' <span class="err">' + esc(c._error) + '</span>' : '';
    const upd = pluginUpdateCache.find(u => u.id === c.id);
    const src = /^https?:\/\//i.test(c.source || '') ? '仓库' : '本地';
    const insts = c._instances || [];
    if (c._missingTemplate) {
      html += '<div class="pm-item" style="font-weight:600;background:rgba(127,127,127,.07)">' +
        '<span class="nm" title="id: ' + esc(c.id) + '">' + esc(c.name || c.id) + '</span>' +
        '<span class="ty" style="color:var(--c-2)">模板缺失 · ' + insts.length + ' 张卡片仍可运行</span></div>';
    } else {
    html += '<div class="pm-item" style="font-weight:600;background:rgba(127,127,127,.07)">' +
      '<span class="nm" title="id: ' + esc(c.id) + '">' + esc(c.name || c.id) + '</span>' +
      '<span class="ty">' + esc(stepSummary(c)) + ' · v' + esc(c.version || '未标注') + ' · ' + src + ' · ' + insts.length + ' 张卡片</span>' + err +
      '<button data-edit="' + ti + '">模板设置</button>' +
      (upd ? '<button data-plug-upd="' + ti + '">更新</button>' : '') +
      (c._hasDefault ? '<button data-def="' + ti + '" title="恢复模板创建时的默认配置（不影响卡片）">恢复模板</button>' : '') +
      (c._hasPrevious ? '<button data-prev="' + ti + '" title="回滚模板到上次更新前">回滚模板</button>' : '') +
      '<button data-del-plugin="' + ti + '" class="danger" title="删除模板；实例与布局保留">删除模板</button></div>';
    }









  });
  $('pm-list').innerHTML = html;
  $('pm-list').querySelectorAll('[data-edit]').forEach(b => b.onclick = () => openEdit(cfgList[+b.dataset.edit]));
  $('pm-list').querySelectorAll('[data-plug-upd]').forEach(b => b.onclick = () => {
    const c = cfgList[+b.dataset.plugUpd];
    const u = pluginUpdateCache.find(x => x.id === c.id);
    if (u) applyUpdate(u);
  });
  $('pm-list').querySelectorAll('[data-def]').forEach(b => b.onclick = () => doRestoreDefault(cfgList[+b.dataset.def]));
  $('pm-list').querySelectorAll('[data-prev]').forEach(b => b.onclick = () => doRestorePrevious(cfgList[+b.dataset.prev]));
  $('pm-list').querySelectorAll('[data-del-plugin]').forEach(b => b.onclick = () => doDeletePlugin(cfgList[+b.dataset.delPlugin]));
  renderHiddenCards();
}
function cardSyncText(inst) {
  const sync = inst.sync || {};
  if (sync.state === 'missing') return '<b style="color:var(--c-2)">模板缺失</b>';
  if (sync.state === 'merge') {
    if (String(sync.fromVersion || '') === String(sync.toVersion || '')) return '<b style="color:var(--c-1)">待合并 · 模板已变化</b>';
    return '<b style="color:var(--c-1)">待合并 v' + esc(sync.fromVersion || '?') + ' → v' + esc(sync.toVersion || '?') + '</b>';
  }
  if (sync.state === 'followed') return '<b style="color:var(--c-0)">已跟随 v' + esc(sync.version || '') + '</b>';
  if (sync.state === 'merged') return '<b style="color:var(--c-0)">已合并 v' + esc(sync.version || '') + '</b>';
  if (inst.hasOverlay) return '<b>已覆盖 ' + esc(inst.overlayCount || 0) + ' 项</b>';
  return '跟随模板';
}
function renderList() {
  renderTemplateList();
  renderCardList();
  renderHiddenCards();
}
function renderCardList() {
  const box = $('cards-list');
  const sel = $('cards-new-template');
  const templates = (cfgList || []).filter(c => !c._missingTemplate);
  if (sel) {
    const cur = sel.value;
    sel.innerHTML = templates.length
      ? templates.map(c => '<option value="' + esc(c.id) + '">' + esc(c.name || c.id) + '（v' + esc(c.version || '未标注') + '）</option>').join('')
      : '<option value="">暂无模板</option>';
    if (cur && templates.some(c => c.id === cur)) sel.value = cur;
  }
  if (!box) return;
  const rows = instRows().filter(r => r.inst.enabled !== false);
  if (!rows.length) {
    box.innerHTML = '<div class="pm-hint">还没有卡片；选择模板后点「新建卡片」。</div>';
    return;
  }
  box.innerHTML = rows.map(r => {
    const inst = r.inst, c = r.c;
    const sync = inst.sync || {};
    const missing = sync.state === 'missing' || c._missingTemplate;
    const mergeBtn = sync.state === 'merge'
      ? '<button data-inst-merge="' + esc(inst.id) + '" title="逐项查看并合并模板更新">查看并合并</button>' : '';
    const saveTpl = missing
      ? '<button data-card-save-tpl="' + esc(inst.id) + '">另存为模板</button>' : '';
    const tplMeta = missing ? '模板缺失' : (esc(c.name || c.id) + ' · v' + esc((inst.derivedFrom && inst.derivedFrom.version) || c.version || '未标注'));
    return '<div class="pm-item">' +
      '<span class="nm">' + esc(inst.label || inst.id) + '</span>' +
      '<span class="ty">' + tplMeta + ' · ' + cardSyncText(inst) + ' · ' +
      (inst.interval ? esc(inst.interval) + 's' : '跟随全局') + '</span>' +
      '<button data-inst-toggle="' + esc(inst.id) + '" class="en on">停用</button>' +
      '<button data-inst-up="' + esc(inst.id) + '" title="上移">↑</button>' +
      '<button data-inst-down="' + esc(inst.id) + '" title="下移">↓</button>' +
      mergeBtn +
      '<button data-inst-edit="' + esc(inst.id) + '">修改</button>' +
      '<button data-card-copy="' + esc(inst.id) + '">复制</button>' +
      '<button data-inst-reset="' + esc(inst.id) + '" title="清除本卡覆盖层，回到模板当前版本">恢复默认</button>' +
      '<button data-inst-layout="' + esc(inst.id) + '" title="清空该卡片的布局">重置布局</button>' +
      saveTpl +
      '<button data-inst-del="' + esc(inst.id) + '" class="danger">删除</button>' +
      '</div>';
  }).join('');
  box.querySelectorAll('[data-inst-toggle]').forEach(b => b.onclick = () => {
    const r = findInst(b.dataset.instToggle); if (r) toggleInstance(r.inst);
  });
  box.querySelectorAll('[data-inst-up]').forEach(b => b.onclick = () => moveInstance(b.dataset.instUp, -1));
  box.querySelectorAll('[data-inst-down]').forEach(b => b.onclick = () => moveInstance(b.dataset.instDown, 1));
  box.querySelectorAll('[data-inst-edit]').forEach(b => b.onclick = () => {
    const r = findInst(b.dataset.instEdit); if (r) openInstanceEdit(r.c, r.inst);
  });
  box.querySelectorAll('[data-inst-merge]').forEach(b => b.onclick = () => openMergeDialog(b.dataset.instMerge));
  box.querySelectorAll('[data-inst-reset]').forEach(b => b.onclick = () => doResetParams(b.dataset.instReset));
  box.querySelectorAll('[data-inst-layout]').forEach(b => b.onclick = () => doResetLayout(b.dataset.instLayout));
  box.querySelectorAll('[data-inst-del]').forEach(b => b.onclick = () => doDeleteInstance(b.dataset.instDel));
  box.querySelectorAll('[data-card-copy]').forEach(b => b.onclick = () => doCopyCard(b.dataset.cardCopy));
  box.querySelectorAll('[data-card-save-tpl]').forEach(b => b.onclick = () => doSaveCardAsTemplate(b.dataset.cardSaveTpl));
}
function renderHiddenCards() {
  const box = $('hidden-cards');
  if (!box) return;
  const rows = instRows().filter(r => r.inst.enabled === false);
  if (!rows.length) { box.innerHTML = '<div class="pm-hint">暂无隐藏卡片</div>'; return; }
  box.innerHTML = rows.map(r => {
    const sync = r.inst.sync || {};
    const tpl = r.c._missingTemplate ? ' · <b style="color:var(--c-2)">模板缺失</b>' : '';
    return '<div class="pm-item"><span class="nm">' + esc(r.inst.label || r.inst.id) + '</span>' +
      '<span class="ty">' + esc(r.inst.id) + ' · ' + esc(r.c.name || r.c.id) + tpl + '</span>' +
      '<button data-hidden-restore="' + esc(r.inst.id) + '">恢复显示</button></div>';
  }).join('');
  box.querySelectorAll('[data-hidden-restore]').forEach(b => b.onclick = async () => {
    const d = await apiPost('/api/instance/toggle', {instanceId:b.dataset.hiddenRestore, enabled:true});
    pmMsg(d.msg || '', d.ok ? 'ok' : 'bad');
    if (d.ok) await reloadCfg();
  });
}
function mergeValueText(v, missing) {
  if (missing) return '（无）';
  if (v === null || v === undefined) return '（空）';
  if (typeof v === 'object') return JSON.stringify(v);
  return String(v);
}
function renderMergeRows() {
  const box = $('merge-list');
  if (!box) return;
  if (!mergeConflicts.length) {
    box.innerHTML = '<div class="pm-hint">没有冲突项；应用后会直接采用新模板，并保留本卡未冲突的改动。</div>';
    return;
  }
  box.innerHTML = mergeConflicts.map((c, i) => {
    const cur = mergeResolutions[c.path] || 'mine';
    return '<div class="merge-row">' +
      '<div class="mr-head"><b>' + esc(c.label) + '</b><span class="ty">' + esc(c.path) + '</span></div>' +
      '<div class="mr-vals"><span>本卡：<code>' + esc(mergeValueText(c.mine, c.mineMissing)) + '</code></span>' +
      '<span>新模板：<code>' + esc(mergeValueText(c.theirs, c.theirsMissing)) + '</code></span></div>' +
      '<div class="mr-pick">' +
      '<label><input type="radio" name="mr-' + i + '" data-mr-path="' + esc(c.path) + '" value="mine"' +
      (cur === 'mine' ? ' checked' : '') + '>保留本卡</label>' +
      '<label><input type="radio" name="mr-' + i + '" data-mr-path="' + esc(c.path) + '" value="theirs"' +
      (cur === 'theirs' ? ' checked' : '') + '>用新模板</label></div></div>';
  }).join('');
  box.querySelectorAll('[data-mr-path]').forEach(rb => rb.onchange = () => {
    if (rb.checked) mergeResolutions[rb.dataset.mrPath] = rb.value;
  });
}
async function openMergeDialog(cardId) {
  mergeCardId = cardId;
  mergeConflicts = [];
  mergeResolutions = {};
  $('merge-mask').classList.add('show');
  $('merge-title').textContent = '模板更新合并';
  $('merge-summary').textContent = '正在读取合并预览…';
  $('merge-list').innerHTML = '';
  $('merge-msg').textContent = '';
  const d = await apiPost('/api/card/merge/preview', {cardId});
  if (!d.ok) {
    $('merge-summary').textContent = d.msg || d.error || '读取失败';
    return;
  }
  mergeConflicts = d.conflicts || [];
  $('merge-title').textContent = '模板更新合并 · ' + (d.templateName || '');
  $('merge-summary').textContent = '模板「' + (d.templateName || '') + '」v' +
    (d.fromVersion || '?') + ' → v' + (d.toVersion || '?') + '；共 ' +
    mergeConflicts.length + ' 项冲突，默认「保留本卡」，可逐项或批量切换。';
  renderMergeRows();
}
function closeMergeDialog() {
  $('merge-mask').classList.remove('show');
  mergeCardId = null; mergeConflicts = []; mergeResolutions = {};
}
async function applyMergeDialog() {
  if (!mergeCardId) return;
  $('merge-msg').textContent = '正在应用合并…';
  const d = await apiPost('/api/card/merge', {cardId:mergeCardId, resolutions:mergeResolutions});
  if (!d.ok) { $('merge-msg').textContent = d.msg || d.error || '合并失败'; return; }
  $('merge-msg').textContent = d.msg || '合并完成';
  closeMergeDialog();
  await reloadCfg();
}
function toggleInstance(inst) {
  if (!inst || inst.state !== 'active') return;
  const next = inst.enabled === false;
  apiPost('/api/instance/toggle', {instanceId:inst.id, enabled:next}).then(async d => {
    pmMsg(d.msg || '', d.ok ? 'ok' : 'bad');
    if (d.ok) await reloadCfg();
  });
}
function renderPeekConfig() {
  const box = $('peek-cfg');
  if (!box) return;
  const rows = instRows().filter(r => r.inst.state === 'active' && r.inst.enabled !== false);
  if (!rows.length) { box.innerHTML = '<div class="pm-hint">暂无启用的实例</div>'; return; }
  box.innerHTML = rows.map(r => {
    const key = r.inst.id;
    const fs = (r.c.fields || []).filter(f => f.show !== false && f.label);
    if (!fs.length) return '';
    const cur = (layout[key] && Array.isArray(layout[key].peekFields)) ? layout[key].peekFields : [];
    return '<details class="peek-card"><summary>' + esc(r.inst.label || key) + ' <span class="ty">' + esc(r.c.name || '') + '</span></summary><div class="peek-fields">' +
      fs.map(f => '<label><input type="checkbox" data-peek="' + esc(key) + '" value="' + esc(f.label) + '"' +
        (cur.indexOf(f.label) >= 0 ? ' checked' : '') + '>' + esc(f.label) + '</label>').join('') +
      '</div></details>';
  }).join('') || '<div class="pm-hint">实例没有可显示的字段</div>';
  box.querySelectorAll('[data-peek]').forEach(cb => cb.onchange = async () => {
    const key = cb.dataset.peek;
    const r = findInst(key);
    const fs = ((r && r.c.fields) || []).filter(f => f.show !== false && f.label);
    const set = new Set((layout[key] && layout[key].peekFields) || []);
    if (cb.checked) set.add(cb.value); else set.delete(cb.value);
    layout[key] = layout[key] || {};
    layout[key].peekFields = fs.filter(f => set.has(f.label)).map(f => f.label);
    await persistProfile();
    load();
  });
}
function renderSpanConfig() {
  const box = $('span-cfg');
  if (!box) return;
  const rows = instRows().filter(r => r.inst.state === 'active' && r.inst.enabled !== false);
  if (!rows.length) { box.innerHTML = '<div class="pm-hint">暂无启用的实例</div>'; return; }
  box.innerHTML = rows.map(r => {
    const key = r.inst.id;
    const cur = Number((layout[key] && layout[key].span) || defaultSpan(key));
    const cols = clampCols((layout[key] || {}).cols || 1);
    return '<div class="span-row"><span>' + esc(r.inst.label || key) + ' <span class="ty">' + esc(r.c.name || '') + '</span></span><span class="span-sels">' +
      '<select data-cols="' + esc(key) + '" title="瀑布模式占几列（宽度）">' + colOptions(cols) + '</select>' +
      '<select data-span="' + esc(key) + '" title="瀑布模式占几行（高度）">' +
      [1,2,3,4,5].map(n => '<option value="' + n + '"' + (cur === n ? ' selected' : '') + '>' + n + ' 行</option>').join('') +
      '</select></span></div>';
  }).join('');
  box.querySelectorAll('[data-cols]').forEach(sel => sel.onchange = async () => {
    const key = sel.dataset.cols;
    layout[key] = layout[key] || {};
    layout[key].cols = clampCols(sel.value);
    await persistProfile();
    load();
  });
  box.querySelectorAll('[data-span]').forEach(sel => sel.onchange = async () => {
    const key = sel.dataset.span;
    layout[key] = layout[key] || {};
    layout[key].span = Number(sel.value);
    await persistProfile();
    load();
  });
}
async function moveInstance(id, dir) {
  const rows = instRows();
  const row = rows.find(r => r.inst.id === id);
  if (!row) return;
  const same = rows.filter(r => r.c.id === row.c.id).map(r => r.inst.id);
  const k = same.indexOf(id);
  const target = same[k + dir];
  if (!target) return;
  const flat = rows.map(r => r.inst.id);
  const i = flat.indexOf(id), j = flat.indexOf(target);
  flat[i] = target; flat[j] = id;
  try {
    const d = await (await fetch('/api/instance/order', {method:'POST',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify({order:flat})})).json();
    pmMsg(d.msg, d.ok ? 'ok' : 'bad');
    if (d.ok) await reloadCfg();
  } catch (e) { pmMsg('顺序保存失败：' + e.message, 'bad'); }
}
function showCfgPane(name) {
  // 从实际渲染出的 Tab 推导合法页签，避免新增页签时漏加导致点不动
  const names = Array.from(document.querySelectorAll('#cfg-tabs .cfg-tab'))
    .map(b => b.dataset.pane);
  const pane = names.includes(name) ? name : 'general';
  document.querySelectorAll('#cfg-tabs .cfg-tab').forEach(b =>
    b.classList.toggle('active', b.dataset.pane === pane));
  document.querySelectorAll('#cfg-panes .cfg-pane').forEach(p =>
    p.classList.toggle('active', p.dataset.pane === pane));
  try { localStorage.setItem('svcCfgPane', pane); } catch (e) {}
  const box = $('cfg-panes'); if (box) box.scrollTop = 0;
  if (['repo','plugins','theme','backup'].includes(pane) &&
      Date.now() - lastUpdateCheck > 30000) checkAllUpdates(true);
  if (pane === 'backup') loadBackups();
  if (pane === 'schemes') { renderSchemeList(); refreshSchemeData(); }
}
$('cfg-tabs').addEventListener('click', e => {
  const b = e.target.closest('.cfg-tab'); if (b) showCfgPane(b.dataset.pane);
});
async function openMgr() {
  $('mask').classList.add('show'); pmMsg('');
  let last = 'general';
  try { last = localStorage.getItem('svcCfgPane') || 'general'; } catch (e) {}
  showCfgPane(last);
  try {
    const d = await (await fetch('/api/plugins', {cache:'no-store'})).json();
    cfgList = d.plugins || []; globalRefreshMs = d.refreshMs || 5000;
    renderList(); renderPeekConfig(); renderSpanConfig(); loadRepos();
  } catch (e) { pmMsg('读取配置失败：' + e.message, 'bad'); }
  await loadThemesForEditor();
  loadBackups();
  checkAllUpdates(true);
  // 「访问需要密码」开着但还没设密码：本机首次打开配置面板时自动弹设置弹窗
  if (REQUIRE_TOKEN && !HAS_PASSWORD && IS_LOCAL && !pwAutoPrompted) {
    pwAutoPrompted = true;
    openPwDialog();
  }
}
function closeMgr() { $('mask').classList.remove('show'); hideEdit(); hideThemeEdit(); closeCfgPop(); }
function hideEdit() { $('pm-edit-mask').classList.remove('show'); editFile = null; editCfg = null; editInstance = null; $('mode-form').style.display = ''; $('mode-json').style.display = ''; }
function field(label, html) { return '<div class="pm-row"><label>' + esc(label) + '</label>' + html + '</div>'; }
const FMT_OPTS = ['text','bool','mb','pct','uptime','service','json','count','online'];
const IND_OPTS = [['','自动'],['bar','长条'],['ring','圆形'],['none','无']];
function rowsHtml(items, kind) {
  const list = items || [], isField = kind === 'field';
  if (!list.length) return '<div class="pm-hint">暂无条目，点「＋ 添加」。</div>';
  return '<div>' + list.map((f, i) =>
    '<div class="erow' + (isField ? ' fieldrow' : '') + '" data-i="' + i + '" data-raw="' +
      esc(JSON.stringify(f)) + '"' +
      (isField ? '' :
        (f.dot ? ' data-dot="1"' : '') + (f.bar ? ' data-bar="1"' : '') +
        (f.num ? ' data-num="1"' : '')) + '">' +
      '<input type="text" class="e-label" value="' + esc(f.label || '') + '" placeholder="显示名">' +
      '<input type="text" class="e-path" value="' + esc(f.from || f.path || '') + '" placeholder="step.path">' +
      '<select class="e-fmt">' + FMT_OPTS.map(o => '<option value="' + o + '"' +
        ((f.format || 'text') === o ? ' selected' : '') + '>' + o + '</option>').join('') + '</select>' +
      (isField ? '<select class="e-ind">' + IND_OPTS.map(([v, t]) =>
        '<option value="' + v + '"' + ((f.indicator || '') === v ? ' selected' : '') + '>' + t + '</option>').join('') + '</select>' +
        '<input type="text" class="e-bar" value="' + esc(f.bar === true ? 'true' : (f.bar == null ? '' : String(f.bar))) +
          '" placeholder="百分比路径" title="长条/圆环的百分比：true=用自身值，或填路径如 sys.memPct">' : '') +
      '<label class="mini"><input type="checkbox" class="e-show"' + (f.show !== false ? ' checked' : '') + '>显示</label>' +
      '<button type="button" class="e-del" title="删除">×</button>' +
    '</div>').join('') + '</div>';
}
function bindRows(id, items) {
  const el = $(id);
  if (!el) return;
  el.querySelectorAll('.e-del').forEach(b => b.onclick = () => {
    const i = +b.parentElement.dataset.i; items.splice(i, 1); renderForm();
  });
}
function tableBlockFormHtml(t, i) {
  t = t || {};
  return '<div class="pm-group table-def" data-table="' + i + '" data-raw="' +
    esc(JSON.stringify(t)) + '">' +
    '<div class="pm-row"><label>表标题</label><div class="table-head-row">' +
      '<input type="text" class="t-title" value="' + esc(t.title || '') + '" placeholder="可选，例如：共享文件夹">' +
      '<button type="button" class="t-del">删除表</button></div></div>' +
    field('取数路径 from', '<input type="text" class="t-from" value="' + esc(t.from || '') +
      '" placeholder="folders.rows">') +
    field('表格列 columns', '<div class="t-cols">' + rowsHtml(t.columns || [], 'col') + '</div>') +
    '<div class="pm-actions"><button type="button" class="t-add-col">＋ 添加列</button>' +
      '<label class="mini"><input type="checkbox" class="t-show"' +
      (t.show !== false ? ' checked' : '') + '>显示这张表</label></div>' +
    '</div>';
}
function tablesFormHtml(tables) {
  const list = Array.isArray(tables) ? tables : [];
  return '<div id="f-tables">' + list.map((t, i) => tableBlockFormHtml(t, i)).join('') + '</div>' +
    '<div class="pm-actions"><button type="button" id="f-add-table">＋ 添加表格</button></div>' +
    '<div class="pm-hint">每张表独立设置标题、取数路径、列和显示开关；按上面的顺序依次渲染。' +
      '列同样有「显示」开关，可临时隐藏某一列。</div>';
}
function bindTableEditors(onChange) {
  const wrap = $('f-tables');
  if (!wrap) return;
  const bindCols = box => {
    box.querySelectorAll('.t-cols .e-del').forEach(b => b.onclick = () => {
      b.parentElement.remove();
      if (onChange) onChange();
    });
  };
  wrap.querySelectorAll('.table-def').forEach(box => {
    bindCols(box);
    const add = box.querySelector('.t-add-col');
    if (add) add.onclick = () => {
      const cols = box.querySelector('.t-cols');
      let host = cols.querySelector('.erow');
      host = host ? host.parentElement : null;
      if (!host) {
        cols.innerHTML = '';
        host = document.createElement('div');
        cols.appendChild(host);
      }
      const holder = document.createElement('div');
      holder.innerHTML = rowsHtml([{label:'', path:'', format:'text', show:true}], 'col');
      const row = holder.querySelector('.erow');
      if (row) { host.appendChild(row); bindCols(box); }
      if (onChange) onChange();
    };
    const del = box.querySelector('.t-del');
    if (del) del.onclick = () => { box.remove(); if (onChange) onChange(); };
  });
  const addT = $('f-add-table');
  if (addT) addT.onclick = () => {
    const holder = document.createElement('div');
    holder.innerHTML = tableBlockFormHtml(
      {title:'', from:'', columns:[{label:'', path:'', format:'text', show:true}], show:true},
      wrap.querySelectorAll('.table-def').length);
    const block = holder.firstElementChild;
    if (block) wrap.appendChild(block);
    bindTableEditors(onChange);
    if (onChange) onChange();
  };
}
function readTables() {
  const wrap = $('f-tables');
  if (!wrap) return [];
  const out = [];
  wrap.querySelectorAll('.table-def').forEach(box => {
    let t = {};
    try { t = JSON.parse(box.dataset.raw || '{}') || {}; } catch (e) { t = {}; }
    const titleEl = box.querySelector('.t-title');
    const fromEl = box.querySelector('.t-from');
    t.title = titleEl ? titleEl.value.trim() : '';
    t.from = fromEl ? fromEl.value.trim() : '';
    t.columns = Array.from(box.querySelectorAll('.t-cols .erow')).map(r => {
      let o = {};
      try { o = JSON.parse(r.dataset.raw || '{}') || {}; } catch (e) { o = {}; }
      o.label = r.querySelector('.e-label').value.trim();
      o.path = r.querySelector('.e-path').value.trim();
      o.format = r.querySelector('.e-fmt').value;
      o.show = r.querySelector('.e-show').checked;
      if (r.dataset.dot) o.dot = true; else delete o.dot;
      if (r.dataset.bar) o.bar = true; else delete o.bar;
      if (r.dataset.num) o.num = true; else delete o.num;
      return o;
    });
    const show = box.querySelector('.t-show');
    if (show) t.show = show.checked;
    if (t.title || t.from || t.columns.length) out.push(t);
  });
  return out;
}
function tablesFromCfg(c) {
  if (Array.isArray(c.tables)) return c.tables;
  return c.table && typeof c.table === 'object' ? [c.table] : [];
}
function panelRows(p) {
  if (p && p.table && Array.isArray(p.table.rows)) return p.table.rows;
  const list = p && Array.isArray(p.tables) ? p.tables : [];
  for (const t of list) if (t && Array.isArray(t.rows)) return t.rows;
  return [];
}
function varKind(v) {
  if (Array.isArray(v) || (v !== null && typeof v === 'object')) return 'json';
  if (typeof v === 'number') return 'number';
  if (typeof v === 'boolean') return 'bool';
  return 'text';
}
function varText(v) {
  const k = varKind(v);
  if (k === 'json') return JSON.stringify(v, null, 2);
  if (k === 'bool') return v ? 'true' : 'false';
  return v == null ? '' : String(v);
}
function coerceVar(text, kind) {
  const t = String(text == null ? '' : text);
  if (kind === 'json') {
    if (!t.trim()) return undefined;
    try { return JSON.parse(t); }
    catch (e) { throw new Error('JSON 无效：' + e.message); }
  }
  if (kind === 'number') {
    if (!t.trim()) return undefined;
    const n = Number(t);
    if (isNaN(n)) throw new Error('不是有效数字');
    return n;
  }
  if (kind === 'bool') return t.trim().toLowerCase() === 'true';
  return t;
}
function varsHtml(items) {
  const list = items || [];
  if (!list.length) return '<div class="pm-hint">暂无额外参数，点「＋ 添加参数」。</div>';
  return '<div>' + list.map((v, i) => {
    const kind = v.kind || varKind(v.value);
    const val = v.display != null ? v.display : varText(v.value);
    const ctrl = kind === 'json'
      ? '<textarea class="v-val" spellcheck="false">' + esc(val) + '</textarea>'
      : (kind === 'bool'
        ? '<select class="v-val"><option value="true"' + (val === 'true' ? ' selected' : '') +
          '>true</option><option value="false"' + (val !== 'true' ? ' selected' : '') + '>false</option></select>'
        : '<input type="' + (kind === 'number' ? 'number' : 'text') + '" class="v-val" value="' +
          esc(val) + '" step="any">');
    return '<div class="erow vrow' + (kind === 'json' ? ' vjson' : '') + '" data-i="' + i +
      '" data-kind="' + kind + '">' +
      '<input type="text" class="v-key" value="' + esc(v.key || '') + '" placeholder="参数名">' +
      ctrl +
      '<button type="button" class="v-del" title="删除">×</button>' +
    '</div>';
  }).join('') + '</div>';
}
function readVars() {
  const el = $('f-vars'), o = {};
  if (!el) return o;
  el.querySelectorAll('.erow').forEach(r => {
    const k = r.querySelector('.v-key').value.trim();
    if (!k) return;
    const kind = r.dataset.kind || 'text';
    let v;
    try { v = coerceVar(r.querySelector('.v-val').value, kind); }
    catch (e) { throw new Error('参数 ' + k + '：' + e.message); }
    if (v !== undefined) o[k] = v;
  });
  return o;
}
function inputOptionValue(opt) {
  return (opt != null && typeof opt === 'object') ? opt.value : opt;
}
function inputOptionLabel(opt) {
  return (opt != null && typeof opt === 'object')
    ? (opt.label != null ? opt.label : opt.value) : opt;
}
function inputsHtml(defs, vars, dyn) {
  const list = defs || [];
  if (!list.length) return '';
  return '<div>' + list.map((inp, i) => {
    const key = String(inp.key);
    const has = vars && Object.prototype.hasOwnProperty.call(vars, key);
    const val = has ? vars[key] : inp.default;
    const type = String(inp.type || 'text').toLowerCase();
    const ph = inp.placeholder != null ? ' placeholder="' + esc(inp.placeholder) + '"' : '';
    let ctrl;
    if (type === 'multiselect') {
      const opts = (dyn && Array.isArray(dyn[key]) ? dyn[key] : (Array.isArray(inp.options) ? inp.options : []))
        .map(o => ({value:inputOptionValue(o), label:inputOptionLabel(o)}));
      const picked = Array.isArray(val) ? new Set(val.map(String)) : null;
      const on = o => picked === null || picked.has(String(o.value));
      const n = opts.filter(on).length;
      ctrl = '<div class="ms" data-ms-key="' + esc(key) + '">' +
        (opts.length
          ? '<table class="target-table"><thead><tr><th>目标</th><th>显示</th></tr></thead><tbody>' +
            opts.map(o => '<tr><td>' + esc(String(o.label)) + '</td><td><label class="mini">' +
              '<input type="checkbox" class="ms-cb" value="' + esc(String(o.value)) + '"' +
              (on(o) ? ' checked' : '') + '>显示</label></td></tr>').join('') + '</tbody></table>'
          : '<div class="pm-hint">暂无可选目标（等待取数结果）</div>') +
        '<div class="pm-actions"><button type="button" data-ms-all>全部显示</button>' +
        '<button type="button" data-ms-none>全部隐藏</button>' +
        '<span class="ty" data-ms-count>已选 ' + n + ' / ' + opts.length + '</span></div></div>';
    } else if (type === 'select') {
      const opts = (Array.isArray(inp.options) ? inp.options : []).map(o => {
        const v = inputOptionValue(o);
        const lab = inputOptionLabel(o);
        const sv = JSON.stringify(v === undefined ? '' : v);
        const hit = has ? JSON.stringify(val) === sv : JSON.stringify(inp.default) === sv;
        return '<option value="' + i + '" data-json="' + esc(sv) + '"' +
          (hit ? ' selected' : '') + '>' + esc(String(lab)) + '</option>';
      }).join('');
      ctrl = '<select class="in-val" data-key="' + esc(key) + '" data-type="select">' + opts + '</select>';
    } else if (type === 'number') {
      const attrs = ['min', 'max', 'step'].filter(k => inp[k] != null)
        .map(k => ' ' + k + '="' + esc(String(inp[k])) + '"').join('');
      const sv = (val == null || val === '') ? '' : String(val);
      ctrl = '<input type="number" class="in-val" data-key="' + esc(key) +
        '" data-type="number" value="' + esc(sv) + '"' + attrs + ph + '>';
    } else if (type === 'json') {
      const sv = val == null ? '' : JSON.stringify(val, null, 2);
      ctrl = '<textarea class="in-val" data-key="' + esc(key) +
        '" data-type="json" spellcheck="false"' + ph + '>' + esc(sv) + '</textarea>';
    } else {
      const sv = val == null ? '' : String(val);
      ctrl = '<input type="' + (type === 'password' ? 'password' : 'text') +
        '" class="in-val" data-key="' + esc(key) + '" data-type="' +
        (type === 'password' ? 'password' : 'text') + '" value="' + esc(sv) + '"' +
        ph + ' autocomplete="off">';
    }
    return '<div class="in-row"><label>' + esc(inp.label || key) + '</label>' + ctrl +
      (inp.hint ? '<div class="pm-hint">' + esc(inp.hint) + '</div>' : '') + '</div>';
  }).join('') + '</div>';
}
function bindMultiselects() {
  const box = $('f-inputs');
  if (!box) return;
  box.querySelectorAll('.ms').forEach(ms => {
    const cbs = Array.from(ms.querySelectorAll('.ms-cb'));
    const cnt = ms.querySelector('[data-ms-count]');
    const refresh = () => {
      if (cnt) cnt.textContent = '已选 ' + cbs.filter(cb => cb.checked).length + ' / ' + cbs.length;
    };
    cbs.forEach(cb => cb.onchange = refresh);
    const all = ms.querySelector('[data-ms-all]'), none = ms.querySelector('[data-ms-none]');
    if (all) all.onclick = () => { cbs.forEach(cb => cb.checked = true); refresh(); };
    if (none) none.onclick = () => { cbs.forEach(cb => cb.checked = false); refresh(); };
  });
}
function readInputs() {
  const box = $('f-inputs'), o = {};
  if (!box) return o;
  box.querySelectorAll('.ms[data-ms-key]').forEach(ms => {
    const key = ms.dataset.msKey || '';
    const cbs = Array.from(ms.querySelectorAll('.ms-cb'));
    if (!key || !cbs.length) return;
    const vals = cbs.filter(cb => cb.checked).map(cb => cb.value);
    o[key] = vals.length === cbs.length ? null : vals;
  });
  box.querySelectorAll('.in-val').forEach(el => {
    const key = el.dataset.key || '';
    if (!key) return;
    const type = el.dataset.type || 'text';
    if (type === 'select') {
      const opt = el.options[el.selectedIndex];
      const raw = opt ? opt.dataset.json : '';
      if (raw != null && raw !== '') {
        try { o[key] = JSON.parse(raw); return; } catch (e) {}
      }
      o[key] = el.value;
      return;
    }
    const text = el.value;
    if (type === 'number') {
      if (!text.trim()) return;
      const n = Number(text);
      if (isNaN(n)) throw new Error('参数 ' + key + ' 不是有效数字');
      o[key] = n;
      return;
    }
    if (type === 'json') {
      if (!text.trim()) return;
      try { o[key] = JSON.parse(text); }
      catch (e) { throw new Error('参数 ' + key + ' 的 JSON 无效：' + e.message); }
      return;
    }
    if (text !== '') o[key] = text;
  });
  return o;
}
// 常用城市中文 → 拼音（Open-Meteo 对中文索引不全，拼音能命中主城市）
const CITY_PINYIN = {
  '北京':'Beijing','上海':'Shanghai','广州':'Guangzhou','深圳':'Shenzhen','佛山':'Foshan',
  '东莞':'Dongguan','珠海':'Zhuhai','中山':'Zhongshan','惠州':'Huizhou','汕头':'Shantou',
  '杭州':'Hangzhou','南京':'Nanjing','苏州':'Suzhou','无锡':'Wuxi','宁波':'Ningbo',
  '成都':'Chengdu','重庆':'Chongqing','武汉':'Wuhan','长沙':'Changsha','郑州':'Zhengzhou',
  '西安':'Xian','天津':'Tianjin','青岛':'Qingdao','济南':'Jinan','厦门':'Xiamen',
  '福州':'Fuzhou','合肥':'Hefei','南昌':'Nanchang','昆明':'Kunming','贵阳':'Guiyang',
  '南宁':'Nanning','海口':'Haikou','三亚':'Sanya','大连':'Dalian','沈阳':'Shenyang',
  '哈尔滨':'Harbin','长春':'Changchun','太原':'Taiyuan','石家庄':'Shijiazhuang',
  '兰州':'Lanzhou','西宁':'Xining','银川':'Yinchuan','乌鲁木齐':'Urumqi','拉萨':'Lhasa',
  '呼和浩特':'Hohhot','常州':'Changzhou','温州':'Wenzhou','泉州':'Quanzhou','烟台':'Yantai'
};
async function fetchCity(url) {
  try {
    const r = await fetch(url, {cache:'no-store'});
    const d = await r.json();
    return (d && d.results) || [];
  } catch (e) { return []; }
}
async function doCitySearch() {
  const q = ($('city-q').value || '').trim();
  const box = $('city-results');
  if (!q) { box.innerHTML = '<div class="pm-hint">请输入城市名</div>'; return; }
  box.innerHTML = '<div class="pm-hint">搜索中…</div>';
  const queries = [q];
  if (!/[a-zA-Z]/.test(q)) {
    if (!/市$/.test(q)) queries.push(q + '市');
    if (CITY_PINYIN[q.replace(/市$/, '')]) queries.push(CITY_PINYIN[q.replace(/市$/, '')]);
  }
  const batches = await Promise.all(queries.map(name =>
    fetchCity('https://geocoding-api.open-meteo.com/v1/search?name=' +
      encodeURIComponent(name) + '&count=8&language=zh&format=json')));
  const seen = {}, list = [];
  batches.flat().forEach(x => {
    const k = x.latitude.toFixed(2) + ',' + x.longitude.toFixed(2);
    if (seen[k]) return;
    seen[k] = 1;
    list.push({name:x.name, admin:(x.admin1 || '') + (x.admin2 ? ' ' + x.admin2 : ''),
               pop:x.population || 0, lat:x.latitude, lon:x.longitude});
  });
  list.sort((a, b) => b.pop - a.pop);
  if (!list.length) {
    box.innerHTML = '<div class="pm-hint">没找到候选，试试拼音（如 Foshan）或直接在上方参数手填经纬度。</div>';
    return;
  }
  box.innerHTML = list.map((x, i) =>
    '<button type="button" class="city-opt" data-i="' + i + '">' + esc(x.name) +
      (x.admin ? ' · ' + esc(x.admin) : '') +
      '<span>' + (x.pop ? '人口 ' + (x.pop / 10000).toFixed(0) + ' 万 · ' : '') +
      x.lat.toFixed(4) + ', ' + x.lon.toFixed(4) + '</span></button>').join('');
  box.querySelectorAll('.city-opt').forEach(b => b.onclick = () => {
    const x = list[+b.dataset.i];
    const wrap = $('f-vars');
    const shown = x.name + (x.admin ? '（' + x.admin.trim() + '）' : '');
    const setVal = (key, val) => {
      const inp = document.querySelector('#f-inputs .in-val[data-key="' + key + '"]');
      if (inp) { inp.value = val; return; }
      const rows = wrap.querySelectorAll('.vrow');
      for (const r of rows) {
        if (r.querySelector('.v-key').value.trim() === key) {
          r.querySelector('.v-val').value = val; return;
        }
      }
      const row = document.createElement('div');
      row.className = 'erow vrow';
      row.dataset.kind = 'text';
      row.innerHTML = '<input type="text" class="v-key" value="' + key + '">' +
        '<input type="text" class="v-val" value="' + val + '">' +
        '<button type="button" class="v-del" title="删除">×</button>';
      wrap.appendChild(row);
      row.querySelector('.v-del').onclick = () => { row.remove(); };
    };
    setVal('city', shown);
    setVal('lat', x.lat.toFixed(4));
    setVal('lon', x.lon.toFixed(4));
    $('city-results').innerHTML = '<div class="pm-hint">已填入 ' + esc(shown) +
      '（' + x.lat.toFixed(4) + ', ' + x.lon.toFixed(4) + '）→ 点下方「保存」生效。</div>';
  });
}
function renderForm() {
  if (editInstance) {
    if (editInstance.mode === 'card') renderCardForm();
    else renderInstanceForm();
    return;
  }
  const c = editCfg || {};
  const inputDefs = (Array.isArray(c.inputs) ? c.inputs : []).filter(x => x && x.key);
  const declared = new Set(inputDefs.map(x => String(x.key)));
  const varRows = Object.entries(c.vars && typeof c.vars === 'object' ? c.vars : {})
                        .filter(([k]) => !declared.has(k))
                        .map(([k, v]) => ({key:k, value:v, kind:varKind(v), display:varText(v)}));
  let h = '';
  h += field('显示名称', '<input type="text" id="f-name" value="' + esc(c.name || '') + '">');
  h += field('插件 ID（仅字母数字下划线连字符）',
    '<input type="text" id="f-file" value="' + esc(editFile || '') + '">');
  h += '<div class="pm-row"><label class="chk"><input type="checkbox" id="f-enabled"' +
       (c.enabled !== false ? ' checked' : '') + '> 启用此模板（不影响已派生卡片的取数）</label></div>';
  h += '<div class="pm-row"><label class="chk"><input type="checkbox" id="f-full"' +
       (c.full ? ' checked' : '') + '> 整行显示（表格建议勾选）</label></div>';

  const globalSec = Math.max(1, Math.round((globalRefreshMs || 5000) / 1000));
  const ivRaw = Math.floor(Number(c.interval) || 0);
  h += '<div class="pm-row"><label>刷新间隔（秒）</label>' +
    '<input type="number" min="0" step="1" id="f-interval" value="' +
      (ivRaw > 0 ? ivRaw : '') + '" placeholder="0 = 跟随全局（' + globalSec + ' 秒）">' +
    '<div class="pm-hint" id="f-interval-eff">当前生效：' +
      (ivRaw > 0 ? ivRaw + ' 秒' : globalSec + ' 秒（跟随全局）') + '</div></div>';

  if (inputDefs.length) {
    h += '<div class="pm-group"><div class="gt">插件参数 inputs</div>' +
      '<div id="f-inputs">' + inputsHtml(inputDefs, c.vars || {}) + '</div>' +
      '<div class="pm-hint">控件类型由插件 inputs 声明（text / select / number / password / json）。' +
        '值会写回 vars；留空则运行时使用声明里的 default，实例或用户值优先。</div></div>';
  }
  const hasCity = (c.vars && 'city' in c.vars) || declared.has('city');
  h += '<div class="pm-group"><div class="gt">其他参数 vars</div>' +
    '<div id="f-vars">' + varsHtml(varRows) + '</div>' +
    '<div class="pm-actions"><button type="button" id="f-add-var">＋ 添加参数</button></div>' +
    '<div class="pm-hint">在步骤、字段里用 {{vars.名称}} 引用；数值保持数字，数组/对象用 JSON 文本编辑。</div>' +
    (hasCity ?
      '<div class="city-search"><input type="text" id="city-q" placeholder="输入城市名，如 佛山 / Foshan">' +
        '<button type="button" id="city-go">搜索城市</button></div>' +
      '<div id="city-results"></div>' +
      '<div class="pm-hint">搜到候选后点一下，自动填入 city / lat / lon。中文名会同时尝试加「市」和拼音查询；' +
        '若候选里没有想要的，可直接在上方参数里手填经纬度。</div>' : '') +
    '</div>';

  h += '<div class="pm-group"><div class="gt">取数步骤 steps</div>' +
    field('步骤 JSON（数组）', '<textarea id="f-steps" style="min-height:150px">' +
      esc(JSON.stringify(c.steps || [], null, 2)) + '</textarea>') +
    '<div class="pm-actions">' +
      '<button type="button" data-tpl="http">＋ HTTP</button>' +
      '<button type="button" data-tpl="command">＋ 命令</button>' +
      '<button type="button" data-tpl="service">＋ Windows 服务</button>' +
      '<button type="button" data-tpl="file">＋ 读文件</button>' +
      '<button type="button" data-tpl="foreach">＋ 循环</button>' +
    '</div>' +
    '<div class="pm-hint">步骤按顺序执行，结果用 id 引用。字符串里写 {{step.path}} 可取前序值。' +
      'cache 为缓存秒数，命令类建议填 30，版本类可填 86400。</div></div>';

  h += '<div class="pm-group"><div class="gt">显示字段 fields（控制显示 / 不显示）</div>' +
    '<div id="f-fields">' + rowsHtml(c.fields, 'field') + '</div>' +
    '<div class="pm-actions"><button type="button" id="f-add-field">＋ 添加字段</button></div>' +
    '<div class="pm-hint">「显示名」是卡片上的标签；「step.path」是取值路径，如 ver._text 或 svc.rows.0.status；' +
      '指示器可选自动/长条/圆形/无（圆形用 bar 数值作百分比）；取消勾选「显示」即隐藏该字段。' +
      '复合展示可在 JSON 高级模式里给字段加 template（如 {{w.temp}}℃ / {{w.humidity}}%）或 parts 数组；' +
      '加工管道用顶层 process 数组（或 step 内 process），支持 map / threshold_switch / ' +
      'regex_replace / regex_match / resolve_template / json_path（动态 JSON 路径）。' +
      '单位、bar 路径、阈值和 colorMode（gradient/level/tone，控制条与环的用色方式）在 JSON 高级模式里设置。' +
      '</div></div>';

  h += '<div class="pm-group"><div class="gt">在线判断 online</div>' +
    field('规则 JSON（可留空）', '<textarea id="f-online" style="min-height:70px">' +
      esc(c.online ? JSON.stringify(c.online, null, 2) : '') + '</textarea>') +
    '<div class="pm-hint">例：{"from":"svc.rows.0.status","equals":"Running"}；' +
      '留空则「取数无错误即在线」。也支持 {"all":[...]} / {"any":[...]}。</div></div>';

  h += '<div class="pm-group"><div class="gt">表格 tables（可多张）</div>' +
    tablesFormHtml(tablesFromCfg(c)) + '</div>';

  $('pm-form').innerHTML = h;
  if ($('f-interval')) {
    $('f-interval').addEventListener('input', () => {
      const n = Math.floor(Number($('f-interval').value) || 0);
      $('f-interval-eff').textContent = n > 0
        ? '当前生效：' + n + ' 秒'
        : '当前生效：' + globalSec + ' 秒（跟随全局）';
    });
  }
  $('f-vars').querySelectorAll('.v-del').forEach(b =>
    b.onclick = () => b.parentElement.remove());
  $('f-add-var').onclick = () => {
    const wrap = $('f-vars');
    if (wrap.querySelector('.pm-hint')) wrap.innerHTML = '';
    const row = document.createElement('div');
    row.className = 'erow vrow';
    row.dataset.kind = 'text';
    row.innerHTML = '<input type="text" class="v-key" value="" placeholder="参数名">' +
      '<input type="text" class="v-val" value="" placeholder="值">' +
      '<button type="button" class="v-del" title="删除">×</button>';
    wrap.appendChild(row);
    row.querySelector('.v-del').onclick = () => row.remove();
    row.querySelector('.v-key').focus();
  };
  if ($('city-go')) {
    $('city-go').onclick = () => doCitySearch();
    $('city-q').onkeydown = ev => { if (ev.key === 'Enter') doCitySearch(); };
  }
  bindRows('f-fields', c.fields = c.fields || []);
  c.tables = tablesFromCfg(c);
  bindTableEditors(() => { c.tables = readTables(); delete c.table; });
  $('f-add-field').onclick = () => { c.fields.push({label:'', from:'', format:'text', show:true}); renderForm(); };
  $('pm-form').querySelectorAll('[data-tpl]').forEach(b => b.onclick = () => {
    const t = b.dataset.tpl;
    const tpls = {
      http:{type:'http', id:'api', url:'http://127.0.0.1:8080/api/status', parse:'json', cache:10},
      command:{type:'command', id:'out', cmd:'echo hello', parse:'text', cache:30},
      service:{type:'service', id:'svc', services:['ServiceName'], cache:5},
      file:{type:'file', id:'cfg', path:'C:\\path\\to\\file', parse:'text'},
      foreach:{type:'foreach', id:'list', from:'api.items', as:'item',
               step:{type:'http', id:'row', url:'http://127.0.0.1/api/{{item.id}}', parse:'json'},
               collect:{label:'{{item.name}}', value:'{{row.value}}'}}
    };
    const arr = readSteps(); arr.push(tpls[t]);
    $('f-steps').value = JSON.stringify(arr, null, 2);
  });
}
function renderInstanceForm() {
  const t = editInstance.template || {};
  const inst = editInstance.inst || {};
  const params = inst.params || {};
  const inputDefs = (Array.isArray(t.inputs) ? t.inputs : []).filter(x => x && x.key);
  const declared = new Set(inputDefs.map(x => String(x.key)));
  const varRows = Object.entries(params).filter(([k]) => !declared.has(k))
    .map(([k, v]) => ({key:k, value:v, kind:varKind(v), display:varText(v)}));
  const globalSec = Math.max(1, Math.round((globalRefreshMs || 5000) / 1000));
  const ivRaw = Math.floor(Number(inst.interval) || 0);
  let h = '';
  h += field('插件', '<input type="text" value="' + esc((t.name || '') + ' · ' + (t.id || '')) + '" disabled>');
  h += field('实例名称（卡片标题）', '<input type="text" id="i-label" value="' + esc(inst.label || '') + '">');
  h += '<div class="pm-row"><label class="chk"><input type="checkbox" id="i-enabled"' +
       (inst.enabled !== false ? ' checked' : '') + '> 启用此实例</label></div>';
  h += '<div class="pm-row"><label>刷新间隔（秒）</label>' +
    '<input type="number" min="0" step="1" id="i-interval" value="' + (ivRaw > 0 ? ivRaw : '') +
    '" placeholder="0 = 跟随全局（' + globalSec + ' 秒）">' +
    '<div class="pm-hint">当前生效：' + (ivRaw > 0 ? ivRaw + ' 秒' : globalSec + ' 秒（跟随全局）') + '</div></div>';
  if (inputDefs.length) {
    const dyn = {};
    if (t.targets && t.targets.param) dyn[t.targets.param] = targetOptionsFor(t);
    h += '<div class="pm-group"><div class="gt">实例参数 inputs</div>' +
      '<div id="f-inputs">' + inputsHtml(inputDefs, params, dyn) + '</div>' +
      '<div class="pm-hint">只影响当前实例；留空则使用模板默认值。</div></div>';
  }
  h += '<div class="pm-group"><div class="gt">其他参数 vars</div>' +
    '<div id="f-vars">' + varsHtml(varRows) + '</div>' +
    '<div class="pm-actions"><button type="button" id="f-add-var">＋ 添加参数</button></div>' +
    '<div class="pm-hint">用于步骤中的 {{vars.名称}}。模板逻辑与字段请在「模板设置」里修改，不会影响其他实例。</div></div>';
  $('pm-form').innerHTML = h;
  $('f-vars').querySelectorAll('.v-del').forEach(b => b.onclick = () => b.parentElement.remove());
  $('f-add-var').onclick = () => {
    const wrap = $('f-vars');
    if (wrap.querySelector('.pm-hint')) wrap.innerHTML = '';
    const row = document.createElement('div');
    row.className = 'erow vrow'; row.dataset.kind = 'text';
    row.innerHTML = '<input type="text" class="v-key" value="" placeholder="参数名">' +
      '<input type="text" class="v-val" value="" placeholder="值">' +
      '<button type="button" class="v-del" title="删除">×</button>';
    wrap.appendChild(row);
    row.querySelector('.v-del').onclick = () => row.remove();
    row.querySelector('.v-key').focus();
  };
  bindMultiselects();
}
function cardTargetRows(definition, cardId) {
  const detail = (editInstance.card && editInstance.card.targets) || {};
  const meta = definition.targets || {};
  let selected = detail.selected;
  if (!Array.isArray(selected)) {
    selected = editInstance && editInstance.settings && Array.isArray(editInstance.settings.selectedTargets)
      ? editInstance.settings.selectedTargets.map(String) : null;
  }
  let out = (Array.isArray(detail.rows) ? detail.rows : []).map(r => ({
    key:String(r.key), label:String(r.label || r.key), missing:!!r.missing
  }));
  if (!out.length) {
    let p = statusMap[cardId] || null;
    if (!p || !p.table) p = Object.values(statusMap).find(x => x.pluginId === definition.id && (x.table || (x.tables && x.tables.length))) || p;
    const rows = p ? panelRows(p) : [];
    out = rows.filter(r => r.key != null).map(r => ({key:String(r.key), label:String(r.label || r.key), missing:false}));
  }
  if (selected) {
    const known = new Set(out.map(r => r.key));
    selected.forEach(k => { if (!known.has(k)) out.push({key:k, label:'（目标已缺失）', missing:true}); });
  }
  return {param: meta.param || detail.param || 'targets', rows: out, selected,
          available: detail.available !== false, fetchedAt: detail.fetchedAt};
}
function targetsHtml(tr) {
  let h = '<div class="gt">目标（卡片设置）</div>';
  if (!tr.rows.length) {
    h += '<div class="pm-hint">目标暂不可用：稍后点「重试」；当前不会改动已有选择。</div>';
  } else {
    h += '<table class="target-table"><thead><tr><th>目标</th><th>显示</th></tr></thead><tbody>' +
      tr.rows.map(r => {
        const on = tr.selected === null || tr.selected.indexOf(r.key) >= 0;
        return '<tr><td>' + esc(r.label) + (r.missing ? ' <span class="miss">缺失</span>' : '') + '</td>' +
          '<td><label class="mini"><input type="checkbox" data-target-row="' + esc(r.key) + '"' +
          (on ? ' checked' : '') + (r.missing ? ' data-missing="1"' : '') + '>显示</label></td></tr>';
      }).join('') + '</tbody></table>' +
      '<div class="pm-actions"><button type="button" data-target-all>全部显示</button>' +
      '<button type="button" data-target-none>全部隐藏</button>' +
      '<span class="ty" id="target-count"></span></div>';
  }
  h += '<div class="pm-hint">只控制这张卡显示哪些目标；目标列表由模板动态取数结果决定。' +
    (tr.fetchedAt ? ' 当前来自上次缓存（' + esc(tr.fetchedAt) + '）。' : '') + '</div>';
  h += '<div class="pm-actions"><button type="button" id="target-retry">重试获取目标</button></div>';
  return h;
}
function bindTargetEvents() {
  const form = $('pm-form');
  if (!form) return;
  const refreshTargetCount = () => {
    const cbs = Array.from(form.querySelectorAll('[data-target-row]'));
    const el = $('target-count');
    if (el) el.textContent = '已选 ' + cbs.filter(cb => cb.checked).length + ' / ' + cbs.length;
  };
  refreshTargetCount();
  form.querySelectorAll('[data-target-row]').forEach(cb => cb.onchange = refreshTargetCount);
  const allBtn = form.querySelector('[data-target-all]');
  if (allBtn) allBtn.onclick = () => {
    form.querySelectorAll('[data-target-row]').forEach(cb => cb.checked = true);
    refreshTargetCount();
  };
  const noneBtn = form.querySelector('[data-target-none]');
  if (noneBtn) noneBtn.onclick = () => {
    form.querySelectorAll('[data-target-row]').forEach(cb => cb.checked = false);
    refreshTargetCount();
  };
}
let queryList = [];
async function loadQueryOptions() {
  try {
    const d = await (await fetch('/api/queries', {cache:'no-store'})).json();
    queryList = d.queries || [];
  } catch (e) { queryList = []; }
  const sel = $('q-select');
  if (sel) {
    sel.innerHTML = queryList.length
      ? queryList.map(q => '<option value="' + esc(q.id) + '">' + esc(q.name) + ' · ' + esc(q.id) +
          (q.usage ? ' · ' + q.usage + ' 张卡' : '') +
          (q.templateUsage ? ' · ' + q.templateUsage + ' 模板' : '') + '</option>').join('')
      : '<option value="">暂无公共查询</option>';
  }
}
function insertQueryStep(qid) {
  if (!qid) return;
  const q = queryList.find(x => x.id === qid) || {};
  try {
    const arr = readSteps();
    arr.push({id:'step' + (arr.length + 1), cache:q.cacheSeconds || 30, queryId:qid, params:{}});
    $('f-steps').value = JSON.stringify(arr, null, 2);
    const hint = $('q-hint');
    if (hint) hint.textContent = '已插入查询引用：' + qid + '，请按需填写 params。';
  } catch (e) {}
}

function renderCardForm() {
  const card = editInstance.card || {};
  const c = editInstance.definition || {};
  const settings = editInstance.settings || {};
  const cardId = editInstance.inst && editInstance.inst.id || card.id || '';
  const dynParam = c.targets && c.targets.param;
  const inputDefs = (Array.isArray(c.inputs) ? c.inputs : []).filter(x => x && x.key && x.key !== dynParam);
  const declared = new Set(inputDefs.map(x => String(x.key)));
  const varRows = Object.entries(c.vars && typeof c.vars === 'object' ? c.vars : {})
                        .filter(([k]) => !declared.has(k))
                        .map(([k, v]) => ({key:k, value:v, kind:varKind(v), display:varText(v)}));
  const globalSec = Math.max(1, Math.round((globalRefreshMs || 5000) / 1000));
  const ivRaw = Math.floor(Number(settings.interval) || 0);
  let h = '';
  if (card.templateMissing) {
    h += '<div class="pm-hint" style="color:var(--c-2)">来源模板已缺失：卡片仍按本卡定义继续取数。</div>';
  } else if (card.templateEnabled === false) {
    h += '<div class="pm-hint" style="color:var(--c-2)">来源模板已停用：卡片仍按本卡定义继续取数，仅模板不再参与派生。</div>';
  }
  h += '<div class="editor-section" data-section="definition">';
  h += '<div class="gt">模板定义</div>';
  h += '<div class="pm-hint">步骤、查询引用、字段、表格与展示方式都属于模板定义；本卡修改只写入本卡覆盖层，不会影响模板或其他卡片。权限与模板一致，可新增 command 命令。</div>';
  h += field('显示名称', '<input type="text" id="f-name" value="' + esc(c.name || '') + '">');
  h += '<div class="pm-row"><label class="chk"><input type="checkbox" id="f-full"' +
       (c.full ? ' checked' : '') + '> 整行显示（表格建议勾选）</label></div>';
  h += field('字段展示方式', '<select id="f-layout">' +
    [['', '默认'], ['tiles', '磁贴'], ['inline', '行内']].map(([v, t]) =>
      '<option value="' + v + '"' + ((c.layout || '') === v ? ' selected' : '') + '>' + t + '</option>').join('') +
    '</select>');

  if (inputDefs.length) {
    h += '<div class="pm-group"><div class="gt">模板参数 inputs</div>' +
      '<div id="f-inputs">' + inputsHtml(inputDefs, c.vars || {}, {}) + '</div>' +
      '<div class="pm-hint">这些是模板声明的输入参数；本卡修改会写入覆盖层。</div></div>';
  }
  h += '<div class="pm-group"><div class="gt">其他参数 vars</div>' +
    '<div id="f-vars">' + varsHtml(varRows) + '</div>' +
    '<div class="pm-actions"><button type="button" id="f-add-var">＋ 添加参数</button></div>' +
    '<div class="pm-hint">在步骤、字段里用 {{vars.名称}} 引用。</div></div>';

  h += '<div class="pm-group"><div class="gt">取数步骤 / 查询引用</div>' +
    field('步骤 JSON（数组）', '<textarea id="f-steps" style="min-height:150px">' +
      esc(JSON.stringify(c.steps || [], null, 2)) + '</textarea>') +
    '<div class="pm-actions">' +
      '<button type="button" data-tpl="query">＋ 查询引用</button>' +
      '<button type="button" data-tpl="command">＋ 命令</button>' +
      '<button type="button" data-tpl="http">＋ HTTP</button>' +
      '<button type="button" data-tpl="service">＋ Windows 服务</button>' +
      '<button type="button" data-tpl="file">＋ 读文件</button>' +
    '</div>' +
    '<div class="pm-hint">查询引用步骤写 queryId + params，引用 config/queries.json 中的公共查询；也可直接写 command / http 等内联步骤。</div></div>';

  h += '<div class="pm-group"><div class="gt">公共查询</div>' +
    '<div class="pm-row"><select id="q-select"><option value="">加载中…</option></select>' +
    '<button type="button" id="q-insert">插入引用步骤</button>' +
    '<button type="button" id="q-private">复制为本卡私有</button></div>' +
    '<div class="pm-hint" id="q-hint">公共查询可被多张卡片引用；需要独立修改时复制为本卡私有查询，不会影响其他卡片。</div></div>';

  h += '<div class="pm-group"><div class="gt">显示字段 fields</div>' +
    '<div id="f-fields">' + rowsHtml(c.fields, 'field') + '</div>' +
    '<div class="pm-actions"><button type="button" id="f-add-field">＋ 添加字段</button></div>' +
    '<div class="pm-hint">「显示」控制该字段是否出现在卡片；单位、阈值、圆环等高级属性保留原值。</div></div>';

  h += '<div class="pm-group"><div class="gt">在线判断 online</div>' +
    field('规则 JSON（可留空）', '<textarea id="f-online" style="min-height:70px">' +
      esc(c.online ? JSON.stringify(c.online, null, 2) : '') + '</textarea>') +
    '<div class="pm-hint">留空则「取数无错误即在线」。</div></div>';

  h += '<div class="pm-group"><div class="gt">表格 tables（可多张）</div>' +
    tablesFormHtml(tablesFromCfg(c)) + '</div>';
  const tr = cardTargetRows(c, cardId);
  h += '<div class="pm-group" data-targets-box>' + targetsHtml(tr) + '</div>';
  h += '</div>';

  h += '<div class="editor-section" data-section="settings">';
  h += '<div class="gt">卡片设置</div>';
  h += '<div class="pm-hint">只属于这张卡，不算模板覆盖层；改标题、间隔、隐藏不会阻止模板更新。</div>';
  h += field('卡片标题', '<input type="text" id="i-label" value="' + esc(settings.label || cardId) + '">');
  h += '<div class="pm-row"><label class="chk"><input type="checkbox" id="i-enabled"' +
       (settings.enabled !== false ? ' checked' : '') + '> 在看板显示（取消勾选 = 停用/隐藏，不取数）</label></div>';
  h += '<div class="pm-row"><label>刷新间隔（秒）</label>' +
    '<input type="number" min="0" step="1" id="i-interval" value="' + (ivRaw > 0 ? ivRaw : '') +
    '" placeholder="0 = 跟随全局（' + globalSec + ' 秒）">' +
    '<div class="pm-hint">当前生效：' + (ivRaw > 0 ? ivRaw + ' 秒' : globalSec + ' 秒（跟随全局）') + '</div></div>';
  h += '<div class="pm-actions">' +
    '<button type="button" id="card-editor-restore">恢复默认</button>' +
    '<button type="button" id="card-editor-merge"' +
    (((card.sync || {}).state === 'merge') ? '' : ' disabled title="当前没有待合并的模板更新"') +
    '>查看模板更新</button>' +
    '<button type="button" id="card-editor-backup">查看备份</button></div>';
  h += '<div class="pm-hint">布局（宽高、占列占行）由当前方案管理，可直接在看板拖拽调整。</div>';

  const sync = card.sync || {};
  let syncTxt = '当前：跟随模板';
  if (sync.state === 'missing') syncTxt = '当前：模板缺失，卡片仍可运行';
  else if (sync.state === 'merge') syncTxt = (String(sync.fromVersion || '') === String(sync.toVersion || ''))
    ? '当前：模板已变化，有本地改动待合并'
    : '当前：模板已更新 v' + (sync.fromVersion || '?') + ' → v' + (sync.toVersion || '?') + '，有本地改动待合并';
  else if (sync.state === 'followed') syncTxt = '当前：已跟随 v' + (sync.version || '');
  else if (sync.state === 'merged') syncTxt = '当前：已合并 v' + (sync.version || '') + '（保留本地改动）';
  else if (sync.state === 'overridden') syncTxt = '当前：已覆盖（本地改动 ' + ((card.overlay && Object.keys(card.overlay).length) || 0) + ' 项）';
  h += '<div class="pm-hint">' + esc(syncTxt) + '</div>';
  h += '</div>';

  $('pm-form').innerHTML = h;

  // 绑定模板定义区
  if ($('f-vars')) $('f-vars').querySelectorAll('.v-del').forEach(b => b.onclick = () => b.parentElement.remove());
  if ($('f-add-var')) $('f-add-var').onclick = () => {
    const wrap = $('f-vars');
    if (wrap.querySelector('.pm-hint')) wrap.innerHTML = '';
    const row = document.createElement('div');
    row.className = 'erow vrow'; row.dataset.kind = 'text';
    row.innerHTML = '<input type="text" class="v-key" value="" placeholder="参数名">' +
      '<input type="text" class="v-val" value="" placeholder="值">' +
      '<button type="button" class="v-del" title="删除">×</button>';
    wrap.appendChild(row);
    row.querySelector('.v-del').onclick = () => row.remove();
    row.querySelector('.v-key').focus();
  };
  bindRows('f-fields', c.fields = c.fields || []);
  c.tables = tablesFromCfg(c);
  bindTableEditors(() => { c.tables = readTables(); delete c.table; });
  $('f-add-field').onclick = () => { c.fields.push({label:'', from:'', format:'text', show:true}); renderCardForm(); };
  $('pm-form').querySelectorAll('[data-tpl]').forEach(b => b.onclick = () => {
    const t = b.dataset.tpl;
    const tpls = {
      query:{id:'step', cache:30, queryId:'', params:{}},
      command:{type:'command', id:'cmd', cmd:'echo hello', parse:'text', cache:30},
      http:{type:'http', id:'api', url:'http://127.0.0.1:8080/api/status', parse:'json', cache:10},
      service:{type:'service', id:'svc', services:['ServiceName'], cache:5},
      file:{type:'file', id:'cfg', path:'C:\\path\\to\\file', parse:'text'}
    };
    const arr = readSteps(); arr.push(tpls[t]);
    $('f-steps').value = JSON.stringify(arr, null, 2);
  });
  bindMultiselects();
  bindTargetEvents();
  loadQueryOptions();
  const qInsert = $('q-insert');
  if (qInsert) qInsert.onclick = () => insertQueryStep($('q-select') && $('q-select').value);
  const qPrivate = $('q-private');
  if (qPrivate) qPrivate.onclick = async () => {
    const qid = $('q-select') && $('q-select').value;
    if (!qid) return;
    const d = await apiPost('/api/query/copy-private', {cardId:cardId, queryId:qid});
    if (!d.ok) { pmMsg(d.msg || '复制失败', 'bad'); return; }
    await loadQueryOptions();
    if ($('q-select')) $('q-select').value = d.queryId;
    insertQueryStep(d.queryId);
    pmMsg(d.msg, 'ok');
  };
  const retry = $('target-retry');
  if (retry) retry.onclick = async () => {
    const keep = readCardTargets();
    retry.disabled = true; retry.textContent = '获取中…';
    try {
      await apiPost('/api/refresh', {});
      const d = await (await fetch('/api/card?id=' + encodeURIComponent(cardId), {cache:'no-store'})).json();
      if (d.card) {
        editInstance.card = d.card;
        if (keep.has && d.card.targets) d.card.targets.selected = keep.value;
        const box = $('pm-form').querySelector('[data-targets-box]');
        if (box) { box.innerHTML = targetsHtml(cardTargetRows(editInstance.definition || {}, cardId)); bindTargetEvents(); }
      }
    } catch (e) {}
    retry.disabled = false; retry.textContent = '重试获取目标';
  };
  const er = $('card-editor-restore');
  if (er) er.onclick = () => {
    if (!confirm('恢复卡片到模板当前版本？\n会清除本卡覆盖层；卡片设置与布局保留。')) return;
    hideEdit(); doResetParams(cardId);
  };
  const em = $('card-editor-merge');
  if (em) em.onclick = () => { hideEdit(); openMergeDialog(cardId); };
  const eb = $('card-editor-backup');
  if (eb) eb.onclick = () => { hideEdit(); openMgr(); showCfgPane('backup'); loadBackups(); };
}
function readCardTargets() {
  const cbs = Array.from(($('pm-form') || document).querySelectorAll('[data-target-row]'));
  if (!cbs.length) return {has:false, value:null};
  const checked = cbs.filter(cb => cb.checked).map(cb => cb.dataset.targetRow);
  return {has:true, value: cbs.length === checked.length ? null : checked};
}
function readCardDefinition() {
  const c = Object.assign({}, editInstance.definition || {});
  c.name = $('f-name') ? $('f-name').value.trim() : c.name;
  c.full = $('f-full') ? $('f-full').checked : !!c.full;
  const lay = $('f-layout') ? $('f-layout').value : '';
  if (lay) c.layout = lay; else delete c.layout;
  c.steps = readSteps();
  const vars = Object.assign(readVars(), readInputs());
  if (Object.keys(vars).length) c.vars = vars; else delete c.vars;
  c.fields = readRows('f-fields');
  const online = $('f-online') ? $('f-online').value.trim() : '';
  if (online) { try { c.online = JSON.parse(online); } catch (e) { throw new Error('online JSON 无效：' + e.message); } }
  else delete c.online;
  const tables = readTables();
  if (tables.length) c.tables = tables; else delete c.tables;
  delete c.table;
  for (const key of Object.keys(c)) if (key.charAt(0) === '_') delete c[key];
  delete c.type;
  return c;
}
function readCardForm() {
  const settings = {
    label: $('i-label').value.trim(),
    enabled: $('i-enabled').checked,
    interval: Math.max(0, Math.floor(Number($('i-interval') && $('i-interval').value) || 0))
  };
  const tr = readCardTargets();
  if (tr.has) settings.selectedTargets = tr.value;
  return {definition: readCardDefinition(), settings};
}
function readInstanceForm() {
  const params = Object.assign(readVars(), readInputs());
  return {
    label: $('i-label').value.trim(),
    enabled: $('i-enabled').checked,
    interval: Math.max(0, Math.floor(Number($('i-interval') && $('i-interval').value) || 0)),
    params: params
  };
}
function readSteps() {
  try { const a = JSON.parse($('f-steps').value); return Array.isArray(a) ? a : []; }
  catch (e) { return []; }
}
function readRows(id) {
  const el = $(id); if (!el) return [];
  return Array.from(el.querySelectorAll('.erow')).map(r => {
    let o = {};
    if (id === 'f-fields' && r.dataset.raw) {
      try { o = JSON.parse(r.dataset.raw) || {}; } catch (e) { o = {}; }
    }
    o.label = r.querySelector('.e-label').value.trim();
    o.from = r.querySelector('.e-path').value.trim();
    o.format = r.querySelector('.e-fmt').value;
    o.show = r.querySelector('.e-show').checked;
    if (id === 'f-cols') {
      o.path = o.from; delete o.from;
      if (r.dataset.dot) o.dot = true;
      if (r.dataset.bar) o.bar = true;
      if (r.dataset.num) o.num = true;
    }
    if (id === 'f-fields') {
      const ind = r.querySelector('.e-ind').value;
      if (ind) o.indicator = ind; else delete o.indicator;
      const bar = r.querySelector('.e-bar') ? r.querySelector('.e-bar').value.trim() : '';
      if (bar === 'true') o.bar = true;
      else if (bar !== '') o.bar = bar;
      else delete o.bar;
      // 高级属性（unit / threshold / headColor / ringTrack / ringSize 等）
      // 已从 data-raw 还原；表单不暴露的项一律原样保留，不被擦掉。
    }
    return o;
  });
}
function readForm() {
  const c = Object.assign({}, editCfg || {});
  c.name = $('f-name').value.trim();
  c.enabled = $('f-enabled').checked;
  c.full = $('f-full').checked;
  const iv = $('f-interval') ? Math.floor(Number($('f-interval').value) || 0) : 0;
  if (iv > 0) c.interval = iv; else delete c.interval;
  c.steps = readSteps();
  c.vars = Object.assign(readVars(), readInputs());
  if (!Object.keys(c.vars).length) delete c.vars;
  c.fields = readRows('f-fields');
  const online = $('f-online').value.trim();
  if (online) { try { c.online = JSON.parse(online); } catch (e) { pmMsg('online JSON 无效：' + e.message, 'bad'); } }
  else delete c.online;
  const tables = readTables();
  if (tables.length) c.tables = tables; else delete c.tables;
  delete c.table;
  delete c._file; delete c._error; delete c.type;
  return c;
}
function setMode(m) {
  if (editMode === 'form' && m === 'json') {
    try { editCfg = readForm(); }
    catch (e) { pmMsg('表单读取失败：' + e.message, 'bad'); return; }
    $('pm-json').value = JSON.stringify(editCfg, null, 2);
  } else if (editMode === 'json' && m === 'form') {
    try { editCfg = JSON.parse($('pm-json').value); }
    catch (e) { pmMsg('JSON 解析失败：' + e.message, 'bad'); return; }
  }
  editMode = m;
  $('mode-form').classList.toggle('active', m === 'form');
  $('mode-json').classList.toggle('active', m === 'json');
  $('pm-form').style.display = m === 'form' ? '' : 'none';
  $('pm-json-wrap').style.display = m === 'json' ? '' : 'none';
  if (m === 'form') renderForm();
  pmMsg('');
}
function openEdit(c) {
  editInstance = null;
  editFile = c.id || null;
  editCfg = JSON.parse(JSON.stringify(c));
  delete editCfg._error; delete editCfg._hasDefault; delete editCfg._hasPrevious;
  delete editCfg._default; delete editCfg._instances; delete editCfg.type;
  editMode = 'form';
  showCfgPane('plugins');
  $('pm-edit-mask').classList.add('show');
  $('pm-edit-title').textContent = editFile ? '编辑模板 · ' + editFile : '新建插件';
  $('mode-form').style.display = ''; $('mode-json').style.display = '';
  $('mode-form').classList.add('active'); $('mode-json').classList.remove('active');
  $('pm-form').style.display = ''; $('pm-json-wrap').style.display = 'none';
  renderForm(); pmMsg(editFile ? '编辑模板：' + editFile : '新建插件');
}
function openNew() {
  openEdit({id:'plugin_' + Date.now().toString(36), name:'新插件', enabled:true, steps:[], fields:[]});
}
function targetOptionsFor(template) {
  const meta = template && template.targets;
  if (!meta || !meta.param) return [];
  const p = Object.values(statusMap).find(x => x.pluginId === template.id && (x.table || (x.tables && x.tables.length)));
  const rows = p ? panelRows(p) : [];
  return rows.filter(r => r.key != null).map(r => ({value:String(r.key), label:r.label || r.key}));
}
async function openNewInstance(template) {
  if (!template || !template.targets) return;
  if (!Object.keys(statusMap).length) await load();
  let optRows = targetOptionsFor(template);
  if (!optRows.length) {
    try {
      const d = await (await fetch('/api/status', {cache:'no-store'})).json();
      (d.plugins || []).forEach(p => { statusMap[String(p.instanceId || p.name)] = p; });
      optRows = targetOptionsFor(template);
    } catch (e) {}
  }
  const t = JSON.parse(JSON.stringify(template));
  const inst = {id:'', targetKey:'', label:(t.name || t.id) + ' 实例', enabled:true,
                interval:0, params:{}, state:'active'};
  editInstance = {template:t, inst:inst, isNew:true};
  editFile = null; editCfg = null; editMode = 'form';
  showCfgPane('plugins');
  $('pm-edit-mask').classList.add('show');
  $('pm-edit-title').textContent = '新建实例 · ' + (t.name || t.id);
  $('mode-form').style.display = 'none'; $('mode-json').style.display = 'none';
  $('pm-form').style.display = ''; $('pm-json-wrap').style.display = 'none';
  renderForm();
  pmMsg('实例是一张独立卡片；默认全选目标，可只勾选需要显示的目标');
}
async function openInstanceEdit(template, inst) {
  editInstance = {template: JSON.parse(JSON.stringify(template)), inst: JSON.parse(JSON.stringify(inst)),
                  isNew:false, mode:'loading'};
  editFile = null; editCfg = null; editMode = 'form';
  showCfgPane('cards');
  $('pm-edit-mask').classList.add('show');
  $('pm-edit-title').textContent = '编辑卡片 · ' + (inst.label || inst.id);
  $('mode-form').style.display = 'none'; $('mode-json').style.display = 'none';
  $('pm-form').style.display = ''; $('pm-json-wrap').style.display = 'none';
  $('pm-form').innerHTML = '<div class="pm-hint">正在读取卡片定义…</div>';
  pmMsg('');
  try {
    const d = await (await fetch('/api/card?id=' + encodeURIComponent(inst.id), {cache:'no-store'})).json();
    if (!d.ok || !d.card) throw new Error(d.error || '卡片不存在');
    editInstance.mode = 'card';
    editInstance.card = d.card;
    editInstance.definition = d.card.definition || {};
    editInstance.settings = d.card.settings || {};
    $('pm-edit-title').textContent = '编辑卡片 · ' + (editInstance.settings.label || inst.label || inst.id);
    renderForm();
    pmMsg('模板定义与卡片设置分开保存；模板定义改动只写入本卡覆盖层。');
  } catch (e) {
    $('pm-form').innerHTML = '<div class="pm-hint">读取失败：' + esc(e.message) + '</div>';
    pmMsg('读取失败：' + e.message, 'bad');
  }
}
async function doSave() {
  if (editInstance && editInstance.mode === 'card') {
    let form;
    try { form = readCardForm(); }
    catch (e) { pmMsg('表单读取失败：' + e.message, 'bad'); return; }
    if (!form.settings.label) { pmMsg('卡片标题不能为空', 'bad'); return; }
    const key = editInstance.inst.id;
    const d = await apiPost('/api/card/save', {
      cardId:key, definition:form.definition, settings:form.settings
    });
    if (!d.ok) { pmMsg(d.msg || d.error || '保存失败', 'bad'); return; }
    pmMsg(d.msg || '卡片已保存', 'ok');
    hideEdit();
    await reloadCfg();
    return;
  }
  if (editInstance) {
    let patch;
    try { patch = readInstanceForm(); }
    catch (e) { pmMsg('表单读取失败：' + e.message, 'bad'); return; }
    try {
      const creating = editInstance.isNew === true;
      const url = creating ? '/api/instance/create' : '/api/instance/save';
      const body = creating
        ? {pluginId:editInstance.template.id, patch:patch}
        : {instanceId:editInstance.inst.id, patch:patch};
      const d = await (await fetch(url, {method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify(body)})).json();
      pmMsg(d.msg, d.ok ? 'ok' : 'bad');
      if (d.ok) { hideEdit(); await reloadCfg(); }
    } catch (e) { pmMsg('保存失败：' + e.message, 'bad'); }
    return;
  }
  let cfg;
  try { cfg = editMode === 'form' ? readForm() : JSON.parse($('pm-json').value); }
  catch (e) { pmMsg('表单读取失败：' + e.message, 'bad'); return; }
  if (editMode === 'form' && $('f-file')) editFile = $('f-file').value.trim();
  if (!editFile) { pmMsg('请填写插件 ID', 'bad'); return; }
  try {
    const d = await (await fetch('/api/plugin/save', {method:'POST',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify({file:editFile, config:cfg})})).json();
    pmMsg(d.msg, d.ok ? 'ok' : 'bad');
    if (d.ok) {
      editFile = d.id || d.file || editFile;
      await reloadCfg();
      loadBackups();
    }
  } catch (e) { pmMsg('保存失败：' + e.message, 'bad'); }
}
async function doRestoreDefault(c) {
  const id = c.id;
  if (!id) { pmMsg('该插件尚未保存', 'bad'); return; }
  if (!confirm('恢复模板「' + (c.name || id) + '」到创建时的默认配置？\n只影响模板，实例参数与布局不变；当前模板会先备份。')) return;
  try {
    const d = await (await fetch('/api/plugin/restore-default', {method:'POST',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify({id:id})})).json();
    pmMsg(d.msg, d.ok ? 'ok' : 'bad');
    if (d.ok) { if (editFile === id) hideEdit(); await reloadCfg(); loadBackups(); }
  } catch (e) { pmMsg('恢复失败：' + e.message, 'bad'); }
}
async function doRestorePrevious(c) {
  const id = c.id;
  if (!id) return;
  if (!confirm('回滚模板「' + (c.name || id) + '」到上次更新前？\n实例参数与布局不变；当前模板会先备份。')) return;
  const d = await apiPost('/api/restore', {type:'plugin', action:'previous', id:id});
  pmMsg(d.msg, d.ok ? 'ok' : 'bad');
  if (!d.ok) return;
  await reloadCfg(); loadBackups(); checkAllUpdates(true);
}
async function doDeletePlugin(c) {
  const id = c.id;
  if (!id) return;
  if (!confirm('删除模板「' + (c.name || id) + '」？\n模板会移入备份目录；实例参数与卡片布局保留，恢复模板后可继续使用。')) return;
  try {
    const d = await (await fetch('/api/plugin/delete', {method:'POST',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify({id:id})})).json();
    pmMsg(d.msg, d.ok ? 'ok' : 'bad');
    if (d.ok) { if (editFile === id) hideEdit(); await reloadCfg(); loadBackups(); }
  } catch (e) { pmMsg('删除失败：' + e.message, 'bad'); }
}
async function doDeleteInstance(id) {
  const r = findInst(id);
  if (!r) return;
  if (!confirm('删除卡片「' + (r.inst.label || id) + '」？\n模板仍保留，之后可重新派生；删除前会自动备份关键快照。')) return;
  const d = await apiPost('/api/instance/delete', {instanceId:id});
  pmMsg(d.msg, d.ok ? 'ok' : 'bad');
  if (d.ok) await reloadCfg();
}
async function doCopyCard(id) {
  const r = findInst(id);
  if (!r) return;
  if (!confirm('复制卡片「' + (r.inst.label || id) + '」？\n会生成独立卡片，标题追加「副本」，私有查询一并复制。')) return;
  const d = await apiPost('/api/card/copy', {cardId:id});
  pmMsg(d.msg, d.ok ? 'ok' : 'bad');
  if (d.ok) await reloadCfg();
}
async function doSaveCardAsTemplate(id) {
  const r = findInst(id);
  if (!r) return;
  if (!confirm('把卡片「' + (r.inst.label || id) + '」的当前定义另存为模板？\n不会修改卡片本身。')) return;
  const d = await apiPost('/api/card/save-as-template', {cardId:id});
  pmMsg(d.msg, d.ok ? 'ok' : 'bad');
  if (d.ok) await reloadCfg();
}
async function doRestoreInstance(id) {
  const d = await apiPost('/api/instance/restore', {instanceId:id});
  pmMsg(d.msg, d.ok ? 'ok' : 'bad');
  if (d.ok) await reloadCfg();
}
async function doResetParams(id) {
  const r = findInst(id);
  if (!r) return;
  if (!confirm('恢复卡片「' + (r.inst.label || id) + '」的默认定义？\n会清除本卡覆盖层回到模板当前版本；标题、间隔、目标选择等卡片设置保留，布局不受影响。')) return;
  const d = await apiPost('/api/instance/reset-params', {instanceId:id});
  pmMsg(d.msg, d.ok ? 'ok' : 'bad');
  if (d.ok) await reloadCfg();
}
async function doResetLayout(id) {
  const r = findInst(id);
  if (!r) return;
  if (!confirm('重置实例「' + (r.inst.label || id) + '」的卡片布局？\n宽高、占列占行、常驻字段都会恢复默认。')) return;
  const d = await apiPost('/api/instance/reset-layout', {instanceId:id});
  pmMsg(d.msg, d.ok ? 'ok' : 'bad');
  if (d.ok) load();
}
let orphanQueryList = [];
function renderOrphanQueries() {
  const box = $('orphan-query-list'), btn = $('orphan-clean');
  if (!box) return;
  if (!orphanQueryList.length) {
    box.innerHTML = '<div class="pm-hint">没有未引用的私有查询。</div>';
    if (btn) btn.disabled = true;
    return;
  }
  box.innerHTML = orphanQueryList.map(q =>
    '<div class="pm-item"><label class="chk" style="flex:1;min-width:0">' +
      '<input type="checkbox" data-orphan="' + esc(q.id) + '" checked> ' +
      '<span class="nm">' + esc(q.name) + '</span></label>' +
      '<span class="ty">' + esc(q.id) + ' · ' + esc(q.type || '') + '</span></div>').join('');
  if (btn) btn.disabled = false;
}
async function scanOrphanQueries() {
  try {
    const d = await (await fetch('/api/queries/orphans', {cache:'no-store'})).json();
    orphanQueryList = d.queries || [];
    if (!d.ok) pmMsg(d.error || '检测失败', 'bad');
  } catch (e) {
    orphanQueryList = [];
    pmMsg('检测失败：' + e.message, 'bad');
  }
  renderOrphanQueries();
}
async function cleanupOrphanQueries() {
  const ids = Array.from(document.querySelectorAll('#orphan-query-list [data-orphan]'))
    .filter(cb => cb.checked).map(cb => cb.dataset.orphan);
  if (!ids.length) { pmMsg('请先勾选要清理的私有查询', 'bad'); return; }
  if (!confirm('确认清理以下 ' + ids.length + ' 个未引用私有查询？\n' + ids.join('\n') +
               '\n\n清理前会自动备份；共享查询和被引用的私有查询不会删除。')) return;
  const d = await apiPost('/api/query/cleanup-orphans', {queryIds: ids});
  pmMsg(d.msg, d.ok ? 'ok' : 'bad');
  if (d.ok) { await scanOrphanQueries(); await loadQueryOptions(); }
}
let backupData = {plugins:[], instances:[], themes:[]};
async function loadBackups() {
  try {
    backupData = await (await fetch('/api/backups', {cache:'no-store'})).json();
  } catch (e) { backupData = {plugins:[], instances:[], themes:[]}; }
  renderBackupCurrent();
  renderBackupList('plugin');
  renderBackupList('instance');
  renderBackupList('theme');
}
function renderBackupCurrent() {
  const pbox = $('backup-current-plugins'), tbox = $('backup-current-themes');
  if (pbox) {
    pbox.innerHTML = cfgList.length ? cfgList.map(c => {
      const f = c.id; if (!f) return '';
      return '<div class="pm-item"><span class="nm">' + esc(c.name || f) + '</span>' +
        '<span class="ty">v' + esc(c.version || '未标注') + '</span>' +
        (c._hasDefault ? '<button data-bdef="' + esc(f) + '">恢复默认</button>' : '') +
        (c._hasPrevious ? '<button data-bprev="' + esc(f) + '">回滚上次更新</button>' : '') + '</div>';
    }).join('') : '<div class="pm-hint">暂无插件</div>';
    pbox.querySelectorAll('[data-bdef]').forEach(b =>
      b.onclick = () => doRestoreDefault(cfgList.find(c => c.id === b.dataset.bdef) || {}));
    pbox.querySelectorAll('[data-bprev]').forEach(b =>
      b.onclick = () => doRestorePrevious({id:b.dataset.bprev}));
  }
  if (tbox) {
    tbox.innerHTML = themeList.length ? themeList.map(t =>
      '<div class="pm-item"><span class="nm">' + esc(t.name || t.id) + '</span>' +
      '<span class="ty">v' + esc(t.version || '未标注') + ' · ' + themeSource(t) + '</span>' +
      (t._hasPrevious ? '<button data-tprev="' + esc(t.id) + '">回滚上次更新</button>' : '') +
      '<button data-tdef="' + esc(t.id) + '">恢复默认</button></div>').join('')
      : '<div class="pm-hint">暂无主题</div>';
    tbox.querySelectorAll('[data-tprev]').forEach(b =>
      b.onclick = () => restoreThemeCurrent(b.dataset.tprev, 'previous'));
    tbox.querySelectorAll('[data-tdef]').forEach(b =>
      b.onclick = () => restoreThemeCurrent(b.dataset.tdef, 'default'));
  }
}
async function restoreThemeCurrent(id, action) {
  const t = themeList.find(x => x.id === id) || {};
  const text = action === 'default'
    ? '恢复主题「' + (t.name || id) + '」的创建默认值？'
    : '回滚主题「' + (t.name || id) + '」到上次更新前？';
  if (!confirm(text + '\n当前文件会先备份。')) return;
  const d = await apiPost('/api/restore', {type:'theme', action:action, id:id});
  pmMsg(d.msg, d.ok ? 'ok' : 'bad');
  if (!d.ok) return;
  const d2 = await (await fetch('/api/themes', {cache:'no-store'})).json();
  applyThemeData(d2); renderThemeList(); loadBackups();
  if (!localFontScale()) setFontScale('', false);
}
function renderBackupList(kind) {
  const box = $(kind === 'plugin' ? 'backup-plugin-list' : (kind === 'instance' ? 'backup-instance-list' : 'backup-theme-list'));
  if (!box) return;
  const list = backupData[kind === 'plugin' ? 'plugins' : (kind === 'instance' ? 'instances' : 'themes')] || [];
  const label = kind === 'plugin' ? '插件' : (kind === 'instance' ? '卡片' : '主题');
  box.innerHTML = list.length ? list.map((b, i) =>
    '<div class="pm-item"><span class="nm">' + esc(b.target) + (b.deleted ? '（已删除）' : '') + '</span>' +
    '<span class="ty">' + (kind === 'instance' && b.critical ? '关键 · ' : '') +
    esc(b.time) + ' · ' + Math.max(1, Math.round(b.size / 1024)) + ' KB</span>' +
    '<button data-brestore="' + i + '">恢复</button></div>').join('')
    : '<div class="pm-hint">暂无' + label + '备份</div>';
  box.querySelectorAll('[data-brestore]').forEach(btn =>
    btn.onclick = () => restoreBackupItem(kind, list[+btn.dataset.brestore]));
}
async function restoreBackupItem(kind, b) {
  if (!confirm('从备份 ' + b.name + ' 恢复' + (kind === 'plugin' ? '插件' : (kind === 'instance' ? '实例' : '主题')) +
    '「' + b.target + '」？\n当前配置会先备份。')) return;
  const d = await apiPost('/api/restore', {type:kind, action:'backup', backup:b.name});
  pmMsg(d.msg, d.ok ? 'ok' : 'bad');
  if (!d.ok) return;
  if (kind === 'plugin' || kind === 'instance') {
    const d2 = await (await fetch('/api/plugins', {cache:'no-store'})).json();
    cfgList = d2.plugins || []; renderList(); renderPeekConfig(); renderSpanConfig(); load();
  } else {
    const d2 = await (await fetch('/api/themes', {cache:'no-store'})).json();
    applyThemeData(d2); renderThemeList();
    if (!localFontScale()) setFontScale('', false);
  }
  loadBackups();
}
$('cfgp-close').addEventListener('click', closeCfgPop);
document.addEventListener('click', e => {
  if (!cfgPopKey) return;
  if (e.target.closest('#cfg-pop') || e.target.closest('#card-menu') || e.target.closest('[data-cardmenu]')) return;
  closeCfgPop();
});
window.addEventListener('resize', closeCfgPop);
$('q').addEventListener('input', load);
function toggleBadFilter() {
  const ps = Object.values(statusMap);
  if (!ps.some(p => !p.online || p.error)) {
    $('footer').textContent = t('当前无异常卡片');
    return;
  }
  showBadOnly = !showBadOnly;
  $('tag-bad').classList.toggle('active', showBadOnly);
  if (_loading) pendingBadReload = true;
  else load();
}
$('tag-bad').addEventListener('click', toggleBadFilter);
$('tag-bad').addEventListener('keydown', e => {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault();
    toggleBadFilter();
  }
});
$('auto').addEventListener('change', schedule);
$('interval').addEventListener('change', schedule);
$('now').addEventListener('click', () => load(true));
$('theme').addEventListener('click', () => {
  const i = THEMES.findIndex(v => v[0] === currentTheme());
  setTheme(THEMES[(i + 1) % THEMES.length][0], true);
});
$('font-scale').addEventListener('change', () => setFontScale($('font-scale').value, true));
$('font-family').addEventListener('change', () => setFontFamily($('font-family').value, true));
$('lang-select').addEventListener('change', () => applyLanguagePreference($('lang-select').value));
$('align').addEventListener('change', async () => {
  autoAlign = $('align').checked;
  await persistProfile();
});
$('layout-mode').addEventListener('change', async () => {
  setLayoutMode($('layout-mode').value, false);
  await persistProfile();
  load();
});
$('reset').addEventListener('click', resetLayout);
$('profile').addEventListener('change', () => applyProfile($('profile').value, true));
$('save-profile').addEventListener('click', async () => {
  const r = await persistProfile();
  $('footer').textContent = r.ok ? '方案「' + currentProfile + '」已保存到服务器' : '保存失败：' + (r.msg || r.error || '');
});
$('save-profile-as').addEventListener('click', async () => {
  const n = prompt('新方案名称', currentProfile + ' 副本');
  if (!n) return;
  const name = n.trim();
  if (!name) return;
  const r = await apiPost('/api/scheme/create', {
    name: name, copyOf: currentScheme ? currentScheme.id : null,
    theme: currentTheme(), mode: layoutMode, align: autoAlign,
    cardLayout: layout
  });
  if (r.ok) {
    if (r.profiles) profiles = r.profiles;
    if (Array.isArray(r.schemes)) schemes = r.schemes;
    currentScheme = r.scheme || currentScheme;
    schemeVersion = currentScheme ? Number(currentScheme.version) || 1 : schemeVersion;
    currentProfile = r.scheme ? r.scheme.name : name;
    try { localStorage.setItem('svc-profile', currentProfile); } catch (e) {}
    savedLayout = JSON.parse(JSON.stringify(layout));
    profileOptions();
  }
  $('footer').textContent = r.ok ? '已另存方案「' + currentProfile + '」' : '另存失败：' + (r.msg || r.error || '');
});
$('mgr').addEventListener('click', openMgr);
$('mclose').addEventListener('click', closeMgr);
$('mask').addEventListener('click', e => { if (e.target === $('mask')) closeMgr(); });
$('theme-edit-sel').addEventListener('change', () => {
  const v = $('theme-edit-sel').value;
  if (v) openThemeEditor(v);
});
$('theme-new').addEventListener('click', newThemeEditor);
$('theme-mode-form').addEventListener('click', () => setThemeMode('form'));
$('theme-mode-json').addEventListener('click', () => setThemeMode('json'));
$('theme-add-var').addEventListener('click', addThemeVarRow);
$('theme-save').addEventListener('click', saveTheme);
$('theme-restore').addEventListener('click', restoreTheme);
$('theme-cancel').addEventListener('click', hideThemeEdit);
$('theme-edit-x').addEventListener('click', hideThemeEdit);
$('theme-edit-mask').addEventListener('click', e => { if (e.target === $('theme-edit-mask')) hideThemeEdit(); });
$('theme-check').addEventListener('click', checkThemeUpdates);
$('theme-catalog-load').addEventListener('click', loadThemeCatalog);
$('backup-refresh').addEventListener('click', loadBackups);
$('orphan-scan').addEventListener('click', scanOrphanQueries);
$('orphan-clean').addEventListener('click', cleanupOrphanQueries);
$('backup-clean-normal').addEventListener('click', async () => {
  if (!confirm('清理全部普通卡片备份？\n自动轮换的普通备份会被永久删除，关键备份保留。')) return;
  const d = await apiPost('/api/backup/cleanup', {scope:'ordinary'});
  pmMsg(d.msg, d.ok ? 'ok' : 'bad');
  if (d.ok) loadBackups();
});
$('backup-clean-critical').addEventListener('click', async () => {
  if (!confirm('清理全部关键卡片备份？\n关键备份用于恢复默认/删除卡片后的找回，清理后不可恢复。')) return;
  if (!confirm('再次确认：真的要删除全部关键备份吗？')) return;
  const d = await apiPost('/api/backup/cleanup', {scope:'critical'});
  pmMsg(d.msg, d.ok ? 'ok' : 'bad');
  if (d.ok) loadBackups();
});
$('repo-add').addEventListener('click', async () => {
  const u = $('repo-url').value.trim().replace(/\/+$/, '');
  if (!/^https?:\/\//i.test(u)) { pmMsg('仓库地址需以 http:// 或 https:// 开头', 'bad'); return; }
  try {
    const d = await (await fetch('/api/repos', {method:'POST',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify({action:'add', url:u})})).json();
    pmMsg(d.msg, d.ok ? 'ok' : 'bad');
    if (d.ok) { $('repo-url').value = ''; renderRepos(d.repos || []); }
  } catch (e) { pmMsg('添加失败：' + e.message, 'bad'); }
});
$('lan-access').addEventListener('change', () => { LAN_ACCESS = $('lan-access').checked; syncLanRestartUI(); saveSecurity(); });
$('require-token').addEventListener('change', saveSecurity);
$('remote-plugin-edits').addEventListener('change', saveSecurity);
if ($('allow-local-arbitrary-commands')) $('allow-local-arbitrary-commands').addEventListener('change', saveSecurity);
if ($('allow-lan-restart')) $('allow-lan-restart').addEventListener('change', saveSecurity);
if ($('svc-restart')) $('svc-restart').addEventListener('click', openRestartDialog);
if ($('svc-restart-cancel')) $('svc-restart-cancel').addEventListener('click', closeRestartDialog);
if ($('svc-restart-go')) $('svc-restart-go').addEventListener('click', confirmRestart);
if ($('svc-restart-confirm')) $('svc-restart-confirm').addEventListener('change', updateRestartGo);
if ($('svc-restart-pwd')) $('svc-restart-pwd').addEventListener('input', updateRestartGo);
if ($('svc-restart-mask')) $('svc-restart-mask').addEventListener('click', e => { if (e.target === $('svc-restart-mask')) closeRestartDialog(); });
if ($('svc-stop')) $('svc-stop').addEventListener('click', openStopDialog);
if ($('svc-stop-cancel')) $('svc-stop-cancel').addEventListener('click', closeStopDialog);
if ($('svc-stop-go')) $('svc-stop-go').addEventListener('click', confirmStop);
if ($('svc-stop-confirm')) $('svc-stop-confirm').addEventListener('change', updateStopGo);
if ($('svc-stop-pwd')) $('svc-stop-pwd').addEventListener('input', updateStopGo);
if ($('svc-stop-mask')) $('svc-stop-mask').addEventListener('click', e => { if (e.target === $('svc-stop-mask')) closeStopDialog(); });
// 访问密码：状态行 + 弹窗式设置（密码只显示一次）
function genLocalPwd() {
  const A = 'abcdefghjkmnpqrstuvwxyz23456789';
  const b = new Uint8Array(8);
  crypto.getRandomValues(b);
  return Array.from(b, x => A[x % A.length]).join('');
}
function openPwDialog() {
  const i = $('pw-new');
  i.value = ''; i.type = 'password';
  $('pw-mask').classList.add('show');
  setTimeout(() => { try { i.focus(); } catch (e) {} }, 60);
}
function closePwDialog() {
  $('pw-mask').classList.remove('show');
  const i = $('pw-new');
  i.value = ''; i.type = 'password';
}
$('pw-open').addEventListener('click', openPwDialog);
$('pw-x').addEventListener('click', closePwDialog);
$('pw-cancel').addEventListener('click', closePwDialog);
$('pw-mask').addEventListener('click', e => { if (e.target === $('pw-mask')) closePwDialog(); });
$('pw-gen').addEventListener('click', () => {
  const i = $('pw-new');
  i.type = 'text';
  i.value = genLocalPwd();
  i.focus(); i.select();
});
$('pw-reset-input').addEventListener('click', () => {
  const i = $('pw-new');
  i.value = ''; i.type = 'password';
  i.focus();
});
$('pw-save').addEventListener('click', async () => {
  const i = $('pw-new');
  const pw = i.value.trim();
  if (!pw) { pmMsg(t('请先输入要设置的访问密码'), 'bad'); return; }
  try {
    const d = await (await fetch('/api/token/set', {method:'POST',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify({password:pw})})).json();
    if (!d.ok) { pmMsg(d.msg || d.error || t('密码保存失败'), 'bad'); return; }
    closePwDialog();
    HAS_PASSWORD = true;
    applySecurityUI({hasPassword:true});
    pmMsg(t('访问密码已保存，旧密码立即失效'), 'ok');
  } catch (e) { pmMsg(t('密码保存失败') + '：' + e.message, 'bad'); }
});
$('repo-check').addEventListener('click', checkUpdates);
$('catalog-load').addEventListener('click', loadCatalog);
$('pm-new').addEventListener('click', openNew);
$('cards-new').addEventListener('click', async () => {
  const pid = $('cards-new-template').value;
  if (!pid) { $('footer').textContent = '请先选择模板'; return; }
  const d = await apiPost('/api/instance/create', {pluginId: pid, patch: {}});
  pmMsg(d.msg || (d.ok ? '卡片已创建' : '创建失败'), d.ok ? 'ok' : 'bad');
  if (d.ok) await reloadCfg();
});
$('cards-refresh').addEventListener('click', () => reloadCfg());
$('pm-cancel').addEventListener('click', hideEdit);
$('pm-edit-x').addEventListener('click', hideEdit);
$('pm-edit-mask').addEventListener('click', e => { if (e.target === $('pm-edit-mask')) hideEdit(); });
$('pm-save').addEventListener('click', doSave);
$('mode-form').addEventListener('click', () => setMode('form'));
$('mode-json').addEventListener('click', () => setMode('json'));
$('merge-x').addEventListener('click', closeMergeDialog);
$('merge-cancel').addEventListener('click', closeMergeDialog);
$('merge-apply').addEventListener('click', applyMergeDialog);
$('merge-all-mine').addEventListener('click', () => {
  mergeConflicts.forEach(c => { mergeResolutions[c.path] = 'mine'; });
  renderMergeRows();
});
$('merge-all-theirs').addEventListener('click', () => {
  mergeConflicts.forEach(c => { mergeResolutions[c.path] = 'theirs'; });
  renderMergeRows();
});
$('merge-mask').addEventListener('click', e => { if (e.target === $('merge-mask')) closeMergeDialog(); });
$('scheme-refresh').addEventListener('click', refreshSchemeData);
$('scheme-new').addEventListener('click', async () => {
  const name = prompt('新方案名称', '我的方案 ' + new Date().toLocaleDateString('zh-CN'));
  if (name == null || !name.trim()) return;
  const r = await apiPost('/api/scheme/create', {
    name:name.trim(), theme:currentTheme(), mode:layoutMode, align:autoAlign, cardLayout:layout
  });
  pmMsg(r.msg || '', r.ok ? 'ok' : 'bad');
  if (!r.ok) return;
  if (r.profiles) profiles = r.profiles;
  if (Array.isArray(r.schemes)) schemes = r.schemes;
  if (r.scheme) {
    currentScheme = r.scheme;
    schemeVersion = Number(r.scheme.version) || 1;
    applyProfile(r.scheme.name, true);
  }
  profileOptions(); renderSchemeList();
});
document.addEventListener('click', e => {
  if (!cardMenuKey) return;
  if (e.target.closest('#card-menu') || e.target.closest('[data-cardmenu]')) return;
  closeCardMenu();
});
window.addEventListener('resize', closeCardMenu);
(async function init() {
  document.documentElement.lang = CURRENT_LANG;
  if ($('lang-select')) $('lang-select').value = LANG_PREF;
  initI18nDom();
  let saved = DEFAULT_THEME;
  try { saved = localStorage.getItem('svc-theme') || DEFAULT_THEME; } catch (e) {}
  initThemeSelect();
  initFontScale();
  initFontFamily();
  setTheme(saved, false);
  try {
    const w = Math.max(320, Math.floor(window.innerWidth || 0));
    const s = await (await fetch('/api/settings?w=' + w, {cache:'no-store'})).json();
    // 凭据不再随设置下发：本机访问无需凭据，远程靠登录 Cookie
    setMasonryMinCol(s.masonryMinColWidth);
    syncGuideLink();
    applySecurityUI(s);
    schemes = Array.isArray(s.schemes) ? s.schemes : [];
    clientId = s.clientId || clientId;
    currentScheme = s.scheme || null;
    schemeVersion = currentScheme ? (Number(currentScheme.version) || 1) : 0;
    profiles = s.profiles && typeof s.profiles === 'object' ? s.profiles : {};
    if (!Object.keys(profiles).length) profiles['默认'] = {theme: currentTheme(), cardLayout: s.cardLayout || {}};
    profileOptions();
    let sp = currentScheme ? currentScheme.name : '默认';
    try { sp = localStorage.getItem('svc-profile') || sp; } catch (e) {}
    if (!profiles[sp]) sp = currentScheme ? currentScheme.name : '默认';
    applyProfile(sp, false);
  } catch (e) {}
  schedule(); load();
})();
