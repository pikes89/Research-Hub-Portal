#!/usr/bin/env python3
"""AI doctor for Research Hub. The script bots (hub-bot.py) stay the always-on guard; this file decides, for free,
when the AI doctor (Claude scheduled task 'hub-doctor', Sonnet) is worth waking, gives it a compact picture,
stores its report, and runs ONLY owner-approved fixes from a fixed menu.
  hub-doctor.py request <kind> <text>      queue a reason to look (bots call this; same reason not re-queued for 6 h)
  hub-doctor.py gate                       RUN (+ reasons) or SKIP; takes the doctor lock; max 6 doctor runs per PH day
  hub-doctor.py context                    compact JSON picture of both Macs for the AI
  hub-doctor.py report < report.json       save the AI's report, post one line to the bot channel, release the lock
  hub-doctor.py apply <proposal-id>        run an owner-approved fix from the menu (hub-bot calls this)
  hub-doctor.py status                     queue, today's runs, latest report
Files: _hub/doctor/ (requests.json, state.json, lock.json, latest.json, reports/)."""
import json, os, re, sys, time, shutil, subprocess, importlib.util
H = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(H, "data")
sp = importlib.util.spec_from_file_location("hub_lock", os.path.join(H, "hub-lock.py")); hl = importlib.util.module_from_spec(sp); sp.loader.exec_module(hl)
DOC = os.path.join(hl.HUB, "doctor"); REQ, ST, LOCK, LATEST = (os.path.join(DOC, f) for f in ("requests.json", "state.json", "lock.json", "latest.json"))
ARCH = os.path.join(os.path.dirname(hl.HUB), "Portal"); MSG = os.path.join(hl.HUB, "bots", "messages.jsonl")
CAP, DEDUPE, LOCK_MIN = 6, 6 * 3600, 40
ME = hl.me()
MENU = {  # action: (args, what it does) -- the ONLY changes the doctor can cause, and only after the owner presses Approve
    "remount-nas": (0, "force-unmount and remount the NAS share on that Mac"),
    "restart-dashboard-server": (0, "restart the local dashboard server on that Mac"),
    "rebuild-dashboard": (0, "rebuild the dashboard page from the NAS on that Mac"),
    "run-mirror": (0, "start the Google Drive mirror now (the Mac with rclone)"),
    "move-unsorted": (2, "move one file from Portal/Unsorted into an existing topic folder (move only, never overwrite)"),
    "add-topic": (2, "add a topic to the download queue as active (name, CamelCase folder); max 20 active"),
    "mark-nothing-new": (1, "re-mark one run (by its 'started' ms) from error to success because nothing new existed"),
}

def now(): return time.time()
def ph_day(): return hl.ph_now().strftime("%Y%m%d")
def jw(p, x):
    os.makedirs(os.path.dirname(p), exist_ok=True); return hl.put(p, json.dumps(x, indent=1))
def norm(t): return re.sub(r"\d+", "#", (t or "").strip().lower())[:160]
def say(kind, text): hl.append(MSG, json.dumps({"ts": int(now()), "from": ME, "to": "all", "kind": kind, "text": text}))

def request(kind, text):
    if not os.path.isdir(hl.HUB): return "NAS not reachable"
    q = hl.jload(REQ, {}) or {}; k = kind + ":" + norm(text)
    old = q.get(k)
    if old and now() - old.get("ts", 0) < DEDUPE: return "already queued"
    q[k] = {"ts": int(now()), "kind": kind, "text": text[:300], "from": ME, "done": False}
    for kk in [kk for kk, v in q.items() if now() - v.get("ts", 0) > 3 * 86400]: q.pop(kk)   # keep the file small
    jw(REQ, q); return "queued"

def _scheduled(st):
    """Daily summaries (after the morning and evening sync checks) and one topic tidy-up, all in Philippine time."""
    n = hl.ph_now(); day = ph_day(); m = n.hour * 60 + n.minute; out = []
    if m >= 8 * 60 and st.get("am") != day and m < 20 * 60 + 30: out.append(("summary-am", "morning summary"))
    if m >= 20 * 60 + 40 and st.get("pm") != day: out.append(("summary-pm", "evening summary of today's runs"))
    if m >= 12 * 60 and st.get("topics") != day: out.append(("topics", "daily topic tidy-up: exhausted topics, Unsorted files"))
    return out

def gate():
    if not os.path.isdir(hl.HUB): return "SKIP NAS not reachable"
    if os.path.exists(os.path.join(D, "doctor-off")): return "SKIP doctor switched off on this Mac (data/doctor-off)"
    lk = hl.jload(LOCK)
    if lk and now() - lk.get("ts", 0) < LOCK_MIN * 60: return "SKIP another doctor run is active (%s)" % lk.get("host")
    st = hl.jload(ST, {}) or {}
    if st.get("day") != ph_day(): st = {"day": ph_day(), "calls": 0, "am": st.get("am"), "pm": st.get("pm"), "topics": st.get("topics")}
    q = hl.jload(REQ, {}) or {}
    todo = [dict(v, key=k) for k, v in q.items() if not v.get("done")]
    todo += [{"key": k, "kind": k, "text": t, "from": "schedule"} for k, t in _scheduled(st)]
    if not todo: return "SKIP nothing to look at"
    if st.get("calls", 0) >= CAP: return "SKIP daily cap reached (%d doctor runs today)" % CAP
    st["calls"] = st.get("calls", 0) + 1
    jw(ST, st); jw(LOCK, {"host": ME, "ts": int(now()), "todo": [t["key"] for t in todo]})
    return "RUN\n" + json.dumps(todo, indent=1)

def _tail(p, n): return hl.jlines(p)[-n:]
def context():
    """Everything the doctor needs in one read (a few KB), so it does not wander through the disk."""
    c = {"now_ph": hl.ph_now().strftime("%Y-%m-%d %H:%M"), "asked_by": ME}
    lk = hl.jload(LOCK) or {}; q = hl.jload(REQ, {}) or {}
    c["reasons"] = [q.get(k, {"kind": k}) for k in lk.get("todo", [])]
    c["role"] = hl.role(); c["download_lock"] = hl.info(); c["pause"] = hl.jload(os.path.join(hl.HUB, "pause.json"), {})
    c["bots"] = {}
    for f in os.listdir(os.path.join(hl.HUB, "bots")) if os.path.isdir(os.path.join(hl.HUB, "bots")) else []:
        if f.endswith(".json"):
            b = hl.jload(os.path.join(hl.HUB, "bots", f)) or {}
            b["age_min"] = int((now() - b.get("ts", 0)) // 60); (b.get("last_run") or {}).pop("topics", None)
            c["bots"][f[:-5]] = b
    c["runs_last_12"] = [{k: r.get(k) for k in ("host", "result", "files", "planned", "note")} | {"started_ph": hl.ph_date(r.get("started", 0) / 1000).isoformat(), "started": r.get("started")}
                         for r in _tail(os.path.join(hl.HUB, "runs.jsonl"), 12)]
    c["bot_messages_last_20"] = [{"ts": m.get("ts"), "from": m.get("from"), "kind": m.get("kind"), "text": (m.get("text") or "")[:200]} for m in _tail(MSG, 20)]
    c["sync_checks"] = hl.jload(os.path.join(hl.HUB, "selftest.json"), {})
    c["dashboards"] = {h: {k: v for k, v in (hl.jload(os.path.join(hl.HUB, "views", h + ".json"), {}) or {}).items() if k != "page"} for h in c["bots"]}
    tq = hl.jload(os.path.join(hl.HUB, "topic-queue.json"), {}) or {}
    c["topics"] = [{k: t.get(k) for k in ("name", "status", "have", "folder", "done_reason")} for t in tq.get("topics", [])]
    try: c["unsorted_files"] = sorted(os.listdir(os.path.join(ARCH, "Unsorted")))
    except OSError: c["unsorted_files"] = None
    try: c["topic_folders"] = sorted(d for d in os.listdir(ARCH) if os.path.isdir(os.path.join(ARCH, d)))
    except OSError: c["topic_folders"] = None
    # Library map (libmap.py, written by every dashboard build): coverage gaps and old topics, for targeted add-topic proposals
    lm = hl.jload(os.path.join(hl.HUB, "libmap.json"), None) or hl.jload(os.path.join(H, "data", "libmap.json"), {}) or {}
    c["library_map"] = {"built": lm.get("built"), "stats": lm.get("stats"), "gaps": (lm.get("suggest") or {}).get("gaps", [])[:8],
                        "stale": (lm.get("suggest") or {}).get("stale", []), "topic_sizes": {t["t"]: t["n"] for t in lm.get("topics", [])}}
    prev = hl.jload(LATEST, {}) or {}
    c["previous_report"] = {k: prev.get(k) for k in ("ts", "summary", "owner_action")} | {"proposals": [{k: p.get(k) for k in ("id", "action", "args", "status")} for p in prev.get("proposals", [])]}
    c["fix_menu"] = {k: v[1] for k, v in MENU.items()}
    return json.dumps(c, indent=1, default=str)

def report(raw):
    """Input JSON: {summary, owner_action, findings:[...], proposals:[{action,args,host,why}], body (markdown)}."""
    r = json.loads(raw); ts = int(now()); lk = hl.jload(LOCK) or {}
    props, notes = [], []
    for i, p in enumerate(r.get("proposals") or []):
        a = p.get("action"); args = [str(x) for x in (p.get("args") or [])]
        if a in MENU and len(args) == MENU[a][0]:
            props.append({"id": "%d-%d" % (ts, i), "action": a, "args": args, "host": p.get("host") or "", "why": (p.get("why") or "")[:300], "status": "waiting for approval"})
        else: notes.append("not on the fix menu, needs the owner or a dev session: %s %s (%s)" % (a, args, (p.get("why") or "")[:200]))
    out = {"ts": ts, "by": ME, "summary": (r.get("summary") or "")[:600], "owner_action": (r.get("owner_action") or "")[:400],
           "findings": [str(x)[:300] for x in (r.get("findings") or [])][:12] + notes, "proposals": props,
           "body": (r.get("body") or "")[:8000], "reasons": lk.get("todo", [])}
    os.makedirs(os.path.join(DOC, "reports"), exist_ok=True)
    hl.put(os.path.join(DOC, "reports", hl.ph_now().strftime("%Y%m%d-%H%M") + ".json"), json.dumps(out, indent=1))
    jw(LATEST, out)
    q = hl.jload(REQ, {}) or {}; st = hl.jload(ST, {}) or {}
    for k in lk.get("todo", []):
        if k in q: q[k]["done"] = True
        if k == "summary-am": st["am"] = ph_day()
        if k == "summary-pm": st["pm"] = ph_day()
        if k == "topics": st["topics"] = ph_day()
    jw(REQ, q); jw(ST, st)
    try: os.remove(LOCK)
    except OSError: pass
    say("info", "AI doctor: " + out["summary"][:200] + (" | You: " + out["owner_action"][:150] if out["owner_action"] else "") + (" | %d fix(es) waiting for approval on the dashboard" % len(props) if props else ""))
    return "saved report %s (%d proposals)" % (ts, len(props))

def _run(cmd, t=600):
    try: r = subprocess.run(cmd, capture_output=True, text=True, timeout=t); return r.returncode == 0, (r.stdout + r.stderr).strip()[-200:]
    except Exception as e: return False, str(e)[:200]
def _do(a, args):
    uid = str(os.getuid())
    i = hl.info()
    if a in ("move-unsorted", "add-topic", "mark-nothing-new", "remount-nas") and i and not hl.expired(i, hl.role()):
        return False, "a download run is active on %s; try again after it ends" % i.get("host")
    if a == "remount-nas":
        sb = importlib.util.spec_from_file_location("hub_bot", os.path.join(H, "hub-bot.py")); hb = importlib.util.module_from_spec(sb); sb.loader.exec_module(hb)
        _run(["diskutil", "unmount", "force", os.path.dirname(os.path.dirname(hl.HUB))], 60); return hb.mount(), "remounted"
    if a == "restart-dashboard-server": return _run(["launchctl", "kickstart", "-k", "gui/%s/com.researchhub.server" % uid], 30)
    if a == "rebuild-dashboard": return _run([sys.executable, os.path.join(H, "build-dashboard.py")], 500)
    if a == "run-mirror": return _run(["launchctl", "kickstart", "gui/%s/com.researchhub.mirror" % uid], 30)
    if a == "move-unsorted":
        name, folder = args
        if "/" in name or "/" in folder or name.startswith(".") or folder in ("", ".", "..", "Unsorted"): return False, "bad name"
        src, dd = os.path.join(ARCH, "Unsorted", name), os.path.join(ARCH, folder)
        if not os.path.isfile(src): return False, "file not in Unsorted"
        if not os.path.isdir(dd): return False, "topic folder does not exist"
        if os.path.exists(os.path.join(dd, name)): return False, "a file with that name is already there (nothing moved)"
        shutil.move(src, os.path.join(dd, name)); return True, "moved"
    if a == "add-topic":
        name, folder = args; p = os.path.join(hl.HUB, "topic-queue.json"); tq = hl.jload(p)
        if not tq or not re.fullmatch(r"[A-Za-z0-9]{2,40}", folder): return False, "queue unreadable or bad folder name"
        if any(t.get("name", "").lower() == name.lower() or t.get("folder") == folder for t in tq["topics"]): return False, "already in the queue"
        full = sum(1 for t in tq["topics"] if t.get("status") == "active") >= 20   # full: it waits; queue-plan.py starts it when a topic finishes
        tq["topics"].append({"name": name[:80], "status": "waiting" if full else "active", "have": 0, "folder": folder, "added_by": "doctor (owner approved)"})
        return hl.put(p, json.dumps(tq, indent=2)), ("added, waiting for a free slot (20 active)" if full else "added")
    if a == "mark-nothing-new":
        p = os.path.join(hl.HUB, "runs.jsonl"); txt = hl.rtext(p)
        if txt is None: return False, "run log unreadable"
        lines, hit = txt.splitlines(), False
        for i, l in enumerate(lines):
            try: r = json.loads(l)
            except Exception: continue
            if str(r.get("started")) == args[0] and r.get("result") == "error":
                r["result"] = "success"; r["note"] = (r.get("note") or "") + " [doctor: nothing new, owner approved]"; lines[i] = json.dumps(r); hit = True
        if not hit: return False, "no error run with that start time"
        return hl.put(p, "\n".join(lines) + "\n"), "re-marked"
    return False, "unknown action"

def apply(pid):
    lt = hl.jload(LATEST) or {}
    p = next((x for x in lt.get("proposals", []) if x.get("id") == pid), None)
    if not p: return "no such proposal"
    if p.get("status") != "approved": return "not approved (status: %s)" % p.get("status")
    if p.get("host") and p["host"] != ME: return "for %s, not this Mac" % p["host"]
    p["status"] = "running on %s" % ME; jw(LATEST, lt)   # claim it first, so a second bot run never repeats it
    ok, info = _do(p["action"], p["args"])
    lt = hl.jload(LATEST) or lt   # re-read: another Mac may have changed it meanwhile
    for x in lt.get("proposals", []):
        if x.get("id") == pid: x["status"] = ("done" if ok else "failed") + " on %s: %s" % (ME, str(info)[:120]); x["done_ts"] = int(now())
    jw(LATEST, lt)
    say("action" if ok else "alert", "Approved fix %s %s: %s (%s)" % (p["action"], " ".join(p["args"]), "done" if ok else "FAILED", str(info)[:120]))
    return "done" if ok else "failed: %s" % info

def _one_at_a_time():
    """Only one bot process per Mac may apply fixes (the Approve button starts the bot while its 2-min run may be going)."""
    import fcntl
    f = open(os.path.join(D, "doctor-apply.lock"), "w")
    try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); return f
    except OSError: f.close(); return None
def approve_pending():
    """Called by hub-bot: approvals the owner pressed on THIS Mac's dashboard (data/doctor-approve.json, written by the server)."""
    lk = _one_at_a_time()
    if not lk: return []
    try: return _approve_pending()
    finally: lk.close()
def _approve_pending():
    p = os.path.join(D, "doctor-approve.json"); ids = hl.jload(p)
    if not ids or not os.path.isdir(hl.HUB): return []
    try: os.remove(p)
    except OSError: return []
    lt = hl.jload(LATEST) or {}; out = []
    for x in lt.get("proposals", []):
        if x.get("id") in ids and x.get("status") == "waiting for approval": x["status"] = "approved"; x["approved_on"] = ME
    jw(LATEST, lt)
    for x in lt.get("proposals", []):
        if x.get("id") in ids and x.get("status") == "approved" and (not x.get("host") or x["host"] == ME): out.append(apply(x["id"]))
    return out

def approve_topics():
    """Called by hub-bot: recommended topics the owner approved on THIS Mac's dashboard (data/topic-approve.json).
    Only names/folders from the build's own list (data/libmap.json) are ever added; results are shared on the NAS."""
    lk = _one_at_a_time()
    if not lk: return []
    try:
        p = os.path.join(D, "topic-approve.json"); ids = hl.jload(p)
        if not ids or not os.path.isdir(hl.HUB): return []
        ready = {r["id"]: r for r in ((hl.jload(os.path.join(D, "libmap.json"), {}) or {}).get("suggest") or {}).get("ready", [])}
        sp = os.path.join(hl.HUB, "topic-suggest.json"); st = hl.jload(sp, {}) or {}; out = []
        for tid in ids:
            r = ready.get(tid)
            if not r or (st.get(tid) or {}).get("ok"): continue   # unknown id, or already added once
            ok, info = _do("add-topic", [r["name"], r["folder"]])
            if not ok and "download run is active" in info: continue   # keep it for the next bot turn
            st[tid] = {"ok": ok, "info": info, "ts": int(now()), "by": ME, "name": r["name"]}
            say("action" if ok else "alert", "Recommended topic %s: %s (%s)" % (r["name"], "added to the download queue" if ok else "NOT added", info))
            out.append("%s: %s" % (r["name"], info))
        hl.put(sp, json.dumps(st, indent=1))
        left = [t for t in ids if t in ready and t not in st]
        if left: hl.put(p, json.dumps(left))
        else:
            try: os.remove(p)
            except OSError: pass
        return out
    finally: lk.close()

def apply_for_me():
    """Approved fixes meant for this Mac (approved on the other Mac's dashboard)."""
    lk = _one_at_a_time()
    if not lk: return []
    try: return _apply_for_me()
    finally: lk.close()
def _apply_for_me():
    lt = hl.jload(LATEST) or {}
    return [apply(x["id"]) for x in lt.get("proposals", []) if x.get("status") == "approved" and x.get("host") == ME]

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["request"] and len(a) >= 3: print(request(a[1], " ".join(a[2:])))
    elif a == ["gate"]: print(gate())
    elif a == ["context"]: print(context())
    elif a == ["report"]: print(report(sys.stdin.read()))
    elif a[:1] == ["apply"] and len(a) == 2: print(apply(a[1]))
    elif a == ["status"]:
        print(json.dumps({"state": hl.jload(ST), "lock": hl.jload(LOCK), "queue": hl.jload(REQ), "latest": {k: v for k, v in (hl.jload(LATEST) or {}).items() if k != "body"}}, indent=1, default=str))
    else: print(__doc__); sys.exit(2)
