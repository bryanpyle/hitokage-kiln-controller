import pytest

from lib.mqtt_publisher import discovery_payload


def components(currency="$"):
    summary = {"temp_scale": "f", "currency_type": currency, "zones": [{"id": 0, "name": "Zone 1 (Top)"}]}
    return discovery_payload(summary, "kiln", "Kiln", "kiln")["components"]


@pytest.mark.parametrize("value, shown", [(-0.1, "0"), (0.4, "0"), (-12.6, "-13"), (15.0, "15"), (None, "None")])
def test_deviation_is_in_whole_degrees(value, shown):
    jinja2 = pytest.importorskip("jinja2")  # what Home Assistant renders templates with
    parts = components()
    data = {"max_deviation": value, "zones": [{"deviation": value}]}
    for key in ("deviation", "zone1_deviation"):
        assert jinja2.Template(parts[key]["value_template"]).render(value_json=data) == shown


def test_cost_uses_a_currency_code_when_it_is_known():
    assert (components()["cost"]["device_class"], components()["cost"]["unit_of_measurement"]) == ("monetary", "USD")
    assert "device_class" not in components("kr")["cost"]
    assert components("kr")["cost"]["unit_of_measurement"] == "kr"


def test_heating_is_shown_as_on_or_off():
    assert "device_class" not in components()["zone1_heating"]  # "heat" would show Hot or Normal
