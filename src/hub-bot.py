#!/usr/bin/env python3
"""Research Hub bot: one runs on each Mac (launchd, every 5 minutes). No AI tokens used.
Each bot: (1) keeps its Mac healthy (remounts the NAS, reopens Chrome and Claude in working hours),
(2) writes a heartbeat to the NAS (_hub/bots/<host>.json), (3) reads the other Mac's heartbeat and runs,
(4) posts messages to the shared channel (_hub/bots/messages.jsonl) when something changes,
(5) feeds the dashboard (/bots) through the local cache data/bots.cache.json,
(6) obeys Pause / Stop / Resume (hub-pause.py): while its Mac is paused it only keeps the NAS link, the heartbeat and the sync alive; it opens and restarts no apps and reports no faults.
The alternate Mac's gate (hub-lock.py) takes over when this bot reports the primary down or unhealthy.
CLI: hub-bot.py [run] | status | say "text" """
import json, os, subprocess, sys, time, threading, datetime, importlib.util
H = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(H, "data")
sp = importlib.util.spec_from_file_location("hub_lock", os.path.join(H, "hub-lock.py")); hl = importlib.util.module_from_spec(sp); sp.loader.exec_module(hl)
sq = importlib.util.spec_from_file_location("hub_pause", os.path.join(H, "hub-pause.py")); hp = importlib.util.module_from_spec(sq); sq.loader.exec_module(hp)
BOTS = os.path.join(hl.HUB, "bots"); MSG = os.path.join(BOTS, "messages.jsonl")
STATE = os.path.join(D, "bot-state.json"); CACHE = os.path.join(D, "bots.cache.json")
ME = hl.me(); NAS_VOL = "YOUR_NAS_SHARE"
import re as _re
def _doctor():
    """hub-doctor.py (AI doctor queue + owner-approved fixes); None if missing, so the bot never depends on it."""
    try:
        s = importlib.util.spec_from_file_location("hub_doctor", os.path.join(H, "hub-doctor.py")); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
    except Exception as e: sys.stderr.write("doctor: %s\n" % e); return None
def battery():
    """{'pct': 0-100, 'ac': True if on the charger}, or None on a Mac without a battery."""
    t = sh(["pmset", "-g", "batt"]); m = _re.search(r"(\d+)%", t)
    return {"pct": int(m.group(1)), "ac": "AC Power" in t} if m else None
def nothing_new(x):
    n = (x.get("note") or "").lower()
    if x.get("files", 0): return False
    bad = ("no file appeared", "no browser", "not connected", "unreadable", "login", "permission")
    return bool(_re.search(r"already (archived|held|have|in archive)|nothing new", n)) and not any(b in n for b in bad)

def sh(cmd, t=15):
    try: return subprocess.run(cmd, capture_output=True, text=True, timeout=t).stdout
    except Exception: return ""
def dl_dir():
    try: return json.load(open(os.path.expanduser("~/Library/Application Support/Google/Chrome/Default/Preferences")))["download"]["default_directory"]
    except Exception: return os.path.expanduser("~/Downloads")
def running(name):
    exe = {"Claude": "/Claude.app/Contents/MacOS/Claude", "Google Chrome": "/Google Chrome.app/Contents/MacOS/Google Chrome"}[name]
    return any(l.strip().endswith(exe) for l in sh(["ps", "-axo", "comm="]).splitlines())
def readable(path, t=8):
    ok = []
    th = threading.Thread(target=lambda: (os.listdir(path), ok.append(1))); th.daemon = True; th.start(); th.join(t)
    return bool(ok)
def in_window():
    n = hl.ph_now(); m = n.hour * 60 + n.minute
    return 7 * 60 + 40 <= m <= 20 * 60 + 15
def load(p, d):
    x = hl.jload(p); return d if x is None else x
def say(to, kind, text):
    rec = {"ts": int(time.time()), "from": ME, "to": to, "kind": kind, "text": text}
    try: os.makedirs(BOTS, exist_ok=True)
    except Exception: pass
    hl.append(MSG, json.dumps(rec))
    return rec
def my_runs(n=40):
    return hl.jlines(os.path.join(hl.HUB, "runs.jsonl"))
def mount():
    # NAS at home (LAN address since 2027-01-01; .104 now belongs to another device) or over Tailscale. Test the SMB port,
    # not ping: a ping from another device at an old address would send our sign-in to it.
    for host in ("192.168.1.50", "100.64.0.10"):
        if subprocess.run(["nc", "-z", "-G", "3", host, "445"], capture_output=True).returncode: continue
        # only addresses with a saved sign-in: otherwise macOS shows a password box nobody answers
        if subprocess.run(["security", "find-internet-password", "-s", host], capture_output=True).returncode: continue
        sh(["osascript", "-e", 'mount volume "smb://YOURUSER@%s/%s"' % (host, NAS_VOL)], 40)
        for _ in range(6):
            if os.path.isdir(hl.HUB): return True
            time.sleep(4)
    return False
def issues(hb):
    out = []
    if not hb.get("nas"): out.append("NAS not reachable")
    if (hb.get("pause") or {}).get("paused"): return out   # paused on purpose: closed apps and old failures are not faults
    if not hb.get("claude"): out.append("Claude app not running")
    if not hb.get("chrome"): out.append("Chrome not running")
    if not hb.get("downloads"): out.append("download folder unreadable (macOS permission?)")
    b = hb.get("battery") or {}
    if hb.get("window") and b and not b.get("ac") and b.get("pct", 100) < 40: out.append("on battery at %d%%: plug in the charger (it sleeps on battery and misses runs)" % b["pct"])
    if hb.get("errors_in_row", 0) >= 2: out.append("last %d runs failed: %s" % (hb["errors_in_row"], hb.get("last_note", "")[:90]))
    return out
BROWSER_ERR = ("not connected", "probe file did not arrive", "not verifiable", "no browser")
def idle_secs():
    """Seconds since anyone touched this Mac's keyboard or mouse."""
    m = _re.search(r'"HIDIdleTime" = (\d+)', sh(["ioreg", "-c", "IOHIDSystem"]))
    return int(m.group(1)) // 1000000000 if m else 0
def fix_browser(st, hb):
    """A run failed because the Claude in Chrome extension was not connected although Chrome was running.
    Restart Chrome (normal quit, tabs restored) so the extension reconnects. Never during a run, only if nobody used
    this Mac for 10 min, once per failed run, at most 2 times per failure streak; after that, alert a person once."""
    note = (hb.get("last_note") or "").lower(); key = (hb.get("last_run") or {}).get("started")
    if not hb.get("errors_in_row") or not any(k in note for k in BROWSER_ERR):
        st.pop("chrome_fix_n", None); st.pop("chrome_fix_run", None); st.pop("chrome_alerted", None); return None
    if st.get("chrome_fix_run") == key: return None            # already restarted after this run; wait for the next run's result
    try:
        if hl.info(): return None                              # a download run holds the lock
    except Exception: return None
    if st.get("chrome_fix_n", 0) >= 2:
        st["chrome_fix_run"] = key
        if st.get("chrome_alerted"): return None                # alert a person once per failure streak, not every hour
        st["chrome_alerted"] = True
        return "ALERT the Claude in Chrome extension is still not connected after 2 Chrome restarts: someone must open Chrome on %s, click the Claude extension and sign in" % ME
    if idle_secs() < 600: return None                          # someone is using this Mac: don't close their browser
    st["chrome_fix_run"] = key; st["chrome_fix_n"] = st.get("chrome_fix_n", 0) + 1
    sh(["pkill", "-TERM", "-x", "Google Chrome"])             # SIGTERM = normal Chrome shutdown (session saved), no permission prompt
    for _ in range(20):
        if not running("Google Chrome"): break
        time.sleep(2)
    if running("Google Chrome"): return "tried to restart Chrome for the extension, but Chrome did not quit (left it running)"
    sh(["open", "-a", "Google Chrome", "--args", "--restore-last-session"]); time.sleep(20)
    if not running("Claude"): sh(["open", "-g", "-a", "Claude"])
    return "restarted Chrome so the Claude extension reconnects (attempt %d of 2; last run: %s)" % (st["chrome_fix_n"], note[:60])
def fix_nas_hang(st):
    """The NAS share is mounted but its folders don't answer (stale SMB mount, common over the Tailscale relay).
    After 2 checks in a row (about 10 min): force-unmount that share and mount it again."""
    if readable(hl.HUB, 12): st["nas_hang"] = 0; return None
    st["nas_hang"] = st.get("nas_hang", 0) + 1
    if st["nas_hang"] < 2: return None
    st["nas_hang"] = 0
    sh(["diskutil", "unmount", "force", "/Volumes/" + NAS_VOL], 40)
    return "force-unmounted the hung NAS share and %s" % ("remounted it" if mount() else "could NOT remount it")
def run():
    st = load(STATE, {}); acts = []
    r = hl.role(); peer = r.get("alternate") if ME == r.get("primary") else r.get("primary")
    win = in_window()
    # 1. self-heal
    if not os.path.isdir(hl.HUB):
        if mount(): acts.append("remounted the NAS")
    else:
        x = fix_nas_hang(st)
        if x: acts.append(x)
    try: hp.sync(); hp.hosts()
    except Exception as e: sys.stderr.write("pause sync: %s\n" % e)
    pz = hp.entry()
    if win and not pz["paused"]:
        if not running("Claude"): sh(["open", "-g", "-a", "Claude"]); acts.append("reopened Claude")
        if not running("Google Chrome"): sh(["open", "-a", "Google Chrome"]); acts.append("reopened Chrome")
    nas = os.path.isdir(hl.HUB)
    # 2. heartbeat
    runs = my_runs() if nas else []
    try: cut = float(open(os.path.join(H, "data", "bot-resolved.txt")).read().strip())  # failures before this (ms) were fixed; ignore them
    except Exception: cut = 0
    mine = [x for x in runs if x.get("host") == ME and x.get("started", 0) >= cut]
    eir = 0
    for x in reversed(mine):
        if x.get("result") == "error" and not nothing_new(x): eir += 1
        elif x.get("result") == "error": continue   # "nothing new to download" is not a failure
        else: break
    hb = {"host": ME, "ts": int(time.time()), "nas": nas, "claude": running("Claude"), "chrome": running("Google Chrome"),
          "downloads": readable(dl_dir()), "errors_in_row": eir,
          "last_run": mine[-1] if mine else None, "last_note": (mine[-1].get("note") if mine else "") or "",
          "mode": r.get("mode"), "role": "primary" if ME == r.get("primary") else "alternate", "window": win, "pause": pz, "battery": battery()}
    lk = hl.info() if nas else None
    hb["running"] = hp.running() or bool(lk and lk.get("host") == ME and not hl.expired(lk, r))
    if win and nas and not pz["paused"]:
        x = fix_browser(st, hb)
        if x and x.startswith("ALERT "): say(peer, "alert", x[6:])
        elif x: acts.append(x)
    hb["issues"] = issues(hb)
    if nas:
        try: os.makedirs(BOTS, exist_ok=True)
        except Exception: pass
        if not hl.put(os.path.join(BOTS, ME + ".json"), json.dumps(hb)): hb["issues"].append("cannot write to the NAS (SMB error, or %s lacks Full Disk Access)" % sys.executable); hb["nas_write"] = False
    # 3. messages about myself
    if acts and nas: say(peer, "action", "I " + " and ".join(acts) + ".")
    ptxt = ("I'm %s%s. No runs, and I leave Chrome and Claude alone." % (hp.text(pz), " (stop now)" if pz["stop"] else "")) if pz["paused"] else ""
    if nas and ptxt != st.get("my_pause", ""):
        say(peer, "info", ptxt or "I'm resumed. Downloads follow the schedule again."); st["my_pause"] = ptxt
    key = _re.sub(r"\d+", "#", "; ".join(hb["issues"]))   # same problem with a higher run count is not news: announce changes only
    if win and nas and key != st.get("my_issues", ""):  # only announce/record when the NAS is writable, so a blocked background run cannot flip the state silently
        if key:
            say(peer, "alert", "My problems: " + "; ".join(hb["issues"]))
            dr = _doctor()
            if dr: dr.request("issue", "%s: %s" % (ME, "; ".join(hb["issues"])))
        elif st.get("my_issues"): say(peer, "ok", "I'm healthy again.")
        st["my_issues"] = key
    # 4. watch the peer
    p = load(os.path.join(BOTS, (peer or "") + ".json"), None) if nas else None
    pstat = "unknown"
    if p:
        age = time.time() - p.get("ts", 0)
        if hp.paused(peer): pstat = "paused"   # on purpose, also when that Mac is asleep or restarting
        elif age > 1200 and hl.ran_recently(peer): pstat = "healthy"  # bot silent but its runs are landing
        elif age > 1200: pstat = "offline"
        elif p.get("issues"): pstat = "unhealthy"
        else: pstat = "healthy"
        if win and pstat != st.get("peer_stat") and st.get("peer_stat") is not None:
            txt = {"offline": "I can't hear you (no heartbeat for %d min). Taking over if a slot comes up." % (age // 60),
                   "unhealthy": "I see problems on your side: " + "; ".join(p.get("issues", [])),
                   "paused": "Understood, you're %s. %s" % (hp.text(hp.entry(peer)), "I'm paused too." if pz["paused"] else "I cover the schedule if I can."),
                   "healthy": "You're back and healthy. I'll step back."}[pstat]
            say(peer, {"healthy": "ok", "paused": "info"}.get(pstat, "alert"), txt)
            if pstat == "offline":
                dr = _doctor()
                if dr: dr.request("peer-offline", "%s silent during working hours (last heartbeat %d min ago)" % (peer, age // 60))
        st["peer_stat"] = pstat
        lr = p.get("last_run")
        if lr and lr.get("started") != st.get("peer_last_run"):
            if st.get("peer_last_run") is not None:
                say(peer, "info", "Saw your run: %s, %s files%s" % (lr.get("result"), lr.get("files"), (" (" + lr["note"][:80] + ")") if lr.get("note") else ""))
            st["peer_last_run"] = lr.get("started")
    hl.put(STATE, json.dumps(st))
    # owner-approved doctor fixes (Approve button on either dashboard)
    if nas:
        dr = _doctor()
        try:
            if dr: dr.approve_pending(); dr.apply_for_me(); dr.approve_topics()
        except Exception as e: sys.stderr.write("doctor fixes: %s\n" % e)
    # 5. dashboard cache
    msgs = []
    msgs = hl.jlines(MSG)[-60:]
    hl.put(CACHE, json.dumps({"me": ME, "peer": peer, "updated": int(time.time()), "lock": (hl.info() if nas else None), "mine": hb, "theirs": p, "peer_status": pstat, "messages": msgs}))
    try:  # automation: login link sync, self-update, daily self-test
        spa = importlib.util.spec_from_file_location("hub_auto", os.path.join(H, "hub-auto.py")); A = importlib.util.module_from_spec(spa); spa.loader.exec_module(A); A.main()
    except Exception as e: sys.stderr.write("auto: %s\n" % e)
    return hb, pstat
if __name__ == "__main__":
    a = sys.argv[1:2]
    if a == ["say"]: say("all", "chat", sys.argv[2]); print("sent")
    elif a == ["inbox"]:  # recent messages from the other Mac's bot (last 12 h), for the task to read
        L = hl.jlines(MSG)
        for m in [m for m in L if m.get("from") != ME and m.get("to") in (ME, "all", "", None) and time.time() - m.get("ts", 0) < 43200][-8:]:
            print("[%s] %s (%s): %s" % (datetime.datetime.fromtimestamp(m["ts"]).strftime("%H:%M"), m["from"], m.get("kind"), m.get("text", "")[:240]))
    elif a == ["status"]: print(json.dumps(load(CACHE, {}), indent=1)[:3000])
    else:
        hb, ps = run(); print("me:", "OK" if not hb["issues"] else hb["issues"], "| peer:", ps)
