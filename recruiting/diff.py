"""Compare the current pull against a saved baseline to flag new & improved."""
from __future__ import annotations

from config import EVENT_BY_KEY, EVENT_KEYS
from recruiting.model import is_better


def apply_diff(current: list, baseline: dict | None) -> list:
    """baseline: {key: {"marks": {event_key: {"raw","value"}}}} or None."""
    base = baseline or {}
    for a in current:
        before = base.get(a.key)
        a.is_new = before is None
        a.improved = False
        a.improvement_detail = ""
        a.improved_events = []
        if before:
            bmarks = before.get("marks", {})
            bits = []
            for k in EVENT_KEYS:
                now = a.marks.get(k)
                was = bmarks.get(k)
                if now and not was:
                    bits.append(f"{k}: new {now.raw}")
                    a.improved_events.append(k)
                elif now and was:
                    ev = EVENT_BY_KEY[k]
                    wv = was.get("value")
                    if wv is not None and is_better(now.value, wv, ev.metric) and now.raw != was.get("raw"):
                        bits.append(f"{k}: {was.get('raw')} \u2192 {now.raw}")
                        a.improved_events.append(k)
            if bits:
                a.improved = True
                a.improvement_detail = "; ".join(bits)
    return current


def summarize(current: list) -> dict:
    new_by_event = {}
    new_count = improved_count = 0
    for a in current:
        if a.is_new:
            new_count += 1
            for k in a.marks:
                new_by_event[k] = new_by_event.get(k, 0) + 1
        if a.improved:
            improved_count += 1
    return {
        "total": len(current),
        "new_count": new_count,
        "improved_count": improved_count,
        "new_by_event": new_by_event,
    }
