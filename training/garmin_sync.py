#!/usr/bin/env python3
"""Garmin Connect bridge for the weekly training-plan job.

Runs in a Claude cloud session. Auth comes from the GARMINTOKENS_B64 environment
variable: base64 of the token JSON that garminconnect's client.dumps() produces.
No password is ever used here. If the token stops working, regenerate it on the
Mac from ~/.garminconnect/garmin_tokens.json (the Garmin MCP's saved login).

Commands:
  pull  [--days 28] [--out FILE]       Recent activities + recovery, as JSON.
  push  SPEC.json                      Upload + schedule interval runs on the watch.
  clean --start YYYY-MM-DD --end ...   Unschedule + delete workouts this script made.

Every workout this script creates is named with the PREFIX below, so `clean`
only ever touches its own workouts.
"""
import argparse
import base64
import json
import os
import sys
from datetime import date, timedelta

from garminconnect import Garmin
from garminconnect.workout import (
    CustomHeartRateTarget,
    ExecutableStep,
    RunningWorkout,
    WorkoutSegment,
    create_cooldown_step,
    create_recovery_step,
    create_repeat_group,
    create_targeted_interval_step,
    create_warmup_step,
)

PREFIX = "Plan · "
M_PER_MI = 1609.344


TOKEN_FILE = os.environ.get("GARMIN_TOKEN_FILE", "")  # optional, private, writable


def _save_tokens(g: Garmin) -> None:
    """Garmin rotates the refresh token, so keep the newest copy for next run."""
    if not TOKEN_FILE:
        return
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    tmp = TOKEN_FILE + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(g.client.dumps())
    os.replace(tmp, TOKEN_FILE)


def _login_with(tokens: str) -> Garmin:
    """Log in from saved tokens, refreshing the access token if it has expired."""
    g = Garmin()
    try:
        g.login(tokenstore=tokens)
        return g
    except Exception:
        g = Garmin()
        g.client.loads(tokens)
        g.client._refresh_di_token()  # raises if the refresh token is dead too
        fresh = g.client.dumps()
        g = Garmin()
        g.login(tokenstore=fresh)
        return g


def login() -> Garmin:
    if TOKEN_FILE and os.path.exists(TOKEN_FILE):
        try:
            g = _login_with(open(TOKEN_FILE).read())
            _save_tokens(g)
            return g
        except Exception:
            pass  # fall back to the environment variable
    raw = os.environ.get("GARMINTOKENS_B64", "").strip()
    if raw.startswith("GARMINTOKENS_B64="):  # tolerate a pasted KEY=value
        raw = raw.split("=", 1)[1]
    if not raw:
        sys.exit("GARMINTOKENS_B64 is not set in this environment.")
    try:
        tokens = base64.b64decode(raw).decode()
        json.loads(tokens)
    except Exception:
        sys.exit("GARMINTOKENS_B64 is not valid base64 JSON. Re-copy it from the Mac.")
    try:
        g = _login_with(tokens)
    except Exception as e:
        sys.exit(f"Garmin login failed ({type(e).__name__}). The saved token has "
                 "probably expired: Mike needs to make a fresh cloud login.")
    _save_tokens(g)
    return g


def safe(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except Exception as e:  # one bad endpoint shouldn't sink the whole pull
        return {"error": f"{type(e).__name__}: {str(e)[:120]}"}


def zones(g, act_id):
    z = safe(g.get_activity_hr_in_timezones, str(act_id))
    if not isinstance(z, list):
        return None
    return {f"z{i.get('zoneNumber')}": round((i.get("secsInZone") or 0) / 60, 1) for i in z}


def pull(days: int) -> dict:
    g = login()
    today = date.today()
    start = today - timedelta(days=days)
    acts = safe(g.get_activities_by_date, start.isoformat(), today.isoformat(), None, "asc")
    activities = []
    for a in acts if isinstance(acts, list) else []:
        typ = (a.get("activityType") or {}).get("typeKey")
        row = {
            "date": (a.get("startTimeLocal") or "")[:10],
            "start": (a.get("startTimeLocal") or "")[11:16],
            "type": typ,
            "name": a.get("activityName"),
            "minutes": round((a.get("duration") or 0) / 60, 1),
            "miles": round((a.get("distance") or 0) / M_PER_MI, 2),
            "avgHR": a.get("averageHR"),
            "maxHR": a.get("maxHR"),
            "trainingLoad": a.get("activityTrainingLoad"),
            "aerobicTE": a.get("aerobicTrainingEffect"),
            "anaerobicTE": a.get("anaerobicTrainingEffect"),
        }
        if row["miles"] and row["minutes"]:
            p = row["minutes"] / row["miles"]
            row["pace"] = f"{int(p)}:{int(round((p % 1) * 60)):02d}/mi"
        if typ and "run" in typ:
            row["hrZonesMin"] = zones(g, a.get("activityId"))
        activities.append(row)

    daily = []
    for i in range(min(days, 14), -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        sl = safe(g.get_sleep_data, d)
        dto = (sl or {}).get("dailySleepDTO") or {} if isinstance(sl, dict) else {}
        hrv = safe(g.get_hrv_data, d)
        hs = (hrv or {}).get("hrvSummary") or {} if isinstance(hrv, dict) else {}
        tr = safe(g.get_training_readiness, d)
        tr0 = tr[0] if isinstance(tr, list) and tr else {}
        us = safe(g.get_user_summary, d)
        us = us if isinstance(us, dict) else {}
        daily.append({
            "date": d,
            "sleepHours": round((dto.get("sleepTimeSeconds") or 0) / 3600, 1) or None,
            "sleepScore": ((dto.get("sleepScores") or {}).get("overall") or {}).get("value"),
            "hrvLastNight": hs.get("lastNightAvg"),
            "hrvWeekly": hs.get("weeklyAvg"),
            "hrvStatus": hs.get("status"),
            "hrvBaseline": hs.get("baseline"),
            "readiness": tr0.get("score"),
            "readinessLevel": tr0.get("level"),
            "rhr": us.get("restingHeartRate"),
            "stressAvg": us.get("averageStressLevel"),
            "steps": us.get("totalSteps"),
        })

    ts = safe(g.get_training_status, today.isoformat())
    mm = safe(g.get_max_metrics, today.isoformat())
    rp = safe(g.get_race_predictions)
    return {
        "pulled": today.isoformat(),
        "windowDays": days,
        "activities": activities,
        "daily": daily,
        "trainingStatus": ts,
        "maxMetrics": mm,
        "racePredictions": rp,
    }


def hr_target(spec):
    if not spec:
        return None
    lo, hi = spec
    return CustomHeartRateTarget(lower_limit=lo, upper_limit=hi)


def build_workout(w: dict) -> dict:
    """w = {name, date, warmup_min, reps, work_sec, work_hr:[lo,hi], recover_sec,
            cooldown_min, description}"""
    steps = [create_warmup_step(w.get("warmup_min", 12) * 60, step_order=1)]
    work = create_targeted_interval_step(w["work_sec"], 3, target=hr_target(w.get("work_hr")))
    rec = create_recovery_step(w["recover_sec"], 4)
    steps.append(create_repeat_group(w["reps"], [work, rec], step_order=2))
    steps.append(create_cooldown_step(w.get("cooldown_min", 10) * 60, step_order=5))
    total = (w.get("warmup_min", 12) + w.get("cooldown_min", 10)) * 60 + \
        w["reps"] * (w["work_sec"] + w["recover_sec"])
    wk = RunningWorkout(
        workoutName=PREFIX + w["name"],
        estimatedDurationInSecs=int(total),
        workoutSegments=[WorkoutSegment(
            segmentOrder=1,
            sportType={"sportTypeId": 1, "sportTypeKey": "running", "displayOrder": 1},
            workoutSteps=steps,
        )],
        description=w.get("description"),
    )
    return wk.to_dict()


def push(spec_path: str, dry: bool) -> list:
    specs = json.load(open(spec_path))
    out = []
    g = None if dry else login()
    for w in specs:
        body = build_workout(w)
        if dry:
            out.append({"date": w["date"], "name": body["workoutName"], "body": body})
            continue
        made = g.upload_workout(body)
        wid = made.get("workoutId")
        g.schedule_workout(wid, w["date"])
        out.append({"date": w["date"], "name": body["workoutName"], "workoutId": wid})
    return out


def clean(start: str, end: str) -> list:
    g = login()
    removed = []
    items = safe(g.get_scheduled_workouts_by_period, start, end)
    for it in items if isinstance(items, list) else []:
        name = it.get("title") or (it.get("workout") or {}).get("workoutName") or ""
        if name.startswith(PREFIX):
            sid = it.get("scheduledWorkoutId") or it.get("id")
            wid = it.get("workoutId") or (it.get("workout") or {}).get("workoutId")
            if sid:
                safe(g.unschedule_workout, sid)
            if wid:
                safe(g.delete_workout, wid)
            removed.append({"date": it.get("date"), "name": name})
    return removed


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pull")
    p.add_argument("--days", type=int, default=28)
    p.add_argument("--out")
    s = sub.add_parser("push")
    s.add_argument("spec")
    s.add_argument("--dry-run", action="store_true")
    c = sub.add_parser("clean")
    c.add_argument("--start", required=True)
    c.add_argument("--end", required=True)
    sub.add_parser("check")
    a = ap.parse_args()

    if a.cmd == "check":
        g = login()
        print("ok:", g.get_full_name())
        return
    if a.cmd == "pull":
        data = pull(a.days)
        txt = json.dumps(data, indent=1, default=str)
        if a.out:
            open(a.out, "w").write(txt)
            print(f"wrote {a.out}: {len(data['activities'])} activities")
        else:
            print(txt)
    elif a.cmd == "push":
        print(json.dumps(push(a.spec, a.dry_run), indent=1))
    elif a.cmd == "clean":
        print(json.dumps(clean(a.start, a.end), indent=1))


if __name__ == "__main__":
    main()
