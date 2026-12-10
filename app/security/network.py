# -*- coding: utf-8 -*-
"""L3 SSRF 收口、_host_allowed / _NoRedirect / http_get。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401

# <<<SEGMENT:S006|724-732>>>
# 内置放行的本机服务端点（Syncthing 8384 / VNT 19099 / Clash 兼容面板外部控制器 9999）：
# 插件 http 步骤访问这些回环端点无需再手动加白名单。
LOCAL_DATA_ENDPOINTS = frozenset({('127.0.0.1', 8384), ('localhost', 8384), ('::1', 8384), ('127.0.0.1', 19099), ('localhost', 19099), ('::1', 19099), ('127.0.0.1', 9999), ('localhost', 9999), ('::1', 9999)})
_DECLARED_EPS_CACHE = {'mtime': None, 'value': frozenset()}
_DNS_CACHE = {}
_DNS_TTL = 30.0
# <<<END:S006>>>

