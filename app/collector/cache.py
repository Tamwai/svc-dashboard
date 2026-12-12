# -*- coding: utf-8 -*-
"""L5 cached() TTL + LRU 缓存与渲染优化。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401

# <<<SEGMENT:S007|733-1004>>>
CACHE_MAX_ENTRIES = 256
SETTINGS_CACHE = {'key': None, 'value': None}
REPOS_CACHE = {'key': None, 'value': None}
RENDER_CACHE = {'key': None, 'value': None}
RENDER_CACHE_MAX = 8

def _file_sig(p):
    """文件版本签名：(mtime_ns, size)；不存在返回 None。"""
    try:
        st = K.Path(p).stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None

def _invalidate_settings_cache():
    """写 settings.json / repositories.json 后主动失效，避免同纳秒写导致陈旧。"""
    SETTINGS_CACHE['key'] = None

def _invalidate_repos_cache():
    REPOS_CACHE['key'] = None

def _invalidate_render_cache():
    RENDER_CACHE['key'] = None
    RENDER_CACHE['value'] = None

def _render_cache_key():
    """页面缓存 key 绑定：配置文件签名 + 配置版本 + 主题 + 语言（任一变化即失效）。"""
    try:
        cfg_ver = K.load_settings().get('configVersion')
    except Exception as exc:
        K._log_exc('_render_cache_key', exc)
        cfg_ver = None
    parts = [('settings', _file_sig(K.SETTINGS_FILE)), ('settings_cfg_version', cfg_ver), ('langs', tuple(K.SUPPORTED_LANGUAGES), K.DEFAULT_LANGUAGE)]
    for base in (K.THEME_DIR, K.I18N_DIR):
        try:
            files = sorted(base.rglob('*.json')) if base.exists() else []
        except OSError:
            files = []
        for p in files:
            try:
                rel = str(p.relative_to(K.ROOT))
            except ValueError:
                # 冻结模式下只读资源（i18n）在解包目录，不在 ROOT 下；用相对 base 的路径
                rel = str(p.relative_to(base))
            parts.append((rel, _file_sig(p)))
    return tuple(parts)

def _declared_local_endpoints():
    """显式放行端点 = 内置本机端点 ∪ queries.json 声明的 http 查询端点
    ∪ 卡片/插件 vars 里显式填写的 http(s) 地址。

    变量占位符 {{vars.key}} 会先用卡片 vars（含 overlay 的 vars/xxx 键）的
    实际值替换，再做解析；因此界面上把 baseUrl 从 127.0.0.1 改成网关地址后，
    无需手动加白名单即可放行。按 queries/cards/plugins 的文件签名缓存。
    """
    cfg = K.ROOT / 'config'
    p = cfg / 'queries.json'
    def _card_files(base):
        try:
            return sorted(base.rglob('*.json')) if base.exists() else []
        except Exception as exc:
            K._log_exc('_declared_local_endpoints.card_files', exc)
            return []
    card_files = _card_files(cfg / 'cards') + _card_files(cfg / 'plugins')
    stamp_parts = []
    for f in [p] + card_files:
        try:
            st = f.stat()
            stamp_parts.append((str(f), st.st_mtime_ns, st.st_size))
        except Exception as exc:
            K._log_exc('_declared_local_endpoints.stamp', exc)
    stamp = tuple(stamp_parts) if stamp_parts else None
    if stamp is not None and K._DECLARED_EPS_CACHE['mtime'] == stamp:
        cached = set(K._DECLARED_EPS_CACHE['value'])
        if not cached:
            cached = set(K.LOCAL_DATA_ENDPOINTS)
            K._DECLARED_EPS_CACHE['value'] = frozenset(cached)
        return frozenset(cached)
    eps = set(K.LOCAL_DATA_ENDPOINTS)
    var_sets = []
    for f in card_files:
        try:
            d = K.json.loads(f.read_text(encoding='utf-8'))
        except Exception as exc:
            K._log_exc('_declared_local_endpoints.read_card', exc)
            continue
        if not isinstance(d, dict):
            continue
        merged = {}
        for src in (d.get('baseDefinition'), d.get('_base'), d.get('_default'), d):
            if isinstance(src, dict) and isinstance(src.get('vars'), dict):
                merged.update(src['vars'])
        ov = d.get('overlay')
        if isinstance(ov, dict):
            for k, v in ov.items():
                if str(k).startswith('vars/'):
                    merged[str(k)[5:]] = v
        if merged:
            var_sets.append(merged)
    def _add_url(raw):
        if not isinstance(raw, str):
            return
        s = raw.strip()
        if not s.lower().startswith(('http://', 'https://')):
            return
        try:
            pr = K.urllib.parse.urlparse(s)
            h = (pr.hostname or '').lower().rstrip('.')
            if h:
                eps.add((h, pr.port or (443 if pr.scheme.lower() == 'https' else 80)))
        except Exception as exc:
            K._log_exc('_declared_local_endpoints.add_url', exc)
    # vars 里直接填写的 http(s) 地址（如 shellclash.baseUrl）
    for vs in var_sets:
        for v in vs.values():
            if isinstance(v, str):
                _add_url(v)
            elif isinstance(v, list):
                for x in v:
                    _add_url(x)
    # queries.json 里的 URL 模板：用 vars 实际值替换后再解析
    try:
        if p is not None:
            d = K.json.loads(p.read_text(encoding='utf-8'))
            items = d if isinstance(d, list) else d.get('queries') or []
            if isinstance(items, dict):
                items = list(items.values())
            for x in items:
                if not isinstance(x, dict) or str(x.get('type') or 'http').lower() != 'http':
                    continue
                u = x.get('url') or x.get('target') or ''
                for raw in u if isinstance(u, list) else [u]:
                    if not isinstance(raw, str):
                        continue
                    for vs in [{}] + var_sets:
                        s = raw
                        for k, v in vs.items():
                            s = s.replace('{{vars.' + str(k) + '}}', str(v))
                        s = K.re.sub('\\{\\{.*?\\}\\}', '', s)
                        _add_url(s)
    except Exception as exc:
        K._log_exc('_declared_local_endpoints', exc)
    K._DECLARED_EPS_CACHE['mtime'] = stamp
    K._DECLARED_EPS_CACHE['value'] = frozenset(eps)
    return frozenset(eps)

def _resolve_host_ips(host):
    """解析域名为 IP 集合（带 30s 缓存）；解析失败返回空集合（保守拒绝）。"""
    ent = K._DNS_CACHE.get(host)
    if ent and K.time.monotonic() - ent[0] < K._DNS_TTL:
        return ent[1]
    try:
        infos = K.socket.getaddrinfo(host, None, proto=K.socket.IPPROTO_TCP)
        ips = {i[4][0] for i in infos}
    except Exception as exc:
        K._log_exc('_resolve_host_ips', exc)
        ips = set()
    K._DNS_CACHE[host] = (K.time.monotonic(), ips)
    return ips

def _ip_is_internal(raw):
    try:
        q = K.ipaddress.ip_address(raw)
    except ValueError:
        return True
    # RFC 2544 基准测试保留段 198.18.0.0/15：Python ipaddress 判为 private，
    # 但该段不可路由到任何真实内网设备；国内 DNS / 代理 fake-ip 常把公网域名
    # 解析到此段（如 ipinfo.io、api.ipify.org）。放行这段避免误伤 allowedHosts
    # 里的合法域名，其余内网/回环/链路本地判定完全不变。
    if q.version == 4 and q in K.ipaddress.ip_network('198.18.0.0/15'):
        return False
    return bool(q.is_private or q.is_loopback or q.is_link_local or q.is_reserved or q.is_multicast or q.is_unspecified)

def _pinned_ip_for(url):
    """固定连接 IP：域名解析一次并固定到该 IP，避免二次解析被 DNS rebinding 劫持。"""
    try:
        h = (K.urllib.parse.urlparse(url).hostname or '').lower().rstrip('.')
    except Exception as exc:
        K._log_exc('_pinned_ip_for', exc)
        return None
    if not h:
        return None
    try:
        K.ipaddress.ip_address(h)
        return None
    except ValueError:
        pass
    ips = _resolve_host_ips(h)
    return sorted(ips)[0] if ips else None

def _repo_url_ok(u):
    """P1-5（B3）：仓库地址必须是 http/https、含有效 host、无内嵌凭据、不指向本机/私网。"""
    try:
        p = K.urllib.parse.urlparse(u)
    except Exception as exc:
        K._log_exc('_repo_url_ok', exc)
        return (False, '仓库地址格式不正确')
    host = (p.hostname or '').lower().rstrip('.')
    if p.scheme.lower() not in ('http', 'https') or not host:
        return (False, '仓库地址必须是 http/https 且含有效主机名')
    if p.username or p.password:
        return (False, '仓库地址不允许内嵌用户名或密码')
    try:
        K.ipaddress.ip_address(host)
        return (False, '仓库地址不允许使用 IP 字面量')
    except ValueError:
        pass
    if host in ('localhost', 'localhost.localdomain'):
        return (False, '仓库地址不允许指向本机')
    return (True, '')

def _update_source_allowed(url):
    """P1-5（B3）更新来源权限分离：更新下载源只允许已声明仓库 / allowedHosts 域名，
    禁止本机端点、IP 字面量与任意私网地址作为插件/主题更新来源。
    """
    if not url:
        return (True, '')
    if not isinstance(url, str) or not K.re.match('^https?://', url, K.re.I):
        return (False, '更新地址必须是 http/https')
    try:
        host = (K.urllib.parse.urlparse(url).hostname or '').lower().rstrip('.')
    except Exception as exc:
        K._log_exc('_update_source_allowed', exc)
        return (False, '更新地址格式不正确')
    s = K.load_settings()
    allowed = {str(h).strip().lower().rstrip('.') for h in s.get('allowedHosts') or []}
    for repo in K.load_repos():
        try:
            rh = (K.urllib.parse.urlparse(str(repo)).hostname or '').lower().rstrip('.')
            if rh:
                allowed.add(rh)
        except Exception as exc:
            K._log_exc('_update_source_allowed', exc)
            pass
    if not host or host not in allowed:
        return (False, '更新来源不在已声明仓库/允许主机白名单: ' + host)
    if not K._host_allowed(url):
        return (False, '更新来源未通过主机校验: ' + host)
    return (True, '')

def _post_rate_allow(ip):
    """POST 全局滑动窗口限流：窗口内超过上限则拒绝。"""
    now = K.time.time()
    with K._POST_RATE_LOCK:
        hits = K._POST_RATE_HITS.setdefault(ip, [])
        while hits and now - hits[0] > K.POST_RATE_WINDOW:
            hits.pop(0)
        if len(hits) >= K.POST_RATE_MAX:
            return False
        hits.append(now)
        if len(K._POST_RATE_HITS) > 1024:
            for key, val in list(K._POST_RATE_HITS.items()):
                if not val or now - val[-1] > K.POST_RATE_WINDOW:
                    K._POST_RATE_HITS.pop(key, None)
        return True

def _refresh_allow():
    """强制刷新冷却：返回 (是否允许, 需等待秒数)。"""
    global _REFRESH_LAST
    now = K.time.monotonic()
    with K._REFRESH_LOCK:
        wait = K.REFRESH_COOLDOWN - (now - K._REFRESH_LAST)
        if wait > 0:
            return (False, wait)
        _REFRESH_LAST = now
        return (True, 0.0)

def _auth_rate_allow(ip):
    """返回 (是否允许继续尝试, 需等待秒数)。"""
    now = K.time.time()
    with K._AUTH_FAIL_LOCK:
        rec = K._AUTH_FAILURES.get(ip)
        if not rec:
            return (True, 0.0)
        if rec['locked_until'] > now:
            return (False, rec['locked_until'] - now)
        if rec['times'] and now - rec['times'][-1] < K.AUTH_FAIL_MIN_INTERVAL:
            return (False, K.AUTH_FAIL_MIN_INTERVAL - (now - rec['times'][-1]))
        return (True, 0.0)

def _auth_note(ip, ok):
    now = K.time.time()
    with K._AUTH_FAIL_LOCK:
        rec = K._AUTH_FAILURES.setdefault(ip, {'times': [], 'locked_until': 0.0})
        if ok:
            rec['times'].clear()
            rec['locked_until'] = 0.0
            return
        times = [t for t in rec['times'] if now - t < K.AUTH_FAIL_WINDOW]
        times.append(now)
        rec['times'] = times
        K.LOGGER.info('auth failure ip=%s count=%d', ip, len(times))
        if len(times) >= K.AUTH_FAIL_MAX:
            rec['locked_until'] = now + K.AUTH_LOCK_SECONDS
            K.LOGGER.warning('auth locked ip=%s fails=%d seconds=%d', ip, len(times), K.AUTH_LOCK_SECONDS)
_SETTINGS_TYPES = {'defaultWidth': int, 'masonryMinColWidth': int, 'lanAccess': bool, 'requireToken': bool, 'allowedHosts': list, 'requireSha256': bool, 'allowRemotePluginEdits': bool, 'allowLocalArbitraryCommands': bool, 'allowLanRestart': bool, 'tray': bool, 'instanceOrder': list, 'port': int}

def _validate_settings_patch(patch):
    """P2-11：配置补丁类型校验；返回错误文案，空串表示通过。"""
    for key, value in patch.items():
        expected = _SETTINGS_TYPES.get(key)
        if expected is None:
            continue
        if expected is bool:
            if type(value) is not bool:
                return '「%s」必须是布尔值 true/false，不接受字符串' % key
        elif expected is int:
            if type(value) is not int:
                return '「%s」必须是整数' % key
            if key == 'port' and not (1 <= value <= 65535):
                return '「port」必须在 1-65535 之间'
        elif expected is list:
            if not isinstance(value, list):
                return '「%s」必须是数组，不接受字符串' % key
            if key in ('allowedHosts', 'instanceOrder') and (not all((isinstance(x, str) for x in value))):
                return '「%s」数组元素必须是字符串' % key
    return ''
# <<<END:S007>>>

