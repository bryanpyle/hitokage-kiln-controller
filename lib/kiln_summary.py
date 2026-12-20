"""One summary of the whole kiln, for GET /api/summary and Home Assistant.

Read-only: it looks at the ovens and their watchers and never changes them.
Like the web UI, kiln-wide progress follows the first zone that is firing.
Temperatures are in config.temp_scale and times are Unix epoch seconds.
"""

import threading
import time

from lib.segments import build_segments, segment_index_at

SENSOR_OK_SECONDS = 10  # thermocouple readings older than this are a problem
NAME_CACHE_SECONDS = 60  # finding a profile reads every profile file
ETA_JITTER_SECONDS = 60  # keep the estimated times still until they move this much


class KilnSummary:
    def __init__(self, ovens, watchers, history, get_schedule, find_profile, config, clock=time.time):
        """get_schedule: callable() -> scheduled firing or None.
        find_profile: callable(profile_id) -> saved profile dict or None."""
        self._ovens = ovens
        self._watchers = watchers
        self._history = history
        self._get_schedule = get_schedule
        self._find_profile = find_profile
        self._config = config
        self._clock = clock
        self._lock = threading.Lock()
        self._fired = None  # the Profile object self._details was made from
        self._details = None
        self._estimates = {}
        self._names = {}  # profile id -> (display name, looked up at)

    def build(self):
        with self._lock:
            return self._build()

    def _build(self):
        now = self._clock()
        states = []
        for zone_id, oven in self._ovens.items():
            state = self._watchers[zone_id].latest_state
            if state is not None:
                states.append((oven, state))
        zones = [self._zone(oven, state) for oven, state in states]
        firings = self._history.list(2)
        lead = next(((o, s) for o, s in states if s["state"] != "IDLE"), None)

        problems = [f"{z['name']}: {z['problem']}" for z in zones if z["problem"]]
        schedule = self._get_schedule()
        if schedule and schedule["status"] != "pending":  # missed, skipped or failed, until dismissed
            problems.append(f"Scheduled firing didn't start: {schedule.get('message') or schedule['status']}")
        deviations = [z["deviation"] for z in zones if z["deviation"] is not None]
        wh = sum(s.get("wh") or 0 for _, s in states)
        summary = {
            "timestamp": now,
            "temp_scale": self._config.temp_scale,
            "state": lead[1]["state"].lower() if lead else "idle",
            "problem": "; ".join(problems) or None,
            "temperature": self._mean([z["temperature"] for z in zones]),
            "target": None,
            "max_deviation": max(deviations, key=abs) if deviations else None,
            "catching_up": any(z["catching_up"] for z in zones),
            "schedule_delay": self._schedule_delay(firings) if lead else None,
            "energy_kwh": round(wh / 1000, 3),
            "cost": round(wh / 1000 * self._config.kwh_rate, 2),
            "currency_type": self._config.currency_type,
            "firing": self._firing(*lead, now) if lead else None,
            "last_firing": self._last_firing(firings),
            "next_firing": self._next_firing(),
            "zones": zones,
        }
        if lead:
            summary["target"] = round(lead[1]["target"], 1) if lead[1]["target"] else None
        else:
            self._estimates = {}
        return summary

    @staticmethod
    def _mean(values):
        return round(sum(values) / len(values), 1) if values else None

    def _zone(self, oven, state):
        active = state["state"] != "IDLE"
        # A firing that just started has a target of 0 until the zone's first cycle.
        has_target = bool(active and state["target"])
        sensor_ok = state["sensor_age"] <= SENSOR_OK_SECONDS
        end = oven.last_run_end
        problem = None
        if active and not sensor_ok:
            problem = "no thermocouple reading"
        elif not active and end and end["reason"] == "emergency":
            problem = f"emergency shutoff, {end['detail']}"
        estimate = (state.get("heatwork") or {}).get("estimate") or {}
        return {
            "id": state["zone"],
            "name": state["zone_name"],
            "state": state["state"].lower(),
            "temperature": round(state["temperature"], 1),
            "target": round(state["target"], 1) if has_target else None,
            "deviation": round(state["temperature"] - state["target"], 1) if has_target else None,
            "heating": state["heat"] > 0,
            "heat_rate": round(state["heat_rate"]),
            "catching_up": bool(active and state["catching_up"]),
            "cone": estimate.get("cone"),
            "energy_kwh": round((state.get("wh") or 0) / 1000, 3),
            "sensor_ok": sensor_ok,
            "problem": problem,
        }

    def _firing(self, oven, state, now):
        profile = oven.profile
        if profile is None:  # ended since the watcher's last look
            return None
        details = self._profile_details(profile)
        segments = details["segments"]
        if not segments:
            return None
        runtime, total = state["runtime"], state["totaltime"]
        index = segment_index_at(segments, runtime)
        current = segments[index]
        following = segments[index + 1] if index + 1 < len(segments) else None
        return {
            "profile": profile.name,
            "profile_name": details["name"],
            "category": details["category"],
            "segment": current["name"],
            "segment_number": index + 1,
            "segment_count": len(segments),
            "segment_from": round(current["from"], 1),
            "segment_to": round(current["to"], 1),
            "segment_end": self._estimate("segment", index, now + max(0, current["end"] - runtime)),
            "next_segment": following["name"] if following else None,
            "progress": min(100, round(runtime / total * 100, 1)) if total > 0 else 0,
            "elapsed": round(runtime),
            "remaining": max(0, round(total - runtime)),
            "estimated_end": self._estimate("end", None, now + max(0, total - runtime)),
        }

    def _estimate(self, name, key, value):
        """Estimated times wobble by a second or two on every reading."""
        previous = self._estimates.get(name)
        if previous and previous[0] == key and abs(previous[1] - value) < ETA_JITTER_SECONDS:
            return previous[1]
        self._estimates[name] = (key, round(value))
        return round(value)

    def _profile_details(self, profile):
        """Names for the running schedule, looked up once per firing. Custom
        segment names only apply while the saved profile has the same points."""
        if self._fired is not profile:
            saved = self._find_profile(profile.name) or {}
            same = sorted(saved.get("data", [])) == profile.data
            self._details = {
                "name": saved.get("display_name") or profile.name,
                "category": saved.get("category"),
                "segments": build_segments(
                    profile.data, self._config.temp_scale, saved.get("segment_names") if same else None
                ),
            }
            self._fired = profile
            self._estimates = {}
        return self._details

    def _profile_name(self, profile_id):
        name, looked_up = self._names.get(profile_id, (None, None))
        now = self._clock()
        if looked_up is None or now - looked_up > NAME_CACHE_SECONDS:
            name = (self._find_profile(profile_id) or {}).get("display_name") or profile_id
            self._names[profile_id] = (name, now)
        return name

    @staticmethod
    def _schedule_delay(firings):
        """Minutes the most delayed zone has spent waiting for the kiln to catch up."""
        if not firings or firings[0]["status"] != "running":
            return None
        return round(max(z["catch_up_seconds"] for z in firings[0]["zones"]) / 60)

    def _last_firing(self, firings):
        ended = next((f for f in firings if f["status"] != "running"), None)
        if ended is None:
            return None
        details = [f"{z['name']}: {z['detail']}" for z in ended["zones"] if z["detail"]]
        return {
            "profile": ended["profile"],
            "profile_name": self._profile_name(ended["profile"]),
            "result": ended["status"],
            "detail": "; ".join(details) or None,
            "ended_at": ended["ended_at"],
        }

    def _next_firing(self):
        schedule = self._get_schedule()
        if not schedule or schedule["status"] != "pending":
            return None
        return {
            "profile": schedule["profile"],
            "profile_name": self._profile_name(schedule["profile"]),
            "start_at": schedule["start_at"],
        }
