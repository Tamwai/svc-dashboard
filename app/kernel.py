# -*- coding: utf-8 -*-
"""B10 方案 A：单向命名空间代理。

各物理片段模块只依赖本模块（不反向 import 任何业务模块）；跨模块的函数体
引用统一以 K.<name> 形式解析，运行期由 runtime.install() 把 K 绑定为「指向
组装命名空间自身」的代理。模块顶层（类基类、常量派生）则由片段外的显式
from-import 形成真正的物理依赖链。
"""


class NamespaceProxy:
    __slots__ = ("_ns",)

    def __init__(self, ns):
        object.__setattr__(self, "_ns", ns)

    def __getattr__(self, name):
        ns = object.__getattribute__(self, "_ns")
        try:
            return ns[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name, value):
        object.__getattribute__(self, "_ns")[name] = value
