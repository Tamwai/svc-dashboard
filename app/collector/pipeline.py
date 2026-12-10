# -*- coding: utf-8 -*-
"""L5 加工管道、显示判断、汇总。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401
from app.constants import ThreadPoolExecutor, os  # noqa: F401

# <<<SEGMENT:S023|5749-5964>>>
def _proc_source(spec, ctx):
    return K._resolve_value(spec.get('from', spec.get('path', spec.get('source'))), ctx)

def _map_table(spec):
    mapping = spec.get('map', spec.get('mapping', spec.get('values')))
    if isinstance(mapping, list):
        table = {}
        for item in mapping:
            if isinstance(item, dict):
                key = item.get('from', item.get('key'))
                val = item.get('to', item.get('then', item.get('value')))
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                key, val = (item[0], item[1])
            else:
                continue
            if key is not None:
                table[K.plain(key)] = val
        return table
    return mapping

def _proc_map(src, spec, ctx, val):
    mapping = _map_table(spec)
    if not isinstance(mapping, dict):
        return {'_error': 'map 需要 map 对象或 [from,to] 数组'}
    key = K.plain(val)
    if key in mapping:
        return mapping[key]
    try:
        if val in mapping:
            return mapping[val]
    except TypeError:
        pass
    if 'default' in spec:
        return spec.get('default')
    return val

def _rule_match(val, rule):
    if not isinstance(rule, dict):
        return False
    if rule.get('else'):
        return True
    if 'eq' in rule:
        return K.plain(val) == K.plain(rule['eq'])
    if 'ne' in rule:
        return K.plain(val) != K.plain(rule['ne'])
    if 'in' in rule:
        arr = rule.get('in')
        return isinstance(arr, (list, tuple, set)) and K.plain(val) in {K.plain(x) for x in arr}
    if 'range' in rule:
        rng = rule.get('range')
        if isinstance(rng, (list, tuple)) and len(rng) >= 2:
            try:
                return float(rng[0]) <= float(val) <= float(rng[1])
            except (TypeError, ValueError):
                return False
    for op, fn in (('gte', lambda a, b: a >= b), ('lte', lambda a, b: a <= b), ('gt', lambda a, b: a > b), ('lt', lambda a, b: a < b)):
        if op in rule:
            try:
                return fn(float(val), float(rule[op]))
            except (TypeError, ValueError):
                return fn(K.plain(val), K.plain(rule[op]))
    return False

def _rule_output(rule, fallback=None):
    for key in ('then', 'value', 'status', 'result'):
        if key in rule:
            return rule[key]
    return fallback

def _proc_threshold(src, spec, ctx, val):
    rules = spec.get('rules') or spec.get('thresholds') or []
    if isinstance(rules, dict):
        rules = [rules]
    if not isinstance(rules, list):
        return {'_error': 'threshold_switch 的 rules 必须是数组'}
    for rule in rules:
        if _rule_match(val, rule):
            return _rule_output(rule)
    return spec.get('default', spec.get('else'))

def _regex_flags(spec):
    flags = spec.get('flags') or ''
    out = 0
    if isinstance(flags, str):
        for ch in flags.lower():
            out |= {'i': K.re.I, 'm': K.re.M, 's': K.re.S, 'x': K.re.X}.get(ch, 0)
    return out

def _proc_regex_replace(src, spec, ctx, val):
    pattern = str(K.interp(spec.get('pattern', spec.get('regex', '')), ctx) or '')
    if not pattern:
        return {'_error': 'regex_replace 缺少 pattern'}
    repl = K.interp(spec.get('repl', spec.get('replacement', '')), ctx)
    text = K.plain(val)
    if len(text) > 1000000:
        text = text[:1000000]
    try:
        count = max(0, int(spec.get('count') or 0))
    except (TypeError, ValueError):
        count = 0
    try:
        return K.re.sub(pattern, K.plain(repl), text, count=count, flags=_regex_flags(spec))
    except Exception as exc:
        K._log_exc('_proc_regex_replace', exc)
        return {'_error': 'regex_replace 失败: %s' % K._exc_code(exc)}

def _proc_regex_match(src, spec, ctx, val):
    pattern = str(K.interp(spec.get('pattern', spec.get('regex', '')), ctx) or '')
    if not pattern:
        return {'_error': 'regex_match 缺少 pattern'}
    text = K.plain(val)
    if len(text) > 1000000:
        text = text[:1000000]
    flags = _regex_flags(spec)
    group = spec.get('group', 0)
    try:
        if spec.get('all'):
            out = []
            for m in K.re.finditer(pattern, text, flags):
                try:
                    out.append(m.group(group))
                except (IndexError, KeyError):
                    out.append(m.group(0))
            return out
        m = K.re.search(pattern, text, flags)
        if not m:
            return spec.get('default', spec.get('else'))
        try:
            return m.group(group)
        except (IndexError, KeyError):
            return m.group(0)
    except Exception as exc:
        K._log_exc('_proc_regex_match', exc)
        return {'_error': 'regex_match 失败: %s' % K._exc_code(exc)}

def _proc_resolve_template(src, spec, ctx, val):
    template = spec.get('template', spec.get('value'))
    if template is None:
        return src
    return K.interp(template, ctx)

def _proc_json_path(src, spec, ctx, val):
    """按 path 取 JSON 子值，path 可用模板拼出，便于通用 API 卡片配置。"""
    path = K.interp(spec.get('path', spec.get('key', '')), ctx)
    out = K.dig(val, path) if path not in (None, '') else val
    if out is None and 'default' in spec:
        return spec.get('default')
    return out
PROCESS_OPS = {'map': _proc_map, 'threshold_switch': _proc_threshold, 'regex_replace': _proc_regex_replace, 'regex_match': _proc_regex_match, 'resolve_template': _proc_resolve_template, 'json_path': _proc_json_path}

def run_process(process, ctx, target=None):
    """顺序执行加工步骤，返回错误列表；结果写入 ctx 与 target。"""
    errors = []
    if not process:
        return errors
    if isinstance(process, dict):
        process = [process]
    if not isinstance(process, list):
        return ['process 必须是数组']
    for idx, spec in enumerate(process):
        if not isinstance(spec, dict):
            errors.append('process[%d] 不是对象' % idx)
            continue
        op = str(spec.get('type') or spec.get('op') or 'map').lower()
        pid = str(spec.get('id') or spec.get('as') or spec.get('to') or 'p%d' % (idx + 1))
        fn = PROCESS_OPS.get(op)
        if fn is None:
            errors.append('process[%s] 未知类型: %s' % (pid, op))
            value = {'_error': '未知加工类型: %s' % op}
        else:
            try:
                src = _proc_source(spec, ctx)
                value = fn(src, spec, ctx, src)
                if isinstance(value, dict) and value.get('_error'):
                    errors.append('process[%s]: %s' % (pid, value['_error']))
            except Exception as exc:
                K._log_exc('run_process', exc)
                value = {'_error': K._exc_code(exc)}
                errors.append('process[%s]: %s' % (pid, exc))
        ctx[pid] = value
        if target is not None:
            target[pid] = value
    return errors
# <<<END:S023>>>

# <<<SEGMENT:S024|5965-6238>>>
def fmt_uptime(sec):
    try:
        sec = float(sec)
    except (TypeError, ValueError):
        return '—'
    d = int(sec // 86400)
    h = int(sec % 86400 // 3600)
    return ('%dd ' % d if d else '') + '%dh' % h

def format_value(v, fmt='text', mask=None):
    if v is None or v == '':
        return '—'
    fmt = str(fmt or 'text')
    if fmt == 'bool':
        s = '是' if str(v).lower() in ('true', '1', 'yes') else '否'
    elif fmt == 'mb':
        try:
            s = '%.1f MB' % float(v)
        except (TypeError, ValueError):
            s = '—'
    elif fmt == 'pct':
        try:
            s = '%.1f%%' % float(v)
        except (TypeError, ValueError):
            s = '—'
    elif fmt == 'uptime':
        s = fmt_uptime(v)
    elif fmt == 'service':
        s = {'Running': '运行中', 'Stopped': '已停止', 'NotFound': '未找到'}.get(str(v), str(v))
    elif fmt == 'online':
        s = '在线' if str(v).lower() in ('true', '1', 'yes') else '离线'
    elif fmt == 'json':
        s = K.plain(v)
    elif fmt == 'count':
        s = str(len(v)) if isinstance(v, (list, dict, tuple)) else str(v)
    else:
        s = str(v)
    if mask == 'email' and '@' in s:
        user, _, domain = s.partition('@')
        keep = user[:3] if len(user) > 3 else user[:1]
        s = keep + '***@' + domain
    elif mask == 'token' and len(s) > 4:
        s = s[:4] + '***'
    return s

def tone_of(v, fmt, mapping=None):
    if isinstance(mapping, dict):
        return int(mapping.get(K.plain(v), 0))
    fmt = str(fmt or '')
    if fmt == 'service':
        return 0 if str(v) == 'Running' else 2
    if fmt in ('bool', 'online'):
        return 0 if str(v).lower() in ('true', '1', 'yes') else 2
    return 0

def online_one(rule, ctx):
    if isinstance(rule, str):
        if '=' in rule:
            expr, want = rule.rsplit('=', 1)
            return K.plain(K.ctx_get(ctx, expr.strip())) == want.strip()
        return bool(K.ctx_get(ctx, rule.strip()))
    if not isinstance(rule, dict):
        return bool(rule)
    expr = rule.get('from') or rule.get('path') or ''
    v = K._resolve_value(expr, ctx)
    if 'allPath' in rule:
        arr = v if isinstance(v, list) else []
        p = rule['allPath']
        want = str(rule.get('equals', 'Running'))
        return bool(arr) and all((K.plain(K.dig(x, p)) == want for x in arr))
    if 'equals' in rule:
        return K.plain(v) == str(rule['equals'])
    if 'notEquals' in rule:
        return K.plain(v) != str(rule['notEquals'])
    if 'truthy' in rule:
        return bool(v) if rule['truthy'] else not bool(v)
    if 'notEmpty' in rule:
        return v not in (None, '', [], {})
    return bool(v)

def eval_online(cfg, ctx, errors):
    rule = cfg.get('online')
    if rule is None:
        return not errors
    if isinstance(rule, dict) and isinstance(rule.get('all'), list):
        return all((online_one(r, ctx) for r in rule['all']))
    if isinstance(rule, dict) and isinstance(rule.get('any'), list):
        return any((online_one(r, ctx) for r in rule['any']))
    if isinstance(rule, list):
        return all((online_one(r, ctx) for r in rule))
    return online_one(rule, ctx)

def build_fields(cfg, ctx, online=None):
    out = []
    for f in cfg.get('fields') or []:
        if not isinstance(f, dict) or f.get('show') is False:
            continue
        src = f.get('from') or f.get('path') or ''
        text = None
        if f.get('template') is not None:
            v = K.interp(f.get('template'), ctx)
            text = '—' if K._is_empty(v) else K.plain(v)
        elif isinstance(f.get('parts'), list):
            segs = []
            for part in f['parts']:
                if isinstance(part, dict):
                    if part.get('text') is not None:
                        pv = K.interp(part.get('text'), ctx)
                    elif part.get('template') is not None:
                        pv = K.interp(part.get('template'), ctx)
                    else:
                        pv = K._resolve_value(part.get('from', part.get('path', '')), ctx)
                    pv = format_value(pv, part.get('format'), part.get('mask'))
                    if part.get('unit') and pv not in ('', '—'):
                        pv = K.plain(pv) + str(part['unit'])
                else:
                    pv = K.interp(part, ctx) if isinstance(part, str) else part
                if pv not in (None, '', '—'):
                    segs.append(K.plain(pv))
                elif pv == '—':
                    segs.append('—')
            text = str(f.get('sep', ' ')).join(segs) or '—'
            v = text
        elif isinstance(src, str) and src.strip() == '@online':
            v = bool(online)
        else:
            v = K._resolve_value(src, ctx)
        fmt = f.get('format')
        tone = tone_of(v, fmt, f.get('tones'))
        bar = None
        if f.get('bar') is not None:
            b = f['bar']
            if b is True:
                bv = v
            elif isinstance(b, str):
                bv = K._resolve_value(b, ctx)
            else:
                bv = b
            try:
                bar = float(bv)
            except (TypeError, ValueError):
                bar = None
            th = f.get('threshold')
            if bar is not None and isinstance(th, dict):
                bad = th.get('bad')
                warn = th.get('warn')
                if bad is not None and bar >= float(bad):
                    tone = 2
                elif warn is not None and bar >= float(warn):
                    tone = 1
                else:
                    tone = 0
        if bar is None and isinstance(f.get('threshold'), dict):
            th = f['threshold']
            try:
                nv = float(v)
            except (TypeError, ValueError):
                nv = None
            if nv is not None:
                bad, warn = (th.get('bad'), th.get('warn'))
                if bad is not None and nv >= float(bad):
                    tone = 2
                elif warn is not None and nv >= float(warn):
                    tone = 1
                else:
                    tone = 0
        ind = f.get('indicator')
        if ind is None:
            ind = 'bar' if bar is not None else ''
        label = f.get('label')
        if isinstance(label, str) and '{{' in label:
            label = K.interp(label, ctx)
        unit = f.get('unit')
        if isinstance(unit, str) and '{{' in unit:
            unit = K.interp(unit, ctx)
        out.append({'label': str(label or src or '字段'), 'value': text if text is not None else format_value(v, fmt, f.get('mask')), 'tone': K._safe_tone(tone), 'unit': unit, 'bar': bar, 'indicator': ind, 'dot': bool(f.get('dot')), 'ringTrack': f.get('ringTrack', True), 'ringSize': f.get('ringSize', ''), 'headColor': f.get('headColor') is True, 'colorMode': str(f.get('colorMode') or 'gradient'), 'threshold': f.get('threshold')})
    return out

def _build_table_spec(t, ctx):
    if not isinstance(t, dict) or t.get('show') is False:
        return None
    arr = K._resolve_value(t.get('from', ''), ctx)
    if not isinstance(arr, list):
        arr = []
    columns = [c for c in t.get('columns') or [] if isinstance(c, dict) and c.get('show') is not False]
    out_cols, rows = ([], [])
    for c in columns:
        out_cols.append({'label': str(c.get('label') or c.get('path') or ''), 'num': bool(c.get('num')), 'dot': bool(c.get('dot')), 'width': str(c.get('width') or '')})
    for item in arr:
        cells = []
        for c in columns:
            v = K.ctx_get(item if isinstance(item, dict) else {}, K.interp(c.get('path', ''), ctx))
            fmt = c.get('format')
            cells.append({'value': format_value(v, fmt, c.get('mask')), 'tone': K._safe_tone(tone_of(v, fmt, c.get('tones')))})
        row = {'cells': cells}
        key_path = str(t.get('rowKey') or '')
        label_path = str(t.get('rowLabel') or key_path)
        if key_path:
            key_val = K.ctx_get(item if isinstance(item, dict) else {}, K.interp(key_path, ctx))
            row['key'] = format_value(key_val)
        if label_path:
            label_val = K.ctx_get(item if isinstance(item, dict) else {}, K.interp(label_path, ctx))
            row['label'] = format_value(label_val)
        rows.append(row)
    pct_col = None
    for i, c in enumerate(columns):
        if c.get('bar'):
            pct_col = i
            break
    if pct_col is not None:
        for row, item in zip(rows, arr):
            try:
                row['pct'] = float(K.ctx_get(item, columns[pct_col].get('path', '')) or 0)
            except (TypeError, ValueError):
                row['pct'] = 0
    return {'title': str(t.get('title') or ''), 'columns': out_cols, 'rows': rows, 'compact': bool(t.get('compact')), 'maxRows': t.get('maxRows')}

def build_tables(cfg, ctx):
    """按声明顺序构建多张表；未声明 tables 时回退到旧版单个 table。"""
    specs = cfg.get('tables')
    out = []
    if isinstance(specs, list):
        for t in specs:
            table = _build_table_spec(t, ctx)
            if table:
                out.append(table)
    else:
        table = _build_table_spec(cfg.get('table'), ctx)
        if table:
            out.append(table)
    return out

def build_table(cfg, ctx):
    """兼容旧调用：返回第一张表。"""
    tables = build_tables(cfg, ctx)
    return tables[0] if tables else None
# <<<END:S024>>>

# <<<SEGMENT:S026|6284-6290>>>
_COLLECT_WORKERS = max(4, min(8, os.cpu_count() or 4))
_collect_pool = ThreadPoolExecutor(max_workers=_COLLECT_WORKERS, thread_name_prefix='collect')
# <<<END:S026>>>

