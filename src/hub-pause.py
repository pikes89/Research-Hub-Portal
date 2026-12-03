#!/usr/bin/env python3
"""Pause / stop / resume downloads, per Mac. One entry per Mac; the newest change to an entry wins, so either dashboard can control both Macs.
  hub-pause.py status                              what is paused now
  hub-pause.py paused                              exit code 0 if THIS Mac is paused (for shell scripts)
  hub-pause.py check                               STOP if a 'Stop now' applies to this Mac, else CONTINUE (the download run asks between files)
  hub-pause.py pause|stop|resume [both|this|<host>] [1h|3h|tomorrow|manual]
Files: data/pause.local.json (what the dashboard server can touch) and _hub/pause.json on the NAS (shared); sync() merges them."""
import json, os, sys, time, datetime, importlib.util
H = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(H, "data")
sp = importlib.util.spec_from_file_location("hub_lock", os.path.join(H, "hub-lock.py")); hl = importlib.util.module_from_spec(sp); sp.loader.exec_module(hl)
LOCAL, NAS, MARK, ROLES = os.path.join(D, "pause.local.json"), os.path.join(hl.HUB, "pause.json"), os.path.join(D, "run-active.json"), os.path.join(D, "role.cache.json")
PH = datetime.timezone(datetime.timedelta(hours=8))
def rd(p):
    try: x = json.load(open(p)); return x if isinstance(x, dict) else {}
    except Exception: return {}
def wr(p, x):
    tmp = "%s.%d.tmp" % (p, os.getpid())
    with open(tmp, "w") as f: json.dump(x, f)
    os.replace(tmp, p)
def merge(a, b):
    out = dict(a)
    for h, e in b.items():
        if e.get("saved", 0) > out.get(h, {}).get("saved", 0): out[h] = e
    return out
def sync():
    """Merge the local and the shared copy (newest entry per Mac wins) and write back whichever is behind."""
    if not os.path.isdir(hl.HUB): return False
    n = rd(NAS); m = merge(rd(LOCAL), n)
    m = merge(m, rd(LOCAL))                    # a button pressed while the NAS was being read must not be lost
    if m != rd(LOCAL): wr(LOCAL, m)
    if m != n: wr(NAS, m)
    return True
def entry(host=None, data=None):
    """{'paused', 'until' (epoch s, 0 = until resumed), 'stop', 'saved'} with an expired pause already counted as resumed."""
    e = (rd(LOCAL) if data is None else data).get(host or hl.me(), {}); u = e.get("until", 0)
    on = bool(e.get("paused")) and (not u or time.time() < u)
    return {"paused": on, "until": u if on else 0, "stop": on and bool(e.get("stop")), "saved": e.get("saved", 0)}
def paused(host=None): return entry(host)["paused"]
def text(e):
    if not e["paused"]: return "not paused"
    return "paused until " + (datetime.datetime.fromtimestamp(e["until"], PH).strftime("%b %-d %-I:%M %p") + " Philippine time" if e["until"] else "someone presses Resume")
def until(dur):
    if dur in ("1h", "3h"): return int(time.time()) + int(dur[0]) * 3600
    if dur == "tomorrow":
        t = datetime.datetime.now(PH) + datetime.timedelta(days=1); return int(t.replace(hour=8, minute=0, second=0, microsecond=0).timestamp())
    if dur == "manual": return 0
    raise ValueError("duration must be 1h, 3h, tomorrow or manual")
def hosts():
    """Both Macs' names; cached because the dashboard server cannot read the NAS."""
    r = hl.role() if os.path.isdir(hl.HUB) else {}
    if r.get("primary") and r.get("alternate"):
        c = {"primary": r["primary"], "alternate": r["alternate"]}
        if rd(ROLES) != c: wr(ROLES, c)
    else: c = rd(ROLES)
    me = hl.me(); return [me] + [h for h in (c.get("primary"), c.get("alternate")) if h and h != me]
def apply(action, target="both", dur="manual", known=None):
    if action not in ("pause", "stop", "resume"): raise ValueError("action must be pause, stop or resume")
    known = known or hosts(); t = known if target == "both" else known[:1] if target == "this" else [target] if target in known else None
    if not t: raise ValueError("unknown Mac")
    u = until(dur) if action != "resume" else 0; d = rd(LOCAL)
    for h in t: d[h] = {"paused": action != "resume", "until": u, "stop": action == "stop", "saved": max(int(time.time() * 1000), d.get(h, {}).get("saved", 0) + 1), "by": hl.me()}
    wr(LOCAL, d); return t
# run marker: local proof that a download run is active on THIS Mac (readable without the NAS)
def mark(on):
    if on: wr(MARK, {"ts": time.time()})
    else:
        try: os.remove(MARK)
        except OSError: pass
def running(max_age=1500): return time.time() - rd(MARK).get("ts", 0) < max_age
if __name__ == "__main__":
    a = sys.argv[1:]; c = a[0] if a else "status"
    if c in ("pause", "stop", "resume"):
        sync()
        try: t = apply(c, *(a[1:3]))
        except (ValueError, TypeError) as e: sys.exit("error: %s" % e)
        print(c, ", ".join(t), "| shared" if sync() else "| NAS not reachable: the bot shares it later")
    elif c == "paused": sys.exit(0 if paused() else 1)
    elif c == "check": sync(); print("STOP" if entry()["stop"] else "CONTINUE")
    elif c == "status":
        sync()
        for h in hosts(): print(h, text(entry(h)), "(stop now)" if entry(h)["stop"] else "")
        print("download run active on this Mac:", running())
    else: print(__doc__)
