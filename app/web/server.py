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
    for _ in range(40 if relaunch else (240 if watchdog else 1)):
        if not _port_in_use(s['host'], s['port']):
            break
        K.time.sleep(0.5)
    if _port_in_use(s['host'], s['port']):
        if watchdog:
            # 端口已被接管（主进程正常或已有实例），看门狗静默退出
            return
        pid = _port_owner_pid(s['port'])
        print('启动失败：端口 %d 已被占用（可能已有看板实例在运行%s）。' % (s['port'], '，PID ' + pid if pid else ''))
        if pid:
            print('请先关闭旧实例：在任务管理器结束 PID %s，或关闭旧的命令行窗口，然后重新启动。' % pid)
        else:
            print('请先关闭占用该端口的旧实例，然后重新启动。')
        K.sys.exit(1)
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
    print('监听：%s:%d（如需修改请编辑 config/settings.json 的 host/port）' % (s['host'], s['port']))
    print('已启用插件：%s' % (', '.join((p.get('name', '?') for p in K.load_plugins())) or '无'))
    print('按 Ctrl+C 停止')
    if s.get('openBrowser', True) and '--no-browser' not in K.sys.argv:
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

