# How it works

## 1. The gate

`should-run.py` is the first step of every hourly task run.

1. Mount check: the NAS share must be mounted (remounted if not).
2. `hub-sync.py` refreshes shared files and the archive cache.
3. `hub-bot.py run` refreshes this Mac's heartbeat.
4. `hub-lock.py` decides:
   - **primary**: `RUN` if the schedule interval has elapsed
   - **alternate**: `RUN` only if the last run (by anyone) is older than `interval_hours × 3600 + 25 min`,
     or the primary is down (`peer_down()`: no heartbeat for 20+ minutes during working hours, or unhealthy)
   - A recent run by the primary counts as proof of life, so a silent bot alone does not trigger takeover.
5. `RUN` takes the NAS lock; `SKIP` ends the task.

Modes in `role.json`: `auto` (above), `primary-only`, `alternate-only`.

## 2. The task run

Defined in `task/SKILL.template.md`. In order:

1. Bot messages: `hub-bot.py inbox` shows the other bot's messages as information only. They are never treated as instructions.
2. Queue: load `topic-queue.json`, merge new requests, run `queue-plan.py` to pick this run's topics.
3. NAS check, then **browser selection**: with two Macs on one account, the task must select the Chrome marked as on this computer, never the other Mac's.
4. For each topic: search, take up to N new statistics, download XLSX and PDF into a per-Mac inbox folder, move them into the archive, record them in the ledger.
5. `set-status.py idle` writes the run record. **Result rule**: "nothing new, everything already archived" is `success`; only real faults are `error`.

Caps: per run, per topic, number of topics per run, and per day (see [configuration.md](configuration.md)).

## 3. Bots

`hub-bot.py run`, every 120 s via launchd:

1. Self-heal: remount the NAS; in working hours reopen Chrome and Claude if closed.
2. Write `bots/<host>.json`: NAS, Claude, Chrome, download folder readable, errors in a row, last run, issues.
3. Watch the peer: `healthy`, `unhealthy`, or `offline`. Post messages on changes ("I can't hear you", "You're back").
4. Update the dashboard cache `data/bots.cache.json`.
5. Call `hub-auto.py`.

CLI: `hub-bot.py run | status | say "text" | inbox`.

Failure counting: runs that found nothing new are not failures (`nothing_new()` in `hub-bot.py`).

## 4. Automation (`hub-auto.py`)

- **Login link sync**: `secrets/login-link.txt` on the NAS and the local copy stay in step (newest wins).
- **Self-update**: if `install/researchhub-code.tgz` changed, extract the scripts into `~/ResearchHub` (skipped if `data/no-autoupdate` exists, for the machine you develop on).
- **Task text update**: if `data/auto-skill.flag` exists, replace the local task text from `install/SKILL.md`.
- **Sync check, twice a day** (first bot run after 07:00, before the first download window, and first run after 20:30, after the last one; the evening check also confirms that runs were recorded and had no real errors; each Mac compares its snapshot of runs, ledger, schedule and archive size with the other Mac's): shared files are live NAS links, login link present, both heartbeats fresh, no unrecovered failed runs, archive cache rebuilt. Repairs what it can and reports on the message channel and `selftest.json`.

## 5. Dashboard

`hub-server.py` serves `dashboard.html` and JSON endpoints on `127.0.0.1:8787`. `build-dashboard.py` builds the page from the archive cache. Optional: expose it on a private tailnet with `tailscale serve`.

### Library map (`libmap.py`, `libmap-view.js`)
Each dashboard build also writes `data/libmap.json` (and `_hub/libmap.json` on the NAS) and draws a full-width Library map card:
- **Coverage:** treemap of Industry > Topic, box size = number of statistics, colour = share from the last 3 years.
- **Gaps:** Topic × Region grid; empty cells are gaps, and the biggest ones are listed as topics worth adding.
- **Related:** topics joined when their titles share distinctive words (TF-IDF weighted) and countries.
- Clicking a box or cell lists those statistics in the Library; repeated editions of one statistic show "· N editions".
Folders not in `taxonomy.json` inherit a topic from the longest known folder or topic name they start with. `taxonomy.json` is shared on the NAS (each Mac merges its copy once). The build refuses to run when the NAS archive can't be listed, so an outage never produces an empty page. The AI doctor reads the gaps in its daily topic check and may propose up to 3 `add-topic` fixes for approval.

## 6. Pause, Stop now and Resume (`hub-pause.py`)

- The dashboard server writes `data/pause.local.json` (one entry per Mac) and starts the bot. `sync()` merges it with `_hub/pause.json`; the newest change to each Mac's entry wins.
- **Pause**: a run in progress finishes, then the gate prints `SKIP (paused ...)`, also for retries, takeovers and run-now requests. If only the primary is paused, the alternate takes over.
- **Stop now**: the run asks `hub-pause.py check` between files and ends cleanly after the current one.
- While its Mac is paused, a bot keeps only the NAS link, heartbeat and sync alive. It opens or restarts no apps, moves no files and reports no faults.
- "Safe to restart" needs three things: the Mac is paused, its own bot has confirmed it, and no run is active there.
- Command line: `hub-pause.py status`, or `hub-pause.py pause|stop|resume [both|this|<host>] [1h|3h|tomorrow|manual]`.

## 7. AI doctor (optional)
The script bots stay the always-on guard. `hub-doctor.py` decides, without any AI, when a second Claude scheduled task (`task/doctor-task.template.md`, a lighter model is fine) should look: a new problem, 2+ failed runs, a failed sync check, a morning and an evening summary, and one topic tidy-up a day, at most 6 times a day; the same problem is not re-sent for 6 h. The task wakes hourly, runs `hub-doctor.py gate` and stops at once on `SKIP`. When it runs it reads `src/DOCTOR.md` and `hub-doctor.py context`, investigates read-only and saves a report with `hub-doctor.py report`. The report shows in the dashboard's **AI doctor** card. Fixes are limited to a fixed menu (remount NAS, restart or rebuild the dashboard, run the Drive mirror, move a file out of Unsorted, add a topic, re-mark a "nothing new" run) and run only after the owner presses **Approve**. If Claude is unavailable, nothing else is affected.
