# -*- coding: utf-8 -*-
"""L5 插件 / 主题仓库、版本更新、备份恢复。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401
from app.constants import http, re, urllib  # noqa: F401

# <<<SEGMENT:S016|3962-4425>>>
def _repo_registry_base(repo):
    """仓库地址归一化：仓库根地址自动补 registry/ 层，已指向 registry 的不重复追加。"""
    base = str(repo or '').strip().rstrip('/')
    if base and (not base.lower().endswith('/registry')):
        base += '/registry'
    return base

def _read_repo_file(path):
    try:
        with open(path, encoding='utf-8') as f:
            d = K.json.load(f)
        rs = d.get('repos', []) if isinstance(d, dict) else []
        return [str(x).strip().rstrip('/') for x in rs if str(x).strip()] if isinstance(rs, list) else []
    except Exception as exc:
        K._log_exc('_read_repo_file', exc)
        return []

def load_repos():
    """统一仓库列表；首次运行时自动合并旧的插件/主题仓库配置。
    P1-7 / B4：按 (mtime_ns, size) 缓存；save_repos() 写后主动失效。
    """
    sig = K._file_sig(K.REPOS_FILE)
    with K._cache_lock:
        cached_r = K.REPOS_CACHE.get('value')
        if sig is not None and K.REPOS_CACHE['key'] == sig and (cached_r is not None):
            return list(cached_r)
    if K.REPOS_FILE.exists():
        repos = _read_repo_file(K.REPOS_FILE)
    else:
        merged = []
        for u in _read_repo_file(K.LEGACY_PLUGIN_REPOS_FILE) + _read_repo_file(K.LEGACY_THEME_REPOS_FILE):
            if u not in merged:
                merged.append(u)
        if merged:
            save_repos(merged)
        repos = merged or list(DEFAULT_REPOS)
        sig = K._file_sig(K.REPOS_FILE)
    with K._cache_lock:
        K.REPOS_CACHE['key'] = sig
        K.REPOS_CACHE['value'] = list(repos)
    return list(repos)

def save_repos(repos):
    if not isinstance(repos, list):
        return (False, '仓库列表必须是数组')
    clean = []
    for x in repos:
        u = str(x).strip().rstrip('/')
        if not u:
            continue
        ok, why = K._repo_url_ok(u)
        if not ok:
            return (False, why)
        if u not in clean:
            clean.append(u)
    try:
        K.REPOS_FILE.parent.mkdir(parents=True, exist_ok=True)
        K._atomic_write_json(K.REPOS_FILE, {'repos': clean})
        K._invalidate_repos_cache()
        return (True, '已保存 %d 个仓库' % len(clean))
    except Exception as exc:
        K._log_exc('save_repos', exc)
        return (False, '保存失败: %s' % K._exc_code(exc))

def load_theme_repos():
    return load_repos()

def save_theme_repos(repos):
    return save_repos(repos)

def _host_allowed(url):
    """P1-5（B3）：默认拒绝私网/回环/IP 字面量；仅放行 allowedHosts 域名、
    已配置仓库域名，以及 queries.json 显式声明的本机服务端点；
    域名还须通过解析后 IP 校验（防 DNS rebinding 指向内网）。
    """
    try:
        pr = K.urllib.parse.urlparse(url)
        host = (pr.hostname or '').lower().rstrip('.')
        port = pr.port or (443 if pr.scheme.lower() == 'https' else 80)
    except Exception as exc:
        K._log_exc('_host_allowed', exc)
        return False
    if not host or pr.scheme.lower() not in ('http', 'https'):
        return False
    try:
        K.ipaddress.ip_address(host)
        return (host, port) in K._declared_local_endpoints()
    except ValueError:
        pass
    if host in ('localhost', 'localhost.localdomain'):
        return (host, port) in K._declared_local_endpoints()
    s = K.load_settings()
    allowed = {str(h).strip().lower().rstrip('.') for h in s.get('allowedHosts') or []}
    for repo in load_repos():
        try:
            rh = (K.urllib.parse.urlparse(str(repo)).hostname or '').lower().rstrip('.')
            if rh:
                allowed.add(rh)
        except Exception as exc:
            K._log_exc('_host_allowed', exc)
            pass
    if host not in allowed:
        return False
    ips = K._resolve_host_ips(host)
    if not ips:
        return False
    # 只校验实际会固定连接的那个 IP：_pinned_ip_for() 取 sorted(ips)[0]，
    # 白名单必须检查同一个 IP，否则「检查的」与「连接的」不一致。
    # 代理 fake-ip 环境常同时返回 IPv4 (198.18.x) 与 IPv6 (fc00::x) 地址，
    # 若用 any() 检查全部解析结果，未用于连接的 IPv6 也会误伤合法域名。
    if K._ip_is_internal(sorted(ips)[0]):
        return False
    return True

class _NoRedirect(urllib.request.HTTPRedirectHandler):

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def _proxy_map(proxy):
    """把 proxy 配置归一化为 urllib 的 proxies 字典；空值返回 None。"""
    if not proxy:
        return None
    if isinstance(proxy, str):
        p = proxy.strip()
        if not p:
            return None
        if '://' not in p:
            p = 'http://' + p
        if K.urllib.parse.urlsplit(p).scheme.lower() not in ('http', 'https'):
            raise ValueError('只支持 http/https 代理: ' + p)
        return {'http': p, 'https': p}
    if isinstance(proxy, dict):
        out = {}
        for k in ('http', 'https'):
            v = proxy.get(k)
            if not v:
                continue
            v = str(v).strip()
            if '://' not in v:
                v = 'http://' + v
            if K.urllib.parse.urlsplit(v).scheme.lower() not in ('http', 'https'):
                raise ValueError('只支持 http/https 代理: ' + v)
            out[k] = v
        return out or None
    raise ValueError('proxy 配置无效')

class _PinnedHTTPConnection(http.client.HTTPConnection):
    """P1-5/B3：固定连接到白名单阶段解析出的 IP，避免二次 DNS 解析被劫持。"""

    def __init__(self, host, port=None, pinned_ip=None, **kw):
        K.http.client.HTTPConnection.__init__(self, host, port, **kw)
        self._pinned_ip = pinned_ip

    def connect(self):
        self.sock = self._create_connection((self._pinned_ip or self.host, self.port), self.timeout, self.source_address)
        if self._tunnel_host:
            self._tunnel()

class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS 同样固定 IP；证书校验仍以原始 host 作为 server_hostname。"""

    def __init__(self, host, port=None, pinned_ip=None, **kw):
        K.http.client.HTTPSConnection.__init__(self, host, port, **kw)
        self._pinned_ip = pinned_ip

    def connect(self):
        self.sock = self._create_connection((self._pinned_ip or self.host, self.port), self.timeout, self.source_address)
        if self._tunnel_host:
            self._tunnel()
            server_hostname = self._tunnel_host
        else:
            server_hostname = self.host
        self.sock = self._context.wrap_socket(self.sock, server_hostname=server_hostname)

class _PinnedHTTPHandler(urllib.request.HTTPHandler):

    def __init__(self, pinned_ip):
        K.urllib.request.HTTPHandler.__init__(self)
        self.pinned_ip = pinned_ip

    def http_open(self, req):
        return self.do_open(_PinnedHTTPConnection, req, pinned_ip=self.pinned_ip)

class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):

    def __init__(self, pinned_ip):
        K.urllib.request.HTTPSHandler.__init__(self)
        self.pinned_ip = pinned_ip

    def https_open(self, req):
        return self.do_open(_PinnedHTTPSConnection, req, pinned_ip=self.pinned_ip)

def _open_checked(req, timeout, max_redirects=3, proxy=None):
    """打开 URL：每跳做主机白名单 + 解析后 IP 校验，并把连接固定到该 IP。
    proxy 只改变连接出口，不改变目标校验（含每一跳重定向）。
    """
    proxies = _proxy_map(proxy)
    url = req.full_url
    for _ in range(max_redirects + 1):
        if not _host_allowed(url):
            host = K.urllib.parse.urlparse(url).hostname or url
            raise ValueError('目标主机不在白名单: %s（到「看板配置 → 安全设置」的允许访问主机里添加 %s 后重试）' % (url, host))
        pinned = K._pinned_ip_for(url)
        handlers = [_NoRedirect()]
        if pinned:
            handlers += [_PinnedHTTPHandler(pinned), _PinnedHTTPSHandler(pinned)]
        if proxies:
            handlers.append(K.urllib.request.ProxyHandler(proxies))
        opener = K.urllib.request.build_opener(*handlers)
        try:
            return opener.open(req, timeout=timeout)
        except K.urllib.error.HTTPError as exc:
            if exc.code not in (301, 302, 303, 307, 308):
                raise
            loc = exc.headers.get('Location')
            if not loc:
                raise ValueError('重定向缺少 Location')
            url = K.urllib.parse.urljoin(url, loc)
            req = K.urllib.request.Request(url, headers=req.headers, method=req.get_method())
            continue
        except Exception as direct_exc:
            # IP 固定直连失败（超时/拒绝等）：目标可能需要系统代理。
            K._log_exc('update_direct_connect', direct_exc)
            # 回退一次「系统代理 + 无 IP 固定」的直连方式；每跳白名单校验不变。
            sys_proxies = K.urllib.request.getproxies() if not proxies else None
            if not sys_proxies:
                raise
            try:
                fb = K.urllib.request.build_opener(_NoRedirect(),
                                                   K.urllib.request.ProxyHandler(sys_proxies))
                return fb.open(req, timeout=timeout)
            except K.urllib.error.HTTPError:
                raise
            except Exception:
                K._log_exc('update_proxy_fallback', direct_exc)
                raise direct_exc
    raise ValueError('重定向次数过多')

def _http_get(url, timeout=12, max_bytes=2000000):
    if not isinstance(url, str) or not K.re.match('^https?://', url, K.re.I):
        raise ValueError('只支持 http/https 地址')
    req = K.urllib.request.Request(url, headers={'User-Agent': 'svc-dashboard/1.0'})
    with _open_checked(req, timeout) as r:
        data = r.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError('响应过大，已中止')
    return data

def _sha256(data):
    return K.hashlib.sha256(data).hexdigest()

def _version_gt(a, b):

    def key(v):
        return [(0, int(p)) if p.isdigit() else (1, p) for p in K.re.split('[.\\-]', str(v or ''))]
    return key(a) > key(b)

def catalog_entries():
    """汇总所有仓库插件，按 id 匹配本地安装状态；只下载清单，不上传本地配置。"""
    entries, errors = ([], [])
    local_by_id, local_by_file = ({}, {})
    for path in K.PLUGIN_DIR.glob('*.json'):
        try:
            with open(path, encoding='utf-8') as f:
                cfg = K.json.load(f)
            if isinstance(cfg, dict):
                local_by_file[path.name] = cfg
                local_by_id[str(cfg.get('id') or path.stem)] = cfg
        except Exception as exc:
            K._log_exc('catalog_entries', exc)
            pass
    for repo in load_repos():
        base = _repo_registry_base(repo)
        try:
            idx = K.json.loads(_http_get(base + '/index.json').decode('utf-8'))
        except Exception as exc:
            K._log_exc('catalog_entries', exc)
            errors.append(repo + '：' + K._exc_code(exc))
            continue
        items = idx.get('plugins', []) if isinstance(idx, dict) else idx
        if not isinstance(items, list):
            errors.append(repo + '：index.json 格式不正确')
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            fname = str(it.get('file') or '').strip()
            if fname and (not fname.lower().endswith('.json')):
                fname += '.json'
            fname = K.Path(fname).name
            if not fname.lower().endswith('.json'):
                continue
            pid = str(it.get('id') or fname[:-5]).strip()
            if not K.re.fullmatch('[A-Za-z0-9_-]{1,60}', pid):
                continue
            cur = local_by_id.get(pid) or local_by_file.get(fname) or {}
            ver = str(it.get('version') or '')
            curver = str(cur.get('version') or '') if cur else ''
            url = it.get('url') or base + '/' + fname
            url = str(url)
            if not url.startswith(('http://', 'https://')):
                url = base + '/' + url.lstrip('/')
            entries.append({'id': pid, 'file': fname, 'name': cur.get('name') or str(it.get('name') or pid), 'description': str(it.get('description') or ''), 'category': str(it.get('category') or ''), 'version': ver, 'remoteVersion': ver, 'sha256': str(it.get('sha256') or ''), 'url': url, 'repo': repo, 'installed': bool(cur), 'new': not cur, 'localFile': fname if cur else '', 'localVersion': curver or '未安装', 'hasUpdate': bool(cur and ver and _version_gt(ver, curver))})
    seen, out = (set(), [])
    for e in entries:
        if e['id'] in seen:
            continue
        seen.add(e['id'])
        out.append(e)
    return (out, errors)

def check_plugin_updates():
    entries, errors = catalog_entries()
    return {'updates': [e for e in entries if e['hasUpdate'] or e['new']], 'errors': errors}
USER_FIELD_KEYS = ('show', 'indicator', 'bar', 'unit', 'ringSize', 'ringTrack', 'headColor', 'threshold', 'format', 'colorMode', 'template', 'parts', 'sep')

def merge_plugin(local, upstream):
    """base=上次官方版，mine=本地，theirs=新版：用户改过的显示属性沿用，冲突记录待确认。"""
    base = local.get('_base') if isinstance(local.get('_base'), dict) else {}
    out = K.json.loads(K.json.dumps(upstream, ensure_ascii=False))
    conflicts = []
    if 'enabled' in local:
        out['enabled'] = local['enabled']
    if 'name' in local and local.get('name') != base.get('name'):
        out['name'] = local['name']
    if not isinstance(out.get('scope'), dict) and isinstance(local.get('scope'), dict):
        out['scope'] = K.copy.deepcopy(local['scope'])
    bs = base.get('steps') if isinstance(base.get('steps'), list) else []
    ls = local.get('steps') if isinstance(local.get('steps'), list) else []
    ts = out.get('steps') if isinstance(out.get('steps'), list) else []
    bmap = {s.get('id'): s for s in bs if isinstance(s, dict) and s.get('id')}
    lmap = {s.get('id'): s for s in ls if isinstance(s, dict) and s.get('id')}
    for s in ts:
        if not isinstance(s, dict):
            continue
        sid = s.get('id')
        l, b = (lmap.get(sid), bmap.get(sid))
        if l and b and ('cache' in l) and (l.get('cache') != b.get('cache')):
            s['cache'] = l['cache']
    bf = base.get('fields') if isinstance(base.get('fields'), list) else []
    lf = local.get('fields') if isinstance(local.get('fields'), list) else []
    tf = out.get('fields') if isinstance(out.get('fields'), list) else []
    bmap = {f.get('label'): f for f in bf if isinstance(f, dict) and f.get('label')}
    lmap = {f.get('label'): f for f in lf if isinstance(f, dict) and f.get('label')}
    for i, f in enumerate(tf):
        if not isinstance(f, dict):
            continue
        lab = f.get('label')
        l, b = (lmap.get(lab), bmap.get(lab))
        if not l or not b:
            continue
        for k in USER_FIELD_KEYS:
            lv, bv, tv = (l.get(k), b.get(k), f.get(k))
            if lv == bv:
                continue
            if tv == bv:
                f[k] = lv
            else:
                conflicts.append({'path': 'fields[%d].%s' % (i, k), 'index': i, 'key': k, 'label': lab, 'mine': lv, 'theirs': tv})
    return (out, conflicts)

def apply_plugin_update(file, url, version, sha256='', dry_run=False, resolutions=None, pid=''):
    stem = K.re.sub('\\.json$', '', str(file or ''), flags=K.re.I)
    if pid:
        for p in K.PLUGIN_DIR.glob('*.json'):
            try:
                with open(p, encoding='utf-8') as f:
                    cfg = K.json.load(f)
                if isinstance(cfg, dict) and str(cfg.get('id') or p.stem) == str(pid):
                    stem = p.stem
                    break
            except Exception as exc:
                K._log_exc('apply_plugin_update', exc)
                pass
    plugin_id = K.safe_plugin_id(pid or stem)
    if not plugin_id:
        return (False, '非法插件 ID', {}, [])
    path = K.PLUGIN_DIR / (plugin_id + '.json')
    try:
        raw = _http_get(url)
        upstream = K.json.loads(raw.decode('utf-8'))
        if not isinstance(upstream, dict):
            raise ValueError('上游配置不是 JSON 对象')
        if K._payload_capabilities(upstream) and (not K.load_settings().get(K.ALLOW_LOCAL_CAPABILITY_KEY, False)):
            raise ValueError('上游定义含受控能力步骤（命令/服务/文件/HTTP），出于安全已中止安装。请到「看板配置 → 安全设置」勾选「允许执行任意 PowerShell 等能力步骤（仅本机）」后重试')
        s = K.load_settings()
        sha = str(sha256 or '').strip().lower()
        if s.get('requireSha256') and (not sha):
            raise ValueError('已启用强制校验，缺少 sha256，已中止')
        if sha and _sha256(raw) != sha:
            raise ValueError('校验和不符，已中止')
        local = {}
        if path.exists():
            with open(path, encoding='utf-8') as f:
                loaded = K.json.load(f)
            local = loaded if isinstance(loaded, dict) else {}
        merged, conflicts = merge_plugin(local, upstream)
        if isinstance(resolutions, dict):
            for c in conflicts:
                r = resolutions.get(c['path'])
                if r is None:
                    continue
                if isinstance(r, dict):
                    choice = r.get('choice')
                    val = r.get('value')
                    if choice == 'mine':
                        val = c.get('mine')
                    elif choice == 'theirs':
                        val = c.get('theirs')
                    elif choice != 'custom':
                        continue
                elif r in ('mine', 'theirs'):
                    val = c.get(r)
                else:
                    continue
                try:
                    merged['fields'][c['index']][c['key']] = val
                except Exception as exc:
                    K._log_exc('apply_plugin_update', exc)
                    pass
        base_no_meta = {k: v for k, v in upstream.items() if k not in ('_default', '_base', '_previous', 'version', 'source', 'baseHash')}
        merged['_default'] = local.get('_default') if isinstance(local.get('_default'), dict) else K.json.loads(K.json.dumps(base_no_meta, ensure_ascii=False))
        merged['_base'] = base_no_meta
        merged['id'] = plugin_id
        merged['version'] = str(version or '')
        merged['source'] = str(url or '')
        merged['baseHash'] = _sha256(raw)
        if not isinstance(merged.get('scope'), dict):
            merged['scope'] = {'mode': 'single'}
        if dry_run:
            return (True, '预览完成', merged, conflicts)
        if local:
            prev = K.json.loads(K.json.dumps(local, ensure_ascii=False))
            prev.pop('_previous', None)
            merged['_previous'] = prev
        backup = K.backup_plugin(path) if path.exists() else None
        K._atomic_write_json(path, merged)
        K.propagate_template_cards(plugin_id)
        if local:
            msg = '已更新模板到 %s' % version + ('，原模板备份为 %s' % backup if backup else '')
        else:
            card_id = K.ensure_default_card(plugin_id, merged)
            msg = '已安装模板' + (('到 %s' % version) if version else '') + ('，已创建默认卡片' if card_id else '（默认卡片创建失败，请手动新建）')
        return (True, msg, merged, conflicts)
    except ValueError as exc:
        # ValueError 均为本函数主动抛出的受控文案，可安全透传给用户
        K._log_exc('apply_plugin_update', exc)
        return (False, K._exc_code(exc), {}, [])
    except Exception as exc:
        K._log_exc('apply_plugin_update', exc)
        return (False, '更新失败: %s' % K._exc_code(exc), {}, [])
# <<<END:S016>>>

# <<<SEGMENT:S018|4626-4859>>>
def theme_catalog_entries():
    entries, errors = ([], [])
    local = {}
    for rec in K._theme_source_records()[0]:
        if isinstance(rec.get('data'), dict):
            local[rec['id']] = rec['data']
    for repo in load_repos():
        base = _repo_registry_base(repo)
        try:
            idx = K.json.loads(_http_get(base + '/index.json').decode('utf-8'))
        except Exception as exc:
            K._log_exc('theme_catalog_entries', exc)
            errors.append(repo + '：' + K._exc_code(exc))
            continue
        items = idx.get('themes', []) if isinstance(idx, dict) else idx
        if not isinstance(items, list):
            errors.append(repo + '：index.json 格式不正确')
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            fname = K.Path(str(it.get('file') or '')).name
            if fname and (not fname.lower().endswith('.json')):
                fname += '.json'
            tid = str(it.get('id') or (fname[:-5] if fname.lower().endswith('.json') else fname)).strip()
            if not K.re.fullmatch('[A-Za-z0-9_-]{1,60}', tid):
                continue
            if not fname:
                fname = tid + '.json'
            cur = local.get(tid) or local.get(fname[:-5]) or {}
            ver = str(it.get('version') or '')
            curver = str(cur.get('version') or '')
            url = str(it.get('url') or base + '/' + fname)
            if not url.startswith(('http://', 'https://')):
                url = base + '/' + url.lstrip('/')
            entries.append({'id': tid, 'file': fname, 'name': str(it.get('name') or cur.get('name') or tid), 'description': str(it.get('description') or ''), 'version': ver, 'remoteVersion': ver, 'sha256': str(it.get('sha256') or ''), 'url': url, 'repo': repo, 'installed': bool(cur), 'new': not cur, 'localVersion': curver or '未安装', 'hasUpdate': bool(cur and ver and _version_gt(ver, curver))})
    seen, out = (set(), [])
    for e in entries:
        if e['id'] in seen:
            continue
        seen.add(e['id'])
        out.append(e)
    return (out, errors)

def check_theme_updates():
    entries, errors = theme_catalog_entries()
    return {'updates': [e for e in entries if e['hasUpdate'] or e['new']], 'errors': errors}
_MISSING = object()
_THEME_META_KEYS = {'_default', '_base', '_previous', 'default', 'vars', 'version', 'source', 'baseHash', 'id'}
_THEME_FIELD_LABELS = {'name': '名称', 'fontScale': '基础字号'}

def merge_theme(local, upstream):
    """按变量/字段做 base/local/remote 三方合并；冲突默认保留本地。"""
    base = local.get('_base') if isinstance(local.get('_base'), dict) else {}
    base_vars = base.get('vars') if isinstance(base.get('vars'), dict) else {}
    local_vars = local.get('vars') if isinstance(local.get('vars'), dict) else {}
    remote_vars = upstream.get('vars') if isinstance(upstream.get('vars'), dict) else {}
    out = K.copy.deepcopy(upstream)
    conflicts = []
    merged_vars = {}
    for k in sorted(set(base_vars) | set(local_vars) | set(remote_vars)):
        b, l, t = (base_vars.get(k, _MISSING), local_vars.get(k, _MISSING), remote_vars.get(k, _MISSING))
        if l == t:
            if l is not _MISSING:
                merged_vars[k] = l
        elif l == b:
            if t is not _MISSING:
                merged_vars[k] = t
        elif t == b:
            if l is not _MISSING:
                merged_vars[k] = l
        else:
            if l is not _MISSING:
                merged_vars[k] = l
            conflicts.append({'path': 'vars.' + k, 'scope': 'vars', 'key': k, 'label': k, 'mine': None if l is _MISSING else l, 'theirs': None if t is _MISSING else t, 'base': None if b is _MISSING else b})
    out['vars'] = merged_vars
    for k in sorted((set(base) | set(local)) - _THEME_META_KEYS):
        b, l, t = (base.get(k, _MISSING), local.get(k, _MISSING), upstream.get(k, _MISSING))
        if l == t:
            continue
        if l == b:
            if t is _MISSING:
                out.pop(k, None)
            else:
                out[k] = t
        elif t == b:
            if l is _MISSING:
                out.pop(k, None)
            else:
                out[k] = l
        else:
            if l is _MISSING:
                out.pop(k, None)
            else:
                out[k] = l
            conflicts.append({'path': k, 'scope': 'field', 'key': k, 'label': _THEME_FIELD_LABELS.get(k, k), 'mine': None if l is _MISSING else l, 'theirs': None if t is _MISSING else t, 'base': None if b is _MISSING else b})
    if local.get('default') is True:
        out['default'] = True
    else:
        out.pop('default', None)
    return (out, conflicts)

def _apply_theme_resolutions(merged, conflicts, resolutions):
    for c in conflicts:
        r = resolutions.get(c['path'])
        if r is None:
            continue
        if isinstance(r, dict):
            choice = r.get('choice')
            val = r.get('value')
            if choice == 'mine':
                val = c.get('mine')
            elif choice == 'theirs':
                val = c.get('theirs')
            elif choice != 'custom':
                continue
        elif r in ('mine', 'theirs'):
            val = c.get(r)
        else:
            continue
        if c.get('scope') == 'vars':
            if val is None:
                merged.setdefault('vars', {}).pop(c['key'], None)
            else:
                merged.setdefault('vars', {})[c['key']] = str(val)
        elif val is None:
            merged.pop(c['key'], None)
        else:
            merged[c['key']] = val

def _theme_plain(cfg):
    out = K.copy.deepcopy(cfg) if isinstance(cfg, dict) else {}
    for k in ('_default', '_base', '_previous', 'version', 'source', 'baseHash', 'id'):
        out.pop(k, None)
    return out

def apply_theme_update(tid, url, version, sha256='', dry_run=False, resolutions=None):
    tid = K.safe_theme_id(tid)
    if not tid:
        return (False, '非法主题标识', {}, [])
    try:
        raw = _http_get(url)
        upstream = K.json.loads(raw.decode('utf-8'))
        if not isinstance(upstream, dict):
            raise ValueError('上游主题不是 JSON 对象')
        if K._payload_capabilities(upstream) and (not K.load_settings().get(K.ALLOW_LOCAL_CAPABILITY_KEY, False)):
            raise ValueError('上游主题含受控能力步骤（命令/服务/文件/HTTP），出于安全已中止安装。请到「看板配置 → 安全设置」勾选「允许执行任意 PowerShell 等能力步骤（仅本机）」后重试')
        vars_ = K._clean_theme_vars(upstream.get('vars') or {})
        if vars_ is None:
            raise ValueError('上游主题的 vars 格式不正确')
        sha = str(sha256 or '').strip().lower()
        if sha and _sha256(raw) != sha:
            raise ValueError('校验和不符，已中止')
        path = K._theme_path(tid)
        local = K._read_theme_file(path) or {}
        merged, conflicts = merge_theme(local, upstream)
        if isinstance(resolutions, dict):
            _apply_theme_resolutions(merged, conflicts, resolutions)
        merged['vars'] = K._clean_theme_vars(merged.get('vars') or {}) or {}
        merged['_default'] = K.copy.deepcopy(local['_default']) if isinstance(local.get('_default'), dict) else K._theme_default_snapshot(upstream)
        merged['_base'] = _theme_plain(upstream)
        merged['version'] = str(version or upstream.get('version') or '')
        merged['source'] = str(url)
        merged['baseHash'] = _sha256(raw)
        if dry_run:
            return (True, '预览完成', merged, conflicts)
        if local:
            prev = K.copy.deepcopy(local)
            prev.pop('_previous', None)
            merged['_previous'] = prev
        K.THEME_DIR.mkdir(parents=True, exist_ok=True)
        backup = K.backup_theme(path) if path.exists() else None
        K._atomic_write_json(path, merged)
        msg = '已更新主题 %s 到 %s' % (tid, merged['version'] or '最新') + ('，原文件备份为 %s' % backup if backup else '（新主题）')
        return (True, msg, merged, conflicts)
    except ValueError as exc:
        # ValueError 均为本函数主动抛出的受控文案，可安全透传给用户
        K._log_exc('apply_theme_update', exc)
        return (False, K._exc_code(exc), {}, [])
    except Exception as exc:
        K._log_exc('apply_theme_update', exc)
        return (False, '更新失败: %s' % K._exc_code(exc), {}, [])

def restore_theme_previous(tid):
    tid = K.safe_theme_id(tid)
    if not tid:
        return (False, '非法主题标识')
    path = K._theme_path(tid)
    old = K._read_theme_file(path)
    if not old:
        return (False, '主题不存在')
    prev = old.get('_previous')
    if not isinstance(prev, dict):
        return (False, '没有可回滚的上次更新')
    out = K.copy.deepcopy(prev)
    out.pop('_previous', None)
    try:
        backup = K.backup_theme(path)
        K._atomic_write_json(path, out)
        return (True, '已回滚到上次更新前' + ('，原文件备份为 %s' % backup if backup else ''))
    except Exception as exc:
        K._log_exc('restore_theme_previous', exc)
        return (False, '回滚失败: %s' % K._exc_code(exc))
# <<<END:S018>>>

# <<<SEGMENT:S019|4860-5055>>>
def check_all_updates():
    pe, perr = catalog_entries()
    te, terr = theme_catalog_entries()
    return {'plugins': [e for e in pe if e.get('hasUpdate') or e.get('new')], 'themes': [e for e in te if e.get('hasUpdate') or e.get('new')], 'errors': list(perr or []) + list(terr or [])}
_BACKUP_RE = re.compile('^([A-Za-z0-9_-]+)\\.(deleted\\.)?(\\d{8}-\\d{6})\\.json$')

def _scan_backups(folder, kind):
    out = []
    if not folder.exists():
        return out
    for p in folder.glob('*.json'):
        m = _BACKUP_RE.match(p.name)
        if not m:
            continue
        try:
            data = K.json.loads(p.read_text(encoding='utf-8-sig'))
        except Exception as exc:
            K._log_exc('_scan_backups', exc)
            continue
        if not isinstance(data, dict):
            continue
        if kind == 'plugin' and (not any((k in data for k in ('steps', 'fields', 'enabled')))):
            continue
        if kind == 'theme' and 'vars' not in data:
            continue
        ts = m.group(3)
        try:
            when = K.time.strftime('%Y-%m-%d %H:%M:%S', K.time.strptime(ts, '%Y%m%d-%H%M%S'))
        except Exception as exc:
            K._log_exc('_scan_backups', exc)
            when = ts
        st = p.stat()
        out.append({'type': kind, 'name': p.name, 'target': m.group(1), 'deleted': bool(m.group(2)), 'time': when, 'size': st.st_size, 'mtime': st.st_mtime})
    out.sort(key=lambda x: x['mtime'], reverse=True)
    return out
_CARD_BACKUP_RE = re.compile('^([A-Za-z0-9_-]+)\\.(\\d{8}-\\d{6})(?:-(\\d+))?(\\.critical)?\\.json$')

def _scan_instance_backups():
    """备份页沿用 instances 分区显示卡片备份。"""
    out = []
    if not K.CARD_BACKUP_DIR.exists():
        return out
    for p in K.CARD_BACKUP_DIR.glob('*.json'):
        m = _CARD_BACKUP_RE.match(p.name)
        if not m:
            continue
        data = K._read_json_file(p)
        if not isinstance(data, dict) or not isinstance(data.get('baseDefinition'), dict):
            continue
        ts = m.group(2)
        try:
            when = K.time.strftime('%Y-%m-%d %H:%M:%S', K.time.strptime(ts, '%Y%m%d-%H%M%S'))
        except Exception as exc:
            K._log_exc('_scan_instance_backups', exc)
            when = ts
        st = p.stat()
        card_id = str(data.get('id') or m.group(1))
        out.append({'type': 'instance', 'name': p.name, 'target': card_id, 'label': str((data.get('cardSettings') or {}).get('label') or ''), 'pluginId': str((data.get('derivedFrom') or {}).get('templateId') or ''), 'critical': bool(m.group(4)), 'time': when, 'size': st.st_size, 'mtime': st.st_mtime})
    out.sort(key=lambda x: x['mtime'], reverse=True)
    return out

def list_backups():
    return {'plugins': _scan_backups(K.BACKUP_DIR, 'plugin'), 'instances': _scan_instance_backups(), 'themes': _scan_backups(K.THEME_BACKUP_DIR, 'theme')}

def cleanup_card_backups(critical=False):
    """一键清理卡片备份：普通/关键分开；关键备份需调用方二次确认。"""
    if not K.CARD_BACKUP_DIR.exists():
        return 0
    removed = 0
    for path in K.CARD_BACKUP_DIR.glob('*.json'):
        is_critical = path.name.endswith('.critical.json')
        if is_critical != bool(critical):
            continue
        try:
            path.unlink()
            removed += 1
        except Exception as exc:
            K._log_exc('cleanup_card_backups', exc)
            pass
    return removed

def restore_instance_backup(name):
    src = K.CARD_BACKUP_DIR / K.Path(str(name or '')).name
    if not src.exists():
        return (False, '卡片备份不存在')
    data = K._read_json_file(src)
    if not isinstance(data, dict) or not K.safe_card_id(data.get('id')):
        return (False, '卡片备份格式不正确')
    card = data
    old = K.load_card(card['id'])
    if old:
        K.backup_card(old)
    if not K.save_card(card, backup=False):
        return (False, '卡片恢复失败')
    with K._store_lock:
        s = K.load_settings()
        order = K.card_order(s)
        K._set_card_order(s, order if card['id'] in order else order + [card['id']])
        K._write_settings(s, backup=True)
    return (True, '已从备份恢复卡片 %s' % ((card.get('cardSettings') or {}).get('label') or card['id']))

def restore_backup(kind, name):
    if kind == 'instance':
        return restore_instance_backup(name)
    folder = K.BACKUP_DIR if kind == 'plugin' else K.THEME_BACKUP_DIR
    name = K.Path(str(name or '')).name
    src = folder / name
    if not src.exists():
        return (False, '备份不存在')
    m = _BACKUP_RE.match(name)
    if not m:
        return (False, '无法识别备份文件名')
    target_id = m.group(1)
    try:
        data = K.json.loads(src.read_text(encoding='utf-8-sig'))
    except Exception as exc:
        K._log_exc('restore_backup', exc)
        return (False, '备份读取失败: %s' % K._exc_code(exc))
    if not isinstance(data, dict):
        return (False, '备份内容不是 JSON 对象')
    if kind == 'plugin':
        pid = K.safe_plugin_id(target_id)
        if not pid:
            return (False, '备份对应的插件 ID 非法')
        target = K.PLUGIN_DIR / (pid + '.json')
        backup = K.backup_plugin(target) if target.exists() else None
    else:
        tid = K.safe_theme_id(target_id)
        if not tid:
            return (False, '备份对应的主题标识非法')
        target = K._theme_path(tid)
        backup = K.backup_theme(target) if target.exists() else None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        K._atomic_write_json(target, data)
        return (True, '已从备份恢复 %s' % target_id + ('，当前配置备份为 %s' % backup if backup else ''))
    except Exception as exc:
        K._log_exc('restore_backup', exc)
        return (False, '恢复失败: %s' % K._exc_code(exc))

def restore_entry(kind, action, ident='', backup_name=''):
    if kind not in ('plugin', 'theme', 'instance'):
        return (False, '未知类型')
    if action == 'backup':
        return restore_backup(kind, backup_name)
    if kind == 'instance':
        if action == 'default':
            return K.reset_instance_params(ident)[0:2]
        if action == 'restore':
            return K.restore_instance(ident)[0:2]
        return (False, '未知操作')
    if action == 'default':
        if kind == 'plugin':
            ok, msg, _ = K.restore_plugin_default(ident)
        else:
            ok, msg = K.restore_theme_default(ident)
        return (ok, msg)
    if action == 'previous':
        if kind == 'plugin':
            ok, msg, _ = K.restore_plugin_previous(ident)
        else:
            ok, msg = restore_theme_previous(ident)
        return (ok, msg)
    return (False, '未知操作')
# <<<END:S019>>>

# 内置默认仓库：取自当前 config/repositories.json 的唯一仓库地址。
# config 目录被删后仅重建框架文件，load_repos() 在仓库文件缺失分支返回该默认值，
# 不调用 save_repos()、不落盘、不污染 config；用户增删仍由 save_repos() 正常持久化。
DEFAULT_REPOS = ['https://raw.githubusercontent.com/Tamwai/svc-dashboard/main']
# 打开配置页面时轻量刷新一次仓库列表：进程内只触发一次，仅失效内存缓存并重新读取，
# 不写盘、不联网、不新增请求、不触发 scheme 生成。
_REPO_OPEN_REFRESH = {'done': False}

