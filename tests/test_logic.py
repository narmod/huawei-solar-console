"""Unit tests for the pure logic (no Home Assistant needed)."""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).parents[1] / "custom_components" / "huawei_solar_console" / "logic.py"
_spec = importlib.util.spec_from_file_location("hsc_logic", _PATH)
logic = importlib.util.module_from_spec(_spec)
sys.modules["hsc_logic"] = logic
_spec.loader.exec_module(logic)


def test_normalize_numbers_and_unavailable():
    assert logic.normalize("number", "20.0") == "20"
    assert logic.normalize("number", "5000") == "5000"
    assert logic.normalize("number", "unavailable") is None
    assert logic.normalize("select", "charge") == "charge"
    assert logic.normalize("switch", "unknown") is None


def test_values_equal_tolerance():
    assert logic.values_equal("number", "95", "95.01")
    assert not logic.values_equal("number", "95", "94")
    assert logic.values_equal("select", "charge", "charge")
    assert not logic.values_equal("switch", "on", "off")
    assert not logic.values_equal("number", "20", None)


def test_tou_from_attributes_sorted():
    attrs = {
        "Period 2": "05:00-01:00/1234567/-",
        "Period 1": "01:00-05:00/1234567/+",
        "Period 10": "12:00-13:00/67/+",
        "friendly_name": "x",
    }
    assert logic.tou_from_attributes(attrs) == [
        "01:00-05:00/1234567/+",
        "05:00-01:00/1234567/-",
        "12:00-13:00/67/+",
    ]


def test_invalid_tou_periods():
    good = ["00:56-06:56/1234567/+", "14:56-16:56/12345/-", "22:00-24:00/7/+"]
    assert logic.invalid_tou_periods(good) == []
    assert logic.invalid_tou_periods(["25:00-01:00/1/+", "01:00-02:00/8/+", "01:00-02:00/1/x"]) == [
        "25:00-01:00/1/+",
        "01:00-02:00/8/+",
        "01:00-02:00/1/x",
    ]


def test_diff_and_plan_order_mode_last():
    saved = {"working_mode": "time_of_use_luna2000", "discharging_cutoff_soc": "20",
             "charge_from_grid": "on", "max_charging_power": "5000", "ess_low_power": None}
    current = {"working_mode": "maximise_self_consumption", "discharging_cutoff_soc": "15",
               "charge_from_grid": "on", "max_charging_power": "5000", "ess_low_power": "on"}
    diff = logic.compute_diff(saved, current)
    assert {d["key"] for d in diff} == {"working_mode", "discharging_cutoff_soc"}
    plan = logic.restore_plan(saved, current)
    assert [s.key for s in plan] == ["discharging_cutoff_soc", "working_mode"]


def test_diff_unreadable_current_counts_as_difference():
    diff = logic.compute_diff({"discharging_cutoff_soc": "20"}, {"discharging_cutoff_soc": None})
    assert diff and diff[0]["current"] is None


def test_active_alarms():
    states = {"sensor.a": "None", "sensor.b": "Arc fault", "sensor.c": "unavailable", "sensor.d": None}
    assert logic.active_alarms(states) == {"sensor.b": "Arc fault"}


def test_settings_unique_and_mode_last():
    keys = [s.key for s in logic.SETTINGS]
    assert len(keys) == len(set(keys))
    assert keys[-1] == "working_mode"
    assert all(s.domain in {"number", "select", "switch"} for s in logic.SETTINGS)
