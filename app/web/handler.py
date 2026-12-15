# -*- coding: utf-8 -*-
"""L7 Handler：do_GET / do_POST / do_OPTIONS、51 类路由、全部准入方法。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401
from app.constants import BaseHTTPRequestHandler  # noqa: F401

# <<<SEGMENT:S032|11232-11991>>>
class Handler(BaseHTTPRequestHandler):

    def _client_ip(self):
        return self.client_address[0] if self.client_address else ''

    def _is_local(self):
        return self._client_ip() in ('127.0.0.1', '::1', 'localhost')

    def _cookie(self, name):
        """P0-4 B3：写入端 quote、读取端 unquote 对称。"""
        raw = self.headers.get('Cookie', '') or ''
        for part in raw.split(';'):
            if '=' in part:
                k, v = part.split('=', 1)
                if k.strip() == name:
                    return K.urllib.parse.unquote(v.strip())
        return ''

    def _client_id(self):
        """仅接受显式 clientId；无 clientId 的 curl/脚本按匿名只读处理。"""
        cid = (self.headers.get('X-Client-Id') or '').strip()
        if cid and K.re.fullmatch('[A-Za-z0-9_-]{6,64}', cid):
            return (cid, False)
        cid = self._cookie('svc_client')
        if cid and K.re.fullmatch('[A-Za-z0-9_-]{6,64}', cid):
            return (cid, False)
        return ('', False)

    def _client_label(self):
        ua = self.headers.get('User-Agent', '') or ''
        browser = '浏览器'
        for token in ('Edg', 'Chrome', 'Firefox', 'Safari'):
            if token in ua:
                browser = {'Edg': 'Edge'}.get(token, token)
                break
        osname = 'Windows' if 'Windows' in ua else 'macOS' if 'Mac OS' in ua or 'Macintosh' in ua else 'Linux' if 'Linux' in ua else '未知系统'
        return '%s / %s' % (browser, osname)

    def _scheme_context(self, max_width=None):
        cid, is_new = self._client_id()
        if not cid:
            schemes = K.list_schemes()
            scheme = next((s for s in schemes if s.get('name') == '默认'), None)
            if scheme is None and schemes:
                scheme = schemes[0]
            if scheme is None:
                scheme = {'id': 'default', 'name': '默认', 'clientId': '', 'clientLabel': '匿名', 'theme': str(K.load_theme_config().get('default') or 'ink'), 'mode': 'tidy', 'align': False, 'cardLayout': {}, 'version': 1, 'createdAt': K._now(), 'updatedAt': K._now()}
            return ('', False, K.present_scheme(scheme, max_width=max_width, persist=False))
        scheme = K.ensure_client_scheme(cid, self._client_label())
        scheme = K.present_scheme(scheme, max_width=max_width)
        return (cid, is_new, scheme)

    def _require_client(self):
        """匿名请求只读：方案写操作必须携带浏览器 clientId。"""
        cid, _ = self._client_id()
        if not cid:
            self._json({'ok': False, 'error': '匿名请求只读，缺少浏览器 clientId'})
            return None
        return cid

    def _credential_match(self, supplied):
        """P0-4：只接受明文访问密码，与存档加盐/旧哈希比对。

        取消「提交值 == 存档哈希」分支，消除 pass-the-hash；
        旧 64 位 sha256 哈希仍可校验，成功后自动升级为 PBKDF2 格式并落盘。
        """
        s = str(supplied or '')
        if not s:
            return False
        stored = str(K.load_settings().get('accessTokenHash') or '')
        if not stored:
            return False
        if K.hmac.compare_digest(s, stored):
            K.LOGGER.info('auth rejected pass-the-hash ip=%s', self._client_ip())
            return False
        if stored.startswith(K.PBKDF2_PREFIX):
            ok = K._verify_password(s, stored)
        elif K.LEGACY_HASH_RE.fullmatch(stored):
            ok = K.hmac.compare_digest(K.hashlib.sha256(s.encode('utf-8')).hexdigest(), stored)
            if ok:
                self._upgrade_legacy_hash(s)
        else:
            K.LOGGER.warning('auth unknown stored hash format')
            ok = False
        return ok

    def _upgrade_legacy_hash(self, password):
        """旧哈希登录成功后原地升级：只替换 accessTokenHash，不动其他配置键。"""
        try:
            with K._store_lock:
                s = K.load_settings()
                s['accessTokenHash'] = K._hash_password(password)
                K._write_settings(s, backup=True)
            K.LOGGER.info('legacy password hash auto-upgraded ip=%s', self._client_ip())
        except Exception as exc:
            K._log_exc('_upgrade_legacy_hash', exc)
            K.LOGGER.exception('legacy password hash auto-upgrade failed')

    def _is_https(self):
        headers = getattr(self, 'headers', None) or {}
        xfp = (headers.get('X-Forwarded-Proto') or '').split(',')[0].strip().lower()
        return xfp == 'https' or callable(getattr(getattr(self, 'request', None), 'cipher', None))

    def _auth_ok(self):
        """本机放行；局域网需 lanAccess 开启，凭据仅走 X-Access-Token 或登录态 Cookie。"""
        s = K.load_settings()
        if self._is_local():
            return True
        if not s.get('lanAccess'):
            return False
        if not s.get('requireToken'):
            return True
        if K._session_valid(self._cookie('svc_token')):
            return True
        supplied = self.headers.get('X-Access-Token', '')
        if not supplied:
            return False
        return bool(self._credential_match(supplied))

    def _token_ok(self, supplied):
        """单独校验传入的访问密码（登录接口用）；本机始终放行。"""
        if self._is_local():
            return True
        ip = self._client_ip()
        allowed, wait = K._auth_rate_allow(ip)
        if not allowed:
            K.LOGGER.warning('auth rate-limited ip=%s wait=%.1f', ip, wait)
            return False
        ok = bool(self._credential_match(supplied))
        K._auth_note(ip, ok)
        return ok

    def _need_login(self):
        s = K.load_settings()
        return not self._is_local() and bool(s.get('lanAccess')) and bool(s.get('requireToken'))

    def _token_cookie(self, supplied=None):
        """P0-4：签发独立会话凭据，HttpOnly；HTTPS 下加 Secure。

        Cookie 不再携带访问密码或其哈希，配合 _credential_match 消除 pass-the-hash。
        """
        parts = ['svc_token=%s' % K.urllib.parse.quote(K._new_session(), safe=''), 'Path=/', 'Max-Age=%d' % K.SESSION_TTL, 'SameSite=Lax', 'HttpOnly']
        if self._is_https():
            parts.append('Secure')
        return '; '.join(parts)

    def _redirect(self, location, extra_headers=None):
        body = b''
        self.send_response(302)
        self.send_header('Location', location)
        self.send_header('Content-Length', '0')
        self.send_header('Cache-Control', 'no-store')
        for k, v in extra_headers or []:
            self.send_header(k, v)
        self.end_headers()

    def _deny(self):
        body = K._json_dumps({'ok': False, 'msg': '未授权访问', 'error': '未授权访问'}).encode('utf-8')
        self.send_response(403)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Vary', 'Origin')
        self.end_headers()
        self.wfile.write(body)

    def _send(self, body, ctype, headers=None, status=200):
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Vary', 'Origin')
        origin = (self.headers.get('Origin') or '').strip()
        if origin and self._origin_ok():
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Access-Control-Allow-Credentials', 'true')
        for key, value in headers or []:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, status=200):
        if isinstance(obj, dict) and obj.get('ok') is False:
            if not obj.get('msg') and obj.get('error'):
                obj = dict(obj)
                obj['msg'] = obj['error']
        try:
            body = K._json_dumps(obj).encode('utf-8')
        except (TypeError, ValueError):
            K.LOGGER.exception('json response serialization failed')
            body = K._json_dumps({'ok': False, 'error': '响应序列化失败'}).encode('utf-8')
        self._send(body, 'application/json; charset=utf-8', status=status)

    def _req_lang(self):
        qs = K.urllib.parse.parse_qs(K.urllib.parse.urlparse(self.path).query)
        raw = (qs.get('lang') or [self.headers.get('X-Svc-Lang') or ''])[0]
        return K.resolve_language(raw)

    def _host_tuple(self):
        """解析 Host 头为 (host, port)，用于同源判定。"""
        raw = (self.headers.get('Host') or '').strip().lower()
        port = None
        if raw.startswith('[') and ']' in raw:
            host = raw[1:raw.index(']')]
            rest = raw[raw.index(']') + 1:]
            if rest.startswith(':'):
                try:
                    port = int(rest[1:])
                except ValueError:
                    port = None
        elif ':' in raw:
            host, _, tail = raw.rpartition(':')
            try:
                port = int(tail)
            except ValueError:
                host, port = (raw, None)
        else:
            host = raw
        return (host, port)

    def _origin_ok(self):
        """P0-2：写请求若带 Origin/Referer，必须与 Host 严格同源；无来源时放行非浏览器客户端。"""
        host, hport = self._host_tuple()
        target = (self.headers.get('Origin') or '').strip() or (self.headers.get('Referer') or '').strip()
        if not target:
            return True
        if target.lower() == 'null' or not host:
            return False
        try:
            u = K.urllib.parse.urlparse(target)
            oh = (u.hostname or '').lower()
            if (u.scheme or '').lower() not in ('http', 'https') or not oh:
                return False
            if oh != host:
                return False
            op = u.port if u.port is not None else 443 if u.scheme == 'https' else 80
            hp = hport if hport is not None else 443 if (self.headers.get('X-Forwarded-Proto') or '').lower() == 'https' else 80
            return op == hp
        except Exception as exc:
            K._log_exc('_origin_ok', exc)
            return False

    def do_OPTIONS(self):
        """P0-2：仅同源预检放行；跨源预检不返回任何 Allow-* 头，浏览器据此拦截跨源写。"""
        origin = (self.headers.get('Origin') or '').strip()
        if not origin or not self._origin_ok():
            self.send_response(403)
            self.send_header('Content-Length', '0')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            return
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', origin)
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Access-Token, X-Client-Id, X-Svc-Lang, X-Svc-CSRF, X-Svc-Confirm')
        self.send_header('Access-Control-Allow-Credentials', 'true')
        self.send_header('Access-Control-Max-Age', '600')
        self.send_header('Content-Length', '0')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()

    def _csrf_value(self):
        cur = self._cookie('svc_csrf')
        if cur and K.re.fullmatch('[A-Za-z0-9_-]{16,128}', cur):
            return cur
        return K.secrets.token_urlsafe(24)

    def _csrf_cookie(self):
        return 'svc_csrf=%s; Path=/; Max-Age=2592000; SameSite=Lax' % self._csrf_value()

    def _csrf_ok(self):
        cookie = self._cookie('svc_csrf') or ''
        head = self.headers.get('X-Svc-CSRF') or ''
        return bool(cookie) and bool(head) and K.hmac.compare_digest(cookie, head)

    def _local_capability_allowed(self):
        return bool(K.load_settings().get(K.ALLOW_LOCAL_CAPABILITY_KEY, False))

    def _write_guard(self, path, data):
        """P0-2/P0-3 单一净化入口：do_POST 解析 body 后、分派前统一调用一次。

        覆盖下方全部写接口（含新增分支），避免「新增接口漏配」（S8）：
          1) 跨源写防护（Origin/Referer 与 Host 同源）；
          2) 浏览器来源（带 Origin/Referer）要求 CSRF token 双提交校验；
          3) 本机写接口取消无条件免认证：浏览器要求 clientId + CSRF，
             非浏览器脚本要求 clientId + 显式确认头 X-Svc-Confirm；
          4) 能力白名单（按步骤类型，与路径无关，file 步骤已纳入）；
          5) 远程来源禁止更新/恢复类间接写入。
        返回 None 放行，返回字符串则拒绝。
        """
        if not self._origin_ok():
            return '跨源写入被拒绝（Origin/Referer 与 Host 不同源）'
        if path != '/api/auth/verify':
            cid, _ = self._client_id()
            if not cid:
                return '写操作缺少有效的浏览器 clientId'
            browser_like = bool((self.headers.get('Origin') or '').strip() or (self.headers.get('Referer') or '').strip())
            if browser_like:
                if not self._csrf_ok():
                    return '缺少有效的 CSRF token（请刷新页面后重试）'
            elif (self.headers.get('X-Svc-Confirm') or '').strip() != '1':
                return '非浏览器写操作缺少显式确认头 X-Svc-Confirm'
        if not self._is_local() and path in K.REMOTE_ALWAYS_DENY_PATHS:
            return '远程来源禁止该写入操作（更新/恢复链路）'
        caps = K._payload_capabilities(data)
        if caps:
            names = '/'.join(sorted(caps))
            if not self._is_local():
                return '远程来源禁止写入含 %s 步骤的定义' % names
            if not self._local_capability_allowed():
                return '写入含 %s 的可执行步骤，需在本机开启「允许执行任意 PowerShell 等能力步骤」' % names
        return None

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path == '/login':
            if not self._is_local() and (not K.load_settings().get('lanAccess')):
                self._send(K.render_denied_html('仅本机可访问', '当前看板已关闭局域网访问，只接受来自本机的请求。\n如需从其他设备访问，请在本机的「看板配置 → 常规 → 安全设置」里开启「允许局域网访问」。').encode('utf-8'), 'text/html; charset=utf-8')
                return
            self._send(K.render_login_html().encode('utf-8'), 'text/html; charset=utf-8', headers=[('Set-Cookie', self._csrf_cookie())])
            return
        if not self._auth_ok():
            if not path.startswith('/api/'):
                if self._need_login():
                    self._send(K.render_login_html().encode('utf-8'), 'text/html; charset=utf-8', headers=[('Set-Cookie', self._csrf_cookie())])
                else:
                    s = K.load_settings()
                    title = '仅本机可访问' if not s.get('lanAccess') else '访问受限'
                    detail = '当前看板已关闭局域网访问，只接受来自本机的请求。\n如需从其他设备访问，请在本机的「看板配置 → 常规 → 安全设置」里开启「允许局域网访问」。'
                    self._send(K.render_denied_html(title, detail).encode('utf-8'), 'text/html; charset=utf-8')
                return
            self._deny()
            return
        if path == '/api/status':
            self._json({'appVersion': K.APP_VERSION, 'plugins': K.get_status(lang=self._req_lang()), 'ts': K.time.time()})
        elif path == '/api/app/update-check':
            self._json(K.app_check_update())
        elif path == '/api/plugins':
            self._json({'plugins': K.list_plugin_configs(self._req_lang()), 'steps': list(K.STEP_TYPES), 'refreshMs': K.load_settings().get('refreshMs', 15000)})
        elif path == '/api/repos':
            if not K._REPO_OPEN_REFRESH['done']:
                K._REPO_OPEN_REFRESH['done'] = True
                K.REPOS_CACHE['key'] = None
            self._json({'repos': K.load_repos()})
        elif path == '/api/plugin/updates':
            self._json(K.check_plugin_updates())
        elif path == '/api/plugin/catalog':
            items, errors = K.catalog_entries()
            self._json({'plugins': items, 'errors': errors})
        elif path == '/api/themes':
            self._json(K.theme_payload(self._req_lang()))
        elif path == '/api/theme/repos':
            self._json({'repos': K.load_theme_repos()})
        elif path == '/api/theme/catalog':
            items, errors = K.theme_catalog_entries()
            self._json({'themes': items, 'errors': errors})
        elif path == '/api/theme/updates':
            self._json(K.check_theme_updates())
        elif path == '/api/updates':
            self._json(K.check_all_updates())
        elif path == '/api/backups':
            self._json(K.list_backups())
        elif path == '/api/queries':
            self._json({'queries': K.list_queries_public()})
        elif path == '/api/queries/orphans':
            items = K.list_orphan_private_queries()
            self._json({'ok': True, 'queries': items, 'count': len(items)})
        elif path == '/api/i18n':
            self._json({'languages': list(K.SUPPORTED_LANGUAGES), 'default': K.DEFAULT_LANGUAGE, 'messages': {lang: K.load_ui_messages(lang) for lang in K.SUPPORTED_LANGUAGES}, 'uiCandidates': {lang: [{'layout': x['layout'], 'name': x['path'].name} for x in K.ui_language_candidates(lang)] for lang in K.SUPPORTED_LANGUAGES}, 'resources': K.language_catalog()})
        elif path == '/plugin-guide':
            try:
                body = (K.PLUGIN_DIR / 'README.md').read_text(encoding='utf-8')
            except Exception as exc:
                K._log_exc('do_GET', exc)
                body = '插件开发指南读取失败: %s' % K._exc_code(exc)
            self._send(body.encode('utf-8'), 'text/plain; charset=utf-8')
        elif path == '/api/settings':
            s = K.load_settings()
            qs = K.urllib.parse.parse_qs(K.urllib.parse.urlparse(self.path).query)
            try:
                width = int(float((qs.get('w') or ['0'])[0]))
            except (TypeError, ValueError):
                width = 0
            max_width = max(180, width - 40) if width else None
            cid, is_new, scheme = self._scheme_context(max_width=max_width)
            schemes = K.list_schemes()
            schemes = [scheme if str(x.get('id')) == str(scheme.get('id')) else x for x in schemes]
            payload = {'defaultWidth': s.get('defaultWidth', 360), 'masonryMinColWidth': s.get('masonryMinColWidth', 280), 'cardLayout': K.copy.deepcopy(scheme.get('cardLayout') or {}), 'profiles': K.scheme_profiles(schemes), 'schemes': [K.scheme_public(x) for x in schemes], 'scheme': K.scheme_public(scheme), 'clientId': cid, 'instanceOrder': K.card_order(s), 'pluginGroupOrder': K.template_order(s), 'lanAccess': bool(s.get('lanAccess')), 'requireToken': bool(s.get('requireToken')), 'hasPassword': bool(s.get('accessTokenHash')), 'allowedReadPaths': s.get('allowedReadPaths') or [], 'allowedHosts': s.get('allowedHosts') or [], 'requireSha256': bool(s.get('requireSha256')), 'allowRemotePluginEdits': bool(s.get('allowRemotePluginEdits')), 'allowLocalArbitraryCommands': bool(s.get(K.ALLOW_LOCAL_CAPABILITY_KEY)), 'allowLanRestart': bool(s.get('allowLanRestart')), 'port': int(s.get('port') or 8765), 'appVersion': str(K.APP_VERSION), 'isLocal': self._is_local()}
            headers = []
            if is_new:
                headers.append(('Set-Cookie', 'svc_client=%s; Path=/; Max-Age=31536000; SameSite=Lax' % cid))
            self._send(K.json.dumps(payload, ensure_ascii=False).encode('utf-8'), 'application/json; charset=utf-8', headers=headers)
        elif path == '/api/card':
            qs = K.urllib.parse.parse_qs(K.urllib.parse.urlparse(self.path).query)
            detail = K.get_card_detail((qs.get('id') or [''])[0])
            if not detail:
                self._json({'ok': False, 'error': '卡片不存在'})
            else:
                self._json({'ok': True, 'card': detail})
        else:
            self._send(K.render_html(), 'text/html; charset=utf-8', headers=[('Set-Cookie', self._csrf_cookie())])

    def do_POST(self):
        path = self.path.split('?', 1)[0]
        if path == '/login':
            try:
                length = min(int(self.headers.get('Content-Length', 0)), 4096)
                fields = K.urllib.parse.parse_qs(self.rfile.read(length).decode('utf-8'))
                supplied = (fields.get('password') or fields.get('token') or [''])[0]
            except Exception as exc:
                K._log_exc('do_POST', exc)
                supplied = ''
            if self._token_ok(supplied):
                self._redirect('/', [('Set-Cookie', self._token_cookie(supplied)), ('Set-Cookie', self._csrf_cookie())])
            else:
                self._send(K.render_login_html('密码不正确或尝试过于频繁，请稍后重试').encode('utf-8'), 'text/html; charset=utf-8')
            return
        if not self._auth_ok():
            self._deny()
            return
        if not K._post_rate_allow(self.client_address[0] if self.client_address else '?'):
            self._json({'ok': False, 'error': '请求过于频繁，请稍后重试'}, status=429)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except (TypeError, ValueError):
            self._json({'ok': False, 'error': 'Content-Length 无效'})
            return
        if length < 0 or length > 2000000:
            self._json({'ok': False, 'error': '请求体长度非法或过大'})
            return
        try:
            body = self.rfile.read(length) if length > 0 else b''
            data = K.json.loads(body.decode('utf-8')) if body else {}
        except Exception as exc:
            K._log_exc('do_POST', exc)
            K.LOGGER.exception('request body parse failed')
            self._json({'ok': False, 'error': '请求解析失败'})
            return
        guard_error = self._write_guard(path, data)
        if guard_error:
            self._json({'ok': False, 'error': guard_error})
            return
        if not self._is_local() and isinstance(data, dict) and any((k in data for k in K.SECURITY_SETTING_KEYS)):
            self._json({'ok': False, 'error': '安全设置只能在本机修改'})
            return
        if path == '/api/auth/verify':
            supplied = str((data.get('password') if isinstance(data, dict) else '') or '')
            if not supplied and isinstance(data, dict):
                supplied = str(data.get('token') or '')
            if self._token_ok(supplied):
                self._send(K._json_dumps({'ok': True}).encode('utf-8'), 'application/json; charset=utf-8', headers=[('Set-Cookie', self._token_cookie(supplied)), ('Set-Cookie', self._csrf_cookie())])
            else:
                self._json({'ok': False, 'error': '密码不正确'})
        elif path == '/api/service/restart':
            # 前端置灰只是展示层；权限判定必须落在后端，且每次实时读设置。
            import os as _os, sys as _sys, time as _time, threading as _threading, subprocess as _subprocess
            s = K.load_settings()
            if not self._is_local() and not (bool(s.get('lanAccess', False)) and bool(s.get('allowLanRestart', False))):
                self._json({'ok': False, 'error': '非本机重启需同时开启「允许局域网访问」与「允许局域网/手机端重启服务」'}, status=403)
                return
            # 远程重启必须携带访问密码（_token_ok 本机恒真；远程走限速+凭据校验）。
            _pd = data if isinstance(data, dict) else {}
            if not self._token_ok(str(_pd.get('password') or _pd.get('token') or '')):
                self._json({'ok': False, 'error': '访问密码不正确'}, status=403)
                return
            # 重启专属限流：同一 IP 每分钟最多 2 次（继承 _post_rate_allow 之外的独立计数）
            try:
                _cls = self.__class__
                _rate = getattr(_cls, '_restart_rate', None)
                if _rate is None:
                    _rate = {}
                    setattr(_cls, '_restart_rate', _rate)
                _ip = self.client_address[0] if self.client_address else '?'
                _now = _time.time()
                _hits = [t for t in _rate.get(_ip, []) if _now - t < 60]
                if len(_hits) >= 2:
                    self._json({'ok': False, 'error': '重启请求过于频繁，请稍后再试'}, status=429)
                    return
                _hits.append(_now)
                _rate[_ip] = _hits
            except Exception as exc:
                K._log_exc('restart_rate', exc)
            # 全局重启锁：并发重复触发 409，防止重启风暴
            try:
                _cls = self.__class__
                if getattr(_cls, '_restart_inflight', False):
                    self._json({'ok': False, 'error': '已有重启任务进行中'}, status=409)
                    return
                setattr(_cls, '_restart_inflight', True)
            except Exception as exc:
                K._log_exc('restart_inflight', exc)
            # 先响应再退出，避免请求随旧进程一起断掉
            self._json({'ok': True, 'restarting': True})
            try:
                self.wfile.flush()
            except Exception as exc:
                K._log_exc('restart_flush', exc)

            def _do_restart():
                try:
                    _pid = _os.getpid()
                    _port = int(s.get('port') or 8777)
                    _flags = 0
                    if _os.name == 'nt':
                        # CREATE_NO_WINDOW（而非 DETACHED_PROCESS）：helper 自带隐形控制台，
                        # 其后所有控制台探测子进程（tasklist/netstat/wmic/powershell）继承之，
                        # 不再每次探测弹黑窗；CREATE_NEW_PROCESS_GROUP 保留进程组隔离。
                        _flags = 0x08000000 | 0x00000200
                    _dn = open(_os.devnull, 'r+b')
                    # 改过端口才让新进程自动弹出浏览器（界面改端口→点重启→新地址页）；
                    # 普通重启（端口未变）与更新重启维持静默，不打扰。
                    _os.environ['SVC_OPEN_BROWSER'] = '1' if bool(_pd.get('openBrowser')) else '0'
                    if getattr(_sys, 'frozen', False):
                        # 冻结模式：编排线程先释放端口再拉起新 exe（详见
                        # _frozen_relaunch_orchestrate；含 explorer/安全网兜底）。
                        _froot = _os.path.dirname(_os.path.abspath(_sys.executable))
                        import threading as _threading_r
                        _threading_r.Thread(
                            target=K._frozen_relaunch_orchestrate,
                            args=('127.0.0.1', _port, _sys.executable, None, self.server),
                            daemon=False).start()
                        return
                    from app import constants as _const
                    _root = str(_const.ROOT)
                    _helper = _os.path.join(_root, 'scripts', 'restart_service.py')
                    _cmd = [_sys.executable, _helper,
                            '--wait-pid', str(_pid),
                            '--port', str(_port),
                            '--cwd', _root,
                            '--launch', 'start-secure.bat',
                            '--timeout', '60',
                            '--max-retry', '2']
                    _subprocess.Popen(_cmd, cwd=_root, stdin=_dn, stdout=_dn, stderr=_dn,
                                      creationflags=_flags, close_fds=True)
                    _time.sleep(1.0)
                except Exception as exc:
                    K._log_exc('restart_helper_spawn', exc)
                # 进程退出后由 detached helper 等待端口释放并重新执行完整启动链
                _os._exit(0)

            _threading.Thread(target=_do_restart, daemon=True).start()
        elif path == '/api/service/stop':
            # 停止服务：权限与重启一致（本机直停；远程需双开关+访问密码）。
            import os as _os2, threading as _threading2, time as _time2
            s2 = K.load_settings()
            if not self._is_local() and not (bool(s2.get('lanAccess', False)) and bool(s2.get('allowLanRestart', False))):
                self._json({'ok': False, 'error': '非本机停止需同时开启「允许局域网访问」与「允许局域网/手机端重启服务」'}, status=403)
                return
            _pd2 = data if isinstance(data, dict) else {}
            if not self._token_ok(str(_pd2.get('password') or _pd2.get('token') or '')):
                self._json({'ok': False, 'error': '访问密码不正确'}, status=403)
                return
            # 先响应再退出，避免响应随进程一起消失
            self._json({'ok': True, 'stopping': True})
            try:
                self.wfile.flush()
            except Exception as exc:
                K._log_exc('stop_flush', exc)

            def _do_stop():
                try:
                    _time2.sleep(0.6)
                except Exception as exc:
                    K._log_exc('stop_sleep', exc)
                _os2._exit(0)

            _threading2.Thread(target=_do_stop, daemon=True).start()
        elif path == '/api/app/update-apply':
            # 与重启一致的权限模型：本机直更；远程需局域网访问+允许重启+访问密码
            s3 = K.load_settings()
            if not self._is_local() and not (bool(s3.get('lanAccess', False)) and bool(s3.get('allowLanRestart', False))):
                self._json({'ok': False, 'error': '远程更新需同时开启「允许局域网访问」与「允许局域网/手机端重启服务」'}, status=403)
                return
            _pd3 = data if isinstance(data, dict) else {}
            if not self._token_ok(str(_pd3.get('password') or _pd3.get('token') or '')):
                self._json({'ok': False, 'error': '访问密码不正确'}, status=403)
                return
            info = K.app_check_update(force=True)
            if not info.get('available'):
                self._json({'ok': False, 'error': info.get('msg') or '当前已是最新版本'})
                return
            if not getattr(K.sys, 'frozen', False):
                self._json({'ok': False, 'error': '源码运行模式请用 git pull 更新'})
                return
            self._json({'ok': True, 'updating': True, 'version': info.get('latest')})
            try:
                self.wfile.flush()
            except Exception as exc:
                K._log_exc('update_flush', exc)

            def _do_update():
                K.app_apply_update(info, self.server)

            import threading as _threading_u
            _threading_u.Thread(target=_do_update, daemon=True).start()
        elif path == '/api/token/reset':
            if not self._is_local():
                self._json({'ok': False, 'error': '重置访问密码只能在本机操作'})
                return
            password = K.reset_access_password()
            self._json({'ok': True, 'password': password, 'msg': '已生成新密码，旧密码立即失效'})
        elif path == '/api/token/set':
            if not self._is_local():
                self._json({'ok': False, 'error': '访问密码只能在本机修改'})
                return
            ok, msg = K.set_access_password(data.get('password') if isinstance(data, dict) else '')
            if ok:
                self._json({'ok': True, 'msg': msg})
            else:
                self._json({'ok': False, 'error': msg, 'msg': msg})
        elif path == '/api/refresh':
            allowed, wait = K._refresh_allow()
            if not allowed:
                self._json({'ok': False, 'error': '刷新过于频繁，请稍后重试', 'retryAfter': round(wait, 2)}, status=429)
                return
            self._json({'ok': True, 'plugins': K.get_status(force=True, lang=self._req_lang()), 'ts': K.time.time()})
        elif path == '/api/plugin/save':
            ok, msg, pid = K.save_plugin_config(data.get('file') or data.get('id'), data.get('config', {}))
            if ok:
                K.invalidate_status()
            self._json({'ok': ok, 'msg': msg, 'file': pid, 'id': pid})
        elif path == '/api/instance/save':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/instance/create':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/instance/toggle':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/instance/delete':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/instance/restore':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/instance/reset-params':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/instance/reset-layout':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/instance/order':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/plugin/delete':
            ok, msg, pid = K.delete_plugin_config(data.get('file') or data.get('id'))
            if ok:
                K.invalidate_status()
            self._json({'ok': ok, 'msg': msg, 'file': pid, 'id': pid})
        elif path == '/api/plugin/restore-default':
            ok, msg, pid = K.restore_plugin_default(data.get('file') or data.get('id'))
            if ok:
                K.invalidate_status()
            self._json({'ok': ok, 'msg': msg, 'file': pid, 'id': pid})
        elif path == '/api/repos':
            if data.get('action') == 'remove':
                ok, msg = K.save_repos([u for u in K.load_repos() if u != str(data.get('url', '')).strip().rstrip('/')])
            elif data.get('action') == 'add':
                ok, msg = K.save_repos(K.load_repos() + [str(data.get('url', ''))])
            else:
                ok, msg = (False, '未知操作')
            self._json({'ok': ok, 'msg': msg, 'repos': K.load_repos()})
        elif path == '/api/plugin/update':
            src_ok, src_msg = K._update_source_allowed(data.get('url'))
            if not src_ok:
                self._json({'ok': False, 'msg': src_msg, 'conflicts': [], 'merged': None})
            else:
                ok, msg, merged, conflicts = K.apply_plugin_update(data.get('file'), data.get('url'), data.get('version'), data.get('sha256', ''), data.get('dryRun') is True, data.get('resolutions'), data.get('id', ''))
                if ok and data.get('dryRun') is not True:
                    K.invalidate_status()
                self._json({'ok': ok, 'msg': msg, 'conflicts': conflicts, 'merged': merged if data.get('dryRun') is True else None})
        elif path == '/api/theme/save':
            ok, msg = K.save_theme_config(data.get('id'), data.get('config', {}))
            resp = {'ok': ok, 'msg': msg}
            resp.update(K.theme_payload(self._req_lang()))
            self._json(resp)
        elif path == '/api/theme/restore':
            ok, msg = K.restore_theme_default(data.get('id'))
            resp = {'ok': ok, 'msg': msg}
            resp.update(K.theme_payload(self._req_lang()))
            self._json(resp)
        elif path == '/api/theme/repos':
            if data.get('action') == 'remove':
                ok, msg = K.save_theme_repos([u for u in K.load_theme_repos() if u != str(data.get('url', '')).strip().rstrip('/')])
            elif data.get('action') == 'add':
                ok, msg = K.save_theme_repos(K.load_theme_repos() + [str(data.get('url', ''))])
            else:
                ok, msg = (False, '未知操作')
            self._json({'ok': ok, 'msg': msg, 'repos': K.load_theme_repos()})
        elif path == '/api/theme/update':
            src_ok, src_msg = K._update_source_allowed(data.get('url'))
            if not src_ok:
                resp = {'ok': False, 'msg': src_msg, 'conflicts': [], 'merged': None}
                resp.update(K.theme_payload(self._req_lang()))
                self._json(resp)
            else:
                ok, msg, merged, conflicts = K.apply_theme_update(data.get('id'), data.get('url'), data.get('version'), data.get('sha256', ''), data.get('dryRun') is True, data.get('resolutions'))
                resp = {'ok': ok, 'msg': msg, 'conflicts': conflicts, 'merged': merged if data.get('dryRun') is True else None}
                if ok and data.get('dryRun') is not True:
                    resp.update(K.theme_payload(self._req_lang()))
                self._json(resp)
        elif path == '/api/restore':
            ok, msg = K.restore_entry(data.get('type'), data.get('action'), data.get('id') or data.get('file') or '', data.get('backup') or data.get('name') or '')
            self._json({'ok': ok, 'msg': msg})
        elif path == '/api/scheme/save':
            if not self._require_client():
                return
            ok, msg, scheme = K.update_scheme(data.get('schemeId'), data.get('version'), data.get('patches'), data.get('theme'), data.get('mode'), data.get('align'))
            resp = {'ok': ok, 'msg': msg}
            if scheme:
                resp['scheme'] = K.scheme_public(scheme)
                resp['version'] = int(scheme.get('version') or 1)
                resp['conflict'] = not ok
            if ok:
                schemes = K.list_schemes()
                resp['schemes'] = [K.scheme_public(x) for x in schemes]
                resp['profiles'] = K.scheme_profiles(schemes)
            self._json(resp)
        elif path == '/api/scheme/create':
            cid = self._require_client()
            if not cid:
                return
            scheme = K.create_scheme(cid, self._client_label(), name=data.get('name'), copy_of=data.get('copyOf'), theme=data.get('theme') or 'ink', mode=data.get('mode') or 'tidy', align=data.get('align') is True, card_layout=data.get('cardLayout'))
            schemes = K.list_schemes()
            self._json({'ok': True, 'msg': '方案已创建', 'scheme': K.scheme_public(scheme), 'schemes': [K.scheme_public(x) for x in schemes], 'profiles': K.scheme_profiles(schemes)})
        elif path == '/api/card/save':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/card/copy':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/card/save-as-template':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/query/copy-private':
            ok, msg, qid = K.copy_private_query(data.get('cardId'), data.get('queryId'))
            self._json({'ok': ok, 'msg': msg, 'queryId': qid})
        elif path == '/api/query/save':
            payload = data.get('query') if isinstance(data.get('query'), dict) else data
            ok, msg, q = K.save_query(data.get('queryId') or data.get('id'), payload)
            self._json({'ok': ok, 'msg': msg, 'query': q})
        elif path == '/api/query/delete':
            ok, msg = K.delete_query(data.get('queryId'))
            self._json({'ok': ok, 'msg': msg})
        elif path == '/api/query/cleanup-orphans':
            ok, msg, removed, backup = K.cleanup_orphan_private_queries(data.get('queryIds') or data.get('ids'))
            self._json({'ok': ok, 'msg': msg, 'removed': removed, 'backup': backup})
        elif path == '/api/backup/cleanup':
            scope = str(data.get('scope') or 'ordinary')
            if scope in K.BACKUP_SCOPE_DIRS:
                bdir, bpat = K.BACKUP_SCOPE_DIRS[scope]
                removed = K._prune_backups(bdir, bpat, force=True)
            else:
                removed = K.cleanup_card_backups(critical=scope == 'critical')
            self._json({'ok': True, 'msg': '已清理 %d 份%s备份' % (removed, '关键' if scope == 'critical' else '普通'), 'removed': removed})
        elif path == '/api/card/merge/preview':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/card/merge':
            self._json(K.card_action(K.CARD_ACTION_PATHS[path], data))
        elif path == '/api/scheme/rename':
            if not self._require_client():
                return
            ok, msg, scheme = K.rename_scheme(data.get('schemeId'), data.get('name'))
            resp = {'ok': ok, 'msg': msg}
            if scheme:
                resp['scheme'] = K.scheme_public(scheme)
            if ok:
                schemes = K.list_schemes()
                resp['schemes'] = [K.scheme_public(x) for x in schemes]
                resp['profiles'] = K.scheme_profiles(schemes)
            self._json(resp)
        elif path == '/api/scheme/delete':
            if not self._require_client():
                return
            ok, msg, scheme = K.delete_scheme(data.get('schemeId'))
            resp = {'ok': ok, 'msg': msg}
            if ok:
                schemes = K.list_schemes()
                resp['schemes'] = [K.scheme_public(x) for x in schemes]
                resp['profiles'] = K.scheme_profiles(schemes)
                resp['deletedId'] = (scheme or {}).get('id')
            self._json(resp)
        elif path == '/api/scheme/restore':
            if not self._require_client():
                return
            ok, msg, scheme = K.restore_scheme_default(data.get('schemeId'))
            resp = {'ok': ok, 'msg': msg}
            if scheme:
                resp['scheme'] = K.scheme_public(scheme)
            if ok:
                schemes = K.list_schemes()
                resp['schemes'] = [K.scheme_public(x) for x in schemes]
                resp['profiles'] = K.scheme_profiles(schemes)
            self._json(resp)
        elif path == '/api/settings':
            ok, msg = K.save_settings(data)
            if ok:
                K.invalidate_status()
            self._json({'ok': ok, 'msg': msg})
        else:
            self._json({'ok': False, 'error': '未知接口'})

    def log_message(self, fmt, *args):
        """P0-4 / P2-11：恢复访问日志并落盘，不再静默吞掉。"""
        try:
            msg = fmt % args if args else str(fmt)
            K.LOGGER.info('%s %s %s', self._client_ip(), getattr(self, 'command', ''), msg)
        except Exception as exc:
            K._log_exc('log_message', exc)
            K.LOGGER.exception('log_message failed')

_APP_UPDATE_MANIFEST = 'release.json'
_APP_UPDATE_DL_SUFFIX = ('github.com', 'githubusercontent.com')
_APP_UPDATE_CACHE = None


def _ver_tuple(v):
    """版本号转可比较元组；解析失败按 0 处理。"""
    try:
        return tuple(int(x) for x in str(v).strip().lstrip('vV ').split('.'))
    except Exception as exc:
        K._log_exc('ver_tuple', exc)
        return (0,)


def app_check_update(force=False):
    """读取仓库 release.json 与 APP_VERSION 比对。60 秒缓存，force 跳过。"""
    out = {'ok': False, 'current': str(K.APP_VERSION), 'latest': '', 'available': False,
           'url': '', 'sha256': '', 'notes': '', 'frozen': bool(getattr(K.sys, 'frozen', False))}
    now = K.time.time()
    if not force:
        cached = globals().get('_APP_UPDATE_CACHE')
        if cached and now - cached.get('ts', 0) < 60:
            return cached.get('data') or out
    try:
        base = str((K.DEFAULT_REPOS or [''])[0]).rstrip('/')
        man = K.json.loads(K._http_get(base + '/' + _APP_UPDATE_MANIFEST).decode('utf-8'))
        latest = str(man.get('version') or '').strip()
        out['ok'] = True
        out['latest'] = latest
        out['url'] = str(man.get('url') or '')
        out['sha256'] = str(man.get('sha256') or '')
        out['notes'] = str(man.get('notes') or '')
        out['available'] = bool(latest and _ver_tuple(latest) > _ver_tuple(K.APP_VERSION))
        out['msg'] = ('发现新版本 v%s' % latest) if out['available'] else ('已是最新版本 v%s' % K.APP_VERSION)
    except Exception as exc:
        out['msg'] = '检查更新失败: %s' % K._exc_code(exc)
        K._log_exc('app_check_update', exc)
    globals()['_APP_UPDATE_CACHE'] = {'ts': now, 'data': out}
    return out


def _update_dl_host_ok(url):
    """更新下载仅允许 GitHub 域（含 release 资产重定向目标）。"""
    try:
        host = (K.urllib.parse.urlparse(url).hostname or '').lower().rstrip('.')
    except Exception as exc:
        K._log_exc('update_dl_host_ok', exc)
        return False
    return any(host == d or host.endswith('.' + d) for d in _APP_UPDATE_DL_SUFFIX)


def app_apply_update(info, server=None):
    """下载新 exe → sha256 校验 → 旧 exe 改名 .old（回滚备份）→ 落新 exe → 分离重启。"""
    try:
        url = str(info.get('url') or '')
        sha = str(info.get('sha256') or '').strip().lower()
        if not url or not _update_dl_host_ok(url):
            K.LOGGER.warning('app update: url not allowed: %s', url)
            return
        req = K.urllib.request.Request(url, headers={'User-Agent': 'svc-dashboard-updater'})
        with K.urllib.request.urlopen(req, timeout=180) as resp:
            final = resp.geturl()
            if not _update_dl_host_ok(final):
                K.LOGGER.warning('app update: redirect host not allowed: %s', final)
                return
            data = resp.read()
        if len(data) < 1024 * 1024:
            K.LOGGER.warning('app update: download too small (%d bytes), abort', len(data))
            return
        if sha and K.hashlib.sha256(data).hexdigest() != sha:
            K.LOGGER.warning('app update: sha256 mismatch, abort')
            return
        # 先停止 HTTP 服务器，释放端口，避免新 exe 启动时端口被占用
        if server is not None:
            try:
                server.shutdown()
            except Exception as exc:
                K._log_exc('update_server_shutdown', exc)

        exe = K.sys.executable
        old = exe + '.old'
        try:
            if K.os.path.exists(old):
                K.os.remove(old)
        except Exception as exc:
            K._log_exc('app_update_rm_old', exc)
        K.os.replace(exe, old)
        tmp = exe + '.new'
        with open(tmp, 'wb') as f:
            f.write(data)
        K.os.replace(tmp, exe)
        K.LOGGER.info('app update applied: v%s (%d bytes)', info.get('latest'), len(data))
        # 编排线程（非 daemon）：拉起新 exe，轮询版本切到位后结束旧进程。
        import threading as _threading_u2
        _t = _threading_u2.Thread(
            target=K._frozen_relaunch_orchestrate,
            args=(str(K.load_settings().get('host') or '127.0.0.1'),
                  int(K.load_settings().get('port') or 8777),
                  exe, str(info.get('latest') or ''), None))
        _t.start()
    except Exception as exc:
        K._log_exc('app_apply_update', exc)
        try:
            exe = K.sys.executable
            if not K.os.path.exists(exe) and K.os.path.exists(exe + '.old'):
                K.os.replace(exe + '.old', exe)
                K.LOGGER.info('app update rolled back from .old')
        except Exception as exc:
            K._log_exc('app_apply_rollback', exc)
            pass
# <<<END:S032>>>


def _frozen_relaunch_orchestrate(host, port, exe, latest=None, server=None):
    """冻结模式重启编排（须在非 daemon 线程中运行）。

    流程：先 server.shutdown() 释放端口 -> 分离拉起新 exe（端口已空闲，
    立即可绑定）-> 轮询 /api/status，版本切到位（restart 场景恢复响应）后
    结束旧进程。失败每 20 秒重试拉起，并逐层启用 explorer 兜底与
    cmd 批处理安全网，最长 10 分钟。
    新 exe 的 Popen 环境会剥除 PyInstaller 内部变量（_PYI_*/PYINSTALLER*/
    _MEIPASS2），否则新 exe 会被误判为「已解包第二阶段」，跑在旧实例的
    解包目录里并在旧进程退出后静默死亡。
    """
    import os as _os
    import time as _time
    import json as _json
    import subprocess as _subprocess
    import urllib.request as _urlreq
    flags = (0x08000000 | 0x00000200) if _os.name == 'nt' else 0
    if host in ('', '0.0.0.0', '::'):
        host = '127.0.0.1'

    # 1) 释放端口：旧实例停止监听（主线程 serve_forever 随之返回，进程
    #    因本线程为非 daemon 而继续存活，由本函数接管收尾）。
    if server is not None:
        try:
            server.shutdown()
        except Exception as exc:
            K._log_exc('frozen_relaunch_shutdown', exc)

    probe_url = 'http://%s:%d/api/status' % (host, port)
    deadline = _time.time() + 600.0
    next_spawn = 0.0
    explorer_at = None
    net_done = False
    dn = open(_os.devnull, 'r+b')
    try:
        _cfg_dir = K.ROOT / 'config'
        _os.makedirs(str(_cfg_dir), exist_ok=True)
        diag = open(str(_cfg_dir / 'relaunch.log'), 'ab')
    except Exception as exc:
        K._log_exc('frozen_relaunch_diag', exc)
        diag = dn

    def _clean_env(extra=None):
        env = dict(_os.environ)
        if extra:
            env.update(extra)
        return {k: v for k, v in env.items()
                if not (k.startswith('_PYI') or k.startswith('PYINSTALLER') or k == '_MEIPASS2')}

    def _spawn(env_extra=None, out=None):
        env = _clean_env(env_extra)
        out = out or dn
        for f in (flags | 0x01000000, flags):
            try:
                return _subprocess.Popen([exe], cwd=str(K.ROOT), stdin=out, stdout=out, stderr=out,
                                         creationflags=f, close_fds=True, env=env)
            except OSError:
                continue
        return None

    def _arm_net():
        try:
            _cfg_dir = K.ROOT / 'config'
            _os.makedirs(str(_cfg_dir), exist_ok=True)
            net_path = str(_cfg_dir / 'safety-net.cmd')
            net = (
                '@echo off\r\n'
                'for /L %%%%i in (1,1,20) do (\r\n'
                '  ping -n 31 127.0.0.1 >nul\r\n'
                '  netstat -ano -p TCP | findstr /C:":%d " | findstr /C:"LISTENING" >nul\r\n'
                '  if errorlevel 1 start "" "%s"\r\n'
                ')\r\n' % (port, exe)
            )
            with open(net_path, 'w', encoding='mbcs') as f:
                f.write(net)
            _subprocess.Popen(['cmd', '/c', net_path], cwd=str(K.ROOT), stdin=dn, stdout=dn, stderr=dn,
                              creationflags=flags, close_fds=True, env=_clean_env())
            return True
        except Exception as exc:
            K._log_exc('frozen_relaunch_net', exc)
            return False

    while _time.time() < deadline:
        try:
            d = _json.loads(_urlreq.urlopen(probe_url, timeout=1.5).read(256).decode('utf-8'))
            ver = str(d.get('appVersion') or '')
            if (latest and ver == latest) or (not latest and ver):
                K.LOGGER.info('frozen relaunch verified (v%s), old process exiting', ver or '?')
                _os._exit(0)
        except Exception:
            pass
        now = _time.time()
        if now >= next_spawn:
            p = _spawn({'SVC_FROZEN_RELAUNCH': '1'}, out=diag)
            K.LOGGER.info('frozen relaunch spawn -> pid %s', p.pid if p else 'FAILED')
            next_spawn = now + 20.0
            if not net_done:
                net_done = _arm_net()
            if explorer_at is None:
                explorer_at = now + 60.0
        if explorer_at is not None and now >= explorer_at:
            try:
                _subprocess.Popen(['explorer.exe', exe])
                K.LOGGER.info('frozen relaunch: explorer fallback fired')
            except Exception as exc:
                K._log_exc('frozen_relaunch_explorer', exc)
            explorer_at = now + 120.0
        _time.sleep(2.0)
    K.LOGGER.warning('frozen relaunch not verified in 10 min, exiting')
    _os._exit(1)
