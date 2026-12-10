# -*- coding: utf-8 -*-
"""L3 _payload_capabilities 递归能力判定与远程拒绝路径。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401

# <<<SEGMENT:S002|117-159>>>
def _payload_capabilities(obj):
    """P0-3 单一净化入口的能力判定：按步骤类型（而非键名枚举）递归识别。

    1) step 字典的 type/stepType 字段值为 command/service/file/http/foreach；
    2) 命令/服务类变体键名（cmd/command/script/powershell/services ...）兼容旧定义；
    3) steps 数组内的 path/url 变体键名归入 file/http，避免误伤普通配置字段。
    返回能力名集合；空集合表示不含受控能力步骤。
    """
    found = set()

    def walk(x, in_steps=False):
        if isinstance(x, dict):
            raw = x.get('type', x.get('stepType', ''))
            typ = str(raw or '').lower().strip()
            if typ in K.CAPABILITY_STEP_TYPES:
                found.add(typ)
            for k, v in x.items():
                kl = str(k).lower().strip()
                if kl in ('cmd', 'command', 'commands', 'cmds', 'cmdline', 'script', 'scripts', 'powershell', 'ps1', 'shell', 'exec'):
                    found.add('command')
                elif kl in ('service', 'services', 'servicename', 'service_name'):
                    found.add('service')
                elif in_steps and kl in ('path', 'file', 'filepath', 'file_path', 'readfile', 'read_file'):
                    found.add('file')
                elif in_steps and kl in ('url', 'uri', 'endpoint', 'request', 'fetch'):
                    found.add('http')
                elif kl == 'foreach':
                    found.add('foreach')
                walk(v, in_steps or kl in ('steps', 'step', 'stepsdef', 'pipeline'))
        elif isinstance(x, list):
            for item in x:
                walk(item, in_steps)
    walk(obj)
    return found

def _payload_has_command(obj):
    """兼容旧调用名：是否含任意受控能力步骤（P0-3 起改走能力判定）。"""
    return bool(_payload_capabilities(obj))
# <<<END:S002>>>

