"""Live feature test against the running engine: mic on/off, reminders, notes, Telegram (not set up),
video edit + change + restyle + preview streaming. Uses C:\\Users\\<you>\\Desktop\\TOMA.mp4 or the path in
TEST_VIDEO (read only; edits go to Videos\\Edited). Takes a few minutes (GPU). Prints PASS/FAIL lines."""
import json, os, re, time, urllib.request, urllib.error
from pathlib import Path

B = "http://127.0.0.1:8765"
ROOT = Path(__file__).resolve().parents[1]
import sys; sys.path.insert(0, str(ROOT))
from assistant.accounts import admin_note
note = admin_note() or ""
if not note:  # the written-down sign-in is gone once the admin sets their own password
    import os as _os
    note = f"Email: {_os.environ.get('FULATO_ADMIN_EMAIL', '')} Password: {_os.environ.get('FULATO_ADMIN_PASSWORD', '')}"
    if not _os.environ.get("FULATO_ADMIN_PASSWORD"):
        raise SystemExit("Set FULATO_ADMIN_EMAIL and FULATO_ADMIN_PASSWORD (your admin sign-in) to run this test.")
email = re.search(r"Email:\s*(\S+)", note).group(1)
pw = re.search(r"Password:\s*(\S+)", note).group(1)
res = []
TAG = f"TEST {int(time.time())}"  # unique per run


def req(path, body=None, method=None, sess="", headers=None, raw=False):
    h = {"X-Session": sess, **(headers or {})}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    r = urllib.request.Request(B + path, data=data, headers=h, method=method or ("POST" if body is not None else "GET"))
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            b = x.read()
            return x.status, (b if raw else json.loads(b or b"{}")), dict(x.headers)
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b), {}
        except Exception:
            return e.code, b[:200], {}


def check(name, ok, info=""):
    res.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{info}]" if info else ""), flush=True)


for _ in range(120):
    try:
        if req("/api/ping")[0] == 200: break
    except Exception: pass
    time.sleep(2)
c, j, _ = req("/api/auth/login", {"email": email, "password": pw})
S = j.get("session", "")
check("admin login", c == 200 and S)

# mic
c, st, _ = req("/api/status", sess=S)
check("status has mic_on", "mic_on" in st, f"mic_on={st.get('mic_on')}")
c, j, _ = req("/api/mic", {"on": False}, sess=S)
check("mic off", c == 200 and j.get("on") is False)
c, st, _ = req("/api/status", sess=S)
check("status shows mic off", st.get("mic_on") is False)
c, j, _ = req("/api/mic", {"on": True}, sess=S)
check("mic on again", c == 200 and j.get("on") is True)

# schedule / notes / telegram
c, j, _ = req("/api/schedule", {"kind": "remind", "when": "in 30 minutes", "text": TAG}, sess=S)
check("add reminder", c == 200 and "Reminder set" in j.get("result", ""), j.get("result", j))
c, j, _ = req("/api/schedule", {"kind": "remind", "when": "blah nonsense", "text": "x"}, sess=S)
check("bad time rejected", c == 400, str(j)[:80])
c, j, _ = req("/api/schedule", sess=S)
mine = [i for i in j["items"] if i["text"] == TAG]
check("reminder listed", len(mine) == 1)
if mine:
    c, j2, _ = req(f"/api/schedule/{mine[0]['id']}", method="DELETE", sess=S)
    check("reminder cancelled", c == 200, j2.get("result"))
c, j, _ = req("/api/notes", {"text": TAG + " note"}, sess=S)
c, j, _ = req("/api/schedule", sess=S)
n = [x for x in j["notes"] if x["text"] == TAG + " note"]
check("note saved", len(n) == 1)
if n:
    req(f"/api/notes/{n[0]['id']}", method="DELETE", sess=S)
check("telegram state", "ready" in j["telegram"], str(j["telegram"]))
c, j, _ = req("/api/telegram", {"test": True}, sess=S)
check("telegram test without setup gives a clear message", c in (200, 400), str(j)[:120])
c, j, _ = req("/api/schedule", sess="")
check("schedule needs sign-in", c == 401)

if os.environ.get("SKIP_VIDEO"):  # quick run without the GPU video part
    print(f"\n{sum(res)}/{len(res)} passed (video skipped)")
    raise SystemExit(0 if all(res) else 1)

# video
c, j, _ = req("/api/video/jobs", sess=S)
check("video jobs list", c == 200 and "jobs" in j)
c, j, _ = req("/api/video/edit", {"path": "nonexistent-video-xyz", "style": "vlog"}, sess=S)
check("missing video -> clear error", c == 400, str(j)[:100])
t0 = time.time()
c, j, _ = req("/api/video/edit", {"path": os.environ.get("TEST_VIDEO", str(Path.home() / "Desktop" / "TOMA.mp4")), "style": "ব্লগ টাইপ", "request": "title: Test Vlog"}, sess=S)
check("start vlog edit", c == 200 and j["job"]["style"] == "vlog", str(j)[:120])
jid = j["job"]["id"]


def wait(jid, limit=600):
    while time.time() - t0 < limit:
        _, jl, _ = req("/api/video/jobs", sess=S)
        job = next(x for x in jl["jobs"] if x["id"] == jid)
        if job["status"] in ("done", "error", "cancelled"):
            return job
        time.sleep(3)
    return job


job = wait(jid)
check("vlog edit done", job["status"] == "done", f"{time.time()-t0:.0f}s {job.get('error') or job['output']}")
if job["status"] == "done":
    c, b, h = req(f"/api/video/{jid}/file?session={S}", raw=True, headers={"Range": "bytes=0-1023"})
    check("preview file streams with range (video tag)", c == 206 and len(b) == 1024, f"{c} {h.get('Content-Type')}")
    c, b, h = req(f"/api/video/{jid}/source?session={S}", raw=True, headers={"Range": "bytes=0-99"})
    check("original streams", c == 206)
    c, b, h = req(f"/api/video/{jid}/file", raw=True)
    check("preview needs session", c == 401)
    t0 = time.time()
    c, j, _ = req("/api/video/edit", {"job": jid, "request": "মিউজিক বাদ দাও, বড় ক্যাপশন"}, sess=S)
    check("change request accepted", c == 200 and j["job"]["opts"].get("music") is False, str(j)[:160])
    if c == 200:
        j2 = wait(j["job"]["id"])
        check("changed version done fast (reused transcript)", j2["status"] == "done", f"{time.time()-t0:.0f}s v{j2.get('version')} {j2.get('error') or j2['output']}")
    c, j, _ = req("/api/video/edit", {"job": jid, "request": "", "style": "2d"}, sess=S)
    if c == 200:
        j3 = wait(j["job"]["id"])
        check("restyle to 2d done", j3["status"] == "done", f"{time.time()-t0:.0f}s {j3.get('error') or j3['output']}")
    c, j, _ = req("/api/video/edit", {"job": jid, "request": "asdf qwerty"}, sess=S)
    check("unclear change -> helpful error", c == 400, str(j)[:100])

print(f"\n{sum(res)}/{len(res)} passed")
raise SystemExit(0 if all(res) else 1)
