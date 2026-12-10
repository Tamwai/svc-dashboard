# -*- coding: utf-8 -*-
"""B1 单元用例：53 条既有行为用例 + 23 条源码静态不变量 = 76 条 unittest 用例。

用例逻辑来自 tests/fixtures/stage3_unit_test.py（在当前源码隔离副本上实测 53/53 通过），
通过 _runner.run_fixture 逐条收集结果后动态生成独立 test 方法。
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _runner import run_fixture, source_invariants

UNIT_RESULTS = run_fixture("stage3_unit_test.py")
INVARIANTS = source_invariants()


def _make(label, ok, detail):
    def test(self):
        self.assertTrue(ok, "%s | %s" % (label, detail))
    test.__doc__ = label
    return test


class TestUnit(unittest.TestCase):
    """76 条单元用例。"""
    pass


for _i, (_label, _ok, _detail) in enumerate(UNIT_RESULTS):
    setattr(TestUnit, "test_U%02d" % (_i + 1), _make(_label, _ok, _detail))
for _i, (_label, _ok, _detail) in enumerate(INVARIANTS):
    setattr(TestUnit, "test_S%02d" % (_i + 1), _make(_label, _ok, _detail))


if __name__ == "__main__":
    unittest.main(verbosity=2)
