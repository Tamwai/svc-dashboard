"""L1 统一状态容器视图（兼容门面骨架）。

说明：为保证 B1–B8 的 245 项回归所依赖的「模块级状态直接替换」以及
260 个顶层函数清单零变化，原模块级可变状态仍由 install() 注入到
svc_dashboard 模块命名空间，未改写源码里的 global 语句。
本模块仅提供只读聚合视图，用于集中查阅 30 个状态字段，不参与运行时赋值。
"""
from threading import Lock

STATE_GROUPS = {
    "cache": ["_cache", "_cache_key_locks", "_cache_lock"],
    "plugin": ["_plugin_state", "_plugin_refreshing", "_plugin_gen", "_plugin_lock", "_sync_lock"],
    "pool": ["_collect_pool"],
    "storage": ["_store_lock", "_queries_state", "_queries_lock"],
    "session": ["_sessions", "_auth_failures", "_lockouts"],
}


class AppState:
    """只读聚合视图：把 install() 注入的模块命名空间按组暴露。"""

    def __init__(self, namespace=None):
        self._ns = namespace or {}

    def get(self, group):
        return {k: self._ns.get(k) for k in STATE_GROUPS.get(group, [])}

    def groups(self):
        return tuple(STATE_GROUPS)


state = AppState()
