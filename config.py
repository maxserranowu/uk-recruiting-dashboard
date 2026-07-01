"""Configuration: event groups, Power of 10 codes, and defaults.

Everything the coach might want to change lives here. Add HJ/PV/100H or youth
hurdle codes by extending EVENTS — the rest of the app is data-driven from it.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    key: str        # our short key / sheet column, e.g. "100m"
    label: str      # display label
    group: str      # "Sprints" | "Hurdles" | "Jumps"
    po10: str       # Power of 10 event= code
    metric: str     # "time" (lower is better) | "distance" (higher is better)


# The event groups the coach outlined: sprints, hurdles, jumps.
# (800m kept from the original list; drop it if you only want 100-400.)
EVENTS = [
    Event("100m", "100m",         "Sprints", "100",  "time"),
    Event("200m", "200m",         "Sprints", "200",  "time"),
    Event("400m", "400m",         "Sprints", "400",  "time"),
    Event("800m", "800m",         "Sprints", "800",  "time"),
    Event("110H", "110m Hurdles", "Hurdles", "110H", "time"),
    Event("400H", "400m Hurdles", "Hurdles", "400H", "time"),
    Event("LJ",   "Long Jump",    "Jumps",   "LJ",   "distance"),
    Event("TJ",   "Triple Jump",  "Jumps",   "TJ",   "distance"),
    # --- optional extras: uncomment to track ---
    # Event("100H", "100m Hurdles", "Hurdles", "100H", "time"),   # women
    # Event("HJ",   "High Jump",    "Jumps",   "HJ",   "distance"),
    # Event("PV",   "Pole Vault",   "Jumps",   "PV",   "distance"),
]

EVENT_BY_KEY = {e.key: e for e in EVENTS}
EVENT_KEYS = [e.key for e in EVENTS]
GROUPS = ["Sprints", "Hurdles", "Jumps"]

# Power of 10 dropdown values
AGE_GROUPS = ["ALL", "SEN", "U23", "U20", "U17", "U15", "U13"]
SEXES = {"Men": "M", "Women": "F"}

DEFAULTS = {
    "sex": "M",
    "agegroup": "U20",
    "year": 2026,
    "events": EVENT_KEYS,       # all of them by default
}

# Where the week-over-week baseline is stored in the repo.
BASELINE_PATH = "data/baseline.json"

# Politeness: seconds to wait between event requests when fetching live.
FETCH_DELAY_SECONDS = 1.2
