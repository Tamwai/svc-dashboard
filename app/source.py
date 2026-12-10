# -*- coding: utf-8 -*-
"""静态检查专用：不 import app.runtime，独立按 _segments.json 聚合源码。"""
import json
import re
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
_SEG_RE = re.compile(
    r"^# <<<SEGMENT:(S\d{3})\|\d+-\d+>>>\n(.*?)\n# <<<END:\1>>>$",
    re.M | re.S,
)


def text():
    """按 _segments.json 从各模块 SEGMENT 实时聚合源码。

    2026-12-08 修复：此前只要 _baseline_source.txt 存在就直接返回基线快照，
    导致 tools/verify.py 与 tests 验的是旧代码（缺重启接口、DNS 修复等），
    测试保护网失效。现在实时聚合优先；仅当聚合失败（文件缺失/片段不齐）时
    才回退基线，并在回退时抛明确异常，避免再次静默验旧代码。
    """
    meta = json.loads((APP_DIR / "_segments.json").read_text(encoding="utf-8"))
    by_module = {}
    parts = []
    missing = []
    for item in meta:
        mp = APP_DIR.parent / item["module"]
        key = mp.as_posix()
        if key not in by_module:
            by_module[key] = {
                m.group(1): m.group(2)
                for m in _SEG_RE.finditer(mp.read_text(encoding="utf-8"))
            }
        seg = by_module[key].get(item["id"])
        if seg is None:
            missing.append("%s @ %s" % (item["id"], item["module"]))
        else:
            parts.append(seg)
    if missing:
        raise RuntimeError("源码聚合失败，缺失 SEGMENT: " + ", ".join(missing))
    return "\n".join(parts)


def segment_count():
    return len(json.loads((APP_DIR / "_segments.json").read_text(encoding="utf-8")))
