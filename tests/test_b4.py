# -*- coding: utf-8 -*-
"""B4 回归用例：P1-7 缓存与渲染优化。
在隔离副本中加载生产源码，验证 LRU/容量/键锁回收、settings/repos mtime 缓存、
写后失效、render_html 结果缓存与 key 绑定主题/语言/配置版本、渲染输出零变化。
"""
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import threading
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
BASE = Path(os.environ.get("SVC_TEST_TEMP") or __import__("tempfile").gettempdir())
WS = Path(os.environ.get("SVC_WS") or BASE)
TEXT = _svc_aggregate_source(ROOT)


def _load(tag, source=None):
    iso = BASE / ("svc-b4-%s-%s" % (tag, uuid.uuid4().hex[:8]))
    shutil.copytree(ROOT, iso, ignore=shutil.ignore_patterns(
        ".trae", ".git", "__pycache__", "*.pyc", "backups", "cache",
        "svc-dashboard.log", "tests", "tools", ".github"))
    # CI 无 settings.json：写入 fixture 使 file_sig 非空，缓存键断言可成立
    cfgf = iso / "config" / "settings.json"
    if not cfgf.exists():
        src = ROOT / "tests" / "fixtures" / "settings.ci.json"
        if src.exists():
            cfgf.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, cfgf)
    # CI 无 repositories.json：同上补 fixture 使 REPOS_CACHE 键非空
    repof = iso / "config" / "repositories.json"
    if not repof.exists():
        src = ROOT / "tests" / "fixtures" / "repositories.ci.json"
        if src.exists():
            repof.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, repof)
    if source is not None:
        (iso / "svc_dashboard.py").write_text(source, encoding="utf-8")
    name = "svc_b4_" + uuid.uuid4().hex[:6]
    spec = importlib.util.spec_from_file_location(name, iso / "svc_dashboard.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


mod = _load("current")

# 渲染输出基线：优先用 B4 改前备份的源码在独立副本中生成；缺失时退化为
# “缓存前后同一模块输出一致”，保证 CI 无备份目录也能运行。
_prev_html = None
_baseline_source = None
for cand in sorted(WS.glob("svc-dashboard-B4-backup-manifest.json"), reverse=True):
    try:
        info = json.loads(cand.read_text(encoding="utf-8"))
        p = Path(info["backup_dir"]) / "svc_dashboard.py"
        if p.exists():
            _baseline_source = p.read_text(encoding="utf-8")
            break
    except Exception:
        pass


def _sha(b):
    return hashlib.sha256(b).hexdigest()


class TestB4(unittest.TestCase):
    def setUp(self):
        with mod._cache_lock:
            mod._cache.clear()
            mod._cache_key_locks.clear()
        mod.SETTINGS_CACHE["key"] = None
        mod.SETTINGS_CACHE["value"] = None
        mod.REPOS_CACHE["key"] = None
        mod.REPOS_CACHE["value"] = None
        mod._invalidate_render_cache()

    # ---- 1. LRU 与容量 ----
    def test_b401_cache_is_ordereddict(self):
        self.assertIsInstance(mod._cache, __import__("collections").OrderedDict)

    def test_b402_cache_max_entries_defined(self):
        self.assertEqual(mod.CACHE_MAX_ENTRIES, 256)

    def test_b403_cached_hit_no_recompute(self):
        calls = []

        def fn():
            calls.append(1)
            return {"v": 42}

        a = mod.cached("k", 30.0, fn)
        b = mod.cached("k", 30.0, fn)
        self.assertIs(a, b)
        self.assertEqual(len(calls), 1)

    def test_b404_cached_ttl_expiry(self):
        calls = []

        def fn():
            calls.append(1)
            return len(calls)

        self.assertEqual(mod.cached("k", 0.001, fn), 1)
        time.sleep(0.02)
        self.assertEqual(mod.cached("k", 0.001, fn), 2)
        self.assertEqual(len(calls), 2)

    def test_b405_lru_eviction_caps_size(self):
        for i in range(mod.CACHE_MAX_ENTRIES + 40):
            mod.cached("k%04d" % i, 60.0, lambda i=i: i)
        with mod._cache_lock:
            self.assertLessEqual(len(mod._cache), mod.CACHE_MAX_ENTRIES)
            self.assertNotIn("k0000", mod._cache)
            self.assertIn("k%04d" % (mod.CACHE_MAX_ENTRIES + 39), mod._cache)

    def test_b406_key_locks_reclaimed_on_eviction(self):
        for i in range(mod.CACHE_MAX_ENTRIES + 40):
            mod.cached("k%04d" % i, 60.0, lambda i=i: i)
        with mod._cache_lock:
            self.assertNotIn("k0000", mod._cache_key_locks)
            self.assertLessEqual(len(mod._cache_key_locks), mod.CACHE_MAX_ENTRIES + 5)

    def test_b407_single_key_lock_serializes_one_key(self):
        calls = []
        gate = threading.Event()

        def fn():
            calls.append(1)
            gate.wait(0.5)
            return 1

        errs = []

        def worker():
            try:
                mod.cached("same", 60.0, fn)
            except Exception as e:
                errs.append(repr(e))

        ts = [threading.Thread(target=worker) for _ in range(6)]
        for t in ts:
            t.start()
        time.sleep(0.08)
        gate.set()
        for t in ts:
            t.join(2)
        self.assertEqual(errs, [])
        self.assertEqual(len(calls), 1)

    # ---- 2. settings / repos mtime 缓存 ----
    def test_b408_settings_cache_populated(self):
        s = mod.load_settings()
        self.assertIsInstance(s, dict)
        self.assertIsNotNone(mod.SETTINGS_CACHE["key"])
        self.assertIsInstance(mod.SETTINGS_CACHE["value"], dict)

    def test_b409_settings_cache_stable_key_and_isolation(self):
        s1 = mod.load_settings()
        k1 = mod.SETTINGS_CACHE["key"]
        s2 = mod.load_settings()
        self.assertEqual(k1, mod.SETTINGS_CACHE["key"])
        self.assertEqual(s1, s2)
        s1["__mutate__"] = 1
        self.assertNotIn("__mutate__", mod.load_settings())

    def test_b410_settings_cache_invalidate_forces_reread(self):
        mod.load_settings()
        mod._invalidate_settings_cache()
        self.assertIsNone(mod.SETTINGS_CACHE["key"])
        mod.load_settings()
        self.assertIsNotNone(mod.SETTINGS_CACHE["key"])

    def test_b411_repos_cache_populated_and_invalidated(self):
        r = mod.load_repos()
        self.assertIsInstance(r, list)
        self.assertIsNotNone(mod.REPOS_CACHE["key"])
        mod._invalidate_repos_cache()
        self.assertIsNone(mod.REPOS_CACHE["key"])
        mod.load_repos()
        self.assertIsNotNone(mod.REPOS_CACHE["key"])

    def test_b412_write_settings_invalidates_settings_and_render(self):
        mod.load_settings()
        mod.render_html()
        self.assertIsNotNone(mod.RENDER_CACHE["key"])
        with mod._store_lock:  # noqa: 与生产 _write_settings 同锁，验证写后失效
            mod._write_settings(dict(mod.load_settings()), backup=False)
        self.assertIsNone(mod.SETTINGS_CACHE["key"])
        self.assertIsNone(mod.RENDER_CACHE["key"])

    # ---- 3. render_html 结果缓存与 key 绑定 ----
    def test_b413_render_cache_key_has_theme_lang_config(self):
        key = mod._render_cache_key()
        flat = repr(key)
        self.assertIn("settings", flat)
        self.assertIn("settings_cfg_version", flat)
        self.assertIn("langs", flat)
        self.assertIn("i18n", flat)

    def test_b414_render_html_cached_same_bytes(self):
        a = mod.render_html()
        b = mod.render_html()
        self.assertEqual(a, b)
        self.assertEqual(_sha(a), _sha(b))
        self.assertIsNotNone(mod.RENDER_CACHE["key"])

    def test_b415_render_cache_invalidate_rebuilds(self):
        mod.render_html()
        mod._invalidate_render_cache()
        self.assertIsNone(mod.RENDER_CACHE["key"])
        self.assertIsNone(mod.RENDER_CACHE["value"])
        mod.render_html()
        self.assertIsNotNone(mod.RENDER_CACHE["key"])

    def test_b416_render_output_matches_pre_b4_baseline(self):
        global _prev_html
        cur = mod.render_html()
        if _baseline_source is None:
            # CI 无备份目录：退化为同模块缓存前后输出一致
            self.assertEqual(cur, mod.render_html())
            return
        if _prev_html is None:
            prev = _load("baseline", source=_baseline_source)
            _prev_html = prev.render_html()
        self.assertEqual(_sha(cur), _sha(_prev_html),
                         "render_html() 输出与 B4 改前基线不一致，按方案须回退")

    # ---- 4. 静态不变量（源码语义） ----
    def test_b417_b4_symbols_present(self):
        for s in ("_file_sig", "_invalidate_settings_cache", "_invalidate_repos_cache",
                  "_invalidate_render_cache", "_render_cache_key", "CACHE_MAX_ENTRIES",
                  "SETTINGS_CACHE", "REPOS_CACHE", "RENDER_CACHE"):
            self.assertIn(s, TEXT, s)

    def test_b418_host_allowed_uses_cached_loaders(self):
        self.assertIn("load_repos()", TEXT)
        self.assertIn("REPOS_CACHE", TEXT)
        self.assertIn("SETTINGS_CACHE", TEXT)

    def test_b419_no_new_third_party_import(self):
        self.assertIn("import collections", TEXT)
        self.assertNotIn("import cachetools", TEXT)
        self.assertNotIn("import functools", TEXT)

    def test_b420_routes_and_config_unchanged(self):
        import ast
        import re
        tree = ast.parse(TEXT)
        routes = []
        for c in tree.body:
            if isinstance(c, ast.ClassDef) and c.name == "Handler":
                for n in c.body:
                    if isinstance(n, ast.FunctionDef) and n.name in ("do_GET", "do_POST"):
                        seg = ast.get_source_segment(TEXT, n) or ""
                        routes += re.findall(r"['\"](/api/[^'\"]*)['\"]", seg)
        self.assertGreaterEqual(len(routes), 55)
        _sp = ROOT / "config" / "settings.json"
        if not _sp.exists():
            self.skipTest("CI 无 settings.json")
        cfg = json.loads(_sp.read_text(encoding="utf-8-sig"))
        self.assertEqual(cfg.get("host"), "0.0.0.0")
        self.assertIs(cfg.get("lanAccess"), True)
        self.assertIs(cfg.get("allowRemotePluginEdits"), False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
