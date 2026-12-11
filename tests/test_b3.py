# -*- coding: utf-8 -*-
"""B3 回归用例：SSRF 收口、显式端点、解析后 IP 校验、仓库校验、
更新来源权限分离、固定连接 IP、代理不改变目标校验。"""
import importlib.util, os, shutil, sys, tempfile, unittest, uuid
from pathlib import Path
from unittest import mock


def _svc_aggregate_source(_root):
    import importlib.util as _ilu
    _sp = _ilu.spec_from_file_location("_svc_src", str(_root / "app" / "source.py"))
    _mo = _ilu.module_from_spec(_sp)
    _sp.loader.exec_module(_mo)
    return _mo.text()


ROOT = Path(__file__).resolve().parents[1]
BASE = Path(os.environ.get("SVC_TEST_TEMP") or tempfile.gettempdir())
ISO = BASE / ("svc-b3-" + uuid.uuid4().hex[:10])
shutil.copytree(ROOT, ISO, ignore=shutil.ignore_patterns(
    ".trae", ".git", "__pycache__", "*.pyc", "backups", "cache", "svc-dashboard.log"))
spec = importlib.util.spec_from_file_location("svc_b3_" + uuid.uuid4().hex[:6],
                                              ISO / "svc_dashboard.py")
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
TEXT = _svc_aggregate_source(ROOT)

PUBLIC_IP = "8.8.8.8"      # 公网地址，用于模拟正常 DNS 解析
PRIVATE_IP = "10.0.0.5"    # 私网地址，用于模拟 DNS rebinding

def _dns(ip):
    def f(*a, **k):
        return [(2, 1, 6, "", (ip, 0))]
    return f

class TestB3(unittest.TestCase):
    def setUp(self):
        mod._DNS_CACHE.clear()
        mod._DECLARED_EPS_CACHE["mtime"] = None
        mod._DECLARED_EPS_CACHE["value"] = frozenset()

    def test_b301_declared_endpoints_present(self):
        eps = mod._declared_local_endpoints()
        self.assertIn(("127.0.0.1", 8384), eps)
        self.assertIn(("127.0.0.1", 19099), eps)

    def test_b302_declared_local_endpoint_allowed(self):
        self.assertTrue(mod._host_allowed("http://127.0.0.1:8384/rest/system/status"))
        self.assertTrue(mod._host_allowed("http://127.0.0.1:19099/"))

    def test_b303_undeclared_local_port_rejected(self):
        self.assertFalse(mod._host_allowed("http://127.0.0.1:12345/"))
        # Clash 兼容面板外部控制器 9999 是有意内置放行（LOCAL_DATA_ENDPOINTS）
        self.assertTrue(mod._host_allowed("http://localhost:9999/"))

    def test_b304_private_ip_rejected(self):
        self.assertFalse(mod._host_allowed("http://192.168.99.1/"))
        self.assertFalse(mod._host_allowed("http://10.1.2.3/"))

    def test_b305_linklocal_and_loopback_rejected(self):
        self.assertFalse(mod._host_allowed("http://169.254.1.1/"))
        self.assertFalse(mod._host_allowed("http://127.0.0.2/"))

    def test_b306_non_http_scheme_rejected(self):
        self.assertFalse(mod._host_allowed("file:///etc/passwd"))
        self.assertFalse(mod._host_allowed("gopher://127.0.0.1/"))

    def test_b307_whitelisted_domain_allowed_with_public_dns(self):
        with mock.patch.object(mod.socket, "getaddrinfo", side_effect=_dns(PUBLIC_IP)):
            self.assertTrue(mod._host_allowed("https://api.github.com/"))

    def test_b308_whitelisted_domain_resolving_private_rejected(self):
        with mock.patch.object(mod.socket, "getaddrinfo", side_effect=_dns(PRIVATE_IP)):
            self.assertFalse(mod._host_allowed("https://api.github.com/"))

    def test_b309_dns_failure_conservatively_rejected(self):
        with mock.patch.object(mod.socket, "getaddrinfo", side_effect=OSError("no dns")):
            self.assertFalse(mod._host_allowed("https://api.github.com/"))

    def test_b310_unlisted_domain_rejected(self):
        with mock.patch.object(mod.socket, "getaddrinfo", side_effect=_dns(PUBLIC_IP)):
            self.assertFalse(mod._host_allowed("https://evil.example.com/"))

    def test_b311_repo_url_validation(self):
        ok, _ = mod._repo_url_ok("https://raw.githubusercontent.com/Tamwai/x/main")
        self.assertTrue(ok)
        for bad in ("http://127.0.0.1:8384/x", "ftp://example.com/x",
                    "https://user:pw@example.com/x", "http://localhost/x"):
            ok, why = mod._repo_url_ok(bad)
            self.assertFalse(ok, bad)
            self.assertTrue(why)

    def test_b312_save_repos_rejects_bad_url_without_writing(self):
        ok, why = mod.save_repos(["http://127.0.0.1:8384/x"])
        self.assertFalse(ok)
        self.assertIn("IP", why)

    def test_b313_update_source_separation(self):
        with mock.patch.object(mod.socket, "getaddrinfo", side_effect=_dns(PUBLIC_IP)):
            ok, _ = mod._update_source_allowed("https://raw.githubusercontent.com/x")
            self.assertTrue(ok)
            ok, why = mod._update_source_allowed("http://127.0.0.1:8384/x")
            self.assertFalse(ok)
            self.assertIn("白名单", why)
            ok, _ = mod._update_source_allowed("https://evil.example.com/x")
            self.assertFalse(ok)
            ok, _ = mod._update_source_allowed("")
            self.assertTrue(ok)

    def test_b314_pinned_ip(self):
        with mock.patch.object(mod.socket, "getaddrinfo", side_effect=_dns(PUBLIC_IP)):
            self.assertEqual(mod._pinned_ip_for("https://api.github.com/x"), PUBLIC_IP)
        self.assertIsNone(mod._pinned_ip_for("http://127.0.0.1:8384/x"))

    def test_b315_pinned_connection_classes(self):
        self.assertTrue(issubclass(mod._PinnedHTTPConnection, mod.http.client.HTTPConnection))
        self.assertTrue(issubclass(mod._PinnedHTTPSConnection, mod.http.client.HTTPSConnection))
        self.assertTrue(issubclass(mod._PinnedHTTPHandler, mod.urllib.request.HTTPHandler))
        self.assertTrue(issubclass(mod._PinnedHTTPSHandler, mod.urllib.request.HTTPSHandler))
        c = mod._PinnedHTTPConnection("api.github.com", pinned_ip=PUBLIC_IP)
        self.assertEqual(c._pinned_ip, PUBLIC_IP)

    def test_b316_open_checked_per_hop(self):
        self.assertTrue("if not _host_allowed(url):" in TEXT, "每跳主机校验")
        self.assertRegex(TEXT, r"url\s*=\s*(K\.)?urllib\.parse\.urljoin\(url, loc\)", "重定向目标重建")
        self.assertTrue("handlers = [_NoRedirect()]" in TEXT, "禁用自动重定向")
        self.assertTrue("_PinnedHTTPHandler(pinned)" in TEXT, "固定 IP handler 注入")

    def test_b317_proxy_does_not_bypass_target_check(self):
        self.assertTrue("proxies = _proxy_map(proxy)" in TEXT, "代理出口映射")
        seg = TEXT[TEXT.index("def _open_checked"):TEXT.index("def _http_get")]
        self.assertTrue("_host_allowed(url)" in seg, "目标校验在打开流程内")
        self.assertTrue("ProxyHandler(proxies)" in seg, "代理仅作用于出口")

    def test_b318_sha256_still_enforced(self):
        self.assertEqual(TEXT.count("if sha and _sha256(raw) != sha"), 2,
                         "插件/主题更新下载内容 sha256 实际比对仍存在")
        self.assertRegex(TEXT, r"raise ValueError\(['\"]已启用强制校验", "requireSha256 强制校验仍存在")

    def test_b319_update_branches_guarded(self):
        # 语义：插件/主题更新分支仍在，且各自调用来源校验。
        # 模块化后派发改为字典映射，不再有 elif 链写法。
        self.assertIn("/api/plugin/update", TEXT)
        self.assertIn("/api/theme/update", TEXT)
        import re as _re
        self.assertGreaterEqual(len(_re.findall(r"_update_source_allowed\(data\.get\(['\"]url['\"]\)\)", TEXT)), 2)

    def test_b320_redirect_cap_and_no_auto_redirect(self):
        self.assertTrue("class _NoRedirect" in TEXT, "禁用自动重定向类")
        self.assertTrue("max_redirects=3" in TEXT, "重定向跳数上限")

if __name__ == "__main__":
    unittest.main(verbosity=1)
