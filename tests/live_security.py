"""Live security and accounts test against a throw-away engine (tests/throwaway_engine.py) that this script starts and
stops. It never touches data/: not the owner's accounts, pair code or emergency stop. The test passwords are random, live
only in memory and are never printed. Prints PASS/FAIL lines.

    .venv\\Scripts\\python tests\\live_security.py
"""
import atexit, os, secrets, subprocess, sys, tempfile, time
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.getcwd())
PORT = 8785
HOME = tempfile.TemporaryDirectory(prefix="fulato-live-", ignore_cleanup_errors=True)
AE, AP, GOOD, NEW = "admin@example.test", *("Aa1-" + secrets.token_urlsafe(18) for _ in range(3))
ENGINE = subprocess.Popen([sys.executable, "-m", "tests.throwaway_engine", HOME.name, str(PORT)], stdout=subprocess.PIPE, text=True,
                          env={**os.environ, "FULATO_TEST_ADMIN_PASSWORD": AP, "HF_HUB_OFFLINE": "1", "PYTHONUTF8": "1"})
def stop():
    import psutil
    try:
        for p in [*psutil.Process(ENGINE.pid).children(recursive=True), psutil.Process(ENGINE.pid)]: p.kill()
    except psutil.Error: pass
    ENGINE.wait(); time.sleep(1); HOME.cleanup()
atexit.register(stop)
if (ENGINE.stdout.readline() or "").strip() != "up": raise SystemExit("The test engine did not start.")
import json, re, urllib.request, urllib.error
B = f"http://127.0.0.1:{PORT}"
def req(path, body=None, method=None, h=None, raw=None, ctype=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    hd = {"Content-Type": ctype or "application/json"} if data else {}
    hd.update(h or {})
    r = urllib.request.Request(B + path, data=data, headers=hd, method=method or ("POST" if data else "GET"))
    try:
        with urllib.request.urlopen(r, timeout=20) as x:
            t = x.read()
            try: return x.status, json.loads(t or b"{}")
            except Exception: return x.status, {"html": t.decode()}
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read() or b"{}")
        except Exception: return e.code, {}
import random; EM = f"u{random.randint(1000,99999)}@example.test"
RES = []
ok = lambda c, m: (RES.append(bool(c)), print(("PASS " if c else "FAIL ") + m))
for _ in range(60):
    try: req("/api/ping"); break
    except OSError: time.sleep(0.5)
c, j = req("/api/status"); ok(c == 401 and j.get("signin"), "status needs sign-in")
c, j = req("/api/site"); ok(c == 200 and j["brand"], "public site readable")
c, j = req("/api/site", h={"Origin": "http://evil.example"}); ok(c == 401, "other website blocked")
# Public sign-up is closed by default; verify it is refused unless admin explicitly opened it
c, j = req("/api/auth/signup", {"first": "Test", "last": "User", "email": ""+EM+"", "password": GOOD})
if not req("/api/site")[1].get("signup_open"):
    ok(c == 400 and "closed" in j.get("error", ""), f"closed public signup refused: {j.get('error')}")
    c, j = req("/api/auth/login", {"email": AE, "password": AP}); ok(c == 200 and j["user"]["role"] == "admin", "admin login")
    AS = j.get("session", ""); H = {"X-Session": AS}
    c, j = req("/api/admin/users", {"first": "Test", "last": "User", "email": EM, "password": GOOD, "role": "user"}, h=H)
    ok(c == 200, "admin created test member")
    c, j = req("/api/auth/login", {"email": EM.upper(), "password": GOOD}); ok(c == 200 and j["session"] and j["user"]["role"] == "user", "member login works")
    US = j.get("session", "")
else:
    ok(c == 200 and j["session"] and j["user"]["role"] == "user", "signup works")
    US = j.get("session", "")
    c, j = req("/api/auth/signup", {"first": "Test", "last": "User", "email": ""+EM+"", "password": GOOD}); ok(c == 400, "duplicate email refused")
    c, j = req("/api/auth/login", {"email": AE, "password": AP}); ok(c == 200 and j["user"]["role"] == "admin", "admin login")
    AS = j.get("session", ""); H = {"X-Session": AS}
c, j = req("/api/auth/me", h={"X-Session": US}); ok(c == 200 and j["user"]["email"] == ""+EM+"", "me works")
c, j = req("/api/status", h={"X-Session": US}); ok(c == 200, "user can use app")
c, j = req("/api/admin/dashboard", h={"X-Session": US}); ok(c == 403, "member blocked from admin")
c, j = req("/api/admin/catalog", h={"X-Session": US}); ok(c == 403, "member blocked from the catalog")
c, j = req("/api/auth/login", {"email": ""+EM+"", "password": "wrong"}); ok(c == 401, "wrong password refused")
c, j = req("/api/admin/dashboard", h=H); ok(c == 200 and j["users"] >= 2, f"dashboard users={j.get('users')}")
c, j = req("/api/admin/users", h=H); uid = next(u["id"] for u in j["users"] if u["email"] == ""+EM+""); ok("hash" not in json.dumps(j) and "salt" not in json.dumps(j), "no password hashes leaked")
me = next(u["id"] for u in j["users"] if u["email"] == AE)
c, j = req(f"/api/admin/users/{me}", {"disabled": True}, h=H); ok(c == 400, "admin can't disable self")
c, j = req(f"/api/admin/users/{me}", {"role": "user"}, h=H); ok(c == 400, "last admin can't be demoted")
c, j = req(f"/api/admin/users/{uid}", {"disabled": True}, h=H); ok(c == 200, "disable user")
c, j = req("/api/status", h={"X-Session": US}); ok(c == 401, "disabled user's session ends")
c, j = req("/api/auth/login", {"email": ""+EM+"", "password": GOOD}); ok(c == 401 and "turned off" in j.get("error", ""), "disabled user can't sign in")
c, j = req(f"/api/admin/users/{uid}", {"disabled": False, "password": NEW}, h=H); ok(c == 200, "enable + reset password")
c, j = req("/api/auth/login", {"email": ""+EM+"", "password": NEW}); ok(c == 200, "new password works"); US = j.get("session")

# ── admin-only PC setup: a normal account may use the app but not change PC-wide security ──
M = {"X-Session": US}
cur = req("/api/settings", h=H)[1]
c, j = req("/api/settings", {"allow_commands": not cur["allow_commands"]}, h=M); ok(c == 403, "member can't turn on 'run programs'")
c, j = req("/api/settings", {"lan": not cur["lan"]}, h=M); ok(c == 403, "member can't open LAN")
c, j = req("/api/settings", {"user_title": cur["user_title"], "voice_rate": cur["voice_rate"]}, h=M); ok(c == 403, "member can't change the owner's settings")
c, j = req("/api/pair", h=M); ok(c == 403, "member can't read the phone pair code")
for p in ("/api/skills", "/api/providers", "/api/schedule"):
    c, j = req(p, h=M); ok(c == 200, "member has " + p)
# P0: nothing that controls the owner's PC, installs code or uses the owner's credentials
for p, body in (("/api/apps", None), ("/api/action", {"name": "lock_pc", "args": {}}), ("/api/mic", {"on": False}),
                ("/api/listen", {}), ("/api/stop", {}), ("/api/telegram", {"test": True}),
                ("/api/skills/install", {"url": "https://github.com/x/y"}), ("/api/skills/create", {"name": "x"}),
                ("/api/agents", {"name": "x"}), ("/api/agents/active", {"id": ""}),
                ("/api/apis", {"name": "x"})):
    c, j = req(p, body, h=M); ok(c == 403, "member blocked: " + p)
c, j = req("/api/schedule", {"kind": "alarm", "when": "in 50 minutes", "text": ""}, h=M); ok(c == 403, "member can't set PC alarms")
c, j = req("/api/schedule", {"kind": "task", "when": "in 50 minutes", "text": "run notepad"}, h=M); ok(c == 403, "member can't schedule PC tasks")
c, j = req("/api/video/jobs", h=M); ok(c == 200, "member has the Video Studio")
req("/api/admin/site", {"features": {"video_studio": False}}, h=H)
c, j = req("/api/video/jobs", h=M); ok(c == 403, "member has no Video Studio while it is off")
req("/api/admin/site", {"features": {"video_studio": True}}, h=H)
c, j = req("/api/providers", h=H); before = len(j["providers"])
c, j = req("/api/providers", {"kind": "groq", "name": "mine", "api_key": "test-not-a-key", "check": False}, h=M)
c, j = req("/api/providers", h=H); ok(len(j["providers"]) == before and "test-not-a-key" not in json.dumps(j), "a member's own key stays out of the admin's list")
c, j = req("/api/settings", h=M); ok(c == 200, "member can read settings")
c, j = req("/api/admin/system", h=M); ok(c == 403, "member can't read admin system info")
c, j = req("/api/admin/system", h=H); ok(c == 200 and "gpus" in j["hardware"] and j["recommended"]["model"], f"admin system info: {j.get('recommended', {}).get('model')}")
# ── bad settings values are refused, not saved ──
c, j = req("/api/settings", {"mode": "bogus", "companion_minutes": "abc", "online": "x", "call_names": "abc"}, h=H)
ok(c == 200 and j["mode"] == cur["mode"] and j["companion_minutes"] == cur["companion_minutes"] and j["call_names"] == cur["call_names"], "bad settings values ignored")
old = req("/api/site")[1]
c, j = req("/api/admin/site", {"announcement": "Test notice", "headline": "How can I help you today?"}, h=H); ok(c == 200 and j["announcement"] == "Test notice", "site content saved")
c, j = req("/api/site"); ok(j["announcement"] == "Test notice", "public site shows change")
c, j = req("/api/admin/site", {"brand": ""}, h=H); ok(c == 400, "empty brand refused")
req("/api/admin/site", {"announcement": old["announcement"]}, h=H)
c, j = req("/api/admin/site", h=H); ok(all(v["client_secret"] == "" for v in j["oauth"].values()), "oauth secrets never returned")
bnd = "xx"
body = (f"--{bnd}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.png\"\r\nContent-Type: image/png\r\n\r\nnotanimage\r\n--{bnd}--\r\n").encode()
c, j = req("/api/admin/photo", raw=body, ctype=f"multipart/form-data; boundary={bnd}", h=H); ok(c == 400, f"fake image refused: {j.get('error')}")
c, j = req("/api/auth/oauth/google/begin", {}, h=H); ok(c == 400, f"google off until keys added: {j.get('error')}")
c, j = req("/api/admin/site", {"oauth": {"google": {"client_id": "test-id.apps.googleusercontent.com", "client_secret": "s3cret"}}}, h=H)
c, j = req("/api/site"); ok("google" in j["sign_in_with"], "google button appears when keys saved")
c, j = req("/api/auth/oauth/google/begin", {}); ok(c == 200 and "accounts.google.com" in j["url"] and "redirect_uri=http%3A%2F%2Flocalhost" in j["url"], "google flow starts")
c, j = req("/api/auth/oauth/poll/" + j["poll"]); ok(j.get("waiting"), "poll waits")
c, j = req("/api/auth/oauth/google/callback?state=bogus&code=x"); ok(c == 200, "bad state handled")
req("/api/admin/site", {"oauth": {"google": {"clear": True}}}, h=H)
c, j = req("/api/site"); ok("google" not in j["sign_in_with"], "keys removed")
req("/api/auth/logout", {}, h={"X-Session": US})
c, j = req("/api/status", h={"X-Session": US}); ok(c == 401, "logout ends session")
for i in range(7): c, j = req("/api/auth/login", {"email": ""+EM+"", "password": "bad" + str(i)})
ok(c == 401 and "Too many" in j.get("error", ""), "brute force throttled")
c, j = req(f"/api/admin/users/{uid}", method="DELETE", h=H); ok(c == 200, "delete user")
c, j = req("/api/command", {"text": "hi"}, h={}); ok(c == 401, "command needs sign-in")
c, j = req("/api/listen", {}); ok(c == 200, "desktop hotkey still works")
import asyncio
try:
    import websockets
    async def w(s):
        try:
            async with websockets.connect(f"ws://127.0.0.1:{PORT}/ws?session={s}") as ws:
                return json.loads(await ws.recv())["type"]
        except Exception as e: return type(e).__name__
    ok(asyncio.run(w("nope")) != "hello", "websocket refuses without session")
    ok(asyncio.run(w(AS)) == "hello", "websocket works signed in")
except ImportError: print("skip ws")
# ── P0: per-device tokens (requests through a tunnel look like this: a proxy header on a 127.0.0.1 socket) ──
R = {"X-Forwarded-For": "203.0.113.9"}
code = req("/api/pair", h=H)[1]["code"]
c, j = req("/api/site", h={**R, "X-Token": code}); ok(c == 401, "remote: the pair code alone no longer opens the app")
c, j = req("/api/devices/pair", {"name": "test phone"}, h={**R, "X-Token": "000000" if code != "000000" else "111111"}); ok(c == 401, "remote: wrong pair code can't pair")
c, j = req("/api/devices/pair", {"name": "test phone"}, h={**R, "X-Token": code}); DT = j.get("token", ""); ok(c == 200 and DT.startswith("dev_"), "remote: pair code gives a device token")
c, j = req("/api/site", h={**R, "X-Token": DT}); ok(c == 200, "remote: device token opens the app")
c, j = req("/api/status", h={**R, "X-Token": DT, **H}); ok(c == 200, "remote: device token + admin session works")
c, j = req("/api/admin/devices", h=H); dev = [d for d in j.get("devices", []) if d["name"] == "test phone"]; ok(c == 200 and dev and "hash" not in json.dumps(j), "admin sees the device (no key hash)")
c, j = req("/api/admin/halt", {"on": False}, h={**R, "X-Token": DT, **H}); ok(c == 403, "remote: can't turn the emergency stop off")
c, j = req("/api/admin/approvals/x", {"allow": True}, h={**R, "X-Token": DT, **H}); ok(c == 403, "remote: can't approve PC actions")
c, j = req("/api/admin/halt", {"on": True}, h=H); ok(c == 200 and j["halted"], "emergency stop on")
c, j = req("/api/action", {"name": "lock_pc", "args": {}}, h=H); ok(c >= 400, "emergency stop blocks PC buttons")
c, j = req("/api/admin/devices", h=H); ok(j.get("halted") is True, "halt state is reported")
c, j = req("/api/admin/halt", {"on": False}, h=H); ok(c == 200 and not j["halted"], "emergency stop off on this PC")
c, j = req(f"/api/admin/devices/{dev[0]['id'] if dev else 'x'}", method="DELETE", h=H); ok(c == 200, "revoke device")
c, j = req("/api/site", h={**R, "X-Token": DT}); ok(c == 401, "revoked device token stops working")
try:
    import asyncio, websockets
    async def wr(tok):
        try:
            async with websockets.connect(f"ws://127.0.0.1:{PORT}/ws?token={tok}&session={AS}", additional_headers=R) as ws:
                return json.loads(await ws.recv())["type"]
        except Exception as e: return type(e).__name__
    ok(asyncio.run(wr(code)) != "hello", "remote websocket refuses the bare pair code")
except (ImportError, TypeError): print("skip remote ws")

req("/api/auth/logout", {}, h=H)
c, j = req("/api/auth/login", {"email": AE, "password": AP}); H = {"X-Session": j["session"]}
for u in req("/api/admin/users", h=H)[1]["users"]:
    if u["email"].endswith("@example.test") and u["email"] != AE: req(f"/api/admin/users/{u['id']}", method="DELETE", h=H)
print("test users left:", sum(u["email"].endswith("@example.test") and u["email"] != AE for u in req("/api/admin/users", h=H)[1]["users"]))
req("/api/auth/logout", {}, h=H)

print(f"\n{sum(RES)}/{len(RES)} passed")
raise SystemExit(0 if all(RES) else 1)
