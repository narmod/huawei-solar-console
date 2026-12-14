"""Unit tests for the pure logic (no Home Assistant needed)."""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).parents[1] / "custom_components" / "huawei_solar_console" / "logic.py"
sys.path.insert(0, str(_PATH.parent))  # so logic.py finds i18n.py when loaded alone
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


# --------------------------------------------------------------------------- v0.2


def test_check_number_bounds():
    assert logic.check_number(50, 0, 100) is None
    assert "minimum" in logic.check_number(-1, 0, 100)
    assert "maximum" in logic.check_number(101, 0, 100)
    assert logic.check_number(5, None, None) is None


def test_check_force_guard_rails():
    ok = logic.check_force("charge", 3000, 5000, 95, None, 20)
    assert ok is None
    assert "dépasse" in logic.check_force("charge", 6000, 5000, 95, None, 20)
    assert "soit" in logic.check_force("charge", 3000, 5000, 95, 60, 20)
    assert "soit" in logic.check_force("charge", 3000, 5000, None, None, 20)
    assert "fin de décharge" in logic.check_force("discharge", 2000, 5000, 10, None, 20)
    assert logic.check_force("discharge", 2000, 5000, 30, None, 20) is None
    assert "1440" in logic.check_force("charge", 2000, 5000, None, 2000, 20)
    assert "inconnue" in logic.check_force("boost", 2000, 5000, 50, None, 20)


def test_check_feed_in():
    assert logic.check_feed_in("unlimited", None, None) is None
    assert logic.check_feed_in("zero", None, 6000) is None
    assert logic.check_feed_in("watts", 3000, 6000) is None
    assert "nominale" in logic.check_feed_in("watts", 7000, 6000)
    assert "pourcentage" in logic.check_feed_in("percent", 150, None)
    assert "inconnu" in logic.check_feed_in("half", 1, None)


def test_check_imported_backup():
    good = {"id": "a", "created": "2026-12-14T10:00:00", "label": "", "settings": {"working_mode": "charge"},
            "tou": ["01:00-05:00/1234567/+"]}
    assert logic.check_imported_backup(good) is None
    assert "inconnus" in logic.check_imported_backup({**good, "settings": {"evil": "1"}})
    assert "TOU" in logic.check_imported_backup({**good, "tou": ["nope"]})
    assert "Format" in logic.check_imported_backup({"id": "a"})


def test_check_option():
    assert logic.check_option("a", ["a", "b"]) is None
    assert logic.check_option("c", ["a", "b"])
    assert logic.check_option("c", None) is None


def test_classify_source():
    assert logic.classify_source(from_console=True, matched_call=True, automation_name=None, script_name=None,
                                 user_name="Arnaud")[1] == "Console (Arnaud)"
    assert logic.classify_source(from_console=False, matched_call=False, automation_name=None, script_name=None,
                                 user_name=None)[0] == logic.SOURCE_EXTERNAL
    src, who = logic.classify_source(from_console=False, matched_call=True, automation_name="Batterie",
                                     script_name=None, user_name=None)
    assert src == logic.SOURCE_AUTOMATION and "Batterie" in who
    assert logic.classify_source(from_console=False, matched_call=True, automation_name=None, script_name=None,
                                 user_name="Bob")[0] == logic.SOURCE_USER


def test_optimizers_missing_only_in_daylight():
    assert logic.optimizers_missing("13", 15, "2000", 300) == 2
    assert logic.optimizers_missing("0", 15, "50", 300) == 0  # night
    assert logic.optimizers_missing("unavailable", 15, "2000", 300) == 0
    assert logic.optimizers_missing("15", 15, "2000", 300) == 0


# --------------------------------------------------------------------------- v0.3


def _battery_values(packs_unit1=3):
    values = {"storage_unit_1_product_model": "HUAWEI_LUNA2000", "storage_unit_1_no": 1,
              "storage_unit_2_product_model": "NONE", "storage_unit_2_no": 0}
    for p in (1, 2, 3):
        values[f"storage_unit_1_pack_{p}_no"] = 1 if p <= packs_unit1 else 0
        values[f"storage_unit_2_pack_{p}_no"] = 0
    return values


def test_battery_layout_full_tower():
    layout = logic.battery_layout(_battery_values(3))
    assert layout["total_packs"] == 3
    assert layout["units"][0]["configured"] and not layout["units"][1]["configured"]
    assert any("complète" in n for n in layout["notes"])
    assert any("Emplacement 2 libre" in n for n in layout["notes"])


def test_battery_layout_room_for_pack():
    layout = logic.battery_layout(_battery_values(2))
    assert any("encore être ajouté" in n for n in layout["notes"])


def test_expert_write_only_fills_empty_slots_in_order():
    current = _battery_values(3)
    # Never touch a battery in place, never remove.
    assert "déjà renseigné" in logic.check_expert_write("storage_unit_1_no", 5, current)
    assert "Retirer" in logic.check_expert_write("storage_unit_2_no", 0, current)
    # Unknown register refused.
    assert "non autorisé" in logic.check_expert_write("storage_working_mode_settings", 2, current)
    # Order: model, then number, then packs.
    assert "modèle" in logic.check_expert_write("storage_unit_2_no", 3, current)
    assert "LUNA2000" in logic.check_expert_write("storage_unit_2_product_model", 1, current)
    assert logic.check_expert_write("storage_unit_2_product_model", 2, current) is None
    current["storage_unit_2_product_model"] = "HUAWEI_LUNA2000"
    assert "numéro" in logic.check_expert_write("storage_unit_2_pack_1_no", 3, current)
    assert logic.check_expert_write("storage_unit_2_no", 3, current) is None
    current["storage_unit_2_no"] = 3
    assert logic.check_expert_write("storage_unit_2_pack_1_no", 3, current) is None
    assert "hors plage" in logic.check_expert_write("storage_unit_2_pack_1_no", 70000, current)
    assert "illisible" in logic.check_expert_write("storage_unit_2_pack_2_no", 3, {})


def test_time_zone_and_drift():
    assert logic.check_time_zone(60) is None
    assert logic.check_time_zone(61)
    assert logic.check_time_zone(900)
    assert logic.drift_status(10) == "ok"
    assert logic.drift_status(-120) == "warn"
    assert logic.drift_status(3600) == "bad"
    assert logic.drift_status(None) == "unknown"


def test_english_messages():
    assert logic.check_number(101, 0, 100, "en") == "101 is above the allowed maximum (100)."
    assert "end-of-discharge" in logic.check_force("discharge", 2000, 5000, 10, None, 20, "en")
    assert logic.classify_source(from_console=False, matched_call=False, automation_name=None, script_name=None,
                                 user_name=None, lang="en")[1].startswith("Outside")
    assert "Battery 1 is full" in logic.battery_layout(_battery_values(3), "en")["notes"][0]
    assert logic.expert_label("storage_unit_2_pack_3_no", "en") == "Battery 2, module 3: number"
    assert logic.SETTINGS_BY_KEY["working_mode"].label("en") == "Battery working mode"
