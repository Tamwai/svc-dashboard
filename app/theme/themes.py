# -*- coding: utf-8 -*-
"""L4 主题配置、方案、主题文件与仓库。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401

# <<<SEGMENT:S003|160-505>>>
_FONT_UI = "'Microsoft YaHei UI','Microsoft YaHei','Segoe UI',Roboto,sans-serif"
_FONT_MONO = "'Consolas',ui-monospace,monospace"
DEFAULT_THEME_CONFIG = {'default': 'ink', 'fontScale': 0.85, 'themes': {'ink': {'name': '墨黑', 'vars': {'--bg': '#09090b', '--card': '#141417', '--border': '#27272a', '--text-main': '#f4f4f5', '--text-sub': '#71717a', '--tag-bg': '#1f1f22', '--tag-border': '#333333', '--bar-bg': '#27272a', '--st-ink': '#09090b', '--c-0': '#10b981', '--c-1': '#f59e0b', '--c-2': '#ef4444', '--accent': '#3b82f6', '--card-glow': 'rgba(255,255,255,.035)', '--shadow': 'rgba(0,0,0,.30)', '--glow1': 'rgba(59,130,246,.12)', '--glow2': 'rgba(16,185,129,.07)', '--font-ui': _FONT_UI, '--font-mono': _FONT_MONO, '--ring-track': '#1f1f22', '--head-fs': '.96rem', '--head-l': '52%'}}, 'navy': {'name': '凝夜蓝', 'vars': {'--bg': '#070b14', '--card': '#101827', '--border': '#1e293b', '--text-main': '#e2e8f0', '--text-sub': '#94a3b8', '--tag-bg': '#172033', '--tag-border': '#2a3a52', '--bar-bg': '#1e293b', '--st-ink': '#070b14', '--c-0': '#38bdf8', '--c-1': '#fbbf24', '--c-2': '#f87171', '--accent': '#6366f1', '--card-glow': 'rgba(99,102,241,.06)', '--shadow': 'rgba(0,0,0,.36)', '--glow1': 'rgba(99,102,241,.16)', '--glow2': 'rgba(56,189,248,.08)', '--font-ui': _FONT_UI, '--font-mono': _FONT_MONO, '--ring-track': '#1a2740', '--head-fs': '.96rem', '--head-l': '52%'}}, 'violet': {'name': '暗夜紫', 'vars': {'--bg': '#0d0917', '--card': '#1a1330', '--border': '#312450', '--text-main': '#ede9fe', '--text-sub': '#a78bfa', '--tag-bg': '#241c40', '--tag-border': '#3b2d63', '--bar-bg': '#2a2050', '--st-ink': '#0d0917', '--c-0': '#c084fc', '--c-1': '#fbbf24', '--c-2': '#fb7185', '--accent': '#a855f7', '--card-glow': 'rgba(168,85,247,.06)', '--shadow': 'rgba(0,0,0,.36)', '--glow1': 'rgba(168,85,247,.17)', '--glow2': 'rgba(244,114,182,.08)', '--font-ui': _FONT_UI, '--font-mono': _FONT_MONO, '--ring-track': '#2a2046', '--head-fs': '.96rem', '--head-l': '52%'}}, 'terminal': {'name': '终端绿', 'vars': {'--bg': '#050a05', '--card': '#0b140b', '--border': '#1a2e1a', '--text-main': '#86efac', '--text-sub': '#4ade80', '--tag-bg': '#0f1f0f', '--tag-border': '#224422', '--bar-bg': '#1a2e1a', '--st-ink': '#050a05', '--c-0': '#4ade80', '--c-1': '#facc15', '--c-2': '#f87171', '--accent': '#22c55e', '--card-glow': 'rgba(74,222,128,.04)', '--shadow': 'rgba(0,0,0,.42)', '--glow1': 'rgba(74,222,128,.09)', '--glow2': 'rgba(34,197,94,.05)', '--font-ui': "'Consolas','Cascadia Mono',ui-monospace,monospace", '--font-mono': "'Consolas','Cascadia Mono',ui-monospace,monospace", '--ring-track': '#12210f', '--head-fs': '.96rem', '--head-l': '52%'}}, 'light': {'name': '极简白', 'vars': {'--bg': '#f4f4f5', '--card': '#ffffff', '--border': '#e4e4e7', '--text-main': '#18181b', '--text-sub': '#71717a', '--tag-bg': '#f4f4f5', '--tag-border': '#d4d4d8', '--bar-bg': '#e4e4e7', '--st-ink': '#ffffff', '--c-0': '#059669', '--c-1': '#d97706', '--c-2': '#dc2626', '--accent': '#2563eb', '--card-glow': 'rgba(59,130,246,.05)', '--shadow': 'rgba(0,0,0,.10)', '--glow1': 'rgba(59,130,246,.11)', '--glow2': 'rgba(16,185,129,.05)', '--font-ui': _FONT_UI, '--font-mono': _FONT_MONO, '--ring-track': '#e4e4e7', '--head-fs': '.96rem', '--head-l': '46%'}}, 'sand': {'name': '暖砂', 'vars': {'--bg': '#f5f0e8', '--card': '#fffdf8', '--border': '#e8dfd0', '--text-main': '#3f3a32', '--text-sub': '#8a8175', '--tag-bg': '#f0e9dc', '--tag-border': '#ddd0b8', '--bar-bg': '#e8dfd0', '--st-ink': '#fffdf8', '--c-0': '#0d9488', '--c-1': '#c2740a', '--c-2': '#dc2626', '--accent': '#b45309', '--card-glow': 'rgba(180,83,9,.05)', '--shadow': 'rgba(90,70,40,.11)', '--glow1': 'rgba(180,83,9,.09)', '--glow2': 'rgba(13,148,136,.05)', '--font-ui': "'Trebuchet MS','Microsoft YaHei UI','Microsoft YaHei','Segoe UI',sans-serif", '--font-mono': _FONT_MONO, '--ring-track': '#e8dfd0', '--head-fs': '.96rem', '--head-l': '46%'}}}}
_CARD_VARS = {'--card-bg': 'linear-gradient(145deg,var(--card-glow),transparent 42%),var(--card)', '--card-border': '1px solid var(--border)', '--card-radius': '16px', '--card-padding': '20px', '--card-gap': '16px', '--card-shadow': '0 10px 30px var(--shadow)', '--card-width': 'min(380px,100%)', '--card-min-width': 'min(280px,100%)', '--card-transition': 'transform .18s ease, box-shadow .18s ease, border-color .18s ease', '--card-hover-shift': '-2px', '--card-shadow-hover': '0 16px 40px var(--shadow), 0 0 26px -14px var(--card-color,transparent)', '--card-collapsed-pb': '12px', '--card-peek-gap': '6px 14px', '--card-peek-pt': '9px', '--card-peek-weight': '700', '--card-ticker-gap': '14px', '--card-head-weight': '800', '--card-head-ls': '1.4px', '--card-head-pb': '10px', '--card-head-gap': '8px', '--card-head-border': '1px solid var(--border)', '--card-dot-size': '6px', '--card-dot-gap': '8px', '--card-accent-h': '3px', '--card-accent-glow': '16px'}
_SEMANTIC_VARS = {'--c-text-0': 'var(--c-0)', '--c-text-1': 'var(--c-1)', '--c-text-2': 'var(--c-2)', '--bar-low': 'var(--c-0)', '--bar-mid': 'var(--c-1)', '--bar-high': 'var(--c-2)', '--ring-low': 'var(--c-0)', '--ring-mid': 'var(--c-1)', '--ring-high': 'var(--c-2)'}
for _theme in DEFAULT_THEME_CONFIG['themes'].values():
    _theme['vars'].update(_CARD_VARS)
    for _k, _v in _SEMANTIC_VARS.items():
        _theme['vars'].setdefault(_k, _v)

def _effective_theme_vars(tid, raw_vars):
    """同名内置主题为基底；未知主题以默认主题为基底，保证所有变量都有值。"""
    base_tid = tid if tid in DEFAULT_THEME_CONFIG['themes'] else DEFAULT_THEME_CONFIG.get('default')
    base = DEFAULT_THEME_CONFIG['themes'].get(base_tid, {})
    vars_ = dict(base.get('vars') or {})
    vars_.update(_CARD_VARS)
    for k, v in _SEMANTIC_VARS.items():
        vars_.setdefault(k, v)
    if isinstance(raw_vars, dict):
        for k, v in raw_vars.items():
            key = str(k).strip()
            if key.startswith('--'):
                vars_[key] = str(v).strip()
    return vars_

def _theme_source_records():
    """扫描主题来源：单文件 <id>.json 或目录 <id>/<id>.json（含语言包，兼容旧 theme.json）。

    同一 id 同时存在文件与目录时报错并跳过该主题。
    """
    records, errors, by_id = ([], [], {})
    if not K.THEME_DIR.exists():
        return (records, errors)
    for path in sorted(K.THEME_DIR.glob('*.json')):
        tid = safe_theme_id(path.stem)
        data = _read_theme_file(path)
        if not tid or not isinstance(data, dict):
            continue
        if tid in by_id:
            errors.append('主题 %s 同时存在文件与目录，已跳过' % tid)
            by_id.pop(tid, None)
            continue
        by_id[tid] = {'id': tid, 'path': path, 'form': 'file', 'data': data}
    for folder in sorted(K.THEME_DIR.iterdir()):
        if not folder.is_dir():
            continue
        # 目录形态主文件优先用 <目录名>.json（与单文件形态同名），
        # 兼容旧版安装遗留的 theme.json。
        theme_file = folder / (folder.name + '.json')
        if not theme_file.exists():
            theme_file = folder / 'theme.json'
        if not theme_file.exists():
            continue
        tid = safe_theme_id(folder.name)
        data = _read_theme_file(theme_file)
        if not tid or not isinstance(data, dict):
            continue
        if tid in by_id:
            errors.append('主题 %s 同时存在文件与目录，已跳过' % tid)
            by_id.pop(tid, None)
            continue
        by_id[tid] = {'id': tid, 'path': theme_file, 'form': 'dir', 'data': data}
    return ([by_id[k] for k in sorted(by_id)], errors)

def _theme_path(tid):
    """主题主文件路径：目录形态优先 <tid>/<tid>.json（兼容旧 theme.json），否则单文件。"""
    tid = safe_theme_id(tid)
    if not tid:
        return None
    folder_file = K.THEME_DIR / tid / (tid + '.json')
    if folder_file.exists():
        return folder_file
    legacy = K.THEME_DIR / tid / 'theme.json'
    if legacy.exists():
        return legacy
    return K.THEME_DIR / (tid + '.json')

def load_theme_language(record, lang):
    """读取主题语言包 <id>/<id>.<lang>.json；只覆盖存在的字段。"""
    if not isinstance(record, dict) or record.get('form') != 'dir':
        return {}
    path = K.Path(record['path']).parent / ('%s.%s.json' % (record['id'], lang))
    data = K._read_json_file(path)
    return {str(k): v for k, v in (data or {}).items() if isinstance(k, str) and isinstance(v, str) and v.strip()} if isinstance(data, dict) else {}

def theme_display_name(record, lang, fallback=None):
    data = record.get('data') if isinstance(record, dict) else {}
    name = load_theme_language(record, lang).get('name') if record else None
    return str(name or (data or {}).get('name') or fallback or (record or {}).get('id') or '')

def load_theme_config():
    """读取主题目录。主题文件只需写想覆盖的变量，其余沿用同名内置主题。"""
    cfg = K.copy.deepcopy(DEFAULT_THEME_CONFIG)
    found, _ = _theme_source_records()
    if not found:
        return cfg
    themes = {}
    explicit_default = None
    for rec in found:
        tid, data = (rec['id'], rec.get('data') or {})
        base = DEFAULT_THEME_CONFIG['themes'].get(tid, {'name': tid, 'vars': {}})
        theme = {'name': str(data.get('name') or base.get('name') or tid), 'vars': _effective_theme_vars(tid, data.get('vars'))}
        try:
            if data.get('fontScale') is not None:
                theme['fontScale'] = float(data['fontScale'])
        except (TypeError, ValueError):
            pass
        if data.get('default') is True:
            explicit_default = tid
        themes[tid] = theme
    cfg['themes'] = themes
    if explicit_default in themes:
        cfg['default'] = explicit_default
    elif cfg.get('default') not in themes:
        cfg['default'] = next(iter(themes))
    cfg['fontScale'] = themes[cfg['default']].get('fontScale', DEFAULT_THEME_CONFIG.get('fontScale', 0.85))
    return cfg

def theme_css(cfg=None):
    """把主题配置渲染成 CSS 变量块。默认主题绑定到 :root。"""
    cfg = cfg or load_theme_config()
    default_id = cfg.get('default')
    blocks = []
    for tid, item in cfg['themes'].items():
        selector = ':root, body[data-theme="%s"]' % tid if tid == default_id else 'body[data-theme="%s"]' % tid
        decls = ' '.join(('%s:%s;' % (k, v) for k, v in item.get('vars', {}).items()))
        blocks.append('  %s { %s }' % (selector, decls))
    return '\n'.join(blocks)

def theme_bootstrap(cfg=None):
    """前端启动所需的最小主题元信息（主题列表、默认主题、各语言显示名与字号）。"""
    cfg = cfg or load_theme_config()
    records, _ = _theme_source_records()
    rec_map = {r['id']: r for r in records}
    names = {}
    for lang in K.SUPPORTED_LANGUAGES:
        names[lang] = {tid: theme_display_name(rec_map.get(tid), lang, item.get('name', tid)) for tid, item in cfg['themes'].items()}
    return {'default': cfg.get('default'), 'fontScale': cfg.get('fontScale', 0.85), 'themes': [[tid, item.get('name', tid), item.get('fontScale', cfg.get('fontScale', 0.85))] for tid, item in cfg['themes'].items()], 'names': names}

def render_login_html(error=''):
    """局域网登录页：密码用请求体提交，不出现在 URL 里。"""
    err = '<div class="err">%s</div>' % K.html_lib.escape(error) if error else ''
    return '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>访问验证 · Service Monitor</title>\n<style>\n*{box-sizing:border-box}body{margin:0;min-height:100vh;display:flex;align-items:center;\njustify-content:center;font-family:\'Microsoft YaHei UI\',\'Microsoft YaHei\',\'Segoe UI\',sans-serif;\nbackground:#f4f6f9;color:#243044}\n.box{width:min(92vw,380px);background:#fff;border:1px solid #dde3eb;border-radius:14px;\npadding:30px 28px;box-shadow:0 8px 28px rgba(20,40,80,.08)}\nh1{font-size:18px;margin:0 0 6px;font-weight:600}p{font-size:13px;color:#6b7789;margin:0 0 22px;line-height:1.6}\ninput{width:100%;padding:11px 12px;border:1px solid #ccd5e2;border-radius:8px;font-size:13px;\nfont-family:Consolas,ui-monospace,monospace;outline:none}\ninput:focus{border-color:#3b7ddd}\nbutton{width:100%;margin-top:14px;padding:11px;border:0;border-radius:8px;background:#3b7ddd;\ncolor:#fff;font-size:14px;cursor:pointer}\nbutton:hover{background:#2f6bc4}\n.err{margin-bottom:14px;padding:9px 11px;border-radius:7px;background:#fff0f0;color:#b3261e;font-size:12px}\n.tip{margin-top:18px;font-size:12px;color:#8a95a5;line-height:1.6}\n</style></head><body><div class="box">\n<h1>访问验证</h1><p>此看板已开启访问保护，请输入访问密码。</p>\n' + err + '\n<form method="post" action="/login">\n<input type="password" name="password" placeholder="访问密码" autocomplete="current-password" autofocus required>\n<button type="submit">验证并进入</button>\n</form>\n<div class="tip">访问密码可在运行看板的本机「看板配置 → 常规 → 安全设置」里设置或重新生成。</div>\n</div></body></html>'

def render_denied_html(title='无法访问', detail=''):
    """局域网关闭 / 未授权时的友好页面，替代裸 JSON。"""
    body = '<p>%s</p>' % K.html_lib.escape(detail) if detail else ''
    return '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>访问受限 · Service Monitor</title>\n<style>\n*{box-sizing:border-box}body{margin:0;min-height:100vh;display:flex;align-items:center;\njustify-content:center;font-family:\'Microsoft YaHei UI\',\'Microsoft YaHei\',\'Segoe UI\',sans-serif;\nbackground:#f4f6f9;color:#243044}\n.box{width:min(92vw,420px);background:#fff;border:1px solid #dde3eb;border-radius:14px;\npadding:30px 28px;box-shadow:0 8px 28px rgba(20,40,80,.08);text-align:center}\nh1{font-size:18px;margin:0 0 8px;font-weight:600}p{font-size:13px;color:#6b7789;margin:0 0 18px;line-height:1.7;white-space:pre-line}\n.tip{margin-top:16px;font-size:12px;color:#8a95a5;line-height:1.7;text-align:left;\nborder-top:1px solid #eef1f5;padding-top:14px}\ncode{background:#f4f6f9;padding:1px 5px;border-radius:4px;font-family:Consolas,monospace}\n</style></head><body><div class="box">\n<h1>%s</h1>\n' % K.html_lib.escape(title) + body + '\n<div class="tip">该限制可在运行看板的本机设置里调整：<code>看板配置 → 常规 → 安全设置</code>。</div>\n</div></body></html>'

def render_html():
    """每次请求时用最新主题配置渲染页面；结果按 配置/主题/语言 版本缓存。"""
    key = K._render_cache_key()
    with K._cache_lock:
        hit = K.RENDER_CACHE.get('value')
        if K.RENDER_CACHE['key'] == key and hit is not None:
            return hit
    cfg = load_theme_config()
    boot = K.json.dumps(theme_bootstrap(cfg), ensure_ascii=False).replace('</', '<\\/')
    i18n = K.json.dumps({'languages': list(K.SUPPORTED_LANGUAGES), 'default': K.DEFAULT_LANGUAGE, 'messages': {lang: K.load_ui_messages(lang) for lang in K.SUPPORTED_LANGUAGES}}, ensure_ascii=False).replace('</', '<\\/')
    page = K.HTML.replace(b'/*__THEME_CSS__*/', theme_css(cfg).encode('utf-8')).replace(b'/*__I18N_JSON__*/', i18n.encode('utf-8')).replace(b'/*__THEME_JSON__*/', boot.encode('utf-8'))
    with K._cache_lock:
        if K.RENDER_CACHE['key'] != key:
            K.RENDER_CACHE['key'] = key
            K.RENDER_CACHE['value'] = page
    return page
DEFAULT_READ_PATHS = []
STEP_TYPES = ('http', 'command', 'service', 'file', 'foreach')
FORMATS = ('text', 'bool', 'mb', 'pct', 'uptime', 'service', 'json', 'count', 'online')
# <<<END:S003>>>

# <<<SEGMENT:S014|2762-3359>>>
def safe_scheme_id(scheme_id):
    sid = str(scheme_id or '').strip()
    return sid if K.re.fullmatch('[A-Za-z0-9_-]{1,80}', sid) else None

def _scheme_path(scheme_id):
    sid = safe_scheme_id(scheme_id)
    return K.SCHEMES_DIR / (sid + '.json') if sid else None

def load_scheme(scheme_id):
    path = _scheme_path(scheme_id)
    if not path or not path.exists():
        return None
    data = K._read_json_file(path)
    if not isinstance(data, dict):
        return None
    data.setdefault('id', path.stem)
    data.setdefault('cardLayout', {})
    data['version'] = int(data.get('version') or 1)
    return data

def list_schemes():
    if not K.SCHEMES_DIR.exists():
        return []
    out = []
    for path in K.SCHEMES_DIR.glob('*.json'):
        scheme = load_scheme(path.stem)
        if scheme:
            out.append(scheme)
    out.sort(key=lambda s: (str(s.get('createdAt') or ''), str(s.get('id') or '')))
    return out

def _backup_scheme(scheme):
    try:
        K.SCHEME_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        ts = K.time.strftime('%Y%m%d-%H%M%S')
        name = '%s.%s.json' % (safe_scheme_id(scheme.get('id')), ts)
        n = 1
        while (K.SCHEME_BACKUP_DIR / name).exists():
            name = '%s.%s-%d.json' % (safe_scheme_id(scheme.get('id')), ts, n)
            n += 1
        K._atomic_write_json(K.SCHEME_BACKUP_DIR / name, scheme)
        K._prune_backups(K.SCHEME_BACKUP_DIR, '*.json')
    except Exception as exc:
        K._log_exc('_backup_scheme', exc)
        pass

def save_scheme(scheme, backup=True):
    sid = safe_scheme_id((scheme or {}).get('id'))
    if not sid:
        return False
    with K._store_lock:
        scheme = K.copy.deepcopy(scheme)
        scheme['id'] = sid
        scheme.setdefault('version', 1)
        scheme.setdefault('createdAt', K._now())
        scheme['updatedAt'] = K._now()
        scheme['cardLayout'] = scheme.get('cardLayout') if isinstance(scheme.get('cardLayout'), dict) else {}
        if backup:
            old = load_scheme(sid)
            if old:
                _backup_scheme(old)
        K._atomic_write_json(_scheme_path(sid), scheme)
    return True

def _normalize_layout_entry(entry, max_width=None):
    if not isinstance(entry, dict):
        return None
    out = {}
    if isinstance(entry.get('collapsed'), bool):
        out['collapsed'] = entry['collapsed']
    for key, lo, hi in (('width', 180, 6000), ('height', 100, 5000)):
        if key in entry:
            try:
                val = int(round(float(entry[key])))
            except (TypeError, ValueError):
                continue
            if val < lo:
                val = lo
            if hi and val > hi:
                val = hi
            if max_width and key == 'width' and (val > max_width):
                val = max(180, int(max_width))
            out[key] = val
    for key, hi in (('cols', 6), ('span', 5)):
        if key in entry:
            try:
                val = int(entry[key])
            except (TypeError, ValueError):
                continue
            out[key] = max(1, min(hi, val))
    peek = entry.get('peekFields')
    if isinstance(peek, list):
        out['peekFields'] = [str(x) for x in peek if str(x)][:30]
    if entry.get('align') in ('left', 'center', 'right'):
        out['align'] = entry['align']
    return out or None

def normalize_card_layout(layout, card_ids=None, max_width=None):
    """兼容旧 `.json` 布局键 -> 卡片 id，清理失效键并钳制数值。"""
    if not isinstance(layout, dict):
        return ({}, 0)
    ids = set(card_ids) if card_ids is not None else {c['id'] for c in K.list_cards()}

    def resolve(key):
        key = str(key)
        if key in ids:
            return (key, True)
        if key.endswith('.json'):
            alt = key[:-5] + '__default'
            if alt in ids:
                return (alt, False)
        if key + '__default' in ids:
            return (key + '__default', False)
        return (None, False)
    entries = []
    changed = 0
    for idx, (key, entry) in enumerate(layout.items()):
        cid, exact = resolve(key)
        if not cid:
            changed += 1
            continue
        if cid != str(key):
            changed += 1
        entries.append((0 if exact else 1, idx, cid, entry))
    entries.sort(key=lambda x: (x[0], x[1]))
    out = {}
    for _, _, cid, entry in entries:
        norm = _normalize_layout_entry(entry, max_width=max_width)
        if norm is None:
            changed += 1
            out.pop(cid, None)
            continue
        out[cid] = norm
        if norm != entry:
            changed += 1
    return (out, changed)

def scheme_profiles(schemes=None):
    schemes = schemes if schemes is not None else list_schemes()
    out = {}
    for scheme in schemes:
        name = str(scheme.get('name') or scheme.get('id'))
        while name in out:
            name += ' ·'
        out[name] = {'theme': str(scheme.get('theme') or 'ink'), 'mode': 'masonry' if scheme.get('mode') == 'masonry' else 'tidy', 'align': scheme.get('align') is True, 'cardLayout': K.copy.deepcopy(scheme.get('cardLayout') or {})}
    return out

def scheme_public(scheme):
    return {'id': scheme.get('id'), 'name': str(scheme.get('name') or scheme.get('id')), 'clientId': str(scheme.get('clientId') or ''), 'clientLabel': str(scheme.get('clientLabel') or scheme.get('clientId') or '迁移'), 'theme': str(scheme.get('theme') or 'ink'), 'mode': 'masonry' if scheme.get('mode') == 'masonry' else 'tidy', 'align': scheme.get('align') is True, 'version': int(scheme.get('version') or 1), 'createdAt': scheme.get('createdAt'), 'updatedAt': scheme.get('updatedAt'), 'cardLayout': K.copy.deepcopy(scheme.get('cardLayout') or {})}

def _unique_scheme_name(base, schemes=None):
    schemes = schemes if schemes is not None else list_schemes()
    used = {str(s.get('name') or '') for s in schemes}
    name = str(base or '我的方案').strip() or '我的方案'
    if name not in used:
        return name
    n = 2
    while '%s %d' % (name, n) in used:
        n += 1
    return '%s %d' % (name, n)

def create_scheme(client_id, client_label, name=None, copy_of=None, theme='ink', mode='tidy', align=False, card_layout=None):
    schemes = list_schemes()
    sid = 'scheme_' + K.uuid.uuid4().hex[:10]
    source = load_scheme(copy_of) if copy_of else None
    if source:
        layout = K.copy.deepcopy(source.get('cardLayout') or {})
        theme = source.get('theme') or theme
        mode = source.get('mode') or mode
        align = source.get('align') is True
    else:
        layout = K.copy.deepcopy(card_layout) if isinstance(card_layout, dict) else {}
    layout, _ = normalize_card_layout(layout)
    scheme = {'id': sid, 'clientId': str(client_id or ''), 'clientLabel': str(client_label or client_id or ''), 'name': _unique_scheme_name(name or '我的方案', schemes), 'theme': str(theme or 'ink'), 'mode': 'masonry' if mode == 'masonry' else 'tidy', 'align': align is True, 'cardLayout': layout, 'version': 1, 'createdAt': K._now(), 'updatedAt': K._now()}
    save_scheme(scheme, backup=False)
    return scheme

def ensure_client_scheme(client_id, client_label):
    """按浏览器 clientId 归属方案；首次访问自动创建/接管迁移方案。"""
    schemes = list_schemes()
    for scheme in schemes:
        if str(scheme.get('clientId') or '') == client_id:
            return scheme
    for scheme in schemes:
        if not scheme.get('clientId') and str(scheme.get('name')) == '默认':
            scheme['clientId'] = client_id
            scheme['clientLabel'] = client_label
            scheme['version'] = int(scheme.get('version') or 1) + 1
            save_scheme(scheme, backup=True)
            return scheme
    name = '默认' if not any((s.get('name') == '默认' for s in schemes)) else '我的方案'
    return create_scheme(client_id, client_label, name=name)

def present_scheme(scheme, max_width=None, persist=True):
    """加载时清理失效键（必要时落盘）；宽高只对本次响应钳制，不写回。"""
    if not scheme:
        return None
    card_ids = {c['id'] for c in K.list_cards()}
    layout, changed = normalize_card_layout(scheme.get('cardLayout') or {}, card_ids=card_ids)
    if changed:
        scheme['cardLayout'] = layout
        scheme['version'] = int(scheme.get('version') or 1) + 1
        if persist:
            save_scheme(scheme, backup=True)
    result = K.copy.deepcopy(scheme)
    if max_width:
        result['cardLayout'] = {cid: _normalize_layout_entry(entry, max_width=max_width) or entry for cid, entry in (result.get('cardLayout') or {}).items()}
    return result

def update_scheme(scheme_id, version, patches=None, theme=None, mode=None, align=None):
    scheme = load_scheme(scheme_id)
    if not scheme:
        return (False, '方案不存在', None)
    if int(version or 0) != int(scheme.get('version') or 1):
        return (False, '方案已被其他页面修改，请刷新后重试', scheme)
    card_ids = {c['id'] for c in K.list_cards()}
    layout = K.copy.deepcopy(scheme.get('cardLayout') or {})
    if isinstance(patches, dict):
        for cid, entry in patches.items():
            cid = str(cid)
            if cid not in card_ids:
                continue
            if entry is None:
                layout.pop(cid, None)
                continue
            norm = _normalize_layout_entry(entry)
            if norm is None:
                layout.pop(cid, None)
            else:
                layout[cid] = norm
    if theme is not None:
        scheme['theme'] = str(theme or 'ink')
    if mode is not None:
        scheme['mode'] = 'masonry' if mode == 'masonry' else 'tidy'
    if align is not None:
        scheme['align'] = align is True
    scheme['cardLayout'] = layout
    scheme['version'] = int(scheme.get('version') or 1) + 1
    save_scheme(scheme, backup=True)
    return (True, '方案已保存', scheme)

def rename_scheme(scheme_id, name):
    scheme = load_scheme(scheme_id)
    if not scheme:
        return (False, '方案不存在', None)
    new_name = str(name or '').strip()
    if not new_name:
        return (False, '方案名称不能为空', scheme)
    for other in list_schemes():
        if str(other.get('id')) != str(scheme.get('id')) and str(other.get('name')) == new_name:
            return (False, '方案名称已存在', scheme)
    scheme['name'] = new_name
    scheme['version'] = int(scheme.get('version') or 1) + 1
    save_scheme(scheme, backup=True)
    return (True, '方案已重命名', scheme)

def delete_scheme(scheme_id):
    scheme = load_scheme(scheme_id)
    if not scheme:
        return (False, '方案不存在', None)
    _backup_scheme(scheme)
    try:
        _scheme_path(scheme['id']).unlink()
    except Exception as exc:
        K._log_exc('delete_scheme', exc)
        return (False, '删除方案失败: %s' % K._exc_code(exc), None)
    return (True, '方案已删除', scheme)

def restore_scheme_default(scheme_id):
    """恢复方案默认布局与主题；恢复前自动备份当前方案。"""
    scheme = load_scheme(scheme_id)
    if not scheme:
        return (False, '方案不存在', None)
    _backup_scheme(scheme)
    default_theme = str(load_theme_config().get('default') or 'ink')
    scheme['cardLayout'] = {}
    scheme['theme'] = default_theme
    scheme['mode'] = 'tidy'
    scheme['align'] = False
    scheme['version'] = int(scheme.get('version') or 1) + 1
    save_scheme(scheme, backup=False)
    return (True, '已恢复默认布局与主题（已备份）', scheme)

def load_instance_configs(lang=None):
    """从 config/cards/*.json 展开运行时配置；卡片是否取数只看卡片自身 enabled。"""
    lang = K.resolve_language(lang)
    records = {r['id']: r for r in K._plugin_source_records()[0]}
    out = []
    for card in K.list_cards():
        settings = card.get('cardSettings') or {}
        if settings.get('enabled') is False:
            continue
        pid = str((card.get('derivedFrom') or {}).get('templateId') or card['id'].split('__', 1)[0])
        rec = records.get(pid)
        template = rec.get('data') if rec else None
        base = K.copy.deepcopy(card.get('baseDefinition') or {})
        if rec:
            base = K.apply_plugin_language(base, rec, lang)
        definition = K._apply_overlay(base, card.get('overlay') or {})
        cfg = definition
        cfg['id'] = pid
        cfg['_pluginId'] = pid
        cfg['_instanceId'] = card['id']
        cfg['_lang'] = lang
        cfg['_targetKey'] = str(settings.get('targetKey') or 'default')
        default_name = str((template or {}).get('name') or pid)
        custom_label = str(settings.get('label') or '')
        if not custom_label or custom_label in (pid, default_name):
            cfg['_label'] = str(cfg.get('name') or default_name)
        else:
            cfg['_label'] = custom_label
        cfg['_state'] = 'active'
        cfg['_sharedSteps'] = []
        params = K.effective_vars(cfg)
        selected = settings.get('selectedTargets')
        dyn_param = K._dynamic_target_param(cfg)
        if dyn_param and selected is not None:
            params[dyn_param] = K.copy.deepcopy(selected)
        cfg['vars'] = params
        cfg['interval'] = max(0, int(settings.get('interval') or 0))
        out.append(cfg)
    return out

def _backup_pre_migration():
    """迁移前完整备份旧结构；目录名带时间戳并避免重复。"""
    ts = K.time.strftime('%Y%m%d-%H%M%S')
    dst = K.MIGRATION_BACKUP_DIR / ts
    n = 1
    while dst.exists():
        dst = K.MIGRATION_BACKUP_DIR / ('%s-%d' % (ts, n))
        n += 1
    dst.mkdir(parents=True, exist_ok=True)
    copied = []
    for name, src in (('instances', K.INSTANCE_DIR), ('plugins', K.PLUGIN_DIR), ('instance_backups', K.INSTANCE_BACKUP_DIR), ('settings.json', K.SETTINGS_FILE), ('cards', K.CARDS_DIR), ('queries.json', K.QUERIES_FILE), ('schemes', K.SCHEMES_DIR)):
        try:
            if src.is_dir():
                K.shutil.copytree(src, dst / name)
                copied.append(name + '/')
            elif src.exists():
                K.shutil.copy2(src, dst / name)
                copied.append(name)
        except Exception as exc:
            K._log_exc('_backup_pre_migration', exc)
            print('迁移备份 %s 失败: %s' % (name, exc))
    K._atomic_write_json(dst / 'meta.json', {'createdAt': K._now(), 'fromConfigVersion': 2, 'toConfigVersion': 3, 'copied': copied})
    return dst

def _migrate_queries():
    records, _ = K._plugin_source_records()
    for rec in records:
        template = rec.get('data')
        if isinstance(template, dict):
            K._template_definition(template, rec['id'])
    K.save_queries(K.load_queries())

def _migrate_cards():
    templates = {r['id']: r['data'] for r in K._plugin_source_records()[0]}
    expected, created, existing = (set(), 0, 0)
    if K.INSTANCE_DIR.exists():
        for path in sorted(K.INSTANCE_DIR.glob('*.json')):
            reg = K._read_json_file(path)
            if not isinstance(reg, dict) or not isinstance(reg.get('instances'), dict):
                continue
            pid = K.safe_plugin_id(reg.get('pluginId') or path.stem)
            template = templates.get(pid)
            if not pid or not isinstance(template, dict):
                continue
            for iid, inst in reg['instances'].items():
                if not isinstance(inst, dict) or inst.get('state') != 'active':
                    continue
                card_id = K.safe_card_id(inst.get('id') or iid)
                if not card_id:
                    continue
                expected.add(card_id)
                if K._card_path(card_id).exists():
                    existing += 1
                    continue
                card = K.card_from_template(template, inst, pid, card_id=card_id)
                if card and K.save_card(card, backup=False):
                    created += 1
    return (expected, created, existing)

def _migrate_schemes(settings):
    profiles = settings.get('profiles')
    if not isinstance(profiles, dict) or not profiles:
        profiles = {'默认': {'theme': 'ink', 'mode': 'tidy', 'align': False, 'cardLayout': settings.get('cardLayout') or {}}}
    created = 0
    for name, prof in profiles.items():
        if not isinstance(prof, dict):
            prof = {}
        sid = 'scheme_' + K.hashlib.sha1(('profile:' + str(name)).encode('utf-8')).hexdigest()[:12]
        if _scheme_path(sid).exists():
            continue
        layout, _ = normalize_card_layout(prof.get('cardLayout') or {})
        scheme = {'id': sid, 'clientId': '', 'clientLabel': '迁移', 'name': str(name or '默认'), 'theme': str(prof.get('theme') or 'ink'), 'mode': 'masonry' if prof.get('mode') == 'masonry' else 'tidy', 'align': prof.get('align') is True, 'cardLayout': layout, 'version': 1, 'legacyProfile': str(name or '默认'), 'createdAt': K._now(), 'updatedAt': K._now()}
        save_scheme(scheme, backup=False)
        created += 1
    if not list_schemes():
        create_scheme('', '迁移', name='默认')
        created += 1
    return created

def _cleanup_v2(settings, expected_cards, backup_dir):
    if not backup_dir or not K.Path(backup_dir).exists():
        raise RuntimeError('迁移备份目录不存在，停止清理')
    actual = {c['id'] for c in K.list_cards()}
    missing = sorted(expected_cards - actual)
    if missing:
        raise RuntimeError('仍有 %d 张卡片未生成，停止清理: %s' % (len(missing), ', '.join(missing[:5])))
    try:
        if K.INSTANCE_DIR.exists():
            K.shutil.rmtree(K.INSTANCE_DIR)
    except Exception as exc:
        K._log_exc('_cleanup_v2', exc)
        print('清理 config/instances 失败: %s' % K._exc_code(exc))
    try:
        if K.INSTANCE_BACKUP_DIR.exists():
            K.shutil.rmtree(K.INSTANCE_BACKUP_DIR)
    except Exception as exc:
        K._log_exc('_cleanup_v2', exc)
        print('清理 config/instance_backups 失败: %s' % K._exc_code(exc))
    settings['configVersion'] = K.CONFIG_VERSION
    settings['storageModel'] = 'cards'
    K._set_card_order(settings, [x for x in K.card_order(settings) if x in actual])
    settings.pop('profiles', None)
    settings.pop('cardLayout', None)
    settings.pop('pluginOrder', None)
    K._write_settings(settings, backup=True)

_QUERY_REPAIR_VERSION = 5
_SYNCTHING_KEY_PS = (
    "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
    "$k='{{vars.syncthingApiKey}}'; if(-not $k){ "
    "$paths=@((Join-Path $env:LOCALAPPDATA 'Syncthing\\config.xml'),"
    "(Join-Path $env:APPDATA 'Syncthing\\config.xml'),"
    "(Join-Path $env:USERPROFILE '.config\\syncthing\\config.xml')); "
    "foreach($f in $paths){ if(Test-Path -LiteralPath $f){ "
    "$m=Select-String -LiteralPath $f -Pattern '<apikey>([^<]+)</apikey>'; "
    "if($m){ $k=$m.Matches[0].Groups[1].Value.Trim(); break } } } }; "
    "Write-Output $k"
)
_TOKEN_READ_PS = (
    "$t='{{vars.vntToken}}'; if(-not $t){ "
    "$f=Join-Path $env:APPDATA 'com.vnt.desktop\\web_access.toml'; "
    "if(Test-Path -LiteralPath $f){ "
    "$m=Select-String -LiteralPath $f -Pattern '^\\s*token\\s*=\\s*\\\"([^\\\"]+)\\\"'; "
    "if($m){$t=$m.Matches[0].Groups[1].Value} } }; Write-Output $t"
)
_VNT_ONLINE_PS = (
    "$tok='{{vars.vntToken}}'; if(-not $tok){ "
    "$f=Join-Path $env:APPDATA 'com.vnt.desktop\\web_access.toml'; "
    "if(Test-Path -LiteralPath $f){ "
    "$m=Select-String -LiteralPath $f -Pattern '^\\s*token\\s*=\\s*\\\"([^\\\"]+)\\\"'; "
    "if($m){$tok=$m.Matches[0].Groups[1].Value} } }; "
    "$h=@{Authorization=\"Bearer $tok\"}; "
    "$ins=Invoke-RestMethod 'http://{{vars.vntHost}}:{{vars.vntHostPort}}/api/instances' -Headers $h; "
    "$fn=$ins.data[0].file_name; "
    "$ps=Invoke-RestMethod ('http://{{vars.vntHost}}:{{vars.vntHostPort}}/api/peers?file_name='+[uri]::EscapeDataString($fn)) -Headers $h; "
    "($ps.data|Where-Object{$_.online}|ForEach-Object{$_.name+'('+$_.ip+')'}) -join '、'"
)
_RUSTDESK_ID_PS = "& 'C:\\Program Files\\RustDesk\\RustDesk.exe' --get-id 2>&1 | Out-String"

def _repair_known_queries():
    """按本地插件模板刷新已知查询定义（rustdesk.id / vnt.token / vnt.onlineNames / syncthing.key）。

    只改 command/definition 与缓存秒数，保留用户给查询设的 params；
    用 settings._queryRepair 标记避免每次启动重复写盘。自动更新只替换 exe，
    本机 queries.json 仍是旧定义，这一步让老实例升级后也能拿到修复。
    """
    settings = K.load_settings()
    if int(settings.get('_queryRepair') or 0) >= _QUERY_REPAIR_VERSION:
        return False
    mapping = (
        ('rustdesk.id', None, _RUSTDESK_ID_PS),
        ('vnt.token', _TOKEN_READ_PS, '^\\s*(\\S+)\\s*$'),
        ('vnt.onlineNames', _VNT_ONLINE_PS, None),
        ('syncthing.key', _SYNCTHING_KEY_PS, '^\\s*(\\S+)\\s*$'),
    )
    data = K.load_queries()
    qs = data.get('queries') or {}
    changed = []
    for qid, cmd, extra in mapping:
        # 老实例用不带后缀的 id；仓库声明可能带 .env / .2.env 后缀，都要覆盖
        if qid.startswith('vnt.'):
            candidates = [qid, qid + '.env']
        elif qid == 'syncthing.key':
            candidates = [qid, qid + '.env', qid + '.2.env']
        else:
            candidates = [qid]
        for target_id in candidates:
            q = qs.get(target_id)
            if not isinstance(q, dict) or str(q.get('type') or 'command') != 'command':
                continue
            old = q.get('definition', {}).get('cmd') or ''
            if qid == 'rustdesk.id':
                # 保留本机已有的自动探测命令：纠正丢弃 stderr 的重定向，
                # 并用 Out-String 等待其异步输出（直接赋值捕获会拿到空串）
                new = old.replace('2>$null', '2>&1') if old else extra
                if '2>&1' not in new and '--get-id' in new:
                    new = new.replace('--get-id', '--get-id 2>&1')
                if '--get-id' in new and 'Out-String' not in new:
                    new = new.replace('--get-id 2>&1', '--get-id 2>&1 | Out-String')
                if not new:
                    new = extra
            else:
                new = cmd
            if new != old or q.get('command') != new:
                q.setdefault('definition', {})['cmd'] = new
                q['command'] = new
                changed.append(target_id)
            if qid in ('vnt.token', 'syncthing.key'):
                q['definition']['regex'] = extra
    if changed:
        K.save_queries(data)
    # 已有卡片是旧版派生的，补上 token/key 输入声明，保证升级后界面可见
    card_inputs = {
        'vnt': ('vntToken', 'VNT 访问 Token', '留空自动读取本机 web_access.toml',
                'VNT Web 面板的 token；留空则自动从 VNT 桌面版配置读取'),
        'syncthing': ('syncthingApiKey', 'Syncthing API Key', '留空自动读取 config.xml',
                      'Syncthing 设置→常规→API 密钥；留空则自动从本机 config.xml 读取'),
    }
    try:
        for cp in sorted(K.CARDS_DIR.glob('*.json')):
            card = K._read_json_file(cp)
            if not isinstance(card, dict):
                continue
            base = card.get('baseDefinition')
            if not isinstance(base, dict):
                continue
            spec = card_inputs.get(str(base.get('id')))
            if not spec:
                continue
            ckey, clabel, cph, chint = spec
            ins = base.get('inputs') or []
            if any(isinstance(x, dict) and x.get('key') == ckey for x in ins):
                continue
            ins.append({'key': ckey, 'label': clabel, 'type': 'password',
                        'default': '', 'placeholder': cph, 'hint': chint})
            base['inputs'] = ins
            if isinstance(base.get('vars'), dict) and ckey not in base['vars']:
                base['vars'][ckey] = ''
            card['baseDefinition'] = base
            K.save_card(card, backup=True)
            K.LOGGER.info('card input repaired: %s (%s)', cp.name, ckey)
    except Exception as exc:
        K._log_exc('_repair_known_queries.card', exc)
    settings['_queryRepair'] = _QUERY_REPAIR_VERSION
    # 性能：把仍停留在旧默认 5 秒的刷新间隔提到 15 秒；用户手动调过的值不碰
    if not settings.get('_refreshMigrated'):
        try:
            if int(settings.get('refreshMs') or 0) == 5000:
                settings['refreshMs'] = 15000
                K.LOGGER.info('refreshMs migrated 5000 -> 15000')
        except (TypeError, ValueError) as exc:
            K._log_exc('_repair_known_queries.refreshMs', exc)
        settings['_refreshMigrated'] = True
    K._write_settings(settings, backup=True)
    K.LOGGER.info('query definitions repaired: %s', ', '.join(sorted(set(changed))))
    return True

def ensure_config_v3():
    try:
        settings = K.load_settings()
        settings, _order_audit = K._merge_legacy_order(settings)
        has_cards = K.CARDS_DIR.exists() and any(K.CARDS_DIR.glob('*.json'))
        if settings.get('configVersion') == K.CONFIG_VERSION and has_cards:
            _repair_known_queries()
            if _order_audit['changed']:
                K._write_settings(settings, backup=True)
            return False
        backup_dir = _backup_pre_migration()
        _migrate_queries()
        expected, created, existing = _migrate_cards()
        schemes = _migrate_schemes(settings)
        _cleanup_v2(settings, expected, backup_dir)
        print('配置迁移 v2 -> v3 完成：新增卡片 %d，已存在 %d，方案 %d，备份 %s' % (created, existing, schemes, backup_dir))
        return True
    except Exception as exc:
        K._log_exc('ensure_config_v3', exc)
        print('配置迁移失败: %s' % K._exc_code(exc))
        return False

def save_settings(patch):
    """合并更新 settings.json，写入前备份。只接受全局设置白名单键。"""
    allowed = ('defaultWidth', 'masonryMinColWidth', 'lanAccess', 'requireToken', 'allowedHosts', 'requireSha256', 'allowRemotePluginEdits', 'allowLocalArbitraryCommands', 'allowLanRestart', 'instanceOrder', 'port')
    if not isinstance(patch, dict):
        K.LOGGER.warning('settings patch rejected: not an object')
        return (False, '请求必须是对象')
    err = K._validate_settings_patch(patch)
    if err:
        K.LOGGER.warning('settings patch rejected: %s', err)
        return (False, err)
    try:
        with K._store_lock:
            s = K.load_settings()
            for k in allowed:
                if k in patch:
                    s[k] = patch[k]
            K._write_settings(s, backup=True)
        return (True, '已保存')
    except Exception as exc:
        K._log_exc('save_settings', exc)
        K.LOGGER.exception('save_settings failed')
        return (False, '保存失败，请查看服务端日志')

def reset_access_password():
    """重新生成随机密码，只存加盐哈希；同时解除认证失败锁定。"""
    pw = K._gen_password()
    with K._store_lock:
        s = K.load_settings()
        s['accessTokenHash'] = K._hash_password(pw)
        K._write_settings(s, backup=True)
    with K._AUTH_FAIL_LOCK:
        K._AUTH_FAILURES.clear()
    K.LOGGER.info('access password reset, auth failures unlocked')
    return pw

def set_access_password(password):
    """设置自定义访问密码（只存加盐哈希）。返回 (是否成功, 提示)。"""
    pw = str(password or '').strip()
    if len(pw) < K.PASSWORD_MIN_LEN:
        return (False, '密码至少 %d 位' % K.PASSWORD_MIN_LEN)
    if pw != str(password or ''):
        return (False, '密码首尾不能包含空白')
    if len(set(pw)) < 4:
        return (False, '密码过于简单，请使用更多不同字符')
    if pw.lower() in ('password', '12345678', 'admin123', '1234567890', 'svc-dashboard', 'administrator'):
        return (False, '密码过于常见，请更换')
    with K._store_lock:
        s = K.load_settings()
        s['accessTokenHash'] = K._hash_password(pw)
        K._write_settings(s, backup=True)
    with K._AUTH_FAIL_LOCK:
        K._AUTH_FAILURES.clear()
    K.LOGGER.info('access password updated')
    return (True, '密码已保存')
# <<<END:S014>>>

# <<<SEGMENT:S017|4426-4625>>>
def safe_theme_id(tid):
    tid = str(tid or '').strip()
    if not K.re.fullmatch('[A-Za-z0-9_-]{1,60}', tid):
        return None
    return tid

def _read_theme_file(path):
    try:
        with open(path, encoding='utf-8-sig') as f:
            data = K.json.load(f)
        return data if isinstance(data, dict) else None
    except Exception as exc:
        K._log_exc('_read_theme_file', exc)
        return None

def _clean_theme_vars(vars_):
    if not isinstance(vars_, dict):
        return None
    out = {}
    for k, v in vars_.items():
        key = str(k).strip()
        if not key.startswith('--') or isinstance(v, (dict, list)):
            return None
        out[key] = str(v)
    return out

def list_themes(lang=None):
    """读取主题目录原始内容（隐藏内部快照），供配置页编辑完整字段。"""
    lang = K.resolve_language(lang)
    out = []
    default_id = None
    records, _ = _theme_source_records()
    for rec in records:
        data = K.copy.deepcopy(rec.get('data') or {})
        has_default = isinstance(data.get('_default'), dict)
        has_previous = isinstance(data.get('_previous'), dict)
        data.pop('_default', None)
        data.pop('_base', None)
        data.pop('_previous', None)
        item = dict(data)
        item['id'] = rec['id']
        item['_hasDefault'] = has_default
        item['_hasPrevious'] = has_previous
        item['name'] = theme_display_name(rec, lang, rec['id'])
        item['vars'] = _effective_theme_vars(rec['id'], data.get('vars'))
        item['default'] = data.get('default') is True
        if not isinstance(item.get('fontScale'), (int, float)):
            item['fontScale'] = DEFAULT_THEME_CONFIG.get('fontScale', 0.85)
        if item['default'] and default_id is None:
            default_id = item['id']
        out.append(item)
    if not out:
        for tid, t in DEFAULT_THEME_CONFIG['themes'].items():
            is_def = tid == DEFAULT_THEME_CONFIG.get('default')
            out.append({'id': tid, 'name': t.get('name', tid), 'default': is_def, 'fontScale': DEFAULT_THEME_CONFIG.get('fontScale', 0.85), 'vars': K.copy.deepcopy(t.get('vars') or {})})
            if is_def:
                default_id = tid
    if default_id is None and out:
        fallback = DEFAULT_THEME_CONFIG.get('default')
        default_id = fallback if any((t['id'] == fallback for t in out)) else out[0]['id']
    return (out, default_id)

def theme_payload(lang=None):
    themes, default_id = list_themes(lang)
    return {'themes': themes, 'default': default_id}

def backup_theme(path):
    try:
        K.THEME_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        ts = K.time.strftime('%Y%m%d-%H%M%S')
        tid = path.stem if K.Path(path).parent == K.THEME_DIR else K.Path(path).parent.name
        dst = K.THEME_BACKUP_DIR / (tid + '.' + ts + '.json')
        K.shutil.copy2(path, dst)
        K._prune_backups(K.THEME_BACKUP_DIR, '*')
        return dst.name
    except Exception as exc:
        K._log_exc('backup_theme', exc)
        return None

def _theme_default_snapshot(cfg):
    snap = K.copy.deepcopy(cfg)
    for k in ('_default', '_base', 'version', 'source', 'baseHash', 'default', 'id'):
        snap.pop(k, None)
    return snap

def _clear_theme_default(keep_id):
    for rec in _theme_source_records()[0]:
        if rec['id'] == keep_id:
            continue
        data = K.copy.deepcopy(rec.get('data') or {})
        if data.get('default') is not True:
            continue
        data.pop('default', None)
        try:
            K._atomic_write_json(rec['path'], data)
        except Exception as exc:
            K._log_exc('_clear_theme_default', exc)
            pass

def save_theme_config(tid, cfg):
    """保存完整主题 JSON 到 config/themes/<id>.json，内部默认快照由服务端维护。"""
    tid = safe_theme_id(tid)
    if not tid:
        return (False, '主题标识只能用字母、数字、下划线、连字符（1-60 字符）')
    if not isinstance(cfg, dict):
        return (False, '主题配置必须是 JSON 对象')
    name = str(cfg.get('name') or '').strip()
    if not name:
        return (False, 'name 不能为空')
    vars_ = _clean_theme_vars(cfg.get('vars') or {})
    if vars_ is None:
        return (False, 'vars 必须是对象，键以 -- 开头且值为单值')
    out = dict(cfg)
    out.pop('_base', None)
    out.pop('_default', None)
    out.pop('id', None)
    out['name'] = name
    out['vars'] = vars_
    if cfg.get('fontScale') is not None:
        try:
            out['fontScale'] = float(cfg['fontScale'])
        except (TypeError, ValueError):
            return (False, 'fontScale 必须是数字')
    if out.get('default') is not True:
        out.pop('default', None)
    try:
        K.THEME_DIR.mkdir(parents=True, exist_ok=True)
        path = _theme_path(tid)
        old = _read_theme_file(path) or {}
        snap = old.get('_default') if isinstance(old.get('_default'), dict) else None
        if snap is None and tid not in DEFAULT_THEME_CONFIG['themes']:
            snap = _theme_default_snapshot(out)
        if snap:
            out['_default'] = snap
        for k in ('version', 'source', 'baseHash'):
            if k not in out and k in old:
                out[k] = old[k]
        backup = backup_theme(path) if path.exists() else None
        K._atomic_write_json(path, out)
        if out.get('default') is True:
            _clear_theme_default(tid)
        return (True, '已保存到 config/themes/%s.json' % tid + ('（原文件备份为 %s）' % backup if backup else ''))
    except Exception as exc:
        K._log_exc('save_theme_config', exc)
        return (False, '写入失败: %s' % K._exc_code(exc))

def restore_theme_default(tid):
    """恢复主题默认值：优先内部快照，其次内置主题定义。"""
    tid = safe_theme_id(tid)
    if not tid:
        return (False, '非法主题标识')
    path = _theme_path(tid)
    if not path.exists():
        return (False, '主题不存在')
    old = _read_theme_file(path) or {}
    base = old.get('_default') if isinstance(old.get('_default'), dict) else None
    if base is None:
        builtin = DEFAULT_THEME_CONFIG['themes'].get(tid)
        if not builtin:
            return (False, '该主题没有默认快照')
        base = {'name': builtin.get('name', tid), 'fontScale': DEFAULT_THEME_CONFIG.get('fontScale', 0.85), 'vars': K.copy.deepcopy(builtin.get('vars') or {})}
    out = K.copy.deepcopy(base)
    for k in ('default', 'version', 'source', 'baseHash', '_base', '_previous'):
        if k in old:
            out[k] = old[k]
    if not out.get('version'):
        for sk in ('_base',):
            src = old.get(sk)
            if isinstance(src, dict) and src.get('version'):
                out['version'] = src['version']
                break
    if isinstance(old.get('_default'), dict):
        out['_default'] = old['_default']
    try:
        backup = backup_theme(path)
        K._atomic_write_json(path, out)
        return (True, '已恢复默认配置' + ('，原文件备份为 %s' % backup if backup else ''))
    except Exception as exc:
        K._log_exc('restore_theme_default', exc)
        return (False, '恢复失败: %s' % K._exc_code(exc))
# <<<END:S017>>>

