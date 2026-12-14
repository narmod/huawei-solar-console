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


async def test_set_setting_checks_bounds_and_journals(hass: HomeAssistant) -> None:
    import pytest
    from homeassistant.exceptions import ServiceValidationError

    huawei_id = _setup_registry(hass)
    console = Console(hass, "console1", huawei_id, None)
    await console.async_load()
    resolved = console.resolved()
    entity = resolved.settings["discharging_cutoff_soc"]
    hass.states.async_set(entity, "20.0", {"min": 0, "max": 20})
    unsubs = console.async_start()

    async def record(call: ServiceCall) -> None:
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]), {"min": 0, "max": 20})

    hass.services.async_register("number", "set_value", record)

    with pytest.raises(ServiceValidationError):
        await console.async_set_setting("discharging_cutoff_soc", 50)
    result = await console.async_set_setting("discharging_cutoff_soc", 10)
    assert result["changed"] is True
    await hass.async_block_till_done()
    assert console.journal[-1]["source"] == "console"
    assert console.journal[-1]["from"] == "20" and console.journal[-1]["to"] == "10"

    # A change with no HA service call before it is "external" (FusionSolar, app…).
    hass.states.async_set(entity, "15.0", {"min": 0, "max": 20})
    await hass.async_block_till_done()
    assert console.journal[-1]["source"] == "external"
    for unsub in unsubs:
        unsub()


async def test_force_battery_guard_rails(hass: HomeAssistant) -> None:
    import pytest
    from homeassistant.exceptions import ServiceValidationError

    console = Console(hass, "console1", _setup_registry(hass), None)
    await console.async_load()
    calls: list[ServiceCall] = []

    async def record(call: ServiceCall) -> None:
        calls.append(call)

    hass.services.async_register("huawei_solar", "forcible_discharge_soc", record)
    hass.services.async_register("huawei_solar", "forcible_charge", record)
    # Discharging below the end-of-discharge SOC (20 %) is refused.
    with pytest.raises(ServiceValidationError):
        await console.async_force_battery("discharge", 2000, target_soc=10)
    # Above the max discharging power (5000 W) is refused.
    with pytest.raises(ServiceValidationError):
        await console.async_force_battery("discharge", 6000, target_soc=50)
    await console.async_force_battery("discharge", 2000, target_soc=50)
    await console.async_force_battery("charge", 2000, duration=30)
    assert [c.service for c in calls] == ["forcible_discharge_soc", "forcible_charge"]
    assert calls[0].data["device_id"] == console.resolved().battery_device_id
    assert console.journal[-1]["key"] == "action"


async def test_export_import_roundtrip(hass: HomeAssistant) -> None:
    console = Console(hass, "console1", _setup_registry(hass), None)
    await console.async_load()
    await console.async_backup("one")
    exported = console.export_backups()
    other = Console(hass, "console2", console.huawei_entry_id, None)
    await other.async_load()
    result = await other.async_import_backups(exported)
    assert result == {"added": 1, "skipped": 0, "errors": []}
    again = await other.async_import_backups(exported)
    assert again["skipped"] == 1
    bad = {**exported, "backups": [{"id": "x"}]}
    assert (await other.async_import_backups(bad))["errors"]


class _FakeResult:
    def __init__(self, value):
        self.value = value


class _FakeClient:
    def __init__(self, device):
        self.device = device

    async def _write_registers(self, register, values):
        name = next(k for k, v in __import__("huawei_solar.registers", fromlist=["REGISTERS"]).REGISTERS.items() if v.register == register.register)
        self.device.values[name] = self.device.reject.get(name, values[0])
        return True


class _FakeDevice:
    """Stands in for huawei-solar's SUN2000Device."""

    def __init__(self, values):
        import asyncio

        self.values = values
        self.reject = {}
        self.update_lock = asyncio.Lock()
        self.client = _FakeClient(self)

    async def get(self, name):
        if name not in self.values:
            raise RuntimeError("unsupported")
        return _FakeResult(self.values[name])

    async def ensure_logged_in(self):
        return True


async def test_expert_write_guarded_and_verified(hass: HomeAssistant) -> None:
    import pytest
    from homeassistant.exceptions import ServiceValidationError

    from custom_components.huawei_solar_console import device_access

    console = Console(hass, "console1", _setup_registry(hass), None, expert_mode=False)
    await console.async_load()
    values = {"storage_unit_1_product_model": 2, "storage_unit_1_no": 1, "storage_unit_2_product_model": 0,
              "storage_unit_2_no": 0, "storage_unit_2_pack_1_no": 0}
    device = _FakeDevice(values)
    with patch.object(device_access, "inverter_device", return_value=device), \
            patch.object(console_mod, "EXPERT_READBACK_SECONDS", 0):
        with pytest.raises(ServiceValidationError, match="Expert mode"):
            await console.async_expert_battery_write("storage_unit_2_product_model", 2, "J'AI COMPRIS")
        console.expert_mode = True
        with pytest.raises(ServiceValidationError, match="Confirmation"):
            await console.async_expert_battery_write("storage_unit_2_product_model", 2, "oui")
        with pytest.raises(ServiceValidationError, match="already set"):
            await console.async_expert_battery_write("storage_unit_1_no", 4, "j'ai compris")
        result = await console.async_expert_battery_write("storage_unit_2_product_model", 2, "j'ai compris")
        assert result["ok"] and values["storage_unit_2_product_model"] == 2
        # A write the inverter does not keep is undone automatically.
        device.reject["storage_unit_2_no"] = 7
        result = await console.async_expert_battery_write("storage_unit_2_no", 3, "J'AI COMPRIS")
        assert not result["ok"] and result["undone"]
        layout = await console.async_battery_details()
        assert layout["units"][0]["configured"]
    # Backups were taken before each write.
    assert len(console.backups) == 2


def test_clock_from_raw_utc_and_local() -> None:
    """Register 40000 can hold UTC or local time depending on the firmware."""
    from custom_components.huawei_solar_console.device_access import clock_from_raw

    now = 1_797_254_580.0  # 14/12/2026 13:23 UTC
    # Inverter that keeps UTC (seen on a SUN2000-6KTL-L1): no drift, basis utc.
    when, drift, basis = clock_from_raw(int(now) + 4, 60, now)
    assert basis == "utc" and abs(drift - 4) < 1
    assert when.timestamp() == int(now) + 4
    # Inverter that keeps local wall-clock time (UTC+1).
    when, drift, basis = clock_from_raw(int(now) + 3600 - 2, 60, now)
    assert basis == "local" and abs(drift + 2) < 1
    # Unreadable clock.
    assert clock_from_raw(None, 60, now) == (None, None, None)


async def test_holiday_mode_round_trip(hass: HomeAssistant) -> None:
    """Holiday: backup, pause, grid charge off, reserve; then everything back."""
    from datetime import timedelta

    import pytest
    from homeassistant.exceptions import ServiceValidationError
    from homeassistant.util import dt as dt_util

    from custom_components.huawei_solar_console.insights import Insights

    console = Console(hass, "console1", _setup_registry(hass), "input_boolean.auto")
    await console.async_load()
    console.insights = Insights(console)
    await console.insights.async_load()
    hass.states.async_set("input_boolean.auto", "on")
    resolved = console.resolved()

    async def record(call: ServiceCall) -> None:
        if call.domain == "number":
            hass.states.async_set(call.data["entity_id"], str(call.data["value"]))
        elif call.domain == "select":
            hass.states.async_set(call.data["entity_id"], call.data["option"])
        elif call.service in ("turn_on", "turn_off"):
            hass.states.async_set(call.data["entity_id"], "on" if call.service == "turn_on" else "off")

    for domain, service in (
        ("number", "set_value"), ("select", "select_option"), ("switch", "turn_on"), ("switch", "turn_off"),
        ("input_boolean", "turn_on"), ("input_boolean", "turn_off"), ("huawei_solar", "stop_forcible_charge"),
    ):
        hass.services.async_register(domain, service, record)

    with pytest.raises(ServiceValidationError):
        await console.insights.async_start_holiday(dt_util.now().date(), None)

    until = dt_util.now().date() + timedelta(days=10)
    holiday = await console.insights.async_start_holiday(until, 50)
    assert holiday["paused"] is True
    assert hass.states.get("input_boolean.auto").state == "off"
    assert hass.states.get(resolved.settings["charge_from_grid"]).state == "off"
    assert hass.states.get(resolved.settings["discharging_cutoff_soc"]).state == "50.0"
    assert console.backups[-1]["settings"]["charge_from_grid"] == "on"
    assert console.insights._holiday_timer is not None  # noqa: SLF001

    with patch.object(console_mod, "PAUSE_SETTLE_SECONDS", 0), patch.object(console_mod, "VERIFY_DELAY_SECONDS", 0):
        result = await console.insights.async_stop_holiday()
    assert set(result["written"]) == {"charge_from_grid", "discharging_cutoff_soc"}
    assert hass.states.get("input_boolean.auto").state == "on"
    assert console.insights.holiday is None
    assert console.insights._holiday_timer is None  # noqa: SLF001
    labels = [j["label"] for j in console.journal]
    assert any("absence" in label.lower() or "holiday" in label.lower() for label in labels)
