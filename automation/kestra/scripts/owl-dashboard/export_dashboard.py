#!/usr/bin/env python3
"""Daily export for the 2027 dashboard. Plain Python, no AI at run time.

Reads the hourly read-only snapshots in /srv/agent-data (never the live apps), writes
dashboard.json next to this script, then uploads it with rclone to the Drive folder owl-2027,
overwriting the same file. Only the fields listed below are copied, so no credentials can
reach the output.

Runs daily from the Kestra flow aether.ops.owl-dashboard-export
(automation/kestra/flows/ops/owl-dashboard-export.yml), which fetches this file from main,
mounts /srv/agent-data read-only and passes the rclone config through RCLONE_CONFIG.
By hand:  python3 -I export_dashboard.py [--no-upload]
"""
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

DATA = Path("/srv/agent-data")
HERE = Path(__file__).resolve().parent
OUT = HERE / "dashboard.json"
REMOTE = "gdrive:owl-2027/dashboard.json"
RCLONE_CONF = Path(os.environ.get("RCLONE_CONFIG") or Path.home() / ".config/rclone/rclone.conf")
GYM_PROFILE = "Chetan"            # openGym profile name (opengym/profiles.json)
BOOK_USER = "kill3rbee"           # BookOrbit username
# BookOrbit book ids, matched once by title on 2026-12-11. Ids stay fixed if a title is edited.
BOOKS = {
    "Moonwalking with Einstein": 1782, "The Mom Test": 1834, "The Introvert's Edge": 1865,
    "To Sell Is Human": 254, "Building a StoryBrand": 1896, "The E-Myth Revisited": 1863,
    "Never Split the Difference": 200, "Fluent Forever": 335, "The Lean Startup": 1832,
    "Supercommunicators": 187, "Make It Stick": 707, "Influence": 789,
    "Kafka on the Shore": 385, "So Good They Can't Ignore You": 1872,
    "The Psychology of Money": 1739, "Four Thousand Weeks": 1743,
    "The Hard Thing About Hard Things": 1721, "Man's Search for Meaning": 1011,
}
SET_KEYS = ("r", "reps", "w", "weight", "kg", "lb", "t", "time", "sec", "dist", "done", "type", "rpe", "warmup")


def gym():
    profiles = json.loads((DATA / "opengym/profiles.json").read_text())
    pid = next(p["id"] for p in profiles if p.get("name") == GYM_PROFILE)
    s = json.loads((DATA / f"opengym/state-{pid}.json").read_text())
    unit = s.get("unit")
    # Exercise names: openGym stores catalogue ids; only custom exercises and aliases carry names.
    names = {}
    for ex in s.get("customEx") or []:
        if isinstance(ex, dict) and ex.get("id") is not None:
            names[str(ex["id"])] = ex.get("name")
    for k, v in {**(s.get("exAliases") or {}), **(s.get("exShownName") or {})}.items():
        if isinstance(v, str):
            names[str(k)] = v
    routines = {r["id"]: r.get("name") for r in s.get("routines") or []}

    def sets_of(entry):
        out = []
        for st in entry.get("sets") or []:
            if isinstance(st, dict):
                out.append({k: st[k] for k in SET_KEYS if k in st})
        return out

    sessions = []
    for w in s.get("workouts") or []:
        rids = w.get("routineIds") or ([w["routineId"]] if w.get("routineId") else [])
        exercises = []
        for e in w.get("entries") or []:
            if not isinstance(e, dict):
                continue
            eid = str(e.get("id", e.get("ex", "")))
            exercises.append({"exercise_id": eid, "name": names.get(eid), "sets": sets_of(e)})
        sessions.append({
            "date": w.get("d"),
            "name": w.get("name"),
            "routine": [routines.get(r, r) for r in rids] or None,
            "minutes": round((w["end"] - w["start"]) / 60000) if w.get("start") and w.get("end") else None,
            "volume": w.get("vol"),
            "exercises": exercises,
        })
    plan = [{"routine": r.get("name"),
             "exercises": [{"exercise_id": str(x.get("id")), "name": names.get(str(x.get("id"))),
                            "sets": x.get("sets"), "reps": x.get("reps"), "weight": x.get("weight")}
                           for x in r.get("ex") or []]}
            for r in s.get("routines") or []]
    days = {str(k): [routines.get(i, i) for i in v] for k, v in (s.get("week") or {}).items()}

    def entries(items, keys):
        out = []
        for it in items or []:
            if isinstance(it, dict):
                out.append({k: it[k] for k in keys if k in it})
        return out

    body = {
        "unit": unit,
        "bodyweight": entries(s.get("bodyweight"), ("d", "date", "w", "weight", "kg", "lb", "t")),
        "measurements": entries(s.get("measurements"), ("d", "date", "k", "key", "name", "v", "value", "unit")),
        "measure_unit": s.get("measureUnit"),
    }
    workouts = {"unit": unit, "sessions": sorted(sessions, key=lambda x: x["date"] or ""),
                "routines": plan, "week_plan": days, "week_starts_on": s.get("weekStart")}
    return workouts, body


def books():
    c = sqlite3.connect(f"file:{DATA / 'bookorbit/bookorbit.sqlite'}?mode=ro", uri=True)
    uid = c.execute("SELECT id FROM users WHERE username = ?", (BOOK_USER,)).fetchone()[0]
    out = []
    for title, bid in BOOKS.items():
        meta = c.execute("SELECT title FROM book_metadata WHERE book_id = ?", (bid,)).fetchone()
        st = c.execute("SELECT status, started_at, finished_at FROM user_book_status WHERE user_id = ? AND book_id = ?",
                       (uid, bid)).fetchone()
        pct = c.execute("""SELECT max(p.percentage) FROM reading_progress p JOIN book_files f ON f.id = p.book_file_id
                           WHERE p.user_id = ? AND f.book_id = ?""", (uid, bid)).fetchone()[0]
        apct = c.execute("SELECT max(percentage) FROM audiobook_progress WHERE user_id = ? AND book_id = ?",
                         (uid, bid)).fetchone()[0]
        best = max([p for p in (pct, apct) if p is not None], default=None)
        finished = st[2] if st else None
        if not finished:
            row = c.execute("""SELECT max(ended_on) FROM reading_attempts WHERE user_id = ? AND book_id = ?
                               AND deleted_at IS NULL AND ended_on IS NOT NULL""", (uid, bid)).fetchone()
            finished = row[0] if row else None
        out.append({
            "title": title,
            "found": meta is not None,
            "status": st[0] if st else "not_started",
            "progress_pct": round(best, 1) if best is not None else 0.0,
            "started": (st[1] or "")[:10] or None if st else None,
            "finished": (finished or "")[:10] or None,
        })
    return out


def main():
    status = json.loads((DATA / "status.json").read_text())
    workouts, body = gym()
    doc = {
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_snapshot_at": status.get("exported_at"),
        "workouts": workouts,
        "body": body,
        "books": books(),
    }
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, OUT)
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
    if "--no-upload" in sys.argv:
        return
    subprocess.run(["rclone", "--config", str(RCLONE_CONF), "copyto", str(OUT), REMOTE], check=True)
    print(f"uploaded to {REMOTE}")


if __name__ == "__main__":
    main()
