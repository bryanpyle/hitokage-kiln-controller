Scheduling a Kiln Run
=====================

Our lives are busy. Sometimes you'll want your kiln to start at a scheduled time.

## From the web UI

1. On the dashboard, pick a **Firing Profile** (and optionally a **Start at (min)** offset to skip the beginning of the profile).
2. Click **Schedule**, choose the date and time, and confirm.

The time you pick is in your browser's local time zone; it is converted to an absolute
time before being sent, so it doesn't matter what time zone the Raspberry Pi or Docker
container is set to. The dialog also shows the estimated finish time.

While a firing is scheduled, a banner on the dashboard shows the profile, start time and a
countdown, with a **Cancel** button. Only one firing can be scheduled at a time, and it
starts on all zones, just like **Run**.

### Safety behaviour

* **The schedule survives a reboot.** It's saved as `scheduled-firing.json` in `KILN_STATE_DIR`
  (next to the automatic-restart state files).
* **A schedule missed while the controller was down is not started late.** If the controller
  was down at the start time and comes back more than `scheduled_start_late_window` minutes
  (default 15, in `config.py`) after it, the firing is not started. The banner shows it as missed.
* **The firing is skipped if the kiln is busy.** If the kiln is already running or paused at
  the start time, the scheduled firing is skipped and the banner says so.

Make sure the Raspberry Pi's clock is correct (it normally syncs via NTP):

    date

## From the API

Schedule a firing. `start_at` is a Unix timestamp or an ISO-8601 time **with** a UTC offset:

    curl -d '{"profile":"cone-05-long-bisque", "start_at":"2026-12-04T05:00:00-08:00"}' -H "Content-Type: application/json" -X POST http://0.0.0.0:8081/api/schedule

Skip the first two hours (120 minutes) of the profile:

    curl -d '{"profile":"cone-05-long-bisque", "start_at":"2026-12-04T05:00:00-08:00", "startat":120}' -H "Content-Type: application/json" -X POST http://0.0.0.0:8081/api/schedule

Show the current schedule (`{"schedule": null}` when there is none):

    curl http://0.0.0.0:8081/api/schedule

Cancel a pending schedule (or dismiss a missed/skipped one):

    curl -X DELETE http://0.0.0.0:8081/api/schedule
