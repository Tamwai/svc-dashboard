# -*- coding: utf-8 -*-
"""L2 设置类型校验、结构化异常与错误信息脱敏。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401
from app.logging_setup import LOGGER, LOG_FILE  # noqa: F401


from app import kernel as K  # noqa: F401
from app.constants import BACKUP_DIR, CARD_BACKUP_DIR, MIGRATION_BACKUP_DIR, QUERY_BACKUP_DIR, SCHEME_BACKUP_DIR, THEME_BACKUP_DIR, re, threading  # noqa: F401

# <<<SEGMENT:S005|510-723>>>
def _log_exc(context, exc):
    """异常细节只进服务端日志；返回可追溯的错误码，不回传路径/凭据/堆栈。"""
    code = 'E-' + type(exc).__name__
    try:
        K.LOGGER.warning('exception context=%s code=%s', context, code, exc_info=True)
    except BaseException:
        pass
    return code

def _exc_code(exc):
    """对外错误码：只包含异常类型。"""
    return 'E-' + type(exc).__name__

def _safe_error_text(value):
    """错误文案脱敏：限长、拦截本机绝对路径；空值原样返回。"""
    s = str(value or '')
    if not s:
        return ''
    if len(s) > 200:
        s = s[:200]
    if K.re.search('[A-Za-z]:\\\\|\\\\\\\\[^\\s]+\\\\|/(?:home|Users|etc)/', s):
        return '内部错误，详见服务端日志'
    return s

def _safe_tone(value):
    """A4：tone 只允许 0-9 的整数/纯数字字符串，杜绝拼入 CSS class。"""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int) and 0 <= value <= 9:
        return value
    if isinstance(value, str) and value.isdigit() and (0 <= int(value) <= 9):
        return int(value)
    return 0

def _safe_state(value):
    """A4：state 只允许安全字符，杜绝拼入 DOM class/style。"""
    s = str(value or '')
    return s if K.re.fullmatch('[A-Za-z0-9_-]{1,32}', s) else 'unknown'

def _safe_css_color(value):
    """A4：CSS 颜色白名单（#hex / 具名色 / rgb|hsl|var 函数），其余返回空。"""
    s = str(value or '').strip()
    if K.re.fullmatch('#[0-9a-fA-F]{3,8}', s) or K.re.fullmatch('[A-Za-z]{1,24}', s):
        return s
    if K.re.fullmatch('(rgb|rgba|hsl|hsla|var)\\([\\s0-9a-zA-Z%,.\\-]*\\)', s):
        return s
    return ''

def _prune_backups(directory, pattern='*', limit=None, days=None, force=False):
    """备份保留策略：超出数量/天数上限的文件移动到 config/trash（可恢复，不永久删除）。

    force=False（写入时自动轮换）每轮最多搬 _PRUNE_BATCH 个，避免一次性大批量搬动；
    force=True（/api/backup/cleanup 显式触发）一次轮换到位。
    """
    limit = K.BACKUP_RETENTION_LIMIT if limit is None else int(limit)
    days = K.BACKUP_RETENTION_DAYS if days is None else float(days)
    try:
        directory = K.Path(directory)
        if not directory.is_dir():
            return 0
        files = [p for p in directory.glob(pattern) if p.is_file()]
        now = K.time.time()
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        drop = []
        for idx, p in enumerate(files):
            too_many = idx >= limit
            too_old = now - p.stat().st_mtime >= days * 86400
            if too_many or too_old:
                drop.append(p)
        if not drop:
            return 0
        if not force:
            drop = drop[:K._PRUNE_BATCH]
        dest = K.BACKUP_TRASH_DIR / directory.name
        dest.mkdir(parents=True, exist_ok=True)
        moved = 0
        for p in drop:
            q = dest / p.name
            n = 1
            while q.exists():
                q = dest / ('%s.%d' % (p.name, n))
                n += 1
            try:
                K.shutil.move(str(p), str(q))
                moved += 1
            except OSError as exc:
                _log_exc('prune_backups', exc)
        return moved
    except Exception as exc:
        _log_exc('prune_backups', exc)
        return 0
BACKUP_SCOPE_DIRS = {'plugins': (BACKUP_DIR, '*'), 'settings': (BACKUP_DIR, 'settings.*.json'), 'themes': (THEME_BACKUP_DIR, '*'), 'schemes': (SCHEME_BACKUP_DIR, '*.json'), 'queries': (QUERY_BACKUP_DIR, '*'), 'migration': (MIGRATION_BACKUP_DIR, '*'), 'cards': (CARD_BACKUP_DIR, '*')}

def _setup_logging():
    """P2-11：恢复全局日志框架，按大小轮转落盘；重复导入不重复挂 handler。"""
    if K.LOGGER.handlers:
        return K.LOGGER
    K.LOGGER.setLevel(K.logging.INFO)
    K.LOGGER.propagate = False
    try:
        K.LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        handler = K.RotatingFileHandler(str(K.LOG_FILE), maxBytes=2000000, backupCount=3, encoding='utf-8')
        handler.setFormatter(K.logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        K.LOGGER.addHandler(handler)
    except Exception as exc:
        _log_exc('_setup_logging', exc)
        pass
    return K.LOGGER

def _json_dumps(obj, **kw):
    """P2-11：HTTP 响应统一序列化入口，禁用 NaN/Infinity。"""
    kw.setdefault('ensure_ascii', False)
    kw['allow_nan'] = False
    return K.json.dumps(obj, **kw)
PBKDF2_PREFIX = 'pbkdf2_sha256$'
PBKDF2_ITERATIONS = 120000
LEGACY_HASH_RE = re.compile('^[0-9a-fA-F]{64}$')

def _verify_password(password, stored):
    """校验 PBKDF2 存档；格式异常返回 False，不抛异常。"""
    try:
        head, iters, salt, digest = stored.split('$', 3)
        if head + '$' != PBKDF2_PREFIX:
            return False
        calc = K.hashlib.pbkdf2_hmac('sha256', str(password or '').encode('utf-8'), salt.encode('utf-8'), int(iters)).hex()
        return K.hmac.compare_digest(calc, digest)
    except (ValueError, TypeError, AttributeError):
        return False
SESSION_TTL = 2592000
_SESSION_LOCK = threading.Lock()
_SESSIONS = {}

def _new_session():
    tok = K.secrets.token_urlsafe(32)
    now = K.time.time()
    with _SESSION_LOCK:
        _SESSIONS[tok] = now + SESSION_TTL
        if len(_SESSIONS) > 512:
            for k, exp in list(_SESSIONS.items()):
                if exp <= now:
                    _SESSIONS.pop(k, None)
    return tok

def _session_valid(tok):
    if not tok:
        return False
    now = K.time.time()
    with _SESSION_LOCK:
        exp = _SESSIONS.get(tok)
        if exp is None:
            return False
        if exp <= now:
            _SESSIONS.pop(tok, None)
            return False
        return True
AUTH_FAIL_WINDOW = 300.0
AUTH_FAIL_MAX = 5
AUTH_LOCK_SECONDS = 300.0
AUTH_FAIL_MIN_INTERVAL = 0.5
_AUTH_FAIL_LOCK = threading.Lock()
_AUTH_FAILURES = {}
HTTP_MAX_BYTES = 2000000
FILE_MAX_BYTES = 2000000
REFRESH_COOLDOWN = 2.0
POST_RATE_WINDOW = 10.0
POST_RATE_MAX = 120
MAX_CONNECTIONS = 64
_REFRESH_LOCK = threading.Lock()
_REFRESH_LAST = 0.0
_POST_RATE_LOCK = threading.Lock()
_POST_RATE_HITS = {}
_CONN_SEMAPHORE = threading.BoundedSemaphore(MAX_CONNECTIONS)
# <<<END:S005>>>

