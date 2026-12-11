# -*- coding: utf-8 -*-
"""B5 回归用例：P1-8 采集线程池 per-plugin 超时预算、优先级、熔断态、显式 shutdown。

在隔离副本中加载生产源码，验证预算折算、熔断开合/半开、超时与熔断卡片状态、
熔断路径状态一致性、步骤预算拦截、main 退出关停，以及渲染/路由/配置不变量。
"""
import ast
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
    iso = BASE / ("svc-b5-%s-%s" % (tag, uuid.uuid4().hex[:8]))
    shutil.copytree(ROOT, iso, ignore=shutil.ignore_patterns(
        ".trae", ".git", "__pycache__", "*.pyc", "backups", "cache",
        "svc-dashboard.log", "tests", "tools", ".github"))
    if source is not None:
        (iso / "svc_dashboard.py").write_text(source, encoding="utf-8")
    name = "svc_b5_" + uuid.uuid4().hex[:6]
    spec = importlib.util.spec_from_file_location(name, iso / "svc_dashboard.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


mod = _load("current")


def cfg(pid="p1", inst="p1#a", **kw):
    d = {"name": "N", "label": "L", "pluginId": pid, "instanceId": inst,
         "_name": "N", "_label": "L", "_pluginId": pid, "_instanceId": inst,
         "_targetKey": "default", "_state": "active", "_lang": "zh",
         "targetKey": "default", "steps": [], "process": {}}
    d.update(kw)
    return d


def _sha(b):
    return hashlib.sha256(b).hexdigest()


# B5 改前源码（B4 末状态）作为 render_html 输出基线；CI 无备份时退化为输出稳定断言。
_baseline_source = None
for cand in sorted(WS.glob("svc-dashboard-B5-backup-manifest.json"), reverse=True):
    try:
        info = json.loads(cand.read_text(encoding="utf-8"))
        p = Path(info["backup_dir"]) / "svc_dashboard.py"
        if p.exists():
            _baseline_source = p.read_text(encoding="utf-8")
            break
    except Exception:
        pass


class TestB5(unittest.TestCase):
    def setUp(self):
        mod._circuit_reset()
        mod._collect_pool_shutdown = False
        self._orig_safe = mod._safe_collect
        self._orig_pool = mod._collect_pool
        self.addCleanup(self._restore)

    def _restore(self):
        mod._safe_collect = self._orig_safe
        mod._collect_pool = self._orig_pool
        mod._collect_pool_shutdown = False
        mod._circuit_reset()

    # 1. 常量
    def test_b501_budget_constants(self):
        self.assertGreater(mod.PLUGIN_BUDGET_SECONDS, 0)
        self.assertGreaterEqual(mod.CIRCUIT_FAIL_THRESHOLD, 2)
        self.assertGreater(mod.CIRCUIT_COOLDOWN, 0)
        self.assertIsInstance(mod.DEFAULT_COLLECT_PRIORITY, int)
        self.assertIsInstance(mod._circuit_state, dict)
        self.assertIsInstance(mod._circuit_lock, type(threading.Lock()))

    # 2. 预算取值与 clamp
    def test_b502_budget_seconds(self):
        self.assertEqual(mod._budget_seconds(cfg()), mod.PLUGIN_BUDGET_SECONDS)
        self.assertEqual(mod._budget_seconds(cfg(budgetSeconds=3)), 3.0)
        self.assertEqual(mod._budget_seconds(cfg(budgetSeconds=0)), 1.0)
        self.assertEqual(mod._budget_seconds(cfg(budgetSeconds=9999)), 120.0)
        self.assertEqual(mod._budget_seconds(cfg(budgetSeconds="bad")),
                         mod.PLUGIN_BUDGET_SECONDS)

    # 3. 无预算时步骤 timeout 不被改变
    def test_b503_step_remaining_no_deadline(self):
        self.assertEqual(mod._step_remaining({}, 20), 20)
        self.assertEqual(mod._step_remaining({"vars": {}}, 1), 1)
        self.assertEqual(mod._step_remaining(None, 7), 7)

    # 4. 预算耗尽 / 剩余折算
    def test_b504_step_remaining_deadline(self):
        now = time.monotonic()
        self.assertEqual(mod._step_remaining({"_budgetDeadline": now - 1}, 20), 0)
        self.assertEqual(mod._step_remaining({"_budgetDeadline": now + 0.4}, 20), 1)
        self.assertEqual(mod._step_remaining({"_budgetDeadline": now + 10}, 3), 3)
        self.assertEqual(mod._step_remaining({"_budgetDeadline": now + 1.9}, 5), 1)

    # 5. 连续失败打开熔断、成功清除、reset 清空
    def test_b505_circuit_record_open_close_reset(self):
        k = "k505"
        self.assertFalse(mod._circuit_is_open(k))
        for _ in range(mod.CIRCUIT_FAIL_THRESHOLD):
            mod._circuit_record(k, False)
        self.assertTrue(mod._circuit_is_open(k))
        mod._circuit_record(k, True)
        self.assertFalse(mod._circuit_is_open(k))
        self.assertEqual(mod._circuit_snapshot().get(k, {}).get("fails"), 0)
        mod._circuit_record(k, False)
        mod._circuit_reset()
        self.assertEqual(mod._circuit_snapshot(), {})

    # 6. 剩余时间与快照
    def test_b506_circuit_remaining_snapshot(self):
        k = "k506"
        mod._circuit_force_timeout(k)
        snap = mod._circuit_snapshot()
        self.assertTrue(snap[k]["open"])
        self.assertGreater(snap[k]["remaining"], 0)
        self.assertLessEqual(snap[k]["remaining"], mod.CIRCUIT_COOLDOWN + 0.01)
        self.assertGreater(mod._circuit_remaining(k), 0)

    # 7. 强制超时立即打开熔断
    def test_b507_circuit_force_timeout(self):
        k = "k507"
        mod._circuit_force_timeout(k)
        self.assertTrue(mod._circuit_is_open(k))

    # 8. 半开：冷却到期后下一次失败立即重新熔断
    def test_b508_circuit_half_open(self):
        k = "k508"
        mod._circuit_force_timeout(k)
        with mod._circuit_lock:
            mod._circuit_state[k]["until"] = time.monotonic() - 1
        self.assertFalse(mod._circuit_is_open(k))
        with mod._circuit_lock:
            self.assertEqual(mod._circuit_state[k]["fails"],
                             mod.CIRCUIT_FAIL_THRESHOLD - 1)
        mod._circuit_record(k, False)
        self.assertTrue(mod._circuit_is_open(k))

    # 9. 优先级排序：priority 小者先，连续失败降权
    def test_b509_collect_priority(self):
        a = cfg(inst="a", priority=1)
        b = cfg(inst="b", priority=9)
        self.assertLess(mod._collect_priority(a)[0], mod._collect_priority(b)[0])
        kb = mod._pkey(b)
        mod._circuit_record(kb, False)
        mod._circuit_record(kb, False)
        self.assertGreater(mod._collect_priority(b)[1], mod._collect_priority(a)[1])
        self.assertEqual(sorted([b, a], key=mod._collect_priority)[0]["_instanceId"], "a")

    # 10. 超时卡片状态
    def test_b510_budget_entry_state(self):
        e = mod._budget_entry(cfg(), "采集超时")
        self.assertEqual(e["collectState"], "timeout")
        self.assertTrue(e["error"])
        for key in ("name", "label", "instanceId", "pluginId", "targetKey",
                    "state", "fields", "table", "tables", "online"):
            self.assertIn(key, e)

    # 11. 熔断卡片状态
    def test_b511_circuit_entry_state(self):
        k = mod._pkey(cfg(inst="c511"))
        mod._circuit_force_timeout(k)
        e = mod._circuit_entry(cfg(inst="c511"))
        self.assertEqual(e["collectState"], "circuit")
        self.assertIn("熔断", e["error"])

    # 12. 正常采集结果原样透传，不额外标记状态
    def test_b512_normal_passthrough(self):
        c = cfg(inst="c512")
        good = {"name": "N", "label": "L", "online": True, "error": "", "fields": []}
        mod._safe_collect = lambda _c: good
        out = mod._collect_with_budget(c)
        self.assertEqual(out, good)
        self.assertIsNone(out.get("collectState"))
        self.assertEqual(mod._circuit_snapshot()[mod._pkey(c)]["fails"], 0)

    # 13. 熔断打开时短路，不进入采集，且状态一致（返回熔断卡片）
    def test_b513_circuit_short_circuit(self):
        c = cfg(inst="c513")
        calls = []
        def forbidden(_c):
            calls.append(1)
            raise AssertionError("熔断期间不应执行采集")
        mod._safe_collect = forbidden
        mod._circuit_force_timeout(mod._pkey(c))
        out = mod._collect_with_budget(c)
        self.assertEqual(calls, [])
        self.assertEqual(out["collectState"], "circuit")

    # 14. force 强制刷新绕过熔断，并在成功后清除熔断
    def test_b514_force_bypasses_circuit(self):
        c = cfg(inst="c514")
        k = mod._pkey(c)
        good = {"name": "N", "online": True, "error": ""}
        mod._safe_collect = lambda _c: good
        mod._circuit_force_timeout(k)
        out = mod._collect_with_budget(c, force=True)
        self.assertEqual(out, good)
        self.assertFalse(mod._circuit_is_open(k))

    # 15. 预算耗尽步骤错误 -> 超时卡片状态
    def test_b515_budget_exhausted_state(self):
        c = cfg(inst="c515")
        mod._safe_collect = lambda _c: {"name": "N", "online": False,
                                        "error": "采集预算超时", "fields": []}
        out = mod._collect_with_budget(c)
        self.assertEqual(out["collectState"], "timeout")

    # 16. 未捕获异常 -> failed 状态并计入熔断失败
    def test_b516_hard_failure_state(self):
        c = cfg(inst="c516")
        def boom(_c):
            raise RuntimeError("boom")
        mod._safe_collect = boom
        out = mod._collect_with_budget(c)
        self.assertEqual(out["collectState"], "failed")
        self.assertEqual(mod._circuit_snapshot()[mod._pkey(c)]["fails"], 1)

    # 17. 步骤层预算下传（静态不变量）
    def test_b517_step_budget_wiring(self):
        # 模块化后跨模块调用统一带 K. 前缀，断言语义而非字面前缀。
        import re as _re
        self.assertEqual(len(_re.findall(r"timeout\s*=\s*(K\.)?_step_remaining\(ctx, timeout\)", TEXT)), 2)
        self.assertEqual(TEXT.count("if timeout <= 0:"), 2)
        self.assertRegex(TEXT, r"budget_timeout\s*=\s*(K\.)?_step_remaining\(ctx, 20\)")
        self.assertIn("ps_run(script, timeout=budget_timeout)", TEXT)
        self.assertGreaterEqual(TEXT.count("'_budgetDeadline'") + TEXT.count('"_budgetDeadline"'), 3)
        self.assertRegex(TEXT, r"if\s+(K\.)?_step_remaining\(ctx, 1\)\s*<=\s*0:")
        self.assertIn("shutdown_collect_pool()", TEXT)
        self.assertIn("server.shutdown()", TEXT)

    # 18. run_steps 在预算耗尽时逐步拦截，不发请求
    def test_b518_run_steps_budget_guard(self):
        steps = [{"id": "a", "http": "http://127.0.0.1:1/"},
                 {"id": "b", "http": "http://127.0.0.1:1/"}]
        ctx = {"vars": {}, "_budgetDeadline": time.monotonic() - 1}
        mod.run_steps({"steps": steps}, ctx)
        self.assertEqual(ctx["a"], {"_error": "采集预算超时"})
        self.assertEqual(ctx["b"], {"_error": "采集预算超时"})

    # 19. 显式关停采集线程池：幂等
    def test_b519_shutdown_pool_idempotent(self):
        class FakePool:
            def __init__(self):
                self.calls = []
            def shutdown(self, **kw):
                self.calls.append(kw)
        fake = FakePool()
        mod._collect_pool = fake
        mod._collect_pool_shutdown = False
        self.assertTrue(mod.shutdown_collect_pool())
        self.assertEqual(len(fake.calls), 1)
        self.assertFalse(fake.calls[0]["wait"])
        self.assertTrue(fake.calls[0]["cancel_futures"])
        self.assertFalse(mod.shutdown_collect_pool())
        self.assertEqual(len(fake.calls), 1)

    # 20. 全局不变量：渲染输出、路由/配置/类/函数不回退
    def test_b520_invariants(self):
        html = mod.render_html()
        self.assertIsInstance(html, bytes)
        self.assertGreater(len(html), 1000)
        if _baseline_source is not None:
            prev = _load("baseline", _baseline_source)
            self.assertEqual(_sha(html), _sha(prev.render_html()))
        else:
            self.assertEqual(_sha(html), _sha(mod.render_html()))
        tree = ast.parse(TEXT)
        classes = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
        funcs = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        self.assertGreaterEqual(len(funcs), 260)
        for c in ("_NoRedirect", "Handler", "DashboardServer"):
            self.assertIn(c, classes)
        import re as _re
        self.assertGreaterEqual(len(_re.findall(r"['\"]/api/[A-Za-z0-9_/-]+['\"]", TEXT)), 51)
        _sp = ROOT / "config" / "settings.json"
        if _sp.exists():
            s = json.loads(_sp.read_text(encoding="utf-8"))
            self.assertEqual(s.get("host"), "0.0.0.0")
            self.assertTrue(s.get("lanAccess"))
            self.assertFalse(s.get("allowRemotePluginEdits"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
