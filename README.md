# UK Athletics Recruiting Dashboard (Power of 10)

A Streamlit dashboard that automates the weekly grind of tracking UK sprint,
hurdle, and jump prospects. It pulls national rankings from **Power of 10**,
merges everyone into **one row per athlete**, and flags who's **new** and whose
mark **improved** since your last check — so instead of re-reading hundreds of
names by hand every week, you scan the highlights.

Built to run free on **Streamlit Community Cloud** from a GitHub repo.

![events](https://img.shields.io/badge/events-100%2F200%2F400%2F800%2F110H%2F400H%2FLJ%2FTJ-B23A20)

---

## What it does

- Fetches the top of the Power of 10 rankings for the events you pick (sprints,
  hurdles, jumps), for a chosen **sex, age group, and year**.
- Combines all events into a single recruiting board — one row per athlete,
  every event they rank in, their club, age group, and a link to their profile.
- Compares against a saved **baseline** and marks **NEW** athletes and
  **improved** marks (e.g. `100m: 10.42 → 10.36`).
- Filter by event, search by name/club, show only new or only improved.
- **Download the board as CSV**, and save the current pull as your new baseline
  (download it, or commit it straight to GitHub with a token).

The events are just a list in `config.py` — add 100H, HJ, PV, or youth hurdle
codes in one line each.

---

## Quick start (local)

```bash
pip install -r requirements.txt
streamlit run app.py
```

Pick your events in the sidebar, choose sex / age group / year, and click
**Fetch from Power of 10**.

## Deploy to Streamlit Cloud

1. Create a **GitHub repo** and push this whole folder to it.
2. Go to <https://share.streamlit.io> → **New app** → pick your repo, branch,
   and `app.py` as the entry point. Deploy.
3. That's it — the app is live at a shareable URL.

### Week-over-week that survives restarts

Streamlit Cloud wipes its local disk on restart, so the baseline is stored **in
your repo** at `data/baseline.json`. Two ways to update it each week:

- **Simple:** click **Download new baseline.json**, drop it into `data/` in the
  repo, and commit. Next fetch compares against it.
- **One-click:** create a GitHub **personal access token** (fine-grained, with
  *Contents: read and write* on this repo), then in Streamlit Cloud go to your
  app → **Settings → Secrets** and paste:
  ```toml
  [github]
  token = "ghp_…"
  repo = "yourusername/uk-recruiting-dashboard"
  branch = "main"
  ```
  Now the **Commit baseline to GitHub** button writes it for you.
  (See `.streamlit/secrets.toml.example`.)

---

## Honest notes

**Live fetching and hosting.** Power of 10 is public, but it isn't an API, and
some hosts' datacentre IPs get blocked. From your own machine this fetches fine;
from Streamlit Cloud it *usually* works but can be rate-limited or blocked. The
app handles that gracefully: any event that fails is reported, and you can
**upload a CSV** for it instead (on a Po10 ranking page, export or copy the
table, save as CSV, pick the event, upload). The dashboard, merging, diffing,
and export all work identically whichever way the data comes in.

**Selectors may need a nudge.** The parser finds the rankings table by its
columns (Rank / Perf / Name / Club…) rather than fixed positions, so it should
survive small layout changes. It was validated against a Power of 10-shaped
fixture but not against the live site from the build environment. If your first
fetch returns 0 athletes for an event, that event's page markup differs — open
an issue or tweak `recruiting/sources/powerof10.py` (`_ALIASES` / `parse`).

**Age groups are changing.** UK youth age groups move to U12/U14/U16/U18/U20
from 1 April 2026. `AGE_GROUPS` in `config.py` is just a list — update it when
the site does.

**Fair use.** This is for your own low-volume recruiting work. Fetches are
cached (30 min) and spaced out, and you should keep it that way. If Power of 10
asks you to stop automated access, stop and use the CSV path.

---

## Project layout

```
app.py                       Streamlit dashboard
config.py                    events, groups, Po10 codes, defaults
recruiting/
  model.py                   normalize names, parse marks, merge → one row/athlete
  diff.py                    new / improved vs baseline
  store.py                   baseline load/save, CSV export, GitHub commit
  sources/powerof10.py       URL build, fetch, tolerant table parser, CSV fallback
data/baseline.json           your saved baseline (created on first save)
tests/                       parser + merge + diff tests (python tests/test_core.py)
.streamlit/                  theme + secrets example
```

## Extending

- **More events:** add an `Event(...)` line in `config.py`.
- **Other sources (European/World Athletics):** add a module under
  `recruiting/sources/` that returns the same record dicts
  (`name, club, agegroup, mark, rank, event_key, source, …`) and feed them into
  `merge_records` — everything downstream just works.
- **Notes/contacts per athlete:** the CSV export includes empty manual columns
  you can fill in your own sheet; `store.MANUAL_COLUMNS` lists them.
