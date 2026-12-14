"""Direct reads (and a few guarded writes) through huawei_solar's own connection.

The inverter accepts a single Modbus connection, held by huawei_solar. Instead of
opening a second one, the console borrows the library device object that
huawei_solar keeps in its config entry runtime data. Every call goes through the
device's ``update_lock``, so it never interleaves with huawei_solar's polling.

All huawei-solar library imports live in this module, imported lazily, so the
rest of the console keeps working if the library changes: features from this
module then report a clear error instead of breaking the setup.
"""

from __future__ import annotations

import copy
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import HUAWEI_DOMAIN
from .i18n import lang_of, tr
from .logic import EXPERT_REGISTERS

_LOGGER = logging.getLogger(__name__)


def inverter_device(hass: HomeAssistant, huawei_entry_id: str) -> Any:
    """The huawei-solar SUN2000Device used by huawei_solar for this entry."""
    lang = lang_of(hass.config.language)
    entry = hass.config_entries.async_get_entry(huawei_entry_id)
    if entry is None or entry.domain != HUAWEI_DOMAIN or entry.state is not ConfigEntryState.LOADED:
        raise HomeAssistantError(tr(lang, "Huawei Solar n'est pas chargée."))
    runtime = getattr(entry, "runtime_data", None)
    datas = runtime.get("device_datas") if isinstance(runtime, dict) else None
    for data in datas or []:
        # Inverter data is the one that knows about connected batteries.
        if hasattr(data, "connected_energy_storage"):
            return data.device
    raise HomeAssistantError(
        tr(lang, "Connexion de Huawei Solar introuvable (version de l'intégration non prise en charge ?).")
    )


def _plain(value: Any) -> Any:
    """Make a register value JSON friendly (enums, datetimes, bytes)."""
    if isinstance(value, datetime):
        return value.isoformat()
    if hasattr(value, "name") and hasattr(value, "value"):  # enum
        return value.name
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


async def read_registers(device: Any, names: list[str]) -> tuple[dict[str, Any], list[str]]:
    """Read registers one by one; unknown or unsupported ones are skipped.

    Returns (values, unreadable names). One by one is slower than a batch, but a
    register the battery does not support then costs only itself.
    """
    from huawei_solar.registers import REGISTERS  # noqa: PLC0415

    values: dict[str, Any] = {}
    unreadable: list[str] = []
    for name in names:
        if name not in REGISTERS:
            continue
        try:
            values[name] = _plain((await device.get(name)).value)
        except Exception:  # noqa: BLE001 - any library/Modbus error means "not readable"
            unreadable.append(name)
    return values, unreadable


async def alarm_history(device: Any, days: int, lang: str = "fr") -> list[dict[str, Any]]:
    """Alarms recorded by the inverter over the last ``days`` days, newest first."""
    from huawei_solar.register_values import HUAWEI_ALARM_CODES  # noqa: PLC0415

    end = dt_util.utcnow()
    start = end - timedelta(days=days)
    try:
        alarms = await device.get_history_alarms(start, end)
    except Exception as err:  # noqa: BLE001
        raise HomeAssistantError(tr(lang, "L'onduleur n'a pas fourni son historique d'alarmes : {error}", error=err)) from err
    result = []
    for alarm in alarms:
        known = HUAWEI_ALARM_CODES.get(alarm.alarm_id)
        result.append(
            {
                "alarm_id": alarm.alarm_id,
                "name": known.name if known else tr(lang, "Alarme {id}", id=alarm.alarm_id),
                "level": known.level if known else None,
                "occurred": _plain(alarm.occur_time),
                "recovered": _plain(alarm.recover_time),
                "param": alarm.alarm_param,
                "reason_id": alarm.reason_id,
            }
        )
    result.sort(key=lambda a: str(a["occurred"]), reverse=True)
    return result


async def read_clock(device: Any) -> dict[str, Any]:
    """Inverter clock and time zone, compared with Home Assistant."""
    values, _ = await read_registers(device, ["system_time", "time_zone"])
    inverter_time = values.get("system_time")
    drift = None
    if inverter_time:
        parsed = dt_util.parse_datetime(inverter_time)
        if parsed is not None:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
            drift = (parsed - dt_util.utcnow()).total_seconds()
    # Compare with the STANDARD offset (without daylight saving time), so that the
    # console never suggests a summer-time offset as the inverter's time zone.
    now = dt_util.now()
    ha_offset = (now.utcoffset() or timedelta()) - (now.dst() or timedelta())
    return {
        "inverter_time": inverter_time,
        "time_zone_minutes": values.get("time_zone"),
        "ha_time": dt_util.now().isoformat(),
        "ha_offset_minutes": int(ha_offset.total_seconds() // 60) if ha_offset else 0,
        "drift_seconds": drift,
    }


async def write_time_zone(device: Any, minutes: int) -> bool:
    """Time zone is a writable register in huawei-solar: use the normal path."""
    return bool(await device.set("time_zone", minutes))


async def write_expert(device: Any, name: str, value: int, lang: str = "fr") -> bool:
    """Write one whitelisted battery register that huawei-solar marks read-only.

    huawei-solar refuses writes to registers it does not mark writable. Huawei's
    documentation lists these as RW, so the console writes them with a private
    copy of the register definition flagged writable (the shared definition is
    left untouched), under the device lock, after the usual login. Only names in
    EXPERT_REGISTERS are accepted, and the caller has already run
    logic.check_expert_write().
    """
    if name not in EXPERT_REGISTERS:
        raise HomeAssistantError(tr(lang, "Registre non autorisé."))
    from huawei_solar.registers import REGISTERS  # noqa: PLC0415

    definition = REGISTERS.get(name)
    if definition is None or definition.register != EXPERT_REGISTERS[name][0]:
        raise HomeAssistantError(
            tr(lang, "La définition de ce registre a changé dans la bibliothèque huawei-solar : écriture annulée.")
        )
    writable = copy.copy(definition)
    writable.writeable = True
    client = device.client
    if not hasattr(client, "_write_registers"):
        raise HomeAssistantError(tr(lang, "Version de huawei-solar non prise en charge pour l'écriture experte."))
    async with device.update_lock:
        if hasattr(device, "ensure_logged_in"):
            await device.ensure_logged_in()
        _LOGGER.warning("Écriture experte %s (%s) = %s", name, definition.register, value)
        return bool(await client._write_registers(writable, writable.encode(value)))  # noqa: SLF001
