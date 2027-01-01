#!/usr/bin/env python3
"""Build dashboard.html from the real archive (no credentials used).

Reads : external drive archive, NAS share (if mounted), Google Drive via rclone, Paperless storage on the NAS share.
Writes: dashboard.html next to this script (and a copy on the NAS share if mounted).
Run   : python3 build-dashboard.py
"""
import json, os, re, shutil, subprocess, sys, time, urllib.request
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "dashboard-mock.html")
OUT = os.path.join(HERE, "dashboard.html")
SRC = "/Volumes/YOUR_NAS_SHARE/research-archive/Portal"
NAS_SHARE = "/Volumes/YOUR_NAS_SHARE"

def walk_all(top):
    """os.walk that notices folders the NAS failed to list (os.walk skips them silently, which once gave a dashboard with 0 or 994 of 4206 files).
    Tries twice; if a folder still fails, stop: the previous dashboard stays in place."""
    for attempt in range(2):
        errs = []; out = list(os.walk(top, onerror=errs.append))
        if not errs: return out
        time.sleep(3)
    sys.exit("NAS listing incomplete (%d folder errors, e.g. %s): dashboard not rebuilt" % (len(errs), str(errs[0])[:80]))
NAS_ARCHIVE = NAS_SHARE + "/research-archive/Portal"
NAS_LAN = "192.168.1.50"   # home address since 2027-01-01 (was .104, now another device)
PAPERLESS = "http://%s:8010" % NAS_LAN
SMB_BASE = "smb://%s/docker%%20and%%20research-archive/research-archive/Portal/" % NAS_LAN
try:  # away from the home network, use the NAS's Tailscale address (your-nas)
    import socket
    socket.create_connection((NAS_LAN, 8010), timeout=2).close()
except Exception:
    PAPERLESS = "http://100.64.0.10:8010"
    SMB_BASE = "smb://100.64.0.10/YOUR_NAS_SHARE/research-archive/Portal/"
STOP = set("the of in and by from to for worldwide with a an as on until share total".split())


def words(s):
    s = re.sub(r"\.(pdf|xlsx)$", "", s.lower())
    s = s.replace("2026-portal", "").replace("artificial-intelligence", "ai").replace("artificial_intelligence", "ai")
    s = s.replace("artificial intelligence", "ai").replace("'", "")
    return {w for w in re.findall(r"[a-z0-9]+", s) if w not in STOP and len(w) > 1}


tpl = open(TEMPLATE, encoding="utf-8").read()
m = re.search(r"const D=\[(.*?)\];\nconst TAGS", tpl, re.S)
rows = json.loads("[" + m.group(1) + "]")  # [title, tags, year, urlid]
TITLE_FIX = {"941137": "AI venture capital investment by region", "1659739": "Faculty viewing AI's impact on education"}  # real title of the downloaded statistic
for r in rows:
    r[0] = TITLE_FIX.get(r[3].split("/")[0], r[0])

if not os.path.isdir(SRC) or not os.path.isdir(NAS_ARCHIVE):
    # 2026-12-31: a hung NAS made isdir() false and the bot built a dashboard with 0 files: never build without the archive
    sys.exit("NAS archive not reachable: dashboard not rebuilt (the previous one stays)")
files = []  # relative path under Portal
mtimes = {}
if os.path.isdir(SRC):
    for root, _, fs in walk_all(SRC):
        for f in fs:
            if f.lower().endswith((".pdf", ".xlsx")) and not f.startswith("."):
                rel = os.path.relpath(os.path.join(root, f), SRC)
                files.append(rel)
                try: mtimes[rel] = int(os.path.getmtime(os.path.join(root, f)))
                except OSError: mtimes[rel] = 0
try:
    CAP = int(json.load(open(os.path.expanduser("~/.claude/scheduled-tasks/portal-topic-downloads/topic-queue.json"))).get("cap_per_topic", 100))
except Exception:
    CAP = 100


def topic_of(item):
    for x in (item["pdf"], item["xlsx"]):
        if x and os.sep in x:
            return x.split(os.sep)[0]
    return "Other"


def added_of(item):
    return max([mtimes.get(x, 0) for x in (item["pdf"], item["xlsx"]) if x] or [0])

cand = []
for ri, r in enumerate(rows):
    rw = words(r[0])
    for f in files:
        fw = words(os.path.basename(f))
        ext = f.lower().rsplit(".", 1)[-1]
        score = len(rw & fw) / max(1, len(rw)) - 0.01 * len(fw - rw) / max(1, len(fw))
        cand.append((score, ri, ext, f))
cand.sort(reverse=True)
best, used_files, taken = {}, set(), set()
for score, ri, ext, f in cand:
    if score < 0.6 or (ri, ext) in taken or f in used_files:
        continue
    best[(ri, ext)] = (score, f)
    taken.add((ri, ext))
    used_files.add(f)

nas_files = set()
if os.path.isdir(NAS_ARCHIVE):
    for root, _, fs in walk_all(NAS_ARCHIVE):
        nas_files |= {os.path.relpath(os.path.join(root, f), NAS_ARCHIVE) for f in fs}

cloud = set()
# Only the Mac with rclone + Google Drive access can list the cloud copy; it shares the list on the NAS so the other Mac shows the same status.
CLOUD_LIST = NAS_SHARE + "/research-archive/_hub/cloud-list.txt"
try:
    out = subprocess.run(["rclone", "lsf", "-R", "--files-only", "gdrive-own:research-hub-archive/Portal"],
                         capture_output=True, text=True, timeout=60).stdout
    cloud = {l.strip() for l in out.splitlines() if l.strip()}
    if cloud and os.path.isdir(os.path.dirname(CLOUD_LIST)):
        open(CLOUD_LIST + ".tmp", "w").write("\n".join(sorted(cloud))); os.replace(CLOUD_LIST + ".tmp", CLOUD_LIST)
except Exception:
    pass
if not cloud:
    try:
        if time.time() - os.path.getmtime(CLOUD_LIST) < 2 * 86400:
            cloud = {l.strip() for l in open(CLOUD_LIST) if l.strip()}
    except Exception:
        pass

data = []
for ri, r in enumerate(rows):
    item = {"t": r[0], "tags": r[1], "y": r[2], "u": r[3], "pdf": "", "xlsx": "", "nas": False, "cloud": False}
    for ext in ("pdf", "xlsx"):
        item[ext] = best.get((ri, ext), (0, ""))[1]
    got = [x for x in (item["pdf"], item["xlsx"]) if x]
    item["nas"] = bool(got) and all(x in nas_files for x in got)
    item["cloud"] = bool(got) and all(x in cloud for x in got)
    item["got"] = len(got)
    item["topic"], item["added"] = topic_of(item), added_of(item)
    data.append(item)

# New downloads that match none of the original rows -> add them as their own rows
extra = {}
for f in files:
    if f in used_files:
        continue
    stem = re.sub(r"\.(pdf|xlsx)$", "", f, flags=re.I)
    extra.setdefault(stem, {})[f.lower().rsplit(".", 1)[-1]] = f
# Portal names the PDF "Full-title-2026-Portal.pdf" but the XLSX "snake_case_title.xlsx" (no id): pair them per folder by title words
pairs = []
for fo in {os.path.dirname(s) for s in extra}:
    pdfs = [s for s, fm in extra.items() if os.path.dirname(s) == fo and "pdf" in fm and "xlsx" not in fm]
    xls = [s for s, fm in extra.items() if os.path.dirname(s) == fo and "xlsx" in fm and "pdf" not in fm]
    for sc, ps, xs in sorted(((len(words(os.path.basename(p)) & words(os.path.basename(x))) / max(1, len(words(os.path.basename(x)))), p, x)
                              for p in pdfs for x in xls), reverse=True):
        if sc < 0.7 or ps not in pdfs or xs not in xls:
            continue
        pdfs.remove(ps); xls.remove(xs); pairs.append((ps, xs))
# second pass across folders (a PDF and its XLSX are sometimes filed under neighbouring topics): stricter threshold
_pd = [s for s, fm in extra.items() if "pdf" in fm and "xlsx" not in fm and not any(s == q[0] for q in pairs)]
_xl = [s for s, fm in extra.items() if "xlsx" in fm and "pdf" not in fm and not any(s == q[1] for q in pairs)]
for sc, ps, xs in sorted(((len(words(os.path.basename(p)) & words(os.path.basename(x))) / max(1, len(words(os.path.basename(x)) | words(os.path.basename(p)))), p, x)
                          for p in _pd for x in _xl), reverse=True):
    if sc < 0.9 or ps not in _pd or xs not in _xl:
        continue
    _pd.remove(ps); _xl.remove(xs); pairs.append((ps, xs))
for ps, xs in pairs:
    extra[ps]["xlsx"] = extra[xs]["xlsx"]; del extra[xs]
for stem, fm in sorted(extra.items()):
    base = os.path.basename(stem)
    title = re.sub(r"\s+", " ", re.sub(r"[-_]+", " ", re.sub(r"(?i)\b2026[- ]portal\b", "", base))).strip()
    title = title[:1].upper() + title[1:]
    folder = os.path.dirname(stem).split(os.sep)[0] if os.path.dirname(stem) else "new"
    tag = re.sub(r"[^a-z0-9]+", "-", folder.lower()).strip("-") or "new"
    ym = re.search(r"(20\d\d)", base)
    item = {"t": title, "tags": tag, "y": ym.group(1) if ym else datetime.now().strftime("%Y"), "u": "",
            "pdf": fm.get("pdf", ""), "xlsx": fm.get("xlsx", ""), "nas": False, "cloud": False}
    got = [x for x in (item["pdf"], item["xlsx"]) if x]
    item["nas"] = all(x in nas_files for x in got)
    item["cloud"] = all(x in cloud for x in got)
    item["got"] = len(got)
    # Portal offers no PDF for table-type statistics (Download menu = CSV/Excel only): an XLSX on its own is complete
    if item["xlsx"] and not item["pdf"]:
        item["tableonly"] = True; item["got"] = 2
    item["topic"], item["added"] = topic_of(item), added_of(item)
    data.append(item)
    used_files |= set(got)

# a PDF-only row that duplicates an already complete statistic (same PDF saved twice, or filed under a neighbouring topic) is hidden; files stay on disk
try:
    _MANUAL_DUPES = set(json.load(open(os.path.join(HERE, "duplicates.json"))).get("hide_pdf", []))
except Exception:
    _MANUAL_DUPES = set()
_full = [d for d in data if d["got"] == 2]
_hidden = []
def _dupe(d):
    w = words(d["t"])
    return any(len(w & words(c["t"])) / max(1, len(w | words(c["t"]))) >= 0.9 for c in _full if c is not d)
_keep = []
for d in data:
    if d["got"] != 2 and d.get("pdf") and not d.get("xlsx") and (_dupe(d) or d["pdf"] in _MANUAL_DUPES):
        _hidden.append(d); continue
    _keep.append(d)
data[:] = _keep
n_have = sum(1 for d in data if d["got"] == 2)
n_nas = sum(1 for d in data if d["nas"])
n_cloud = sum(1 for d in data if d["cloud"])
unmatched = [f for f in files if f not in used_files]

# Paperless
paperless_up, paperless_docs = False, 0
try:
    code = urllib.request.urlopen(PAPERLESS + "/accounts/login/", timeout=6).getcode()
    paperless_up = code == 200
except Exception:
    pass
orig = NAS_SHARE + "/docker/research-hub/paperless/media/documents/originals"
if os.path.isdir(orig):
    paperless_docs = sum(len(fs) for _, _, fs in os.walk(orig))

# NAS usage
nas_pct, nas_txt = 0, "NAS not mounted"
if os.path.isdir(NAS_SHARE):
    u = shutil.disk_usage(NAS_SHARE)
    nas_pct = max(1, round(u.used / u.total * 100))
    nas_txt = "%.1f of %.1f TB used" % (u.used / 1e12, u.total / 1e12)

now = datetime.now().strftime("%d %b %H:%M")
cloud_label = "ONLINE" if n_cloud == len(data) else ("PARTIAL" if n_cloud else "OFFLINE")
circ = 2 * 3.14159 * 34
dash = "%.1f %.1f" % (circ * nas_pct / 100, circ - circ * nas_pct / 100)

h = tpl
h = h.replace("Research Hub – sci-fi mock (soft)", "Research Hub")
h = h.replace("<b>12</b><span>Queued</span>", "<b>%d/%d</b><span>Downloaded</span>" % (n_have, len(data)))
h = h.replace("<b>0</b><span>On NAS</span>", "<b>%d</b><span>On NAS</span>" % n_nas)
h = h.replace("<b>OFFLINE</b><span>Cloud mirror</span>", "<b>%s</b><span>Cloud mirror</span>" % cloud_label)
h = h.replace("<b>MOCK</b><span>Sample data</span>", "<b>%s</b><span>Snapshot %s</span>" % ("LIVE" if paperless_up else "FILES", now))
h = h.replace('aria-label="NAS usage 3 percent"', 'aria-label="NAS usage %d percent"' % nas_pct)
h = h.replace('stroke-dasharray="6.4 213.6"', 'stroke-dasharray="%s"' % dash)
h = h.replace('font-size="14">3%</text>', 'font-size="14">%d%%</text>' % nas_pct)
h = h.replace("NAS volume<br>Cloud: not connected",
              "NAS volume<br>%s<br>Cloud: Google Drive %d/%d" % (nas_txt, n_cloud, len(data)))
h = h.replace("Zotero → WebDAV on NAS<br>Paperless-ngx → NAS + nightly export<br>rclone / Hyper Backup → cloud",
              "Paperless-ngx: %s · %d documents<br>Search: DSM Universal Search<br>rclone + Hyper Backup → Google Drive" %
              ("online" if paperless_up else "offline", paperless_docs))
h = h.replace("<h2>// Library &amp; download queue</h2>", "<h2>// Library</h2>")
h = h.replace("<th>Status</th>", "<th>Status</th><th>Open</th>")
h = h.replace("Zotero · papers", "Zotero (later)")
h = h.replace('<a href="#">Paperless-ngx · reports</a>', '<a href="%s" target="_blank">Paperless-ngx · reports</a>' % PAPERLESS)
h = h.replace('<a href="#">Portal</a>', '<a href="https://www.portal.com/" target="_blank">Portal</a>')
h = h.replace("&gt; Download queue", "&gt; Requests")


# Portal hierarchy: Region > Industry > Topic (taxonomy.json + portal-sitemap.json) and a searchable catalogue file
TAXO = json.load(open(os.path.join(HERE, "taxonomy.json")))["industries"]
SITE = json.load(open(os.path.join(HERE, "portal-sitemap.json")))
INDUSTRIES = SITE["industries"]
_f2ind = {fo: (ind, top) for ind, tops in TAXO.items() for top, fos in tops.items() for fo in fos}
def _fkey(fo):   # 'CybercrimeAndFraud' ~ 'CybercrimeFraud', 'HealthInsuranceInThePhilippines' ~ 'HealthInsurancePH'
    k = re.sub(r"(And|In|The|Of|For)(?=[A-Z]|$)", "", fo).lower().replace("philippines", "ph")
    return k
_fuzzy = {re.sub(r"[^a-z]", "", re.sub(r"\b(and|in|the|of|for)\b", "", top.lower())): (ind, top) for ind, tops in TAXO.items() for top in tops}
_fuzzy.update({_fkey(fo): v for fo, v in _f2ind.items()})   # folder names win over topic names
def ind_of(fo):
    """Industry and topic of an archive folder: exact taxonomy entry, else a spelling variant, else a folder whose name starts the same."""
    if fo in _f2ind: return _f2ind[fo]
    k = _fkey(fo)
    if k in _fuzzy: return _fuzzy[k]
    # new folders made by add-topic ('AIInThePhilippines') inherit from the longest known folder their name starts with ('AI')
    best = max((kk for kk in _fuzzy if (k.startswith(kk) and len(kk) >= 2) or (len(k) >= 6 and kk.startswith(k))), key=len, default=None)
    return _fuzzy[best] if best else ("Other", fo)
_PREF = ["Asia", "Europe", "North America", "Africa", "Australia and Oceania", "Central and South America"]
_c2r = {}
for _r in _PREF:
    for _c in SITE["regions"][_r]["countries"]:
        _c2r.setdefault(_c, _r)
_ALIAS = {"U.S.": "United States", "US": "United States", "USA": "United States", "UK": "United Kingdom", "U.K.": "United Kingdom",
          "UAE": "United Arab Emirates", "South Korea": "South Korea", "Burma": "Myanmar [Burma]"}
_DEMONYM = [("philippine", "Philippines"), ("philhealth", "Philippines"), ("americans", "United States"), ("european union", ""), ("eu 27", ""), ("eu-27", "")]
_REGKW = [("asia-pacific", "APAC"), ("asia pacific", "APAC"), ("apac", "APAC"), ("european union", "Europe"), ("eu 27", "Europe"), ("eu-27", "Europe"), ("middle east", "MENA"), ("mena", "MENA"), ("latin america", "Latin America and the Caribbean"),
          ("north america", "North America"), ("europe", "Europe"), ("african", "Africa"), ("africa", "Africa"), ("oecd", "OECD"), ("worldwide", "Worldwide"), ("global", "Worldwide"),
          ("by continent", "Worldwide"), ("by country", "Worldwide"), ("selected countries", "Worldwide"), ("countries with", "Worldwide")]  # generic last
def region_of(title):
    low = " " + title.lower() + " "
    best = None
    for c, r in list(_c2r.items()) + [(a, _c2r.get(v, "")) for a, v in _ALIAS.items()]:
        m = re.search(r"(?<![A-Za-z])" + re.escape(c.lower() if len(c) > 3 else c) + r"(?![A-Za-z])", low if len(c) > 3 else " " + title + " ")
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), _ALIAS.get(c, c), r or _c2r.get(_ALIAS.get(c, c), ""))
    if best:
        return best[2], best[1]
    for kw, c in _DEMONYM:   # 'Philippine pesos', 'PhilHealth', 'Americans' name a country without its plain name
        if c and kw in low: return _c2r.get(c, ""), c
    for kw, r in _REGKW:
        if re.search(r"(?<![a-z])" + re.escape(kw) + r"(?![a-z])", low):
            return r, ""
    return "Unspecified", ""
import csv as _csv
def series_key(t):
    """Same statistic in another edition: title without its years ('... from 2016 to 2025' and '... in 2024' match)."""
    k = re.sub(r"\b(fy\s?)?(19|20)\d\d(/\d\d)?\b", "Y", t.lower())
    k = re.sub(r"\b(from|between)\s+Y\s+(to|and|-)\s+Y\b|\bY\s*(-|–|to)\s*Y\b", "Y", k)
    return re.sub(r"[^a-z]+", " ", k.replace("Y", " ")).strip()[:160]
def span_of(t):
    ys = [int(y) for y in re.findall(r"\b((?:19|20)\d\d)\b", t)]
    return [min(ys), max(ys)] if ys else None
# Portal IDs: the ledger (already-have.py add) keeps them; fill in rows the sitemap catalogue had no ID for
_ids = {}
try:
    with open(os.path.join(HERE, "data", "ledger.jsonl"), errors="replace") as _lf:
        for _l in _lf:
            try: _x = json.loads(_l)
            except Exception: continue
            if _x.get("id") and _x.get("title"): _ids[re.sub(r"[^a-z0-9]+", " ", _x["title"].lower()).strip()] = str(_x["id"])
except OSError: pass
for r in data:
    r["ind"], r["topicname"] = ind_of(r["topic"])
    r["reg"], r["ctry"] = region_of(r["t"])
    r["sk"], r["sp"] = series_key(r["t"]), span_of(r["t"])
    if not r.get("u"):
        _i = _ids.get(re.sub(r"[^a-z0-9]+", " ", r["t"].lower()).strip())
        if _i: r["u"] = _i
_rows = [["region", "country", "industry", "topic", "folder", "year", "title", "pdf", "xlsx", "statistic_id", "added"]]
for r in data:
    _rows.append([r["reg"], r["ctry"], r["ind"], r["topicname"], r["topic"], r["y"], r["t"], r["pdf"], r["xlsx"], (r["u"] or "").split("/")[0], datetime.fromtimestamp(r["added"]).strftime("%Y-%m-%d") if r.get("added") else ""])
_rows[1:] = sorted(_rows[1:], key=lambda x: (x[0], x[2], x[3], x[5], x[6]))
with open(os.path.join(HERE, "data", "portal-catalog.csv"), "w", newline="", encoding="utf-8") as _fh:
    _csv.writer(_fh).writerows(_rows)
if os.path.isdir(NAS_SHARE + "/research-archive/Portal"):
    shutil.copy(os.path.join(HERE, "data", "portal-catalog.csv"), NAS_SHARE + "/research-archive/Portal/_catalog.csv")

# Library map (libmap.py): coverage, gaps, related topics, series; also saved for the AI doctor's daily topic check
import importlib.util as _ilu
_sp = _ilu.spec_from_file_location("libmap", os.path.join(HERE, "libmap.py")); _lm = _ilu.module_from_spec(_sp); _sp.loader.exec_module(_lm)
LMAP = _lm.build(data)
_lmj = json.dumps(LMAP, ensure_ascii=False)
with open(os.path.join(HERE, "data", "libmap.json"), "w", encoding="utf-8") as _fh: _fh.write(_lmj)
try:
    if os.path.isdir(NAS_SHARE + "/research-archive/_hub"):
        with open(NAS_SHARE + "/research-archive/_hub/libmap.json", "w", encoding="utf-8") as _fh: _fh.write(_lmj)
except OSError: pass

# data block
new_d = "const D=" + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + ";\n"
_regc = {k: list(v["countries"]) for k, v in SITE["regions"].items()}
_regc["APAC"] = SITE["regions"]["Asia"]["countries"] + SITE["regions"]["Australia and Oceania"]["countries"]
new_d += "const REGC=" + json.dumps(_regc, ensure_ascii=False) + ";\n"
new_d += "const IND=" + json.dumps(INDUSTRIES) + ",REGS=" + json.dumps(list(SITE["regions"].keys())) + ";\n"
new_d += ("const PL=%s,SMB=%s;\n" % (json.dumps(PAPERLESS), json.dumps(SMB_BASE)))
new_d += "const LM=" + _lmj.replace("</", "<\\/") + ";\n"
h = re.sub(r"const D=\[.*?\];\n(?=const TAGS)", lambda _: new_d, h, flags=re.S)
# adapt code that read D as arrays
h = h.replace("D.forEach(r=>{const k=r[1].split(' ')[0]", "D.forEach(r=>{const k=r.tags.split(' ')[0]")
h = h.replace("D.forEach(r=>y[r[2]]=(y[r[2]]||0)+1)", "D.forEach(r=>y[r.y]=(y[r.y]||0)+1)")
# Library map: the template's fixed sample drawing is replaced by a full-width, data-driven card (libmap-view.js)
h = re.sub(r'<div class="card"><h2>// Library map</h2><svg id="net".*?</svg></div>\s*</div>', '</div>\n<div class="card lm" id="lm"></div>', h, count=1, flags=re.S)
h = h.replace('<div class="row">\n<div class="card"><h2>// Topics</h2>', '<div class="row r2">\n<div class="card"><h2>// Topics</h2>', 1)
h = re.sub(r"// network\n\(function\(\)\{.*?\}\)\(\);\n", "", h, count=1, flags=re.S)
h = h.replace("</style>", ".row.r2{grid-template-columns:1fr 1fr}@media(max-width:760px){.row.r2{grid-template-columns:1fr}}" + open(os.path.join(HERE, "libmap-view.css"), encoding="utf-8").read() + "</style>", 1)
LIB_JS = open(os.path.join(HERE, "library-view.js"), encoding="utf-8").read().replace("__CAP__", str(CAP))
h = re.sub(r"function f\(\)\{.*?(?=\nf\(\);)", lambda _: LIB_JS, h, flags=re.S)
h = re.sub(r'<div class="chips" id="chips"></div>\s*<table>.*?</table>', '<div id="lib"></div>', h, flags=re.S)
h = h.replace("</style>", open(os.path.join(HERE, "library-view.css"), encoding="utf-8").read() + "</style>", 1)
h = h.replace(".note{color:var(--mut)", ".st.ok{color:var(--sage)}.st.ok:before{background:var(--sage)}.note a{color:var(--teal);margin-right:6px}.note{color:var(--mut)", 1)


# open-data panel (second layer: replicable public data), built by opendata/ingest.py
OD_JS = ""
try:
    OD_JS = open(os.path.join(HERE, "data", "opendata.js"), encoding="utf-8").read()
except Exception:
    pass
if OD_JS:
    panel = ('<div class="card" style="margin-bottom:14px"><h2>// Open data (reusable, with attribution)</h2>'
             '<div class="prov"><div><b>Portal library</b><br><span class="note">Licensed reading copy. Keep for reference; do not redistribute or build a derived database from it. Use it to find the original publisher.</span></div>'
             '<div><b>Open data layer</b><br><span class="note">Fetched straight from the original publishers (World Bank, OWID, Eurostat, PSA). Free to reuse with attribution; licence shown on each card.</span></div></div>'
             '<div id="od"></div></div>')
    h = h.replace('<div class="row2"><div class="card">\n<h2>// Library</h2>', panel + '\n<div class="row2"><div class="card">\n<h2>// Library</h2>', 1)
    h = h.replace("</style>", open(os.path.join(HERE, "opendata-view.css"), encoding="utf-8").read() + "</style>", 1)
    h = h.replace("</body>", '<a href="/bots" style="position:fixed;right:14px;bottom:14px;background:#1a212b;border:1px solid #2b3542;border-radius:20px;padding:7px 14px;color:#5fd1c1;text-decoration:none;font:13px system-ui;z-index:50">Hub bots</a></body>', 1)
    h = h.replace("</body>", "<script>" + OD_JS.replace("</", "<\\/") + "\n" + open(os.path.join(HERE, "opendata-view.js"), encoding="utf-8").read() + "</script></body>", 1)

h = h.replace("</style>", open(os.path.join(HERE, "pause-view.css"), encoding="utf-8").read() + "</style>", 1)
h = h.replace("</body>", "<script>" + open(os.path.join(HERE, "pause-view.js"), encoding="utf-8").read().replace("</", "<\\/") + "</script></body>", 1)
h = h.replace("</body>", "<script>" + open(os.path.join(HERE, "libmap-view.js"), encoding="utf-8").read().replace("</", "<\\/") + "</script></body>", 1)
h = h.replace("</style>", open(os.path.join(HERE, "doctor-view.css"), encoding="utf-8").read() + "</style>", 1)
h = h.replace("</body>", "<script>" + open(os.path.join(HERE, "doctor-view.js"), encoding="utf-8").read().replace("</", "<\\/") + "</script></body>", 1)
h = h.replace("</style>", open(os.path.join(HERE, "host-view.css"), encoding="utf-8").read() + "</style>", 1)
h = h.replace("</head>", "<script>try{var _h=localStorage.getItem('rh_host');if(_h)document.documentElement.dataset.host=_h}catch(e){}</script></head>", 1)
h = h.replace("</body>", "<script>" + open(os.path.join(HERE, "host-view.js"), encoding="utf-8").read().replace("</", "<\\/") + "</script></body>", 1)
# recommended topics card (suggest-view.js): ready-made topics from the Library map, one Approve click each
h = h.replace("</style>", open(os.path.join(HERE, "suggest-view.css"), encoding="utf-8").read() + "</style>", 1)
h = h.replace("</body>", "<script>" + open(os.path.join(HERE, "suggest-view.js"), encoding="utf-8").read().replace("</", "<\\/") + "</script></body>", 1)
# palettes (theme-view.js + theme-src.css): Original / Apex Cobalt / Apex Cobalt Night, chosen per device; injected after the shell so it wins
_th = open(os.path.join(HERE, "theme-src.css"), encoding="utf-8").read()
_th = re.sub(r"(?m)(^|[\s,{}])A(?=[\s{])", lambda m: m.group(1) + ':root[data-theme="apex"]', _th)
_th = re.sub(r"(?m)(^|[\s,{}])N(?=[\s{])", lambda m: m.group(1) + ':root[data-theme="apex-night"]', _th)
_th = re.sub(r"(?m)(^|[\s,{}])X(?=[\s{])", lambda m: m.group(1) + ':root[data-theme^="apex"]', _th)
h = h.replace("</head>", "<script>try{var _t=localStorage.getItem('rh_theme');if(_t)document.documentElement.dataset.theme=_t}catch(e){}</script></head>", 1)
# layout shell (shell-view.js): four sections + working sidebar menu; moves the cards built above, removes nothing. Keep it last.
h = h.replace("</style>", open(os.path.join(HERE, "shell-view.css"), encoding="utf-8").read() + "</style>", 1)
h = h.replace("</body>", "<script>" + open(os.path.join(HERE, "shell-view.js"), encoding="utf-8").read().replace("</", "<\\/") + "</script></body>", 1)
h = h.replace("</body>", "<style>" + _th + "</style></body>", 1)   # a late <style> so palette rules follow every other style
h = h.replace("</body>", "<script>" + open(os.path.join(HERE, "theme-view.js"), encoding="utf-8").read().replace("</", "<\\/") + "</script></body>", 1)
open(OUT, "w", encoding="utf-8").write(h)
if os.path.isdir(NAS_SHARE + "/research-archive"):
    shutil.copy(OUT, NAS_SHARE + "/research-archive/dashboard.html")

print("rows=%d complete=%d on_nas=%d on_cloud=%d paperless=%s docs=%d nas=%s%%" %
      (len(data), n_have, n_nas, n_cloud, paperless_up, paperless_docs, nas_pct))
for d in data:
    if d["got"] != 2:
        print("INCOMPLETE:", d["t"], d["pdf"] or "-", d["xlsx"] or "-")
for d in _hidden:
    print("DUPLICATE (hidden, file kept):", d["t"], d["pdf"])
if unmatched:
    print("UNMATCHED FILES:", unmatched)
