"""Sensors: active alarms, optimizers, backups."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from . import ConsoleConfigEntry
from .console import Console
from .const import DOMAIN, EVENT_ALARM, VERSION
from .logic import NO_ALARM_STATES, active_alarms, compute_diff


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConsoleConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    console = entry.runtime_data
    async_add_entities(
        [
            ActiveAlarmsSensor(console, entry),
            OptimizersSensor(console, entry),
            BackupSensor(console, entry),
            DifferencesSensor(console, entry),
        ]
    )


class ConsoleSensor(SensorEntity):
    """Common base: one device per console, refresh on source changes."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, console: Console, entry: ConsoleConfigEntry, key: str) -> None:
        self.console = console
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Huawei Solar Console",
            sw_version=VERSION,
        )

    def source_entities(self) -> list[str]:
        return []

    @callback
    def _refresh(self, event: Event[EventStateChangedData] | None = None) -> None:
        self._update()
        self.async_write_ha_state()

    def _update(self) -> None:
        raise NotImplementedError

    async def async_added_to_hass(self) -> None:
        self._update()
        if sources := self.source_entities():
            self.async_on_remove(async_track_state_change_event(self.hass, sources, self._refresh))


class ActiveAlarmsSensor(ConsoleSensor):
    """Number of active alarms on the inverter and the optimizers."""

    _attr_icon = "mdi:alarm-light"
    _attr_native_unit_of_measurement = None

    def __init__(self, console: Console, entry: ConsoleConfigEntry) -> None:
        super().__init__(console, entry, "active_alarms")

    def source_entities(self) -> list[str]:
        return self.console.resolved().alarm_entity_ids

    @callback
    def _refresh(self, event: Event[EventStateChangedData] | None = None) -> None:
        if event is not None:
            new = event.data["new_state"]
            old = event.data["old_state"]
            if new and new.state not in NO_ALARM_STATES and (old is None or old.state != new.state):
                self.hass.bus.async_fire(
                    EVENT_ALARM,
                    {"entity_id": new.entity_id, "name": new.name, "alarm": new.state},
                )
        super()._refresh(event)

    def _update(self) -> None:
        states = {}
        for entity_id in self.source_entities():
            state = self.hass.states.get(entity_id)
            states[entity_id] = state.state if state else None
        alarms = active_alarms(states)
        self._attr_native_value = len(alarms)
        self._attr_extra_state_attributes = {
            "alarms": [
                {"entity_id": e, "name": (s.name if (s := self.hass.states.get(e)) else e), "alarm": a}
                for e, a in alarms.items()
            ]
        }


class OptimizersSensor(ConsoleSensor):
    """Number of optimizers known to Home Assistant, with a summary of each."""

    _attr_icon = "mdi:solar-panel"

    def __init__(self, console: Console, entry: ConsoleConfigEntry) -> None:
        super().__init__(console, entry, "optimizers")

    def source_entities(self) -> list[str]:
        resolved = self.console.resolved()
        ids = [o.entities["running_status"] for o in resolved.optimizers if "running_status" in o.entities]
        if resolved.online_optimizers_entity_id:
            ids.append(resolved.online_optimizers_entity_id)
        return ids

    def _update(self) -> None:
        resolved = self.console.resolved()
        online = None
        if resolved.online_optimizers_entity_id and (
            state := self.hass.states.get(resolved.online_optimizers_entity_id)
        ):
            online = state.state
        self._attr_native_value = len(resolved.optimizers)
        self._attr_extra_state_attributes = {
            "online": online,
            "optimizers": [
                {"serial": o.serial, "model": o.model, "firmware": o.sw_version, "entities": o.entities}
                for o in resolved.optimizers
            ],
        }


class BackupSensor(ConsoleSensor):
    """Date of the last settings backup."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:content-save-cog"

    def __init__(self, console: Console, entry: ConsoleConfigEntry) -> None:
        super().__init__(console, entry, "last_backup")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.console.listeners.append(self._refresh)
        self.async_on_remove(lambda: self.console.listeners.remove(self._refresh))

    def _update(self) -> None:
        last = self.console.backups[-1] if self.console.backups else None
        self._attr_native_value = dt_util.parse_datetime(last["created"]) if last else None
        self._attr_extra_state_attributes = {
            "count": len(self.console.backups),
            "last_id": last["id"] if last else None,
            "last_label": last["label"] if last else None,
        }


class DifferencesSensor(ConsoleSensor):
    """How many settings differ from the last backup."""

    _attr_icon = "mdi:file-compare"

    def __init__(self, console: Console, entry: ConsoleConfigEntry) -> None:
        super().__init__(console, entry, "differences")

    def source_entities(self) -> list[str]:
        return list(self.console.resolved().settings.values())

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.console.listeners.append(self._refresh)
        self.async_on_remove(lambda: self.console.listeners.remove(self._refresh))

    def _update(self) -> None:
        if not self.console.backups:
            self._attr_native_value = None
            self._attr_extra_state_attributes = {"differences": []}
            return
        diff: list[dict[str, Any]] = compute_diff(
            self.console.backups[-1]["settings"], self.console.current_settings()
        )
        self._attr_native_value = len(diff)
        self._attr_extra_state_attributes = {"differences": diff}
