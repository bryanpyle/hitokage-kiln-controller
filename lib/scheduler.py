"""Delayed-start ("scheduled") firings.

Holds at most one scheduled firing. The start time is stored as an absolute
UTC epoch timestamp, so the controller's own timezone never matters: the web
UI converts the user's local wall-clock time before sending it.

The schedule is persisted to disk so it survives a controller restart. If
the controller was offline when the start time passed and comes back more
than ``late_window_seconds`` late, the firing is *not* started - an
unattended kiln switching on hours after it was expected is a hazard - and the
schedule is marked ``missed`` so the UI can tell the user.

Lifecycle of a schedule record:

    pending  ->  (started: record cleared)
             ->  missed   controller offline past the late window
             ->  skipped  kiln was not idle at start time
             ->  failed   profile missing or start raised

Non-pending records stay until dismissed (``cancel``) or replaced.
"""

import json
import logging
import os
import threading
import time
import uuid

log = logging.getLogger(__name__)

PENDING = "pending"
MISSED = "missed"
SKIPPED = "skipped"
FAILED = "failed"


class FiringScheduler:
    def __init__(
        self,
        state_file,
        start_firing,
        kiln_is_idle,
        late_window_seconds=15 * 60,
        poll_interval=1.0,
        clock=time.time,
    ):
        """
        state_file:     JSON file the schedule is persisted to.
        start_firing:   callable(profile_name, startat_minutes) that starts the
                        firing on every zone; raises on failure.
        kiln_is_idle:   callable() -> bool, True when every zone is IDLE.
        """
        self._state_file = state_file
        self._start_firing = start_firing
        self._kiln_is_idle = kiln_is_idle
        self._late_window = late_window_seconds
        self._poll_interval = poll_interval
        self._clock = clock
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._schedule = self._load()

    # ── public API ────────────────────────────────────────────────────────────

    def get(self):
        with self._lock:
            return dict(self._schedule) if self._schedule else None

    def schedule(self, profile, start_at, startat=0):
        """Schedule `profile` to start at epoch `start_at`. Replaces any
        existing schedule. Raises ValueError if start_at is not in the future."""
        now = self._clock()
        if start_at <= now:
            raise ValueError("Start time must be in the future")
        record = {
            "id": uuid.uuid4().hex,
            "profile": profile,
            "start_at": float(start_at),
            "startat": int(startat or 0),
            "created_at": now,
            "status": PENDING,
            "message": None,
        }
        with self._lock:
            self._schedule = record
            self._save()
        log.info(
            "scheduled firing of '%s' at %s (epoch %.0f)",
            profile, time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime(start_at)), start_at,
        )
        return dict(record)

    def cancel(self):
        """Cancel a pending schedule or dismiss a finished one.
        Returns True if there was anything to clear."""
        with self._lock:
            had = self._schedule is not None
            if had:
                log.info("schedule cleared (status was %s)", self._schedule["status"])
            self._schedule = None
            self._save()
        return had

    def tick(self):
        """Start the scheduled firing if it is due. Called by the background
        thread; exposed for tests."""
        with self._lock:
            s = self._schedule
            if not s or s["status"] != PENDING:
                return
            now = self._clock()
            if now < s["start_at"]:
                return

            late = now - s["start_at"]
            if late > self._late_window:
                self._finish(
                    MISSED,
                    "Controller was offline at the scheduled start time "
                    "(%d min late); firing was not started." % round(late / 60),
                )
                return
            if not self._kiln_is_idle():
                self._finish(SKIPPED, "Kiln was already running at the scheduled start time.")
                return
            try:
                self._start_firing(s["profile"], s["startat"])
            except Exception as exc:
                log.error("scheduled firing of '%s' failed to start: %s", s["profile"], exc, exc_info=True)
                self._finish(FAILED, "Failed to start firing: %s" % exc)
                return

            log.info("scheduled firing of '%s' started", s["profile"])
            self._schedule = None
            self._save()

    def start(self):
        self._thread = threading.Thread(target=self._loop, name="firing-scheduler", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    # ── internals ─────────────────────────────────────────────────────────────

    def _loop(self):
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception as exc:
                log.error("scheduler tick failed: %s", exc, exc_info=True)
            self._stop.wait(self._poll_interval)

    def _finish(self, status, message):
        """Must be called with the lock held."""
        log.warning("scheduled firing of '%s' %s: %s", self._schedule["profile"], status, message)
        self._schedule = dict(self._schedule, status=status, message=message, finished_at=self._clock())
        self._save()

    def _load(self):
        try:
            with open(self._state_file, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return None
        except Exception as exc:
            log.error("could not read schedule file %s: %s", self._state_file, exc)
            return None
        if data:
            log.info("loaded %s schedule for '%s' from %s", data.get("status"), data.get("profile"), self._state_file)
        return data or None

    def _save(self):
        """Atomically write the schedule (or remove the file if none).
        Must be called with the lock held."""
        try:
            if self._schedule is None:
                if os.path.exists(self._state_file):
                    os.remove(self._state_file)
                return
            tmp = self._state_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._schedule, f, indent=2)
            os.replace(tmp, self._state_file)
        except Exception as exc:
            log.error("could not write schedule file %s: %s", self._state_file, exc)
