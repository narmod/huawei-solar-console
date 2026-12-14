"""Config flow: pick the Huawei Solar inverter to follow."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .analysis import parse_hc_periods

from .const import (
    CONF_EXPERT_MODE,
    CONF_HC_PERIODS,
    CONF_HUAWEI_ENTRY_ID,
    CONF_NOTIFY_EXTERNAL,
    CONF_NOTIFY_TARGETS,
    CONF_PAUSE_ENTITY,
    DOMAIN,
    HUAWEI_DOMAIN,
)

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
    """Pause switch for restores, and where to send notifications."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            _, problem = parse_hc_periods(user_input.get(CONF_HC_PERIODS, ""))
            if problem:
                errors[CONF_HC_PERIODS] = "bad_hc_periods"
            else:
                return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        current = options.get(CONF_PAUSE_ENTITY, self.config_entry.data.get(CONF_PAUSE_ENTITY))
        # Phones (mobile_app_*) and any other notify service; the generic ones are left out.
        notify_services = sorted(
            name
            for name in self.hass.services.async_services_for_domain("notify")
            if name not in ("send_message", "persistent_notification")
        )
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_PAUSE_ENTITY,
                    description={"suggested_value": current} if current else None,
                ): PAUSE_SELECTOR,
                vol.Optional(
                    CONF_NOTIFY_TARGETS, default=options.get(CONF_NOTIFY_TARGETS, [])
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=notify_services, multiple=True, custom_value=True
                    )
                ),
                vol.Optional(
                    CONF_NOTIFY_EXTERNAL, default=options.get(CONF_NOTIFY_EXTERNAL, False)
                ): selector.BooleanSelector(),
                # Off-peak hours (monthly report, simulator), e.g. "00:56-06:56, 14:56-16:56".
                vol.Optional(
                    CONF_HC_PERIODS,
                    description={"suggested_value": options.get(CONF_HC_PERIODS, "")},
                ): selector.TextSelector(),
                # Expert mode: declaring a new battery from Home Assistant. Off by default.
                vol.Optional(
                    CONF_EXPERT_MODE, default=options.get(CONF_EXPERT_MODE, False)
                ): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
