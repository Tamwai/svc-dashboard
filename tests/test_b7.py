# -*- coding: utf-8 -*-
"""B7 回归用例：P2-11 收尾（C1 异常结构化 / C3 统一原子写 / C5 局部导入）
+ P2-12（A4 前端拼接输入白名单 / B5 备份保留策略）。

在隔离副本中加载生产源码，验证：
  * render_html() 函数体、HTML 大模板与最终输出相对 B7 改前逐字节不变；
  * 96 处 except Exception 全部结构化并记日志，错误文案不再回传原始异常；
  * 7 处普通 JSON 写统一到 _atomic_write_json()，NaN 仍被拒绝；
  * 服务端 tone/state/color/error 白名单能拦截拼接载荷；
  * 备份保留策略按数量/天数轮换，只移动到可恢复的回收站，不永久删除；
  * 51 类路由、配置三键不变量与零第三方依赖保持。
"""
import ast
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path


def _svc_aggregate_source(_root):
    import importlib.util as _ilu
    _sp = _ilu.spec_from_file_location("_svc_src", str(_root / "app" / "source.py"))
    _mo = _ilu.module_from_spec(_sp)
    _sp.loader.exec_module(_mo)
    return _mo.text()


ROOT = Path(__file__).resolve().parents[1]
BASE = Path(os.environ.get("SVC_TEST_TEMP") or tempfile.gettempdir())
WS = Path(os.environ.get("SVC_WS") or BASE)
TEXT = _svc_aggregate_source(ROOT)
IGN = (".trae", ".git", "__pycache__", "*.pyc", "backups", "cache",
       "svc-dashboard.log", "tests", "tools", ".github")


def _load_src(src_dir, tag):
    iso = BASE / ("svc-b7-%s-%s" % (tag, uuid.uuid4().hex[:8]))
    shutil.copytree(src_dir, iso, ignore=shutil.ignore_patterns(*IGN))
    name = "svc_b7_" + uuid.uuid4().hex[:6]
    spec = importlib.util.spec_from_file_location(name, iso / "svc_dashboard.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


mod = _load_src(ROOT, "current")

BASELINE = None
BDIR = None
MAN = WS / "svc-dashboard-B7-backup-manifest.json"
if MAN.exists():
    info = json.loads(MAN.read_text(encoding="utf-8"))
    BDIR = Path(info["backup_dir"])
    if (BDIR / "svc_dashboard.py").exists():
        BASELINE = (BDIR / "svc_dashboard.py").read_text(encoding="utf-8")
prev = _load_src(BDIR, "prev") if BASELINE else None


def _func_body(source, name):
    tree = ast.parse(source)
    lines = source.splitlines()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return "\n".join(lines[node.lineno - 1:node.end_lineno]) + "\n"
    return ""


def _html_const(source):
    m = re.search(r"(?ms)^HTML = r'''.*?'''", source)
    return m.group(0) if m else ""


def _routes(source):
    return re.findall(r'(?:if|elif) path == "(/api/[^"]+)"', source)


class TestB7(unittest.TestCase):
    def setUp(self):
        self._trash = mod.BACKUP_TRASH_DIR

    def tearDown(self):
        mod.BACKUP_TRASH_DIR = self._trash

    # ---------- 输出与路由不变量 ----------
    def test_01_render_html_body_unchanged(self):
        if not BASELINE:
            self.skipTest("无 B7 改前基线")
        self.assertEqual(_func_body(TEXT, "render_html"),
                         _func_body(BASELINE, "render_html"))

    def test_02_html_template_unchanged(self):
        if not BASELINE:
            self.skipTest("无 B7 改前基线")
        self.assertTrue(_html_const(TEXT))
        self.assertEqual(_html_const(TEXT), _html_const(BASELINE))

    def test_03_render_html_output_unchanged(self):
        if prev is None:
            self.skipTest("无 B7 改前基线模块")
        def _digest(v):
            raw = v if isinstance(v, bytes) else v.encode("utf-8")
            return hashlib.sha256(raw).hexdigest()
        a = _digest(mod.render_html())
        b = _digest(prev.render_html())
        self.assertEqual(a, b)

    def test_04_routes_unchanged(self):
        if not BASELINE:
            self.skipTest("无 B7 改前基线")
        self.assertEqual(_routes(TEXT), _routes(BASELINE))
        self.assertEqual(len(set(_routes(TEXT))), 51)

    # ---------- C1 异常结构化与脱敏 ----------
    def test_05_except_count(self):
        self.assertGreaterEqual(TEXT.count("except Exception"), 96)

    def test_06_every_except_logged(self):
        # 语义：except 块内必须记录日志（允许 K. 前缀，允许日志出现在块内任意行）。
        lines = TEXT.splitlines()
        bad = []
        for i, line in enumerate(lines):
            if re.match(r'^\s*except Exception(?:\s+as\s+\w+)?\s*:\s*$', line):
                block = lines[i + 1:i + 6]
                if not any("_log_exc(" in x or "LOGGER." in x for x in block):
                    bad.append(i + 1)
        self.assertEqual(bad, [])

    def test_07_no_raw_exception_leak(self):
        self.assertNotIn("str(exc)", TEXT)
        self.assertEqual(len(re.findall(r'%\s*exc\b', TEXT)), 0)

    def test_08_exc_code_type_only(self):
        self.assertEqual(mod._exc_code(OSError(r"C:\secret\token.txt")), "E-OSError")
        self.assertEqual(mod._exc_code(ValueError("apikey=abc")), "E-ValueError")

    def test_09_log_exc_returns_code(self):
        self.assertEqual(mod._log_exc("unit-test", KeyError("D:\\cfg\\k")), "E-KeyError")

    def test_10_logging_infra_present(self):
        for name in ("_log_exc", "_exc_code", "_safe_error_text", "_safe_tone",
                     "_safe_state", "_safe_css_color", "_prune_backups"):
            self.assertTrue(hasattr(mod, name), name)

    # ---------- C3 统一原子写 ----------
    def test_11_no_plain_json_write(self):
        pat = re.compile(r'with open\([^\n]*, "w", encoding="utf-8"\) as f:\n\s+json\.dump\(')
        body = TEXT.replace(_func_body(TEXT, "_atomic_write_json"), "")
        self.assertEqual(len(pat.findall(body)), 0)

    def test_12_atomic_call_count(self):
        self.assertGreaterEqual(TEXT.count("_atomic_write_json("), 8)

    def test_13_save_repos_uses_atomic(self):
        self.assertIn("_atomic_write_json(", _func_body(TEXT, "save_repos"))

    def test_14_atomic_write_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x.json"
            mod._atomic_write_json(p, {"a": 1, "b": "中文"})
            self.assertEqual(json.loads(p.read_text(encoding="utf-8")),
                             {"a": 1, "b": "中文"})
            self.assertEqual(list(Path(td).glob("*.tmp")), [])

    def test_15_atomic_write_rejects_nan(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                mod._atomic_write_json(Path(td) / "x.json", {"x": float("nan")})

    # ---------- C5 局部导入 ----------
    def test_16_imports_normalized(self):
        self.assertIn("\nimport webbrowser\n", TEXT)
        self.assertEqual(len(re.findall(r"(?m)^\s+import webbrowser\s*$", TEXT)), 0)
        self.assertEqual(len(re.findall(r"(?m)^\s+import os\s*$", TEXT)), 0)

    # ---------- A4 服务端数据白名单 ----------
    def test_17_safe_tone(self):
        self.assertEqual(mod._safe_tone(0), 0)
        self.assertEqual(mod._safe_tone(2), 2)
        self.assertEqual(mod._safe_tone("3"), 3)
        for bad in ("\"><script>", None, True, -1, 99, "1; color:red", "0 or 1=1"):
            self.assertEqual(mod._safe_tone(bad), 0, repr(bad))

    def test_18_safe_state(self):
        for good in ("active", "timeout", "circuit", "failed", "online", "A-1_2"):
            self.assertEqual(mod._safe_state(good), good)
        for bad in ('" onmouseover="x', "<img src=x>", "a b", "", None):
            self.assertEqual(mod._safe_state(bad), "unknown", repr(bad))

    def test_19_safe_css_color(self):
        for good in ("#fff", "#A1B2C3", "red", "rgb(1, 2, 3)", "var(--tone-1)"):
            self.assertEqual(mod._safe_css_color(good), good)
        for bad in ("red; background:url(http://x)", "expression(1)", "", None):
            self.assertEqual(mod._safe_css_color(bad), "", repr(bad))

    def test_20_safe_error_text(self):
        self.assertEqual(mod._safe_error_text(""), "")
        self.assertEqual(mod._safe_error_text(None), "")
        self.assertEqual(mod._safe_error_text("连接超时"), "连接超时")
        self.assertEqual(mod._safe_error_text(r"读取 C:\Users\x\token.txt 失败"),
                         "内部错误，详见服务端日志")

    def test_21_whitelist_wired_into_payload(self):
        # 字段名允许单/双引号，跨模块调用允许 K. 前缀。
        self.assertRegex(TEXT, r"['\"]tone['\"]\s*:\s*(K\.)?_safe_tone\(")
        self.assertRegex(TEXT, r"['\"]state['\"]\s*:\s*(K\.)?_safe_state\(")
        self.assertRegex(TEXT, r"['\"]error['\"]\s*:\s*(K\.)?_safe_error_text\(")

    # ---------- B5 备份保留策略 ----------
    def test_22_prune_count_limit(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "backups"
            d.mkdir()
            for i in range(210):
                (d / ("b%03d.json" % i)).write_text(str(i), encoding="utf-8")
            mod.BACKUP_TRASH_DIR = Path(td) / "trash"
            moved = mod._prune_backups(d, "*", limit=20, days=3650, force=True)
            self.assertEqual(moved, 190)
            self.assertEqual(len(list(d.glob("*.json"))), 20)
            trash = Path(td) / "trash" / "backups"
            self.assertEqual(len(list(trash.glob("*"))), 190)
            self.assertTrue(any(p.read_text(encoding="utf-8") for p in trash.glob("*")))

    def test_23_prune_days_limit(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "backups"
            d.mkdir()
            old = time.time() - 60 * 86400
            for i in range(5):
                p = d / ("b%d.json" % i)
                p.write_text(str(i), encoding="utf-8")
                if i < 3:
                    os.utime(p, (old, old))
            mod.BACKUP_TRASH_DIR = Path(td) / "trash"
            moved = mod._prune_backups(d, "*", limit=100, days=30, force=True)
            self.assertEqual(moved, 3)
            self.assertEqual(len(list(d.glob("*.json"))), 2)

    def test_24_auto_prune_is_batched(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "backups"
            d.mkdir()
            for i in range(210):
                (d / ("b%03d.json" % i)).write_text(str(i), encoding="utf-8")
            mod.BACKUP_TRASH_DIR = Path(td) / "trash"
            moved = mod._prune_backups(d, "*", limit=20, days=3650, force=False)
            self.assertEqual(moved, mod._PRUNE_BATCH)
            self.assertEqual(len(list(d.glob("*.json"))), 210 - mod._PRUNE_BATCH)

    def test_25_prune_missing_dir(self):
        self.assertEqual(mod._prune_backups(
            Path(tempfile.gettempdir()) / ("nope-" + uuid.uuid4().hex), "*"), 0)

    def test_26_backup_scopes(self):
        self.assertEqual(set(mod.BACKUP_SCOPE_DIRS),
                         {"plugins", "settings", "themes", "schemes",
                          "queries", "migration", "cards"})
        self.assertRegex(TEXT, r"scope in (K\.)?BACKUP_SCOPE_DIRS")

    def test_27_backup_call_sites_wired(self):
        for name in ("backup_plugin", "backup_theme",
                     "_backup_settings_file", "_backup_scheme"):
            self.assertIn("_prune_backups(", _func_body(TEXT, name), name)

    def test_28_retention_constants(self):
        self.assertEqual(mod.BACKUP_RETENTION_LIMIT, 200)
        self.assertEqual(mod.BACKUP_RETENTION_DAYS, 30)
        self.assertEqual(mod.BACKUP_TRASH_DIR.name, "trash")

    # ---------- 全局不变量 ----------
    def test_29_config_unchanged(self):
        _sp = ROOT / "config" / "settings.json"
        if _sp.exists():
            s = json.loads(_sp.read_text(encoding="utf-8"))
            self.assertEqual(s.get("host"), "0.0.0.0")
            self.assertTrue(s.get("lanAccess"))
            self.assertFalse(s.get("allowRemotePluginEdits"))

    def test_30_source_compiles(self):
        compile(TEXT, "svc_dashboard.py", "exec")

    def test_31_error_entry_dispatches_by_type(self):
        cfg = {"name": "N", "_pluginId": "p", "_instanceId": "i", "_state": "active"}
        e1 = mod._error_entry(cfg, "采集熔断中（连续超时/失败，30 秒后重试）")
        self.assertIn("熔断", e1["error"])
        e2 = mod._error_entry(cfg, OSError(r"C:\secret\token.txt"))
        self.assertEqual(e2["error"], "E-OSError")


if __name__ == "__main__":
    unittest.main()
