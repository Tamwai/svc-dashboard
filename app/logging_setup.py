# -*- coding: utf-8 -*-
"""L1 LOGGER / RotatingFileHandler 与日志基础设施。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401
from app.constants import ROOT, logging  # noqa: F401

# <<<SEGMENT:S004|506-509>>>
LOG_FILE = ROOT / 'config' / 'svc-dashboard.log'
LOGGER = logging.getLogger('svc_dashboard')
# <<<END:S004>>>

