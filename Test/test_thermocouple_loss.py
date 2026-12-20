import json

import config
import pytest

from lib.oven import Max31855_Error, Oven, Profile, TempSensorReal, ThermocoupleTracker, TempTracker


class Sensor(TempSensorReal):
    """The real sensor's reading and error handling, without the GPIO pins."""

    def __init__(self):
        self.zone_id = 0
        self.status = ThermocoupleTracker()
        self.temptracker = TempTracker()
        self.fault = None

    def raw_temp(self):
        if self.fault:
            raise Max31855_Error(self.fault)
        return 500.0

    def read(self, times=1):
        for _ in range(times):
            temp = self.get_temperature()
            if temp:
                self.temptracker.add(temp)


class FakeOven(Oven):
    def __init__(self):
        self.board = type("Board", (), {"temp_sensor": Sensor()})()
        super().__init__(automatic_restart_state_file="unused")

    def heat_then_cool(self):
        pass


@pytest.fixture
def clock(monkeypatch):
    now = {"t": 1000.0}
    monkeypatch.setattr("lib.oven.time.monotonic", lambda: now["t"])
    return now


@pytest.fixture
def oven(clock, monkeypatch):
    monkeypatch.setattr(config, "automatic_restarts", False)
    oven = FakeOven()
    oven.board.temp_sensor.read(20)
    oven.run_profile(Profile(json.dumps({"name": "p", "data": [[0, 70], [36000, 2200]]})), allow_seek=False)
    return oven


@pytest.mark.parametrize("fault", ["thermocouple not connected", "short circuit to ground"])
@pytest.mark.parametrize("state", ["RUNNING", "PAUSED"])
def test_lost_thermocouple_shuts_the_zone_off(oven, clock, fault, state):
    sensor = oven.board.temp_sensor
    profile = oven.profile
    oven.state = state
    sensor.fault = fault
    sensor.read(40)
    clock["t"] += 59
    oven.reset_if_emergency()
    assert oven.state == state  # a short dropout is still ignored
    assert oven.get_state()["sensor_age"] == 59

    sensor.read(40)
    clock["t"] += 2
    oven.reset_if_emergency()
    assert oven.state == "IDLE"
    assert oven.last_run_end["reason"] == "emergency"
    assert "no thermocouple reading" in oven.last_run_end["detail"]
    assert oven.last_run_end["profile"] is profile


def test_one_good_reading_restarts_the_countdown(oven, clock):
    sensor = oven.board.temp_sensor
    sensor.fault = "thermocouple not connected"
    clock["t"] += 50
    sensor.read(10)
    sensor.fault = None
    sensor.read()
    sensor.fault = "thermocouple not connected"
    clock["t"] += 50
    sensor.read(10)
    oven.reset_if_emergency()
    assert oven.state == "RUNNING"


def test_errors_that_are_not_ignored_still_stop_quickly(oven):
    sensor = oven.board.temp_sensor
    sensor.fault = "fault reading"
    sensor.read(20)
    oven.reset_if_emergency()
    assert oven.last_run_end["detail"] == "too many thermocouple errors"


def test_idle_zone_records_no_emergency(clock, monkeypatch):
    monkeypatch.setattr(config, "automatic_restarts", False)
    oven = FakeOven()
    clock["t"] += 1000
    oven.reset_if_emergency()
    assert oven.last_run_end is None


def test_emergency_is_not_overwritten(oven, clock):
    """The run loop checks for the end of the schedule right after an emergency,
    and Stop is sent to every zone, including ones that are already off."""
    profile = oven.profile
    clock["t"] += 61
    oven.reset_if_emergency()
    oven.reset_if_schedule_ended()
    oven.abort_run()
    assert (oven.last_run_end["reason"], oven.last_run_end["profile"]) == ("emergency", profile)
