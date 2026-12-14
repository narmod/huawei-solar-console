"""Backups, restore and TOU writes for one huawei_solar inverter."""

from __future__ import annotations

import asyncio
import logging
from typing import Any
import uuid

from homeassistant.components import persistent_notification
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    EVENT_RESTORED,
    HUAWEI_DOMAIN,
    MAX_BACKUPS,
    PAUSE_SETTLE_SECONDS,
    STORAGE_VERSION,
    VERIFY_DELAY_SECONDS,
)
from .logic import (
    SETTINGS,
    SETTINGS_BY_KEY,
    compute_diff,
    invalid_tou_periods,
    normalize,
    restore_plan,
    tou_from_attributes,
)
from .resolver import Resolved, resolve

_LOGGER = logging.getLogger(__name__)


class Console:
    """State and actions of the console for one inverter."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        huawei_entry_id: str,
        pause_entity: str | None,
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.huawei_entry_id = huawei_entry_id
        self.pause_entity = pause_entity
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}"
        )
        self.backups: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()
        self.listeners: list = []

    # ----------------------------------------------------------------- storage

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.backups = data.get("backups", [])

    async def _async_save(self) -> None:
        await self._store.async_save({"backups": self.backups})
        for listener in self.listeners:
            listener()

    # ----------------------------------------------------------------- reading

    def resolved(self) -> Resolved:
        return resolve(self.hass, self.huawei_entry_id)

    def current_settings(self, resolved: Resolved | None = None) -> dict[str, str | None]:
        resolved = resolved or self.resolved()
        values: dict[str, str | None] = {}
        for key, entity_id in resolved.settings.items():
            state = self.hass.states.get(entity_id)
            values[key] = normalize(SETTINGS_BY_KEY[key].domain, state.state if state else None)
        return values

    def current_tou(self, resolved: Resolved | None = None) -> list[str] | None:
        resolved = resolved or self.resolved()
        if not resolved.tou_entity_id:
            return None
        state = self.hass.states.get(resolved.tou_entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            return None
        return tou_from_attributes(dict(state.attributes))

    def get_backup(self, backup_id: str | None) -> dict[str, Any]:
        if not self.backups:
            raise ServiceValidationError("Aucune sauvegarde n'existe encore.")
        if backup_id is None:
            return self.backups[-1]
        for backup in self.backups:
            if backup["id"] == backup_id:
                return backup
        raise ServiceValidationError(f"Sauvegarde introuvable : {backup_id}")

    def diff(self, backup: dict[str, Any]) -> dict[str, Any]:
        resolved = self.resolved()
        current_tou = self.current_tou(resolved)
        saved_tou = backup.get("tou")
        return {
            "settings": compute_diff(backup["settings"], self.current_settings(resolved)),
            "tou": None
            if saved_tou is None or saved_tou == current_tou
            else {"saved": saved_tou, "current": current_tou},
        }

    # ----------------------------------------------------------------- backup

    async def async_backup(self, label: str | None = None) -> dict[str, Any]:
        resolved = self.resolved()
        settings = self.current_settings(resolved)
        if not any(value is not None for value in settings.values()):
            raise HomeAssistantError(
                "L'onduleur ne répond pas : aucun réglage n'est lisible, sauvegarde annulée."
            )
        backup = {
            "id": uuid.uuid4().hex[:8],
            "created": dt_util.utcnow().isoformat(),
            "label": label or "",
            "settings": settings,
            "tou": self.current_tou(resolved),
        }
        self.backups.append(backup)
        self.backups = self.backups[-MAX_BACKUPS:]
        await self._async_save()
        return backup

    async def async_delete_backup(self, backup_id: str) -> None:
        backup = self.get_backup(backup_id)
        self.backups.remove(backup)
        await self._async_save()

    # ----------------------------------------------------------------- writes

    async def async_set_tou_periods(self, periods: list[str], *, backup_first: bool = True) -> None:
        periods = [p.strip() for p in periods if p.strip()]
        if not periods:
            raise ServiceValidationError("Aucune période TOU fournie.")
        if bad := invalid_tou_periods(periods):
            raise ServiceValidationError(
                "Périodes au mauvais format (attendu HH:MM-HH:MM/1234567/+ ou -) : " + ", ".join(bad)
            )
        resolved = self.resolved()
        if not resolved.battery_device_id:
            raise HomeAssistantError("Appareil « Batteries » introuvable dans Huawei Solar.")
        if backup_first:
            await self.async_backup("Avant modification des périodes TOU")
        await self.hass.services.async_call(
            HUAWEI_DOMAIN,
            "set_tou_periods",
            {"device_id": resolved.battery_device_id, "periods": "\n".join(periods)},
            blocking=True,
        )

    async def _async_write(self, entity_id: str, domain: str, value: str) -> None:
        if domain == "number":
            await self.hass.services.async_call(
                "number", "set_value", {"entity_id": entity_id, "value": float(value)}, blocking=True
            )
        elif domain == "select":
            await self.hass.services.async_call(
                "select", "select_option", {"entity_id": entity_id, "option": value}, blocking=True
            )
        elif domain == "switch":
            service = "turn_on" if value == STATE_ON else "turn_off"
            await self.hass.services.async_call("switch", service, {"entity_id": entity_id}, blocking=True)

    async def async_restore(self, backup_id: str | None, dry_run: bool = False) -> dict[str, Any]:
        """Bring the inverter back to a backup. Only differing settings are written."""
        backup = self.get_backup(backup_id)
        if self._lock.locked():
            raise HomeAssistantError("Une restauration est déjà en cours.")
        async with self._lock:
            resolved = self.resolved()
            current = self.current_settings(resolved)
            plan = restore_plan(backup["settings"], current)
            saved_tou = backup.get("tou")
            write_tou = bool(saved_tou) and saved_tou != self.current_tou(resolved)
            result: dict[str, Any] = {
                "backup_id": backup["id"],
                "dry_run": dry_run,
                "planned": [
                    {"key": s.key, "label": s.label_fr, "from": current.get(s.key), "to": backup["settings"][s.key]}
                    for s in plan
                ],
                "tou_planned": saved_tou if write_tou else None,
                "written": [],
                "failed": [],
                "not_applied": [],
                "paused": None,
            }
            if dry_run or (not plan and not write_tou):
                return result

            # Safety copy of what is about to be overwritten.
            await self.async_backup(f"Automatique avant restauration de {backup['id']}")

            if self.pause_entity:
                pause_state = self.hass.states.get(self.pause_entity)
                if pause_state and pause_state.state == STATE_ON:
                    domain = self.pause_entity.split(".")[0]
                    await self.hass.services.async_call(
                        domain, "turn_off", {"entity_id": self.pause_entity}, blocking=True
                    )
                    result["paused"] = self.pause_entity
                    await asyncio.sleep(PAUSE_SETTLE_SECONDS)

            if write_tou:
                try:
                    await self.async_set_tou_periods(saved_tou, backup_first=False)
                    result["written"].append("tou")
                except (HomeAssistantError, ServiceValidationError) as err:
                    result["failed"].append({"key": "tou", "error": str(err)})

            for setting in plan:
                entity_id = resolved.settings[setting.key]
                try:
                    await self._async_write(entity_id, setting.domain, backup["settings"][setting.key])
                    result["written"].append(setting.key)
                except (HomeAssistantError, ServiceValidationError, ValueError) as err:
                    _LOGGER.warning("Écriture de %s impossible : %s", entity_id, err)
                    result["failed"].append({"key": setting.key, "error": str(err)})

            await asyncio.sleep(VERIFY_DELAY_SECONDS)
            result["not_applied"] = compute_diff(backup["settings"], self.current_settings())

        self._notify_restore(backup, result)
        self.hass.bus.async_fire(EVENT_RESTORED, {"entry_id": self.entry_id, **result})
        return result

    def _notify_restore(self, backup: dict[str, Any], result: dict[str, Any]) -> None:
        lines = [f"Sauvegarde du {backup['created'][:16].replace('T', ' ')} (UTC) restaurée."]
        if result["written"]:
            labels = [SETTINGS_BY_KEY[k].label_fr if k in SETTINGS_BY_KEY else "Périodes TOU" for k in result["written"]]
            lines.append("Écrit : " + ", ".join(labels) + ".")
        if result["failed"]:
            lines.append("⚠️ Échec : " + ", ".join(f["key"] for f in result["failed"]) + ".")
        if result["not_applied"]:
            lines.append(
                "⚠️ Toujours différent après relecture : "
                + ", ".join(f"{d['label']} ({d['current']} au lieu de {d['saved']})" for d in result["not_applied"])
                + "."
            )
        else:
            lines.append("✅ Relecture de l'onduleur conforme à la sauvegarde.")
        if result["paused"]:
            lines.append(f"La gestion automatique ({result['paused']}) a été mise en pause : réactive-la quand tu veux.")
        persistent_notification.async_create(
            self.hass, "\n\n".join(lines), title="Onduleur – restauration", notification_id=f"{DOMAIN}_restore"
        )


__all__ = ["Console", "SETTINGS"]
