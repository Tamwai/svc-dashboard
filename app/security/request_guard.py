"""L3 写接口准入视图。

跨源写防护、CSRF 双提交、X-Svc-Confirm、远程禁止路径与能力白名单在
当前源码中均为 Handler 类方法（_origin_ok / _csrf_ok / _write_guard），
位于 app/web/handler.py 的 Handler 类体内，无法在不破坏类定义的前提下
独立成模块。本文件记录准入顺序，作为分层视图；实际实现未改动。

准入顺序（do_POST 单点）：
  1. _origin_ok()                跨源 Origin/Referer 拒绝
  2. _client_id()               非 /api/auth/verify 必须携带合法 clientId
  3. _csrf_ok() / X-Svc-Confirm 浏览器 CSRF 双提交 / 脚本显式确认
  4. REMOTE_ALWAYS_DENY_PATHS   远程恢复与更新链路拒绝
  5. _payload_capabilities()    递归能力扫描，远程拒绝 / 本机需能力开关
"""
GUARD_ORDER = (
    "_origin_ok", "_client_id", "_csrf_ok", "X-Svc-Confirm",
    "REMOTE_ALWAYS_DENY_PATHS", "_payload_capabilities",
)
