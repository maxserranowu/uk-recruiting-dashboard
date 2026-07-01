"""Normalization, mark parsing, and merging records into one row per athlete."""
from __future__ import annotations
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Optional

from config import EVENT_BY_KEY, EVENT_KEYS

_SUFFIXES = {"JR", "SR", "II", "III", "IV", "V"}


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def normalize_name(name: str) -> str:
    if not name:
        return ""
    s = strip_accents(str(name)).upper()
    s = re.sub(r"[.,'`]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    parts = [p for p in s.split(" ") if p and p not in _SUFFIXES]
    return " ".join(parts)


def dedup_key(name: str, club: str = "", yob: str = "") -> str:
    """UK athletes have no state; disambiguate common names by YOB then club."""
    tail = (str(yob).strip() or normalize_name(club) or "")
    return normalize_name(name) + "|" + tail


def parse_mark(raw: str, metric: str) -> Optional[float]:
    """Return a comparable value: seconds for time, metres for distance."""
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    if metric == "distance":
        # UK marks are metric: "7.85", "15.42". Tolerate stray text/wind.
        m = re.search(r"(\d+(?:\.\d+)?)", s)
        return float(m.group(1)) if m else None
    # time: mm:ss.xx or ss.xx
    m = re.search(r"(\d+):(\d+(?:\.\d+)?)", s)
    if m:
        return int(m.group(1)) * 60 + float(m.group(2))
    m = re.search(r"(\d+(?:\.\d+)?)", s)
    return float(m.group(1)) if m else None


def is_better(candidate: Optional[float], current: Optional[float], metric: str) -> bool:
    if candidate is None:
        return False
    if current is None:
        return True
    return candidate < current if metric == "time" else candidate > current


@dataclass
class Mark:
    event_key: str
    raw: str
    value: Optional[float]
    rank: str = ""
    venue: str = ""
    date: str = ""
    source: str = "powerof10"

    def to_dict(self):
        return {"raw": self.raw, "value": self.value, "rank": self.rank,
                "venue": self.venue, "date": self.date, "source": self.source}


@dataclass
class Athlete:
    key: str
    name: str
    club: str = ""
    agegroup: str = ""
    yob: str = ""
    sex: str = ""
    marks: dict = field(default_factory=dict)     # event_key -> Mark
    url: str = ""
    sources: set = field(default_factory=set)
    is_new: bool = False
    improved: bool = False
    improvement_detail: str = ""
    improved_events: list = field(default_factory=list)

    @property
    def event_keys(self):
        return [k for k in EVENT_KEYS if k in self.marks]

    def best_events(self) -> str:
        return ", ".join(self.event_keys)

    def all_marks(self) -> str:
        return ", ".join(f"{k} {self.marks[k].raw}" for k in self.event_keys)

    def primary_value(self) -> float:
        best = float("inf")
        for k in self.marks:
            ev = EVENT_BY_KEY.get(k)
            v = self.marks[k].value
            if ev is None or v is None:
                continue
            norm = v if ev.metric == "time" else (1000 - v)
            best = min(best, norm)
        return best


def _title(name: str) -> str:
    s = str(name or "").strip()
    if not s:
        return ""
    if s != s.upper() and s != s.lower():
        return s
    return re.sub(r"\b([a-z])", lambda m: m.group(1).upper(), s.lower())


def merge_records(records: list) -> list:
    """records: list of dicts with keys name, club, agegroup, yob, sex, mark,
    rank, venue, date, url, event_key, source. Returns sorted list[Athlete]."""
    by_key: dict[str, Athlete] = {}
    for r in records:
        ev = EVENT_BY_KEY.get(r.get("event_key"))
        if ev is None:
            continue
        name = r.get("name", "")
        if not name:
            continue
        club = r.get("club", "") or ""
        yob = str(r.get("yob", "") or "")
        key = dedup_key(name, club, yob)
        if key == "|":
            continue
        a = by_key.get(key)
        if a is None:
            a = Athlete(key=key, name=_title(name), club=club,
                        agegroup=r.get("agegroup", "") or "", yob=yob,
                        sex=r.get("sex", "") or "")
            by_key[key] = a
        if r.get("source"):
            a.sources.add(r["source"])
        if not a.club and club:
            a.club = club
        if not a.agegroup and r.get("agegroup"):
            a.agegroup = r["agegroup"]
        if not a.url and r.get("url"):
            a.url = r["url"]
        value = parse_mark(r.get("mark"), ev.metric)
        if value is None:
            continue
        existing = a.marks.get(ev.key)
        if existing is None or is_better(value, existing.value, ev.metric):
            a.marks[ev.key] = Mark(
                event_key=ev.key, raw=str(r.get("mark", "")).strip(), value=value,
                rank=str(r.get("rank", "") or ""), venue=r.get("venue", "") or "",
                date=r.get("date", "") or "", source=r.get("source", "powerof10"),
            )
    athletes = list(by_key.values())
    athletes.sort(key=lambda a: (-len(a.marks), a.primary_value()))
    return athletes
