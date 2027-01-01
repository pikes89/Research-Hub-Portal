"""Library map data (build-dashboard.py): what the archive covers, where it is thin and how topics relate.
Industry > Topic sizes with freshness, a Topic x Region coverage grid, 'related' links between topics (SKOS-style),
series (same statistic, other editions) and gap/refresh suggestions the AI doctor can turn into add-topic proposals."""
import collections, itertools, json, re
from datetime import datetime

COLS = ["Worldwide", "North America", "Europe", "Asia", "Philippines", "Central and South America", "Africa", "Australia and Oceania"]
STOP = set("""the of in and by to from as share number united states global percentage leading companies largest per annual
total worldwide selected type types most use used using value forecast billion million dollars euros u s level level among which
based between with without other others including year years country countries region regions market size main top
that this have will more than were what into over under about their they your most common respondents survey distribution industry
industries business adults people january february march april june july august september october november december""".split())

def _cols(r):
    out = {r["reg"]} if r["reg"] in COLS else set()
    if r["ctry"] == "Philippines": out.add("Philippines")
    if r["reg"] == "APAC": out.add("Asia")
    return out

def build(data, now=None):
    now = now or datetime.now(); cy = now.year
    rows = [r for r in data if r.get("topicname")]
    by_t = collections.defaultdict(list)
    for r in rows: by_t[r["topicname"]].append(r)
    yr = lambda r: int(r["y"]) if str(r.get("y", "")).isdigit() else 0
    topics = []
    for t, a in by_t.items():
        fresh = sum(1 for r in a if cy - 2 <= yr(r))   # last 3 years; forecast titles count as recent
        topics.append({"t": t, "ind": a[0]["ind"], "n": len(a), "fresh": round(fresh / len(a), 2),
                       "newest": max([yr(r) for r in a if 0 < yr(r) <= cy] or [0]) or None,  # forecast years are not the newest data
                       "folders": sorted({r["topic"] for r in a})})
    topics.sort(key=lambda x: (-x["n"], x["t"]))
    grid = {x["t"]: {c: 0 for c in COLS} for x in topics}
    for r in rows:
        for c in _cols(r): grid[r["topicname"]][c] += 1
    # related topics: shared title words and shared countries (Jaccard), each topic keeps its 2 strongest links
    words, ctry = {}, {}
    for t, a in by_t.items():
        wc = collections.Counter(w for r in a for w in set(re.findall(r"[a-z]{4,}", r["t"].lower())) if w not in STOP)
        words[t] = wc
        ctry[t] = {r["ctry"] for r in a if r["ctry"]}
    # words used by many topics ('revenue', 'quarter') say nothing about relatedness: weight by rarity across topics (TF-IDF)
    import math
    df = collections.Counter(w for wc in words.values() for w in wc if wc[w] >= 2); T = max(len(words), 1)
    for t, wc in words.items():
        sc = {w: c * math.log(T / df[w]) for w, c in wc.items() if c >= 2 and df[w] <= max(2, T // 3)}
        words[t] = {w for w, _ in sorted(sc.items(), key=lambda x: -x[1])[:40]}
    J = lambda x, y: len(x & y) / len(x | y) if x | y else 0
    pairs = []
    for a, b in itertools.combinations(sorted(by_t), 2):
        if "Unsorted" in (a, b): continue
        s = 0.7 * J(words[a], words[b]) + 0.3 * J(ctry[a], ctry[b])
        if s >= 0.05 and len(words[a] & words[b]) >= 2: pairs.append((round(s, 2), a, b, sorted(words[a] & words[b])[:4]))
    pairs.sort(reverse=True); deg = collections.Counter(); links = []
    for s, a, b, w in pairs:
        if deg[a] < 2 or deg[b] < 2:
            links.append({"a": a, "b": b, "s": s, "w": w}); deg[a] += 1; deg[b] += 1
    # series: same statistic in several editions
    ser = collections.defaultdict(list)
    for r in rows:
        if r.get("sk"): ser[r["sk"]].append(r)
    series = {k: len({r["t"] for r in v}) for k, v in ser.items() if len({r["t"] for r in v}) > 1}  # editions = distinct titles
    # suggestions: big topics with no data for a region; topics whose data is getting old
    gaps = []
    for x in topics:
        if x["n"] < 25 or x["t"] == "Unsorted": continue
        for c in COLS[1:]:
            if grid[x["t"]][c] == 0: gaps.append({"topic": x["t"], "region": c, "size": x["n"]})
    gaps.sort(key=lambda g: (-(g["region"] == "Philippines"), -g["size"]))
    stale = [{"topic": x["t"], "fresh": x["fresh"], "newest": x["newest"]} for x in topics if x["n"] >= 15 and x["fresh"] < 0.35 and x["t"] != "Unsorted"]
    # ready-to-approve topics (dashboard 'Recommended topics' card): fixed names + folders, so the Approve button needs no typing
    SHORT = {"North America": "NorthAmerica", "Europe": "Europe", "Asia": "Asia", "Philippines": "Philippines",
             "Central and South America": "LatinAmerica", "Africa": "Africa", "Australia and Oceania": "Oceania"}
    camel = lambda t: "".join(w[:1].upper() + w[1:] for w in re.findall(r"[A-Za-z0-9]+", t) if w.lower() not in ("and", "the", "in", "of"))
    ready = []
    for g in gaps[:8]:
        where = "the Philippines" if g["region"] == "Philippines" else g["region"]
        f = (camel(g["topic"]) + SHORT.get(g["region"], camel(g["region"])))[:40]
        ready.append({"id": f, "name": "%s in %s" % (g["topic"], where), "folder": f, "kind": "gap",
                      "why": "%d %s statistics, none for %s yet" % (g["size"], g["topic"], g["region"])})
    for x in stale[:4]:
        f = (camel(x["topic"]) + str(cy - 1))[:40]   # last full year: on 1 January the new year has almost no data
        ready.append({"id": f, "name": "%s statistics %d" % (x["topic"], cy - 1), "folder": f, "kind": "refresh",
                      "why": "only %d%% of %s is from the last 3 years" % (round(x["fresh"] * 100), x["topic"])})
    cells = len(topics) * len(COLS); empty = sum(1 for t in grid for c in COLS if grid[t][c] == 0)
    return {"built": int(now.timestamp()), "cols": COLS, "topics": topics, "grid": grid, "links": links, "series": series,
            "suggest": {"gaps": gaps[:12], "stale": stale, "ready": ready}, "stats": {"rows": len(rows), "cells": cells, "empty": empty,
            "series": len(series), "in_series": sum(series.values()), "unspecified": sum(1 for r in rows if r["reg"] == "Unspecified"),
            "other": sum(1 for r in rows if r["ind"] == "Other")}}
