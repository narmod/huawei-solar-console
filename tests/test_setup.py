"""Full setup of the integration and its v0.4 websocket commands (fake huawei_solar)."""

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockModule, mock_integration
from homeassistant.config_entries import ConfigEntryState
from unittest.mock import patch
from tests.test_console import _setup_registry


async def test_setup(hass: HomeAssistant, hass_ws_client, enable_custom_integrations) -> None:
    mock_integration(hass, MockModule('huawei_solar'))
    huawei_id = _setup_registry(hass)
    huawei = hass.config_entries.async_get_entry(huawei_id)
    huawei.mock_state(hass, ConfigEntryState.LOADED)
    hass.config.components.update({"huawei_solar", "frontend", "panel_custom"})
    entry = MockConfigEntry(domain="huawei_solar_console", data={"huawei_entry_id": huawei_id}, options={"hc_periods": "00:56-06:56"})
    entry.add_to_hass(hass)
    with patch("homeassistant.components.panel_custom.async_register_panel"):
        assert await async_setup_component(hass, "http", {})
        assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "huawei_solar_console/setup_status"})
    msg = await client.receive_json()
    assert msg["success"], msg
    await client.send_json({"id": 2, "type": "huawei_solar_console/diagnosis"})
    msg = await client.receive_json()
    await client.send_json({"id": 3, "type": "huawei_solar_console/info"})
    msg = await client.receive_json()
    assert msg["success"] and msg["result"]["hc_periods"] == "00:56-06:56"
    assert hass.services.has_service("huawei_solar_console", "start_holiday")
