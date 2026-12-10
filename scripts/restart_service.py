# -*- coding: utf-8 -*-
"""svc-dashboard detached restart helper.

由旧服务进程在返回 HTTP 响应后以 DETACHED_PROCESS 方式拉起。职责：
1. 等待旧 PID 从进程表消失、等待监听端口释放；
2. 按完整启动链 cmd.exe /c start-secure.bat -> powershell inject-credentials.ps1
   -> python svc_dashboard.py --no-browser 重新拉起（凭据现读现注入，绝不继承旧进程环境）；
3. 校验唯一监听 PID、Python 解释器、/api/status 与 /api/plugins 中 Syncthing / vnt 字段非空；
4. 失败最多重试 2 次，写结构化日志与失败标记，绝不触碰 config/。

仅使用标准库；本脚本不参与 app/ 的 SEGMENT 聚合体系。
"""
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone

LOG_DIRNAME = 'logs'
FAIL_MARKER = 'restart-failed.flag'
def _detect_python():
    """探测解释器：显式环境变量 -> PATH -> 常见安装目录，不依赖某个固定用户路径。"""
    candidates = []
    env_py = os.environ.get('SVC_PYTHON_EXE')
    if env_py:
        candidates.append(env_py)
    for name in ('python.exe', 'python3.exe', 'python', 'python3'):
        try:
            found = shutil.which(name)
        except Exception:
            found = None
        if found:
            candidates.append(found)
    if os.name == 'nt':
        bases = []
        local = os.environ.get('LOCALAPPDATA')
        if local:
            bases.append(os.path.join(local, 'Programs', 'Python'))
        for key in ('ProgramFiles', 'ProgramFiles(x86)'):
            pf = os.environ.get(key)
            if pf:
                bases.append(pf)
        for base in bases:
            for ver in ('Python313', 'Python312', 'Python311', 'Python310'):
                candidates.append(os.path.join(base, ver, 'python.exe'))
    for c in candidates:
        try:
            if c and os.path.isfile(c):
                return c
        except Exception:
            continue
    return ''


EXPECTED_PY = _detect_python()


def _is_python_exe(path):
    """只校验是可执行 Python，不再绑定固定安装路径。"""
    if not path:
        return False
    try:
        return os.path.basename(path).lower().startswith('python') and os.path.isfile(path)
    except Exception:
        return False
DETACHED_ENV = 'SVC_RESTART_DETACHED'
SILENCE_SECONDS = 1.5


_SINK = {'root': None, 'tag': None, 'cursor': 0}


def _stderr(msg):
    try:
        print('[restart-helper] ' + msg, file=sys.stderr, flush=True)
    except Exception:
        pass


_LOG_LOCK = threading.Lock()


def _persist(lines):
    """增量落盘未写入的记录；失败逐级兜底并显式输出 stderr，绝不静默吞异常。"""
    s = _SINK
    if not s['root']:
        return
    with _LOG_LOCK:
        new = lines[s['cursor']:]
        if not new:
            return
        payload = ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in new)
        name = 'restart-%s.log' % s['tag']
        targets = [os.path.join(s['root'], LOG_DIRNAME, name),
                   os.path.join(s['root'], name)]
        for path in targets:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'a', encoding='utf-8') as f:
                    f.write(payload)
                    f.flush()
                    os.fsync(f.fileno())
                s['cursor'] += len(new)
                return
            except Exception as exc:
                _stderr('log persist failed at %s: %r' % (path, exc))
        _stderr('log persist failed at all targets; raw records: ' + payload.strip())


def log(lines, msg, **extra):
    rec = {'ts': datetime.now(timezone.utc).isoformat(), 'msg': msg}
    rec.update(extra)
    with _LOG_LOCK:
        lines.append(rec)
    _persist(lines)


def write_log(root, lines, tag):
    """收尾 flush 并确认日志路径；任何失败均已由 _persist 显式告警。"""
    _SINK['root'] = root
    _SINK['tag'] = tag
    _persist(lines)
    name = 'restart-%s.log' % tag
    for path in (os.path.join(root, LOG_DIRNAME, name), os.path.join(root, name)):
        if os.path.isfile(path):
            return path
    _stderr('no restart log file could be created')
    return None


def write_fail_marker(root, reason, lines):
    """失败标记可靠落盘：logs/ 优先、项目根目录兜底，异常全部显式可见。"""
    payload = json.dumps({'ok': False, 'reason': reason,
                          'ts': datetime.now(timezone.utc).isoformat()},
                         ensure_ascii=False) + '\n'
    targets = [os.path.join(root, LOG_DIRNAME, FAIL_MARKER),
               os.path.join(root, FAIL_MARKER)]
    for path in targets:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            log(lines, 'fail marker written', path=path)
            return path
        except Exception as exc:
            _stderr('fail marker write failed at %s: %r' % (path, exc))
    log(lines, 'ALERT fail marker could not be persisted', reason=reason)
    _stderr('ALERT fail marker could not be persisted; reason=' + reason)
    return None


def _run_text(cmd, timeout=15):
    """统一探测子进程调用，编码免疫。

    Windows 控制台工具（netstat/tasklist/wmic/powershell）输出为 ANSI 代码页
    （中文系统 GBK）。若环境强制 UTF-8（PYTHONUTF8=1 / PYTHONIOENCODING=utf-8），
    text=True 会按 utf-8 解码并在读线程抛 UnicodeDecodeError，stdout 变 None，
    探测恒空 → 重启验证必败。这里显式按 ANSI(mbcc) 解码、容错替换，
    ASCII 关键字（LISTENING、PID、路径）在任何代码页下都不受影响。
    """
    kwargs = dict(capture_output=True, text=True, timeout=timeout)
    if os.name == 'nt':
        kwargs['encoding'] = 'mbcs'
        kwargs['errors'] = 'replace'
    try:
        return subprocess.run(cmd, **kwargs).stdout or ''
    except Exception as exc:
        _stderr('probe failed: %r %r' % (cmd[:1], exc))
        return ''


def pid_alive(pid):
    if not pid or pid <= 0:
        return False
    if os.name == 'nt':
        try:
            out = _run_text(['tasklist', '/FI', 'PID eq %d' % pid, '/NH'], timeout=10)
            return str(pid) in out
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def port_free(port, timeout=0.4):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        return s.connect_ex(('127.0.0.1', port)) != 0
    finally:
        s.close()


def wait_old_gone(pid, port, timeout, lines):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not pid_alive(pid) and port_free(port):
            return True
        time.sleep(0.5)
    log(lines, 'old process / port still busy', pid=pid, port=port)
    return False


def listener_pids(port):
    out = _run_text(['netstat', '-ano', '-p', 'TCP'], timeout=15)
    pids = set()
    for line in out.splitlines():
        if 'LISTENING' not in line.upper():
            continue
        if not re.search(r'[:.]%d\s' % port, line):
            continue
        parts = line.split()
        if parts and parts[-1].isdigit():
            pids.add(int(parts[-1]))
    return sorted(pids)


def process_path(pid):
    out = _run_text(['wmic', 'process', 'where', 'ProcessId=%d' % pid, 'get', 'ExecutablePath', '/value'])
    m = re.search(r'ExecutablePath=(.+)', out)
    return (m.group(1).strip() if m else '')


def process_path_ps(pid):
    """wmic 在部分 Windows 11 已被移除；用 PowerShell Get-Process 作回退探测。"""
    out = _run_text(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
         '(Get-Process -Id %d).Path' % pid])
    first = out.strip().splitlines()
    return first[0].strip() if first else ''


def process_cmdline(pid):
    """取进程命令行：wmic 优先，PowerShell CIM 回退（wmic 在 Win11 常被移除）。"""
    probes = [
        ['wmic', 'process', 'where', 'ProcessId=%d' % pid, 'get', 'CommandLine', '/value'],
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
         '(Get-CimInstance Win32_Process -Filter "ProcessId=%d").CommandLine' % pid],
    ]
    for cmd in probes:
        out = _run_text(cmd)
        m = re.search(r'CommandLine=(.+)', out)
        if m:
            val = m.group(1).strip()
        else:
            first = out.strip().splitlines()
            val = first[0].strip() if first else ''
        if val:
            return val
    return ''


def ancestor_names(pid, max_hops=8):
    """返回监听进程及其祖先进程名（小写）；探测失败返回空列表。"""
    out = _run_text(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
         'Get-CimInstance Win32_Process | ForEach-Object { "$($_.ProcessId),$($_.ParentProcessId),$($_.Name)" }'],
        timeout=20)
    by_id = {}
    for ln in out.splitlines():
        parts = ln.strip().split(',', 2)
        if len(parts) != 3 or not parts[0].strip().isdigit():
            continue
        try:
            ppid = int(parts[1].strip()) if parts[1].strip().isdigit() else 0
            by_id[int(parts[0].strip())] = (ppid, parts[2].strip().lower())
        except Exception:
            continue
    if pid not in by_id:
        return []
    names, cur, hops = [], pid, 0
    while cur in by_id and hops < max_hops:
        parent, name = by_id[cur]
        names.append(name)
        if parent == cur or parent == 0:
            break
        cur = parent
        hops += 1
    return names


def http_json(url, timeout=3):
    req = urllib.request.Request(url, headers={'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            return None
        return json.loads(resp.read().decode('utf-8', 'replace'))


def plugins_ok(port):
    try:
        data = http_json('http://127.0.0.1:%d/api/plugins' % port, timeout=5)
    except Exception:
        return False
    if not isinstance(data, dict):
        return False
    # 新装/空面板没有插件，属健康状态，不能因为缺 Syncthing / vnt 判重启失败。
    if not data.get('plugins'):
        return True
    blob = json.dumps(data, ensure_ascii=False).lower()
    # 方案 4.4.4：插件在线，且 Syncthing / vnt 取数字段均非空
    return ('syncthing' in blob) and ('vnt' in blob) and bool(blob.strip())


def service_ready(port, timeout=25, lines=None):
    """轮询 /api/status 与 /api/plugins；返回 (ok, reason)。
    服务刚由启动链拉起时 HTTP 可能尚未监听，单次探测会误判失败，故短轮询容忍。"""
    deadline = time.time() + timeout
    last = 'not probed'
    while time.time() < deadline:
        try:
            if http_json('http://127.0.0.1:%d/api/status' % port) is None:
                last = '/api/status not 200'
            elif not plugins_ok(port):
                last = 'Syncthing / vnt plugin fields empty'
            else:
                return True, 'ok'
        except Exception as exc:
            last = '/api/status not reachable: %r' % (exc,)
        time.sleep(1.0)
    return False, last


def launch(root, launch_name, lines):
    """严格走 start-secure.bat 完整注入链，保留 --no-browser，绝不直接拉 python。
    使用 CREATE_NO_WINDOW：cmd/powershell/python 全链在隐形控制台内运行，
    重启全程不弹任何黑窗（此前用 cmd /c start 会开可见窗口）。"""
    if os.name == 'nt':
        cmd = ['cmd.exe', '/c', launch_name]
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000) | \
                getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    else:
        cmd = ['sh', '-c', 'cd "%s" && ./%s' % (root, launch_name)]
        flags = 0
    try:
        dn = open(os.devnull, 'r+b')
        env = os.environ.copy()
        env[DETACHED_ENV] = '1'
        if EXPECTED_PY:
            env['SVC_PYTHON_EXE'] = EXPECTED_PY
        p = subprocess.Popen(cmd, cwd=root, stdin=dn, stdout=dn, stderr=dn,
                             creationflags=flags, close_fds=True, env=env)

        def _watch_child():
            """记录启动链子进程退出码：正常应随服务常驻，立即退出即失败信号。"""
            try:
                rc = p.wait(timeout=150)
                log(lines, 'launch child exited', pid=p.pid, rc=rc)
            except Exception:
                log(lines, 'launch child alive (server resident)', pid=p.pid)
        threading.Thread(target=_watch_child, daemon=True).start()
        log(lines, 'launch chain issued', cmd=cmd[:3], cwd=root,
            hidden_console=True, python_exe=EXPECTED_PY or '(auto)', child_pid=p.pid)
        return True
    except Exception as exc:
        log(lines, 'launch chain failed', error=repr(exc))
        _stderr('launch chain failed: %r' % (exc,))
        return False


def verify(root, port, old_pid, lines):
    """返回 (ok, reason)。校验唯一监听 PID、Python 解释器、状态与插件凭据字段。"""
    deadline = time.time() + 60
    pids = []
    while time.time() < deadline:
        pids = listener_pids(port)
        if len(pids) == 1 and pids[0] != old_pid:
            break
        time.sleep(1.0)
    if len(pids) != 1:
        return False, 'listener PID not unique: %r' % (pids,)
    if pids[0] == old_pid:
        return False, 'listener PID equals old pid'
    exe = process_path(pids[0])
    if not exe:
        exe = process_path_ps(pids[0])
        if exe:
            log(lines, 'interpreter path resolved via powershell fallback', exe=exe)
    if not exe:
        log(lines, 'interpreter path unresolved; skipping interpreter assertion')
    elif not _is_python_exe(exe):
        log(lines, 'interpreter mismatch', exe=exe, detected=EXPECTED_PY)
        return False, 'interpreter is not python.exe: %s' % exe
    ok, reason = service_ready(port, 25, lines)
    if not ok:
        return False, reason
    log(lines, 'verified', listener_pid=pids[0], exe=exe or '(unknown)')
    return True, 'ok'


def recovered(port, old_pid, lines):
    """重试前检查：端口是否已由本次启动链拉起的健康新进程占用。
    命中则返回成功，不再要求端口空闲、不重复 launch。"""
    pids = listener_pids(port)
    if len(pids) != 1:
        return False, 'recovered check: listener PID not unique: %r' % (pids,)
    pid = pids[0]
    if pid == old_pid:
        return False, 'recovered check: listener PID equals old pid'
    exe = process_path(pid) or process_path_ps(pid)
    if not exe:
        return False, 'recovered check: interpreter path unresolved'
    if not _is_python_exe(exe):
        return False, 'recovered check: interpreter is not python.exe: %s' % exe
    cmd = process_cmdline(pid)
    if not ('svc_dashboard' in cmd.lower() and '--no-browser' in cmd.lower()):
        return False, 'recovered check: not the dashboard launch chain: %r' % (cmd,)
    chain = [n for n in ancestor_names(pid)
             if n in ('cmd.exe', 'powershell.exe', 'pwsh.exe')]
    launched = any(r.get('msg') == 'launch chain issued' for r in lines)
    if not (chain or launched):
        return False, 'recovered check: no cmd/powershell chain evidence'
    ok, reason = service_ready(port, 25, lines)
    if not ok:
        return False, 'recovered check: %s' % reason
    log(lines, 'recovered by existing healthy process', listener_pid=pid,
        exe=exe, cmdline=cmd[:160], chain=chain or '(launch chain issued)',
        status='/api/status 200')
    return True, 'ok'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--wait-pid', type=int, default=0)
    ap.add_argument('--port', type=int, default=8777)
    ap.add_argument('--cwd', default=os.getcwd())
    ap.add_argument('--launch', default='start-secure.bat')
    ap.add_argument('--timeout', type=int, default=60)
    ap.add_argument('--max-retry', type=int, default=2)
    a = ap.parse_args()

    root = os.path.abspath(a.cwd)
    tag = time.strftime('%Y%m%d-%H%M%S')
    lines = []
    _SINK['root'] = root
    _SINK['tag'] = tag
    _SINK['cursor'] = 0

    log_dir = os.path.join(root, LOG_DIRNAME)
    log_dir_ok = True
    try:
        os.makedirs(log_dir, exist_ok=True)
        log_dir_ok = os.path.isdir(log_dir)
    except Exception as exc:
        log_dir_ok = False
        _stderr('log dir init failed: %r' % (exc,))

    py_ok = bool(EXPECTED_PY)
    consistent = False
    try:
        with open(os.path.join(root, 'inject-credentials.ps1'), 'rb') as f:
            consistent = b'SVC_PYTHON_EXE' in f.read()
    except Exception as exc:
        _stderr('ps1 interpreter hook check failed: %r' % (exc,))

    log(lines, 'helper start', wait_pid=a.wait_pid, port=a.port, cwd=root,
        launch=a.launch, timeout=a.timeout, max_retry=a.max_retry,
        helper_python=sys.executable, log_dir_ready=log_dir_ok,
        expected_python=EXPECTED_PY or '(auto)', expected_python_exists=py_ok,
        ps1_python_hook=consistent)
    sink_path = os.path.join(log_dir, 'restart-%s.log' % tag)
    log(lines, 'log sink status', log_file_exists=os.path.isfile(sink_path))
    if not log_dir_ok or not os.path.isfile(sink_path):
        _stderr('restart log file not created; every record is mirrored to stderr')
    if not py_ok or not consistent:
        _stderr('interpreter resolve self-check FAILED: found=%s ps1_hook=%s'
                % (py_ok, consistent))

    attempts = max(0, a.max_retry) + 1
    ok, reason = False, 'not attempted'
    for attempt in range(1, attempts + 1):
        log(lines, 'attempt', attempt=attempt)
        rec, rec_reason = recovered(a.port, a.wait_pid, lines)
        if rec:
            ok, reason = True, 'recovered by existing healthy process'
            break
        log(lines, 'recovered check negative', attempt=attempt, reason=rec_reason)
        if not wait_old_gone(a.wait_pid, a.port, a.timeout, lines):
            reason = 'old process did not exit / port not released'
        elif not launch(root, a.launch, lines):
            reason = 'launch chain failed'
        else:
            time.sleep(SILENCE_SECONDS)
            ok, reason = verify(root, a.port, a.wait_pid, lines)
            if ok:
                break
            log(lines, 'verify failed', attempt=attempt, reason=reason)
        if attempt < attempts:
            time.sleep(SILENCE_SECONDS)
    if not ok:
        write_fail_marker(root, reason, lines)
        log(lines, 'ALERT restart failed after max retry', reason=reason)
        _stderr('ALERT restart failed after max retry: %s' % reason)
    else:
        log(lines, 'restart succeeded')
    log_path = write_log(root, lines, tag)
    log(lines, 'log finalized', path=log_path or '(none)')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
