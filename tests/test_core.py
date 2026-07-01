"""Run with:  python -m pytest tests/ -q   (or just: python tests/test_core.py)"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from recruiting.sources import powerof10 as po10
from recruiting.model import merge_records, normalize_name, parse_mark, dedup_key
from recruiting.diff import apply_diff, summarize
from recruiting import store

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "po10_100_sample.html")

fails = []
def ok(name, cond):
    if not cond:
        fails.append(name); print("FAIL:", name)


# ---- normalization / marks ----
ok("normalize suffix", normalize_name("Tommy Fielder Jr.") == "TOMMY FIELDER")
ok("time parse", abs(parse_mark("10.42", "time") - 10.42) < 1e-9)
ok("time mmss", abs(parse_mark("1:52.31", "time") - 112.31) < 1e-9)
ok("distance metric", abs(parse_mark("7.85", "distance") - 7.85) < 1e-9)
ok("dedup key uses club when no yob", dedup_key("Ade Okafor", "Birchfield Harriers", "") == "ADE OKAFOR|BIRCHFIELD HARRIERS")

# ---- parse the fixture ----
html = open(FIX, encoding="utf-8").read()
recs = po10.parse(html, "100m", sex="M")
ok("parsed 4 rows (incl dup)", len(recs) == 4)
first = recs[0]
ok("got name", first["name"] == "Tommy Fielder")
ok("got mark", first["mark"] == "10.42")
ok("got club", first["club"] == "Blackheath & Bromley")
ok("got AG", first["agegroup"] == "U20")
ok("profile url absolute", first["url"] == "https://www.thepowerof10.info/athletes/profile.aspx?athleteid=100001")
ok("did not pick nav table", all(r["name"] not in ("Home", "News") for r in recs))

# ---- merge dedupes the repeated athlete, keeps faster mark ----
athletes = merge_records(recs)
ok("merged to 3 athletes", len(athletes) == 3)
tommy = next(a for a in athletes if "Tommy" in a.name)
ok("tommy keeps faster 10.42", tommy.marks["100m"].raw == "10.42")
ok("tommy has profile url", tommy.url.endswith("athleteid=100001"))
ok("sorted fastest first", athletes[0].name == "Tommy Fielder")

# ---- multi-event merge across two events ----
lj = [
    {"name": "Ade Okafor", "club": "Birchfield Harriers", "agegroup": "U20",
     "mark": "7.42", "rank": "2", "event_key": "LJ", "source": "powerof10", "sex": "M"},
]
athletes2 = merge_records(recs + lj)
ade = next(a for a in athletes2 if "Ade" in a.name)
ok("ade has 2 events", set(ade.marks.keys()) == {"100m", "LJ"})
ok("ade all_marks lists both", "100m" in ade.all_marks() and "LJ" in ade.all_marks())

# ---- diff vs a baseline ----
baseline = store.baseline_to_dict(athletes)["athletes"]
# simulate next week: Tommy improves, a brand-new athlete appears
recs_wk2 = [
    {"name": "Tommy Fielder", "club": "Blackheath & Bromley", "agegroup": "U20",
     "mark": "10.36", "rank": "1", "event_key": "100m", "source": "powerof10", "sex": "M"},
    {"name": "New Kid", "club": "Sale Harriers", "agegroup": "U20",
     "mark": "10.60", "rank": "9", "event_key": "100m", "source": "powerof10", "sex": "M"},
]
wk2 = merge_records(recs_wk2)
apply_diff(wk2, baseline)
tommy2 = next(a for a in wk2 if "Tommy" in a.name)
newkid = next(a for a in wk2 if "New Kid" in a.name)
ok("tommy flagged improved", tommy2.improved and "10.42" in tommy2.improvement_detail and "10.36" in tommy2.improvement_detail)
ok("tommy not new", not tommy2.is_new)
ok("newkid flagged new", newkid.is_new)
s = summarize(wk2)
ok("summary 1 new", s["new_count"] == 1)
ok("summary 1 improved", s["improved_count"] == 1)

# ---- dataframe + csv export ----
df = store.athletes_to_dataframe(wk2)
ok("df has event column", "100m" in df.columns)
ok("df marks NEW", (df["New"] == "NEW").sum() == 1)
csv = store.export_csv_str(wk2)
ok("csv has header", "Name" in csv.splitlines()[0] and "100m" in csv.splitlines()[0])

# ---- csv fallback parser ----
csv_in = "Rank,Perf,Name,AG,Club,Venue,Date\n1,10.44,Sam Reed,U20,Herne Hill,London,1 Jun 25\n"
crecs = po10.parse_csv(csv_in, "100m", sex="M")
ok("csv fallback parsed", len(crecs) == 1 and crecs[0]["name"] == "Sam Reed" and crecs[0]["mark"] == "10.44")

print(("\n%d FAILED" % len(fails)) if fails else "\nAll core tests passed \u2713")
sys.exit(1 if fails else 0)
