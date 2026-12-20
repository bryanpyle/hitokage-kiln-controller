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
problem by itself: use **Largest deviation** and **Schedule delay** for that.

## Removing it

Clear `KILN_MQTT_HOST`, restart the controller while it's idle, then delete the
device in Home Assistant.

## Problems

Check the controller's log:

    docker logs hitokage-kiln 2>&1 | grep mqtt

`Not authorized` means the username or password is wrong.
