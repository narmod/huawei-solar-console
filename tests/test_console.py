"""Console tests with a fake huawei_solar registry (no inverter needed)."""

from unittest.mock import patch

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.huawei_solar_console import console as console_mod
from custom_components.huawei_solar_console.console import Console
from custom_components.huawei_solar_console.resolver import resolve

INVERTER = [
    ("number", "storage_charging_cutoff_capacity", "100.0"),
    ("number", "storage_grid_charge_cutoff_state_of_charge", "95.0"),
    ("number", "storage_maximum_discharging_power", "5000"),
    ("sensor", "alarms", "None"),
    ("sensor", "nb_online_optimizers", "15"),
]
BATTERY = [
    ("select", "storage_working_mode_settings", "maximise_self_consumption"),
    ("number", "storage_discharging_cutoff_capacity", "20.0"),
    ("switch", "storage_charge_from_grid_function", "on"),
    ("sensor", "storage_huawei_luna2000_time_of_use_charging_and_discharging_periods", "2"),
]
OPTIMIZER = [
    ("sensor", "output_power", "84"),
    ("sensor", "input_voltage", "30"),
    ("sensor", "alarm", "None"),
    ("sensor", "running_status", "Running"),
]
TOU_ATTRS = {"Period 1": "01:00-05:00/1234567/+", "Period 2": "05:00-01:00/1234567/-"}


def _setup_registry(hass: HomeAssistant) -> str:
    huawei = MockConfigEntry(domain="huawei_solar", title="SUN2000")
    huawei.add_to_hass(hass)
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)
    devices = {
        "inv": dev_reg.async_get_or_create(config_entry_id=huawei.entry_id, identifiers={("huawei_solar", "HV1")}, model="SUN2000-6KTL-L1", serial_number="HV1", sw_version="V200"),
        "bat": dev_reg.async_get_or_create(config_entry_id=huawei.entry_id, identifiers={("huawei_solar", "HV1/bat")}, model="Batteries"),
        "opt": dev_reg.async_get_or_create(config_entry_id=huawei.entry_id, identifiers={("huawei_solar", "JV1")}, name="JV1", model="SUN2000-600W-P"),
    }
    for dev_key, items in (("inv", INVERTER), ("bat", BATTERY), ("opt", OPTIMIZER)):
        for domain, tkey, state in items:
            entry = ent_reg.async_get_or_create(
                domain, "huawei_solar", f"{dev_key}_{tkey}", config_entry=huawei,
                device_id=devices[dev_key].id, translation_key=tkey,
                suggested_object_id=f"{dev_key}_{tkey}",
            )
            attrs = TOU_ATTRS if "time_of_use" in tkey else {}
            hass.states.async_set(entry.entity_id, state, attrs)
    return huawei.entry_id


async def test_resolve(hass: HomeAssistant) -> None:
    resolved = resolve(hass, _setup_registry(hass))
    assert set(resolved.settings) == {
        "charging_cutoff_soc", "grid_charge_cutoff_soc", "max_discharging_power",
        "working_mode", "discharging_cutoff_soc", "charge_from_grid",
    }
    assert len(resolved.optimizers) == 1 and resolved.optimizers[0].serial == "JV1"
    assert resolved.tou_entity_id and resolved.battery_device_id and resolved.inverter_alarm_entity_id
    assert len(resolved.alarm_entity_ids) == 2


async def test_backup_diff_and_restore(hass: HomeAssistant) -> None:
    huawei_id = _setup_registry(hass)
    console = Console(hass, "console1", huawei_id, "input_boolean.auto")
    await console.async_load()
    hass.states.async_set("input_boolean.auto", "on")

    backup = await console.async_backup("test")
    assert backup["settings"]["discharging_cutoff_soc"] == "20"
    assert backup["tou"] == ["01:00-05:00/1234567/+", "05:00-01:00/1234567/-"]

    resolved = console.resolved()
    hass.states.async_set(resolved.settings["discharging_cutoff_soc"], "15.0")
    hass.states.async_set(resolved.settings["working_mode"], "time_of_use_luna2000")
    diff = console.diff(backup)
    assert {d["key"] for d in diff["settings"]} == {"discharging_cutoff_soc", "working_mode"}

    dry = await console.async_restore(backup["id"], dry_run=True)
    assert [p["key"] for p in dry["planned"]] == ["discharging_cutoff_soc", "working_mode"]
    assert dry["written"] == []

    calls: list[ServiceCall] = []

    async def record(call: ServiceCall) -> None:
        calls.append(call)
        if call.domain == "number":
            hass.states.async_set(call.data["entity_id"], str(call.data["value"]))
        if call.domain == "select":
            hass.states.async_set(call.data["entity_id"], call.data["option"])
        if call.domain == "input_boolean":
            hass.states.async_set(call.data["entity_id"], "off")

    hass.services.async_register("number", "set_value", record)
    hass.services.async_register("select", "select_option", record)
    hass.services.async_register("input_boolean", "turn_off", record)

    with patch.object(console_mod, "PAUSE_SETTLE_SECONDS", 0), patch.object(console_mod, "VERIFY_DELAY_SECONDS", 0):
        result = await console.async_restore(backup["id"])

    assert result["paused"] == "input_boolean.auto"
    assert result["written"] == ["discharging_cutoff_soc", "working_mode"]
    assert result["not_applied"] == []
    assert [c.domain for c in calls] == ["input_boolean", "number", "select"]
    # A safety backup was taken before writing.
    assert len(console.backups) == 2


async def test_set_tou_rejects_bad_format(hass: HomeAssistant) -> None:
    console = Console(hass, "console1", _setup_registry(hass), None)
    await console.async_load()
    import pytest
    from homeassistant.exceptions import ServiceValidationError

    with pytest.raises(ServiceValidationError):
        await console.async_set_tou_periods(["01:00-05:00/1234567/+", "nonsense"])
