"""Backups, restore, journal, notifications and guarded writes for one inverter.

Every write to the inverter goes through the huawei_solar integration (its
entities and services): the console never opens its own Modbus connection,
because the inverter accepts only one.

Guard rails, in the order they are applied:
1. validation (bounds announced by the inverter, formats, SOC consistency);
2. automatic backup before anything that is hard to undo;
3. the write itself, with a context marked as coming from the console;
4. a journal entry, so every change can be traced and undone.
"""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timedelta
import logging
from typing import Any
import uuid

from homeassistant.components import persistent_notification
from homeassistant.const import EVENT_CALL_SERVICE, STATE_ON
from homeassistant.core import CALLBACK_TYPE, Context, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    EVENT_ALARM,
    EXPERT_READBACK_SECONDS,
    EVENT_RESTORED,
    HUAWEI_DOMAIN,
    JOURNAL_MATCH_SECONDS,
    MAX_BACKUPS,
    MAX_JOURNAL,
    OPTIMIZER_ALERT_MIN_PV_W,
    OPTIMIZER_ALERT_MINUTES,
    OPTIMIZER_CHECK_MINUTES,
    PAUSE_SETTLE_SECONDS,
    STORAGE_VERSION,
    VERIFY_DELAY_SECONDS,
)
from . import device_access
from .i18n import lang_of, tr
from .logic import (
    EXPERT_CONFIRMATION,
    EXPERT_REGISTERS,
    SETTINGS,
    SETTINGS_BY_KEY,
    SOURCE_EXTERNAL,
    check_feed_in,
    check_force,
    check_imported_backup,
    battery_layout,
    battery_register_names,
    check_expert_write,
    expert_label,
    check_number,
    check_option,
    check_time_zone,
    drift_status,
    classify_source,
    compute_diff,
    invalid_tou_periods,
    normalize,
    optimizers_missing,
    restore_plan,
    tou_from_attributes,
    values_equal,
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
        notify_targets: list[str] | None = None,
        notify_external: bool = False,
        expert_mode: bool = False,
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.huawei_entry_id = huawei_entry_id
        self.pause_entity = pause_entity
        self.notify_targets = list(notify_targets or [])
        self.notify_external = notify_external
        self.expert_mode = expert_mode
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}"
        )
        self.backups: list[dict[str, Any]] = []
        self.journal: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()
        self.listeners: list = []
        # Contexts created by the console for its own writes.
        self._own_contexts: deque[str] = deque(maxlen=50)
        # Recent HA service calls on watched entities: entity_id -> (time, context).
        self._recent_calls: dict[str, tuple[datetime, Context]] = {}
        # Context id -> automation / script name, learnt from their start events.
        self._runs: dict[str, tuple[str, str]] = {}
        self._watched: set[str] = set()
        self._optimizer_missing_since: datetime | None = None
        self._optimizer_alert_sent = False
        # Set by __init__ right after creation (v0.4 features, see insights.py).
        self.insights: Any = None

    @property
    def lang(self) -> str:
        """Language of messages built here: French for a French server, else English."""
        return lang_of(self.hass.config.language)

    # ----------------------------------------------------------------- storage

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.backups = data.get("backups", [])
        self.journal = data.get("journal", [])

    async def _async_save(self) -> None:
        await self._store.async_save({"backups": self.backups, "journal": self.journal})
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
            raise ServiceValidationError(tr(self.lang, "Aucune sauvegarde n'existe encore."))
        if backup_id is None:
            return self.backups[-1]
        for backup in self.backups:
            if backup["id"] == backup_id:
                return backup
        raise ServiceValidationError(tr(self.lang, "Sauvegarde introuvable : {id}", id=backup_id))

    def diff(self, backup: dict[str, Any]) -> dict[str, Any]:
        resolved = self.resolved()
        current_tou = self.current_tou(resolved)
        saved_tou = backup.get("tou")
        return {
            "settings": compute_diff(backup["settings"], self.current_settings(resolved), self.lang),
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
                tr(self.lang, "L'onduleur ne répond pas : aucun réglage n'est lisible, sauvegarde annulée.")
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

    async def async_set_tou_periods(
        self, periods: list[str], *, backup_first: bool = True, context: Context | None = None
    ) -> None:
        periods = [p.strip() for p in periods if p.strip()]
        if not periods:
            raise ServiceValidationError(tr(self.lang, "Aucune période TOU fournie."))
        if bad := invalid_tou_periods(periods):
            raise ServiceValidationError(
                tr(self.lang, "Périodes au mauvais format (attendu HH:MM-HH:MM/1234567/+ ou -) : {bad}", bad=", ".join(bad))
            )
        resolved = self.resolved()
        if not resolved.battery_device_id:
            raise HomeAssistantError(tr(self.lang, "Appareil « Batteries » introuvable dans Huawei Solar."))
        if backup_first:
            await self.async_backup(tr(self.lang, "Avant modification des périodes TOU"))
        await self.hass.services.async_call(
            HUAWEI_DOMAIN,
            "set_tou_periods",
            {"device_id": resolved.battery_device_id, "periods": "\n".join(periods)},
            blocking=True,
            context=self._context(context),
        )

    def _context(self, parent: Context | None = None) -> Context:
        """A context marked as ours, so the journal can say "Console"."""
        context = Context(
            user_id=parent.user_id if parent else None,
            parent_id=parent.id if parent else None,
        )
        self._own_contexts.append(context.id)
        return context

    async def _async_write(
        self, entity_id: str, domain: str, value: str, context: Context | None = None
    ) -> None:
        context = context or self._context()
        if domain == "number":
            await self.hass.services.async_call(
                "number", "set_value", {"entity_id": entity_id, "value": float(value)},
                blocking=True, context=context,
            )
        elif domain == "select":
            await self.hass.services.async_call(
                "select", "select_option", {"entity_id": entity_id, "option": value},
                blocking=True, context=context,
            )
        elif domain == "switch":
            service = "turn_on" if value == STATE_ON else "turn_off"
            await self.hass.services.async_call(
                "switch", service, {"entity_id": entity_id}, blocking=True, context=context
            )

    async def async_restore(self, backup_id: str | None, dry_run: bool = False) -> dict[str, Any]:
        """Bring the inverter back to a backup. Only differing settings are written."""
        backup = self.get_backup(backup_id)
        if self._lock.locked():
            raise HomeAssistantError(tr(self.lang, "Une restauration est déjà en cours."))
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
                    {"key": s.key, "label": s.label(self.lang), "from": current.get(s.key), "to": backup["settings"][s.key]}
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
            await self.async_backup(tr(self.lang, "Automatique avant restauration de {id}", id=backup["id"]))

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
            result["not_applied"] = compute_diff(backup["settings"], self.current_settings(), self.lang)

        self._notify_restore(backup, result)
        self.hass.bus.async_fire(EVENT_RESTORED, {"entry_id": self.entry_id, **result})
        return result

    def _notify_restore(self, backup: dict[str, Any], result: dict[str, Any]) -> None:
        lang = self.lang
        lines = [tr(lang, "Sauvegarde du {date} (UTC) restaurée.", date=backup["created"][:16].replace("T", " "))]
        if result["written"]:
            labels = [SETTINGS_BY_KEY[k].label(lang) if k in SETTINGS_BY_KEY else tr(lang, "Périodes TOU") for k in result["written"]]
            lines.append(tr(lang, "Écrit : {items}.", items=", ".join(labels)))
        if result["failed"]:
            lines.append(tr(lang, "⚠️ Échec : {items}.", items=", ".join(f["key"] for f in result["failed"])))
        if result["not_applied"]:
            items = ", ".join(
                tr(lang, "{label} ({current} au lieu de {saved})", label=d["label"], current=d["current"], saved=d["saved"])
                for d in result["not_applied"]
            )
            lines.append(tr(lang, "⚠️ Toujours différent après relecture : {items}.", items=items))
        else:
            lines.append(tr(lang, "✅ Relecture de l'onduleur conforme à la sauvegarde."))
        if result["paused"]:
            lines.append(tr(lang, "La gestion automatique ({entity}) a été mise en pause : réactive-la quand tu veux.", entity=result["paused"]))
        persistent_notification.async_create(
            self.hass, "\n\n".join(lines), title=tr(lang, "Onduleur – restauration"), notification_id=f"{DOMAIN}_restore"
        )

    # ================================================================ v0.2 writes
    # Each public write below validates first, then backs up when the change is
    # hard to undo, and only then talks to huawei_solar.

    def _number_value(self, key: str) -> float | None:
        """Current value of a number setting, or None if unknown."""
        entity_id = self.resolved().settings.get(key)
        state = self.hass.states.get(entity_id) if entity_id else None
        value = normalize("number", state.state if state else None)
        return float(value) if value is not None else None

    async def async_set_setting(self, key: str, value: Any, context: Context | None = None) -> dict[str, Any]:
        """Write one setting after checking it against what the inverter allows."""
        setting = SETTINGS_BY_KEY.get(key)
        if setting is None:
            raise ServiceValidationError(tr(self.lang, "Réglage inconnu : {key}", key=key))
        entity_id = self.resolved().settings.get(key)
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None or state.state in ("unknown", "unavailable"):
            raise HomeAssistantError(tr(self.lang, "{label} : entité indisponible, rien n'a été écrit.", label=setting.label(self.lang)))

        if setting.domain == "number":
            try:
                number = float(value)
            except (TypeError, ValueError) as err:
                raise ServiceValidationError(tr(self.lang, "{label} : nombre attendu.", label=setting.label(self.lang))) from err
            error = check_number(number, state.attributes.get("min"), state.attributes.get("max"), self.lang)
            text = f"{number:g}"
        elif setting.domain == "select":
            text = str(value)
            error = check_option(text, state.attributes.get("options"), self.lang)
        else:
            text = "on" if str(value).lower() in ("on", "true", "1") else "off"
            error = None
        if error:
            raise ServiceValidationError(tr(self.lang, "{label} : {error}", label=setting.label(self.lang), error=error))
        before = normalize(setting.domain, state.state)
        if values_equal(setting.domain, before, normalize(setting.domain, text)):
            return {"key": key, "changed": False}
        await self._async_write(entity_id, setting.domain, text, self._context(context))
        return {"key": key, "changed": True, "from": before, "to": text}

    def _pause_warning(self) -> str | None:
        if self.pause_entity and (state := self.hass.states.get(self.pause_entity)) and state.state == STATE_ON:
            return tr(
                self.lang,
                "La gestion automatique est active : elle peut arrêter ou remplacer cette commande au prochain changement d'heures creuses / pleines.",
            )
        return None

    async def async_force_battery(
        self,
        action: str,
        power: float,
        target_soc: float | None = None,
        duration: int | None = None,
        context: Context | None = None,
    ) -> dict[str, Any]:
        """Forced charge or discharge, until a SOC or for a duration."""
        resolved = self.resolved()
        if not resolved.battery_device_id:
            raise HomeAssistantError(tr(self.lang, "Appareil « Batteries » introuvable dans Huawei Solar."))
        max_key = "max_charging_power" if action == "charge" else "max_discharging_power"
        error = check_force(
            action, power, self._number_value(max_key), target_soc, duration,
            self._number_value("discharging_cutoff_soc"),
            self.lang,
        )
        if error:
            raise ServiceValidationError(error)
        service = f"forcible_{action}" + ("_soc" if target_soc is not None else "")
        data: dict[str, Any] = {"device_id": resolved.battery_device_id, "power": int(power)}
        if target_soc is not None:
            data["target_soc"] = target_soc
        else:
            data["duration"] = duration
        await self.hass.services.async_call(
            HUAWEI_DOMAIN, service, data, blocking=True, context=self._context(context)
        )
        what = "Charge forcée" if action == "charge" else "Décharge forcée"
        if target_soc is not None:
            text = tr(self.lang, what + " à {power} W jusqu'à {soc} %", power=f"{power:g}", soc=f"{target_soc:g}")
        else:
            text = tr(self.lang, what + " à {power} W pendant {minutes} min", power=f"{power:g}", minutes=duration)
        await self._async_log_action(text, context)
        return {"service": service, "warning": self._pause_warning()}

    async def async_stop_force_battery(self, context: Context | None = None) -> None:
        resolved = self.resolved()
        if not resolved.battery_device_id:
            raise HomeAssistantError(tr(self.lang, "Appareil « Batteries » introuvable dans Huawei Solar."))
        await self.hass.services.async_call(
            HUAWEI_DOMAIN, "stop_forcible_charge", {"device_id": resolved.battery_device_id},
            blocking=True, context=self._context(context),
        )
        await self._async_log_action(tr(self.lang, "Arrêt de la charge / décharge forcée"), context)

    async def async_set_feed_in_limit(
        self, mode: str, value: float | None = None, context: Context | None = None
    ) -> dict[str, Any]:
        """Limit what the inverter sends to the grid (unlimited, zero, watts, percent).

        This is a grid-code matter: some contracts require a limit. A backup is
        taken first and the change is journalled.
        """
        resolved = self.resolved()
        if not resolved.inverter_device_id:
            raise HomeAssistantError(tr(self.lang, "Onduleur introuvable dans Huawei Solar."))
        rated = None
        if (rated_id := resolved.by_translation_key.get("rated_power")) and (
            rated_state := self.hass.states.get(rated_id)
        ):
            rated = normalize("number", rated_state.state)
        if error := check_feed_in(mode, value, float(rated) if rated else None, self.lang):
            raise ServiceValidationError(error)
        await self.async_backup(tr(self.lang, "Avant changement de la limitation d'injection"))
        data: dict[str, Any] = {"device_id": resolved.inverter_device_id}
        if mode == "unlimited":
            service, text = "reset_maximum_feed_grid_power", tr(self.lang, "illimitée")
        elif mode == "zero":
            service, text = "set_zero_power_grid_connection", tr(self.lang, "zéro injection")
        elif mode == "watts":
            service, text = "set_maximum_feed_grid_power", f"{value:g} W"
            data["power"] = int(value)  # type: ignore[arg-type]
        else:
            service, text = "set_maximum_feed_grid_power_percent", f"{value:g} %"
            data["power_percentage"] = int(value)  # type: ignore[arg-type]
        await self.hass.services.async_call(
            HUAWEI_DOMAIN, service, data, blocking=True, context=self._context(context)
        )
        await self._async_log_action(tr(self.lang, "Limitation d'injection : {text}", text=text), context)
        return {"service": service}

    # ================================================================ export / import

    def export_backups(self) -> dict[str, Any]:
        """Everything needed to rebuild the backups elsewhere (a JSON file)."""
        resolved = self.resolved()
        serial = None
        if resolved.inverter_device_id:
            from homeassistant.helpers import device_registry as dr  # noqa: PLC0415

            device = dr.async_get(self.hass).async_get(resolved.inverter_device_id)
            serial = device.serial_number if device else None
        return {
            "format": "huawei_solar_console_backups",
            "version": 1,
            "exported": dt_util.utcnow().isoformat(),
            "inverter_serial": serial,
            "backups": self.backups,
        }

    async def async_import_backups(self, data: Any) -> dict[str, Any]:
        """Add backups from an exported file. Nothing is written to the inverter."""
        if not isinstance(data, dict) or data.get("format") != "huawei_solar_console_backups":
            raise ServiceValidationError(tr(self.lang, "Ce fichier n'est pas un export de Huawei Solar Console."))
        items = data.get("backups")
        if not isinstance(items, list):
            raise ServiceValidationError(tr(self.lang, "Le fichier ne contient aucune sauvegarde."))
        known = {b["id"] for b in self.backups}
        mine = self.export_backups()["inverter_serial"]
        other = data.get("inverter_serial") and mine and data["inverter_serial"] != mine
        added, skipped, errors = 0, 0, []
        for item in items:
            if error := check_imported_backup(item, self.lang):
                errors.append(error)
                continue
            if item["id"] in known:
                skipped += 1
                continue
            label = item.get("label") or ""
            if other:
                label = tr(self.lang, "[autre onduleur {serial}] {label}", serial=data["inverter_serial"], label=label)
            self.backups.append({**item, "label": label, "imported": True})
            known.add(item["id"])
            added += 1
        self.backups.sort(key=lambda b: b["created"])
        self.backups = self.backups[-MAX_BACKUPS:]
        await self._async_save()
        if added:
            await self._async_log_action(tr(self.lang, "Import de {count} sauvegarde(s)", count=added), None)
        return {"added": added, "skipped": skipped, "errors": errors}

    # ================================================================ journal

    @callback
    def async_start(self) -> list[CALLBACK_TYPE]:
        """Start watching settings, alarms and optimizers. Returns the unsubscribers."""
        resolved = self.resolved()
        watched = list(resolved.settings.values())
        if resolved.tou_entity_id:
            watched.append(resolved.tou_entity_id)
        self._watched = set(watched)
        unsubs = [
            self.hass.bus.async_listen(EVENT_CALL_SERVICE, self._on_call_service),
            self.hass.bus.async_listen("automation_triggered", self._on_run),
            self.hass.bus.async_listen("script_started", self._on_run),
            self.hass.bus.async_listen(EVENT_ALARM, self._on_alarm),
            async_track_time_interval(
                self.hass, self._check_optimizers, timedelta(minutes=OPTIMIZER_CHECK_MINUTES)
            ),
        ]
        if watched:
            unsubs.append(async_track_state_change_event(self.hass, watched, self._on_state_change))
        return unsubs

    @callback
    def _on_run(self, event: Event) -> None:
        """Remember which automation or script owns a context."""
        kind = "automation" if event.event_type == "automation_triggered" else "script"
        self._runs[event.context.id] = (kind, event.data.get("name") or event.data.get("entity_id", "?"))
        if len(self._runs) > 300:
            self._runs.pop(next(iter(self._runs)))

    @callback
    def _on_call_service(self, event: Event) -> None:
        """Remember HA service calls aimed at a watched entity (to tell them from external changes)."""
        data = event.data.get("service_data") or {}
        targets = data.get("entity_id")
        if isinstance(targets, str):
            targets = [targets]
        now = dt_util.utcnow()
        if event.data.get("domain") == HUAWEI_DOMAIN and event.data.get("service") == "set_tou_periods":
            # huawei_solar services target a device, not an entity: map TOU to its sensor.
            targets = [self.resolved().tou_entity_id]
        for entity_id in targets or []:
            if entity_id in self._watched:
                self._recent_calls[entity_id] = (now, event.context)

    async def _async_user_name(self, user_id: str | None) -> str | None:
        if not user_id:
            return None
        user = await self.hass.auth.async_get_user(user_id)
        return user.name if user else None

    @callback
    def _on_state_change(self, event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if old is None or new is None:
            return
        entity_id = new.entity_id
        by_entity = {v: k for k, v in self.resolved().settings.items()}
        if entity_id in by_entity:
            setting = SETTINGS_BY_KEY[by_entity[entity_id]]
            before, after = normalize(setting.domain, old.state), normalize(setting.domain, new.state)
            # Becoming (un)available is a connection matter, not a change of setting.
            if before is None or after is None or values_equal(setting.domain, before, after):
                return
            key, label = setting.key, setting.label(self.lang)
        else:
            before_list = tou_from_attributes(dict(old.attributes))
            after_list = tou_from_attributes(dict(new.attributes))
            if not before_list or not after_list or before_list == after_list:
                return
            key, label = "tou", tr(self.lang, "Périodes TOU")
            before, after = ", ".join(before_list), ", ".join(after_list)

        # Who asked? huawei_solar refreshes the value a few seconds after the
        # write, with a fresh context, so the recent service call is the best clue.
        context = new.context
        call = self._recent_calls.pop(entity_id, None)
        if call and (dt_util.utcnow() - call[0]).total_seconds() <= JOURNAL_MATCH_SECONDS:
            context, matched = call[1], True
        else:
            matched = context.user_id is not None or context.parent_id is not None
        self.hass.async_create_task(
            self._async_record_change(key, label, before, after, context, matched)
        )

    async def _async_record_change(
        self, key: str, label: str, before: str, after: str, context: Context, matched: bool
    ) -> None:
        run = self._runs.get(context.id) or (self._runs.get(context.parent_id) if context.parent_id else None)
        from_console = context.id in self._own_contexts
        source, who = classify_source(
            from_console=from_console,
            matched_call=matched or from_console,
            automation_name=run[1] if run and run[0] == "automation" else None,
            script_name=run[1] if run and run[0] == "script" else None,
            user_name=await self._async_user_name(context.user_id),
            lang=self.lang,
        )
        await self._async_add_journal(
            {
                "time": dt_util.utcnow().isoformat(),
                "key": key,
                "label": label,
                "from": before,
                "to": after,
                "source": source,
                "who": who,
            }
        )
        if source == SOURCE_EXTERNAL and self.notify_external:
            await self.async_notify(
                tr(self.lang, "Onduleur : réglage changé hors Home Assistant"),
                tr(self.lang, "{label} : {before} → {after}. Vérifie FusionSolar ou l'app SUN2000.", label=label, before=before, after=after),
            )

    async def _async_log_action(self, text: str, context: Context | None) -> None:
        """Journal an action that is not a setting (forced charge, feed-in, import…)."""
        await self._async_add_journal(
            {
                "time": dt_util.utcnow().isoformat(),
                "key": "action",
                "label": text,
                "from": None,
                "to": None,
                "source": "console",
                "who": tr(self.lang, "Console ({user})", user=name) if (name := await self._async_user_name(context.user_id if context else None)) else tr(self.lang, "Console"),
            }
        )

    async def _async_add_journal(self, entry: dict[str, Any]) -> None:
        self.journal.append(entry)
        self.journal = self.journal[-MAX_JOURNAL:]
        await self._async_save()

    # ================================================================ notifications

    async def async_notify(self, title: str, message: str) -> int:
        """Send to every configured notify service. Returns how many were reached."""
        sent = 0
        for target in self.notify_targets:
            service = target.removeprefix("notify.")
            if not self.hass.services.has_service("notify", service):
                _LOGGER.warning("Service de notification introuvable : notify.%s", service)
                continue
            try:
                await self.hass.services.async_call(
                    "notify", service, {"title": title, "message": message}, blocking=True
                )
                sent += 1
            except HomeAssistantError as err:
                _LOGGER.warning("Notification vers notify.%s impossible : %s", service, err)
        return sent

    @callback
    def _on_alarm(self, event: Event) -> None:
        if self.notify_targets:
            self.hass.async_create_task(
                self.async_notify(
                    tr(self.lang, "⚠️ Alarme onduleur"),
                    f"{event.data.get('name')} : {event.data.get('alarm')}",
                )
            )

    @callback
    def _check_optimizers(self, now: datetime | None = None) -> None:
        """Alert once when optimizers stay offline in daylight."""
        resolved = self.resolved()
        online = self.hass.states.get(resolved.online_optimizers_entity_id or "")
        pv_id = resolved.by_translation_key.get("input_power")
        pv = self.hass.states.get(pv_id) if pv_id else None
        pv_w = None
        if pv is not None:
            try:
                factor = 1000 if pv.attributes.get("unit_of_measurement") == "kW" else 1
                pv_w = str(float(pv.state) * factor)
            except ValueError:
                pv_w = None
        missing = optimizers_missing(
            online.state if online else None, len(resolved.optimizers), pv_w, OPTIMIZER_ALERT_MIN_PV_W
        )
        current = dt_util.utcnow()
        if not missing:
            self._optimizer_missing_since = None
            self._optimizer_alert_sent = False
            return
        self._optimizer_missing_since = self._optimizer_missing_since or current
        waited = (current - self._optimizer_missing_since).total_seconds() / 60
        if waited >= OPTIMIZER_ALERT_MINUTES and not self._optimizer_alert_sent:
            self._optimizer_alert_sent = True
            self.hass.async_create_task(
                self.async_notify(
                    tr(self.lang, "⚠️ Optimiseurs hors ligne"),
                    tr(
                        self.lang,
                        "{missing} optimiseur(s) sur {known} ne répondent plus depuis {minutes} min alors que les panneaux produisent.",
                        missing=missing, known=len(resolved.optimizers), minutes=int(waited),
                    ),
                )
            )

    # ================================================================ v0.3 direct reads
    # These borrow huawei_solar's connection (see device_access.py).

    def _device(self) -> Any:
        return device_access.inverter_device(self.hass, self.huawei_entry_id)

    async def async_battery_details(self) -> dict[str, Any]:
        """Units (towers) and packs as the inverter declares them."""
        values, unreadable = await device_access.read_registers(self._device(), battery_register_names())
        layout = battery_layout(values, self.lang)
        layout["unreadable"] = len(unreadable)
        layout["raw"] = {k: v for k, v in values.items() if k in EXPERT_REGISTERS}
        layout["expert_mode"] = self.expert_mode
        layout["expert_registers"] = {
            k: {"address": v[0], "min": v[1], "max": v[2], "label": expert_label(k, self.lang)} for k, v in EXPERT_REGISTERS.items()
        }
        return layout

    async def async_alarm_history(self, days: int = 30) -> dict[str, Any]:
        return {"days": days, "alarms": await device_access.alarm_history(self._device(), days, self.lang)}

    async def async_clock(self) -> dict[str, Any]:
        clock = await device_access.read_clock(self._device())
        clock["status"] = drift_status(clock["drift_seconds"])
        return clock

    async def async_set_time_zone(self, minutes: int, context: Context | None = None) -> dict[str, Any]:
        """Write the inverter time zone (minutes from UTC). The clock itself is set by the dongle."""
        if error := check_time_zone(minutes, self.lang):
            raise ServiceValidationError(error)
        device = self._device()
        before = (await device_access.read_clock(device))["time_zone_minutes"]
        if before == minutes:
            return {"changed": False}
        if not await device_access.write_time_zone(device, minutes):
            raise HomeAssistantError(tr(self.lang, "L'onduleur a refusé le changement de fuseau horaire."))
        await self._async_log_action(tr(self.lang, "Fuseau horaire de l'onduleur : {before} → {after} min", before=before, after=minutes), context)
        return {"changed": True, "from": before, "to": minutes}

    async def async_expert_battery_write(
        self, register: str, value: int, confirmation: str, context: Context | None = None
    ) -> dict[str, Any]:
        """Declare a new battery or pack (expert mode only). See logic.check_expert_write.

        Steps: expert mode on + typed confirmation; fresh read of the battery
        registers; guard rails; backup of the settings and of the old value;
        write; read back after a few seconds; automatic undo if the read-back
        differs; journal and persistent notification.
        """
        if not self.expert_mode:
            raise ServiceValidationError(
                tr(self.lang, "Mode expert désactivé : Paramètres › Appareils et services › Huawei Solar Console › Configurer.")
            )
        if (confirmation or "").strip().upper() != EXPERT_CONFIRMATION:
            raise ServiceValidationError(tr(self.lang, "Confirmation manquante : tape « {word} ».", word=EXPERT_CONFIRMATION))
        device = self._device()
        current, _ = await device_access.read_registers(device, list(EXPERT_REGISTERS))
        if error := check_expert_write(register, value, current, self.lang):
            raise ServiceValidationError(error)
        label = expert_label(register, self.lang)
        before = current[register]
        await self.async_backup(tr(self.lang, "Avant écriture experte : {label}", label=label))
        if not await device_access.write_expert(device, register, value, self.lang):
            raise HomeAssistantError(tr(self.lang, "L'onduleur n'a pas confirmé l'écriture."))
        await asyncio.sleep(EXPERT_READBACK_SECONDS)
        readback = (await device_access.read_registers(device, [register]))[0].get(register)
        ok = str(readback) == str(value) or (isinstance(readback, str) and readback.upper().endswith("LUNA2000") and value == 2)
        undone = False
        if not ok:
            # Put the slot back as it was (it was empty, so this cannot harm a battery in use).
            try:
                await device_access.write_expert(device, register, 0, self.lang)
                undone = True
            except HomeAssistantError as err:
                _LOGGER.error("Annulation de %s impossible : %s", register, err)
        text = tr(self.lang, "Écriture experte {label} : {before} → {value}", label=label, before=before, value=value)
        if not ok:
            text += tr(self.lang, " ; relu {readback}, annulée" if undone else " ; relu {readback}", readback=readback)
        await self._async_log_action(text, context)
        persistent_notification.async_create(
            self.hass,
            ("✅ " if ok else "⚠️ ") + text + ".\n\n" + tr(self.lang, "Vérifie l'onglet Batterie, puis la production et la charge dans les heures qui viennent."),
            title=tr(self.lang, "Onduleur – mode expert"),
            notification_id=f"{DOMAIN}_expert",
        )
        return {"register": register, "written": value, "readback": readback, "ok": ok, "undone": undone}

__all__ = ["Console", "SETTINGS"]
