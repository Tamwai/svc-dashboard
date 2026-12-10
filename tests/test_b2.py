# -*- coding: utf-8 -*-
"""B2 回归用例：读取上限、刷新冷却、POST 限流、429 响应、连接数上限。"""
import importlib.util, os, shutil, sys, tempfile, unittest, uuid
from pathlib import Path


def _svc_aggregate_source(_root):
    import importlib.util as _ilu
    _sp = _ilu.spec_from_file_location("_svc_src", str(_root / "app" / "source.py"))
    _mo = _ilu.module_from_spec(_sp)
    _sp.loader.exec_module(_mo)
    return _mo.text()

ROOT = Path(__file__).resolve().parents[1]
BASE = Path(os.environ.get("SVC_TEST_TEMP") or tempfile.gettempdir())
ISO = BASE / ("svc-b2-" + uuid.uuid4().hex[:10])
shutil.copytree(ROOT, ISO, ignore=shutil.ignore_patterns(
    ".trae", ".git", "__pycache__", "*.pyc", "backups", "cache", "svc-dashboard.log"))
spec = importlib.util.spec_from_file_location("svc_b2_" + uuid.uuid4().hex[:6],
                                              ISO / "svc_dashboard.py")
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
TEXT = _svc_aggregate_source(ROOT)


def _func_body(text, name):
    """取顶层函数的源码片段（模块化后函数体位置会变，按定义定位）。"""
    i = text.find("def %s(" % name)
    if i < 0:
        return ""
    j = text.find("\ndef ", i + 1)
    return text[i:j if j > 0 else len(text)]


class TestB2(unittest.TestCase):
    def test_b01_constants_present(self):
        self.assertEqual(mod.HTTP_MAX_BYTES, 2_000_000)
        self.assertEqual(mod.FILE_MAX_BYTES, 2_000_000)
        self.assertEqual(mod.MAX_CONNECTIONS, 64)
        self.assertGreater(mod.REFRESH_COOLDOWN, 0)

    def test_b02_refresh_first_allowed(self):
        mod._REFRESH_LAST = 0.0
        ok, wait = mod._refresh_allow()
        self.assertTrue(ok)

    def test_b03_refresh_cooldown_rejects(self):
        ok, wait = mod._refresh_allow()
        self.assertFalse(ok)
        self.assertGreater(wait, 0)

    def test_b04_refresh_recovers_after_window(self):
        old = mod.REFRESH_COOLDOWN
        mod.REFRESH_COOLDOWN = 0.01
        try:
            import time
            time.sleep(0.02)
            ok, wait = mod._refresh_allow()
            self.assertTrue(ok)
        finally:
            mod.REFRESH_COOLDOWN = old

    def test_b05_post_rate_allows_then_rejects(self):
        mod._POST_RATE_HITS.clear()
        ip = "203.0.113.77"
        for i in range(mod.POST_RATE_MAX):
            self.assertTrue(mod._post_rate_allow(ip), "第 %d 次应放行" % i)
        self.assertFalse(mod._post_rate_allow(ip), "超过上限应拒绝")

    def test_b06_post_rate_per_ip_isolated(self):
        self.assertTrue(mod._post_rate_allow("203.0.113.78"))

    def test_b07_post_rate_map_bounded(self):
        for i in range(1030):
            mod._post_rate_allow("198.51.100.%d" % (i % 250))
        self.assertLessEqual(len(mod._POST_RATE_HITS), 1024)

    def test_b08_http_get_stream_cap(self):
        # 语义：_http_get 必须限制读取量，超限时拒绝。
        # 旧版流式分块累加，模块化版改为 read(max_bytes+1) 一次读后判断，二者等价。
        body = _func_body(TEXT, "_http_get")
        self.assertTrue(body)
        self.assertIn("max_bytes", body)
        self.assertRegex(body, r"read\([^)]*max_bytes\s*\+\s*1")
        self.assertRegex(body, r"len\([^)]*\)\s*>\s*max_bytes")
        self.assertIn("响应过大", body)

    def test_b09_file_step_stream_cap(self):
        # 语义：file 步骤读取必须受 FILE_MAX_BYTES 上限约束（模块化版带 K. 前缀）。
        self.assertIn("FILE_MAX_BYTES", TEXT)
        self.assertRegex(TEXT, r"(K\.)?FILE_MAX_BYTES\s*\+\s*1")
        self.assertNotIn("raw = resolved.read_text(", TEXT)

    def test_b10_status_429_support(self):
        self.assertIn("def _json(self, obj, status=200)", TEXT)
        self.assertIn("def _send(self, body, ctype, headers=None, status=200)", TEXT)
        self.assertIn('status=429', TEXT)
        self.assertIn("self.send_response(status)", TEXT)

    def test_b11_server_connection_cap(self):
        self.assertTrue(hasattr(mod.DashboardServer, "process_request"))
        self.assertTrue(hasattr(mod.DashboardServer, "process_request_thread"))
        self.assertIn("_CONN_SEMAPHORE.acquire(blocking=False)", TEXT)

    def test_b12_routes_unchanged(self):
        # 语义：/api/refresh 路由仍在，且 API 路由字面量数量不减少。
        # 模块化后派发从 elif 链改为字典，不再有固定写法。
        import re as _re
        self.assertIn("/api/refresh", TEXT)
        n = len(_re.findall(r"['\"]/api/[A-Za-z0-9_/-]+['\"]", TEXT))
        self.assertGreaterEqual(n, 55, "API 路由字面量数量不足: %d" % n)

if __name__ == "__main__":
    unittest.main(verbosity=2)
