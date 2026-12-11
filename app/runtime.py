# -*- coding: utf-8 -*-
"""B10 方案 A 运行时：由物理 import 组装，不再 exec 任何源码。"""
import importlib
import json
import types
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent


def _ordered():
    return json.loads((APP_DIR / "_segments.json").read_text(encoding="utf-8"))


def source_text():
    from app import source
    return source.text()


def segment_count():
    return len(_ordered())


def _clone_function(f, ns, cache, class_cell=None):
    if class_cell is None and id(f) in cache:
        return cache[id(f)]
    closure = f.__closure__
    if class_cell is not None and "__class__" in (f.__code__.co_freevars or ()):
        i = f.__code__.co_freevars.index("__class__")
        cells = list(closure)
        cells[i] = class_cell
        closure = tuple(cells)
    g = types.FunctionType(f.__code__, ns, f.__name__, f.__defaults__, closure)
    g.__kwdefaults__ = f.__kwdefaults__
    g.__dict__.update(f.__dict__)
    g.__annotations__ = dict(f.__annotations__)
    g.__qualname__ = f.__qualname__
    g.__module__ = "svc_dashboard"
    if class_cell is None:
        cache[id(f)] = g
    return g


def _clone_class(c, ns, cache):
    if id(c) in cache:
        return cache[id(c)]
    cell = types.CellType()
    d = {}
    for k, v in vars(c).items():
        if isinstance(v, types.FunctionType):
            d[k] = _clone_function(v, ns, cache, cell)
        elif isinstance(v, staticmethod):
            d[k] = staticmethod(_clone_function(v.__func__, ns, cache, cell))
        elif isinstance(v, classmethod):
            d[k] = classmethod(_clone_function(v.__func__, ns, cache, cell))
        elif isinstance(v, property):
            d[k] = property(
                _clone_function(v.fget, ns, cache, cell) if v.fget else None,
                _clone_function(v.fset, ns, cache, cell) if v.fset else None,
                _clone_function(v.fdel, ns, cache, cell) if v.fdel else None,
                v.__doc__)
        else:
            d[k] = v
    nc = type(c.__name__, c.__bases__, d)
    nc.__module__ = "svc_dashboard"
    nc.__qualname__ = c.__qualname__
    try:
        cell.cell_contents = nc
    except (ValueError, AttributeError):
        pass
    cache[id(c)] = nc
    return nc


def _remap_value(v, ns, cache, seen=None):
    if seen is None:
        seen = set()
    if id(v) in seen:
        return v
    if isinstance(v, types.FunctionType):
        return cache.get(id(v)) or ns.get(v.__name__, v)
    if isinstance(v, type):
        return cache.get(id(v), v)
    if type(v) is dict:
        seen.add(id(v))
        new = {k: _remap_value(x, ns, cache, seen) for k, x in v.items()}
        return new if any(a is not b for a, b in zip(new.values(), v.values())) else v
    if type(v) is list:
        seen.add(id(v))
        new = [_remap_value(x, ns, cache, seen) for x in v]
        return new if any(a is not b for a, b in zip(new, v)) else v
    if type(v) is tuple:
        seen.add(id(v))
        new = tuple(_remap_value(x, ns, cache, seen) for x in v)
        return new if any(a is not b for a, b in zip(new, v)) else v
    return v

def install(namespace):
    from app import source, kernel

    svc_file = namespace.get("__file__") or str(ROOT / "svc_dashboard.py")
    namespace.setdefault("__file__", str(svc_file))

    # (1) 物理 import 全部片段模块，按定义表收拢函数/类。
    mods = []
    for it in _ordered():
        m = it["module"][:-3].replace("/", ".")
        if m not in mods:
            mods.append(m)
    objs = {m: importlib.import_module(m) for m in mods}
    defs = json.loads((APP_DIR / "_defs.json").read_text(encoding="utf-8"))
    for name, owner in defs.items():
        o = objs.get(owner[:-3].replace("/", "."))
        if o is None:
            continue
        v = vars(o).get(name)
        if isinstance(v, types.FunctionType) or (
                isinstance(v, type) and getattr(v, "__module__", "").startswith("app.")):
            namespace[name] = v

    # (2) K 绑定为组装命名空间自身的代理（每个副本独立）。
    namespace["K"] = kernel.NamespaceProxy(namespace)

    # (3) 函数/类重绑到组装命名空间，保证 monkey-patch 与状态收敛。
    cache = {}
    for k, v in list(namespace.items()):
        if isinstance(v, types.FunctionType):
            namespace[k] = _clone_function(v, namespace, cache)
        elif isinstance(v, type) and getattr(v, "__module__", "").startswith("app."):
            namespace[k] = _clone_class(v, namespace, cache)

    # (4) 顶层常量/import 绑定由物理模块命名空间直接复制，不 exec 任何源码。
    for m in mods:
        o = objs[m]
        for k, v in vars(o).items():
            if k.startswith("__") or k in ("K", "annotations"):
                continue
            if isinstance(v, types.FunctionType) or (
                    isinstance(v, type) and getattr(v, "__module__", "").startswith(("app.", "svc_dashboard"))):
                continue
            namespace[k] = _remap_value(v, namespace, cache)
    # (4b) 路径常量按调用方 svc_file 重新锚定，与 B9 聚合源码的 __file__ 语义一致。
    _c = objs.get("app.constants")
    if _c is not None:
        src_root = Path(vars(_c).get("ROOT", ROOT)).resolve()
        dst_root = Path(svc_file).resolve().parent
        if src_root != dst_root:
            for k, v in list(namespace.items()):
                if isinstance(v, Path):
                    try:
                        rel = v.resolve().relative_to(src_root)
                    except (ValueError, OSError):
                        continue
                    namespace[k] = dst_root / rel
    try:
        namespace["__svc_source_text__"] = source.text()
    except Exception as exc:
        K._log_exc('runtime_source_text', exc)
        # 冻结模式下无 .py 源文件可聚合；该字段仅静态检查使用
        namespace["__svc_source_text__"] = ""

    # (5) 顶层副作用等价：_setup_logging() 幂等，按 svc_file 派生路径落盘。
    lg = namespace.get("_setup_logging")
    if isinstance(lg, types.FunctionType):
        lg()
    return namespace
