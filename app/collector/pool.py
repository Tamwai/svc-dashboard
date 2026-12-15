# -*- coding: utf-8 -*-
"""L5 采集线程池、超时预算、熔断、collect_all。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401
from app.constants import threading  # noqa: F401

# <<<SEGMENT:S027|6291-6603>>>
PLUGIN_BUDGET_SECONDS = 25.0
CIRCUIT_FAIL_THRESHOLD = 3
CIRCUIT_COOLDOWN = 30.0
DEFAULT_COLLECT_PRIORITY = 5
_MIN_COLLECT_INTERVAL = 5.0  # 后端采集最小间隔（秒），防止前端高频轮询拉起大量 PowerShell 子进程
_FIRST_COLLECT_BUDGET = 8.0  # 首次冷启动单卡采集预算上限（秒），让首屏尽快出数据；之后恢复常规预算
_circuit_state = {}
_circuit_lock = threading.Lock()
_pool_lock = threading.Lock()
_collect_pool_shutdown = False

def _budget_seconds(cfg):
    """单插件一次采集的总预算（秒），可由插件 budgetSeconds 或配置 collectBudgetSeconds 覆盖。"""
    val = (cfg or {}).get('budgetSeconds')
    if val is None:
        try:
            val = K.load_settings().get('collectBudgetSeconds')
        except Exception as exc:
            K._log_exc('_budget_seconds', exc)
            val = None
    try:
        budget = float(val) if val is not None else PLUGIN_BUDGET_SECONDS
    except (TypeError, ValueError):
        budget = PLUGIN_BUDGET_SECONDS
    return min(max(budget, 1.0), 120.0)

def _step_remaining(ctx, cap):
    """把插件剩余预算折算为当前步骤允许的 timeout 上限；无预算时返回 cap。"""
    try:
        cap = int(cap)
    except (TypeError, ValueError):
        cap = 1
    deadline = (ctx or {}).get('_budgetDeadline') if isinstance(ctx, dict) else None
    if deadline is None:
        return max(1, cap)
    left = float(deadline) - K.time.monotonic()
    if left <= 0:
        return 0
    return int(min(max(1, cap), max(1, left)))

def _circuit_is_open(key):
    """熔断是否仍在冷却期；冷却到期后进入半开（下一次失败立即重新熔断）。"""
    now = K.time.monotonic()
    with _circuit_lock:
        rec = _circuit_state.get(key)
        if not rec or float(rec.get('until') or 0.0) <= now:
            if rec and rec.get('until'):
                rec['until'] = 0.0
                rec['fails'] = CIRCUIT_FAIL_THRESHOLD - 1
            return False
        return True

def _circuit_remaining(key):
    with _circuit_lock:
        rec = _circuit_state.get(key) or {}
        return max(0.0, float(rec.get('until') or 0.0) - K.time.monotonic())

def _circuit_record(key, ok):
    """记录一次采集是否在预算内完成；仅超时 / 未捕获异常累计失败。"""
    with _circuit_lock:
        rec = dict(_circuit_state.get(key) or {'fails': 0, 'until': 0.0})
        if ok:
            rec['fails'] = 0
            rec['until'] = 0.0
        else:
            rec['fails'] = int(rec.get('fails') or 0) + 1
            if rec['fails'] >= CIRCUIT_FAIL_THRESHOLD:
                rec['fails'] = 0
                rec['until'] = K.time.monotonic() + CIRCUIT_COOLDOWN
        _circuit_state[key] = rec

def _circuit_force_timeout(key):
    """future.result 超时兜底：立即打开熔断，避免卡住的任务继续占用线程池。"""
    with _circuit_lock:
        rec = dict(_circuit_state.get(key) or {'fails': 0})
        rec['until'] = K.time.monotonic() + CIRCUIT_COOLDOWN
        rec['fails'] = 0
        _circuit_state[key] = rec

def _circuit_reset():
    """配置 / 插件变更后清除熔断态，允许立即重试。"""
    with _circuit_lock:
        _circuit_state.clear()

def _circuit_snapshot():
    """只读熔断态快照，供回归与状态核对使用（不新增路由）。"""
    now = K.time.monotonic()
    with _circuit_lock:
        return {k: {'fails': int(v.get('fails') or 0), 'remaining': max(0.0, float(v.get('until') or 0.0) - now), 'open': float(v.get('until') or 0.0) > now} for k, v in _circuit_state.items()}

def _collect_priority(cfg):
    """线程池提交排序键：显式 priority 小的先执行，连续失败者降权。"""
    try:
        p = int(cfg.get('priority') or DEFAULT_COLLECT_PRIORITY)
    except (TypeError, ValueError):
        p = DEFAULT_COLLECT_PRIORITY
    try:
        fails = int((_circuit_state.get(_pkey(cfg)) or {}).get('fails') or 0)
    except Exception as exc:
        K._log_exc('_collect_priority', exc)
        fails = 0
    return (p, fails, str(_pkey(cfg)))

def _budget_entry(cfg, msg):
    entry = _error_entry(cfg, msg)
    entry['collectState'] = 'timeout'
    return entry

def _pending_entry(cfg):
    """首轮冷启动预算内未完成的卡：中性文案，几秒后由常规预算重采覆盖，不暴露内部预算细节。"""
    entry = _error_entry(cfg, '数据加载中…')
    entry['collectState'] = 'pending'
    return entry

def _circuit_entry(cfg):
    left = int(_circuit_remaining(_pkey(cfg)) + 0.999)
    entry = _error_entry(cfg, '采集熔断中（连续超时/失败，%d 秒后重试）' % left)
    entry['collectState'] = 'circuit'
    return entry

def _collect_with_budget(cfg, force=False):
    """单插件采集包装：预算下传、超时判定、连续失败熔断、超时/熔断卡片状态。

    普通采集结果（含业务 error）原样返回，不改变既有卡片输出。
    """
    key = _pkey(cfg)
    if not force and _circuit_is_open(key):
        return _circuit_entry(cfg)
    budget = _budget_seconds(cfg)
    started = K.time.monotonic()
    cfg2 = dict(cfg)
    cfg2['_budgetDeadline'] = started + budget
    hard_failure = False
    try:
        entry = _safe_collect(cfg2)
    except Exception as exc:
        K._log_exc('_collect_with_budget', exc)
        entry = _error_entry(cfg, exc)
        hard_failure = True
    elapsed = K.time.monotonic() - started
    ok = elapsed <= budget + 1.0 and (not hard_failure)
    _circuit_record(key, ok)
    if not ok:
        if elapsed > budget + 1.0 and (not entry.get('error')):
            entry = _budget_entry(cfg, '采集超时（预算 %.0fs）' % budget)
        elif entry.get('error') and (not entry.get('collectState')):
            entry = dict(entry)
            entry['collectState'] = 'failed'
    elif isinstance(entry, dict) and '采集预算超时' in str(entry.get('error') or ''):
        entry = dict(entry)
        entry['collectState'] = 'timeout'
    return entry

def shutdown_collect_pool():
    """显式关停采集线程池（main() 退出路径调用，幂等）。"""
    global _collect_pool_shutdown
    with _pool_lock:
        if _collect_pool_shutdown:
            return False
        _collect_pool_shutdown = True
    try:
        K._collect_pool.shutdown(wait=False, cancel_futures=True)
    except TypeError:
        K._collect_pool.shutdown(wait=False)
    except Exception as exc:
        K._log_exc('shutdown_collect_pool', exc)
        pass
    return True

def effective_vars(cfg):
    """inputs 声明里的 default 先铺底，再用插件 vars 覆盖（实例/用户值优先）。"""
    merged = {}
    for item in cfg.get('inputs') or []:
        if not isinstance(item, dict):
            continue
        key = str(item.get('key') or '').strip()
        if key and 'default' in item:
            merged[key] = K.copy.deepcopy(item['default'])
    local = cfg.get('vars')
    if isinstance(local, dict):
        merged.update(K.copy.deepcopy(local))
    return merged

def _shared_context(cfg):
    """插件级共享步骤：每个插件每次刷新只执行一次，结果供所有实例引用 {{shared.x}}。"""
    steps = cfg.get('_sharedSteps') or []
    if not steps:
        return {}
    ttl = 0
    for s in steps:
        try:
            ttl = max(ttl, int((s or {}).get('cache') or 0))
        except (TypeError, ValueError):
            pass
    if ttl <= 0:
        ttl = int(max(1.0, _global_interval()))
    sig = K.hashlib.sha256(K.json.dumps(steps, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()[:12]
    key = 'shared:%s:%s' % (cfg.get('_pluginId') or cfg.get('id'), sig)

    def run():
        ctx = {'vars': effective_vars(cfg), '_budgetDeadline': K.time.monotonic() + _budget_seconds(cfg)}
        K.run_steps({'steps': steps}, ctx)
        return ctx
    return K.cached(key, ttl, lambda: K._retry_on_error(run, lambda ctx: any((K._result_has_error(v) for v in ctx.values()))))

def _collect_plugin(cfg):
    name = cfg.get('name', cfg.get('_pluginId', '未命名'))
    entry = {'name': name, 'label': cfg.get('_label') or name, 'instanceId': cfg.get('_instanceId', ''), 'pluginId': cfg.get('_pluginId', ''), 'targetKey': cfg.get('_targetKey', 'default'), 'state': K._safe_state(cfg.get('_state', 'active')), 'fields': [], 'table': None, 'tables': [], 'targets': None, 'online': False, 'error': ''}
    if cfg.get('type') == 'error':
        entry.update({'online': False, 'error': K._safe_error_text(cfg.get('error', ''))})
        return entry
    shared = K.copy.deepcopy(cfg.get('_shared') or {})
    ctx = {'vars': effective_vars(cfg), 'shared': shared, '_budgetDeadline': cfg.get('_budgetDeadline')}
    for meta_key in ('title', 'color'):
        if cfg.get(meta_key):
            try:
                entry[meta_key] = str(K.interp(cfg[meta_key], ctx) or '')
            except Exception as exc:
                K._log_exc('_collect_plugin', exc)
                pass
    proc_errors = []
    try:
        K.run_steps(cfg, ctx)
    except Exception as exc:
        K._log_exc('_collect_plugin', exc)
        ctx['_fatal'] = {'_error': K._exc_code(exc)}
    try:
        proc_errors = K.run_process(cfg.get('process'), ctx)
    except Exception as exc:
        K._log_exc('_collect_plugin', exc)
        proc_errors = ['加工层异常: %s' % K._exc_code(exc)]
    errors = [v.get('_error') for v in ctx.values() if isinstance(v, dict) and v.get('_error')]
    errors += [v.get('_error') for v in (shared or {}).values() if isinstance(v, dict) and v.get('_error')]
    merged = []
    for err in [e for e in errors if e] + proc_errors:
        if err and err not in merged:
            merged.append(err)
    errors = merged
    try:
        entry['online'] = K.eval_online(cfg, ctx, errors)
        entry['fields'] = K.build_fields(cfg, ctx, entry['online'])
        entry['tables'] = K.build_tables(cfg, ctx)
        entry['table'] = entry['tables'][0] if entry['tables'] else None
        targets_cfg = cfg.get('targets')
        if isinstance(targets_cfg, dict):
            param = str(targets_cfg.get('param') or 'targets')
            selected = (ctx.get('vars') or {}).get(param)
            if isinstance(selected, list):
                selected = [str(x) for x in selected]
            else:
                selected = None
            rows = K._dynamic_target_rows(targets_cfg, entry, ctx)
            pid = str(cfg.get('_pluginId') or cfg.get('id') or '')
            cached_at = None
            if rows:
                K._save_target_cache(pid, rows)
            else:
                cache = K.load_target_cache(pid)
                if cache:
                    rows = cache.get('rows') or []
                    cached_at = cache.get('fetchedAt')
            entry['targets'] = {'param': param, 'selected': selected, 'mode': 'dynamic' if targets_cfg.get('mode') == 'dynamic' or targets_cfg.get('from') else 'static', 'rows': rows, 'available': bool(rows) and (not cached_at), 'fetchedAt': cached_at}
    except Exception as exc:
        K._log_exc('_collect_plugin', exc)
        errors.append('展示层异常: %s' % K._exc_code(exc))
    entry['error'] = ' | '.join(errors[:2])
    if cfg.get('subline'):
        try:
            entry['subline'] = [K.format_value(K._resolve_value(x, ctx)) for x in cfg['subline']]
        except Exception as exc:
            K._log_exc('_collect_plugin', exc)
            pass
    if cfg.get('full') or (entry['table'] and cfg.get('full') is not False):
        entry['full'] = True
    return entry
# <<<END:S027>>>

# <<<SEGMENT:S028|6604-6764>>>
_plugin_state = {}
_plugin_refreshing = set()
_plugin_gen = 0
_plugin_lock = threading.Lock()
_sync_lock = threading.Lock()

def _pkey(cfg):
    key = str(cfg.get('_instanceId') or cfg.get('id') or cfg.get('name') or '')
    return key + '@' + str(cfg.get('_lang') or K.DEFAULT_LANGUAGE)

def _global_interval():
    try:
        iv = float(K.load_settings().get('refreshMs', 15000)) / 1000.0
    except (TypeError, ValueError):
        iv = 15.0
    # 后端采集下限：即使前端把刷新调到 3 秒，也不低于此值，避免 PowerShell 子进程风暴
    return max(_MIN_COLLECT_INTERVAL, iv)

def _plugin_interval(cfg):
    """插件自定义间隔（秒）；未配置、0 或非法值返回 None 表示跟随全局。"""
    try:
        iv = float(cfg.get('interval') or 0)
    except (TypeError, ValueError):
        iv = 0
    return iv if iv > 0 else None

def _error_entry(cfg, exc):
    name = cfg.get('name', cfg.get('_pluginId', '未命名'))
    return {'name': name, 'label': cfg.get('_label') or name, 'instanceId': cfg.get('_instanceId', ''), 'pluginId': cfg.get('_pluginId', ''), 'targetKey': cfg.get('_targetKey', 'default'), 'state': K._safe_state(cfg.get('_state', 'active')), 'fields': [], 'table': None, 'tables': [], 'online': False, 'error': K._safe_error_text(exc) if isinstance(exc, str) else K._exc_code(exc)}

def _safe_collect(cfg):
    try:
        return _collect_plugin(cfg)
    except Exception as exc:
        K._log_exc('_safe_collect', exc)
        return _error_entry(cfg, exc)

def _collect_sync(plugins, force=False, first=False):
    with _sync_lock:
        # 锁内二次校验：并发调用（预热线程 + 首个前端请求）可能都判过 missing，
        # 后到者若发现缓存已新鲜则跳过，避免重复拉起 PowerShell 子进程。
        if not force:
            with _plugin_lock:
                _now0 = K.time.monotonic()
                _fresh = {k for k, v in _plugin_state.items()
                          if _now0 - v['ts'] < _MIN_COLLECT_INTERVAL}
            plugins = [c for c in plugins if _pkey(c) not in _fresh]
            if not plugins:
                return []
        with _plugin_lock:
            gen = _plugin_gen
        order = sorted(range(len(plugins)), key=lambda i: _collect_priority(plugins[i]))
        submit_cfgs = []
        for i in order:
            c = plugins[i]
            if first and not c.get('budgetSeconds'):
                c = dict(c); c['budgetSeconds'] = _FIRST_COLLECT_BUDGET
            submit_cfgs.append((i, c))
        futures = {i: K._collect_pool.submit(_collect_with_budget, c, force) for i, c in submit_cfgs}
        entries = [None] * len(plugins)
        for i in order:
            cfg = plugins[i]
            try:
                entries[i] = futures[i].result(timeout=(_FIRST_COLLECT_BUDGET if first else _budget_seconds(cfg)) + 2.0)
            except Exception as exc:
                K._log_exc('_collect_sync', exc)
                if first:
                    entries[i] = _pending_entry(cfg)
                else:
                    _circuit_force_timeout(_pkey(cfg))
                    entries[i] = _budget_entry(cfg, '采集超时（预算 %.0fs）' % _budget_seconds(cfg))
        if first:
            for i, e in enumerate(entries):
                if isinstance(e, dict) and e.get('collectState') == 'timeout':
                    entries[i] = _pending_entry(plugins[i])
        now = K.time.monotonic()
        with _plugin_lock:
            if gen == _plugin_gen:
                for cfg, entry in zip(plugins, entries):
                    _plugin_state[_pkey(cfg)] = {'entry': entry, 'ts': now}
        return entries

def _refresh_one(cfg, key, gen):
    try:
        entry = _collect_with_budget(cfg)
    except Exception as exc:
        K._log_exc('_refresh_one', exc)
        entry = _error_entry(cfg, exc)
    with _plugin_lock:
        if gen == _plugin_gen:
            _plugin_state[key] = {'entry': entry, 'ts': K.time.monotonic()}
        _plugin_refreshing.discard(key)
    return entry

def invalidate_status():
    """插件/设置变更后调用：所有插件标记为到期，在后台重算；旧值继续响应轮询。"""
    global _plugin_gen
    with _plugin_lock:
        _plugin_gen += 1
        for rec in _plugin_state.values():
            rec['ts'] = 0.0
        _plugin_refreshing.clear()
    _circuit_reset()

def collect_all(force=False, lang=None):
    global _plugin_gen
    plugins = K.load_plugins(lang)
    shared_cache = {}
    for cfg in plugins:
        pid = cfg.get('_pluginId') or cfg.get('id')
        if cfg.get('_sharedSteps'):
            if pid not in shared_cache:
                shared_cache[pid] = _shared_context(cfg)
            cfg['_shared'] = shared_cache[pid]
        else:
            cfg['_shared'] = {}
    if force:
        with _plugin_lock:
            _plugin_gen += 1
            _plugin_state.clear()
            _plugin_refreshing.clear()
        return _collect_sync(plugins, force=True)
    with _plugin_lock:
        gen = _plugin_gen
        snap = {k: (v['entry'], v['ts'], k in _plugin_refreshing) for k, v in _plugin_state.items()}
    missing = [c for c in plugins if _pkey(c) not in snap]
    if missing:
        _collect_sync(missing, first=not snap)
        with _plugin_lock:
            snap = {k: (v['entry'], v['ts'], k in _plugin_refreshing) for k, v in _plugin_state.items()}
    global_iv = _global_interval()
    now = K.time.monotonic()
    out, to_spawn = ([], [])
    for cfg in plugins:
        key = _pkey(cfg)
        rec = snap.get(key)
        if rec is None:
            out.append(_error_entry(cfg, '尚未取数'))
            continue
        entry, ts, refreshing = rec
        out.append(entry)
        iv = _plugin_interval(cfg)
        eff = iv if iv is not None else global_iv
        if not refreshing and now - ts >= eff:
            with _plugin_lock:
                if gen == _plugin_gen and key not in _plugin_refreshing:
                    _plugin_refreshing.add(key)
                    to_spawn.append((cfg, key, gen))
    for cfg, key, g in sorted(to_spawn, key=lambda t: _collect_priority(t[0])):
        K._collect_pool.submit(_refresh_one, cfg, key, g)
    return out

def get_status(force=False, lang=None):
    return collect_all(force=force, lang=lang)
# <<<END:S028>>>

