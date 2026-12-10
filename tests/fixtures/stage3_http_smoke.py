# -*- coding: utf-8 -*-
"""阶段三：P0-4 / P2-11 HTTP 冒烟（隔离副本双服务，端口 19031/19032）。"""
import importlib.util
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

TEMP = Path(r"C:\Users\Tamwai\AppData\Roaming\Tencent\Marvis\User\105BF9A854562CA2E05583E848A3E3EE\workspace\conv_37842443c0fc451094f1880802fe5995\temp")
ISO = TEMP / "svc-dashboard-stage3-isolated"
SRC = ISO / "svc_dashboard.py"

spec = importlib.util.spec_from_file_location("svc_dashboard_http", SRC)
m = importlib.util.module_from_spec(spec)
sys.modules["svc_dashboard_http"] = m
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
        print("FAIL  " + name + ("  | " + str(detail)[:300] if detail else ""))


def req(port, method, path, data=None, raw=None, headers=None, timeout=20):
    url = "http://127.0.0.1:%d%s" % (port, path)
    if raw is not None:
        body = raw.encode("utf-8") if isinstance(raw, str) else raw
        ctype = "application/x-www-form-urlencoded"
    elif data is not None:
        body = json.dumps(data).encode("utf-8")
        ctype = "application/json"
    else:
        body = None
        ctype = "application/json"
    hd = {"Content-Type": ctype}
    hd.update(headers or {})
    r = urllib.request.Request(url, data=body, method=method, headers=hd)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.headers, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read().decode("utf-8", "replace")
    except Exception as e:
        return -1, {}, repr(e)


def req_noredir(port, method, path, raw=None, headers=None, timeout=20):
    """不跟随 302，保留 /login 原始响应的全部 Set-Cookie。"""
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    hd = {"Content-Type": "application/x-www-form-urlencoded"}
    hd.update(headers or {})
    conn.request(method, path, body=raw, headers=hd)
    r = conn.getresponse()
    status, hdrs, body = r.status, r.getheaders(), r.read().decode("utf-8", "replace")
    conn.close()
    return status, hdrs, body


def cookies(hdrs):
    try:
        return hdrs.get_all("Set-Cookie") or []
    except AttributeError:
        return []


def jbody(body):
    try:
        return json.loads(body)
    except Exception:
        return {}


def write_headers(**extra):
    h = {"X-Client-Id": "stage3smoke01", "X-Svc-Confirm": "1"}
    h.update(extra)
    return h


class LanHandler(m.Handler):
    """模拟局域网来源：覆盖 _is_local，复用同一模块级会话/限速状态。"""

    def _is_local(self):
        return False


PORT_LOCAL = 19031
PORT_LAN = 19032
srv_local = m.DashboardServer(("127.0.0.1", PORT_LOCAL), m.Handler)
srv_lan = m.DashboardServer(("127.0.0.1", PORT_LAN), LanHandler)
threading.Thread(target=srv_local.serve_forever, daemon=True).start()
threading.Thread(target=srv_lan.serve_forever, daemon=True).start()
time.sleep(0.5)

stored_hash = str(m.load_settings().get("accessTokenHash") or "")
print("stored hash prefix: %s..." % stored_hash[:12])

# ---------- 阶段 A：本机 ----------
s, h, b = req(PORT_LOCAL, "GET", "/")
check("H01 GET / serves dashboard html", s == 200 and len(b) > 1000, "status=%s len=%s" % (s, len(b)))

s, h, b = req(PORT_LOCAL, "GET", "/api/settings")
check("H02 GET /api/settings returns hasPassword",
      s == 200 and "hasPassword" in jbody(b), "status=%s body=%s" % (s, b[:160]))

s, h, b = req(PORT_LOCAL, "GET", "/api/backups")
check("H03 GET /api/backups data endpoint alive", s == 200 and isinstance(jbody(b), dict),
      "status=%s body=%s" % (s, b[:160]))

s, h, b = req(PORT_LOCAL, "GET", "/api/queries")
check("H04 GET /api/queries data endpoint alive", s == 200 and isinstance(jbody(b), dict),
      "status=%s body=%s" % (s, b[:160]))

s, h, b = req(PORT_LOCAL, "OPTIONS", "/api/settings",
              headers={"Origin": "http://127.0.0.1:%d" % PORT_LOCAL})
check("H05 same-origin OPTIONS 204", s == 204, "status=%s" % s)

s, h, b = req(PORT_LOCAL, "OPTIONS", "/api/settings",
              headers={"Origin": "http://evil.example"})
check("H06 cross-origin OPTIONS 403", s == 403, "status=%s" % s)

s, h, b = req(PORT_LOCAL, "POST", "/api/settings", data={"defaultWidth": 400},
              headers=write_headers(Origin="http://evil.example"))
check("H07 cross-origin write rejected (P0-2)",
      s == 200 and jbody(b).get("ok") is False
      and "跨源" in str(jbody(b).get("error") or jbody(b).get("msg") or ""),
      "status=%s body=%s" % (s, b[:200]))

s, h, b = req(PORT_LOCAL, "POST", "/api/settings", data={"defaultWidth": 400},
              headers={"X-Client-Id": "stage3smoke01"})
check("H08 write without X-Svc-Confirm rejected (P0-2)",
      s == 200 and jbody(b).get("ok") is False
      and "确认头" in str(jbody(b).get("error") or jbody(b).get("msg") or ""),
      "status=%s body=%s" % (s, b[:200]))

s, h, b = req(PORT_LOCAL, "POST", "/api/settings", data={"lanAccess": "false"},
              headers=write_headers())
check("H09 type validation rejects string bool (P2-11)",
      s == 200 and jbody(b).get("ok") is False and "布尔" in str(jbody(b).get("msg") or ""),
      "status=%s body=%s" % (s, b[:200]))

s, h, b = req(PORT_LOCAL, "POST", "/api/settings", data={"allowedHosts": "example.com"},
              headers=write_headers())
check("H10 type validation rejects string array (P2-11)",
      s == 200 and jbody(b).get("ok") is False and "数组" in str(jbody(b).get("msg") or ""),
      "status=%s body=%s" % (s, b[:200]))

s, h, b = req(PORT_LOCAL, "POST", "/api/settings", raw="{not-json",
              headers=write_headers())
jb = jbody(b)
check("H11 malformed JSON rejected without exception detail",
      s == 200 and jb.get("ok") is False and "请求解析失败" in str(jb.get("error") or "")
      and "Traceback" not in b and "JSONDecodeError" not in b,
      "status=%s body=%s" % (s, b[:200]))

s, h, b = req(PORT_LOCAL, "POST", "/api/auth/verify", data={"password": "x"})
cks = cookies(h)
tok_ck = [c for c in cks if c.startswith("svc_token=")]
check("H12 verify sets HttpOnly session cookie",
      s == 200 and jbody(b).get("ok") is True and len(tok_ck) == 1
      and "HttpOnly" in tok_ck[0],
      "status=%s cookies=%s body=%s" % (s, cks, b[:120]))

s, h, b = req(PORT_LOCAL, "POST", "/api/auth/verify", data={"password": "x"},
              headers={"X-Forwarded-Proto": "https"})
cks = cookies(h)
tok_ck = [c for c in cks if c.startswith("svc_token=")]
check("H13 HTTPS verify sets Secure cookie (P0-4)",
      s == 200 and len(tok_ck) == 1 and "Secure" in tok_ck[0],
      "status=%s cookies=%s" % (s, cks))

check("H14 session cookie carries no password/hash",
      len(tok_ck) == 1 and stored_hash[:12] not in tok_ck[0]
      and "password=x" not in tok_ck[0], str(tok_ck)[:200])

s, raw_hdrs, b = req_noredir(PORT_LOCAL, "POST", "/login", raw="password=x")
cks = [v for k, v in raw_hdrs if k.lower() == "set-cookie"]
check("H15 /login sets HttpOnly cookie",
      s in (200, 301, 302, 303, 307, 308)
      and any("HttpOnly" in c and c.startswith("svc_token=") for c in cks),
      "status=%s cookies=%s" % (s, cks))

logp = ISO / "config" / "svc-dashboard.log"
logtxt = logp.read_text(encoding="utf-8", errors="replace") if logp.exists() else ""
check("H16 access log + structured validation log written to disk (P2-11)",
      "GET /api/settings" in logtxt and "settings patch rejected" in logtxt,
      "log size=%d" % len(logtxt))

# ---------- 阶段 B：局域网模拟 ----------
s, h, b = req(PORT_LAN, "GET", "/api/settings")
check("H17 LAN unauthenticated GET 403", s == 403, "status=%s" % s)

s, h, b = req(PORT_LAN, "GET", "/api/settings?t=" + stored_hash)
check("H18 URL query t credential disabled (P0-4)", s == 403, "status=%s" % s)

s, h, b = req(PORT_LAN, "GET", "/api/settings",
              headers={"X-Access-Token": stored_hash})
check("H19 pass-the-hash rejected (P0-4)", s == 403, "status=%s" % s)

session_token = m._new_session()
s, h, b = req(PORT_LAN, "GET", "/api/settings",
              headers={"Cookie": "svc_token=" + session_token})
check("H20 valid session cookie authenticates on LAN",
      s == 200 and "hasPassword" in jbody(b), "status=%s body=%s" % (s, b[:160]))

s, h, b = req(PORT_LAN, "POST", "/api/auth/verify", data={"token": "WrongPass1"},
              headers={"Cookie": "svc_token=" + session_token})
check("H21 LAN verify rejects wrong password",
      s == 200 and jbody(b).get("ok") is False
      and "密码不正确" in str(jbody(b).get("error") or jbody(b).get("msg") or ""),
      "status=%s body=%s" % (s, b[:200]))

last_body = ""
for _ in range(6):
    s, h, last_body = req(PORT_LAN, "POST", "/login", raw="password=WrongPass1")
    time.sleep(0.55)
check("H22 repeated failures trigger rate limit (P0-4)",
      "尝试过于频繁" in last_body, "tail=%s" % last_body[-200:])

logtxt = logp.read_text(encoding="utf-8", errors="replace") if logp.exists() else ""
check("H23 auth lockout audit log written (P0-4)",
      "auth locked ip=127.0.0.1" in logtxt, "log size=%d" % len(logtxt))

print("\nHTTP TOTAL: PASS=%d FAIL=%d" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
