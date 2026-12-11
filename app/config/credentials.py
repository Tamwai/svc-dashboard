# -*- coding: utf-8 -*-
"""L2 口令哈希、会话 svc_token、Cookie 与失败限速。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

from app.constants import *  # noqa: F401,F403
from app.constants import _PRUNE_BATCH  # noqa: F401


from app import kernel as K  # noqa: F401
from app.constants import threading  # noqa: F401

# <<<SEGMENT:S009|1007-1098>>>
_PASSWORD_ALPHABET = 'abcdefghjkmnpqrstuvwxyz23456789'
PASSWORD_MIN_LEN = 8
PASSWORD_GEN_LEN = 8

def _hash_password(password):
    """P0-4：加盐 PBKDF2-HMAC-SHA256，格式 pbkdf2_sha256$迭代数$盐$摘要。"""
    salt = K.secrets.token_hex(16)
    digest = K.hashlib.pbkdf2_hmac('sha256', str(password or '').encode('utf-8'), salt.encode('utf-8'), K.PBKDF2_ITERATIONS).hex()
    return '%s%d$%s$%s' % (K.PBKDF2_PREFIX, K.PBKDF2_ITERATIONS, salt, digest)

def _gen_password(length=PASSWORD_GEN_LEN):
    """生成好念好记的随机密码（剔除易混字符）。"""
    return ''.join((K.secrets.choice(_PASSWORD_ALPHABET) for _ in range(length)))

def load_settings():
    sig = K._file_sig(K.SETTINGS_FILE)
    with K._cache_lock:
        cached_s = K.SETTINGS_CACHE.get('value')
        if sig is not None and K.SETTINGS_CACHE['key'] == sig and (cached_s is not None):
            return dict(cached_s)
    try:
        with open(K.SETTINGS_FILE, encoding='utf-8') as f:
            s = {**K.DEFAULT_SETTINGS, **K.json.load(f)}
    except Exception as exc:
        K._log_exc('load_settings', exc)
        s = dict(K.DEFAULT_SETTINGS)
    changed = False
    legacy = s.pop('accessToken', None)
    if legacy:
        if not s.get('accessTokenHash'):
            s['accessTokenHash'] = _hash_password(legacy)
        changed = True
    if changed:
        try:
            K.SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
            _atomic_write_json(K.SETTINGS_FILE, s)
        except Exception as exc:
            K._log_exc('load_settings', exc)
            pass
        sig = K._file_sig(K.SETTINGS_FILE)
    with K._cache_lock:
        K.SETTINGS_CACHE['key'] = sig
        K.SETTINGS_CACHE['value'] = dict(s)
    return dict(s)
_store_lock = threading.RLock()

def _atomic_write_json(path, obj):
    """写 JSON：同目录临时文件 + os.replace，避免并发读到半截文件。"""
    path = K.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        K.json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write('\n')
    K.os.replace(str(tmp), str(path))

def _backup_settings_file():
    if K.SETTINGS_FILE.exists():
        K.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        ts = K.time.strftime('%Y%m%d-%H%M%S')
        try:
            K.shutil.copy2(K.SETTINGS_FILE, K.BACKUP_DIR / ('settings.%s.json' % ts))
            K._prune_backups(K.BACKUP_DIR, 'settings.*.json')
        except Exception as exc:
            K._log_exc('_backup_settings_file', exc)
            pass

def _write_settings(settings, backup=True):
    with _store_lock:
        if backup:
            _backup_settings_file()
        _atomic_write_json(K.SETTINGS_FILE, settings)
        K._invalidate_settings_cache()
        K._invalidate_render_cache()
# <<<END:S009>>>

