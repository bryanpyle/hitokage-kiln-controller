# Home Assistant

The controller can show up in Home Assistant by itself, as a device called
"Hitokage Kiln", through an MQTT broker such as the Mosquitto app. It's off until
you set a broker.

It's one way: the kiln sends its status, and nothing on the broker can start,
stop or change a firing. If the broker or Home Assistant is down, the firing
carries on and the kiln reconnects by itself.

## Setup

Restarting the controller interrupts a firing, so do this while the kiln is idle.

1. Create a login for the kiln in Home Assistant: **Settings > Apps > Mosquitto
   broker > Configuration > Logins**. Use a password you don't use anywhere else.
2. On the Pi, add these lines to the `.env` file next to `docker-compose.deploy.yml`:

        KILN_MQTT_HOST=<address of Home Assistant>
        KILN_MQTT_USERNAME=<the login's name>
        KILN_MQTT_PASSWORD=<its password>
        KILN_URL=http://<address of the Pi>:8081

   `KILN_MQTT_PORT` is optional (default 1883). `KILN_URL` adds a link to the
   kiln's own page. `.env` is ignored by git; keep the password out of `config.py`.
3. Run `docker compose -f docker-compose.deploy.yml up -d`.

In simulation mode the kiln appears as a separate device, "Hitokage Kiln
(simulated)", so test firings never mix with real ones.

## What it sends

The same data as `GET /api/summary` (see [api.md](api.md)): immediately when the
status, segment or a problem changes, otherwise every 10 seconds while firing and
every minute while idle. Segment, progress and estimated end follow the first zone
that is firing, like the web UI.

The **Problem** entity turns on when a firing zone has had no thermocouple reading
for more than 10 seconds, or when a safety check shut a zone off. After a shutoff
it stays on until that zone fires again or the controller restarts. Drift isn't a
problem by itself: use **Largest deviation** and **Schedule delay** for that. A
scheduled firing that didn't start is also a problem, until it's dismissed in the
web UI.

## Alerts

The phone alerts are automations in Home Assistant (**Settings > Automations &
scenes**, named "Alert: Kiln ..."), not part of this repository. Each can be turned
off there without affecting the others.

| Automation | When | Kind |
| --- | --- | --- |
| Firing Scheduled | a firing is scheduled, or its start time changes | normal |
| Firing Started | a firing starts, by hand or on schedule | normal |
| New Segment | the schedule moves to the next segment | normal |
| Firing Ended | a firing finishes or is stopped | normal; time-sensitive if it was cut off |
| Zone Off Target | a zone is 15° or more off for 10 minutes while the schedule holds a temperature | time-sensitive |
| Behind Schedule | the schedule is 30 minutes behind, then 1 hour, then 2 hours | time-sensitive |
| Problem | a lost thermocouple or an emergency shutoff | critical |
| Problem | a scheduled firing didn't start | time-sensitive |
| Offline During Firing | no contact for 2 minutes during a firing | critical |

Critical alerts sound even when the phone is silenced. Zones lag during ramps,
drops and cooling, so Zone Off Target ignores those.

## Live widget

The **Kiln Live Activity** automation shows a firing as a Live Activity on the
iPhone's Lock Screen and Dynamic Island: the segment, the estimated end, the
average temperature and a progress bar. It needs iOS 17.2 or later, Home Assistant
2026.7 or later, and Live Activities allowed for Home Assistant in iOS Settings.

- It starts with the firing and updates at each new segment, when a problem starts
  or clears, and every 3 minutes. Between updates the temperature can trail the
  kiln by a few degrees during a ramp. Each update is a push, and Home Assistant's
  push service limits how many a phone gets a day, so updating more often leaves
  less room for the alerts on a long firing.
- A problem turns it red. After 2 minutes without contact during a firing it shows
  "Offline", and it goes back to normal when the kiln answers.
- Apple ends a Live Activity after 8 hours, so the timer **Kiln live activity
  restart** ends and restarts it every 7.5 hours. It disappears for a few seconds
  then.
- It clears when the firing ends. The Firing Ended alert says how it ended.

The Lock Screen shows two lines of text, so zone temperatures are on the
dashboard, not the widget.

The alerts need Home Assistant, the broker and the phone's connection. They don't
replace the controller's own safety shutoffs or checking on the kiln.

## Removing it

Clear `KILN_MQTT_HOST`, restart the controller while it's idle, then delete the
device in Home Assistant.

## Problems

Check the controller's log:

    docker logs hitokage-kiln 2>&1 | grep mqtt

`Not authorized` means the username or password is wrong.
