# Weekly training plan job (runs every Sunday)

This is the runbook the Sunday scheduled task follows. The rules for *what* to
plan live in the Claude Doc "Weekly training plan rules"
(https://claude.ai/artifact/6JH3sGHdFLpw7fZXiNNsJE). Read it fresh every run:
Mike edits it.

## 1. Pull data

```
pip install -q 'garminconnect[workout]'
export GARMIN_TOKEN_FILE=/mnt/project-files/.garmin/tokens.json
python3 training/garmin_sync.py check
python3 training/garmin_sync.py pull --days 28 --out /tmp/garmin.json
```

- Auth: Garmin replaces the login every time it's refreshed, so the script keeps the
  newest one in `GARMIN_TOKEN_FILE` (Mike approved this private project folder on
  Dec 20) and falls back to the `GARMINTOKENS_B64` environment variable, a separate
  cloud-only login Mike made on his Mac. Never copy the Mac MCP's token: they'd share
  one login and kill each other. If `check` fails with a
  login or token error, stop and tell Mike the Garmin token needs refreshing
  (he re-runs the one-line login command on his Mac and replaces the variable).
  Don't plan from stale data.
- If `GARMINTOKENS_B64` is missing from this session (the variable only loads when a
  session starts fresh), create a one-off scheduled task with a fresh session that
  downloads garmin_sync.py from this branch, runs `check` and `pull`, and sends the
  JSON back to this session with send_message.
- Keep the pulled JSON in /tmp. Don't commit raw health data.

## 2. Review the week

Compare last week's plan (`training/plans/<last Monday>.md`) with what was
actually done. Note mileage, the share of easy time (HR zones 1-2), the long
run, strength sessions, tennis, recovery trends (sleep, HRV status, readiness,
resting HR), and anything missed.

## 3. Write next week's plan (Mon-Sun)

Apply the rules doc. Save it as `training/plans/<next Monday>.md`: one line per
day with the session, its duration, and its targets. Commit it.

## 4. Publish (automatic after the first plan was approved)

Google Calendar (Mike's personal/primary calendar):
- First delete the events this job made earlier for the same Mon-Sun. Those
  are events whose description contains the tag `#weekly-plan`. Never touch
  any other event.
- Read the week's calendar. Avoid conflicts.
- One event per session. Start at 6:30 AM America/New_York (the next free
  morning slot if that's busy). Length = session length. Title example:
  "Easy run 4 mi". Description: targets, HR cap, the full exercise list for
  strength/ankle/core sessions, then `#weekly-plan`.

Garmin watch (interval/hill sessions only):
```
python3 training/garmin_sync.py clean --start <Mon> --end <Sun>
python3 training/garmin_sync.py push /tmp/intervals.json
```
`intervals.json` is a list of
`{name, date, warmup_min, reps, work_sec, work_hr:[lo,hi], recover_sec, cooldown_min, description}`.
`clean` only removes workouts whose name starts with "Plan · ".

## 5. Report

Post in the project thread: a 3-4 line summary of last week, then next week's
plan by day, and anything Mike needs to know (a token problem, a recovery red
flag, pain to check on).
