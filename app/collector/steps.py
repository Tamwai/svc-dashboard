# -*- coding: utf-8 -*-
"""L5 受限模板表达式、通用取数步骤、ps_run。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401
from app.config.schema import HTTP_MAX_BYTES  # noqa: F401


from app import kernel as K  # noqa: F401
from app.config.schema import HTTP_MAX_BYTES  # noqa: F401
from app.constants import collections, threading  # noqa: F401

# <<<SEGMENT:S020|5056-5158>>>
_cache = collections.OrderedDict()
_cache_lock = threading.Lock()
_cache_key_locks = {}
_cpu_cache = {}
_cpu_lock = threading.Lock()

def cached(key, ttl, fn):
    """共享步骤结果缓存：TTL + LRU 容量上限 + 单键锁 + 键锁回收。"""
    now = K.time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[1] < ttl:
            _cache.move_to_end(key)
            return hit[0]
        if hit:
            del _cache[key]
            lk = _cache_key_locks.get(key)
            if lk is not None and (not lk.locked()):
                _cache_key_locks.pop(key, None)
        lock = _cache_key_locks.setdefault(key, K.threading.Lock())
    try:
        with lock:
            now = K.time.monotonic()
            with _cache_lock:
                hit = _cache.get(key)
                if hit and now - hit[1] < ttl:
                    _cache.move_to_end(key)
                    return hit[0]
            try:
                val = fn()
            except Exception as exc:
                K._log_exc('cached', exc)
                val = {'_error': K._exc_code(exc)}
            with _cache_lock:
                _cache[key] = (val, K.time.monotonic())
                _cache.move_to_end(key)
                while len(_cache) > K.CACHE_MAX_ENTRIES:
                    old_key, _ = _cache.popitem(last=False)
                    old_lock = _cache_key_locks.get(old_key)
                    if old_lock is not None and old_lock is not lock and (not old_lock.locked()):
                        _cache_key_locks.pop(old_key, None)
            return val
    finally:
        with _cache_lock:
            if key not in _cache:
                cur = _cache_key_locks.get(key)
                if cur is lock and (not cur.locked()):
                    _cache_key_locks.pop(key, None)

def ps_run(script, timeout=20):
    proc = K.subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
    return (proc.stdout.strip(), proc.stderr.strip())

def dig(obj, path):
    """按点分隔路径取值，支持数组下标，如 data.peers.0.online。"""
    if path in (None, ''):
        return obj
    cur = obj
    for part in str(path).split('.'):
        if isinstance(cur, dict):
            if part not in cur:
                return None
            cur = cur[part]
        elif isinstance(cur, (list, tuple)):
            try:
                idx = int(part)
            except (TypeError, ValueError):
                return None
            if idx < 0 or idx >= len(cur):
                return None
            cur = cur[idx]
        else:
            return None
    return cur

def plain(v):
    if v is None:
        return ''
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (dict, list)):
        return K.json.dumps(v, ensure_ascii=False)
    return str(v)

def ctx_get(ctx, expr):
    if not expr:
        return None
    return dig(ctx, str(expr))
# <<<END:S020>>>

# <<<SEGMENT:S021|5159-5413>>>
def _is_empty(v):
    if v is None:
        return True
    if isinstance(v, str):
        return v.strip() == ''
    if isinstance(v, (list, dict, tuple, set)):
        return len(v) == 0
    return False

def _truthy(v):
    if isinstance(v, str):
        return v.strip().lower() not in ('', '0', 'false', 'no', 'off', 'none', 'null')
    if isinstance(v, (list, dict, tuple, set)):
        return len(v) > 0
    return bool(v)

def _split_top(text, sep):
    """按顶层分隔符切分，忽略引号与括号内的分隔符。"""
    parts, buf, quote, depth, i = ([], [], '', 0, 0)
    while i < len(text):
        ch = text[i]
        if quote:
            buf.append(ch)
            if ch == '\\' and i + 1 < len(text):
                buf.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = ''
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth = max(0, depth - 1)
        if depth == 0 and text.startswith(sep, i):
            parts.append(''.join(buf))
            buf = []
            i += len(sep)
            continue
        buf.append(ch)
        i += 1
    parts.append(''.join(buf))
    return parts

def _find_top_sub(text, sub):
    quote, depth, i = ('', 0, 0)
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == '\\':
                i += 2
                continue
            if ch == quote:
                quote = ''
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch in '([{':
            depth += 1
            i += 1
            continue
        if ch in ')]}':
            depth = max(0, depth - 1)
            i += 1
            continue
        if depth == 0 and text.startswith(sub, i):
            return i
        i += 1
    return -1

def _find_ternary_split(text):
    quote, depth, nested, qpos, i = ('', 0, 0, -1, 0)
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == '\\':
                i += 2
                continue
            if ch == quote:
                quote = ''
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch in '([{':
            depth += 1
            i += 1
            continue
        if ch in ')]}':
            depth = max(0, depth - 1)
            i += 1
            continue
        if depth == 0:
            if ch == '?':
                if i + 1 < len(text) and text[i + 1] == '?':
                    i += 2
                    continue
                if qpos < 0:
                    qpos = i
                else:
                    nested += 1
            elif ch == ':' and qpos >= 0:
                if nested:
                    nested -= 1
                else:
                    return (qpos, i)
        i += 1
    return (-1, -1)

def _unquote(text):
    body = text[1:-1]
    table = {'n': '\n', 'r': '\r', 't': '\t', "'": "'", '"': '"', '\\': '\\'}
    return K.re.sub('\\\\(.)', lambda m: table.get(m.group(1), m.group(1)), body)

def _eval_atom(text, ctx):
    s = text.strip()
    if not s:
        return None
    if len(s) >= 2 and s[0] == s[-1] and (s[0] in ("'", '"')):
        return _unquote(s)
    low = s.lower()
    if low in ('true', 'yes', 'on'):
        return True
    if low in ('false', 'no', 'off'):
        return False
    if low in ('null', 'none', 'nil', 'undefined'):
        return None
    if K.re.fullmatch('-?\\d+', s):
        return int(s)
    if K.re.fullmatch('-?(?:\\d+\\.\\d*|\\.\\d+)', s):
        return float(s)
    return ctx_get(ctx, s)

def _compare(a, op, b):
    if op in ('==', '!='):
        if isinstance(a, (dict, list)) or isinstance(b, (dict, list)):
            same = a == b
        else:
            same = plain(a) == plain(b)
        return same if op == '==' else not same
    try:
        av, bv = (float(a), float(b))
    except (TypeError, ValueError):
        av, bv = (plain(a), plain(b))
    if op == '>':
        return av > bv
    if op == '>=':
        return av >= bv
    if op == '<':
        return av < bv
    return av <= bv

def _eval_cond(text, ctx):
    s = text.strip()
    if not s:
        return False
    for op in ('>=', '<=', '==', '!=', '>', '<'):
        pos = _find_top_sub(s, op)
        if pos >= 0:
            return _compare(_eval_atom(s[:pos], ctx), op, _eval_atom(s[pos + len(op):], ctx))
    if s.startswith('!'):
        return not _truthy(_eval_cond(s[1:], ctx))
    return _truthy(_eval_atom(s, ctx))

def eval_expr(expr, ctx):
    """求值一个模板表达式：兜底 ??、三元 ?:、比较、路径/字面量。"""
    text = str(expr).strip()
    if not text:
        return None
    parts = _split_top(text, '??')
    if len(parts) > 1:
        for part in parts:
            val = eval_expr(part, ctx)
            if not _is_empty(val):
                return val
        return eval_expr(parts[-1], ctx)
    qpos, cpos = _find_ternary_split(text)
    if qpos >= 0:
        cond = _eval_cond(text[:qpos], ctx)
        return eval_expr(text[qpos + 1:cpos], ctx) if cond else eval_expr(text[cpos + 1:], ctx)
    return _eval_atom(text, ctx)

def interp(value, ctx):
    """递归替换 {{表达式}}；若整个字符串就是一个占位符则保留原类型。"""
    if isinstance(value, str):
        whole = K.re.fullmatch('\\s*\\{\\{([^{}]+)\\}\\}\\s*', value)
        if whole:
            return eval_expr(whole.group(1), ctx)

        def rep(m):
            return plain(eval_expr(m.group(1), ctx))
        return K.re.sub('\\{\\{([^{}]+)\\}\\}', rep, value)
    if isinstance(value, dict):
        return {k: interp(v, ctx) for k, v in value.items()}
    if isinstance(value, list):
        return [interp(v, ctx) for v in value]
    return value

def _resolve_value(expr, ctx):
    """路径按点号取值；含 {{}} 的字符串按模板求值。"""
    if not isinstance(expr, str):
        return expr
    if '{{' in expr:
        return interp(expr, ctx)
    return ctx_get(ctx, expr)

def http_get(url, headers=None, timeout=5, method='GET', encoding='utf-8', proxy=None, max_bytes=HTTP_MAX_BYTES):
    if not isinstance(url, str) or not K.re.match('^https?://', url, K.re.I):
        raise ValueError('只支持 http/https 地址')
    req = K.urllib.request.Request(url, headers=headers or {}, method=method)
    with K._open_checked(req, timeout, proxy=proxy) as resp:
        status = getattr(resp, 'status', 200) or 200
        chunks, total = ([], 0)
        while total <= max_bytes:
            chunk = resp.read(min(65536, max_bytes + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        body = b''.join(chunks)[:max_bytes]
    enc = str(encoding or 'utf-8').strip() or 'utf-8'
    try:
        text = body.decode(enc, 'replace')
    except LookupError:
        raise ValueError('不支持的响应编码: ' + enc)
    return (status, text)
# <<<END:S021>>>

# <<<SEGMENT:S022|5414-5748>>>
PS_SERVICE = '\n[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n$names = @\'\nNAMES_JSON\n\'@ | ConvertFrom-Json\n$rows = @()\nforeach ($n in $names) {\n    $svc = Get-CimInstance Win32_Service -Filter "Name=\'$n\'" -ErrorAction SilentlyContinue\n    $display = $n; $status = \'NotFound\'; $startType = \'-\'; $pidNum = 0; $mem = 0; $cpu = -1\n    if ($svc) {\n        $display = $svc.DisplayName; $status = $svc.State; $startType = $svc.StartMode\n        $pidNum = $svc.ProcessId\n        if ($pidNum -gt 0) {\n            $p = Get-Process -Id $pidNum -ErrorAction SilentlyContinue\n            if ($p) {\n                $mem = [math]::Round($p.WorkingSet64 / 1MB, 1)\n                if ($null -ne $p.CPU) { $cpu = [math]::Round($p.CPU, 2) }\n            }\n        }\n    }\n    $rows += [pscustomobject]@{ name=$n; display=$display; status=$status;\n        startType=$startType; pid=$pidNum; memMB=$mem; cpuSeconds=$cpu }\n}\n$rows | ConvertTo-Json -Compress\n'

def step_service(step, ctx):
    items = step.get('services', step.get('service', []))
    if isinstance(items, str):
        items = [items]
    names, labels = ([], {})
    for item in items or []:
        if isinstance(item, dict):
            n = str(item.get('name', '')).strip()
            if n:
                names.append(n)
                if item.get('label'):
                    labels[n] = str(item['label'])
        else:
            n = str(item).strip()
            if n:
                names.append(n)
    script = PS_SERVICE.replace('NAMES_JSON', K.json.dumps(names, ensure_ascii=False))
    budget_timeout = K._step_remaining(ctx, 20)
    if budget_timeout <= 0:
        return {'rows': [], '_error': '采集预算超时'}
    raw, err = ps_run(script, timeout=budget_timeout)
    rows = []
    if raw:
        try:
            rows = K.json.loads(raw)
            if isinstance(rows, dict):
                rows = [rows]
        except Exception as exc:
            K._log_exc('step_service', exc)
            err = (err + ' | ' + raw[:200]).strip(' |')
    for row in rows:
        n = row.get('name', '')
        if n in labels:
            row['display'] = labels[n]
        row['serviceName'] = n
    now = K.time.monotonic()
    cores = K.os.cpu_count() or 1
    with _cpu_lock:
        for row in rows:
            pid = row.get('pid', 0)
            cpu_s = row.get('cpuSeconds', -1)
            prev = _cpu_cache.get(pid)
            pct = None
            if cpu_s >= 0 and prev and (now > prev[1]) and (cpu_s >= prev[0]):
                pct = round(min(100.0, (cpu_s - prev[0]) / (now - prev[1]) / cores * 100), 1)
            row['cpuPct'] = pct
            if pid > 0 and cpu_s >= 0:
                _cpu_cache[pid] = (cpu_s, now)
    out = {'rows': rows}
    if err:
        out['_error'] = err
    return out

def parse_output(raw, spec, key='_text'):
    """把命令/文件输出解析成结构化数据。"""
    if isinstance(raw, str) and len(raw) > 1000000:
        raw = raw[:1000000]
    parse = str(spec.get('parse') or 'text').lower()
    out = {}
    if parse == 'json':
        try:
            s = raw.strip()
            try:
                obj = K.json.loads(s)
            except Exception as exc:
                K._log_exc('parse_output', exc)
                starts = [i for i in (s.find('{'), s.find('[')) if i >= 0]
                start = min(starts) if starts else 0
                ends = [i for i in (s.rfind('}'), s.rfind(']')) if i >= 0]
                end = max(ends) if ends else len(s) - 1
                obj = K.json.loads(s[start:end + 1])
            if isinstance(obj, dict):
                out.update(obj)
            else:
                out['rows'] = obj
                out['_data'] = obj
        except Exception as exc:
            K._log_exc('parse_output', exc)
            out['_error'] = 'JSON 解析失败: %s' % K._exc_code(exc)
    else:
        out[key] = raw
    regex = spec.get('regex')
    if regex:
        try:
            m = K.re.search(regex, raw)
            if m:
                out['_match'] = m.group(1) if m.groups() else m.group(0)
                for name, val in (m.groupdict() or {}).items():
                    out[name] = val
            else:
                out['_match'] = ''
        except Exception as exc:
            K._log_exc('parse_output', exc)
            out['_error'] = '正则失败: %s' % K._exc_code(exc)
    return out

def eval_step(step, ctx):
    typ = str(step.get('type') or 'http').lower()
    if typ == 'http':
        raw_url = step.get('url', '')
        candidates = raw_url if isinstance(raw_url, list) else [raw_url]
        try:
            headers = interp(step.get('headers', {}), ctx)
        except Exception as exc:
            # 依赖步骤（如 key/token）失败时不再让整个步骤报 E-TypeError，
            # 降级为无认证头继续，让真正的服务/网络错误浮出来。
            K._log_exc('eval_step:headers', exc)
            headers = {}
        if not isinstance(headers, dict):
            headers = {}
        method = str(step.get('method') or 'GET').upper()
        try:
            timeout = min(max(int(step.get('timeout') or 5), 1), 30)
        except (TypeError, ValueError):
            timeout = 5
        timeout = K._step_remaining(ctx, timeout)
        if timeout <= 0:
            return {'_error': '采集预算超时'}
        encoding = str(interp(step.get('encoding') or 'utf-8', ctx) or 'utf-8')
        proxy = interp(step.get('proxy'), ctx) if step.get('proxy') else None
        spec = dict(step)
        if not spec.get('parse'):
            spec['parse'] = 'text' if spec.get('regex') else 'json'
        last = {'_error': '未配置 url（依赖的步骤或变量不可用）'}
        for item in candidates:
            try:
                url = str(interp(item, ctx) or '')
            except Exception as exc:
                K._log_exc('eval_step:url', exc)
                url = ''
            if not url:
                continue
            started = K.time.monotonic()
            try:
                status, raw = http_get(url, headers, timeout, method, encoding, proxy)
                elapsed = int(round((K.time.monotonic() - started) * 1000))
                out = parse_output(raw, spec, '_text')
                out['_ms'] = elapsed
                if out.get('_error'):
                    last = out
                    continue
                out['_status'] = status
                return out
            except ValueError as exc:
                # ValueError 为本采集器主动抛出的受控文案（如白名单拦截），可直接展示
                K._log_exc('eval_step', exc)
                last = {'_error': str(exc) or K._exc_code(exc), '_ms': int(round((K.time.monotonic() - started) * 1000))}
            except Exception as exc:
                K._log_exc('eval_step', exc)
                last = {'_error': K._exc_code(exc), '_ms': int(round((K.time.monotonic() - started) * 1000))}
        return last
    if typ == 'command':
        cmd = str(interp(step.get('cmd', ''), ctx) or '')
        if not cmd:
            return {'_error': '未配置 cmd'}
        try:
            timeout = min(max(int(step.get('timeout') or 20), 1), 120)
        except (TypeError, ValueError):
            timeout = 20
        timeout = K._step_remaining(ctx, timeout)
        if timeout <= 0:
            return {'_error': '采集预算超时'}
        raw, err = ps_run(cmd, timeout)
        out = parse_output(raw, step, '_text')
        if err and (not raw):
            out['_error'] = err
        return out
    if typ == 'service':
        return step_service({'services': interp(step.get('services', []), ctx)}, ctx)
    if typ == 'file':
        path = K.os.path.expandvars(str(interp(step.get('path', ''), ctx) or ''))
        if not path:
            return {'_error': '未配置 path'}
        try:
            resolved = K.Path(path).expanduser().resolve()
            allowed = [K.Path(p).expanduser().resolve() for p in K.load_settings().get('allowedReadPaths') or []]
            if not any((resolved == a or a in resolved.parents for a in allowed)):
                return {'_error': 'file 路径不在白名单'}
            if not resolved.is_file():
                return {'_error': 'file 路径不是文件'}
            with resolved.open('r', encoding='utf-8', errors='replace') as fh:
                raw = fh.read(K.FILE_MAX_BYTES + 1)
            if len(raw) > K.FILE_MAX_BYTES:
                raw = raw[:K.FILE_MAX_BYTES]
        except Exception as exc:
            K._log_exc('eval_step', exc)
            return {'_error': K._exc_code(exc)}
        return parse_output(raw, step, '_text')
    if typ == 'foreach':
        arr = _resolve_value(step.get('from', ''), ctx)
        if not isinstance(arr, list):
            return {'rows': [], '_error': 'foreach 的 from 不是数组'}
        as_name = step.get('as') or 'item'
        sub = step.get('step') or {}
        sub_id = sub.get('id') or 'row'
        rows = []
        for item in arr:
            local = dict(ctx)
            local[as_name] = item
            val = eval_step(sub, local)
            if step.get('collect'):
                cc = dict(local)
                cc[sub_id] = val
                rows.append({k: interp(v, cc) for k, v in step['collect'].items()})
            else:
                rows.append(val)
        return {'rows': rows}
    return {'_error': '未知取数类型: %s' % typ}

def _resolve_query_step(step, ctx):
    """把 queryId + params 解析成可执行步骤；缓存键 = 查询 id + 参数值。"""
    qid = str(step.get('queryId') or '').strip()
    if not qid:
        return (step, ctx, None, step.get('cache'), None)
    query = (K.load_queries().get('queries') or {}).get(qid)
    if not isinstance(query, dict):
        return (None, ctx, None, 0, {'_error': '查询未配置: %s（到「看板配置 → 查询」新建该查询，或重新安装插件）' % qid})
    params = {}
    for name, expr in (step.get('params') or {}).items():
        try:
            params[str(name)] = interp(expr, ctx)
        except Exception as exc:
            K._log_exc('_resolve_query_step', exc)
            params[str(name)] = None
    qctx = dict(ctx)
    vars_ = K.copy.deepcopy(ctx.get('vars')) if isinstance(ctx.get('vars'), dict) else {}
    vars_.update(K.copy.deepcopy(params))
    qctx['vars'] = vars_
    definition = K.copy.deepcopy(query.get('definition') or {})
    definition['id'] = str(step.get('id') or definition.get('id') or 'step')
    definition['type'] = str(query.get('type') or definition.get('type') or 'http').lower()
    ttl = step.get('cache')
    if ttl is None:
        ttl = query.get('cacheSeconds')
    key = 'query:%s:%s' % (qid, K.json.dumps(params, ensure_ascii=False, sort_keys=True, default=str))
    return (definition, qctx, key, ttl, None)
_COLLECT_RETRY_DELAY = 2.0

def _retry_on_error(fn, failed):
    """首次采集失败时短延迟重试一次，避免冷启动瞬时网络错误被缓存。"""
    out = fn()
    if failed(out):
        K.time.sleep(_COLLECT_RETRY_DELAY)
        out = fn()
    return out

def _result_has_error(val):
    return isinstance(val, dict) and bool(val.get('_error'))

def _eval_step_once(step, ctx):
    try:
        return eval_step(step, dict(ctx))
    except Exception as exc:
        K._log_exc('_eval_step_once', exc)
        return {'_error': K._exc_code(exc)}

def run_steps(cfg, ctx):
    for step in cfg.get('steps') or []:
        sid = str(step.get('id') or 's%d' % (len(ctx) + 1))
        if K._step_remaining(ctx, 1) <= 0:
            ctx[sid] = {'_error': '采集预算超时'}
            continue
        skip = step.get('skip_if_set')
        if skip:
            cond = _resolve_value(skip, ctx)
            if cond is not None and cond != '' and (cond != []) and (cond != {}):
                ctx[sid] = {'_skipped': True}
                continue
        exec_step, exec_ctx, qkey, ttl, qerr = _resolve_query_step(step, ctx)
        if qerr:
            ctx[sid] = qerr
            continue
        try:
            ttl = max(int(ttl), 0) if ttl else 0
        except (TypeError, ValueError):
            ttl = 0
        try:
            if ttl:
                key = qkey or 'step:' + K.json.dumps(interp(exec_step, ctx), ensure_ascii=False, sort_keys=True)
                out = cached(key, ttl, lambda s=exec_step, c=exec_ctx: _retry_on_error(lambda: _eval_step_once(s, c), _result_has_error))
            else:
                out = eval_step(exec_step, dict(exec_ctx))
        except Exception as exc:
            K._log_exc('run_steps', exc)
            if not step.get('continue_on_error'):
                raise
            out = {'_error': K._exc_code(exc)}
        proc = step.get('process')
        if proc:
            if not isinstance(out, dict):
                out = {'value': out}
            else:
                out = K.copy.deepcopy(out)
            local = dict(ctx)
            local.update(out)
            perrs = K.run_process(proc, local, target=out)
            if perrs:
                out['_error'] = ' | '.join([e for e in [out.get('_error')] + perrs if e])
        ctx[sid] = out
# <<<END:S022>>>

