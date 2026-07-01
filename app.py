"""UK Athletics Recruiting Dashboard — Power of 10.

Streamlit app: pull sprint/hurdle/jump rankings from Power of 10, merge into one
row per athlete, and flag who's new and who improved since your last baseline.

Run locally:   streamlit run app.py
Deploy:        push to GitHub, then "New app" on share.streamlit.io -> app.py
"""
from __future__ import annotations
import datetime as _dt

import streamlit as st

import config
from recruiting.sources import powerof10 as po10
from recruiting.model import merge_records
from recruiting.diff import apply_diff, summarize
from recruiting import store

st.set_page_config(page_title="UK Recruiting — Power of 10", page_icon="🏃", layout="wide")

# ---------------- state ----------------
if "records" not in st.session_state:
    st.session_state.records = []
if "last_fetch" not in st.session_state:
    st.session_state.last_fetch = None


@st.cache_data(ttl=1800, show_spinner=False)
def cached_collect(event_keys, agegroup, sex, year):
    events = [config.EVENT_BY_KEY[k] for k in event_keys]
    return po10.collect(events, agegroup, sex, year)


def build_board(records):
    athletes = merge_records(records)
    baseline = store.load_baseline(config.BASELINE_PATH)
    apply_diff(athletes, baseline)
    return athletes


# ---------------- sidebar ----------------
st.sidebar.title("🏃 UK Recruiting")
st.sidebar.caption("Sprints · Hurdles · Jumps — via Power of 10")

sex_label = st.sidebar.radio("Sex", list(config.SEXES.keys()), horizontal=True)
sex = config.SEXES[sex_label]
agegroup = st.sidebar.selectbox("Age group", config.AGE_GROUPS,
                                index=config.AGE_GROUPS.index(config.DEFAULTS["agegroup"]))
year = st.sidebar.number_input("Year", min_value=2005, max_value=_dt.date.today().year,
                               value=min(config.DEFAULTS["year"], _dt.date.today().year))

st.sidebar.markdown("**Events**")
picked = []
for group in config.GROUPS:
    with st.sidebar.expander(group, expanded=True):
        for ev in [e for e in config.EVENTS if e.group == group]:
            if st.checkbox(ev.label, value=ev.key in config.DEFAULTS["events"], key=f"ev_{ev.key}"):
                picked.append(ev.key)

fetch_clicked = st.sidebar.button("⬇️  Fetch from Power of 10", type="primary",
                                  use_container_width=True, disabled=not picked)

with st.sidebar.expander("Or upload CSV (fallback)"):
    st.caption("Blocked live? On a Po10 rankings page, export/copy the table, "
               "save as CSV, pick its event, and upload here.")
    up_event = st.selectbox("CSV event", config.EVENT_KEYS, key="csv_event")
    up_file = st.file_uploader("CSV file", type=["csv", "tsv", "txt"], key="csv_file")
    if up_file is not None and st.button("Add CSV to board"):
        try:
            recs = po10.parse_csv(up_file.read(), up_event, sex=sex)
            st.session_state.records.extend(recs)
            st.success(f"Added {len(recs)} athletes to {up_event}.")
        except Exception as e:  # noqa: BLE001
            st.error(f"Couldn't read that CSV: {e}")

# ---------------- fetch ----------------
if fetch_clicked:
    st.session_state.records = []
    prog = st.sidebar.progress(0.0, text="Starting…")
    total = len(picked)
    done = {"n": 0}

    def _cb(evkey, count, err):
        done["n"] += 1
        msg = f"{evkey}: {'error' if err else str(count) + ' athletes'}"
        prog.progress(done["n"] / total, text=msg)

    events = [config.EVENT_BY_KEY[k] for k in picked]
    with st.spinner("Fetching rankings…"):
        records, errors = po10.collect(events, agegroup, sex, int(year), progress=_cb)
    st.session_state.records = records
    st.session_state.last_fetch = _dt.datetime.now()
    prog.empty()
    if errors:
        st.warning("Some events couldn't be fetched: "
                   + ", ".join(f"{k} ({v.splitlines()[0]})" for k, v in errors.items())
                   + ".  Try the CSV upload for those.")

# ---------------- main ----------------
st.title("Recruiting board")
records = st.session_state.records

if not records:
    st.info("Pick your events in the sidebar and hit **Fetch from Power of 10**, "
            "or add a CSV. Everything runs in your own deployment — nothing is "
            "shared with anyone else.")
    base_meta = store.load_baseline_meta(config.BASELINE_PATH)
    if base_meta:
        st.caption(f"Baseline on file from {base_meta[:10]}.")
    st.stop()

athletes = build_board(records)
summary = summarize(athletes)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Athletes", summary["total"])
c2.metric("New this week", summary["new_count"])
c3.metric("Improved", summary["improved_count"])
if st.session_state.last_fetch:
    c4.metric("Last fetch", st.session_state.last_fetch.strftime("%H:%M"))

# filters
f1, f2, f3, f4 = st.columns([2, 1, 1, 1])
q = f1.text_input("Search name or club", "")
event_filter = f2.selectbox("Event", ["All", *config.EVENT_KEYS])
new_only = f3.toggle("New only")
pr_only = f4.toggle("Improved only")


def _keep(a):
    if new_only and not a.is_new:
        return False
    if pr_only and not a.improved:
        return False
    if event_filter != "All" and event_filter not in a.marks:
        return False
    if q:
        ql = q.lower()
        if ql not in a.name.lower() and ql not in (a.club or "").lower():
            return False
    return True


shown = [a for a in athletes if _keep(a)]
df = store.athletes_to_dataframe(shown)

st.dataframe(
    df, use_container_width=True, hide_index=True,
    column_config={
        "Profile": st.column_config.LinkColumn("Profile", display_text="open ↗"),
        "New": st.column_config.TextColumn(width="small"),
        "PR": st.column_config.TextColumn(width="small"),
    },
)

st.download_button("⬇️ Download board (CSV)", store.export_csv_str(athletes),
                   file_name=f"uk-board-{_dt.date.today()}.csv", mime="text/csv")

# ---------------- baseline ----------------
st.divider()
st.subheader("Baseline (week-over-week)")
st.caption("Set the current pull as your baseline. Next fetch, everything is "
           "compared against it to flag NEW athletes and improved marks.")

bcol1, bcol2 = st.columns([1, 2])
with bcol1:
    st.download_button("💾 Download new baseline.json",
                       store.baseline_json_str(athletes),
                       file_name="baseline.json", mime="application/json",
                       help="Commit this to your repo's data/ folder to lock in the week.")

with bcol2:
    gh = st.secrets.get("github", {}) if hasattr(st, "secrets") else {}
    if gh.get("token") and gh.get("repo"):
        if st.button("⬆️ Commit baseline to GitHub"):
            ok, msg = store.commit_to_github(
                gh["token"], gh["repo"], config.BASELINE_PATH,
                store.baseline_json_str(athletes),
                f"Update baseline {_dt.date.today()}",
                gh.get("branch", "main"))
            (st.success if ok else st.error)(msg)
    else:
        st.caption("Add a GitHub token in Streamlit **secrets** to commit the "
                   "baseline straight from here (see README). Otherwise download "
                   "it and commit manually.")
