# -*- coding: utf-8 -*-
"""L4 插件定义、模板同步、旧格式兼容。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401

# <<<SEGMENT:S012|1846-2359>>>
def _read_json_file(path):
    try:
        with open(path, encoding='utf-8-sig') as f:
            data = K.json.load(f)
        return data if isinstance(data, dict) else None
    except Exception as exc:
        K._log_exc('_read_json_file', exc)
        return None

def _plugin_source_records():
    """扫描模板来源。

    支持两种形态：
      - 单文件：config/plugins/<id>.json
      - 目录：  config/plugins/<id>/<id>.json（+ 语言文件 <id>.<lang>.json，本轮只发现不解析）
    同一 id 同时存在文件与目录时报错并跳过该模板。
    """
    if not K.PLUGIN_DIR.exists():
        return ([], [])
    records, errors, by_id = ([], [], {})
    for path in sorted(K.PLUGIN_DIR.glob('*.json')):
        data = _read_json_file(path)
        pid = safe_plugin_id((data or {}).get('id') or path.stem)
        if not pid:
            continue
        rec = {'id': pid, 'path': path, 'form': 'file', 'data': data, 'lang_files': []}
        if pid in by_id:
            errors.append('模板 %s 同时存在文件与目录，已跳过' % pid)
            by_id.pop(pid, None)
            continue
        by_id[pid] = rec
    for folder in sorted(K.PLUGIN_DIR.iterdir()):
        if not folder.is_dir():
            continue
        # 目录形态主文件优先用 <目录名>.json（与单文件形态同名），
        # 兼容旧版安装遗留的 plugin.json。
        plugin_file = folder / (folder.name + '.json')
        if not plugin_file.exists():
            plugin_file = folder / 'plugin.json'
        if not plugin_file.exists():
            continue
        data = _read_json_file(plugin_file)
        pid = safe_plugin_id((data or {}).get('id') or folder.name)
        if not pid:
            continue
        legacy_main = folder / 'plugin.json'
        lang_files = sorted([p.name for p in folder.glob('*.json')
                             if p.name != plugin_file.name and not (legacy_main.exists() and p.name == 'plugin.json')])
        rec = {'id': pid, 'path': plugin_file, 'form': 'dir', 'data': data, 'lang_files': lang_files}
        if pid in by_id:
            errors.append('模板 %s 同时存在文件与目录，已跳过' % pid)
            by_id.pop(pid, None)
            continue
        by_id[pid] = rec
    order = K.template_order()

    def key(rec):
        if rec['id'] in order:
            return (0, order.index(rec['id']), rec['id'])
        return (1, 0, rec['id'])
    records = sorted(by_id.values(), key=key)
    return (records, errors)
SUPPORTED_LANGUAGES = ('zh-CN', 'zh-TW', 'en', 'ja', 'ko')
DEFAULT_LANGUAGE = 'zh-CN'
LANG_ALIASES = {'zh-cn': 'zh-CN', 'zh-sg': 'zh-CN', 'zh-my': 'zh-CN', 'zh-hk': 'zh-TW', 'zh-mo': 'zh-TW', 'zh-tw': 'zh-TW', 'zh-hans': 'zh-CN', 'zh-hant': 'zh-TW'}

def resolve_language(preferred=None):
    """按「别名 → 精确匹配 → 主语言匹配」选择语言；无匹配回退中文。"""
    values = preferred if isinstance(preferred, list) else [preferred]
    langs = [str(x).strip() for x in values if str(x or '').strip()]
    for lang in langs:
        norm = lang.replace('_', '-').lower()
        hit = LANG_ALIASES.get(norm)
        if not hit:
            parts = norm.split('-')
            if len(parts) > 2:
                hit = LANG_ALIASES.get('-'.join(parts[:2]))
        if hit:
            return hit
    for lang in langs:
        if lang in SUPPORTED_LANGUAGES:
            return lang
    for lang in langs:
        primary = lang.replace('_', '-').split('-')[0].lower()
        for supported in SUPPORTED_LANGUAGES:
            if supported.lower().split('-')[0] == primary:
                return supported
    return DEFAULT_LANGUAGE

def _language_file_path(lang):
    lang = str(lang or '').strip()
    if lang not in SUPPORTED_LANGUAGES:
        return None
    return K.I18N_DIR / (lang + '.json')

def load_ui_messages(lang):
    """读取全局界面语言包（项目根目录 i18n/<lang>.json，扁平 key）。"""
    path = _language_file_path(lang)
    data = _read_json_file(path) if path else None
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in data.items() if isinstance(k, str) and isinstance(v, str) and v.strip()}

def plugin_language_candidates(record, lang):
    """插件语言文件：仅目录形态支持 <id>/<id>.<lang>.json。"""
    if not isinstance(record, dict) or not record.get('id'):
        return []
    if record.get('form') != 'dir':
        return []
    pid = str(record['id'])
    folder = K.Path(record['path']).parent
    return [{'layout': 'dir', 'path': folder / ('%s.%s.json' % (pid, str(lang)))}]

def load_language_overrides(record, lang=None):
    """加载插件语言包；只覆盖存在的内容 key，缺失项由插件默认文案兜底。"""
    for item in plugin_language_candidates(record, lang):
        data = _read_json_file(item['path'])
        if isinstance(data, dict):
            return {str(k): v for k, v in data.items() if isinstance(k, str) and isinstance(v, str) and v.strip()}
    return {}

def ui_language_candidates(lang):
    """全局界面语言包位置：项目根目录 i18n/<lang>.json（随代码进版本库）。"""
    path = _language_file_path(lang)
    return [{'layout': 'root', 'path': path}] if path else []

def resolve_text(key, overrides=None, default=None):
    """回退顺序：当前语言 → 插件默认文案 → key/id。"""
    if isinstance(overrides, dict):
        value = overrides.get(key)
        if value not in (None, ''):
            return value
    if default not in (None, ''):
        return default
    return key

def _find_lang_target(items, token):
    if not isinstance(items, list):
        return None
    token = str(token)
    if token.isdigit():
        idx = int(token)
        return idx if 0 <= idx < len(items) else None
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        for k in ('key', 'id', 'path', 'from', 'name', 'title'):
            value = item.get(k)
            if value is not None and str(value) == token:
                return i
    return None

def _apply_language_override(data, path, value):
    parts = str(path).split('.')
    head = parts[0]
    if head in ('id', 'plugin', 'lang', 'language'):
        return
    if len(parts) == 1 and head in ('name', 'description', 'title'):
        data[head] = value
        return
    if head == 'fields' and len(parts) >= 2:
        arr = data.get('fields')
        idx = _find_lang_target(arr, parts[1])
        if idx is not None:
            arr[idx]['label'] = value
        return
    if head == 'table' and len(parts) >= 3 and (parts[1] == 'columns'):
        arr = (data.get('table') or {}).get('columns')
        idx = _find_lang_target(arr, parts[2])
        if idx is not None:
            arr[idx]['label'] = value
        return
    if head == 'tables' and len(parts) >= 3:
        arr = data.get('tables')
        idx = _find_lang_target(arr, parts[1])
        if idx is None:
            return
        item = arr[idx]
        if parts[2] == 'title':
            item['title'] = value
        elif parts[2] == 'columns' and len(parts) >= 4:
            cidx = _find_lang_target(item.get('columns'), parts[3])
            if cidx is not None:
                item['columns'][cidx]['label'] = value
        return
    if head == 'inputs' and len(parts) >= 2:
        arr = data.get('inputs')
        idx = _find_lang_target(arr, parts[1])
        if idx is not None:
            field = parts[2] if len(parts) >= 3 else 'label'
            if field in ('label', 'hint', 'placeholder'):
                arr[idx][field] = value
        return
    cur = data
    for i, seg in enumerate(parts[:-1]):
        if isinstance(cur, dict):
            nxt = cur.get(seg)
            if not isinstance(nxt, (dict, list)):
                return
            cur = nxt
        elif isinstance(cur, list):
            if not seg.isdigit() or int(seg) >= len(cur):
                return
            cur = cur[int(seg)]
        else:
            return
    if isinstance(cur, dict):
        cur[parts[-1]] = value

def apply_plugin_language(data, record, lang):
    """把插件语言包覆盖到模板/卡片定义上（不改变原对象）。"""
    if not isinstance(data, dict) or not isinstance(record, dict):
        return data
    overrides = load_language_overrides(record, lang)
    if not overrides:
        return data
    out = K.copy.deepcopy(data)
    for key, value in overrides.items():
        _apply_language_override(out, key, value)
    return out

def language_catalog(records=None):
    """语言文件发现结果：界面语言包与插件语言文件的实际存在情况。"""
    records = records if records is not None else _plugin_source_records()[0]
    ui = []
    for lang in SUPPORTED_LANGUAGES:
        path = _language_file_path(lang)
        if path and path.exists():
            ui.append({'lang': lang, 'name': path.name})
    out = []
    for rec in records:
        files = []
        for name in rec.get('lang_files') or []:
            files.append({'name': name, 'layout': 'dir'})
        out.append({'id': rec.get('id'), 'form': rec.get('form'), 'languages': files})
    return {'ui': ui, 'plugins': out}

def _ordered_plugin_files():
    """兼容旧调用名：返回可读取的模板路径（目录形态返回 <目录名>.json）。"""
    return [r['path'] for r in _plugin_source_records()[0]]

def safe_plugin_id(name):
    name = str(name or '').strip()
    if name.lower().endswith('.json'):
        name = name[:-5]
    return name if K.re.fullmatch('[A-Za-z0-9_-]{1,60}', name) else None

def make_instance_id(plugin_id, target_key='default'):
    """单实例固定 <pluginId>__default；多实例用目标键的稳定哈希。"""
    pid = str(plugin_id)
    target = str(target_key or 'default')
    if target == 'default':
        return pid + '__default'
    digest = K.hashlib.sha256((pid + '\x00' + target).encode('utf-8')).hexdigest()[:10]
    return pid + '__' + digest

def make_card_id(plugin_id):
    pid = safe_plugin_id(plugin_id)
    if not pid:
        return None
    for _ in range(50):
        cid = '%s__%s' % (pid, K.uuid.uuid4().hex[:8])
        if not K._card_path(cid).exists():
            return cid
    return None

def _template_definition(template, pid, persist_queries=True):
    """模板 -> 卡片基线定义（去掉内部字段，步骤改为查询引用）。"""
    cfg = upgrade_config(K.copy.deepcopy(template))
    for k in ('enabled', 'interval', 'scope', 'source', 'baseHash', 'sharedSteps', '_default', '_base', '_previous', '_instances', '_error', '_file'):
        cfg.pop(k, None)
    cfg['id'] = pid
    cfg['name'] = str(template.get('name') or pid)
    if not isinstance(cfg.get('vars'), dict):
        cfg.pop('vars', None)
    cfg['steps'] = K.normalize_steps_to_queries(cfg, pid, persist=persist_queries)
    return cfg

def _dynamic_target_param(template):
    targets = template.get('targets')
    if not isinstance(targets, dict):
        return None
    if targets.get('mode') == 'dynamic' or targets.get('from') or targets.get('param'):
        return str(targets.get('param') or 'targets')
    return None

def _target_cache_path(template_id):
    pid = safe_plugin_id(template_id)
    return K.TARGET_CACHE_DIR / (pid + '.json') if pid else None

def load_target_cache(template_id):
    path = _target_cache_path(template_id)
    if not path or not path.exists():
        return None
    data = _read_json_file(path)
    if not isinstance(data, dict) or not isinstance(data.get('rows'), list):
        return None
    return data

def _save_target_cache(template_id, rows):
    pid = safe_plugin_id(template_id)
    path = _target_cache_path(pid)
    if not pid or not path or (not rows):
        return
    try:
        old = load_target_cache(pid) or {}
        old_rows = old.get('rows') if isinstance(old.get('rows'), list) else []
        if K._json_eq(old_rows, rows) and old.get('fetchedAt'):
            return
        K._atomic_write_json(path, {'templateId': pid, 'fetchedAt': K._now(), 'rows': rows})
    except Exception as exc:
        K._log_exc('_save_target_cache', exc)
        pass

def _dynamic_target_rows(targets_cfg, entry, ctx):
    """按模板动态目标声明解析目标行；失败返回空列表。"""
    if not isinstance(targets_cfg, dict):
        return []
    source = targets_cfg.get('from')
    raw = K.dig(ctx, source) if source else None
    if not isinstance(raw, list):
        for t in [entry.get('table')] + list(entry.get('tables') or []):
            if isinstance(t, dict) and isinstance(t.get('rows'), list):
                raw = t['rows']
                break
    key_field = str(targets_cfg.get('key') or 'key')
    label_field = str(targets_cfg.get('label') or key_field)
    rows, seen = ([], set())
    for item in raw:
        if not isinstance(item, dict):
            continue
        key = item.get(key_field, item.get('key'))
        if key in (None, ''):
            continue
        key = str(key)
        if key in seen:
            continue
        seen.add(key)
        label = item.get(label_field, item.get('label', key))
        rows.append({'key': key, 'label': str(label if label not in (None, '') else key)})
    return rows

def _card_overlay_from_params(template, params, dyn_param=None):
    """实例参数 -> 覆盖层；动态目标选择不在覆盖层。"""
    overlay = {}
    if not isinstance(params, dict):
        return overlay
    base_vars = K.effective_vars(template)
    for key, value in params.items():
        if dyn_param and key == dyn_param:
            continue
        if key not in base_vars or not K._json_eq(base_vars.get(key), value):
            overlay['vars/%s' % key] = K.copy.deepcopy(value)
    return overlay

def _normalize_selected_targets(value):
    if value is None:
        return None
    if not isinstance(value, list):
        return None
    seen, out = (set(), [])
    for item in value:
        s = str(item)
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out

def card_from_template(template, instance, pid, card_id=None):
    """把模板 + 实例记录物化为一张独立卡片。"""
    cid = K.safe_card_id(card_id or instance.get('id'))
    if not cid:
        return None
    base = _template_definition(template, pid)
    dyn_param = _dynamic_target_param(template)
    params = instance.get('params') if isinstance(instance.get('params'), dict) else {}
    selected = None
    if dyn_param:
        selected = _normalize_selected_targets(params.get(dyn_param))
    now = K._now()
    settings = {'label': str(instance.get('label') or template.get('name') or pid), 'enabled': instance.get('enabled') is not False, 'interval': max(0, int(instance.get('interval') or 0)), 'selectedTargets': selected, 'targetKey': str(instance.get('targetKey') or 'default')}
    return {'schemaVersion': K.CARD_SCHEMA_VERSION, 'id': cid, 'derivedFrom': {'templateId': pid, 'version': str(template.get('version') or ''), 'baseHash': K._json_hash(base), 'derivedAt': now}, 'baseDefinition': base, 'overlay': _card_overlay_from_params(template, params, dyn_param), 'cardSettings': settings, 'createdAt': str(instance.get('createdAt') or now), 'updatedAt': str(instance.get('updatedAt') or now)}

def _card_effective_params(card):
    """卡片当前生效的变量（含输入默认值），动态目标选择单独返回。"""
    definition = K.materialize_card(card)
    params = K.effective_vars(definition)
    dyn_param = _dynamic_target_param(definition)
    selected = (card.get('cardSettings') or {}).get('selectedTargets')
    if dyn_param and selected is not None:
        params[dyn_param] = K.copy.deepcopy(selected)
    return params

def _card_instance_view(card, template=None, template_def=None):
    """卡片 -> 配置界面使用的扁平实例视图，附带模板同步状态。"""
    definition = K.materialize_card(card)
    settings = card.get('cardSettings') or {}
    params = K.effective_vars(definition)
    selected = settings.get('selectedTargets')
    dyn_param = _dynamic_target_param(definition)
    if dyn_param and selected is not None:
        params[dyn_param] = K.copy.deepcopy(selected)
    return {'id': card.get('id'), 'templateId': str((card.get('derivedFrom') or {}).get('templateId') or str(card.get('id') or '').split('__', 1)[0]), 'targetKey': str(settings.get('targetKey') or 'default'), 'label': str(settings.get('label') or definition.get('name') or card.get('id')), 'labelDefault': str(definition.get('name') or card.get('id')), 'enabled': settings.get('enabled') is not False, 'params': params, 'paramsDefault': K.effective_vars(definition), 'state': 'active', 'interval': max(0, int(settings.get('interval') or 0)), 'hasOverlay': bool(card.get('overlay')), 'overlayCount': len(card.get('overlay') or {}), 'derivedFrom': K.copy.deepcopy(card.get('derivedFrom') or {}), 'sync': K._card_sync_info(card, template, template_def), 'createdAt': card.get('createdAt'), 'updatedAt': card.get('updatedAt')}

def _apply_params_to_card(card, new_params):
    """按“整份参数替换”的旧语义更新卡片覆盖层与 selectedTargets。"""
    definition = K.materialize_card(card)
    dyn_param = _dynamic_target_param(definition)
    base_vars = K.effective_vars(card.get('baseDefinition') or {})
    new_params = new_params if isinstance(new_params, dict) else {}
    old_overlay = card.get('overlay') if isinstance(card.get('overlay'), dict) else {}
    overlay = {k: v for k, v in old_overlay.items() if not k.startswith('vars/')}
    selected = (card.get('cardSettings') or {}).get('selectedTargets')
    if dyn_param:
        selected = _normalize_selected_targets(new_params.get(dyn_param))
    for key, value in new_params.items():
        if dyn_param and key == dyn_param:
            continue
        if key not in base_vars or not K._json_eq(base_vars.get(key), value):
            overlay['vars/%s' % key] = K.copy.deepcopy(value)
    card['overlay'] = overlay
    settings = card.setdefault('cardSettings', {})
    if dyn_param:
        settings['selectedTargets'] = selected
    return card
# <<<END:S012>>>

# <<<SEGMENT:S025|6239-6283>>>
def upgrade_config(cfg):
    """旧插件的 type 自动转成 steps/fields，保证历史配置仍可用。"""
    if cfg.get('steps') is not None:
        return cfg
    c = dict(cfg)
    t = c.pop('type', '')
    if t in ('windows_service',):
        c.setdefault('steps', [{'id': 'svc', 'type': 'service', 'services': c.pop('services', []), 'cache': 5}])
        cols = [{'label': '服务', 'path': 'display'}, {'label': '状态', 'path': 'status', 'format': 'service', 'dot': True}, {'label': '启动', 'path': 'startType'}]
        if c.pop('showProcess', True):
            cols += [{'label': 'PID', 'path': 'pid', 'num': True}, {'label': '内存', 'path': 'memMB', 'format': 'mb', 'num': True}, {'label': 'CPU', 'path': 'cpuPct', 'format': 'pct', 'num': True}]
        c.setdefault('table', {'from': 'svc.rows', 'columns': cols})
        c.setdefault('online', {'from': 'svc.rows', 'path': '0.status', 'equals': 'Running'})
    elif t in ('remote_app',):
        svc = c.pop('service', '')
        exe = c.pop('exe', '')
        steps = [{'id': 'svc', 'type': 'service', 'services': [svc], 'cache': 5}]
        if exe:
            ps = "$v=(Get-Item -LiteralPath '%s').VersionInfo; if($v.FileVersion){$v.FileVersion}else{$v.ProductVersion}" % exe.replace("'", "''")
            steps.append({'id': 'ver', 'type': 'command', 'cmd': ps, 'cache': 86400})
        c.setdefault('steps', steps)
        c.setdefault('fields', [{'label': '状态', 'from': 'svc.rows.0.status', 'format': 'service'}, {'label': 'PID', 'from': 'svc.rows.0.pid'}, {'label': '内存', 'from': 'svc.rows.0.memMB', 'format': 'mb'}, {'label': '版本', 'from': 'ver._text'}])
        c['online'] = {'from': 'svc.rows.0.status', 'equals': 'Running'}
    elif t == 'http':
        c['steps'] = [{'id': 'http', 'type': 'http', 'url': c.pop('url', ''), 'method': c.get('method', 'GET'), 'expect': c.pop('expect', 'json'), 'headers': c.get('headers', {}), 'timeout': c.get('timeout', 5), 'parse': c.get('expect', 'json')}]
    return c
# <<<END:S025>>>

