#!/usr/bin/env python3
"""Research Hub automation, called by hub-bot.py every run (no AI tokens). Keeps both Macs identical and self-testing:
1) login link: synced both ways through the NAS (_hub/secrets), so a Mac can log itself back in to Portal
2) code self-update from _hub/install/researchhub-code.tgz (skipped if data/no-autoupdate exists)
3) task text self-update from _hub/install/SKILL.md (only if data/auto-skill.flag exists)
4) sync check twice a day (morning before the first download, evening after the last) that repairs what it can, compares both Macs and reports to the shared channel."""
import os, sys, json, time, shutil, tarfile, tempfile, datetime, importlib.util, glob, re, subprocess
H = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(H, "data")
sp = importlib.util.spec_from_file_location("hub_lock", os.path.join(H, "hub-lock.py")); hl = importlib.util.module_from_spec(sp); sp.loader.exec_module(hl)
sq = importlib.util.spec_from_file_location("hub_pause", os.path.join(H, "hub-pause.py")); hp = importlib.util.module_from_spec(sq); sq.loader.exec_module(hp)
ME = hl.me(); T = os.path.expanduser("~/.claude/scheduled-tasks/portal-topic-downloads"); I = os.path.join(hl.HUB, "install")
STATE = os.path.join(D, "auto-state.json"); MSG = os.path.join(hl.HUB, "bots", "messages.jsonl")
def load(p, d):
    x = hl.jload(p); return d if x is None else x
def say(kind, text):
    hl.append(MSG, json.dumps({"ts": int(time.time()), "from": ME, "to": "all", "kind": kind, "text": text}))
def rd(p):
    try: return open(p).read()
    except Exception: return None
def sig(p):
    try: s = os.stat(p); return "%d:%d" % (s.st_mtime, s.st_size)
    except Exception: return ""
def login_link():
    loc = os.path.join(T, "login-link.txt"); nas = os.path.join(hl.HUB, "secrets", "login-link.txt"); a, b = rd(loc), rd(nas)
    if b and not a: os.makedirs(T, exist_ok=True); open(loc, "w").write(b); os.chmod(loc, 0o600); return "login link restored from the NAS"
    if a and not b: os.makedirs(os.path.dirname(nas), exist_ok=True); open(nas, "w").write(a); os.chmod(nas, 0o600); return "login link saved to the NAS"
    if a and b and a != b:
        if os.path.getmtime(loc) > os.path.getmtime(nas): open(nas, "w").write(a); return "newer login link pushed to the NAS"
        open(loc, "w").write(b); os.chmod(loc, 0o600); return "newer login link pulled from the NAS"
def bg_sync():
    """hub-sync.py in the background: its archive scan can take minutes over a slow link, so the bot never waits for it (hub-sync locks itself)."""
    subprocess.Popen([sys.executable, os.path.join(H, "hub-sync.py")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
def self_update(st):
    if os.path.exists(os.path.join(D, "no-autoupdate")): return
    tgz = os.path.join(I, "researchhub-code.tgz")
    # VERSION holds a hash written at each deploy: file CONTENT is read fresh over SMB, while mtime/size can be cached for a long time
    s = (rd(os.path.join(I, "VERSION")) or "").strip() or sig(tgz)
    if not s: return
    if st.get("code_sig") is None: st["code_sig"] = s; return
    if s == st["code_sig"]: return
    tmp = tempfile.mkdtemp(); n = 0
    with tarfile.open(tgz) as t: t.extractall(tmp)
    for f in glob.glob(os.path.join(tmp, "ResearchHub", "*")):
        if os.path.isfile(f) and f.endswith((".py", ".sh", ".html", ".js", ".css")) and os.path.basename(f) not in ("dashboard.html", "status.js"):  # generated per Mac
            shutil.copy2(f, os.path.join(H, os.path.basename(f))); n += 1
    shutil.rmtree(tmp, ignore_errors=True); st["code_sig"] = s
    # the dashboard server is long-running: restart it so new server code takes effect (launchd KeepAlive brings it back)
    subprocess.run(["launchctl", "kickstart", "-k", "gui/%d/com.researchhub.server" % os.getuid()], capture_output=True, timeout=20)
    return "updated %d code files from the NAS bundle (dashboard server restarted)" % n
def skill_update(st):
    if not os.path.exists(os.path.join(D, "auto-skill.flag")): return
    tpl = os.path.join(I, "SKILL.md"); s = sig(tpl)
    if not s or s == st.get("skill_sig"): return
    new = rd(tpl)
    if not new: return
    p = os.path.join(T, "SKILL.md"); shutil.copy2(p, p + ".bak-auto") if os.path.exists(p) else None
    open(p, "w").write(new.replace("/Users/YOURUSER", os.path.expanduser("~"))); st["skill_sig"] = s
    return "task text updated from the NAS template"
def snapshot():
    """Numbers that must be identical on both Macs (all read from the shared NAS state)."""
    n = lambda p: sum(1 for _ in open(p)) if os.path.exists(p) else -1
    sch = load(os.path.join(hl.HUB, "schedule.json"), {}) or {}
    sp3 = importlib.util.spec_from_file_location("ah", os.path.join(H, "already-have.py")); ah_ = importlib.util.module_from_spec(sp3)
    try: sp3.loader.exec_module(ah_)
    except Exception: pass
    errs = []   # os.walk hides listing errors: a hung NAS used to count as 0 files and trigger an empty dashboard (2026-12-31)
    try: arch = sum(len(f) for _, _, f in os.walk(ah_.ARCH, onerror=errs.append))
    except Exception: arch = -1
    if errs or arch == 0: arch = -1
    return {"runs": n(os.path.join(hl.HUB, "runs.jsonl")), "ledger": n(os.path.join(hl.HUB, "ledger.jsonl")), "schedule_saved": sch.get("saved", 0), "archive_files": arch}
def selftest(st):
    """Twice a day: SLOT am = first bot run after 07:00 (before the first download window at 07:40); SLOT pm = first run after 20:30
    (after the last download at 20:15). Each checks and repairs sync, then compares with the other Mac and reports to the shared channel."""
    now = hl.ph_now(); day = now.strftime("%Y%m%d"); hm = (now.hour, now.minute)
    slot = "pm" if hm >= (20, 30) else "am" if hm >= (7, 0) else None
    if not slot or st.get("check_" + slot) == day: return
    ok, fixed, bad = [], [], []
    # shared state files must be live links into the NAS
    for f in ("runs.jsonl", "schedule.json", "reminder.json", "ledger.jsonl"):
        p = os.path.join(D, f)
        if not os.path.exists(os.path.join(hl.HUB, f)): continue
        if os.path.realpath(p) != os.path.realpath(os.path.join(hl.HUB, f)) and not os.path.exists(p + ".keep"):
            try:
                if os.path.exists(p): os.rename(p, p + ".local-bak")
                os.symlink(os.path.join(hl.HUB, f), p); fixed.append("relinked " + f)
            except Exception as e: bad.append("cannot link %s: %s" % (f, e))
    q = os.path.join(T, "topic-queue.json")
    if os.path.exists(os.path.join(hl.HUB, "topic-queue.json")) and not os.path.exists(q): os.symlink(os.path.join(hl.HUB, "topic-queue.json"), q); fixed.append("relinked topic queue")
    # login link
    if not rd(os.path.join(T, "login-link.txt")): bad.append("no Portal login link on this Mac")
    peer = hl.role().get("alternate") if ME == hl.role().get("primary") else hl.role().get("primary")
    # both bots alive, last runs
    for h in (ME, peer):
        if hp.paused(h): ok.append("%s is %s" % (h, hp.text(hp.entry(h)))); continue   # paused on purpose
        b = load(os.path.join(hl.HUB, "bots", (h or "") + ".json"), None)
        if not b: bad.append("no heartbeat from %s" % h); continue
        if time.time() - b.get("ts", 0) > 1800 and not hl.ran_recently(h, 150): bad.append("%s silent for %d min" % (h, (time.time() - b["ts"]) // 60))
        for i in b.get("issues", []): bad.append("%s: %s" % (h, i[:100]))
    # recent runs: real failures only
    runs = hl.jlines(os.path.join(hl.HUB, "runs.jsonl"))[-6:]
    isreal = lambda r: r.get("result") == "error" and not re.search(r"already|nothing new", (r.get("note") or "").lower())
    real = [r for r in runs if isreal(r) and not any(x.get("host") == r.get("host") and x.get("started", 0) > r.get("started", 0) and not isreal(x) for x in runs)]  # already recovered
    if real and time.time() - real[-1].get("started", 0) / 1000 < 26 * 3600: bad.append("recent failed run on %s: %s" % (real[-1].get("host"), (real[-1].get("note") or "")[:90]))
    # sync local copies, then compare this Mac's view of the NAS with the other Mac's view
    try:
        bg_sync(); fixed.append("archive cache resync started")
    except Exception: pass
    snap = snapshot()
    if snap["archive_files"] < 0: bad.append("NAS archive not readable")
    try:
        cache = load(os.path.join(D, "archive.cache.json"), {}).get("files", []); cn = len(cache)
        if snap["archive_files"] > 0 and abs(cn - snap["archive_files"]) > max(5, snap["archive_files"] // 20): bad.append("dashboard archive list has %d entries but the NAS has %d files" % (cn, snap["archive_files"]))
    except Exception: pass
    if slot == "pm":
        today = [r for r in hl.jlines(os.path.join(hl.HUB, "runs.jsonl")) if hl.ph_date(r.get("started", 0) / 1000).strftime("%Y%m%d") == day] if snap["runs"] > 0 else []
        if not today and any(hp.entry(h)["paused"] or time.time() * 1000 - hp.entry(h)["saved"] < 86400000 for h in (ME, peer)): ok.append("no runs today (downloads were paused)")
        elif not today: bad.append("no download run was recorded today")
        elif any(isreal(r) for r in today[-3:]): bad.append("last runs today had a real error")
        ok.append("%d runs today" % len(today))
    sc = os.path.join(hl.HUB, "synccheck.json"); rep = load(sc, {}); pe = rep.get(peer) or {}
    ps = pe.get("snap") or {}
    # the other Mac's snapshot is only comparable if taken within 10 minutes of ours; small drift is normal while a run is writing
    if ps and pe.get("day") == day and abs(pe.get("ts", 0) - time.time()) < 600:
        tol = {"runs": 3, "ledger": 12, "schedule_saved": 0, "archive_files": 25}
        diff = [k for k in tol if abs(ps.get(k, 0) - snap.get(k, 0)) > tol[k]]
        if diff: bad.append("data differs from %s: %s" % (peer, ", ".join("%s %s vs %s" % (k, snap[k], ps.get(k)) for k in diff)))
        else: ok.append("matches " + str(peer))
    if not bad: ok.append("all checks passed")
    st["check_" + slot] = day; st["selftest_day"] = day
    entry = {"day": day, "slot": slot, "ts": int(time.time()), "ok": not bad, "problems": bad, "fixed": fixed, "snap": snap}
    rep[ME] = entry
    hl.put(sc, json.dumps(rep))
    old = load(os.path.join(hl.HUB, "selftest.json"), {}); old[ME] = {k: entry[k] for k in ("day", "ts", "ok", "problems", "fixed")}; old[ME]["slot"] = slot
    hl.put(os.path.join(hl.HUB, "selftest.json"), json.dumps(old))
    if bad:
        try:
            sd = importlib.util.spec_from_file_location("hub_doctor", os.path.join(H, "hub-doctor.py")); dr = importlib.util.module_from_spec(sd); sd.loader.exec_module(dr)
            dr.request("sync-check", "%s %s sync check: %s" % (ME, slot, "; ".join(bad)))
        except Exception: pass
    say("ok" if not bad else "alert", "%s sync check %s: %s%s" % ("Morning (before first download)" if slot == "am" else "Evening (after last download)", day, "OK" if not bad else "; ".join(bad), (" (fixed: " + ", ".join(fixed) + ")") if fixed else ""))
    return "%s sync check %s" % (slot, "ok" if not bad else "problems")
def merge_taxonomy(a, b):
    """Union of two taxonomy.json dicts (industry > topic > folders); nothing is ever dropped."""
    out = json.loads(json.dumps(a))
    for ind, tops in (b.get("industries") or {}).items():
        for top, fos in tops.items():
            L = out.setdefault("industries", {}).setdefault(ind, {}).setdefault(top, [])
            for f in fos:
                if f not in L: L.append(f)
    return out
def taxonomy_link():
    """taxonomy.json (archive folder -> Industry > Topic) is shared on the NAS like duplicates.json, so both dashboards file topics
    the same way; the first time, each Mac merges its own copy into the shared one, then links to it."""
    lt, nt = os.path.join(H, "taxonomy.json"), os.path.join(hl.HUB, "taxonomy.json")
    if os.path.islink(lt) and os.path.realpath(lt) == os.path.realpath(nt): return
    mine = load(lt, None); shared = load(nt, None)
    if mine is None and shared is None: return
    merged = merge_taxonomy(shared, mine) if shared and mine else (shared or mine)
    if not hl.put(nt, json.dumps(merged, indent=2)): return
    if os.path.exists(lt) or os.path.islink(lt): os.replace(lt, lt + ".local-bak")
    os.symlink(nt, lt); say("action", "taxonomy.json now shared on the NAS (merged this Mac's copy)")
def sync_views(st):
    """Every run: make this Mac's dashboard inputs equal to the shared NAS state, so both Macs show the same page.
    - status.js (last run / running now): the NAS copy is written by whichever Mac ran last; take it if newer.
    - runs cache + schedule: hub-sync.py.  - duplicates.json: shared list on the NAS, linked here."""
    acts = []
    dj, nj = os.path.join(H, "duplicates.json"), os.path.join(hl.HUB, "duplicates.json")
    if os.path.exists(nj) and os.path.realpath(dj) != os.path.realpath(nj):
        if os.path.exists(dj): os.rename(dj, dj + ".local-bak")
        os.symlink(nj, dj); acts.append("linked shared duplicates list")
    taxonomy_link()
    ns, ls = os.path.join(os.path.dirname(hl.HUB), "status.js"), os.path.join(H, "status.js")
    upd = lambda p: int((re.search(r'"updated": *(\d+)', rd(p) or "") or [0, 0])[1] or 0)
    if upd(ns) > upd(ls): shutil.copyfile(ns, ls)
    if time.time() - st.get("sync_ts", 0) > 300:
        st["sync_ts"] = time.time()
        bg_sync()
    # AI doctor's latest report -> local cache for the dashboard server (which cannot read the NAS)
    dl = hl.rtext(os.path.join(hl.HUB, "doctor", "latest.json"))
    if dl is not None and dl != rd(os.path.join(D, "doctor.cache.json")): hl.put(os.path.join(D, "doctor.cache.json"), dl)
    # recommended-topic results + queue names, so this Mac's dashboard shows 'added' / 'in queue' without reading the NAS itself
    tq = hl.jload(os.path.join(hl.HUB, "topic-queue.json"), None)
    if tq is not None:
        tc = json.dumps({"done": hl.jload(os.path.join(hl.HUB, "topic-suggest.json"), {}) or {},
                         "queue_names": [t.get("name", "") for t in tq.get("topics", [])], "queue_folders": [t.get("folder", "") for t in tq.get("topics", [])],
                         "active": sum(1 for t in tq.get("topics", []) if t.get("status") == "active")})
        if tc != rd(os.path.join(D, "topics.cache.json")): hl.put(os.path.join(D, "topics.cache.json"), tc)
    # AI handoff files (rules + running log) mirrored to the NAS so every computer can read them; only the Mac that has them writes
    for nm in ("AGENTS.md", "MEMORY.md"):
        src, dst = os.path.join(H, nm), os.path.join(hl.HUB, "ai", nm)
        a = rd(src)
        if a and a != rd(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True); open(dst + ".tmp", "w").write(a); os.replace(dst + ".tmp", dst)
    return "; ".join(acts) or None
def refresh_dashboard(st):
    """Dashboards were static files rebuilt only at the end of a run on that one Mac, so the two Macs showed different numbers.
    Now every bot rebuilds its dashboard from the NAS whenever the archive size changed (at most every 10 min, never during a run)."""
    if time.time() - st.get("dash_ts", 0) < 600: return
    try:
        if hl.info(): return
    except Exception: pass
    n = snapshot()["archive_files"]
    if n < 0: return
    key = "%d|%s" % (n, "|".join(sig(p) for p in [os.path.join(H, f) for f in ("build-dashboard.py", "libmap.py", "taxonomy.json")] + sorted(glob.glob(os.path.join(H, "*-view.*")) + glob.glob(os.path.join(H, "theme-src.css")))
                                         + [os.path.join(hl.HUB, "duplicates.json")]))   # a change to any page part rebuilds it
    if key == st.get("dash_files") and time.time() - st.get("dash_ts", 0) < 6 * 3600: return
    st["dash_ts"] = time.time()
    r = subprocess.run([sys.executable, os.path.join(H, "build-dashboard.py")], capture_output=True, text=True, timeout=400, cwd=H)
    if r.returncode == 0: st["dash_files"] = key; return "dashboard rebuilt from the NAS (%s)" % (r.stdout.strip().splitlines() or [""])[-1][:120]
    return "dashboard rebuild failed: " + (r.stderr.strip().splitlines() or ["?"])[-1][:120]
def publish_view(st):
    """What this Mac's dashboard actually serves (fetched from its own local server), published to _hub/views/<host>.json plus a copy of the page,
    so the other Mac (and Claude) can verify it without seeing the screen."""
    import urllib.request
    v = {"ts": int(time.time()), "host": ME, "server_up": False}
    try:
        h = urllib.request.urlopen("http://127.0.0.1:8787/", timeout=5).read().decode("utf-8", "replace"); v["server_up"] = True
        for k, lab in (("downloaded", "Downloaded"), ("on_nas", "On NAS")):
            m = re.search(r"<b>([\d/]+)</b><span>" + lab, h); v[k] = m.group(1) if m else None
        v["page_bytes"] = len(h); vd = os.path.join(hl.HUB, "views"); os.makedirs(vd, exist_ok=True)
        if not hl.put(os.path.join(vd, ME + ".html"), h): v["error"] = "page copy to the NAS failed (SMB)"
    except Exception as e: v["error"] = str(e)[:100]
    try: v["built"] = int(os.path.getmtime(os.path.join(H, "dashboard.html")))
    except Exception: pass
    hl.put(os.path.join(hl.HUB, "views", ME + ".json"), json.dumps(v))
    peer = hl.role().get("alternate") if ME == hl.role().get("primary") else hl.role().get("primary")
    pv = load(os.path.join(hl.HUB, "views", (peer or "") + ".json"), None)
    if v.get("on_nas") and pv and pv.get("on_nas") and abs(int(v["on_nas"]) - int(pv["on_nas"])) > 3 and abs(v["ts"] - pv.get("ts", 0)) < 900 and pv.get("built", 0) - v.get("built", 0) > 900:  # only the OLDER page rebuilds (abs() made the newer one rebuild every run)
        st["dash_files"] = None; st["dash_ts"] = 0   # my page is older than theirs and differs: rebuild next step
        return "dashboard differs from %s (%s vs %s on NAS): forcing a rebuild" % (peer, v["on_nas"], pv["on_nas"])
def clean_downloads(st):
    """Hourly: move portal files that landed in ~/Downloads (or Chrome's download folder) onto the NAS archive, verify, then to the Trash.
    Skips files younger than 20 min and anything while a run holds the lock. Never touches other files."""
    if time.time() - st.get("dl_clean_ts", 0) < 3600 or hp.paused(): return   # paused: move no files, so the Mac can be restarted any time
    st["dl_clean_ts"] = time.time()
    try:
        if hl.info(): return          # a run is in progress
    except Exception: pass
    import hashlib
    sp2 = importlib.util.spec_from_file_location("ah", os.path.join(H, "already-have.py")); ah = importlib.util.module_from_spec(sp2); sp2.loader.exec_module(ah)
    arch = ah.ARCH
    if not os.path.isdir(arch): return
    md = lambda p: hashlib.md5(open(p, "rb").read()).hexdigest()
    inbox = os.path.realpath(os.path.join(H, "inbox"))
    dirs = {os.path.realpath(os.path.expanduser("~/Downloads"))}
    try: dirs.add(os.path.realpath(json.load(open(os.path.expanduser("~/Library/Application Support/Google/Chrome/Default/Preferences")))["download"]["default_directory"]))
    except Exception: pass
    dirs.discard(inbox)
    idx = {}
    for d in os.listdir(arch):
        p = os.path.join(arch, d)
        if os.path.isdir(p):
            for f in os.listdir(p): idx.setdefault(f, []).append(os.path.join(p, f))
    moved = copied = 0; trash = os.path.expanduser("~/.Trash")
    for D in dirs:
        try: names = sorted(os.listdir(D))
        except Exception: continue
        for f in names:
            src = os.path.join(D, f)
            if f.startswith(".") or not os.path.isfile(src) or not f.lower().endswith((".pdf", ".xlsx")) or time.time() - os.path.getmtime(src) < 1200: continue
            r = ah.check(f)
            # ONLY files named the way Portal names its exports may be touched: a title-word match alone once moved personal files (e.g. MATH.pdf) to the Trash
            isportal = bool(re.search(r"-20\d\d-portal( \(\d+\))?\.pdf$", f, re.I) or re.match(r"statistic_id\d+_.+\.(pdf|xlsx)$", f)
                            or (re.match(r"[a-z0-9.\-]+(_[a-z0-9.\-]+){3,}( \(\d+\))?\.xlsx$", f) and r.startswith("HAVE")))
            if not isportal: continue
            h = md(src); exact = [p for p in idx.get(f, []) if md(p) == h]
            if exact: dst = exact[0]
            elif re.search(r" \(\d+\)\.[a-z]+$", f):
                dd = os.path.join(os.path.dirname(arch), "_duplicates-from-downloads"); os.makedirs(dd, exist_ok=True); dst = os.path.join(dd, f)
                if not os.path.exists(dst): shutil.copy2(src, dst); copied += 1
            else:
                m = re.match(r"HAVE (\w[\w-]*)/", r); tgt = os.path.join(arch, m.group(1)) if m and os.path.isdir(os.path.join(arch, m.group(1))) else os.path.join(arch, "Unsorted")
                os.makedirs(tgt, exist_ok=True); dst = os.path.join(tgt, f)
                if os.path.exists(dst) and md(dst) != h: dst = os.path.join(tgt, "dl-" + f)
                if not os.path.exists(dst): shutil.copy2(src, dst); copied += 1
            if os.path.exists(dst) and md(dst) == h:
                t = os.path.join(trash, f)
                if os.path.exists(t): t = os.path.join(trash, "%d-%s" % (time.time(), f))
                shutil.move(src, t); moved += 1
    if moved: return "cleaned %d portal files from Downloads (%d copied to the NAS archive, rest already there)" % (moved, copied)

def main():
    if not os.path.isdir(hl.HUB): return []
    st = load(STATE, {}); acts = []
    for fn in (login_link, lambda: self_update(st), lambda: skill_update(st), lambda: selftest(st), lambda: clean_downloads(st), lambda: sync_views(st), lambda: publish_view(st), lambda: refresh_dashboard(st), lambda: publish_view(st)):
        try:
            r = fn()
            if r: acts.append(r)
        except Exception as e: acts.append("auto error: %s" % e)
    hl.put(STATE, json.dumps(st))
    if acts: say("action", "; ".join(acts))
    return acts
if __name__ == "__main__": print(main())
