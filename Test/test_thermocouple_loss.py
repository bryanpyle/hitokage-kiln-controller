import json
from unittest.mock import MagicMock

import config
import pytest

from lib.oven import Max31855, Max31855_Error, Oven, Profile, SimulatedOven, TempSensorReal, ThermocoupleTracker, TempTracker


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


class RawBoard(Sensor):
    """The real MAX31855 decoding, fed with raw 32-bit replies."""

    raw = 0x1F400000 | 0x1640  # 500°C, board at 22.25°C
    raw_temp = Max31855.raw_temp

    def _read_raw(self):
        return self.raw


# 0x0 is a dead board or a data line stuck low, all ones is one stuck high.
@pytest.mark.parametrize("dead", [0x00000000, 0xFFFFFFFF])
def test_board_that_stops_responding_shuts_the_zone_off(oven, clock, dead):
    sensor = oven.board.temp_sensor = RawBoard()
    sensor.read(20)
    before = sensor.temperature()
    assert before == 932

    sensor.raw = dead
    sensor.read(40)
    assert sensor.temperature() == before  # never a false 32°F
    clock["t"] += 59
    oven.reset_if_emergency()
    assert oven.state == "RUNNING"

    sensor.read(40)
    clock["t"] += 2
    oven.reset_if_emergency()
    assert oven.state == "IDLE"
    assert oven.last_run_end["reason"] == "emergency"


def test_dead_board_stops_quickly_when_lost_connections_are_not_ignored(oven, monkeypatch):
    monkeypatch.setattr(config, "ignore_tc_lost_connection", False)
    sensor = oven.board.temp_sensor = RawBoard()
    sensor.raw = 0
    sensor.read(20)
    oven.reset_if_emergency()
    assert oven.last_run_end["detail"] == "too many thermocouple errors"


def test_freezing_kiln_is_still_a_valid_reading():
    sensor = RawBoard()
    sensor.raw = 0x00000010  # kiln at 0°C, board at 0.0625°C
    assert sensor.get_temperature() == 32


def test_data_pin_is_pulled_down(monkeypatch):
    """So that a loose data wire reads as all zeros instead of floating."""
    gpio = MagicMock()
    monkeypatch.setattr("lib.oven.GPIO", gpio)
    Sensor().spi_setup()
    gpio.setup.assert_any_call(config.spi_miso, gpio.IN, pull_up_down=gpio.PUD_DOWN)


@pytest.mark.parametrize("speedup", [1, 20])
def test_firing_resumes_where_it_left_off(monkeypatch, speedup):
    """A sped-up simulation used to jump ahead by the speed-up factor."""
    monkeypatch.setattr(config, "sim_speedup_factor", speedup)
    monkeypatch.setattr(SimulatedOven, "start", lambda self: None)
    oven = SimulatedOven(automatic_restart_state_file="unused")
    profile = Profile(json.dumps({"name": "p", "data": [[0, 75], [36000, 2000]]}))
    oven.run_profile(profile, startat=100, allow_seek=False, trigger="restart")
    oven.update_runtime()
    assert oven.runtime == pytest.approx(6000, abs=20)
