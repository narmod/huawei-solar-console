"""Find the huawei_solar entities and devices the console works with.

Entities are matched by their translation key, never by entity_id, so the
console works whatever the language and whatever the user renamed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .const import HUAWEI_DOMAIN
from .logic import (
    INVERTER_ALARM_TRANSLATION_KEY,
    ONLINE_OPTIMIZERS_TRANSLATION_KEY,
    OPTIMIZER_ALARM_TRANSLATION_KEY,
    OPTIMIZER_FIELDS,
    OPTIMIZER_MARKER_KEYS,
    SETTINGS,
    TOU_TRANSLATION_KEY,
)


@dataclass
class Optimizer:
    """One optimizer device and its entities."""

    device_id: str
    serial: str
    model: str | None
    sw_version: str | None
    entities: dict[str, str] = field(default_factory=dict)


@dataclass
class Resolved:
    """What the console found for one huawei_solar config entry."""

    inverter_device_id: str | None = None
    battery_device_id: str | None = None
    settings: dict[str, str] = field(default_factory=dict)  # setting key -> entity_id
    tou_entity_id: str | None = None
    inverter_alarm_entity_id: str | None = None
    online_optimizers_entity_id: str | None = None
    optimizers: list[Optimizer] = field(default_factory=list)
    by_translation_key: dict[str, str] = field(default_factory=dict)  # inverter + battery only

    @property
    def alarm_entity_ids(self) -> list[str]:
        """Every alarm entity: inverter first, then each optimizer."""
        ids = [self.inverter_alarm_entity_id] if self.inverter_alarm_entity_id else []
        ids += [o.entities["alarm"] for o in self.optimizers if "alarm" in o.entities]
        return ids


def resolve(hass: HomeAssistant, huawei_entry_id: str) -> Resolved:
    """Read the registries and map the huawei_solar entities."""
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    result = Resolved()

    per_device: dict[str, dict[str, str]] = {}
    for entry in er.async_entries_for_config_entry(ent_reg, huawei_entry_id):
        if entry.platform != HUAWEI_DOMAIN or not entry.translation_key or not entry.device_id:
            continue
        if entry.disabled_by is not None:
            continue
        per_device.setdefault(entry.device_id, {})[entry.translation_key] = entry.entity_id

    def _priority(item: tuple[str, dict[str, str]]) -> int:
        keys = item[1]
        if INVERTER_ALARM_TRANSLATION_KEY in keys:
            return 0  # inverter first, so its values win over the power meter's
        if TOU_TRANSLATION_KEY in keys:
            return 1
        return 2

    for device_id, keys in sorted(per_device.items(), key=_priority):
        if OPTIMIZER_MARKER_KEYS <= keys.keys():
            device = dev_reg.async_get(device_id)
            result.optimizers.append(
                Optimizer(
                    device_id=device_id,
                    serial=(device.serial_number or device.name) if device else device_id,
                    model=device.model if device else None,
                    sw_version=device.sw_version if device else None,
                    entities={k: keys[k] for k in OPTIMIZER_FIELDS if k in keys},
                )
            )
            continue
        for key, entity_id in keys.items():
            result.by_translation_key.setdefault(key, entity_id)
        if TOU_TRANSLATION_KEY in keys:
            result.battery_device_id = device_id
        if INVERTER_ALARM_TRANSLATION_KEY in keys:
            result.inverter_device_id = device_id
            result.inverter_alarm_entity_id = keys[INVERTER_ALARM_TRANSLATION_KEY]
        if ONLINE_OPTIMIZERS_TRANSLATION_KEY in keys:
            result.online_optimizers_entity_id = keys[ONLINE_OPTIMIZERS_TRANSLATION_KEY]

    for setting in SETTINGS:
        entity_id = result.by_translation_key.get(setting.translation_key)
        if entity_id and entity_id.startswith(f"{setting.domain}."):
            result.settings[setting.key] = entity_id
    result.tou_entity_id = result.by_translation_key.get(TOU_TRANSLATION_KEY)
    result.optimizers.sort(key=lambda o: o.serial)

    # An optimizer alarm uses the "alarm" key; make sure it is not taken for the inverter.
    result.by_translation_key.pop(OPTIMIZER_ALARM_TRANSLATION_KEY, None)
    return result
