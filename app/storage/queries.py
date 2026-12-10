# -*- coding: utf-8 -*-
"""L4 统一查询表与查询缓存。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401
from app.constants import re, threading  # noqa: F401

# <<<SEGMENT:S011|1463-1845>>>
_queries_state = {'mtime': None, 'data': None}
_queries_lock = threading.RLock()

def _empty_queries():
    return {'schemaVersion': K.QUERY_SCHEMA_VERSION, 'queries': {}}

def load_queries(force=False):
    with _queries_lock:
        try:
            mtime = K.QUERIES_FILE.stat().st_mtime if K.QUERIES_FILE.exists() else None
        except Exception as exc:
            K._log_exc('load_queries', exc)
            mtime = None
        if not force and _queries_state['data'] is not None and (_queries_state['mtime'] == mtime):
            return K.copy.deepcopy(_queries_state['data'])
        data = K._read_json_file(K.QUERIES_FILE) if K.QUERIES_FILE.exists() else None
        if not isinstance(data, dict) or not isinstance(data.get('queries'), dict):
            data = _empty_queries()
        data.setdefault('schemaVersion', K.QUERY_SCHEMA_VERSION)
        _queries_state['data'] = data
        _queries_state['mtime'] = mtime
        return K.copy.deepcopy(data)

def save_queries(data):
    with _queries_lock:
        if not isinstance(data, dict) or not isinstance(data.get('queries'), dict):
            data = _empty_queries()
        data['schemaVersion'] = K.QUERY_SCHEMA_VERSION
        K._atomic_write_json(K.QUERIES_FILE, data)
        _queries_state['data'] = K.copy.deepcopy(data)
        try:
            _queries_state['mtime'] = K.QUERIES_FILE.stat().st_mtime
        except Exception as exc:
            K._log_exc('save_queries', exc)
            _queries_state['mtime'] = None

def _card_query_usage():
    """查询 id -> 引用它的卡片 id 列表，用于删除保护与界面计数。"""
    usage = {}
    for card in K.list_cards():
        definition = K.materialize_card(card)
        for step in definition.get('steps') or []:
            if not isinstance(step, dict):
                continue
            qid = str(step.get('queryId') or '').strip()
            if qid:
                usage.setdefault(qid, []).append(str(card.get('id') or ''))
    return usage

def _template_query_usage():
    usage = {}
    records, _ = K._plugin_source_records()
    for rec in records:
        data = rec.get('data') if isinstance(rec.get('data'), dict) else {}
        try:
            definition = K._template_definition(data, str(rec.get('id') or ''), persist_queries=False)
        except Exception as exc:
            K._log_exc('_template_query_usage', exc)
            definition = data
        for step in definition.get('steps') or []:
            if not isinstance(step, dict):
                continue
            qid = str(step.get('queryId') or '').strip()
            if qid:
                usage.setdefault(qid, []).append(str(rec.get('id') or ''))
    return usage

def list_queries_public():
    store = load_queries()
    usage = _card_query_usage()
    tpl_usage = _template_query_usage()
    out = []
    for qid, q in (store.get('queries') or {}).items():
        if not isinstance(q, dict):
            continue
        out.append({'id': qid, 'name': str(q.get('name') or qid), 'type': str(q.get('type') or ''), 'command': q.get('command'), 'url': q.get('url'), 'params': K.copy.deepcopy(q.get('params') or []), 'cacheSeconds': max(0, int(q.get('cacheSeconds') or 0)), 'shared': q.get('shared') is not False, 'usage': len(usage.get(qid, [])), 'templateUsage': len(tpl_usage.get(qid, [])), 'createdAt': q.get('createdAt'), 'updatedAt': q.get('updatedAt')})
    out.sort(key=lambda x: (0 if x['shared'] else 1, x['id']))
    return out

def copy_private_query(card_id, source_qid):
    """为某张卡复制一份私有查询；返回 (ok, msg, newQueryId)。"""
    card = K.load_card(card_id)
    if not card:
        return (False, '卡片不存在', None)
    src_id = str(source_qid or '').strip()
    store = load_queries()
    queries = store.get('queries') or {}
    source = queries.get(src_id)
    if not isinstance(source, dict):
        return (False, '查询不存在: %s' % src_id, None)
    suffix = str(card_id).split('__')[-1] or 'card'
    new_id = '%s.card.%s' % (src_id, suffix)
    n = 2
    while new_id in queries:
        new_id = '%s.card.%s-%d' % (src_id, suffix, n)
        n += 1
    label = str((card.get('cardSettings') or {}).get('label') or card_id)
    q = K.copy.deepcopy(source)
    q['id'] = new_id
    q['name'] = '%s（%s 私有）' % (str(source.get('name') or src_id), label)
    q['shared'] = False
    q['createdAt'] = K._now()
    q['updatedAt'] = K._now()
    queries[new_id] = q
    store['queries'] = queries
    save_queries(store)
    return (True, '已复制私有查询 %s' % new_id, new_id)

def delete_query(query_id):
    """删除未被任何卡片引用的查询；被引用时拒绝。"""
    qid = str(query_id or '').strip()
    store = load_queries()
    queries = store.get('queries') or {}
    if qid not in queries:
        return (False, '查询不存在: %s' % qid)
    used_by = _card_query_usage().get(qid) or []
    tpl_used = _template_query_usage().get(qid) or []
    if used_by or tpl_used:
        return (False, '查询仍被 %d 张卡片、%d 个模板引用，请先修改引用再删除' % (len(used_by), len(tpl_used)))
    queries.pop(qid, None)
    store['queries'] = queries
    save_queries(store)
    return (True, '查询已删除')

def list_orphan_private_queries():
    """列出没有任何卡片或模板引用的私有查询（shared=False）。"""
    store = load_queries()
    queries = store.get('queries') or {}
    card_usage = _card_query_usage()
    tpl_usage = _template_query_usage()
    out = []
    for qid, q in queries.items():
        if not isinstance(q, dict):
            continue
        if q.get('shared') is not False:
            continue
        if card_usage.get(qid) or tpl_usage.get(qid):
            continue
        out.append({'id': qid, 'name': str(q.get('name') or qid), 'type': str(q.get('type') or ''), 'cacheSeconds': max(0, int(q.get('cacheSeconds') or 0)), 'createdAt': q.get('createdAt'), 'updatedAt': q.get('updatedAt')})
    out.sort(key=lambda x: x['id'])
    return out

def cleanup_orphan_private_queries(query_ids):
    """清理指定（或全部）未引用私有查询；清理前备份，共享/被引用查询不动。"""
    if not isinstance(query_ids, list) or not query_ids:
        return (False, '请先检测并选择要清理的私有查询', [], None)
    wanted = {str(x or '').strip() for x in query_ids if str(x or '').strip()}
    if not wanted:
        return (False, '未选择任何查询', [], None)
    store = load_queries()
    queries = store.get('queries') or {}
    card_usage = _card_query_usage()
    tpl_usage = _template_query_usage()
    targets, skipped = ({}, [])
    for qid, q in queries.items():
        if qid not in wanted:
            continue
        if not isinstance(q, dict) or q.get('shared') is not False or card_usage.get(qid) or tpl_usage.get(qid):
            skipped.append(qid)
            continue
        targets[qid] = K.copy.deepcopy(q)
    if not targets:
        return (True, '没有可清理的未引用私有查询（所选查询已被引用或不存在）', [], None)
    K.QUERY_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = K.time.strftime('%Y%m%d-%H%M%S')
    name = 'queries.orphan_cleanup.%s.json' % ts
    n = 1
    while (K.QUERY_BACKUP_DIR / name).exists():
        name = 'queries.orphan_cleanup.%s-%d.json' % (ts, n)
        n += 1
    snapshot = {'type': 'queries_snapshot', 'reason': 'orphan_private_cleanup', 'createdAt': K._now(), 'removed': sorted(targets), 'queries': K.copy.deepcopy(queries)}
    try:
        K._atomic_write_json(K.QUERY_BACKUP_DIR / name, snapshot)
    except Exception as exc:
        K._log_exc('cleanup_orphan_private_queries', exc)
        return (False, '备份失败，已取消清理: %s' % K._exc_code(exc), [], None)
    for qid in targets:
        queries.pop(qid, None)
    store['queries'] = queries
    save_queries(store)
    msg = '已清理 %d 个未引用私有查询，备份：%s' % (len(targets), name)
    if skipped:
        msg += '；%d 个查询因仍被引用而保留' % len(skipped)
    return (True, msg, sorted(targets), name)

def save_query(query_id, payload):
    """新增/更新公共查询；卡片编辑器只引用，不直接改查询。"""
    qid = str(query_id or '').strip()
    if not K.re.fullmatch('[A-Za-z0-9_.-]{1,120}', qid):
        return (False, '查询 ID 只能包含字母、数字、下划线、点和短横线', None)
    if not isinstance(payload, dict):
        return (False, '查询内容必须是对象', None)
    store = load_queries()
    queries = store.get('queries') or {}
    old = queries.get(qid) if isinstance(queries.get(qid), dict) else None
    q = K.copy.deepcopy(old) if old else {'id': qid, 'createdAt': K._now()}
    allowed = ('name', 'type', 'command', 'url', 'method', 'parse', 'timeout', 'params', 'cacheSeconds', 'shared', 'defaultParams')
    for key in allowed:
        if key in payload:
            q[key] = K.copy.deepcopy(payload.get(key))
    q['id'] = qid
    q['name'] = str(q.get('name') or qid)
    q['type'] = str(q.get('type') or '')
    if q['type'] not in ('command', 'http'):
        return (False, '查询类型必须是 command 或 http', None)
    if q['type'] == 'command' and (not str(q.get('command') or '').strip()):
        return (False, 'command 查询必须填写命令', None)
    if q['type'] == 'http' and (not str(q.get('url') or '').strip()):
        return (False, 'http 查询必须填写 URL', None)
    params = q.get('params')
    if params is not None and (not isinstance(params, list)):
        return (False, 'params 必须是数组', None)
    try:
        q['cacheSeconds'] = max(0, int(q.get('cacheSeconds') or 0))
    except (TypeError, ValueError):
        q['cacheSeconds'] = 0
    q['shared'] = q.get('shared') is not False
    q['updatedAt'] = K._now()
    queries[qid] = q
    store['queries'] = queries
    save_queries(store)
    return (True, '查询已保存: %s' % qid, q)

def _validate_card_queries(definition):
    store = load_queries().get('queries') or {}
    for step in definition.get('steps') or []:
        if not isinstance(step, dict):
            continue
        qid = str(step.get('queryId') or '').strip()
        if qid and qid not in store:
            return (False, '查询不存在: %s' % qid)
    return (True, '')
_VAR_REF_RE = re.compile('\\bvars\\.([A-Za-z0-9_]+)')

def _step_query_definition(step):
    skip = {'id', 'cache', 'process', 'skip_if_set', 'continue_on_error', 'queryId', 'params'}
    return {k: K.copy.deepcopy(v) for k, v in step.items() if k not in skip}

def _step_param_names(definition):
    raw = K.json.dumps(definition, ensure_ascii=False, sort_keys=True)
    return sorted(set(_VAR_REF_RE.findall(raw)))

def _query_fingerprint(definition, cache_seconds, param_names):
    return K._json_hash({'definition': definition, 'cacheSeconds': int(cache_seconds or 0), 'params': list(param_names or [])})

def _safe_query_part(text):
    return K.re.sub('[^A-Za-z0-9_-]+', '_', str(text or '')).strip('_') or 'step'

def normalize_steps_to_queries(template, plugin_id, persist=True):
    """把模板中的取数步骤拆成公共查询 + 步骤引用；返回新 steps。"""
    pid = K.safe_plugin_id(plugin_id)
    steps = template.get('steps')
    if not isinstance(steps, list) or not pid:
        return K.copy.deepcopy(steps) if isinstance(steps, list) else []
    store = load_queries()
    queries = store['queries']
    index = {}
    for qid, q in queries.items():
        try:
            index[_query_fingerprint(q.get('definition') or {}, q.get('cacheSeconds'), [p.get('name') for p in q.get('params') or [] if isinstance(p, dict)])] = qid
        except Exception as exc:
            K._log_exc('normalize_steps_to_queries', exc)
            pass
    defaults = K.effective_vars(template)
    now = K._now()
    name = str(template.get('name') or pid)
    out = []
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            continue
        old_qid = str(step.get('queryId') or '').strip()
        if old_qid and old_qid in queries:
            out.append(K.copy.deepcopy(step))
            continue
        sid = str(step.get('id') or 's%d' % (i + 1))
        definition = _step_query_definition(step)
        try:
            cache_seconds = max(0, int(step.get('cache') or 0))
        except (TypeError, ValueError):
            cache_seconds = 0
        param_names = _step_param_names(definition)
        fp = _query_fingerprint(definition, cache_seconds, param_names)
        qid = index.get(fp)
        if not qid:
            base = '%s.%s' % (pid, _safe_query_part(sid))
            qid = base
            n = 2
            while qid in queries and _query_fingerprint(queries[qid].get('definition') or {}, queries[qid].get('cacheSeconds'), [p.get('name') for p in queries[qid].get('params') or [] if isinstance(p, dict)]) != fp:
                qid = '%s.%d' % (base, n)
                n += 1
            q = {'id': qid, 'name': '%s · %s' % (name, sid), 'type': str(definition.get('type') or 'http').lower(), 'command': definition.get('cmd'), 'url': definition.get('url'), 'params': [{'name': p, 'type': 'string', 'default': K.copy.deepcopy(defaults.get(p))} for p in param_names], 'cacheSeconds': cache_seconds, 'shared': True, 'definition': definition, 'createdAt': now, 'updatedAt': now}
            queries[qid] = q
            index[fp] = qid
        new_step = {k: K.copy.deepcopy(v) for k, v in step.items() if k in ('id', 'cache', 'process', 'skip_if_set', 'continue_on_error')}
        new_step['id'] = sid
        new_step['queryId'] = qid
        new_step['params'] = {'%s' % p: '{{vars.%s}}' % p for p in param_names}
        out.append(new_step)
    if persist:
        save_queries(store)
    return out
# <<<END:S011>>>

