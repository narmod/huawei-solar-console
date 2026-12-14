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
from .const import (
    ATTR_BACKUP_ID,
    ATTR_CONFIG_ENTRY_ID,
    ATTR_DRY_RUN,
    ATTR_LABEL,
    ATTR_PERIODS,
    CONF_HUAWEI_ENTRY_ID,
    CONF_PAUSE_ENTITY,
    DOMAIN,
    HUAWEI_DOMAIN,
    PANEL_COMPONENT,
    PANEL_FILE,
    PANEL_STATIC_URL,
    PANEL_URL_PATH,
    SERVICE_BACKUP,
    SERVICE_DELETE_BACKUP,
    SERVICE_LIST_BACKUPS,
    SERVICE_RESTORE,
    SERVICE_SEARCH_OPTIMIZERS,
    SERVICE_SET_TOU_PERIODS,
    VERSION,
)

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
        await _console(call).async_set_tou_periods(call.data[ATTR_PERIODS].replace(",", "\n").splitlines())

    async def search_optimizers(call: ServiceCall) -> None:
        raise ServiceValidationError(
            "Pas encore disponible : la commande de recherche d'optimiseurs n'est pas documentée "
            "par Huawei. Elle sera ajoutée après capture du trafic de l'app SUN2000."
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
    return True


def get_console(hass: HomeAssistant, entry_id: str | None = None) -> Console:
    """Return the console of an entry, or the only loaded one."""
    entries = [
        e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED
    ]
    if entry_id:
        entries = [e for e in entries if e.entry_id == entry_id]
    if not entries:
        raise ServiceValidationError("Aucune console onduleur chargée.")
    if len(entries) > 1:
        raise ServiceValidationError("Plusieurs onduleurs : précise config_entry_id.")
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
    )
    await console.async_load()
    entry.runtime_data = console

    if PANEL_URL_PATH not in hass.data.get(frontend.DATA_PANELS, {}):
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=PANEL_URL_PATH,
            webcomponent_name=PANEL_COMPONENT,
            sidebar_title="Onduleur",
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
