# -*- coding: utf-8 -*-
"""阶段三：P0-4 / P2-11 单元测试（隔离副本，进程内，不启服务）。"""
import hashlib
import importlib.util
import inspect
import json
import sys
import time
from pathlib import Path

TEMP = Path(r"C:\Users\Tamwai\AppData\Roaming\Tencent\Marvis\User\105BF9A854562CA2E05583E848A3E3EE\workspace\conv_37842443c0fc451094f1880802fe5995\temp")
ISO = TEMP / "svc-dashboard-stage3-isolated"
SRC = ISO / "svc_dashboard.py"

spec = importlib.util.spec_from_file_location("svc_dashboard_unit", SRC)
m = importlib.util.module_from_spec(spec)
sys.modules["svc_dashboard_unit"] = m
spec.loader.exec_module(m)

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS  " + name)
    else:
        FAIL += 1
        print("FAIL  " + name + ("  | " + str(detail) if detail else ""))


print("--- helper source ---")
print(inspect.getsource(m.Handler._client_ip))
print(inspect.getsource(m.Handler._is_local))


def make_handler(headers=None, path="/api/status", client_ip="9.8.7.6"):
    h = m.Handler.__new__(m.Handler)
    h.headers = dict(headers or {})
    h.path = path
    h.client_address = (client_ip, 12345)
    h.request = type("Req", (), {})()
    h.command = "GET"
    return h


# 1. 加盐哈希
h1 = m._hash_password("TestPass123!")
h2 = m._hash_password("TestPass123!")
check("U01 hash format pbkdf2_sha256", h1.startswith(m.PBKDF2_PREFIX) and h1.count("$") == 3)
check("U02 hash salted (different each call)", h1 != h2)
check("U03 verify correct password", m._verify_password("TestPass123!", h1) is True)
check("U04 verify wrong password", m._verify_password("WrongPass1", h1) is False)
check("U05 verify malformed stored", m._verify_password("x", "garbage") is False)

# 2. 旧哈希兼容自动升级
legacy = hashlib.sha256(b"TestPass123!").hexdigest()
tmp = TEMP / "stage3-unit-settings.json"
tmp.write_text(json.dumps({
    "accessTokenHash": legacy, "lanAccess": True, "requireToken": True,
    "allowedReadPaths": ["C:\\path\\a.xml", "C:\\path\\b.toml"],
    "allowedHosts": ["a.example"], "defaultWidth": 360,
    "_securityMigrated": True,
}, ensure_ascii=False), encoding="utf-8")
before_obj = json.loads(tmp.read_text(encoding="utf-8"))
orig_sf = m.SETTINGS_FILE
orig_load = m.load_settings
m.SETTINGS_FILE = tmp
h = make_handler()
check("U06 legacy password still accepted", h._credential_match("TestPass123!") is True)
after = json.loads(tmp.read_text(encoding="utf-8"))
check("U07 legacy hash auto-upgraded", str(after.get("accessTokenHash", "")).startswith(m.PBKDF2_PREFIX))
check("U08 auto-upgrade keeps other config keys",
      all(after.get(k) == v for k, v in before_obj.items()
          if k != "accessTokenHash"))
new_hash = after.get("accessTokenHash", "")

# 3. pass-the-hash 拒绝
check("U09 pbkdf2 hash rejected as credential", h._credential_match(new_hash) is False)
tmp.write_text(json.dumps({"accessTokenHash": legacy, "lanAccess": True,
                           "requireToken": True, "_securityMigrated": True}),
               encoding="utf-8")
check("U10 legacy hash rejected as credential", h._credential_match(legacy) is False)

# 4. URL query t 禁用 / header 凭据
m.load_settings = lambda: {"lanAccess": True, "requireToken": True,
                           "accessTokenHash": new_hash}
check("U11 non-local ip detected", make_handler()._is_local() is False)
check("U12 local ip detected", make_handler(client_ip="127.0.0.1")._is_local() is True)
check("U13 URL query t rejected",
      make_handler(path="/api/status?t=" + new_hash)._auth_ok() is False)
check("U14 X-Access-Token accepted",
      make_handler(headers={"X-Access-Token": "TestPass123!"})._auth_ok() is True)
check("U15 no credential rejected on LAN", make_handler()._auth_ok() is False)

# 5. 登录态 Cookie
ck = make_handler()._token_cookie()
check("U16 cookie HttpOnly", "HttpOnly" in ck)
check("U17 cookie SameSite=Lax", "SameSite=Lax" in ck)
check("U18 cookie no Secure over http", "Secure" not in ck)
check("U19 cookie Secure over https",
      "Secure" in make_handler(headers={"X-Forwarded-Proto": "https"})._token_cookie())
tok = ck.split(";")[0].split("=", 1)[1]
check("U20 session token valid", m._session_valid(tok) is True)
check("U21 random session invalid", m._session_valid("not-a-session") is False)
check("U22 cookie carries no password/hash",
      "TestPass123!" not in ck and new_hash not in ck)
check("U23 session cookie authenticates",
      make_handler(headers={"Cookie": "svc_token=" + tok})._auth_ok() is True)

# 6. 失败限速 / 锁定
m._AUTH_FAILURES.clear()
ip = "5.6.7.8"
for _ in range(m.AUTH_FAIL_MAX):
    m._auth_note(ip, False)
allowed, wait = m._auth_rate_allow(ip)
check("U24 locked after repeated failures", allowed is False and wait > 0)
m._auth_note(ip, True)
allowed2, _ = m._auth_rate_allow(ip)
check("U25 successful auth clears lock", allowed2 is True)

m._AUTH_FAILURES.clear()
hf = make_handler(client_ip="5.6.7.9")
outs = []
for _ in range(6):
    outs.append(hf._token_ok("WrongPass1"))
    time.sleep(0.55)
check("U26 token_ok rejects all wrong passwords", all(o is False for o in outs))
check("U27 token_ok rate-limited at end", hf._token_ok("WrongPass1") is False)

# 7. 配置补丁类型校验
cases = [
    ({"lanAccess": "false"}, True, "string bool rejected"),
    ({"lanAccess": False}, False, "real bool accepted"),
    ({"allowedHosts": "example.com"}, True, "string array rejected"),
    ({"allowedHosts": ["a"]}, False, "real array accepted"),
    ({"defaultWidth": "360"}, True, "string int rejected"),
    ({"defaultWidth": 360}, False, "real int accepted"),
    ({"defaultWidth": True}, True, "bool as int rejected"),
    ({"requireSha256": 1}, True, "int as bool rejected"),
    ({"instanceOrder": "x"}, True, "string order rejected"),
    ({"instanceOrder": [1, 2]}, True, "non-string order element rejected"),
]
for i, (patch, should_reject, label) in enumerate(cases, 1):
    err = m._validate_settings_patch(patch)
    check("U28.%d %s" % (i, label), (err != "") == should_reject, err)

# 8. save_settings 拒绝 / 落盘
m.load_settings = orig_load
before = tmp.read_bytes()
ok, msg = m.save_settings({"lanAccess": "false"})
check("U29 save_settings rejects string bool", ok is False and "布尔" in msg)
check("U30 rejected patch leaves settings file untouched", tmp.read_bytes() == before)
ok2, msg2 = m.save_settings({"defaultWidth": 400})
check("U31 save_settings accepts valid type", ok2 is True, msg2)
check("U32 valid write persisted",
      json.loads(tmp.read_text(encoding="utf-8")).get("defaultWidth") == 400)

# 9. NaN / Infinity
try:
    m._json_dumps({"x": float("nan")})
    check("U33 json_dumps rejects NaN", False)
except ValueError:
    check("U33 json_dumps rejects NaN", True)
nanfile = TEMP / "stage3-nan.json"
try:
    m._atomic_write_json(nanfile, {"x": float("inf")})
    rejected = False
except ValueError:
    rejected = True
check("U34 atomic_write_json rejects Infinity", rejected)
check("U35 no target file after rejection", not nanfile.exists())

# 10. 口令强度
check("U36 short password rejected", m.set_access_password("abc")[0] is False)
check("U37 common password rejected", m.set_access_password("password")[0] is False)
check("U38 low-entropy password rejected", m.set_access_password("aaaaaaaa")[0] is False)
check("U39 strong password accepted", m.set_access_password("Str0ng!Pass9")[0] is True)

# 11. P0-2 / P0-3 回归
try:
    caps = m._payload_capabilities({"steps": [{"type": "command"}, {"type": "file"}]})
    check("U40 capabilities detect command+file", "command" in caps and "file" in caps)
except Exception as e:
    check("U40 capabilities detect command+file", False, repr(e))
hl = make_handler(client_ip="127.0.0.1",
                  headers={"X-Client-Id": "unitclient01", "X-Svc-Confirm": "1"})
try:
    r = hl._write_guard("/api/settings", {"defaultWidth": 400})
    check("U41 write_guard allows clean local write", r is None, repr(r))
except Exception as e:
    check("U41 write_guard allows clean local write", False, repr(e))

# 12. 日志落盘
marker = "stage3-unit-marker-20261206"
m.LOGGER.info(marker)
logp = ISO / "config" / "svc-dashboard.log"
logtxt = logp.read_text(encoding="utf-8", errors="replace") if logp.exists() else ""
check("U42 logging to file", marker in logtxt)
check("U43 auth failure logged", "auth failure" in logtxt)
check("U44 auth locked logged", "auth locked" in logtxt)

# 恢复全局状态
m.SETTINGS_FILE = orig_sf
m.load_settings = orig_load

print("\nUNIT TOTAL: PASS=%d FAIL=%d" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
