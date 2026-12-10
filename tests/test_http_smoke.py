# -*- coding: utf-8 -*-
"""B1 HTTP 冒烟：23 条既有冒烟用例 + 2 条新增端点检查 = 25 条 unittest 用例。

既有用例逻辑来自 tests/fixtures/stage3_http_smoke.py（隔离副本双服务 19031/19032，
在当前源码上实测 23/23 通过）。服务为 daemon 线程，随本测试进程生命周期存在。
"""
import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runner import run_fixture

HTTP_RESULTS = run_fixture("stage3_http_smoke.py")
PORT_LOCAL = 19031


def _get(path):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (PORT_LOCAL, path), timeout=6) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return -1, repr(e)


def extra_checks():
    out = []
    # 隔离实例内 /api/status 会触发插件采集而阻塞，不纳入冒烟端点；改用由
    # config/queries.json 与 registry 驱动的稳定只读端点做实质内容断言。
    s, b = _get("/api/queries")
    try:
        parsed_q = json.loads(b)
        n_q = len(parsed_q) if isinstance(parsed_q, (list, dict)) else 0
    except Exception:
        n_q = 0
    out.append(("H24 GET /api/queries returns non-empty data",
                s == 200 and n_q > 0, "status=%s items=%d" % (s, n_q)))
    s, b = _get("/api/plugins")
    try:
        parsed_p = json.loads(b)
        n_p = len(parsed_p.get("plugins", [])) if isinstance(parsed_p, dict) else len(parsed_p)
    except Exception:
        n_p = 0
    out.append(("H25 GET /api/plugins returns non-empty plugins",
                s == 200 and n_p > 0, "status=%s plugins=%d" % (s, n_p)))
    return out


ALL_HTTP = HTTP_RESULTS + extra_checks()


def _make(label, ok, detail):
    def test(self):
        self.assertTrue(ok, "%s | %s" % (label, detail))
    test.__doc__ = label
    return test


class TestHttpSmoke(unittest.TestCase):
    """25 条 HTTP 冒烟用例。"""
    pass


for _i, (_label, _ok, _detail) in enumerate(ALL_HTTP):
    setattr(TestHttpSmoke, "test_H%02d" % (_i + 1), _make(_label, _ok, _detail))


if __name__ == "__main__":
    unittest.main(verbosity=2)
