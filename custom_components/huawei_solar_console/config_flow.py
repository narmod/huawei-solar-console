"""Config flow: pick the Huawei Solar inverter to follow."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import CONF_HUAWEI_ENTRY_ID, CONF_PAUSE_ENTITY, DOMAIN, HUAWEI_DOMAIN

PAUSE_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["input_boolean", "switch", "automation"])
)


class HuaweiSolarConsoleConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create one console per huawei_solar inverter."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        huawei_entries = self.hass.config_entries.async_entries(HUAWEI_DOMAIN)
        if not huawei_entries:
            return self.async_abort(reason="no_huawei_solar")

        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_HUAWEI_ENTRY_ID])
            self._abort_if_unique_id_configured()
            title = next(
                (e.title for e in huawei_entries if e.entry_id == user_input[CONF_HUAWEI_ENTRY_ID]),
                "Huawei",
            )
            return self.async_create_entry(title=f"Console {title}", data=user_input)

        options = [selector.SelectOptionDict(value=e.entry_id, label=e.title) for e in huawei_entries]
        schema = vol.Schema(
            {
                vol.Required(CONF_HUAWEI_ENTRY_ID, default=options[0]["value"]): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options)
                ),
                vol.Optional(CONF_PAUSE_ENTITY): PAUSE_SELECTOR,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return HuaweiSolarConsoleOptionsFlow()


class HuaweiSolarConsoleOptionsFlow(OptionsFlow):
    """Change the automation that is paused during a restore."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(
            CONF_PAUSE_ENTITY, self.config_entry.data.get(CONF_PAUSE_ENTITY)
        )
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_PAUSE_ENTITY,
                    description={"suggested_value": current} if current else None,
                ): PAUSE_SELECTOR,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
