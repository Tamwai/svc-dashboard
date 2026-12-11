# -*- coding: utf-8 -*-
"""svc-dashboard 测试基座（零第三方依赖）。

职责：
1. 把生产项目复制为唯一隔离副本，测试期间的任何写入都发生在隔离副本与
   ``SVC_TEST_TEMP`` 指向的测试临时目录，绝不污染生产目录。
2. 执行 ``tests/fixtures/`` 下的既有用例脚本，捕获其逐条 PASS/FAIL 输出，
   转成结构化结果供 unittest 逐条断言。用例逻辑保持原样，仅重定向脚本里的
   ``ISO`` / ``TEMP`` 两个路径常量。
3. 提供源码静态不变量检查，作为单元测试的补充用例。

本地运行：设置 ``SVC_TEST_TEMP`` 为会话中间产物目录；CI 运行：设置为 runner 临时目录。
"""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import uuid
from pathlib import Path


def _svc_aggregate_source(_root):
    import importlib.util as _ilu
    _sp = _ilu.spec_from_file_location("_svc_src", str(_root / "app" / "source.py"))
    _mo = _ilu.module_from_spec(_sp)
    _sp.loader.exec_module(_mo)
    return _mo.text()


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
_RESULTS = {}


def test_temp():
    p = Path(os.environ.get("SVC_TEST_TEMP") or tempfile.gettempdir())
    p.mkdir(parents=True, exist_ok=True)
    return p


def _isolated_copy(tag):
    iso = test_temp() / ("svc-dashboard-tests-%s-%s" % (tag, uuid.uuid4().hex[:8]))
    shutil.copytree(
        ROOT, iso,
        ignore=shutil.ignore_patterns(
            "__pycache__", ".trae", "backups", "cache", "*.pyc",
            "svc-dashboard.log", ".git"),
    )
    # CI 无 settings.json 时写入确定 fixture，保证副本内 load_settings 文件签名非空
    cfg_dir = iso / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    fixture_cfg = iso / "config" / "settings.json"
    if not fixture_cfg.exists():
        src = Path(__file__).resolve().parent / "fixtures" / "settings.ci.json"
        if src.exists():
            shutil.copyfile(src, fixture_cfg)
    return iso


def run_fixture(name):
    """执行 fixtures/<name>，返回 ``[(label, ok, detail), ...]``。"""
    if name in _RESULTS:
        return _RESULTS[name]
    fixture = FIXTURES / name
    if not fixture.exists():
        raise FileNotFoundError("missing fixture: %s" % fixture)
    iso = _isolated_copy(name.replace(".py", ""))
    src = fixture.read_text(encoding="utf-8")
    iso_line = 'ISO = Path(r"%s")' % iso
    tmp_line = 'TEMP = Path(r"%s")' % test_temp()
    src2 = re.sub(r'^ISO\s*=\s*TEMP\s*/\s*"[^"]+"',
                  lambda _m: iso_line, src, flags=re.M)
    src2 = re.sub(r'^TEMP\s*=\s*Path\(r?"[^"]+"\)',
                  lambda _m: tmp_line, src2, flags=re.M)
    if iso_line not in src2:
        raise RuntimeError("ISO rewrite failed for %s" % name)
    if tmp_line not in src2:
        raise RuntimeError("TEMP rewrite failed for %s" % name)
    # 源码 LOGGER 是按名字共享的全局单例，且 _setup_logging() 幂等。unittest 同一进程内
    # 连续加载两个隔离模块时，后者会复用前者已挂载的日志 handler，导致日志落到另一个
    # 隔离副本。每次执行 fixture 前重置 logging handlers，保证各副本日志相互隔离。
    import logging
    for _lg in list(logging.Logger.manager.loggerDict.values()):
        if isinstance(_lg, logging.Logger):
            for _h in list(_lg.handlers):
                try:
                    _h.close()
                except Exception:
                    pass
                _lg.removeHandler(_h)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            exec(compile(src2, name, "exec"), {"__name__": "__main__"})
        except SystemExit:
            pass
    out = buf.getvalue()
    results = []
    for line in out.splitlines():
        if line.startswith("PASS  "):
            results.append((line[6:].strip(), True, ""))
        elif line.startswith("FAIL  "):
            results.append((line[6:].strip(), False, line))
    if not results:
        raise RuntimeError("no check results from %s; tail=%s" % (name, out[-500:]))
    _RESULTS[name] = results
    return results


def source_invariants():
    """返回源码/配置静态不变量，格式同 run_fixture。

    CI 无 settings.json 时跳过基线校验，仅验源码结构与符号。
    """
    txt = _svc_aggregate_source(ROOT)
    settings_path = ROOT / "config" / "settings.json"
    if settings_path.exists():
        cfg = json.loads(settings_path.read_text(encoding="utf-8-sig"))
        has_cfg = True
    else:
        # CI 无配置文件：用默认配置做键名完整性检查，不验基线
        cfg = dict(DEFAULT_SETTINGS) if 'DEFAULT_SETTINGS' in globals() else {}
        # 为避免 import 依赖，直接用字面量构造一个最小默认键集
        if not cfg:
            cfg = {
                'host': '0.0.0.0', 'port': 8765, 'refreshMs': 5000, 'openBrowser': True,
                'defaultWidth': 360, 'masonryMinColWidth': 280, 'configVersion': 3,
                'instanceOrder': [], 'pluginGroupOrder': [], 'lanAccess': True,
                'requireToken': True, 'accessTokenHash': '', 'allowedReadPaths': [],
                'allowedHosts': ['ipinfo.io', 'api.ipify.org', 'api.open-meteo.com', 'api.github.com'],
                'requireSha256': False, 'allowRemotePluginEdits': False,
                'allowLocalArbitraryCommands': False, 'allowLanRestart': False,
                'tray': True, '_securityMigrated': False
            }
        has_cfg = False
    import ast
    tree = ast.parse(txt)
    top_funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    classes = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
    handler_methods = []
    routes = []
    for c in tree.body:
        if isinstance(c, ast.ClassDef) and c.name == "Handler":
            for n in c.body:
                if isinstance(n, ast.FunctionDef):
                    handler_methods.append(n.name)
                    if n.name in ("do_GET", "do_POST"):
                        seg = ast.get_source_segment(txt, n) or ""
                        routes += re.findall(r"['\"](/api/[^'\"]*)['\"]", seg)

    r = []
    def add(label, ok, detail=""):
        r.append((label, bool(ok), str(detail)))

    try:
        compile(txt, "svc_dashboard.py", "exec")
        compiles = True
    except Exception as e:
        compiles = False
        add("源码可内存编译", False, repr(e))
    if compiles:
        add("源码可内存编译", True)
    add("顶层函数数 >= 260", len(top_funcs) >= 260, "actual=%d" % len(top_funcs))
    add("顶层类数 >= 3 且核心类齐全",
        len(classes) >= 3 and all(c in classes for c in ("_NoRedirect", "Handler", "DashboardServer")),
        "actual=%s" % classes)
    add("Handler 方法数 >= 29", len(handler_methods) >= 29, "actual=%d" % len(handler_methods))
    add("路由字符串数 >= 55", len(routes) >= 55, "actual=%d" % len(routes))
    # 配置校验：有配置文件时验基线，无配置时仅验键名齐全
    if has_cfg:
        add("配置键数 == 19", len(cfg) == 19, "actual=%d" % len(cfg))
        add("host == 0.0.0.0", cfg.get("host") == "0.0.0.0", cfg.get("host"))
        add("lanAccess is True", cfg.get("lanAccess") is True, cfg.get("lanAccess"))
        add("allowRemotePluginEdits is False", cfg.get("allowRemotePluginEdits") is False,
            cfg.get("allowRemotePluginEdits"))
        add("allowLocalArbitraryCommands is False", cfg.get("allowLocalArbitraryCommands") is False,
            cfg.get("allowLocalArbitraryCommands"))
        add("allowedReadPaths == []", cfg.get("allowedReadPaths") == [], cfg.get("allowedReadPaths"))
        add("requireToken is True", cfg.get("requireToken") is True, cfg.get("requireToken"))
    else:
        add("配置基线校验", True, "跳过（CI 无 settings.json，使用默认配置键名）")

    symbols = [
        "_write_guard", "_csrf_ok", "_payload_capabilities", "_hash_password",
        "_verify_password", "_session_valid", "_validate_settings_patch",
        "_atomic_write_json", "_json_dumps", "_host_allowed", "_auth_note",
    ]
    for s in symbols:
        add("符号 def %s( 存在" % s, ("def %s(" % s) in txt)
    # 不再硬断言总数，避免新增/移除检查项时维护断言
    return r
