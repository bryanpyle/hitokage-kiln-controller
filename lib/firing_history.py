"""Persistent history of past firings.

One record per firing, stored newest-last in a JSON file in KILN_STATE_DIR so
it survives container updates (``make deploy-reset`` only clears
``state-zone*.json``). Each record keeps a copy of the profile's points as
they were when the firing ran, so editing or deleting the profile later
doesn't change history.

Zones are started individually, so zone runs of the same profile that start
within GROUP_WINDOW_SECONDS of each other are grouped into one firing.

Zone run statuses:
    running      in progress
    completed    reached the end of the profile
    stopped      stopped by the user (or a failed multi-zone start)
    emergency    aborted by a safety check (see ``detail``)
    interrupted  controller stopped mid-firing (power loss, reboot, update);
                 reopened if the automatic restart resumes the firing
"""

import copy
import json
import logging
import os
import threading
import time
import uuid

log = logging.getLogger(__name__)

GROUP_WINDOW_SECONDS = 5 * 60
SAMPLE_PERSIST_SECONDS = 60
MAX_RECORDS = 200


class FiringHistory:
    def __init__(
        self,
        state_file,
        temp_scale="f",
        kwh_rate=0.0,
        currency_type="$",
        max_records=MAX_RECORDS,
        clock=time.time,
    ):
        self._state_file = state_file
        self._temp_scale = temp_scale
        self._kwh_rate = kwh_rate
        self._currency_type = currency_type
        self._max_records = max_records
        self._clock = clock
        self._lock = threading.Lock()
        self._open = {}  # zone_id -> (record, zone entry) for zones currently firing
        self._last_save = 0.0
        self._records = self._load()
        self._mark_interrupted()

    # ── events from OvenWatcher ──────────────────────────────────────────────

    def zone_started(self, zone_id, zone_name, profile_name, profile_data, start_minute=0, trigger="manual"):
        """Record that a zone started (or, with trigger="restart", resumed) a
        firing. Returns the firing id."""
        with self._lock:
            now = self._clock()
            if zone_id in self._open:
                self._end_zone(zone_id, "stopped", "replaced by a new firing", None, now)

            if trigger == "restart":
                found = self._find_resumable(zone_id, profile_name)
                if found:
                    record, zone = found
                    zone.update(status="running", detail=None, ended_at=None)
                    zone["events"].append({
                        "at": now,
                        "event": "Resumed by automatic restart at minute %d" % round(start_minute),
                    })
                    self._open[zone_id] = (record, zone)
                    self._summarize(record)
                    self._save(now)
                    return record["id"]

            record = self._find_group(zone_id, profile_name, now)
            if record is None:
                record = {
                    "id": uuid.uuid4().hex,
                    "profile": profile_name,
                    "profile_data": [list(p) for p in profile_data],
                    "temp_scale": self._temp_scale,
                    "kwh_rate": self._kwh_rate,
                    "currency_type": self._currency_type,
                    "trigger": trigger,
                    "started_at": now,
                    "ended_at": None,
                    "status": "running",
                    "zones": [],
                }
                self._records.append(record)
                del self._records[:-self._max_records]

            zone = {
                "zone": zone_id,
                "name": zone_name,
                "status": "running",
                "detail": None,
                "started_at": now,
                "ended_at": None,
                "updated_at": now,
                "start_minute": round(start_minute, 1),
                "runtime": 0,
                "peak_temp": None,
                "catch_up_seconds": 0.0,
                "wh": 0.0,
                "heatwork": None,
                "events": [],
            }
            if trigger == "restart":
                zone["events"].append({"at": now, "event": "Started by automatic restart (no matching record to resume)"})
            record["zones"].append(zone)
            record["zones"].sort(key=lambda z: z["zone"])
            self._open[zone_id] = (record, zone)
            self._summarize(record)
            self._save(now)
            log.info("history: zone %d started '%s' (firing %s)", zone_id, profile_name, record["id"])
            return record["id"]

    def zone_sample(self, zone_id, temperature, catch_up_seconds=0.0, runtime=None, wh=None):
        """Update a running zone with one controller tick. Persisted at most
        every SAMPLE_PERSIST_SECONDS to limit SD-card writes."""
        with self._lock:
            entry = self._open.get(zone_id)
            if entry is None:
                return
            _, zone = entry
            now = self._clock()
            if zone["peak_temp"] is None or temperature > zone["peak_temp"]:
                zone["peak_temp"] = round(temperature, 1)
            zone["catch_up_seconds"] += catch_up_seconds
            if runtime is not None:
                zone["runtime"] = runtime
            if wh is not None:
                zone["wh"] = wh
            zone["updated_at"] = now
            if now - self._last_save >= SAMPLE_PERSIST_SECONDS:
                self._save(now)

    def zone_ended(self, zone_id, status, detail=None, totals=None):
        """Record that a zone's firing ended. `totals` may carry the final
        runtime and wh captured by the oven before it reset."""
        with self._lock:
            if zone_id not in self._open:
                return
            now = self._clock()
            self._end_zone(zone_id, status, detail, totals, now)
            self._save(now)

    def zone_heatwork(self, firing_id, zone_id, heatwork):
        """Keep a zone's heatwork estimate current. Continues after the
        firing ends, until the estimate is complete (cooling finished)."""
        if not heatwork:
            return
        estimate = heatwork.get("estimate") or {}
        summary = {
            "cone": estimate.get("cone"),
            "rank": estimate.get("rank"),
            "phase": heatwork.get("phase"),
            "outside_chart": bool(heatwork.get("outside_chart")),
        }
        with self._lock:
            zone = self._zone(firing_id, zone_id)
            if zone is None or zone["heatwork"] == summary:
                return
            # The cone or phase changing is worth saving; the rank alone is noise.
            old = zone["heatwork"] or {}
            zone["heatwork"] = summary
            if (old.get("cone"), old.get("phase"), old.get("outside_chart")) != (
                summary["cone"], summary["phase"], summary["outside_chart"]
            ):
                self._save(self._clock())

    # ── queries ──────────────────────────────────────────────────────────────

    def list(self, limit=50):
        """Newest first."""
        with self._lock:
            return copy.deepcopy(self._records[::-1][:limit])

    # ── internals (call with the lock held) ──────────────────────────────────

    def _end_zone(self, zone_id, status, detail, totals, now):
        record, zone = self._open.pop(zone_id)
        zone.update(status=status, detail=detail, ended_at=now, updated_at=now)
        if totals:
            for key in ("runtime", "wh"):
                if totals.get(key) is not None:
                    zone[key] = totals[key]
        self._summarize(record)
        log.info(
            "history: zone %d %s '%s'%s; peak %s°%s, catching up %d min, %.0f Wh",
            zone_id, status, record["profile"], " (%s)" % detail if detail else "",
            zone["peak_temp"], self._temp_scale.upper(), zone["catch_up_seconds"] / 60, zone["wh"],
        )

    def _find_group(self, zone_id, profile_name, now):
        for record in reversed(self._records):
            if now - record["started_at"] > GROUP_WINDOW_SECONDS:
                return None
            if record["profile"] == profile_name and all(z["zone"] != zone_id for z in record["zones"]):
                return record
        return None

    def _find_resumable(self, zone_id, profile_name):
        for record in reversed(self._records):
            if record["profile"] != profile_name:
                continue
            for zone in record["zones"]:
                if zone["zone"] == zone_id and zone["status"] in ("interrupted", "running"):
                    return record, zone
            return None  # only resume the most recent firing of this profile
        return None

    def _zone(self, firing_id, zone_id):
        for record in reversed(self._records):
            if record["id"] == firing_id:
                return next((z for z in record["zones"] if z["zone"] == zone_id), None)
        return None

    @staticmethod
    def _summarize(record):
        statuses = [z["status"] for z in record["zones"]]
        if "running" in statuses:
            record["status"] = "running"
            record["ended_at"] = None
            return
        if "emergency" in statuses:
            record["status"] = "emergency"
        elif "interrupted" in statuses:
            record["status"] = "interrupted"
        elif all(s == "completed" for s in statuses):
            record["status"] = "completed"
        else:
            record["status"] = "stopped"
        record["ended_at"] = max(z["ended_at"] or 0 for z in record["zones"]) or None

    def _mark_interrupted(self):
        """Zones still 'running' on disk were cut off when the controller
        stopped; the last persisted update is the best guess at when."""
        changed = False
        for record in self._records:
            for zone in record["zones"]:
                if zone["status"] == "running":
                    zone.update(
                        status="interrupted",
                        detail="controller stopped during the firing",
                        ended_at=zone.get("updated_at"),
                    )
                    changed = True
            if changed:
                self._summarize(record)
        if changed:
            self._save(self._clock())

    def _load(self):
        try:
            with open(self._state_file, encoding="utf-8") as f:
                data = json.load(f)
            return data.get("firings", [])
        except FileNotFoundError:
            return []
        except Exception as exc:
            # Keep the unreadable file for inspection rather than overwriting it.
            backup = "%s.bad-%d" % (self._state_file, int(time.time()))
            log.error("could not read firing history %s (%s); moved to %s", self._state_file, exc, backup)
            try:
                os.replace(self._state_file, backup)
            except OSError:
                pass
            return []

    def _save(self, now):
        self._last_save = now
        try:
            tmp = self._state_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"firings": self._records}, f, indent=1)
            os.replace(tmp, self._state_file)
        except Exception as exc:
            log.error("could not write firing history %s: %s", self._state_file, exc)
