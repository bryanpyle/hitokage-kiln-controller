"""Publishes the kiln to Home Assistant over MQTT (optional, one way).

Home Assistant finds the kiln by itself through MQTT discovery. The kiln only
sends: the one topic it listens to is Home Assistant's own online/offline
message, so nothing on the broker can start, stop or change a firing.

It runs in its own threads and only reads KilnSummary. A missing broker, a wrong
password or a bug in here is logged and never reaches the ovens.
"""

import json
import logging
import random
import threading
import time

log = logging.getLogger(__name__)

HA_STATUS_TOPIC = "homeassistant/status"
CHECK_SECONDS = 2  # how often to look for a change worth sending at once
FIRING_SECONDS = 10  # otherwise send this often while firing...
IDLE_SECONDS = 60  # ...and while idle
CURRENCY_CODES = {"$": "USD", "€": "EUR", "£": "GBP"}
EXPIRE_SECONDS = 180  # Home Assistant shows "unavailable" after this long without news


def _urgent(summary):
    """The parts that are sent as soon as they change."""
    firing = summary["firing"] or {}
    return (
        summary["state"],
        summary["problem"],
        firing.get("profile"),
        firing.get("segment_number"),
        [(z["state"], z["sensor_ok"]) for z in summary["zones"]],
        summary["last_firing"],
        summary["next_firing"],
    )


def discovery_payload(summary, device_id, device_name, base_topic, url=None):
    """One message that describes the kiln and all its entities."""
    degrees = "°" + summary["temp_scale"].upper()
    components = {}

    def add(key, name, value, platform="sensor", **options):
        components[key] = {
            "platform": platform,
            "unique_id": f"{device_id}_{key}",
            "name": name,
            "value_template": "{{ %s }}" % value,
            "expire_after": EXPIRE_SECONDS,
            **options,
        }

    def flag(key, name, value, **options):
        add(key, name, f"'ON' if {value} else 'OFF'", platform="binary_sensor", **options)

    def temperature(key, name, value):
        add(key, name, value, device_class="temperature", unit_of_measurement=degrees,
            state_class="measurement", suggested_display_precision=0)

    def difference(key, name, value):
        # Whole degrees, so that -0.1 doesn't show as "-0".
        add(key, name, f"({value} | round | int) if {value} is not none else none",
            unit_of_measurement=degrees, state_class="measurement", icon="mdi:thermometer-alert")

    def energy(key, name, value):
        add(key, name, value, device_class="energy", unit_of_measurement="kWh",
            state_class="total_increasing", suggested_display_precision=1)

    def moment(key, name, value):
        add(key, name, f"as_datetime({value}) if {value} else None", device_class="timestamp")

    kiln = "value_json"
    # Jinja gives an undefined value (shown as unknown) for fields of a missing firing.
    firing = "(value_json.firing or {})"
    last = "(value_json.last_firing or {})"
    upcoming = "(value_json.next_firing or {})"

    def text(source, field):
        return f"{source}.get('{field}')"

    add("status", "Status", f"{kiln}.state", device_class="enum",
        options=["idle", "running", "paused"], icon="mdi:kettle-steam")
    flag("problem", "Problem", f"{kiln}.problem", device_class="problem")
    add("problem_detail", "Problem detail", f"({kiln}.problem or 'None reported')[:255]",
        icon="mdi:alert-circle-outline")
    temperature("temperature", "Temperature", f"{kiln}.temperature")
    temperature("target", "Target", f"{kiln}.target")
    difference("deviation", "Largest deviation", f"{kiln}.max_deviation")
    flag("catching_up", "Catching up", f"{kiln}.catching_up", icon="mdi:clock-alert-outline")
    add("schedule_delay", "Schedule delay", f"{kiln}.schedule_delay", device_class="duration",
        unit_of_measurement="min", state_class="measurement")
    energy("energy", "Energy", f"{kiln}.energy_kwh")
    # With a currency code Home Assistant writes "$0.12" instead of "0.12 $".
    currency = CURRENCY_CODES.get(summary["currency_type"])
    money = {"device_class": "monetary"} if currency else {}
    add("cost", "Cost", f"{kiln}.cost", unit_of_measurement=currency or summary["currency_type"],
        suggested_display_precision=2, icon="mdi:cash", **money)

    add("profile", "Profile", text(firing, "profile_name"), icon="mdi:chart-line")
    add("category", "Firing type", text(firing, "category"), icon="mdi:tag")
    add("segment", "Segment", text(firing, "segment"), icon="mdi:stairs")
    add("next_segment", "Next segment", text(firing, "next_segment"), icon="mdi:stairs-up")
    add("step", "Step",
        f"{firing}.segment_number ~ ' of ' ~ {firing}.segment_count if value_json.firing else None",
        icon="mdi:counter")
    temperature("segment_from", "Segment start temperature", text(firing, "segment_from"))
    temperature("segment_to", "Segment end temperature", text(firing, "segment_to"))
    moment("segment_end", "Segment end", text(firing, "segment_end"))
    add("progress", "Progress", text(firing, "progress"), unit_of_measurement="%",
        state_class="measurement", suggested_display_precision=0, icon="mdi:progress-clock")
    moment("estimated_end", "Estimated end", text(firing, "estimated_end"))

    add("last_result", "Last firing result", text(last, "result"), icon="mdi:flag-checkered")
    add("last_profile", "Last firing profile", text(last, "profile_name"), icon="mdi:history")
    add("last_detail", "Last firing detail", f"({text(last, 'detail')} or 'None')[:255]",
        icon="mdi:text")
    moment("last_ended", "Last firing ended", text(last, "ended_at"))
    moment("next_start", "Next firing", text(upcoming, "start_at"))
    add("next_profile", "Next firing profile", text(upcoming, "profile_name"), icon="mdi:calendar-clock")

    for index, zone in enumerate(summary["zones"]):
        key = f"zone{zone['id'] + 1}"
        value = f"value_json.zones[{index}]"
        name = zone["name"]
        temperature(f"{key}_temperature", f"{name} temperature", f"{value}.temperature")
        temperature(f"{key}_target", f"{name} target", f"{value}.target")
        difference(f"{key}_deviation", f"{name} deviation", f"{value}.deviation")
        flag(f"{key}_heating", f"{name} heating", f"{value}.heating", icon="mdi:fire")
        add(f"{key}_heat_rate", f"{name} heat rate", f"{value}.heat_rate",
            unit_of_measurement=f"{degrees}/h", state_class="measurement", icon="mdi:trending-up")
        add(f"{key}_cone", f"{name} estimated cone", f"{value}.cone", icon="mdi:cone")
        energy(f"{key}_energy", f"{name} energy", f"{value}.energy_kwh")
        flag(f"{key}_thermocouple", f"{name} thermocouple", f"not {value}.sensor_ok",
             device_class="problem")

    device = {"identifiers": [device_id], "name": device_name, "manufacturer": "Hitokage",
              "model": "Kiln Controller"}
    if url:
        device["configuration_url"] = url
    return {
        "device": device,
        "origin": {"name": "hitokage-kiln-controller"},
        "state_topic": f"{base_topic}/state",
        "availability_topic": f"{base_topic}/availability",
        "components": components,
    }


class MqttPublisher:
    def __init__(self, get_summary, zone_count, host, port=1883, username=None, password=None,
                 device_id="hitokage_kiln", device_name="Hitokage Kiln", url=None):
        self._get_summary = get_summary
        self._zone_count = zone_count
        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._device_id = device_id
        self._device_name = device_name
        self._url = url
        self._base = device_id
        self._client = None
        self._thread = None
        self._announce = threading.Event()  # (re)send the description of the kiln
        self._stop = threading.Event()
        self._last_error = None

    def start(self):
        """Connects in the background, and keeps trying if the broker is away."""
        import paho.mqtt.client as mqtt

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self._device_id)
        if self._username:
            client.username_pw_set(self._username, self._password)
        client.will_set(f"{self._base}/availability", "offline", qos=1, retain=True)
        client.reconnect_delay_set(min_delay=1, max_delay=60)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        self._client = client
        client.connect_async(self._host, self._port, keepalive=30)
        client.loop_start()
        self._thread = threading.Thread(target=self._loop, name="mqtt-publisher", daemon=True)
        self._thread.start()
        log.info("mqtt: publishing '%s' to %s:%d", self._device_id, self._host, self._port)

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
        if self._client:
            if self._client.is_connected():
                sent = self._client.publish(f"{self._base}/availability", "offline", qos=1, retain=True)
                try:
                    sent.wait_for_publish(timeout=2)
                except Exception:
                    pass
            self._client.disconnect()
            self._client.loop_stop()

    # ── called by the MQTT client's thread ───────────────────────────────────

    def _on_connect(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            if str(reason) != self._last_error:
                log.error("mqtt: the broker refused the connection: %s", reason)
            self._last_error = str(reason)
            return
        self._last_error = None
        log.info("mqtt: connected")
        client.subscribe(HA_STATUS_TOPIC, qos=1)
        self._announce.set()

    def _on_disconnect(self, client, userdata, flags, reason, properties):
        if not self._stop.is_set() and self._last_error is None:
            log.warning("mqtt: disconnected (%s), will reconnect", reason)

    def _on_message(self, client, userdata, message):
        # Home Assistant (re)started and needs the description again. The short
        # random wait keeps every device from answering at the same moment.
        if message.topic == HA_STATUS_TOPIC and message.payload == b"online" and not message.retain:
            timer = threading.Timer(random.uniform(0.5, 3), self._announce.set)
            timer.daemon = True
            timer.start()

    # ── publisher thread ─────────────────────────────────────────────────────

    def _loop(self):
        sent_at, sent = 0.0, None
        while not self._stop.wait(CHECK_SECONDS):
            try:
                if not self._client.is_connected():
                    continue
                summary = self._get_summary()
                if len(summary["zones"]) < self._zone_count:
                    continue  # still starting up
                announced = self._announce.is_set()
                if announced:
                    self._announce.clear()
                    self._send_description(summary)
                interval = IDLE_SECONDS if summary["state"] == "idle" else FIRING_SECONDS
                urgent = _urgent(summary)
                if announced or urgent != sent or time.monotonic() - sent_at >= interval:
                    self._client.publish(
                        f"{self._base}/state", json.dumps(summary), qos=1, retain=True
                    )
                    sent_at, sent = time.monotonic(), urgent
            except Exception:
                log.exception("mqtt: could not publish")

    def _send_description(self, summary):
        payload = discovery_payload(summary, self._device_id, self._device_name, self._base, self._url)
        self._client.publish(
            f"homeassistant/device/{self._device_id}/config", json.dumps(payload), qos=1
        )
        self._client.publish(f"{self._base}/availability", "online", qos=1, retain=True)
