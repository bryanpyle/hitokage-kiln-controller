import json

import pytest

from lib.scheduler import FiringScheduler


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def env(tmp_path):
    clock = Clock()
    started = []
    state = {"idle": True, "fail": None}

    def start_firing(profile, startat):
        if state["fail"]:
            raise RuntimeError(state["fail"])
        started.append((profile, startat))

    def make():
        return FiringScheduler(
            state_file=str(tmp_path / "scheduled-firing.json"),
            start_firing=start_firing,
            kiln_is_idle=lambda: state["idle"],
            late_window_seconds=15 * 60,
            clock=clock,
        )

    return clock, started, state, make, tmp_path / "scheduled-firing.json"


def test_starts_firing_when_due_and_clears_schedule(env):
    clock, started, _, make, path = env
    s = make()
    s.schedule("cone-6", clock.t + 3600, startat=30)

    clock.t += 3599
    s.tick()
    assert started == []
    assert s.get()["status"] == "pending"

    clock.t += 1
    s.tick()
    assert started == [("cone-6", 30)]
    assert s.get() is None
    assert not path.exists()

    s.tick()
    assert len(started) == 1  # never fires twice


def test_rejects_start_time_in_the_past(env):
    clock, _, _, make, _ = env
    with pytest.raises(ValueError):
        make().schedule("cone-6", clock.t - 1)


def test_schedule_survives_restart(env):
    clock, started, _, make, path = env
    make().schedule("cone-6", clock.t + 600)
    assert json.loads(path.read_text())["profile"] == "cone-6"

    s = make()  # simulated controller restart
    assert s.get()["status"] == "pending"
    clock.t += 600
    s.tick()
    assert started == [("cone-6", 0)]


def test_starts_if_controller_returns_within_late_window(env):
    clock, started, _, make, _ = env
    make().schedule("cone-6", clock.t + 600)
    clock.t += 600 + 14 * 60
    make().tick()
    assert started == [("cone-6", 0)]


def test_does_not_start_if_controller_was_offline_past_late_window(env):
    clock, started, _, make, _ = env
    make().schedule("cone-6", clock.t + 600)
    clock.t += 600 + 16 * 60
    s = make()
    s.tick()
    assert started == []
    assert s.get()["status"] == "missed"
    assert "16 min late" in s.get()["message"]


def test_skips_when_kiln_is_busy(env):
    clock, started, state, make, _ = env
    s = make()
    s.schedule("cone-6", clock.t + 60)
    state["idle"] = False
    clock.t += 60
    s.tick()
    assert started == []
    assert s.get()["status"] == "skipped"


def test_records_failure_to_start(env):
    clock, _, state, make, _ = env
    s = make()
    s.schedule("cone-6", clock.t + 60)
    state["fail"] = "Profile 'cone-6' not found"
    clock.t += 60
    s.tick()
    assert s.get()["status"] == "failed"
    assert "not found" in s.get()["message"]


def test_cancel_and_replace(env):
    clock, started, _, make, path = env
    s = make()
    s.schedule("cone-6", clock.t + 60)
    s.schedule("cone-05", clock.t + 120)  # replaces
    assert s.get()["profile"] == "cone-05"

    assert s.cancel() is True
    assert s.get() is None
    assert not path.exists()
    clock.t += 120
    s.tick()
    assert started == []
