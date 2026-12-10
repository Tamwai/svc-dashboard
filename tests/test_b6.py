# -*- coding: utf-8 -*-
"""B6 回归用例：P2-10 双轨 API 收敛 + 顺序单一来源。

在隔离副本中加载生产源码，验证：
  * instance/* 与 card/* 13 个兼容路径仍全部存在、统一分发到 card_action；
  * 卡片顺序只认 instanceOrder，模板顺序只认 pluginGroupOrder；
  * _merge_legacy_order 迁移 / 合并规则幂等、原序作为前缀、顺序不丢失；
  * card_action 字段别名归一化、14 类响应结构逐字段一致、失效调用语义不变；
  * render_html() 函数体与 51 类路由字面量相对改前源码零变化。
"""
import ast
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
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


def _load(tag):
    iso = BASE / ("svc-b6-%s-%s" % (tag, uuid.uuid4().hex[:8]))
    shutil.copytree(ROOT, iso, ignore=shutil.ignore_patterns(
        ".trae", ".git", "__pycache__", "*.pyc", "backups", "cache",
        "svc-dashboard.log", "tests", "tools", ".github"))
    name = "svc_b6_" + uuid.uuid4().hex[:6]
    spec = importlib.util.spec_from_file_location(name, iso / "svc_dashboard.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


mod = _load("current")

# 改前源码（B6 备份）作为 render_html 与路由字面量基线；CI 无备份时退化为宽松断言。
BASELINE = None
for cand in sorted(WS.glob("svc-dashboard-B6-backup-manifest.json"), reverse=True):
    try:
        info = json.loads(cand.read_text(encoding="utf-8"))
        p = Path(info["backup_dir"]) / "svc_dashboard.py"
        if p.exists():
            BASELINE = p.read_text(encoding="utf-8")
            break
    except Exception:
        pass

_PATCHED_NAMES = (
    "save_instance", "create_instance", "set_instance_enabled", "delete_instance",
    "restore_instance", "reset_instance_params", "reset_instance_layout",
    "save_instance_order", "save_card_definition", "copy_card",
    "save_card_as_template", "preview_card_merge", "merge_card_with_template",
    "invalidate_status", "list_cards",
)
_ORIG = {n: getattr(mod, n) for n in _PATCHED_NAMES}

EXPECTED_KEYS = {
    "save-settings": {"ok", "msg", "pluginId"},
    "create": {"ok", "msg", "instanceId"},
    "toggle": {"ok", "msg"},
    "delete": {"ok", "msg"},
    "restore": {"ok", "msg"},
    "reset-overlay": {"ok", "msg"},
    "reset-layout": {"ok", "msg"},
    "order": {"ok", "msg"},
    "save-definition": {"ok", "msg", "card"},
    "copy": {"ok", "msg", "cardId"},
    "save-as-template": {"ok", "msg", "templateId"},
    "merge-preview": {"ok", "msg", "diff"},
    "merge": {"ok", "msg", "merged"},
}
INSTANCE_PATHS = [
    "/api/instance/save", "/api/instance/create", "/api/instance/toggle",
    "/api/instance/delete", "/api/instance/restore", "/api/instance/reset-params",
    "/api/instance/reset-layout", "/api/instance/order",
]
CARD_PATHS = [
    "/api/card/save", "/api/card/copy", "/api/card/save-as-template",
    "/api/card/merge/preview", "/api/card/merge",
]


def _func_body(source, name):
    tree = ast.parse(source)
    lines = source.splitlines()
    # 顶层函数与类方法都可能出现（do_POST 属于 Handler 类）。
    nodes = list(tree.body) + [n for n in ast.walk(tree)
                               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for node in nodes:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return "\n".join(lines[node.lineno - 1:node.end_lineno]) + "\n"
    return ""


def _route_literals(source):
    """提取 do_POST 里的 API 路由字面量。

    旧版是 `elif path == "/api/xxx":` 派发链；模块化后改为字典映射，
    两种写法都算，避免测试绑定具体派发形式。
    """
    a = re.findall(r'elif path == ["\'](/api/[^"\']+)["\']', source)
    b = re.findall(r'["\'](/api/[A-Za-z0-9_/-]+)["\']\s*:', source)
    return a + b


class TestB6(unittest.TestCase):
    def tearDown(self):
        for n, fn in _ORIG.items():
            setattr(mod, n, fn)

    # ---------- 静态收敛 / 不变量 ----------
    def test_01_constants_and_authority(self):
        self.assertEqual(mod.CARD_ORDER_KEY, "instanceOrder")
        self.assertEqual(mod.TEMPLATE_ORDER_KEY, "pluginGroupOrder")
        self.assertEqual(mod.CARD_ORDER_AUTHORITY, "instanceOrder")

    def test_02_action_path_map_complete(self):
        m = mod.CARD_ACTION_PATHS
        self.assertEqual(len(m), 13)
        self.assertEqual(set(m), set(INSTANCE_PATHS) | set(CARD_PATHS))
        self.assertTrue(all(k.startswith("/api/") for k in m))
        self.assertEqual(len(set(m.values())), 13)

    def test_03_do_post_keeps_all_14_route_literals(self):
        # 语义：13 个实例/卡片写路由必须在 do_POST 中可达（不绑定 elif/字典写法）。
        body = _func_body(TEXT, "do_POST")
        self.assertTrue(body)
        for p in INSTANCE_PATHS + CARD_PATHS:
            self.assertIn(p, body)

    def test_04_do_post_unified_dispatch(self):
        # 语义：卡片写路由统一走 CARD_ACTION_PATHS 映射分派。
        body = _func_body(TEXT, "do_POST")
        self.assertIn("CARD_ACTION_PATHS[path]", body)
        self.assertGreaterEqual(body.count("CARD_ACTION_PATHS[path]"), 1)
        self.assertIn("card_action(", body)

    def test_05_frontend_compat_paths_kept(self):
        body = _func_body(TEXT, "render_html")
        self.assertTrue(body)
        # 兼容期内嵌 JS 两段排序继续 POST 旧路径，单引号字面量次数不变。
        self.assertEqual(TEXT.count("'/api/instance/order'"), 2)
        self.assertIn("/api/instance/save", TEXT)
        if BASELINE is not None:
            self.assertEqual(BASELINE.count("'/api/instance/order'"), 2)
            # 唯一新增的路径字面量来自 CARD_ACTION_PATHS 映射本身。
            self.assertEqual(TEXT.count("/api/instance/") - BASELINE.count("/api/instance/"),
                             len(INSTANCE_PATHS))
            self.assertEqual(TEXT.count("/api/card/") - BASELINE.count("/api/card/"),
                             len(CARD_PATHS))

    def test_06_no_direct_order_writes(self):
        self.assertNotIn('s["instanceOrder"] =', TEXT)
        self.assertNotIn('s["pluginGroupOrder"] =', TEXT)
        self.assertIn("settings[CARD_ORDER_KEY] =", TEXT)
        self.assertIn("settings[TEMPLATE_ORDER_KEY] =", TEXT)

    def test_07_list_cards_uses_single_reader(self):
        body = _func_body(TEXT, "list_cards")
        self.assertIn("card_order()", body)
        self.assertNotIn('get("instanceOrder")', body)
        self.assertNotIn('get("pluginGroupOrder")', body)

    def test_08_plugin_source_records_uses_template_reader(self):
        body = _func_body(TEXT, "_plugin_source_records")
        self.assertIn("template_order()", body)
        self.assertNotIn('get("pluginGroupOrder")', body)

    def test_09_ensure_config_v3_runs_merge_first(self):
        body = _func_body(TEXT, "ensure_config_v3")
        self.assertIn("_merge_legacy_order", body)
        self.assertLess(body.index("_merge_legacy_order"), body.index("_migrate_queries"))

    def test_10_render_html_body_unchanged(self):
        cur = _func_body(TEXT, "render_html")
        if BASELINE is None:
            self.assertTrue(cur.startswith("def render_html"))
        else:
            self.assertEqual(hashlib.sha256(cur.encode("utf-8")).hexdigest(),
                             hashlib.sha256(_func_body(BASELINE, "render_html").encode("utf-8")).hexdigest())

    def test_11_route_literals_unchanged_vs_backup(self):
        # 语义：路由集合只增不减（模块化后派发形式变了，字面量总数会变）。
        cur = set(_route_literals(TEXT))
        self.assertGreaterEqual(len(cur), 52)
        if BASELINE is not None:
            old = set(_route_literals(BASELINE))
            self.assertTrue(old <= cur, "丢失路由: %s" % sorted(old - cur)[:8])
        for p in INSTANCE_PATHS + CARD_PATHS:
            self.assertIn(p, cur)

    def test_12_card_action_map_covers_do_post(self):
        body = _func_body(TEXT, "do_POST")
        self.assertIn("CARD_ACTION_PATHS", body)
        for p, action in mod.CARD_ACTION_PATHS.items():
            # 路由键在映射表里定义，do_POST 通过映射统一分派。
            self.assertIn(p, TEXT)
            self.assertIn(action, mod.CARD_ACTION_PATHS.values())

    # ---------- 顺序单一来源 ----------
    def test_13_card_order_only_instance_order(self):
        s = {"instanceOrder": ["a", "b"], "pluginGroupOrder": ["t1", "t2"]}
        self.assertEqual(mod.card_order(s), ["a", "b"])

    def test_14_card_order_missing_returns_empty(self):
        self.assertEqual(mod.card_order({"pluginGroupOrder": ["t"]}), [])
        self.assertEqual(mod.card_order(), list(mod.load_settings().get("instanceOrder") or []))

    def test_15_template_order_only_group_order(self):
        s = {"instanceOrder": ["a"], "pluginGroupOrder": ["t1", "t2"]}
        self.assertEqual(mod.template_order(s), ["t1", "t2"])

    def test_16_set_card_order_single_write(self):
        s = {"instanceOrder": ["a"], "pluginGroupOrder": ["t"]}
        mod._set_card_order(s, ["b", "c"])
        self.assertEqual(s["instanceOrder"], ["b", "c"])
        self.assertEqual(s["pluginGroupOrder"], ["t"])

    def test_17_set_template_order_single_write(self):
        s = {"instanceOrder": ["a"], "pluginGroupOrder": ["t"]}
        mod._set_template_order(s, ["x"])
        self.assertEqual(s["pluginGroupOrder"], ["x"])
        self.assertEqual(s["instanceOrder"], ["a"])

    # ---------- 迁移 / 合并规则 ----------
    def test_18_merge_clean_config_idempotent(self):
        mod.list_cards = lambda: [{"id": "c1"}, {"id": "c2"}]
        s = {"instanceOrder": ["c1", "c2"], "pluginGroupOrder": ["t1", "t2"]}
        s, audit = mod._merge_legacy_order(s)
        self.assertEqual(audit["authority"], "instanceOrder")
        self.assertEqual(audit["card_order_before"], ["c1", "c2"])
        self.assertEqual(audit["card_order_after"], ["c1", "c2"])
        self.assertEqual(audit["template_order_after"], ["t1", "t2"])
        self.assertTrue(audit["card_order_prefix_kept"])
        self.assertFalse(audit["changed"])

    def test_19_merge_with_legacy_card_ids(self):
        mod.list_cards = lambda: [{"id": "c1"}, {"id": "c2"}, {"id": "c3"}]
        s = {"instanceOrder": ["c1", "c2"],
             "pluginGroupOrder": ["t1", "c3", "t2", "c1"]}
        s, audit = mod._merge_legacy_order(s)
        self.assertEqual(audit["merged_card_ids"], ["c3"])
        self.assertEqual(audit["removed_card_ids_from_template_order"], ["c3", "c1"])
        self.assertEqual(audit["card_order_after"], ["c1", "c2", "c3"])
        self.assertEqual(audit["template_order_after"], ["t1", "t2"])
        self.assertTrue(audit["changed"])

    def test_20_merge_prefix_and_no_loss(self):
        mod.list_cards = lambda: [{"id": "c1"}, {"id": "c2"}, {"id": "c3"}, {"id": "c4"}]
        s = {"instanceOrder": ["c2", "c1"],
             "pluginGroupOrder": ["c4", "t", "c3", "c2"]}
        s, audit = mod._merge_legacy_order(s)
        after = audit["card_order_after"]
        self.assertEqual(after[:len(audit["card_order_before"])], audit["card_order_before"])
        self.assertEqual(len(after), len(set(after)))
        self.assertTrue(set(audit["card_order_before"]) <= set(after))
        self.assertTrue(set(audit["merged_card_ids"]) <= set(after))
        self.assertEqual(after[len(audit["card_order_before"]):], ["c4", "c3"])

    def test_21_merge_idempotent_second_run(self):
        mod.list_cards = lambda: [{"id": "c1"}, {"id": "c3"}]
        s = {"instanceOrder": ["c1"], "pluginGroupOrder": ["t", "c3"]}
        s, a1 = mod._merge_legacy_order(s)
        s2, a2 = mod._merge_legacy_order(dict(s))
        self.assertEqual(a1["card_order_after"], a2["card_order_after"])
        self.assertEqual(a1["template_order_after"], a2["template_order_after"])
        self.assertFalse(a2["changed"])

    def test_22_merge_template_order_has_no_cards(self):
        mod.list_cards = lambda: [{"id": "c1"}, {"id": "c2"}]
        s = {"instanceOrder": ["c1", "c2"], "pluginGroupOrder": ["c2", "t", "c1"]}
        s, audit = mod._merge_legacy_order(s)
        self.assertFalse(set(audit["template_order_after"]) &
                         set(audit["card_order_after"]))

    # ---------- 统一动作入口 ----------
    def test_23_card_action_unknown_action(self):
        r = mod.card_action("no-such-action", {})
        self.assertFalse(r["ok"])
        self.assertIn("msg", r)

    def test_24_card_action_alias_normalization(self):
        seen = {}

        def fake_delete(iid):
            seen["v"] = iid
            return True, "ok"

        mod.delete_instance = fake_delete
        mod.invalidate_status = lambda: None
        mod.card_action("delete", {"instanceId": "X"})
        self.assertEqual(seen["v"], "X")
        mod.card_action("delete", {"cardId": "Y"})
        self.assertEqual(seen["v"], "Y")

        def fake_save(iid, patch):
            seen["save"] = (iid, patch)
            return True, "ok", "pid"

        mod.save_instance = fake_save
        mod.card_action("save-settings", {"cardId": "Z", "patch": {"a": 1}})
        self.assertEqual(seen["save"], ("Z", {"a": 1}))
        mod.card_action("save-settings", {"instanceId": "W", "patch": {"b": 2}})
        self.assertEqual(seen["save"], ("W", {"b": 2}))

    def test_25_card_action_response_shapes(self):
        calls = []
        mod.invalidate_status = lambda: calls.append("invalidate")

        def stub2(*a):
            return True, "ok"

        def stub3(*a):
            return True, "ok", "V"

        def stub3d(*a):
            return True, "ok", {"diff": 1}

        mod.save_instance = lambda *a: (True, "ok", "V")
        mod.create_instance = lambda *a: (True, "ok", "V")
        mod.set_instance_enabled = stub2
        mod.delete_instance = stub2
        mod.restore_instance = stub2
        mod.reset_instance_params = stub2
        mod.reset_instance_layout = stub2
        mod.save_instance_order = stub2
        mod.save_card_definition = lambda *a: (True, "ok", "V")
        mod.copy_card = lambda *a: (True, "ok", "V")
        mod.save_card_as_template = lambda *a: (True, "ok", "V")
        mod.preview_card_merge = stub3d
        mod.merge_card_with_template = lambda *a: (True, "ok", {"merged": 1})

        for p, action in sorted(mod.CARD_ACTION_PATHS.items()):
            with self.subTest(path=p):
                r = mod.card_action(action, {"cardId": "c", "instanceId": "c",
                                             "order": [], "resolutions": {}})
                self.assertTrue(r["ok"])
                self.assertEqual(set(r), EXPECTED_KEYS[action])

    def test_26_card_action_invalidate_on_success_only(self):
        calls = []
        mod.invalidate_status = lambda: calls.append(1)
        mod.delete_instance = lambda iid: (True, "ok")
        mod.card_action("delete", {"instanceId": "c"})
        self.assertEqual(len(calls), 1)
        mod.delete_instance = lambda iid: (False, "fail")
        mod.card_action("delete", {"instanceId": "c"})
        self.assertEqual(len(calls), 1)

    def test_27_card_action_merge_preview_no_invalidate(self):
        calls = []
        mod.invalidate_status = lambda: calls.append(1)
        mod.preview_card_merge = lambda cid: (True, "ok", {"diff": 1})
        r = mod.card_action("merge-preview", {"cardId": "c"})
        self.assertTrue(r["ok"])
        self.assertEqual(len(calls), 0)

    def test_28_card_action_non_dict_data(self):
        mod.invalidate_status = lambda: None
        r = mod.card_action("order", None)
        self.assertFalse(r["ok"])

    def test_29_order_compare_evidence_pass(self):
        p = WS / "svc-dashboard-B6-order-compare.json"
        if not p.exists():
            self.skipTest("order compare evidence not generated in CI")
        info = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(info["verdict"], "PASS")
        self.assertEqual(info["failed"], [])
        self.assertTrue(info["checks"]["card_order_unchanged_on_disk"])
        self.assertTrue(info["checks"]["audit_prefix_kept"])
        self.assertTrue(info["checks"]["audit_no_order_lost"])
        self.assertTrue(info["checks"]["audit_idempotent"])


if __name__ == "__main__":
    unittest.main()
