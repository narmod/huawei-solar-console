"""Huawei Solar Console: an inverter console on top of the huawei_solar integration."""

from __future__ import annotations

from pathlib import Path

import voluptuous as vol

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ConfigEntryNotReady, ServiceValidationError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.typing import ConfigType

from . import websocket
from .console import Console
from .insights import Insights
from .const import (
    ATTR_ACTION,
    ATTR_BACKUP_ID,
    ATTR_CONFIG_ENTRY_ID,
    ATTR_CONFIRMATION,
    ATTR_MINUTES,
    ATTR_REGISTER,
    ATTR_DATA,
    ATTR_DRY_RUN,
    ATTR_DURATION,
    ATTR_KEY,
    ATTR_LABEL,
    ATTR_MODE,
    ATTR_PERIODS,
    ATTR_POWER,
    ATTR_TARGET_SOC,
    ATTR_VALUE,
    ATTR_MONTH,
    ATTR_RESERVE_SOC,
    ATTR_UNTIL,
    CONF_HC_PERIODS,
    SERVICE_BATTERY_SNAPSHOT,
    SERVICE_MONTHLY_REPORT,
    SERVICE_START_HOLIDAY,
    SERVICE_STOP_HOLIDAY,
    CONF_EXPERT_MODE,
    CONF_HUAWEI_ENTRY_ID,
    CONF_NOTIFY_EXTERNAL,
    CONF_NOTIFY_TARGETS,
    CONF_PAUSE_ENTITY,
    DOMAIN,
    HUAWEI_DOMAIN,
    PANEL_COMPONENT,
    PANEL_FILE,
    PANEL_STATIC_URL,
    PANEL_URL_PATH,
    SERVICE_BACKUP,
    SERVICE_DELETE_BACKUP,
    SERVICE_EXPERT_WRITE,
    SERVICE_EXPORT_BACKUPS,
    SERVICE_FORCE_BATTERY,
    SERVICE_IMPORT_BACKUPS,
    SERVICE_LIST_BACKUPS,
    SERVICE_RESTORE,
    SERVICE_SEARCH_OPTIMIZERS,
    SERVICE_SET_FEED_IN_LIMIT,
    SERVICE_SET_SETTING,
    SERVICE_SET_TIME_ZONE,
    SERVICE_SET_TOU_PERIODS,
    SERVICE_STOP_FORCE_BATTERY,
    SERVICE_TEST_NOTIFICATION,
    VERSION,
)
from .i18n import lang_of, tr
from .logic import EXPERT_REGISTERS, FEED_IN_MODES, FORCE_ACTIONS, SETTINGS_BY_KEY

PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type ConsoleConfigEntry = ConfigEntry[Console]

_ENTRY = {vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register services, websocket commands and the panel files."""
    websocket.async_register(hass)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(PANEL_STATIC_URL, str(Path(__file__).parent / "www"), False)]
    )

    def _console(call: ServiceCall) -> Console:
        return get_console(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))

    async def backup(call: ServiceCall) -> ServiceResponse:
        return await _console(call).async_backup(call.data.get(ATTR_LABEL))

    async def restore(call: ServiceCall) -> ServiceResponse:
        return await _console(call).async_restore(
            call.data.get(ATTR_BACKUP_ID), call.data.get(ATTR_DRY_RUN, False)
        )

    async def list_backups(call: ServiceCall) -> ServiceResponse:
        console = _console(call)
        return {
            "backups": [
                {**b, "differences": len(console.diff(b)["settings"])} for b in reversed(console.backups)
            ]
        }

    async def delete_backup(call: ServiceCall) -> None:
        await _console(call).async_delete_backup(call.data[ATTR_BACKUP_ID])

    async def set_tou_periods(call: ServiceCall) -> None:
        await _console(call).async_set_tou_periods(
            call.data[ATTR_PERIODS].replace(",", "\n").splitlines(), context=call.context
        )

    async def set_setting(call: ServiceCall) -> ServiceResponse:
        return await _console(call).async_set_setting(call.data[ATTR_KEY], call.data[ATTR_VALUE], call.context)

    async def force_battery(call: ServiceCall) -> ServiceResponse:
        return await _console(call).async_force_battery(
            call.data[ATTR_ACTION],
            call.data[ATTR_POWER],
            call.data.get(ATTR_TARGET_SOC),
            call.data.get(ATTR_DURATION),
            call.context,
        )

    async def stop_force_battery(call: ServiceCall) -> None:
        await _console(call).async_stop_force_battery(call.context)

    async def set_feed_in_limit(call: ServiceCall) -> ServiceResponse:
        return await _console(call).async_set_feed_in_limit(
            call.data[ATTR_MODE], call.data.get(ATTR_VALUE), call.context
        )

    async def export_backups(call: ServiceCall) -> ServiceResponse:
        return _console(call).export_backups()

    async def import_backups(call: ServiceCall) -> ServiceResponse:
        return await _console(call).async_import_backups(call.data[ATTR_DATA])

    async def set_time_zone(call: ServiceCall) -> ServiceResponse:
        return await _console(call).async_set_time_zone(call.data[ATTR_MINUTES], call.context)

    async def expert_battery_write(call: ServiceCall) -> ServiceResponse:
        return await _console(call).async_expert_battery_write(
            call.data[ATTR_REGISTER], call.data[ATTR_VALUE], call.data[ATTR_CONFIRMATION], call.context
        )

    async def test_notification(call: ServiceCall) -> ServiceResponse:
        console = _console(call)
        if not console.notify_targets:
            raise ServiceValidationError(
                tr(console.lang, "Aucun service de notification choisi : Paramètres > Appareils et services > Huawei Solar Console > Configurer.")
            )
        sent = await console.async_notify(
            tr(console.lang, "Onduleur : test"), tr(console.lang, "Les notifications de la console fonctionnent ✅")
        )
        return {"sent": sent, "targets": console.notify_targets}

    async def search_optimizers(call: ServiceCall) -> None:
        raise ServiceValidationError(
            tr(
                lang_of(hass.config.language),
                "Pas encore disponible : la commande de recherche d'optimiseurs n'est pas documentée par Huawei. Elle sera ajoutée après capture du trafic de l'app SUN2000.",
            )
        )

    hass.services.async_register(
        DOMAIN, SERVICE_BACKUP, backup,
        schema=vol.Schema({**_ENTRY, vol.Optional(ATTR_LABEL): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_RESTORE, restore,
        schema=vol.Schema(
            {**_ENTRY, vol.Optional(ATTR_BACKUP_ID): cv.string, vol.Optional(ATTR_DRY_RUN, default=False): cv.boolean}
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_LIST_BACKUPS, list_backups,
        schema=vol.Schema(_ENTRY), supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_DELETE_BACKUP, delete_backup,
        schema=vol.Schema({**_ENTRY, vol.Required(ATTR_BACKUP_ID): cv.string}),
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_TOU_PERIODS, set_tou_periods,
        schema=vol.Schema({**_ENTRY, vol.Required(ATTR_PERIODS): cv.string}),
    )
    hass.services.async_register(DOMAIN, SERVICE_SEARCH_OPTIMIZERS, search_optimizers, schema=vol.Schema(_ENTRY))
    hass.services.async_register(
        DOMAIN, SERVICE_SET_SETTING, set_setting,
        schema=vol.Schema(
            {**_ENTRY, vol.Required(ATTR_KEY): vol.In(list(SETTINGS_BY_KEY)), vol.Required(ATTR_VALUE): vol.Any(str, int, float, bool)}
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_FORCE_BATTERY, force_battery,
        schema=vol.Schema(
            {
                **_ENTRY,
                vol.Required(ATTR_ACTION): vol.In(FORCE_ACTIONS),
                vol.Required(ATTR_POWER): vol.All(vol.Coerce(float), vol.Range(min=1)),
                vol.Exclusive(ATTR_TARGET_SOC, "until"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
                vol.Exclusive(ATTR_DURATION, "until"): vol.All(vol.Coerce(int), vol.Range(min=1, max=1440)),
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(DOMAIN, SERVICE_STOP_FORCE_BATTERY, stop_force_battery, schema=vol.Schema(_ENTRY))
    hass.services.async_register(
        DOMAIN, SERVICE_SET_FEED_IN_LIMIT, set_feed_in_limit,
        schema=vol.Schema(
            {**_ENTRY, vol.Required(ATTR_MODE): vol.In(FEED_IN_MODES), vol.Optional(ATTR_VALUE): vol.Coerce(float)}
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_EXPORT_BACKUPS, export_backups,
        schema=vol.Schema(_ENTRY), supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_IMPORT_BACKUPS, import_backups,
        schema=vol.Schema({**_ENTRY, vol.Required(ATTR_DATA): dict}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_TEST_NOTIFICATION, test_notification,
        schema=vol.Schema(_ENTRY), supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_TIME_ZONE, set_time_zone,
        schema=vol.Schema({**_ENTRY, vol.Required(ATTR_MINUTES): vol.Coerce(int)}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    # ---- v0.4: holiday mode, battery health snapshot, monthly report
    async def start_holiday(call: ServiceCall) -> ServiceResponse:
        return await _console(call).insights.async_start_holiday(
            call.data.get(ATTR_UNTIL), call.data.get(ATTR_RESERVE_SOC), call.context
        )

    async def stop_holiday(call: ServiceCall) -> ServiceResponse:
        return await _console(call).insights.async_stop_holiday(call.context)

    async def battery_snapshot(call: ServiceCall) -> ServiceResponse:
        return await _console(call).insights.async_take_snapshot()

    async def monthly_report(call: ServiceCall) -> ServiceResponse:
        return await _console(call).insights.async_monthly_report(call.data.get(ATTR_MONTH))

    hass.services.async_register(
        DOMAIN, SERVICE_START_HOLIDAY, start_holiday,
        schema=vol.Schema(
            {
                **_ENTRY,
                vol.Optional(ATTR_UNTIL): cv.date,
                vol.Optional(ATTR_RESERVE_SOC): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_STOP_HOLIDAY, stop_holiday,
        schema=vol.Schema(_ENTRY), supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_BATTERY_SNAPSHOT, battery_snapshot,
        schema=vol.Schema(_ENTRY), supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_MONTHLY_REPORT, monthly_report,
        schema=vol.Schema({**_ENTRY, vol.Optional(ATTR_MONTH): vol.Match(r"^\d{4}-\d{2}$")}),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_EXPERT_WRITE, expert_battery_write,
        schema=vol.Schema(
            {
                **_ENTRY,
                vol.Required(ATTR_REGISTER): vol.In(list(EXPERT_REGISTERS)),
                vol.Required(ATTR_VALUE): vol.Coerce(int),
                vol.Required(ATTR_CONFIRMATION): cv.string,
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


def get_console(hass: HomeAssistant, entry_id: str | None = None) -> Console:
    """Return the console of an entry, or the only loaded one."""
    entries = [
        e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED
    ]
    if entry_id:
        entries = [e for e in entries if e.entry_id == entry_id]
    if not entries:
        raise ServiceValidationError(tr(lang_of(hass.config.language), "Aucune console onduleur chargée."))
    if len(entries) > 1:
        raise ServiceValidationError(tr(lang_of(hass.config.language), "Plusieurs onduleurs : précise config_entry_id."))
    return entries[0].runtime_data


async def async_setup_entry(hass: HomeAssistant, entry: ConsoleConfigEntry) -> bool:
    huawei_entry = hass.config_entries.async_get_entry(entry.data[CONF_HUAWEI_ENTRY_ID])
    if huawei_entry is None or huawei_entry.domain != HUAWEI_DOMAIN:
        raise ConfigEntryNotReady("L'intégration Huawei Solar suivie est introuvable.")
    if huawei_entry.state is not ConfigEntryState.LOADED:
        raise ConfigEntryNotReady("Huawei Solar n'est pas encore prête.")

    console = Console(
        hass,
        entry.entry_id,
        huawei_entry.entry_id,
        entry.options.get(CONF_PAUSE_ENTITY, entry.data.get(CONF_PAUSE_ENTITY)),
        entry.options.get(CONF_NOTIFY_TARGETS, []),
        entry.options.get(CONF_NOTIFY_EXTERNAL, False),
        entry.options.get(CONF_EXPERT_MODE, False),
    )
    await console.async_load()
    # v0.4 history-based features (diagnosis, battery health, report, holiday...).
    console.insights = Insights(console, entry.options.get(CONF_HC_PERIODS, ""))
    await console.insights.async_load()
    entry.runtime_data = console
    # Journal, alarm notifications and optimizer watch; stopped when unloaded.
    for unsub in console.async_start():
        entry.async_on_unload(unsub)
    # Daily battery snapshot and panel check, holiday return timer.
    for unsub in console.insights.async_start():
        entry.async_on_unload(unsub)

    if PANEL_URL_PATH not in hass.data.get(frontend.DATA_PANELS, {}):
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=PANEL_URL_PATH,
            webcomponent_name=PANEL_COMPONENT,
            # Sidebar title in the server language (French or English).
            sidebar_title=tr(lang_of(hass.config.language), "Onduleur"),
            sidebar_icon="mdi:solar-power-variant",
            module_url=f"{PANEL_STATIC_URL}/{PANEL_FILE}?v={VERSION}",
            require_admin=True,
            config={"entry_id": entry.entry_id},
        )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConsoleConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConsoleConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded and not [
        e for e in hass.config_entries.async_entries(DOMAIN)
        if e.entry_id != entry.entry_id and e.state is ConfigEntryState.LOADED
    ]:
        frontend.async_remove_panel(hass, PANEL_URL_PATH)
    return unloaded
