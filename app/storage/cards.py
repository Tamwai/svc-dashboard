# -*- coding: utf-8 -*-
"""L4 v3 卡片存储、覆盖层、双轨收敛 card_action。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401

# <<<SEGMENT:S010|1099-1462>>>
def _now():
    return K.time.strftime('%Y-%m-%d %H:%M:%S')

def _json_hash(obj):
    raw = K.json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return K.hashlib.sha256(raw.encode('utf-8')).hexdigest()

def _json_eq(a, b):
    return _json_hash(a) == _json_hash(b)

def _path_get(obj, path):
    cur = obj
    for seg in str(path).split('/'):
        if isinstance(cur, dict):
            if seg not in cur:
                return None
            cur = cur[seg]
        elif isinstance(cur, list):
            if not seg.isdigit():
                return None
            idx = int(seg)
            if idx < 0 or idx >= len(cur):
                return None
            cur = cur[idx]
        else:
            return None
    return cur

def _list_index(items, seg):
    if seg.isdigit():
        idx = int(seg)
        return idx if 0 <= idx < len(items) else None
    for i, item in enumerate(items):
        if isinstance(item, dict) and (str(item.get('key')) == seg or str(item.get('id')) == seg):
            return i
    return None

def _path_set(obj, path, value):
    parts = str(path).split('/')
    cur = obj
    for i, seg in enumerate(parts[:-1]):
        last = i == len(parts) - 2
        if isinstance(cur, dict):
            nxt = cur.get(seg)
            if last:
                if not isinstance(nxt, (dict, list)):
                    nxt = {}
                    cur[seg] = nxt
                cur = nxt
                break
            if not isinstance(nxt, (dict, list)):
                nxt = {}
                cur[seg] = nxt
            cur = nxt
        elif isinstance(cur, list):
            idx = _list_index(cur, seg)
            if idx is None:
                return False
            if last:
                cur = cur[idx]
                break
            if not isinstance(cur[idx], (dict, list)):
                cur[idx] = {}
            cur = cur[idx]
        else:
            return False
    seg = parts[-1]
    if isinstance(cur, dict):
        cur[seg] = value
        return True
    if isinstance(cur, list):
        idx = _list_index(cur, seg)
        if idx is not None:
            cur[idx] = value
            return True
    return False

def _path_del(obj, path):
    parts = str(path).split('/')
    cur = obj
    for seg in parts[:-1]:
        if isinstance(cur, dict):
            cur = cur.get(seg)
        elif isinstance(cur, list):
            idx = _list_index(cur, seg)
            cur = cur[idx] if idx is not None else None
        else:
            return False
        if cur is None:
            return False
    seg = parts[-1]
    if isinstance(cur, dict) and seg in cur:
        cur.pop(seg, None)
        return True
    if isinstance(cur, list):
        idx = _list_index(cur, seg)
        if idx is not None:
            cur.pop(idx)
            return True
    return False

def _apply_overlay(base, overlay):
    if not isinstance(overlay, dict):
        return base
    for path, value in overlay.items():
        if value is None:
            _path_del(base, path)
        else:
            _path_set(base, path, K.copy.deepcopy(value))
    return base

def safe_card_id(card_id):
    cid = str(card_id or '').strip()
    return cid if K.re.fullmatch('[A-Za-z0-9_-]{1,120}', cid) else None

def _card_path(card_id):
    cid = safe_card_id(card_id)
    return K.CARDS_DIR / (cid + '.json') if cid else None

def load_card(card_id):
    path = _card_path(card_id)
    if not path or not path.exists():
        return None
    data = K._read_json_file(path)
    if not isinstance(data, dict):
        return None
    data.setdefault('id', path.stem)
    data.setdefault('overlay', {})
    data.setdefault('baseDefinition', {})
    data.setdefault('cardSettings', {})
    return data

def list_cards():
    if not K.CARDS_DIR.exists():
        return []
    cards = []
    for path in K.CARDS_DIR.glob('*.json'):
        card = load_card(path.stem)
        if card:
            cards.append(card)
    order = card_order()
    rank = {str(x): i for i, x in enumerate(order) if x}

    def key(card):
        cid = str(card.get('id') or '')
        return (rank.get(cid, len(rank) + 1), cid)
    cards.sort(key=key)
    return cards

def _card_backup_name(card_id, critical=False):
    ts = K.time.strftime('%Y%m%d-%H%M%S')
    base = '%s.%s' % (safe_card_id(card_id), ts)
    suffix = '.critical.json' if critical else '.json'
    name = base + suffix
    n = 1
    while (K.CARD_BACKUP_DIR / name).exists():
        name = '%s-%d%s' % (base, n, suffix)
        n += 1
    return name

def _rotate_card_backups(card_id, critical=False):
    cid = safe_card_id(card_id)
    if critical or not cid or (not K.CARD_BACKUP_DIR.exists()):
        return
    limit = K.CARD_BACKUP_LIMIT
    items = []
    for p in K.CARD_BACKUP_DIR.glob(cid + '.*.json'):
        is_critical = p.name.endswith('.critical.json')
        if is_critical == bool(critical):
            items.append(p)
    items.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for p in items[limit:]:
        try:
            p.unlink()
        except Exception as exc:
            K._log_exc('_rotate_card_backups', exc)
            pass

def backup_card(card, critical=False):
    """备份卡片文件；critical=True 时不参与自动轮换。"""
    if not isinstance(card, dict) or not safe_card_id(card.get('id')):
        return None
    try:
        K.CARD_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        name = _card_backup_name(card['id'], critical)
        K._atomic_write_json(K.CARD_BACKUP_DIR / name, card)
        _rotate_card_backups(card['id'], critical=critical)
        return name
    except Exception as exc:
        K._log_exc('backup_card', exc)
        return None

def save_card(card, backup=True, critical=False):
    cid = safe_card_id((card or {}).get('id'))
    if not cid:
        return False
    with K._store_lock:
        card = K.copy.deepcopy(card)
        card['id'] = cid
        card['schemaVersion'] = K.CARD_SCHEMA_VERSION
        card.setdefault('createdAt', _now())
        card['updatedAt'] = _now()
        card.setdefault('overlay', {})
        card.setdefault('cardSettings', {})
        if backup:
            old = load_card(cid)
            if old:
                backup_card(old, critical=critical)
        K._atomic_write_json(_card_path(cid), card)
    return True

def delete_card(card_id):
    card = load_card(card_id)
    if not card:
        return (False, '卡片不存在')
    backup_card(card, critical=True)
    try:
        _card_path(card['id']).unlink()
    except Exception as exc:
        K._log_exc('delete_card', exc)
        return (False, '删除卡片失败: %s' % K._exc_code(exc))
    with K._store_lock:
        s = K.load_settings()
        _set_card_order(s, [x for x in card_order(s) if x != card['id']])
        K._write_settings(s, backup=True)
    for scheme in K.list_schemes():
        layout = scheme.get('cardLayout')
        if isinstance(layout, dict) and card['id'] in layout:
            layout.pop(card['id'], None)
            scheme['version'] = int(scheme.get('version') or 0) + 1
            K.save_scheme(scheme, backup=True)
    return (True, '卡片已删除（模板仍保留，可再派生）')

def _rewrite_query_ids(value, mapping):
    if isinstance(value, dict):
        for key in list(value.keys()):
            if key == 'queryId' and value.get(key) in mapping:
                value[key] = mapping[value[key]]
            else:
                _rewrite_query_ids(value[key], mapping)
    elif isinstance(value, list):
        for item in value:
            _rewrite_query_ids(item, mapping)

def copy_card(card_id):
    """复制为独立卡片：新 id、标题追加副本，私有查询随之复制。"""
    source = load_card(card_id)
    if not source:
        return (False, '卡片不存在', None)
    pid = str((source.get('derivedFrom') or {}).get('templateId') or str(source.get('id') or '').split('__', 1)[0])
    new_id = K.make_card_id(pid)
    if not new_id:
        return (False, '无法生成卡片 ID', None)
    card = K.copy.deepcopy(source)
    card['id'] = new_id
    card['createdAt'] = _now()
    card['updatedAt'] = _now()
    card.pop('sync', None)
    cs = card.setdefault('cardSettings', {})
    cs['label'] = str(cs.get('label') or source.get('id')) + ' 副本'
    cs['targetKey'] = 'copy-' + new_id.split('__')[-1]
    definition = materialize_card(source)
    store = K.load_queries()
    queries = store.get('queries') or {}
    mapping = {}
    suffix = new_id.split('__')[-1]
    for step in definition.get('steps') or []:
        if not isinstance(step, dict):
            continue
        qid = str(step.get('queryId') or '').strip()
        q = queries.get(qid)
        if not qid or not isinstance(q, dict) or q.get('shared') is not False:
            continue
        new_qid = '%s.copy.%s' % (qid, suffix)
        n = 2
        while new_qid in queries:
            new_qid = '%s.copy.%s-%d' % (qid, suffix, n)
            n += 1
        qnew = K.copy.deepcopy(q)
        qnew['id'] = new_qid
        qnew['name'] = str(q.get('name') or qid) + '（副本）'
        qnew['shared'] = False
        qnew['createdAt'] = _now()
        qnew['updatedAt'] = _now()
        queries[new_qid] = qnew
        mapping[qid] = new_qid
    if mapping:
        store['queries'] = queries
        K.save_queries(store)
        _rewrite_query_ids(card.get('baseDefinition') or {}, mapping)
        _rewrite_query_ids(card.get('overlay') or {}, mapping)
    if not save_card(card, backup=False):
        return (False, '卡片写入失败', None)
    with K._store_lock:
        s = K.load_settings()
        order = card_order(s)
        _set_card_order(s, order if new_id in order else order + [new_id])
        K._write_settings(s, backup=True)
    return (True, '已复制为卡片 %s' % new_id, new_id)

def save_card_as_template(card_id):
    """把卡片当前定义另存为本地模板；不修改卡片本身。"""
    card = load_card(card_id)
    if not card:
        return (False, '卡片不存在', None)
    pid = str((card.get('derivedFrom') or {}).get('templateId') or str(card.get('id') or '').split('__', 1)[0])
    path = K.PLUGIN_DIR / (pid + '.json')
    if path.exists() or (K.PLUGIN_DIR / pid).is_dir():
        return (False, '模板 %s 已存在，请先重命名或删除旧模板' % pid, None)
    cfg = materialize_card(card)
    for key in list(cfg.keys()):
        if str(key).startswith('_'):
            cfg.pop(key, None)
    cfg['id'] = pid
    cfg['name'] = str(cfg.get('name') or (card.get('cardSettings') or {}).get('label') or pid)
    cfg.setdefault('version', '1.0.0')
    cfg['source'] = 'card:%s' % card_id
    try:
        K._atomic_write_json(path, cfg)
    except Exception as exc:
        K._log_exc('save_card_as_template', exc)
        return (False, '模板写入失败: %s' % K._exc_code(exc), None)
    with K._store_lock:
        s = K.load_settings()
        groups = template_order(s)
        _set_template_order(s, groups if pid in groups else groups + [pid])
        K._write_settings(s, backup=True)
    return (True, '已从卡片另存为模板 %s' % pid, pid)

def materialize_card(card):
    """运行时定义 = baseDefinition + overlay。"""
    base = K.copy.deepcopy(card.get('baseDefinition') or {})
    if not isinstance(base.get('vars'), dict):
        base.pop('vars', None)
    return _apply_overlay(base, card.get('overlay') or {})
# <<<END:S010>>>

# <<<SEGMENT:S013|2360-2761>>>
_MISSING = object()

def _flatten_leaves(value, prefix, out):
    if isinstance(value, dict):
        for key, item in value.items():
            _flatten_leaves(item, prefix + '/' + str(key) if prefix else str(key), out)
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            _flatten_leaves(item, '%s/%d' % (prefix, idx) if prefix else str(idx), out)
    else:
        out[prefix] = value

def _diff_definition_overlay(base, value):
    """把当前定义与基线对比，生成只含差异路径的覆盖层。"""
    overlay = {}

    def walk(b, v, path):
        if isinstance(b, dict) and isinstance(v, dict):
            for key in b:
                child = path + '/' + str(key) if path else str(key)
                if key not in v:
                    overlay[child] = None
                else:
                    walk(b[key], v[key], child)
            for key in v:
                if key not in b:
                    overlay[path + '/' + str(key) if path else str(key)] = K.copy.deepcopy(v[key])
        elif isinstance(b, list) and isinstance(v, list):
            if not _json_eq(b, v):
                overlay[path] = K.copy.deepcopy(v)
        elif not _json_eq(b, v):
            overlay[path] = K.copy.deepcopy(v)
    walk(base if isinstance(base, dict) else {}, value if isinstance(value, dict) else {}, '')
    overlay.pop('', None)
    return overlay

def _safe_list_item(obj, section, index, key=None):
    cur = obj
    for seg in str(section).split('/'):
        cur = cur.get(seg) if isinstance(cur, dict) else None
    if not isinstance(cur, list) or index < 0 or index >= len(cur):
        return None
    item = cur[index]
    return item if isinstance(item, dict) else None

def _conflict_label(path, mine, theirs):
    parts = str(path).split('/')
    item = None
    if len(parts) >= 2 and parts[1].isdigit():
        section = parts[0]
        idx = int(parts[1])
        for src in (mine, theirs):
            if isinstance(src, dict):
                item = _safe_list_item(src, section, idx)
                if item is not None:
                    break
    suffix = '.'.join(parts[2:])
    if item is not None:
        name = item.get('label') or item.get('id') or item.get('key') or '#%d' % (int(parts[1]) + 1)
        if parts[0] == 'fields':
            return '字段「%s」%s' % (name, '· ' + suffix if suffix else '')
        if parts[0] == 'steps':
            return '步骤「%s」%s' % (name, '· ' + suffix if suffix else '')
        if parts[0] == 'table' and len(parts) >= 3 and (parts[2] == 'columns'):
            return '表格列「%s」%s' % (name, '· ' + ('.'.join(parts[3:]) or '') if suffix else '')
    if parts[0] == 'tables' and len(parts) >= 3 and parts[1].isdigit():
        table_item = None
        for src in (mine, theirs):
            if isinstance(src, dict):
                table_item = _safe_list_item(src, 'tables', int(parts[1]))
                if table_item is not None:
                    break
        table_name = (table_item or {}).get('title') or '#%d' % (int(parts[1]) + 1)
        if parts[2] == 'columns' and len(parts) >= 4 and parts[3].isdigit() and table_item:
            col_item = _safe_list_item(table_item, 'columns', int(parts[3]))
            col_name = (col_item or {}).get('label') or (col_item or {}).get('path') or '#%d' % (int(parts[3]) + 1)
            return '表格「%s」列「%s」%s' % (table_name, col_name, suffix)
        return '表格「%s」%s' % (table_name, suffix)
    if parts[0] == 'vars' and len(parts) > 1:
        return '参数「%s」' % parts[1]
    return '模板 ' + str(path).replace('/', '.')

def _three_way_merge(base, mine, theirs):
    """base=派生基线，mine=本卡定义，theirs=新模板；冲突默认保留本卡。"""
    merged = K.copy.deepcopy(theirs) if isinstance(theirs, dict) else {}
    base_leaves, mine_leaves, theirs_leaves = ({}, {}, {})
    _flatten_leaves(base if isinstance(base, dict) else {}, '', base_leaves)
    _flatten_leaves(mine if isinstance(mine, dict) else {}, '', mine_leaves)
    _flatten_leaves(theirs if isinstance(theirs, dict) else {}, '', theirs_leaves)

    def same(a, b):
        if a is _MISSING and b is _MISSING:
            return True
        if a is _MISSING or b is _MISSING:
            return False
        return _json_eq(a, b)

    def put(value):
        if value is _MISSING:
            _path_del(merged, path)
        else:
            _path_set(merged, path, K.copy.deepcopy(value))
    conflicts = []
    for path in sorted(set(base_leaves) | set(mine_leaves) | set(theirs_leaves)):
        b = base_leaves.get(path, _MISSING)
        m = mine_leaves.get(path, _MISSING)
        t = theirs_leaves.get(path, _MISSING)
        if same(m, b):
            continue
        if same(t, b):
            put(m)
            continue
        if same(m, t):
            continue
        conflicts.append({'path': path, 'label': _conflict_label(path, mine, theirs), 'mine': None if m is _MISSING else K.copy.deepcopy(m), 'theirs': None if t is _MISSING else K.copy.deepcopy(t), 'mineMissing': m is _MISSING, 'theirsMissing': t is _MISSING})
        put(m)
    return (merged, conflicts)

def _card_sync_info(card, template=None, template_def=None):
    derived = card.get('derivedFrom') or {}
    pid = str(derived.get('templateId') or str(card.get('id') or '').split('__', 1)[0])
    base_version = str(derived.get('version') or '')
    if not isinstance(template, dict):
        return {'state': 'missing', 'templateId': pid, 'version': base_version}
    tdef = template_def if isinstance(template_def, dict) else K._template_definition(template, pid, persist_queries=False)
    template_hash = _json_hash(tdef)
    base_hash = str(derived.get('baseHash') or '')
    overlay = card.get('overlay') if isinstance(card.get('overlay'), dict) else {}
    sync = card.get('sync') if isinstance(card.get('sync'), dict) else {}
    version = str(template.get('version') or '')
    if base_hash == template_hash:
        if not overlay:
            if sync.get('state') == 'followed':
                return {'state': 'followed', 'version': str(sync.get('version') or version), 'fromVersion': str(sync.get('fromVersion') or base_version)}
            return {'state': 'following', 'version': version, 'fromVersion': base_version}
        if sync.get('state') == 'merged':
            return {'state': 'merged', 'version': str(sync.get('version') or version), 'fromVersion': str(sync.get('fromVersion') or base_version)}
        return {'state': 'overridden', 'version': version, 'fromVersion': base_version}
    return {'state': 'merge', 'fromVersion': base_version, 'toVersion': version, 'auto': not bool(overlay), 'hasOverlay': bool(overlay)}

def propagate_template_cards(template_id):
    """模板保存/更新后逐卡传播：空覆盖层自动跟随，有本地改动标记待合并。"""
    pid = K.safe_plugin_id(template_id)
    template = load_plugin_template(pid) if pid else None
    if not template:
        return (0, 0)
    template_def = K._template_definition(template, pid, persist_queries=True)
    template_hash = _json_hash(template_def)
    version = str(template.get('version') or '')
    followed = marked = 0
    for card in list_cards():
        derived = card.get('derivedFrom') or {}
        if str(derived.get('templateId') or '') != pid:
            continue
        if str(derived.get('baseHash') or '') == template_hash:
            continue
        old_version = str(derived.get('version') or '')
        if not (card.get('overlay') or {}):
            card['baseDefinition'] = K.copy.deepcopy(template_def)
            card['derivedFrom'] = {'templateId': pid, 'version': version, 'baseHash': template_hash, 'derivedAt': _now()}
            card['sync'] = {'state': 'followed', 'version': version, 'fromVersion': old_version, 'at': _now()}
            save_card(card, backup=True)
            followed += 1
        else:
            card['sync'] = {'state': 'merge', 'fromVersion': old_version, 'toVersion': version, 'at': _now()}
            save_card(card, backup=True)
            marked += 1
    return (followed, marked)

def card_targets_detail(card):
    """卡片编辑器用的目标列表：优先当前运行结果，其次目标缓存。"""
    cid = str(card.get('id') or '')
    definition = materialize_card(card)
    pid = str((card.get('derivedFrom') or {}).get('templateId') or cid.split('__', 1)[0])
    param = K._dynamic_target_param(definition) or 'targets'
    selected = K._normalize_selected_targets((card.get('cardSettings') or {}).get('selectedTargets'))
    rows, fetched_at, available = ([], None, False)
    with K._plugin_lock:
        rec = K._plugin_state.get(cid)
    entry = rec.get('entry') if isinstance(rec, dict) else None
    if isinstance(entry, dict) and isinstance(entry.get('targets'), dict):
        t = entry['targets']
        rows = K.copy.deepcopy(t.get('rows') or [])
        fetched_at = t.get('fetchedAt')
        available = bool(t.get('available')) and bool(rows) and (not fetched_at)
    if not rows:
        cache = K.load_target_cache(pid)
        if cache:
            rows = K.copy.deepcopy(cache.get('rows') or [])
            fetched_at = cache.get('fetchedAt')
    if selected:
        known = {str(r.get('key')) for r in rows if isinstance(r, dict)}
        for key in selected:
            if key not in known:
                rows.append({'key': key, 'label': '（目标已缺失）', 'missing': True})
    return {'param': param, 'selected': selected, 'rows': rows, 'available': available, 'fetchedAt': fetched_at, 'missingCount': sum((1 for r in rows if isinstance(r, dict) and r.get('missing')))}

def get_card_detail(card_id):
    card = load_card(card_id)
    if not card:
        return None
    pid = str((card.get('derivedFrom') or {}).get('templateId') or str(card.get('id') or '').split('__', 1)[0])
    template = load_plugin_template(pid)
    definition = materialize_card(card)
    return {'id': card.get('id'), 'templateId': pid, 'templateName': str((template or {}).get('name') or pid), 'templateVersion': str((template or {}).get('version') or ''), 'templateMissing': not isinstance(template, dict), 'templateEnabled': isinstance(template, dict) and template.get('enabled', True) is not False, 'definition': definition, 'settings': K.copy.deepcopy(card.get('cardSettings') or {}), 'overlay': K.copy.deepcopy(card.get('overlay') or {}), 'derivedFrom': K.copy.deepcopy(card.get('derivedFrom') or {}), 'sync': _card_sync_info(card, template), 'targets': card_targets_detail(card), 'createdAt': card.get('createdAt'), 'updatedAt': card.get('updatedAt')}

def save_card_definition(card_id, definition, settings):
    """保存卡片：模板定义差异写入覆盖层，卡片设置单独保存。"""
    card = load_card(card_id)
    if not card:
        return (False, '卡片不存在', None)
    if not isinstance(definition, dict):
        return (False, '定义必须是对象', None)
    definition = K.copy.deepcopy(definition)
    for key in list(definition.keys()):
        if str(key).startswith('_'):
            definition.pop(key, None)
    definition.pop('type', None)
    ok_q, msg_q = K._validate_card_queries(definition)
    if not ok_q:
        return (False, msg_q, None)
    settings = settings if isinstance(settings, dict) else {}
    card['overlay'] = _diff_definition_overlay(card.get('baseDefinition') or {}, definition)
    cs = card.setdefault('cardSettings', {})
    if 'label' in settings:
        label = str(settings.get('label') or '').strip()
        if not label:
            return (False, '卡片标题不能为空', None)
        cs['label'] = label
    if 'enabled' in settings:
        cs['enabled'] = settings.get('enabled') is not False
    if 'interval' in settings:
        try:
            cs['interval'] = max(0, int(settings.get('interval') or 0))
        except (TypeError, ValueError):
            cs['interval'] = 0
    if 'selectedTargets' in settings:
        cs['selectedTargets'] = K._normalize_selected_targets(settings.get('selectedTargets'))
    if not card['overlay']:
        pid = str((card.get('derivedFrom') or {}).get('templateId') or str(card.get('id') or '').split('__', 1)[0])
        template = load_plugin_template(pid)
        if template:
            template_def = K._template_definition(template, pid, persist_queries=False)
            template_hash = _json_hash(template_def)
            old = card.get('derivedFrom') or {}
            if str(old.get('baseHash') or '') != template_hash:
                card['baseDefinition'] = template_def
                card['derivedFrom'] = {'templateId': pid, 'version': str(template.get('version') or ''), 'baseHash': template_hash, 'derivedAt': _now()}
                card['sync'] = {'state': 'followed', 'version': str(template.get('version') or ''), 'fromVersion': str(old.get('version') or ''), 'at': _now()}
    if not save_card(card, backup=True):
        return (False, '卡片写入失败', None)
    return (True, '卡片已保存', get_card_detail(card['id']))

def preview_card_merge(card_id):
    card = load_card(card_id)
    if not card:
        return (False, '卡片不存在', None)
    pid = str((card.get('derivedFrom') or {}).get('templateId') or str(card.get('id') or '').split('__', 1)[0])
    template = load_plugin_template(pid)
    if not template:
        return (False, '模板缺失，无法合并（卡片仍可继续使用）', None)
    theirs = K._template_definition(template, pid, persist_queries=False)
    merged, conflicts = _three_way_merge(card.get('baseDefinition') or {}, materialize_card(card), theirs)
    return (True, '预览完成', {'cardId': card_id, 'templateId': pid, 'templateName': str(template.get('name') or pid), 'fromVersion': str((card.get('derivedFrom') or {}).get('version') or ''), 'toVersion': str(template.get('version') or ''), 'conflicts': conflicts, 'merged': merged})

def merge_card_with_template(card_id, resolutions=None):
    card = load_card(card_id)
    if not card:
        return (False, '卡片不存在', None)
    pid = str((card.get('derivedFrom') or {}).get('templateId') or str(card.get('id') or '').split('__', 1)[0])
    template = load_plugin_template(pid)
    if not template:
        return (False, '模板缺失，无法合并', None)
    theirs = K._template_definition(template, pid, persist_queries=True)
    _, conflicts = _three_way_merge(card.get('baseDefinition') or {}, materialize_card(card), theirs)
    base_leaves = {}
    mine_leaves = {}
    theirs_leaves = {}
    _flatten_leaves(card.get('baseDefinition') or {}, '', base_leaves)
    _flatten_leaves(materialize_card(card), '', mine_leaves)
    _flatten_leaves(theirs, '', theirs_leaves)

    def same(a, b):
        if a is _MISSING and b is _MISSING:
            return True
        if a is _MISSING or b is _MISSING:
            return False
        return _json_eq(a, b)
    merged = K.copy.deepcopy(theirs)
    resolutions = resolutions if isinstance(resolutions, dict) else {}
    for path in sorted(set(base_leaves) | set(mine_leaves) | set(theirs_leaves)):
        b = base_leaves.get(path, _MISSING)
        m = mine_leaves.get(path, _MISSING)
        t = theirs_leaves.get(path, _MISSING)
        if same(m, b):
            continue
        if same(t, b):
            value = m
        elif same(m, t):
            continue
        else:
            choice = resolutions.get(path)
            value = t if choice == 'theirs' else m
        if value is _MISSING:
            _path_del(merged, path)
        else:
            _path_set(merged, path, K.copy.deepcopy(value))
    card['baseDefinition'] = theirs
    card['overlay'] = _diff_definition_overlay(theirs, merged)
    old = card.get('derivedFrom') or {}
    version = str(template.get('version') or '')
    card['derivedFrom'] = {'templateId': pid, 'version': version, 'baseHash': _json_hash(theirs), 'derivedAt': _now()}
    card['sync'] = {'state': 'followed' if not card['overlay'] else 'merged', 'version': version, 'fromVersion': str(old.get('version') or ''), 'at': _now()}
    if not save_card(card, backup=True, critical=True):
        return (False, '卡片写入失败', None)
    return (True, '已按合并结果保存', {'cardId': card_id, 'conflicts': len(conflicts), 'overlayCount': len(card['overlay']), 'version': version, 'detail': get_card_detail(card_id)})
# <<<END:S013>>>

# <<<SEGMENT:S015|3360-3961>>>
CARD_ORDER_KEY = 'instanceOrder'
TEMPLATE_ORDER_KEY = 'pluginGroupOrder'
CARD_ORDER_AUTHORITY = CARD_ORDER_KEY
CARD_ACTION_PATHS = {'/api/instance/save': 'save-settings', '/api/instance/create': 'create', '/api/instance/toggle': 'toggle', '/api/instance/delete': 'delete', '/api/instance/restore': 'restore', '/api/instance/reset-params': 'reset-overlay', '/api/instance/reset-layout': 'reset-layout', '/api/instance/order': 'order', '/api/card/save': 'save-definition', '/api/card/copy': 'copy', '/api/card/save-as-template': 'save-as-template', '/api/card/merge/preview': 'merge-preview', '/api/card/merge': 'merge'}

def card_order(settings=None):
    """卡片顺序单一读取入口：只认 instanceOrder。"""
    s = settings if isinstance(settings, dict) else K.load_settings()
    raw = s.get(CARD_ORDER_KEY) if isinstance(s, dict) else None
    return [str(x) for x in raw if x] if isinstance(raw, list) else []

def template_order(settings=None):
    """模板分组顺序读取入口，仅模板 / 仓库页使用。"""
    s = settings if isinstance(settings, dict) else K.load_settings()
    raw = s.get(TEMPLATE_ORDER_KEY) if isinstance(s, dict) else None
    return [str(x) for x in raw if x] if isinstance(raw, list) else []

def _set_card_order(settings, ids):
    """卡片顺序单一写入入口。"""
    settings[CARD_ORDER_KEY] = [str(x) for x in ids]
    return settings

def _set_template_order(settings, ids):
    """模板分组顺序单一写入入口。"""
    settings[TEMPLATE_ORDER_KEY] = [str(x) for x in ids]
    return settings

def _merge_legacy_order(settings):
    """B6 顺序迁移 / 合并规则（幂等，保证顺序不丢失）。

    权威来源为 instanceOrder：其原有先后逐项保留为前缀，绝不重排、绝不删除。
    pluginGroupOrder 中若残留「已知卡片 id」（历史双轨写入），按其在模板顺序
    中的原有先后补充追加到卡片顺序尾部；随后把这些卡片 id 从模板顺序剔除，
    使模板顺序只含模板。返回 (settings, audit)，audit 供验收比对顺序不丢失。
    """
    s = settings if isinstance(settings, dict) else {}
    try:
        known = {str(c['id']) for c in list_cards() if c.get('id')}
    except Exception as exc:
        K._log_exc('_merge_legacy_order', exc)
        known = set()
    before_cards = card_order(s)
    before_tpl = template_order(s)
    merged = list(before_cards)
    seen = set(merged)
    added = []
    removed = []
    for item in before_tpl:
        x = str(item)
        if x in known:
            removed.append(x)
            if x not in seen:
                merged.append(x)
                seen.add(x)
                added.append(x)
    after_tpl = [str(x) for x in before_tpl if str(x) not in known]
    _set_card_order(s, merged)
    _set_template_order(s, after_tpl)
    audit = {'authority': CARD_ORDER_AUTHORITY, 'card_order_before': list(before_cards), 'card_order_after': list(merged), 'card_order_prefix_kept': merged[:len(before_cards)] == before_cards, 'template_order_before': list(before_tpl), 'template_order_after': list(after_tpl), 'merged_card_ids': list(added), 'removed_card_ids_from_template_order': list(removed), 'changed': merged != before_cards or after_tpl != before_tpl}
    return (s, audit)

def card_action(action, data):
    """B6 卡片动作统一入口：instance/* 与 card/* 兼容路径共用同一实现。

    字段别名在入口归一化（instanceId <-> cardId、patch <-> settings），
    响应字典与原各分支逐字段一致，51 类路由与前端响应结构零变化。
    """
    if not isinstance(data, dict):
        return {'ok': False, 'msg': '无效请求数据'}
    card_id = data.get('cardId') or data.get('instanceId')
    patch = data.get('patch') or data
    resp = {'ok': False, 'msg': '未知卡片动作'}
    invalidate = False
    if action == 'save-settings':
        ok, msg, pid = save_instance(card_id, patch)
        invalidate, resp = (ok, {'ok': ok, 'msg': msg, 'pluginId': pid})
    elif action == 'create':
        ok, msg, iid = create_instance(data.get('pluginId') or data.get('id'), patch)
        invalidate, resp = (ok, {'ok': ok, 'msg': msg, 'instanceId': iid})
    elif action == 'toggle':
        ok, msg = set_instance_enabled(card_id, data.get('enabled') is not False)
        invalidate, resp = (ok, {'ok': ok, 'msg': msg})
    elif action == 'delete':
        ok, msg = delete_instance(card_id)
        invalidate, resp = (ok, {'ok': ok, 'msg': msg})
    elif action == 'restore':
        ok, msg = restore_instance(card_id)
        invalidate, resp = (ok, {'ok': ok, 'msg': msg})
    elif action == 'reset-overlay':
        ok, msg = reset_instance_params(card_id)
        invalidate, resp = (ok, {'ok': ok, 'msg': msg})
    elif action == 'reset-layout':
        ok, msg = reset_instance_layout(card_id)
        invalidate, resp = (ok, {'ok': ok, 'msg': msg})
    elif action == 'order':
        ok, msg = save_instance_order(data.get('order', []))
        invalidate, resp = (ok, {'ok': ok, 'msg': msg})
    elif action == 'save-definition':
        ok, msg, detail = save_card_definition(card_id, data.get('definition'), data.get('settings') or {})
        invalidate, resp = (ok, {'ok': ok, 'msg': msg, 'card': detail})
    elif action == 'copy':
        ok, msg, new_id = copy_card(card_id)
        invalidate, resp = (ok, {'ok': ok, 'msg': msg, 'cardId': new_id})
    elif action == 'save-as-template':
        ok, msg, pid = save_card_as_template(card_id)
        invalidate, resp = (ok, {'ok': ok, 'msg': msg, 'templateId': pid})
    elif action == 'merge-preview':
        ok, msg, payload = preview_card_merge(card_id)
        resp = {'ok': ok, 'msg': msg}
        if payload:
            resp.update(payload)
    elif action == 'merge':
        resolutions = data.get('resolutions') if isinstance(data.get('resolutions'), dict) else {}
        ok, msg, payload = merge_card_with_template(card_id, resolutions)
        invalidate = ok
        resp = {'ok': ok, 'msg': msg}
        if payload:
            resp.update(payload)
    if invalidate:
        K.invalidate_status()
    return resp

def save_instance_order(order):
    """卡片顺序：保留仍存在的卡片，未知键忽略。"""
    if not isinstance(order, list):
        return (False, '顺序必须是数组')
    valid = {c['id'] for c in list_cards()}
    ids = []
    for item in order:
        iid = str(item)
        if iid in valid and iid not in ids:
            ids.append(iid)
    for cid in valid:
        if cid not in ids:
            ids.append(cid)
    try:
        with K._store_lock:
            s = K.load_settings()
            _set_card_order(s, ids)
            K._write_settings(s, backup=True)
        return (True, '顺序已保存')
    except Exception as exc:
        K._log_exc('save_instance_order', exc)
        return (False, '保存失败: %s' % K._exc_code(exc))

def list_plugin_configs(lang=None):
    """配置列表接口：模板 + 由卡片投影出的扁平实例（界面暂保持旧结构）。"""
    lang = K.resolve_language(lang)
    out = []
    cards = list_cards()
    by_plugin = {}
    for card in cards:
        pid = str((card.get('derivedFrom') or {}).get('templateId') or str(card['id']).split('__', 1)[0])
        by_plugin.setdefault(pid, []).append(card)
    records, errors = K._plugin_source_records()
    template_ids = set()
    for rec in records:
        cfg = K.apply_plugin_language(K.copy.deepcopy(rec.get('data') or {}), rec, lang)
        pid = rec['id']
        template_ids.add(pid)
        cfg['id'] = pid
        template_def = K._template_definition(rec.get('data') or {}, pid, persist_queries=False)
        instances = [K._card_instance_view(c, cfg, template_def) for c in by_plugin.get(pid, [])]
        orig_name = str((rec.get('data') or {}).get('name') or pid)
        loc_name = str(cfg.get('name') or pid)
        for inst in instances:
            if str(inst.get('label') or '') in ('', orig_name, pid):
                inst['label'] = loc_name
            if str(inst.get('labelDefault') or '') in ('', orig_name, pid):
                inst['labelDefault'] = loc_name
        cfg['_instances'] = instances
        cfg['_hasDefault'] = isinstance(cfg.get('_default'), dict)
        cfg['_hasPrevious'] = isinstance(cfg.get('_previous'), dict)
        cfg.pop('_default', None)
        cfg.pop('_previous', None)
        cfg.pop('_base', None)
        out.append(cfg)
    for pid, list_ in sorted(by_plugin.items()):
        if pid in template_ids:
            continue
        out.append({'id': pid, 'name': '%s（模板缺失）' % pid, '_missingTemplate': True, '_instances': [K._card_instance_view(c, None) for c in list_]})
    if errors and out:
        out[0].setdefault('_loadErrors', errors)
    return out

def load_plugins(lang=None):
    """兼容旧调用名：现在返回按实例展开的运行时配置。"""
    return K.load_instance_configs(lang)

def safe_plugin_name(name):
    name = str(name or '').strip()
    if not K.re.fullmatch('[A-Za-z0-9_-]{1,60}', name):
        return None
    return name + '.json'

def backup_plugin(path):
    try:
        K.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        ts = K.time.strftime('%Y%m%d-%H%M%S')
        dst = K.BACKUP_DIR / (path.stem + '.' + ts + path.suffix)
        K.shutil.copy2(path, dst)
        K._prune_backups(K.BACKUP_DIR, '*')
        return dst.name
    except Exception as exc:
        K._log_exc('backup_plugin', exc)
        return None

def load_plugin_template(plugin_id):
    pid = K.safe_plugin_id(plugin_id)
    if not pid:
        return None
    for rec in K._plugin_source_records()[0]:
        if rec['id'] == pid:
            return K.copy.deepcopy(rec.get('data'))
    return None

def _normalize_instance_params(template, params):
    """按 inputs 声明规整实例参数；multiselect 统一为字符串数组或 None（None=全选）。"""
    out = K.copy.deepcopy(params) if isinstance(params, dict) else {}
    defs = template.get('inputs') if isinstance(template.get('inputs'), list) else []
    for item in defs:
        if not isinstance(item, dict):
            continue
        key = str(item.get('key') or '').strip()
        if not key or str(item.get('type') or '').lower() != 'multiselect':
            continue
        if key not in out:
            continue
        raw = out.get(key)
        if raw is None:
            out[key] = None
            continue
        vals = raw if isinstance(raw, list) else [raw]
        seen, clean = (set(), [])
        for v in vals:
            s = str(v)
            if s and s not in seen:
                seen.add(s)
                clean.append(s)
        out[key] = clean
    return out

def _find_instance(instance_id):
    card = load_card(instance_id)
    if not card:
        return (None, None, None)
    pid = str((card.get('derivedFrom') or {}).get('templateId') or card['id'].split('__', 1)[0])
    return (pid, None, card)

def ensure_default_card(pid, cfg=None):
    """新模板落地后确保存在一张默认卡片并登记模板/卡片顺序；返回卡片 id，失败返回 None。

    本地新建（save_plugin_config）与仓库新装（apply_plugin_update）共用。
    默认卡片 id 已存在时不重建，只补登记顺序。调用方需持有或不持有 _store_lock 均可（RLock 可重入）。
    """
    pid = K.safe_plugin_id(pid)
    if not pid:
        return None
    template = load_plugin_template(pid)
    if not isinstance(template, dict):
        return None
    src = cfg if isinstance(cfg, dict) else template
    card_id = K.make_instance_id(pid)
    if not card_id:
        return None
    if not K.load_card(card_id):
        inst = {'id': card_id, 'targetKey': 'default', 'label': str(template.get('name') or pid), 'enabled': src.get('enabled') is not False, 'interval': max(0, int(src.get('interval') or 0)), 'params': K.effective_vars(template)}
        card = K.card_from_template(template, inst, pid, card_id=card_id)
        if not card or not save_card(card, backup=False):
            return None
    with K._store_lock:
        s = K.load_settings()
        groups = template_order(s)
        _set_template_order(s, groups if pid in groups else groups + [pid])
        order = card_order(s)
        _set_card_order(s, order if card_id in order else order + [card_id])
        K._write_settings(s, backup=True)
    return card_id

def save_plugin_config(name, cfg):
    """保存插件模板；实例参数与布局完全不动。新建时自动创建默认实例。"""
    pid = K.safe_plugin_id(name or (cfg or {}).get('id'))
    if not pid:
        return (False, '插件 ID 只能用字母、数字、下划线、连字符（1-60 字符）', None)
    if not isinstance(cfg, dict):
        return (False, '配置必须是 JSON 对象', None)
    if not str(cfg.get('name', '')).strip():
        return (False, 'name 不能为空', None)
    steps = cfg.get('steps')
    if steps is not None and (not isinstance(steps, list) or any((not isinstance(s, dict) for s in steps))):
        return (False, 'steps 必须是对象数组', None)
    try:
        with K._store_lock:
            path = K.PLUGIN_DIR / (pid + '.json')
            existed = path.exists()
            default = None
            base_snap = None
            prev_snap = None
            if existed:
                try:
                    with open(path, encoding='utf-8') as f:
                        old = K.json.load(f)
                    if isinstance(old, dict):
                        if isinstance(old.get('_default'), dict):
                            default = old['_default']
                        if isinstance(old.get('_base'), dict):
                            base_snap = old['_base']
                        if isinstance(old.get('_previous'), dict):
                            prev_snap = old['_previous']
                except Exception as exc:
                    K._log_exc('save_plugin_config', exc)
                    pass
            cfg = dict(cfg)
            for k in ('_file', '_error', '_hasDefault', '_hasPrevious', '_instances', '_pluginId', '_instanceId', '_targetKey', '_label'):
                cfg.pop(k, None)
            cfg['id'] = pid
            if not isinstance(cfg.get('scope'), dict):
                cfg['scope'] = {'mode': 'single'}
            if isinstance(default, dict):
                cfg['_default'] = default
            else:
                snap = K.copy.deepcopy({k: v for k, v in cfg.items() if k not in ('_default', '_base', '_previous')})
                cfg['_default'] = snap
            if isinstance(base_snap, dict):
                cfg['_base'] = base_snap
            if isinstance(prev_snap, dict):
                cfg['_previous'] = prev_snap
            if existed:
                backup_plugin(path)
            K._atomic_write_json(path, cfg)
            if existed:
                propagate_template_cards(pid)
            if not existed:
                ensure_default_card(pid, cfg)
            msg = '已保存模板' + ('（新建，已创建默认卡片）' if not existed else '')
            return (True, msg, pid)
    except Exception as exc:
        K._log_exc('save_plugin_config', exc)
        return (False, '写入失败: %s' % K._exc_code(exc), None)

def save_instance(instance_id, patch):
    """更新卡片设置（标题/启用/间隔/参数覆盖层）。"""
    if not isinstance(patch, dict):
        return (False, '请求必须是对象', None)
    pid, _, card = _find_instance(instance_id)
    if not card:
        return (False, '卡片不存在', None)
    settings = card.setdefault('cardSettings', {})
    if 'label' in patch:
        label = str(patch.get('label') or '').strip()
        if not label:
            return (False, '实例名称不能为空', None)
        settings['label'] = label
    if 'enabled' in patch:
        settings['enabled'] = bool(patch.get('enabled'))
    if 'interval' in patch:
        try:
            settings['interval'] = max(0, int(patch.get('interval') or 0))
        except (TypeError, ValueError):
            settings['interval'] = 0
    if 'params' in patch:
        if not isinstance(patch.get('params'), dict):
            return (False, 'params 必须是对象', None)
        template = load_plugin_template(pid) or materialize_card(card)
        params = _normalize_instance_params(template, patch['params'])
        K._apply_params_to_card(card, params)
    if not save_card(card, backup=True):
        return (False, '卡片写入失败', pid)
    return (True, '实例已保存', pid)

def create_instance(plugin_id, patch):
    """从模板派生一张独立卡片。"""
    pid = K.safe_plugin_id(plugin_id)
    template = load_plugin_template(pid) if pid else None
    if not template:
        return (False, '插件不存在', None)
    if not isinstance(patch, dict):
        patch = {}
    card_id = K.make_card_id(pid)
    if not card_id:
        return (False, '无法生成卡片 ID', None)
    target_key = 'custom-' + K.uuid.uuid4().hex[:8]
    base = K.effective_vars(template)
    if isinstance(patch.get('params'), dict):
        base.update(K.copy.deepcopy(patch['params']))
    inst = {'id': card_id, 'targetKey': target_key, 'label': str(patch.get('label') or '').strip() or str(template.get('name') or pid) + ' 实例', 'enabled': patch.get('enabled') is not False, 'interval': max(0, int(patch.get('interval') or 0)), 'params': _normalize_instance_params(template, base), 'createdAt': _now(), 'updatedAt': _now()}
    card = K.card_from_template(template, inst, pid, card_id=card_id)
    if not card or not save_card(card, backup=False):
        return (False, '卡片写入失败', None)
    with K._store_lock:
        s = K.load_settings()
        order = card_order(s)
        _set_card_order(s, order if card_id in order else order + [card_id])
        groups = template_order(s)
        _set_template_order(s, groups if pid in groups else groups + [pid])
        K._write_settings(s, backup=True)
    return (True, '实例已创建', card_id)

def set_instance_enabled(instance_id, enabled):
    return save_instance(instance_id, {'enabled': bool(enabled)})[0:2]

def delete_instance(instance_id):
    card = load_card(instance_id)
    if not card:
        return (False, '卡片不存在')
    return delete_card(card['id'])

def restore_instance(instance_id):
    if load_card(instance_id):
        return (True, '卡片已存在')
    return (False, '卡片已删除，请从备份恢复')

def reset_instance_params(instance_id):
    """恢复默认：清除卡片覆盖层回到模板当前版本，卡片设置保留。"""
    pid, _, card = _find_instance(instance_id)
    if not card:
        return (False, '卡片不存在')
    template = load_plugin_template(pid)
    if template:
        old_version = str((card.get('derivedFrom') or {}).get('version') or '')
        template_def = K._template_definition(template, pid, persist_queries=False)
        card['baseDefinition'] = template_def
        card['derivedFrom'] = {'templateId': pid, 'version': str(template.get('version') or ''), 'baseHash': _json_hash(template_def), 'derivedAt': _now()}
        card['sync'] = {'state': 'followed', 'version': str(template.get('version') or ''), 'fromVersion': old_version, 'at': _now()}
    card['overlay'] = {}
    save_card(card, backup=True, critical=True)
    return (True, '已恢复默认（卡片设置保留）')

def reset_instance_layout(instance_id):
    iid = str(instance_id or '')
    if not load_card(iid):
        return (False, '实例不存在')
    try:
        for scheme in K.list_schemes():
            layout = scheme.get('cardLayout')
            if isinstance(layout, dict) and iid in layout:
                layout.pop(iid, None)
                scheme['version'] = int(scheme.get('version') or 0) + 1
                K.save_scheme(scheme, backup=True)
        return (True, '已重置该实例布局')
    except Exception as exc:
        K._log_exc('reset_instance_layout', exc)
        return (False, '重置布局失败: %s' % K._exc_code(exc))

def delete_plugin_config(name):
    """删除模板；实例注册表保留，恢复模板后实例与布局自动回来。"""
    pid = K.safe_plugin_id(name)
    if not pid:
        return (False, '非法名称', None)
    path = K.PLUGIN_DIR / (pid + '.json')
    if not path.exists():
        return (False, '插件不存在', None)
    try:
        K.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        ts = K.time.strftime('%Y%m%d-%H%M%S')
        dst = K.BACKUP_DIR / (pid + '.deleted.' + ts + '.json')
        K.shutil.move(str(path), str(dst))
        s = K.load_settings()
        _set_template_order(s, [x for x in template_order(s) if x != pid])
        K._write_settings(s, backup=True)
        return (True, '模板已移入备份目录（实例与布局保留）', pid)
    except Exception as exc:
        K._log_exc('delete_plugin_config', exc)
        return (False, '删除失败: %s' % K._exc_code(exc), None)

def restore_plugin_default(name):
    """把模板恢复到创建时的 _default 快照；实例参数与布局不动。"""
    pid = K.safe_plugin_id(name)
    if not pid:
        return (False, '非法名称', None)
    path = K.PLUGIN_DIR / (pid + '.json')
    if not path.exists():
        return (False, '插件不存在', None)
    try:
        with open(path, encoding='utf-8') as f:
            cfg = K.json.load(f)
        default = cfg.get('_default') if isinstance(cfg, dict) else None
        if not isinstance(default, dict):
            return (False, '该插件没有默认快照', None)
        backup = backup_plugin(path)
        out = K.json.loads(K.json.dumps(default, ensure_ascii=False))
        for k in ('version', 'source', 'baseHash', '_base', '_previous', 'id', 'inputs', 'scope'):
            if k in cfg:
                out[k] = cfg[k]
        if not out.get('version'):
            base = cfg.get('_base') if isinstance(cfg.get('_base'), dict) else {}
            if base.get('version'):
                out['version'] = base['version']
        out['id'] = pid
        if not isinstance(out.get('scope'), dict):
            out['scope'] = {'mode': 'single'}
        out['_default'] = default
        K._atomic_write_json(path, out)
        propagate_template_cards(pid)
        msg = '已恢复模板默认配置' + ('，原文件备份为 %s' % backup if backup else '')
        return (True, msg, pid)
    except Exception as exc:
        K._log_exc('restore_plugin_default', exc)
        return (False, '恢复失败: %s' % K._exc_code(exc), None)

def restore_plugin_previous(name):
    pid = K.safe_plugin_id(name)
    if not pid:
        return (False, '非法名称', None)
    path = K.PLUGIN_DIR / (pid + '.json')
    if not path.exists():
        return (False, '插件不存在', None)
    try:
        with open(path, encoding='utf-8') as f:
            cfg = K.json.load(f)
        prev = cfg.get('_previous') if isinstance(cfg, dict) else None
        if not isinstance(prev, dict):
            return (False, '没有可回滚的上次更新', None)
        out = K.json.loads(K.json.dumps(prev, ensure_ascii=False))
        out.pop('_previous', None)
        out['id'] = pid
        if not isinstance(out.get('scope'), dict):
            out['scope'] = cfg.get('scope') if isinstance(cfg.get('scope'), dict) else {'mode': 'single'}
        backup = backup_plugin(path)
        K._atomic_write_json(path, out)
        propagate_template_cards(pid)
        return (True, '已回滚模板到上次更新前' + ('，原文件备份为 %s' % backup if backup else ''), pid)
    except Exception as exc:
        K._log_exc('restore_plugin_previous', exc)
        return (False, '回滚失败: %s' % K._exc_code(exc), None)
# <<<END:S015>>>

