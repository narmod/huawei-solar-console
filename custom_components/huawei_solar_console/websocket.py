"""Websocket commands used by the panel."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .const import DOMAIN, VERSION

from .logic import SETTINGS

# Read-only values shown by the panel, by huawei_solar translation key.
DISPLAY_KEYS = (
    "device_status", "state_1", "state_2_0", "state_2_1", "state_3_0", "startup_time", "shutdown_time",
    "input_power", "active_power", "daily_yield_energy", "accumulated_yield_energy", "efficiency",
    "pv_01_voltage", "pv_01_current", "pv_02_voltage", "pv_02_current", "nb_online_optimizers",
    "internal_temperature", "insulation_resistance", "alarms",
    "storage_state_of_capacity", "storage_charge_discharge_power", "storage_running_status",
    "storage_bus_voltage", "storage_rated_capacity", "storage_current_day_charge_capacity",
    "storage_current_day_discharge_capacity", "forcible_charge_summary", "stop_forcible_charge",
    "storage_capacity_control_periods",
)
# Read-only values shown next to the controls. Several are disabled by default in
# huawei_solar: the panel then explains how to enable them.
READ_ONLY_CONTROL_KEYS = (
    "active_power_limitation_mode", "backup_switch_to_off_grid", "active_power_control_mode", "rated_power",
)
JOURNAL_SHOWN = 150


def async_register(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_info)
    websocket_api.async_register_command(hass, ws_battery)
    websocket_api.async_register_command(hass, ws_alarm_history)
    websocket_api.async_register_command(hass, ws_clock)
    for command in (ws_diagnosis, ws_battery_health, ws_battery_snapshot, ws_report, ws_simulate, ws_apply_proposal, ws_setup_status):
        websocket_api.async_register_command(hass, command)


async def _run(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any], method: str, *args: Any) -> None:
    """Call a console read through huawei_solar's connection and answer the panel."""
    from . import get_console  # noqa: PLC0415 - avoid import cycle

    try:
        console = get_console(hass, msg.get("entry_id"))
        # "insights.async_x" targets the v0.4 features object.
        target = console.insights if method.startswith("insights.") else console
        connection.send_result(msg["id"], await getattr(target, method.removeprefix("insights."))(*args))
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "read_failed", str(err))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "huawei_solar_console/battery", vol.Optional("entry_id"): str}
)
@websocket_api.async_response
async def ws_battery(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    await _run(hass, connection, msg, "async_battery_details")


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "huawei_solar_console/alarm_history",
        vol.Optional("entry_id"): str,
        vol.Optional("days", default=30): vol.All(int, vol.Range(min=1, max=365)),
    }
)
@websocket_api.async_response
async def ws_alarm_history(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    await _run(hass, connection, msg, "async_alarm_history", msg["days"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "huawei_solar_console/clock", vol.Optional("entry_id"): str}
)
@websocket_api.async_response
async def ws_clock(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    await _run(hass, connection, msg, "async_clock")


def _device(hass: HomeAssistant, device_id: str | None) -> dict[str, Any] | None:
    if not device_id or not (device := dr.async_get(hass).async_get(device_id)):
        return None
    return {
        "id": device.id,
        "name": device.name_by_user or device.name,
        "model": device.model,
        "serial": device.serial_number,
        "firmware": device.sw_version,
        "hardware": device.hw_version,
    }


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "huawei_solar_console/info", vol.Optional("entry_id"): str}
)
@callback
def ws_info(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    from . import get_console  # noqa: PLC0415 - avoid import cycle

    try:
        console = get_console(hass, msg.get("entry_id"))
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "not_loaded", str(err))
        return
    resolved = console.resolved()
    connection.send_result(
        msg["id"],
        {
            "entry_id": console.entry_id,
            "version": VERSION,
            "pause_entity": console.pause_entity,
            "notify_targets": console.notify_targets,
            "notify_external": console.notify_external,
            "expert_mode": console.expert_mode,
            "holiday": console.insights.holiday if console.insights else None,
            "hc_periods": console.insights.hc_text if console.insights else "",
            "journal": list(reversed(console.journal[-JOURNAL_SHOWN:])),
            "inverter": _device(hass, resolved.inverter_device_id),
            "battery": _device(hass, resolved.battery_device_id),
            "settings": [
                {"key": s.key, "domain": s.domain, "label": s.label_fr, "label_en": s.label_en, "entity_id": resolved.settings[s.key]}
                for s in SETTINGS
                if s.key in resolved.settings
            ],
            "tou_entity_id": resolved.tou_entity_id,
            "alarms_entity_id": er.async_get(hass).async_get_entity_id(
                "sensor", DOMAIN, f"{console.entry_id}_active_alarms"
            ),
            "display": {k: resolved.by_translation_key[k] for k in DISPLAY_KEYS if k in resolved.by_translation_key},
            "read_only_controls": {
                k: resolved.by_translation_key[k] for k in READ_ONLY_CONTROL_KEYS if k in resolved.by_translation_key
            },
            "optimizers": [
                {"serial": o.serial, "model": o.model, "firmware": o.sw_version, "entities": o.entities}
                for o in resolved.optimizers
            ],
            "backups": [
                {**b, "differences": len(console.diff(b)["settings"])} for b in reversed(console.backups)
            ],
        },
    )


# ---------------------------------------------------------------- v0.4 commands


def _simple(name: str, method: str, extra: dict | None = None, args: tuple[str, ...] = ()):
    """Build a read command "huawei_solar_console/<name>" calling Insights.<method>."""

    @websocket_api.require_admin
    @websocket_api.websocket_command(
        {vol.Required("type"): f"huawei_solar_console/{name}", vol.Optional("entry_id"): str, **(extra or {})}
    )
    @websocket_api.async_response
    async def handler(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        await _run(hass, connection, msg, f"insights.{method}", *(msg.get(a) for a in args))

    return handler


_PROPOSAL = vol.Schema(
    {
        vol.Optional("working_mode"): str,
        vol.Optional("charge_from_grid"): vol.In(["on", "off"]),
        vol.Optional("discharging_cutoff_soc"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
        vol.Optional("charging_cutoff_soc"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
        vol.Optional("grid_charge_cutoff_soc"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
        vol.Optional("grid_charging_power"): vol.All(vol.Coerce(float), vol.Range(min=0)),
        vol.Optional("max_discharging_power"): vol.All(vol.Coerce(float), vol.Range(min=0)),
    }
)

ws_diagnosis = _simple("diagnosis", "async_optimizer_diagnosis")
ws_battery_health = _simple("battery_health", "async_battery_health")
ws_battery_snapshot = _simple("battery_snapshot", "async_take_snapshot")
ws_report = _simple("report", "async_monthly_report", {vol.Optional("month"): vol.Match(r"^\d{4}-\d{2}$")}, ("month",))
ws_simulate = _simple("simulate", "async_simulate", {vol.Required("proposal"): _PROPOSAL}, ("proposal",))
ws_setup_status = _simple("setup_status", "async_setup_status")


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "huawei_solar_console/apply_proposal", vol.Optional("entry_id"): str, vol.Required("proposal"): _PROPOSAL}
)
@websocket_api.async_response
async def ws_apply_proposal(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The only write command here: backup, then the changed settings (journaled)."""
    from homeassistant.core import Context  # noqa: PLC0415

    from . import get_console  # noqa: PLC0415

    try:
        console = get_console(hass, msg.get("entry_id"))
        context = Context(user_id=connection.user.id if connection.user else None)
        connection.send_result(msg["id"], await console.insights.async_apply_proposal(msg["proposal"], context))
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "write_failed", str(err))
