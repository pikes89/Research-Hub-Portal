#!/usr/bin/env python3
"""Research Hub helper: serves the dashboard on http://127.0.0.1:8765 and a tiny local API
(schedule, run log, download summary). Localhost only; no internet access; no credentials."""
import json, os, datetime, time, subprocess, importlib.util
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, "data")
ARCH = "/Volumes/YOUR_NAS_SHARE/research-archive/Portal"
_sp = importlib.util.spec_from_file_location("hub_pause", os.path.join(HERE, "hub-pause.py")); hp = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(hp)
PORT = 8787; OK_HOSTS = {"127.0.0.1:%d" % PORT, "localhost:%d" % PORT}
TS_HOST = "your-mac.your-tailnet.ts.net"; TS_OWNER = "you@example.com"
STATIC = {"/": "dashboard.html", "/dashboard.html": "dashboard.html", "/status.js": "status.js", "/bots": "bots.html"}
os.makedirs(DATA, exist_ok=True)

def load_schedule():
    try:
        s = json.load(open(os.path.join(DATA, "schedule.local.json")))
    except Exception:
        s = {}
    return {"interval_hours": min(4, max(1, int(s.get("interval_hours", 4)))), "enabled": bool(s.get("enabled", True))}

def known_hosts():
    """This Mac first. Local files only: the NAS may be blocked or slow here."""
    r = hp.rd(hp.ROLES); me = hp.hl.me()
    return [me] + [h for h in (r.get("primary"), r.get("alternate")) if h and h != me]
def pause_state():
    c = hp.rd(os.path.join(DATA, "bots.cache.json")); hs = known_hosts(); d = hp.rd(hp.LOCAL); out = []
    for h in hs:
        e = hp.entry(h, d); me = h == hs[0]; b = (c.get("mine") if me else c.get("theirs")) or {}
        # own Mac: the gate reads the same local file, so it obeys at once. Other Mac: only its own heartbeat proves it got the message
        e.update(host=h, me=me, text=hp.text(e), confirmed=me or (b.get("pause") or {}).get("saved", -1) >= e["saved"] or not e["saved"],
                 running=hp.running() if me else bool(b.get("running")), heard=b.get("ts", 0))
        e["safe"] = e["paused"] and e["confirmed"] and not e["running"]; out.append(e)
    return out
def topics_state():
    """Recommended topics (libmap.py 'ready' list) with what happened to each: queued here, added/failed (shared on the NAS,
    copied by hub-auto to data/topics.cache.json), or already in the download queue under that name or folder."""
    try: ready = (json.load(open(os.path.join(DATA, "libmap.json"))).get("suggest") or {}).get("ready", [])
    except Exception: ready = []
    try: c = json.load(open(os.path.join(DATA, "topics.cache.json")))
    except Exception: c = {}
    try: queued = json.load(open(os.path.join(DATA, "topic-approve.json")))
    except Exception: queued = []
    done, qn, qf = c.get("done", {}), {n.lower() for n in c.get("queue_names", [])}, set(c.get("queue_folders", []))
    for r in ready:
        d = done.get(r["id"]) or {}
        if d.get("ok"): r["status"] = "waiting for a slot" if "waiting" in d.get("info", "") else "added"
        elif r["name"].lower() in qn or r["folder"] in qf: r["status"] = "in queue"
        elif r["id"] in queued: r["status"] = "approved, starting…"
        elif d: r["status"] = "failed"; r["info"] = d.get("info", "")
    return {"ready": ready, "active": c.get("active"), "cap": 20}
def doctor_state():
    """Latest AI doctor report (copied from the NAS by hub-auto) plus the ids approved here but not yet run."""
    try: d = json.load(open(os.path.join(DATA, "doctor.cache.json")))
    except Exception: d = {}
    try: queued = json.load(open(os.path.join(DATA, "doctor-approve.json")))
    except Exception: queued = []
    for p in d.get("proposals", []):
        if p.get("id") in queued and p.get("status") == "waiting for approval": p["status"] = "approved, starting…"
    return d
def kick_bot():
    """Run the bot now so the change reaches the NAS without waiting for its next turn (no-op if it is already running)."""
    try: subprocess.Popen(["launchctl", "kickstart", "gui/%d/com.researchhub.bot" % os.getuid()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception: pass

def slots(iv): return [h for h in range(8, 20) if (h - 8) % iv == 0]

def runs(n=60):
    out = []
    try:
        for l in open(os.path.join(DATA, "runs.cache.jsonl")):
            try: out.append(json.loads(l))
            except Exception: pass
    except Exception: pass
    seen = {}   # one record per run (host + start time); a run reported twice keeps its last record
    for r in out: seen[(r.get("host"), r.get("started"))] = r
    out = list(seen.values())
    return out[-n:][::-1], out

def summary(all_runs):
    PH = datetime.timezone(datetime.timedelta(hours=8))  # dates follow Philippine time
    now = datetime.datetime.now(PH).replace(tzinfo=None); today = now.date()
    wk = today - datetime.timedelta(days=today.weekday()); mo = today.replace(day=1)
    B = {"today": {"files": 0, "stats": set(), "topics": {}}, "week": {"files": 0, "stats": set(), "topics": {}}, "month": {"files": 0, "stats": set(), "topics": {}}}
    src = "archive"
    try: rows = json.load(open(os.path.join(DATA, "archive.cache.json")))["files"]
    except Exception: rows = None
    if rows:
        for topic, stem, mt in rows:
            d = datetime.datetime.fromtimestamp(mt, PH).date()
            for k, lo in (("today", today), ("week", wk), ("month", mo)):
                if d >= lo:
                    B[k]["files"] += 1; B[k]["stats"].add(stem); B[k]["topics"][topic] = B[k]["topics"].get(topic, 0) + 1
    else:
        src = "log"
        for r in all_runs:
            d = datetime.datetime.fromtimestamp(r["finished"] / 1000, PH).date()
            for k, lo in (("today", today), ("week", wk), ("month", mo)):
                if d >= lo:
                    B[k]["files"] += r.get("files", 0)
                    for t in r.get("topics", []): B[k]["topics"][t] = B[k]["topics"].get(t, 0) + 0
    res = {}
    for k, lo in (("today", today), ("week", wk), ("month", mo)):
        rr = [r for r in all_runs if datetime.datetime.fromtimestamp(r["finished"] / 1000, PH).date() >= lo]
        res[k] = {"files": B[k]["files"], "statistics": len(B[k]["stats"]) if src == "archive" else B[k]["files"] // 2,
                  "topics": B[k]["topics"], "runs": len(rr), "ok": sum(1 for r in rr if r["result"] == "success"),
                  "errors": sum(1 for r in rr if r["result"] == "error"), "partial": sum(1 for r in rr if r["result"] == "partial")}
    res["source"] = src
    return res

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _ok_origin(self):
        h = self.headers.get("Host", "")
        if h in OK_HOSTS:
            o = self.headers.get("Origin")
            return o is None or o.replace("http://", "") in OK_HOSTS
        if h == TS_HOST:  # via `tailscale serve` (tailnet only): require the owner's Tailscale identity
            if self.headers.get("Tailscale-User-Login", "") != TS_OWNER: return False
            o = self.headers.get("Origin")
            return o is None or o == "https://" + TS_HOST
        return False
    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if not self._ok_origin(): return self._send(403, {"error": "forbidden"})
        path = self.path.split("?")[0]
        if path == "/api/state":
            recent, allr = runs(); s = load_schedule()
            return self._send(200, {"schedule": s, "slots": slots(s["interval_hours"]), "runs": recent, "summary": summary(allr),
                                    "runNowPending": os.path.exists(os.path.join(DATA, "run-now")), "pause": pause_state()})
        if path == "/api/pause": return self._send(200, {"macs": pause_state()})
        if path == "/api/doctor": return self._send(200, doctor_state())
        if path == "/api/topics": return self._send(200, topics_state())
        if path == "/api/bots":
            try: return self._send(200, open(os.path.join(DATA, "bots.cache.json"), "rb").read())
            except Exception: return self._send(200, {"messages": [], "note": "bot has not run yet"})
        if path in STATIC:
            fp = os.path.join(HERE, STATIC[path])
            if os.path.exists(fp):
                ct = "text/html; charset=utf-8" if fp.endswith(".html") else "application/javascript"
                return self._send(200, open(fp, "rb").read(), ct)
        self._send(404, {"error": "not found"})
    def do_POST(self):
        if not self._ok_origin() or "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._send(403, {"error": "forbidden"})
        try:
            n = int(self.headers.get("Content-Length", 0)); body = json.loads(self.rfile.read(min(n, 4096)) or b"{}")
        except Exception:
            return self._send(400, {"error": "bad request"})
        if self.path == "/api/schedule":
            iv = body.get("interval_hours")
            if iv not in (1, 2, 3, 4) or not isinstance(body.get("enabled", True), bool):
                return self._send(400, {"error": "interval_hours must be 1, 2, 3 or 4"})
            json.dump({"interval_hours": iv, "enabled": body.get("enabled", True), "saved": int(time.time() * 1000)}, open(os.path.join(DATA, "schedule.local.json"), "w"))
            return self._send(200, {"schedule": load_schedule(), "slots": slots(iv)})
        if self.path == "/api/pause":
            try: hp.apply(body.get("action"), body.get("target", "both"), body.get("duration", "manual"), known_hosts())
            except (ValueError, TypeError) as e: return self._send(400, {"error": str(e)})
            kick_bot(); return self._send(200, {"macs": pause_state()})
        if self.path == "/api/doctor/approve":
            pid = body.get("id"); d = doctor_state()
            if not isinstance(pid, str) or not any(p.get("id") == pid and p.get("status") == "waiting for approval" for p in d.get("proposals", [])):
                return self._send(400, {"error": "that fix is no longer waiting for approval"})
            fp = os.path.join(DATA, "doctor-approve.json")
            try: ids = json.load(open(fp))
            except Exception: ids = []
            if pid not in ids: ids.append(pid)
            json.dump(ids, open(fp, "w")); kick_bot()
            return self._send(200, {"approved": pid, "note": "The bot runs it within 2 minutes."})
        if self.path == "/api/topic/approve":
            tid = body.get("id"); st = topics_state()
            item = next((r for r in st["ready"] if r["id"] == tid), None) if isinstance(tid, str) else None
            if not item: return self._send(400, {"error": "that topic is not on the recommended list"})
            if item.get("status") not in (None, "failed"): return self._send(400, {"error": "already " + item["status"]})
            fp = os.path.join(DATA, "topic-approve.json")
            try: ids = json.load(open(fp))
            except Exception: ids = []
            if tid not in ids: ids.append(tid)
            json.dump(ids, open(fp, "w")); kick_bot()
            return self._send(200, {"approved": tid, "note": "The bot adds it to the download queue within 2 minutes."})
        if self.path == "/api/runnow":
            open(os.path.join(DATA, "run-now"), "w").close(); return self._send(200, {"runNowPending": True})
        self._send(404, {"error": "not found"})

if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
