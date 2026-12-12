# -*- coding: utf-8 -*-
"""Windows 系统托盘常驻图标（零第三方依赖，ctypes 调用 Shell_NotifyIcon）。

仅在 Windows (sys.platform == 'win32') 且冻结/非冻结均可运行；非 Windows 平台所有函数为空操作。
托盘在独立 daemon 线程内运行消息循环，不阻塞主服务线程。

64 位 ctypes 坑（2026-12-12 修复）：wintypes 无 HCURSOR 属性；且所有 Win32 调用若不声明
argtypes/restype，HWND/HICON/HINSTANCE 等指针会被默认 c_int 截断，导致建窗/注册图标静默失败。
此类失败必须写日志，否则托盘起不来却查不到任何线索。
"""

import os
import sys
import threading
import logging

LOGGER = logging.getLogger('svc_dashboard')

_TRAY_ENABLED = False
_TRAY_THREAD = None
_STOP_EVENT = threading.Event()


def _is_windows():
    return sys.platform == 'win32'


def start(host, port, version, on_exit=None):
    """启动托盘图标。非 Windows 或已启动时为空操作。"""
    global _TRAY_ENABLED, _TRAY_THREAD
    if not _is_windows():
        return False
    if _TRAY_THREAD is not None and _TRAY_THREAD.is_alive():
        return True
    _STOP_EVENT.clear()
    _TRAY_ENABLED = True
    _TRAY_THREAD = threading.Thread(
        target=_run, args=(host, port, version, on_exit), name='tray', daemon=True)
    _TRAY_THREAD.start()
    return True


def stop():
    global _TRAY_ENABLED
    _TRAY_ENABLED = False
    _STOP_EVENT.set()


def _declare_win32(user32, shell32, kernel32, ctypes, wintypes):
    """补齐 Win32 API 的 64 位指针声明。

    不声明的话 ctypes 默认按 c_int 处理返回值，HWND/HICON/HINSTANCE 这类
    64 位指针会被截断，Shell_NotifyIcon 注册图标会静默失败。
    """
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE
    user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_uint]
    user32.LoadIconW.restype = wintypes.HICON
    user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_uint]
    user32.LoadCursorW.restype = wintypes.HANDLE
    user32.RegisterClassW.argtypes = [ctypes.c_void_p]
    user32.RegisterClassW.restype = wintypes.ATOM
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = ctypes.c_ssize_t
    user32.PeekMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    user32.TranslateMessage.argtypes = [ctypes.c_void_p]
    user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
    user32.CreatePopupMenu.argtypes = []
    user32.CreatePopupMenu.restype = wintypes.HMENU
    user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_uint, wintypes.LPCWSTR]
    user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
    user32.TrackPopupMenu.restype = ctypes.c_int
    user32.GetCursorPos.argtypes = [ctypes.c_void_p]
    user32.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    shell32.ExtractIconExW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.c_void_p]
    shell32.Shell_NotifyIconW.restype = wintypes.BOOL


def _run(host, port, version, on_exit):
    if not _is_windows():
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        kernel32 = ctypes.windll.kernel32
        _declare_win32(user32, shell32, kernel32, ctypes, wintypes)

        WM_USER = 0x0400
        WM_COMMAND = 0x0111
        WM_DESTROY = 0x0002
        WM_CLOSE = 0x0010
        WM_RBUTTONUP = 0x0205
        WM_LBUTTONUP = 0x0202
        WM_TRAY = WM_USER + 1
        NIM_ADD = 0x00000000
        NIM_MODIFY = 0x00000001
        NIM_DELETE = 0x00000002
        NIF_MESSAGE = 0x00000001
        NIF_ICON = 0x00000002
        NIF_TIP = 0x00000004
        MF_STRING = 0x00000000
        TPM_RETURNCMD = 0x0100
        TPM_RIGHTBUTTON = 0x0002
        ID_OPEN = 1001
        ID_UPDATE = 1002
        ID_RESTART = 1003
        ID_EXIT = 1004
        HWND_MESSAGE = -3
        CS_HREDRAW = 0x0002
        CS_VREDRAW = 0x0001
        WS_OVERLAPPED = 0x00000000

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [
                ("style", wintypes.UINT),
                ("lpfnWndProc", ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
            ]

        class POINT(ctypes.Structure):
            _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

        class NOTIFYICONDATAW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("hWnd", wintypes.HWND),
                ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT),
                ("uCallbackMessage", wintypes.UINT),
                ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128),
                ("dwState", wintypes.DWORD),
                ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256),
                ("uVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD),
                ("guidItem", ctypes.c_byte * 16),
                ("hBalloonIcon", wintypes.HICON),
            ]

        # load icon from exe
        hicon = None
        try:
            large = wintypes.HICON()
            small = wintypes.HICON()
            shell32.ExtractIconExW(sys.executable, 0, ctypes.byref(large), ctypes.byref(small), 1)
            hicon = small.value or large.value
        except Exception as exc:
            LOGGER.debug('tray extract icon skipped code=E-%s', type(exc).__name__)
            hicon = None
        if not hicon:
            hicon = user32.LoadIconW(0, 32512)  # IDI_APPLICATION
            LOGGER.debug('tray using fallback icon hicon=%s', hicon)

        class_name = "svc_dashboard_tray_%d" % os.getpid()
        wndproc_ref = {"cb": None}

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_TRAY:
                if lparam == WM_RBUTTONUP:
                    pt = POINT()
                    user32.GetCursorPos(ctypes.byref(pt))
                    menu = user32.CreatePopupMenu()
                    user32.AppendMenuW(menu, MF_STRING, ID_OPEN, "打开看板")
                    user32.AppendMenuW(menu, MF_STRING, ID_UPDATE, "检查更新")
                    user32.AppendMenuW(menu, MF_STRING, ID_RESTART, "重启服务")
                    user32.AppendMenuW(menu, MF_STRING, ID_EXIT, "退出")
                    user32.SetForegroundWindow(hwnd)
                    cmd = user32.TrackPopupMenu(menu, TPM_RETURNCMD | TPM_RIGHTBUTTON, pt.x, pt.y, 0, hwnd, None)
                    user32.DestroyMenu(menu)
                    if cmd == ID_OPEN:
                        try:
                            import webbrowser
                            webbrowser.open("http://%s:%d/" % (host if host not in ("", "0.0.0.0", "::") else "127.0.0.1", port))
                        except Exception as exc:
                            LOGGER.warning('tray open failed code=E-%s', type(exc).__name__)
                    elif cmd == ID_UPDATE:
                        try:
                            import webbrowser
                            webbrowser.open("http://%s:%d/" % (host if host not in ("", "0.0.0.0", "::") else "127.0.0.1", port))
                        except Exception as exc:
                            LOGGER.warning('tray update-open failed code=E-%s', type(exc).__name__)
                    elif cmd == ID_RESTART:
                        # trigger restart via the dashboard API is complex; just notify
                        try:
                            user32.MessageBoxW(hwnd, "请在看板页面执行「程序更新 → 重启」", "svc-dashboard", 0)
                        except Exception as exc:
                            LOGGER.warning('tray restart-dialog failed code=E-%s', type(exc).__name__)
                    elif cmd == ID_EXIT:
                        nid = NOTIFYICONDATAW()
                        nid.cbSize = ctypes.sizeof(nid)
                        nid.hWnd = hwnd
                        nid.uID = 1
                        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
                        user32.PostQuitMessage(0)
                        if callable(on_exit):
                            try:
                                on_exit()
                            except Exception as exc:
                                LOGGER.warning('tray on_exit failed code=E-%s', type(exc).__name__)
                elif lparam == WM_LBUTTONUP:
                    try:
                        import webbrowser
                        webbrowser.open("http://%s:%d/" % (host if host not in ("", "0.0.0.0", "::") else "127.0.0.1", port))
                    except Exception as exc:
                        LOGGER.warning('tray click-open failed code=E-%s', type(exc).__name__)
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        wndproc_cb = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)(wndproc)
        wndproc_ref["cb"] = wndproc_cb

        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.style = CS_HREDRAW | CS_VREDRAW
        wc.lpfnWndProc = wndproc_cb
        wc.cbClsExtra = 0
        wc.cbWndExtra = 0
        wc.hInstance = hinst
        wc.hIcon = hicon
        wc.hCursor = user32.LoadCursorW(0, 32512)
        wc.hbrBackground = 0
        wc.lpszMenuName = None
        wc.lpszClassName = class_name
        atom = user32.RegisterClassW(ctypes.byref(wc))
        if not atom:
            LOGGER.warning('tray RegisterClassW failed err=%s', ctypes.get_last_error())
            return

        hwnd = user32.CreateWindowExW(
            0, class_name, "svc-dashboard-tray", WS_OVERLAPPED,
            0, 0, 0, 0, HWND_MESSAGE, None, hinst, None)
        if not hwnd:
            LOGGER.warning('tray CreateWindowExW failed err=%s', ctypes.get_last_error())
            user32.UnregisterClassW(class_name, hinst)
            return

        tip = "svc-dashboard v%s  端口 %d" % (version, port)
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(nid)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = hicon
        nid.szTip = tip[:127]
        ok = shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
        if not ok:
            LOGGER.warning('tray Shell_NotifyIconW NIM_ADD failed err=%s', ctypes.get_last_error())
            user32.DestroyWindow(hwnd)
            user32.UnregisterClassW(class_name, hinst)
            return
        LOGGER.info('tray icon registered hwnd=%s tip=%s', hwnd, tip)

        # message loop
        msg = wintypes.MSG()
        while not _STOP_EVENT.is_set():
            # PM_REMOVE=1 是 PeekMessage 的默认移除标志；用 1 而非 0，
            # 否则消息只窥探不移除会在 WM_QUIT 到达时死循环刷屏（历史写法曾误传 0）
            ret = user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1)  # PM_REMOVE
            if ret:
                if msg.message == 0x0012:  # WM_QUIT
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            else:
                _STOP_EVENT.wait(0.05)

        # cleanup
        nid2 = NOTIFYICONDATAW()
        nid2.cbSize = ctypes.sizeof(nid2)
        nid2.hWnd = hwnd
        nid2.uID = 1
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid2))
        user32.DestroyWindow(hwnd)
        user32.UnregisterClassW(class_name, hinst)
        LOGGER.info('tray icon removed')
    except Exception as exc:
        LOGGER.warning('tray _run exception code=E-%s', type(exc).__name__, exc_info=True)


def is_supported():
    return _is_windows()
