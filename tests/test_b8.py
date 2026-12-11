# -*- coding: utf-8 -*-
"""B8 待核查项复核回归：S8 七个写入口、B3 Cookie 编解码对称、
环境变量/启动参数覆盖 settings.json、safe_plugin_id 严格程度。
纯只读复核，不改动生产源码。
"""
import json
import re
import secrets
import unittest
import urllib.parse
from pathlib import Path


def _svc_aggregate_source(_root):
    import importlib.util as _ilu
    _sp = _ilu.spec_from_file_location("_svc_src", str(_root / "app" / "source.py"))
    _mo = _ilu.module_from_spec(_sp)
    _sp.loader.exec_module(_mo)
    return _mo.text()


ROOT = Path(__file__).resolve().parents[1]
TEXT = _svc_aggregate_source(ROOT)
LINES = TEXT.splitlines()

SEVEN_WRITE_PATHS = (
    "/api/instance/save", "/api/instance/create", "/api/card/copy",
    "/api/card/merge", "/api/restore", "/api/backup/cleanup", "/api/theme/save",
)


def line_of(needle, start=1):
    for i in range(start, len(LINES) + 1):
        if needle in LINES[i - 1]:
            return i
    return -1


class TestB8Review(unittest.TestCase):
    """评审报告第九节四项待核查的固化回归。"""

    # ---- 1. S8：七个写入口是否可绕过能力检查 ----
    def test_01_single_write_guard_before_dispatch(self):
        # 语义：do_POST 内 _write_guard 调用必须在首个写路由分派之前，且全局仅一处调用。
        guard = line_of("guard_error = self._write_guard(path, data)")
        self.assertGreater(guard, 0, "do_POST 缺少统一 _write_guard 调用")
        do_post = line_of("def do_POST(self):")
        self.assertGreater(do_post, 0)
        # do_POST 内守卫之后的第一个路径分派（elif/if path == ...）
        first_dispatch = -1
        for i in range(guard + 1, len(LINES) + 1):
            if re.search(r"\b(?:if|elif)\s+path\s*==\s*['\"]/api/", LINES[i - 1]):
                first_dispatch = i
                break
        self.assertGreater(first_dispatch, 0, "未找到写路由分派")
        self.assertLess(guard, first_dispatch,
                        "_write_guard 必须在任何写路由分派之前")
        calls = [i for i, l in enumerate(LINES, 1)
                 if re.search(r"\bself\._write_guard\(", l)]
        self.assertEqual(len(calls), 1, "do_POST 应仅单点调用 _write_guard")

    def test_02_all_seven_write_paths_after_guard(self):
        # 语义：七个写路由的引用都出现在守卫之后（路由表/分支均可）。
        guard = line_of("guard_error = self._write_guard(path, data)")
        for p in SEVEN_WRITE_PATHS:
            self.assertGreater(line_of("'%s'" % p, start=guard), guard, p)

    def test_03_guard_checks_origin_client_csrf_capability(self):
        start = line_of("def _write_guard(")
        self.assertGreater(start, 0)
        body = "\n".join(LINES[start - 1:start + 40])
        for needle in ("_origin_ok()", "_client_id()", "_csrf_ok()",
                       "X-Svc-Confirm", "REMOTE_ALWAYS_DENY_PATHS",
                       "_payload_capabilities(data)", "_local_capability_allowed()"):
            self.assertIn(needle, body, needle)

    def test_04_capability_scan_is_recursive(self):
        start = line_of("def _payload_capabilities(")
        self.assertGreater(start, 0)
        body = "\n".join(LINES[start - 1:start + 40])
        self.assertIn("isinstance", body)
        self.assertIn("x.items()", body)
        self.assertIn("walk(v,", body, "能力扫描必须递归进嵌套 patch/config")

    def test_05_restore_uses_local_backup_only(self):
        start = line_of("def restore_entry(")
        self.assertGreater(start, 0)
        body = "\n".join(LINES[start - 1:start + 30])
        self.assertIn("restore_backup(kind, backup_name)", body)
        self.assertIn("/api/restore", TEXT)
        self.assertIn("REMOTE_ALWAYS_DENY_PATHS", TEXT)

    # ---- 2. B3 Cookie 写入端 quote / 读取端 unquote 对称 ----
    def test_06_cookie_read_end_unquotes(self):
        start = line_of("def _cookie(self, name)")
        self.assertGreater(start, 0)
        body = "\n".join(LINES[start - 1:start + 10])
        self.assertIn("urllib.parse.unquote(v.strip())", body)

    def test_07_cookie_write_read_roundtrip(self):
        self.assertRegex(TEXT, r"(K\.)?urllib\.parse\.quote\((K\.)?_new_session\(\), safe=['\"]{2}\)")
        for _ in range(64):
            v = secrets.token_urlsafe(32)
            self.assertNotIn("%", v)
            self.assertEqual(urllib.parse.unquote(urllib.parse.quote(v, safe="")), v)
        self.assertIn(r"[A-Za-z0-9_-]{16,128}", TEXT)
        self.assertIn(r"[A-Za-z0-9_-]{6,64}", TEXT)
        for _ in range(64):
            v = secrets.token_urlsafe(24)
            self.assertEqual(urllib.parse.unquote(v), v)

    # ---- 3. 环境变量 / 启动参数是否覆盖 settings.json ----
    def test_08_no_environment_override_of_settings(self):
        self.assertNotRegex(TEXT, r"os\.environ")
        self.assertNotRegex(TEXT, r"os\.getenv")
        start = line_of("def load_settings():")
        self.assertGreater(start, 0)
        body = "\n".join(LINES[start - 1:start + 40])
        self.assertNotRegex(body, r"environ|getenv")
        self.assertRegex(body, r"open\((K\.)?SETTINGS_FILE, encoding=")

    def test_09_startup_args_only_no_browser(self):
        self.assertNotIn("argparse", TEXT)
        self.assertRegex(TEXT, r"['\"]--no-browser['\"] not in (K\.)?sys\.argv")
        for flag in ('"--host"', '"--port"', '"--config"', '"--settings"'):
            self.assertNotIn(flag, TEXT)

    def test_10_settings_keys_unchanged(self):
        _sp = ROOT / "config/settings.json"
        if not _sp.exists():
            self.skipTest("CI 无 settings.json")
        cfg = json.loads(_sp.read_text(encoding="utf-8-sig"))
        self.assertEqual(cfg.get("host"), "0.0.0.0")
        self.assertTrue(cfg.get("lanAccess"))
        self.assertFalse(cfg.get("allowRemotePluginEdits"))
        self.assertFalse(cfg.get("allowLocalArbitraryCommands"))
        self.assertEqual(cfg.get("allowedReadPaths"), [])

    def test_11_no_plaintext_credential_in_settings(self):
        _sp = ROOT / "config/settings.json"
        if not _sp.exists():
            self.skipTest("CI 无 settings.json")
        cfg = json.loads(_sp.read_text(encoding="utf-8-sig"))
        for k in ("accessToken", "apiKey", "password", "token"):
            self.assertNotIn(k, cfg)

    # ---- 4. safe_plugin_id 严格程度（stage1 复核结论固化）----
    def test_12_safe_plugin_id_strict_fullmatch(self):
        start = line_of("def safe_plugin_id(")
        self.assertGreater(start, 0)
        body = "\n".join(LINES[start - 1:start + 8])
        self.assertIn("re.fullmatch(", body, "stage1 已收紧为全串严格匹配")
        self.assertIn(r"[A-Za-z0-9_-]{1,60}", body)


if __name__ == "__main__":
    unittest.main()
