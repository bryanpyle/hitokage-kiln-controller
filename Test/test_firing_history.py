import json

import pytest

from lib import firing_history
from lib.firing_history import FiringHistory

PROFILE = [[0, 65], [3600, 1000], [7200, 1888], [7800, 1888]]


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def env(tmp_path):
    clock = Clock()
    path = tmp_path / "firing-history.json"

    def make(**kw):
        return FiringHistory(str(path), temp_scale="f", kwh_rate=0.15, clock=clock, **kw)

    return clock, path, make


def start_all(h, zones=(0, 1, 2), profile="cone-05", trigger="manual"):
    return [h.zone_started(z, "Zone %d" % (z + 1), profile, PROFILE, trigger=trigger) for z in zones]


def test_zones_started_together_are_one_firing(env):
    clock, path, make = env
    h = make()
    ids = start_all(h, trigger="scheduled")
    assert len(set(ids)) == 1

    [rec] = h.list()
    assert rec["profile"] == "cone-05"
    assert rec["profile_data"] == PROFILE
    assert rec["trigger"] == "scheduled"
    assert rec["status"] == "running"
    assert [z["zone"] for z in rec["zones"]] == [0, 1, 2]
    assert json.loads(path.read_text())["firings"][0]["id"] == ids[0]


def test_records_peak_catch_up_and_completion(env):
    clock, _, make = env
    h = make()
    start_all(h, zones=(0, 1))
    for temp in (1500, 1890.4, 1880):
        clock.t += 2
        h.zone_sample(0, temp, catch_up_seconds=2, runtime=100, wh=50)
        h.zone_sample(1, temp - 10)
    clock.t += 2
    h.zone_ended(0, "completed", None, {"runtime": 7800, "wh": 9000})
    assert h.list()[0]["status"] == "running"  # zone 1 still going
    h.zone_ended(1, "completed")

    rec = h.list()[0]
    z0, z1 = rec["zones"]
    assert rec["status"] == "completed"
    assert rec["ended_at"] == clock.t
    assert z0["peak_temp"] == 1890.4
    assert z0["catch_up_seconds"] == 6
    assert (z0["runtime"], z0["wh"]) == (7800, 9000)
    assert z1["peak_temp"] == 1880.4


def test_any_emergency_marks_the_firing(env):
    _, _, make = env
    h = make()
    start_all(h, zones=(0, 1))
    h.zone_ended(0, "completed")
    h.zone_ended(1, "emergency", "too many thermocouple errors")
    rec = h.list()[0]
    assert rec["status"] == "emergency"
    assert rec["zones"][1]["detail"] == "too many thermocouple errors"


def test_later_or_different_firings_are_separate(env):
    clock, _, make = env
    h = make()
    start_all(h, zones=(0,))
    h.zone_ended(0, "stopped")
    start_all(h, zones=(0,))  # same zone again -> new firing
    clock.t += firing_history.GROUP_WINDOW_SECONDS + 1
    start_all(h, zones=(1,))  # too late to join
    start_all(h, zones=(2,), profile="cone-6")
    assert [r["profile"] for r in h.list()] == ["cone-6", "cone-05", "cone-05", "cone-05"]


def test_restart_mid_firing_is_interrupted_then_resumed(env):
    clock, _, make = env
    h = make()
    start_all(h, zones=(0, 1))
    clock.t += 120
    h.zone_sample(0, 1200)
    h.zone_sample(1, 1190)
    h._save(clock.t)  # what the periodic save would have written
    last_update = clock.t

    # Controller dies; on reload the open zones are marked interrupted.
    clock.t += 300
    h = make()
    rec = h.list()[0]
    assert rec["status"] == "interrupted"
    assert rec["ended_at"] == last_update

    # Automatic restart resumes zone 0 into the same record.
    fid = h.zone_started(0, "Zone 1", "cone-05", PROFILE, start_minute=2, trigger="restart")
    rec = h.list()[0]
    assert fid == rec["id"]
    assert rec["status"] == "running"
    assert rec["zones"][0]["events"][0]["event"] == "Resumed by automatic restart at minute 2"
    assert rec["zones"][0]["peak_temp"] == 1200  # earlier data kept
    h.zone_ended(0, "completed")
    assert h.list()[0]["status"] == "interrupted"  # zone 1 never came back


def test_heatwork_estimate_updates_after_firing_ends(env):
    _, _, make = env
    h = make()
    [fid] = start_all(h, zones=(0,))
    h.zone_ended(0, "completed")
    h.zone_heatwork(fid, 0, {"phase": "cooling", "estimate": {"cone": "05", "rank": 18.2}, "outside_chart": False})
    h.zone_heatwork(fid, 0, {"phase": "complete", "estimate": {"cone": "05½", "rank": 17.6}, "outside_chart": False})
    hw = h.list()[0]["zones"][0]["heatwork"]
    assert (hw["cone"], hw["phase"]) == ("05½", "complete")
    assert make().list()[0]["zones"][0]["heatwork"]["cone"] == "05½"  # persisted


def test_keeps_newest_records_only(env):
    clock, _, make = env
    h = make(max_records=3)
    for i in range(5):
        clock.t += firing_history.GROUP_WINDOW_SECONDS + 1
        h.zone_started(0, "Zone 1", "p%d" % i, PROFILE)
        h.zone_ended(0, "completed")
    assert [r["profile"] for r in h.list()] == ["p4", "p3", "p2"]


def test_unreadable_file_is_set_aside_not_overwritten(env):
    _, path, make = env
    path.write_text("{not json")
    h = make()
    assert h.list() == []
    assert list(path.parent.glob("firing-history.json.bad-*"))
