# -*- coding: utf-8 -*-
"""svc-dashboard 本地静态检查（零第三方依赖，标准库实现）。

用法：python tools/verify.py
输出：逐条 PASS/FAIL 与汇总 JSON；任一 FAIL 时退出码 1。
"""
import ast
import json
import re
import sys
import tomllib
from pathlib import Path

# CI（GitHub runner）默认 cp1252，打印中文会 UnicodeEncodeError；强制 UTF-8 输出
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _svc_aggregate_source(_root):
    import importlib.util as _ilu
    _sp = _ilu.spec_from_file_location("_svc_src", str(_root / "app" / "source.py"))
    _mo = _ilu.module_from_spec(_sp)
    _sp.loader.exec_module(_mo)
    return _mo.text()


ROOT = Path(__file__).resolve().parents[1]
CFG = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
TH = CFG["tool"]["svc-dashboard-verify"]
CHECKS = []


def ck(label, ok, detail=""):
    CHECKS.append({"name": label, "ok": bool(ok), "detail": str(detail)[:300]})


txt = _svc_aggregate_source(ROOT)

# 1. 生产源码语法
try:
    compile(txt, "svc_dashboard.py", "exec")
    ck("生产源码内存编译", True)
except Exception as e:
    ck("生产源码内存编译", False, repr(e))

# 2. 项目内所有 .py 逐文件内存编译（不落盘任何 pyc）
py_files = sorted(list((ROOT / "tests").rglob("*.py")) + list((ROOT / "tools").rglob("*.py")))
bad = []
for p in py_files:
    try:
        compile(p.read_text(encoding="utf-8"), str(p), "exec")
    except Exception as e:
        bad.append("%s: %s" % (p.relative_to(ROOT), e))
ck("tests/ 与 tools/ 全部 .py 内存编译", not bad,
   ("; ".join(bad[:5]) if bad else "") + " count=%d" % len(py_files))

# 3. AST 结构
tree = ast.parse(txt)
top_funcs = [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]
ck("顶层函数数 >= %d" % TH["min_top_level_functions"],
   len(top_funcs) >= TH["min_top_level_functions"], "actual=%d" % len(top_funcs))
routes = []
for c in tree.body:
    if isinstance(c, ast.ClassDef) and c.name == "Handler":
        for n in c.body:
            if isinstance(n, ast.FunctionDef) and n.name in ("do_GET", "do_POST"):
                seg = ast.get_source_segment(txt, n) or ""
                routes += re.findall(r"['\"](/api/[^'\"]*)['\"]", seg)
ck("路由字符串数 >= %d" % TH["min_route_strings"],
   len(routes) >= TH["min_route_strings"], "actual=%d" % len(routes))

# 4. 零第三方依赖
imports = set()
for n in ast.walk(tree):
    if isinstance(n, ast.Import):
        for a in n.names:
            imports.add(a.name.split(".")[0])
    elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
        imports.add(n.module.split(".")[0])
stdlib = set(getattr(sys, "stdlib_module_names", ()))
# 模块化重构后源码按 SEGMENT 聚合，片段带 `from app.xxx import`；
# app 是项目内包，不是第三方依赖，需排除，否则零依赖检查误报。
local_pkgs = {"app", "__future__"}
third = sorted(i for i in imports if i not in stdlib and i not in local_pkgs)
ck("生产源码零第三方依赖", not third, "imports=%d third=%s" % (len(imports), third))

# 5. 配置不回退（容错：CI 无 settings.json 时跳过基线，仅做键名完整性检查）
settings_path = ROOT / "config" / "settings.json"
if settings_path.exists():
    cfg = json.loads(settings_path.read_text(encoding="utf-8-sig"))
    missing = [k for k in TH["required_settings_keys"] if k not in cfg]
    ck("必需配置键齐全", not missing, "missing=%s" % missing)
    # 基线校验仅在 settings 存在时执行（本机/发布机有配置时）
    ck("host/lanAccess/allowRemotePluginEdits 符合基线",
       cfg.get("host") == "0.0.0.0" and cfg.get("lanAccess") is True
       and cfg.get("allowRemotePluginEdits") is False)
else:
    ck("配置基线校验", True, "跳过（CI 无 settings.json，源码聚合使用默认配置）")

# 6. 启动链三件套
missing_startup = [f for f in TH["required_startup_files"] if not (ROOT / f).exists()]
ck("启动链文件齐全", not missing_startup, "missing=%s" % missing_startup)

passed = sum(1 for c in CHECKS if c["ok"])
failed = len(CHECKS) - passed
for c in CHECKS:
    print(("PASS  " if c["ok"] else "FAIL  ") + c["name"] +
          (("  | " + c["detail"]) if c["detail"] and not c["ok"] else ""))
print(json.dumps({"total": len(CHECKS), "pass": passed, "fail": failed,
                  "checks": CHECKS}, ensure_ascii=False, indent=2))
sys.exit(1 if failed else 0)
