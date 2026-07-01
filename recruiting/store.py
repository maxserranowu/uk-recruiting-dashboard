"""Persistence: baseline snapshots, dataframe export, optional GitHub commit."""
from __future__ import annotations
import base64
import json
import os
from datetime import datetime, timezone

from config import EVENT_KEYS

# Project root = parent of the recruiting/ package. Anchoring the baseline file
# here means local reads/writes work no matter what the current working dir is
# or whether the repo was uploaded flat or in a subfolder.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _abs(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(_ROOT, path)


# manual columns the coach may keep in an exported sheet (never computed here)
MANUAL_COLUMNS = ["Notes", "Twitter", "Instagram", "Coach @", "Found By", "Action"]


def baseline_to_dict(athletes: list) -> dict:
    return {
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "athletes": {
            a.key: {
                "name": a.name, "club": a.club, "agegroup": a.agegroup, "yob": a.yob,
                "marks": {k: {"raw": m.raw, "value": m.value} for k, m in a.marks.items()},
            } for a in athletes
        },
    }


def load_baseline(path: str) -> dict | None:
    path = _abs(path)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    # normalise to {key: {...}} for diff
    return data.get("athletes", {})


def load_baseline_meta(path: str) -> str:
    path = _abs(path)
    if not os.path.exists(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f).get("saved_at", "")
    except Exception:  # noqa: BLE001
        return ""


def save_baseline_local(path: str, athletes: list) -> str:
    path = _abs(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    payload = baseline_to_dict(athletes)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return payload["saved_at"]


def baseline_json_str(athletes: list) -> str:
    return json.dumps(baseline_to_dict(athletes), indent=2)


def athletes_to_dataframe(athletes: list):
    import pandas as pd
    rows = []
    for a in athletes:
        row = {
            "New": "NEW" if a.is_new else "",
            "PR": "PR" if a.improved else "",
            "Name": a.name,
            "Club": a.club,
            "AG": a.agegroup,
        }
        for k in EVENT_KEYS:
            row[k] = a.marks[k].raw if k in a.marks else ""
        row["Best Events"] = a.best_events()
        row["Change"] = a.improvement_detail
        row["Profile"] = a.url
        rows.append(row)
    cols = ["New", "PR", "Name", "Club", "AG", *EVENT_KEYS, "Best Events", "Change", "Profile"]
    return pd.DataFrame(rows, columns=cols)


def export_csv_str(athletes: list) -> str:
    return athletes_to_dataframe(athletes).to_csv(index=False)


# ---- optional: commit baseline back to the GitHub repo --------------------
def commit_to_github(token: str, repo: str, path: str, content_str: str,
                     message: str, branch: str = "main") -> tuple[bool, str]:
    """repo like 'user/name'. Requires a token with 'repo' (or contents:write)."""
    import requests
    api = f"https://api.github.com/repos/{repo}/contents/{path}"
    headers = {"Authorization": f"Bearer {token}",
               "Accept": "application/vnd.github+json"}
    sha = None
    r = requests.get(api, headers=headers, params={"ref": branch}, timeout=20)
    if r.status_code == 200:
        sha = r.json().get("sha")
    body = {
        "message": message,
        "content": base64.b64encode(content_str.encode("utf-8")).decode("ascii"),
        "branch": branch,
    }
    if sha:
        body["sha"] = sha
    r = requests.put(api, headers=headers, json=body, timeout=20)
    if r.status_code in (200, 201):
        return True, "Committed to GitHub."
    return False, f"GitHub API {r.status_code}: {r.text[:200]}"
