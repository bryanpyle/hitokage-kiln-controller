import pytest

from lib.heatwork import HeatworkMonitor, estimate_cone


def test_cone_chart_interpolates_and_orders_cones_by_heatwork():
    assert estimate_cone(1888, 108)["cone"] == "05"
    assert estimate_cone(1899.5, 189)["cone"] == "05"
    assert estimate_cone(1859, 108)["cone"] == "05½"
    assert estimate_cone(1888, 108)["rank"] < estimate_cone(1945, 108)["rank"]
    assert estimate_cone(1945, 108)["rank"] < estimate_cone(2079, 108)["rank"]
    assert estimate_cone(1087, 108)["cone"] == "022"
    assert estimate_cone(1888, 271) is None
    assert estimate_cone(1888, 26) is None
    assert estimate_cone(1087, 27) is None  # Orton has no slow-rate data for cone 022.


def test_hold_and_early_cooldown_increase_heatwork_and_result_is_retained():
    firing = object()
    monitor = HeatworkMonitor("f", sample_interval=600)
    assert monitor.observe(0, 65, None) is None

    for step in range(11):
        peak = monitor.observe(step * 600, 1708 + step * 18, firing)

    assert peak["estimate"]["cone"] == "05"
    assert peak["phase"] == "firing"

    hold = monitor.observe(7200, 1888, firing)
    cooling = monitor.observe(7800, 1828, None)
    complete = monitor.observe(9000, 1688, None)
    assert peak["estimate"]["rank"] < hold["estimate"]["rank"]
    assert hold["estimate"]["rank"] < cooling["estimate"]["rank"]
    assert cooling["estimate"]["rank"] < complete["estimate"]["rank"]
    assert cooling["phase"] == "cooling"
    assert complete["phase"] == "complete"
    assert complete["ended_at"] == 7800
    exposure_seconds = 7800 + 1200 * (1828 - 1708) / (1828 - 1688)
    effective_rate = round(180 * 3600 / exposure_seconds, 3)
    assert complete["estimate"]["rank"] == pytest.approx(estimate_cone(1888, effective_rate)["rank"])
    assert monitor.observe(10200, 1580, None) == complete

    next_firing = monitor.observe(10800, 1500, object())
    assert next_firing["started_at"] == 10800
    assert next_firing["ended_at"] is None
    assert next_firing["estimate"] is None


def test_missing_high_temperature_history_cannot_be_used_to_estimate():
    firing = object()
    monitor = HeatworkMonitor("f", sample_interval=600)
    monitor.observe(0, 1700, firing)
    monitor.observe(600, 1740, firing)
    assert monitor.observe(6000, 1888, firing)["estimate"] is None
    assert monitor.observe(6600, 1888, firing)["estimate"] is None

    cooling = monitor.observe(7200, 1860, None)
    assert cooling["estimate"] is None
    complete = monitor.observe(8400, 1700, None)
    assert complete["estimate"] is None
    assert complete["phase"] == "complete"


def test_manual_heat_interrupts_cooldown_observation():
    firing = object()
    monitor = HeatworkMonitor("f", sample_interval=600)
    for step in range(11):
        monitor.observe(step * 600, 1708 + step * 18, firing)

    assert monitor.observe(6600, 1848, None)["estimate"] is not None
    interrupted = monitor.observe(7200, 1858, None, manual_heat=True)
    assert interrupted["estimate"] is None
    assert interrupted["phase"] == "complete"


def test_celsius_and_simulated_clock_produce_the_same_cone_equivalent():
    firing = object()
    monitor = HeatworkMonitor("c", sample_interval=60, speedup=10, track_cooldown=False)
    for step in range(12):
        temp_f = 1690 + step * 18
        estimate = monitor.observe(step * 60, (temp_f - 32) * 5 / 9, firing)

    assert estimate["estimate"]["cone"] == "05"
    assert estimate["estimate"]["rank"] == pytest.approx(estimate_cone(1888, 108)["rank"])
    assert monitor.observe(720, (1888 - 32) * 5 / 9, None)["phase"] == "complete"
