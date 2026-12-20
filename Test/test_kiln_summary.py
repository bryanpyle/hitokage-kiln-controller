import json
from types import SimpleNamespace

import pytest

from lib.kiln_summary import KilnSummary
from lib.oven import Profile

DATA = [[0, 70], [3600, 1000], [7200, 1000], [10800, 300]]
SAVED = {"name": "p", "display_name": "My Glaze", "category": "glaze", "data": DATA,
         "segment_names": [None, "Melt", None]}


def state(zone, **changes):
    return {
        "zone": zone, "zone_name": f"Zone {zone + 1}", "state": "RUNNING", "temperature": 900.04,
        "target": 905.0, "heat": 1.0, "heat_rate": 812.6, "wh": 1500.0, "runtime": 4000.0,
        "totaltime": 10800, "catching_up": False, "sensor_age": 0.2, **changes,
    }


class Kiln:
    def __init__(self):
        profile = Profile(json.dumps(SAVED))
        self.now = 1_000_000.0
        self.saved = {"p": dict(SAVED)}
        self.ovens = {z: SimpleNamespace(profile=profile, last_run_end=None) for z in range(2)}
        self.watchers = {z: SimpleNamespace(latest_state=state(z)) for z in range(2)}
        self.firings = [{"status": "running", "profile": "p", "ended_at": None, "zones": [
            {"name": "Zone 1", "detail": None, "catch_up_seconds": 60},
            {"name": "Zone 2", "detail": None, "catch_up_seconds": 1500}]}]
        self.schedule = None
        self.summary = KilnSummary(
            self.ovens, self.watchers, SimpleNamespace(list=lambda n: self.firings[:n]),
            lambda: self.schedule, self.saved.get,
            SimpleNamespace(temp_scale="f", kwh_rate=0.5, currency_type="$"), clock=lambda: self.now)

    def idle(self, zone):
        self.ovens[zone].profile = None
        self.watchers[zone].latest_state = state(zone, state="IDLE", target=0, heat=0, runtime=0, totaltime=0, wh=0)


@pytest.fixture
def kiln():
    return Kiln()


def test_running(kiln):
    s = kiln.summary.build()
    assert (s["state"], s["temperature"], s["target"], s["max_deviation"]) == ("running", 900.0, 905.0, -5.0)
    assert (s["energy_kwh"], s["cost"], s["schedule_delay"], s["problem"]) == (3.0, 1.5, 25, None)
    f = s["firing"]
    assert (f["profile_name"], f["category"]) == ("My Glaze", "glaze")
    assert (f["segment"], f["segment_number"], f["segment_count"], f["next_segment"]) == ("Melt", 2, 3, "Drop")
    assert f["progress"] == 37.0
    assert f["segment_end"] == kiln.now + 3200
    assert f["estimated_end"] == kiln.now + 6800
    json.dumps(s)


def test_custom_names_are_dropped_when_the_saved_points_differ(kiln):
    kiln.saved["p"]["data"] = DATA[:3] + [[10800, 310]]
    assert kiln.summary.build()["firing"]["segment"] == "Soak"


def test_deleted_profile(kiln):
    kiln.saved.clear()
    f = kiln.summary.build()["firing"]
    assert (f["profile_name"], f["category"], f["segment"]) == ("p", None, "Soak")


def test_estimated_end_holds_still_until_it_really_moves(kiln):
    first = kiln.summary.build()["firing"]["estimated_end"]
    kiln.now += 30
    assert kiln.summary.build()["firing"]["estimated_end"] == first
    kiln.now += 40
    assert kiln.summary.build()["firing"]["estimated_end"] == first + 70


def test_idle(kiln):
    for z in range(2):
        kiln.idle(z)
    kiln.firings[0].update(status="completed", ended_at=5.0)
    kiln.schedule = {"status": "pending", "profile": "p", "start_at": 9.0}
    s = kiln.summary.build()
    assert (s["state"], s["firing"], s["target"], s["max_deviation"], s["schedule_delay"]) == ("idle", None, None, None, None)
    assert s["last_firing"] == {"profile": "p", "profile_name": "My Glaze", "result": "completed",
                                "detail": None, "ended_at": 5.0}
    assert s["next_firing"] == {"profile": "p", "profile_name": "My Glaze", "start_at": 9.0}


def test_one_zone_shut_off_while_the_rest_keep_firing(kiln):
    kiln.idle(0)
    kiln.ovens[0].last_run_end = {"reason": "emergency", "detail": "too many thermocouple errors"}
    s = kiln.summary.build()
    assert s["state"] == "running"
    assert s["problem"] == "Zone 1: emergency shutoff, too many thermocouple errors"
    assert s["firing"]["segment"] == "Melt"


def test_lost_thermocouple_is_a_problem_before_the_shutoff(kiln):
    kiln.watchers[1].latest_state["sensor_age"] = 20
    s = kiln.summary.build()
    assert s["problem"] == "Zone 2: no thermocouple reading"
    assert [z["sensor_ok"] for z in s["zones"]] == [True, False]


def test_starting_up(kiln):
    for w in kiln.watchers.values():
        w.latest_state = None
    s = kiln.summary.build()
    assert (s["state"], s["zones"], s["temperature"]) == ("idle", [], None)


def test_no_false_deviation_before_the_first_target(kiln):
    for w in kiln.watchers.values():
        w.latest_state.update(target=0, runtime=0)
    s = kiln.summary.build()
    assert (s["state"], s["target"], s["max_deviation"]) == ("running", None, None)
    assert [(z["target"], z["deviation"]) for z in s["zones"]] == [(None, None)] * 2


def test_scheduled_firing_that_did_not_start_is_a_problem(kiln):
    kiln.schedule = {"status": "pending", "profile": "p", "start_at": 9.0}
    assert kiln.summary.build()["problem"] is None
    kiln.schedule = {"status": "skipped", "profile": "p", "start_at": 9.0, "message": "Kiln was already running."}
    s = kiln.summary.build()
    assert s["problem"] == "Scheduled firing didn't start: Kiln was already running."
    assert s["next_firing"] is None
