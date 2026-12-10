# -*- coding: utf-8 -*-
"""声明式本机服务监控看板：零第三方依赖。

插件不写死类型。一个插件 = 若干取数步骤(steps) + 显示字段(fields)
+ 在线规则(online) + 可选表格(table)。取数步骤只有 5 种通用类型，
以后新增监控对象只改插件 JSON，不改主程序：
  http      - HTTP 请求 JSON/文本
  command   - 执行本机 PowerShell 命令
  service   - 查 Windows 服务（支持多个，含 PID/内存/CPU）
  file      - 读本地文件（取 token / apikey）
  foreach   - 对数组逐项取数并合并结果

步骤结果存入上下文，任何字符串可用 {{step.path}} 引用前面步骤的值，
也支持兜底 {{a ?? b ?? '默认'}} 和简单三元 {{ok ? '是' : '否'}}。

取数与展示之间可插入加工管道 process（插件级或单个 step 内），
按顺序执行 map / threshold_switch / regex_replace / regex_match /
resolve_template / json_path，结果同样可被 fields 引用。函数走白名单，不使用 eval。
字段除 from 路径外，还可用 template 或 parts 做模板/复合值展示。
"""

import sys
if getattr(sys, 'frozen', False):
    # 冻结模式：命名空间锚定 exe 本体，config 落 exe 所在目录
    __file__ = sys.executable

from app.runtime import install

install(globals())

if __name__ == "__main__":
    main()
