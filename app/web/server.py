# -*- coding: utf-8 -*-
"""L8 DashboardServer、端口探测、main() 启动。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401
from app.constants import ThreadingHTTPServer, os  # noqa: F401

# <<<SEGMENT:S033|11992-12020>>>
class DashboardServer(ThreadingHTTPServer):
    allow_reuse_address = os.name != 'nt'
    daemon_threads = True

    def process_request(self, request, client_address):
        if not K._CONN_SEMAPHORE.acquire(blocking=False):
            try:
                request.close()
            except Exception as exc:
                K._log_exc('process_request', exc)
                pass
            return
        try:
            super().process_request(request, client_address)
        except Exception as exc:
            K._log_exc('process_request', exc)
            K._CONN_SEMAPHORE.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            K._CONN_SEMAPHORE.release()
# <<<END:S033>>>

# <<<SEGMENT:S034|12021-12089>>>
def _port_in_use(host, port):
    probe = '127.0.0.1' if host in ('', '0.0.0.0', '::') else host
    try:
        with K.socket.create_connection((probe, port), timeout=0.5):
            return True
    except OSError:
        return False

def _port_owner_pid(port):
    try:
        # Windows 控制台输出为 ANSI 代码页；PYTHONUTF8=1 下 text=True 会按 UTF-8
        # 解码失败并让 stdout 变 None，导致启动提示拿不到占用进程 PID。
        kw = dict(capture_output=True, timeout=5)
        if os.name == 'nt':
            kw.update(encoding='mbcs', errors='replace')
        else:
            kw.update(text=True, encoding='utf-8', errors='replace')
        out = K.subprocess.run(['netstat', '-ano', '-p', 'TCP'], **kw).stdout or ''
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[1].endswith(':%d' % port) and (parts[3].upper() == 'LISTENING'):
                return parts[4]
    except Exception as exc:
        K._log_exc('_port_owner_pid', exc)
    return ''

def _pick_free_port(host, start):
    """端口被占时从 start+1 起顺延找空闲口；顺延上限 200。找不到返回 None。"""
    for cand in range(start + 1, min(start + 201, 65536)):
        if not _port_in_use(host, cand):
            return cand
    return None

def _port_owner_is_self(port):
    """判断监听该端口的进程是否看板自身（防双开）。查不到/拿不准返回 False。

    方法：取占用 PID 的命令行，命中 svc-dashboard 或 svc_dashboard 才算自家人。
    Windows 走 PowerShell CIM；其他平台只认进程名。
    """
    pid = _port_owner_pid(port)
    if not pid:
        return False
    try:
        kw = dict(capture_output=True, timeout=5)
        if os.name == 'nt':
            kw.update(encoding='mbcs', errors='replace')
            out = K.subprocess.run(
                ['powershell', '-NoProfile', '-Command',
                 "(Get-CimInstance Win32_Process -Filter \"ProcessId=%s\").CommandLine" % pid],
                **kw).stdout or ''
        else:
            kw.update(text=True, encoding='utf-8', errors='replace')
            out = K.subprocess.run(['ps', '-p', pid, '-o', 'args='], **kw).stdout or ''
    except Exception as exc:
        K._log_exc('_port_owner_is_self', exc)
        return False
    low = out.lower()
    return ('svc-dashboard' in low) or ('svc_dashboard' in low)

def _resolve_cli_port(s):
    """命令行 --port 或环境变量 SVC_PORT 临时覆盖端口（不写回设置）。解析失败/越界返回 None。"""
    raw = None
    argv = K.sys.argv
    for i, a in enumerate(argv):
        if a == '--port' and i + 1 < len(argv):
            raw = argv[i + 1]
            break
        if a.startswith('--port='):
            raw = a.split('=', 1)[1]
            break
    if raw is None:
        raw = K.os.environ.get('SVC_PORT')
    if raw is None:
        return None
    try:
        env_port = int(raw)
    except (TypeError, ValueError):
        print('启动提示：端口参数「%s」无效，已忽略，继续用配置端口 %d。' % (raw, s['port']))
        return None
    if not (1 <= env_port <= 65535):
        print('启动提示：端口 %d 不在 1-65535 范围，已忽略，继续用配置端口 %d。' % (env_port, s['port']))
        return None
    return env_port

def _local_ipv4_addresses():
    """取本机可用于局域网访问的 IPv4 地址（已去重、排除回环地址）。"""
    ips = []
    try:
        for info in K.socket.getaddrinfo(K.socket.gethostname(), None, K.socket.AF_INET):
            ip = info[4][0]
            if ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    for target in ('223.5.5.5', '8.8.8.8'):
        try:
            sock = K.socket.socket(K.socket.AF_INET, K.socket.SOCK_DGRAM)
            try:
                sock.connect((target, 80))
                ip = sock.getsockname()[0]
            finally:
                sock.close()
        except OSError:
            continue
        if ip not in ips:
            ips.append(ip)
    ips = [ip for ip in ips if ip and ip != '0.0.0.0' and (not ip.startswith('127.'))]

    def rank(ip):
        if ip.startswith('192.168.'):
            return 0
        if ip.startswith('10.'):
            return 1
        return 2
    return sorted(dict.fromkeys(ips), key=rank)

def _browser_urls(host, port):
    """把监听地址转换成浏览器可直接打开的地址列表：[(地址, 说明)]。"""
    if host not in ('', '0.0.0.0', '::'):
        return [(host, '当前配置')]
    urls = [('127.0.0.1', '本机')]
    for ip in _local_ipv4_addresses():
        urls.append((ip, '局域网'))
    return urls
# <<<END:S034>>>

# <<<SEGMENT:S035|12090-12129>>>
def _preheat_status():
    """后台预热采集缓存：服务启动即拉一次全量，首屏打开时 /api/status 直接命中缓存。"""
    try:
        K.get_status()
    except Exception as exc:
        K._log_exc('_preheat_status', exc)


def main():
    # 冻结自更新重启：等待旧进程释放端口；顺带清理上次更新遗留的 .old
    relaunch = K.os.environ.get('SVC_FROZEN_RELAUNCH') == '1'
    # 看门狗模式：主重启进程意外死亡（如新 exe 被杀软首次执行拦截）时兜底接管。
    # 轮询端口最长 120 秒，端口空闲即自己成为服务；期间端口一直被占则静默退出
    # （说明主进程正常接管或本就有实例在跑，不应重复启动）。
    watchdog = K.os.environ.get('SVC_FROZEN_WATCHDOG') == '1'
    if getattr(K.sys, 'frozen', False):
        def _cleanup_old():
            try:
                _stale = K.sys.executable + '.old'
                if K.os.path.exists(_stale):
                    K.os.remove(_stale)
                    return
            except Exception as exc:
                # 旧进程可能尚未退出（更新竞态），稍后重试
                K._log_exc('cleanup_old', exc)
            _t = K.threading.Timer(10.0, _cleanup_old)
            _t.daemon = True
            _t.start()
        _cleanup_old()
    s = K.load_settings()
    K.ensure_config_v3()
    s = K.load_settings()
    # 命令行 --port / 环境变量 SVC_PORT 临时覆盖端口（不写回设置文件）
    _cli_port = _resolve_cli_port(s)
    if _cli_port is not None and _cli_port != s['port']:
        print('启动提示：端口已按 --port/SVC_PORT 覆盖为 %d（配置 %d 保持不变）。' % (_cli_port, s['port']))
    effective_port = _cli_port if _cli_port is not None else s['port']
    s['port'] = effective_port
    for _ in range(40 if relaunch else (240 if watchdog else 1)):
        if not _port_in_use(s['host'], effective_port):
            break
        K.time.sleep(0.5)
    if _port_in_use(s['host'], effective_port):
        if watchdog:
            # 端口已被接管（主进程正常或已有实例），看门狗静默退出
            return
        # 占用者是看板自身=防双开，仍退出；第三方占用则顺延到空闲口继续启动
        if _port_owner_is_self(effective_port):
            pid = _port_owner_pid(effective_port)
            print('启动失败：端口 %d 已被另一个看板实例占用%s，不能重复启动。' % (effective_port, '，PID ' + pid if pid else ''))
            print('如需换端口，可用 --port <端口> 重新启动，或先关闭旧实例。')
            K.sys.exit(1)
        free_port = _pick_free_port(s['host'], effective_port)
        if free_port is None:
            pid = _port_owner_pid(effective_port)
            print('启动失败：端口 %d 已被占用%s，且后续 200 个端口均被占用，请释放后重试。' % (effective_port, '，PID ' + pid if pid else ''))
            K.sys.exit(1)
        pid = _port_owner_pid(effective_port)
        print('启动提示：端口 %d 已被其他程序占用%s，已自动改用空闲端口 %d 继续启动。' % (effective_port, '（PID ' + pid + '）' if pid else '', free_port))
        if _cli_port is None:
            # 覆盖来自配置端口：写回设置，下次直接用新端口（自带备份+原子写）
            try:
                s['port'] = free_port
                K._write_settings(s, backup=True)
                print('已将新端口写回配置，备份原设置文件。')
            except Exception as exc:
                K._log_exc('port_avoid_writeback', exc)
                print('写回配置失败（%s），本次仍按新端口启动。' % K._exc_code(exc))
        effective_port = free_port
        s['port'] = effective_port
    try:
        server = DashboardServer((s['host'], s['port']), K.Handler)
    except OSError as exc:
        print('启动失败：无法监听 %s:%d（%s）。' % (s['host'], s['port'], exc))
        print('请确认端口未被其他程序占用后重试。')
        K.sys.exit(1)
    urls = _browser_urls(s['host'], s['port'])
    print('服务监控看板已启动，请在浏览器打开以下地址：')
    for ip, label in urls:
        print('  http://%s:%d/  (%s)' % (ip, s['port'], label))
    print('监听：%s:%d（如需修改可在界面「设置 → 服务端口」修改，重启后生效）' % (s['host'], s['port']))
    print('已启用插件：%s' % (', '.join((p.get('name', '?') for p in K.load_plugins())) or '无'))
    print('按 Ctrl+C 停止')
    # 静默启动链（源码 start-secure.bat/重启 helper/更新 relaunch/watchdog）不弹窗，
    # 避免无人值守重启时乱弹窗口；手动双击/命令行启动、以及界面改端口后重启拉起
    # （环境变量 SVC_OPEN_BROWSER=1 由重启编排注入）才自动打开浏览器。
    _want_open = s.get('openBrowser', True) and '--no-browser' not in K.sys.argv
    if K.os.environ.get('SVC_OPEN_BROWSER') == '1':
        _want_open = bool(s.get('openBrowser', True))
    if _want_open:
        open_url = 'http://%s:%d/' % (urls[0][0], s['port'])
        K.threading.Timer(0.6, lambda: K.webbrowser.open(open_url)).start()
    # 系统托盘常驻图标（Windows，可选）
    if s.get('tray', True) and K.sys.platform == 'win32':
        try:
            from app.ui import tray as _tray
            _tray.start(s['host'], s['port'], str(K.APP_VERSION),
                        on_exit=lambda: K.os._exit(0))
        except Exception as exc:
            K._log_exc('tray_start', exc)
    # 后台预热采集缓存：首屏打开即命中，避免首次 /api/status 同步等全部卡采集完成
    try:
        _t_preheat = K.threading.Thread(target=_preheat_status, daemon=True)
        _t_preheat.start()
    except Exception as exc:
        K._log_exc('preheat_start', exc)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n已停止')
    finally:
        try:
            from app.ui import tray as _tray
            _tray.stop()
        except Exception as exc:
            K._log_exc('tray_stop', exc)
        server.shutdown()
        K.shutdown_collect_pool()
# <<<END:S035>>>

