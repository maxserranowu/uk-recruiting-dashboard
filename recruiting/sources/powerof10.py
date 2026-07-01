"""Power of 10 rankings source.

Builds the rankinglist.aspx URL, fetches it with browser-like headers, and
parses the rankings table tolerantly (Po10's column layout shifts a little by
event, so we map columns by header text rather than fixed positions).

Note: Power of 10 is public but scraping is best kept low-volume and cached.
If a fetch is blocked (e.g. from a datacentre IP), the app falls back to a
CSV/paste upload — see parse_csv().
"""
from __future__ import annotations
import io
import re
import time
from typing import Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from config import EVENT_BY_KEY, FETCH_DELAY_SECONDS

BASE = "https://www.thepowerof10.info/rankings/rankinglist.aspx"

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
    "Referer": "https://www.thepowerof10.info/rankings/rankings.aspx",
}

# Header text -> role
_ALIASES = {
    "rank": {"rank", "pos", "position", "#"},
    "mark": {"perf", "performance", "mark", "time", "result"},
    "name": {"name", "athlete"},
    "club": {"club", "team"},
    "agegroup": {"ag", "agegroup", "age group", "category", "cat"},
    "yob": {"yob", "year", "born", "dob"},
    "coach": {"coach"},
    "venue": {"venue"},
    "date": {"date"},
}


class FetchError(Exception):
    pass


def build_url(po10_code: str, agegroup: str, sex: str, year: int,
              region: Optional[str] = None) -> str:
    url = f"{BASE}?event={po10_code}&agegroup={agegroup}&sex={sex}&year={year}"
    if region:
        url += f"&class={region}"
    return url


def fetch(url: str, session: Optional[requests.Session] = None, timeout: int = 30) -> str:
    s = session or requests.Session()
    try:
        resp = s.get(url, headers=HEADERS, timeout=timeout)
    except requests.RequestException as e:
        raise FetchError(f"Network error: {e}") from e
    if resp.status_code != 200:
        raise FetchError(
            f"Power of 10 returned HTTP {resp.status_code}. If this persists on "
            f"a hosted deployment, the site may be blocking datacentre traffic — "
            f"use the CSV upload instead.")
    return resp.text


def _role_of(header: str) -> Optional[str]:
    h = re.sub(r"\s+", " ", (header or "").strip().lower())
    for role, names in _ALIASES.items():
        if h in names:
            return role
    return None


def _cell_text(el) -> str:
    return " ".join(el.get_text(" ", strip=True).split())


def _score_table(header_roles: dict, n_rows: int) -> int:
    score = n_rows
    if "name" in header_roles.values():
        score += 8
    if "mark" in header_roles.values():
        score += 8
    if "rank" in header_roles.values():
        score += 3
    if "name" not in header_roles.values() or "mark" not in header_roles.values():
        score -= 15
    return score


def _profile_url(cell) -> str:
    a = cell.find("a", href=True) if cell else None
    if not a:
        return ""
    return urljoin(BASE, a["href"])


def parse(html: str, event_key: str, sex: str = "", source: str = "powerof10") -> list:
    """Return list of record dicts for one event."""
    ev = EVENT_BY_KEY.get(event_key)
    if ev is None:
        return []
    soup = BeautifulSoup(html, "lxml")

    best_rows, best_roles, best_score = None, None, -10 ** 9
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if len(trs) < 3:
            continue
        # find the header row: the first row whose cells map to >=2 known roles
        header_idx, roles = None, {}
        for i, tr in enumerate(trs[:4]):
            cells = tr.find_all(["th", "td"])
            r = {}
            for ci, c in enumerate(cells):
                role = _role_of(_cell_text(c))
                if role and role not in r.values():
                    r[ci] = role
            if len(r) >= 2:
                header_idx, roles = i, r
                break
        if header_idx is None:
            continue
        body = trs[header_idx + 1:]
        score = _score_table(roles, len(body))
        if score > best_score:
            best_score, best_rows, best_roles = score, (body, header_idx), roles

    if not best_rows or best_score <= 0:
        return []

    body, _ = best_rows
    inv = {v: k for k, v in best_roles.items()}  # role -> col index
    records = []
    for tr in body:
        cells = tr.find_all(["th", "td"])
        if not cells:
            continue
        def get(role):
            idx = inv.get(role)
            return _cell_text(cells[idx]) if idx is not None and idx < len(cells) else ""
        name = get("name")
        mark = get("mark")
        if not name or not mark:
            continue
        if name.lower() in {"name", "athlete"}:  # stray header
            continue
        url = ""
        if "name" in inv and inv["name"] < len(cells):
            url = _profile_url(cells[inv["name"]])
        records.append({
            "name": name, "mark": mark, "club": get("club"),
            "agegroup": get("agegroup"), "yob": get("yob"),
            "rank": get("rank"), "venue": get("venue"), "date": get("date"),
            "url": url, "sex": sex, "event_key": event_key, "source": source,
        })
    return records


def collect(events, agegroup, sex, year, region=None, delay=FETCH_DELAY_SECONDS,
            session=None, progress=None):
    """Fetch + parse several events. `events` is a list of config.Event.
    Returns (records, errors). Never raises for a single-event failure."""
    session = session or requests.Session()
    records, errors = [], {}
    for i, ev in enumerate(events):
        url = build_url(ev.po10, agegroup, sex, year, region)
        try:
            html = fetch(url, session=session)
            recs = parse(html, ev.key, sex=sex)
            records.extend(recs)
            if progress:
                progress(ev.key, len(recs), None)
        except Exception as e:  # noqa: BLE001 - report per-event, keep going
            errors[ev.key] = str(e)
            if progress:
                progress(ev.key, 0, str(e))
        if i < len(events) - 1 and delay:
            time.sleep(delay)
    return records, errors


# ---- CSV / paste fallback -------------------------------------------------
def parse_csv(text_or_bytes, event_key: str, sex: str = "") -> list:
    """Parse a CSV/TSV the coach exported or copied from a Po10 page."""
    import pandas as pd
    if isinstance(text_or_bytes, bytes):
        text_or_bytes = text_or_bytes.decode("utf-8", "replace")
    buf = io.StringIO(text_or_bytes)
    sep = "\t" if "\t" in text_or_bytes.splitlines()[0] else ","
    df = pd.read_csv(buf, sep=sep, dtype=str, keep_default_na=False)
    role_map = {}
    for col in df.columns:
        role = _role_of(str(col))
        if role and role not in role_map.values():
            role_map[col] = role
    records = []
    for _, row in df.iterrows():
        rec = {"event_key": event_key, "sex": sex, "source": "powerof10-csv"}
        for col, role in role_map.items():
            rec[role] = str(row[col]).strip()
        if rec.get("name") and rec.get("mark"):
            records.append(rec)
    return records
