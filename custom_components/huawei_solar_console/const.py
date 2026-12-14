"""Constants for Huawei Solar Console."""

from __future__ import annotations

DOMAIN = "huawei_solar_console"
HUAWEI_DOMAIN = "huawei_solar"
VERSION = "0.1.0"

CONF_HUAWEI_ENTRY_ID = "huawei_entry_id"
CONF_PAUSE_ENTITY = "pause_entity"

STORAGE_VERSION = 1
MAX_BACKUPS = 30

PANEL_URL_PATH = "huawei-solar-console"
PANEL_COMPONENT = "huawei-solar-console-panel"
PANEL_STATIC_URL = "/huawei_solar_console_static"
PANEL_FILE = "huawei-solar-console-panel.js"

EVENT_ALARM = f"{DOMAIN}_alarm"
EVENT_RESTORED = f"{DOMAIN}_restored"

# Seconds to wait after pausing the automation, and before re-reading the inverter.
PAUSE_SETTLE_SECONDS = 10
VERIFY_DELAY_SECONDS = 20

SERVICE_BACKUP = "backup"
SERVICE_RESTORE = "restore"
SERVICE_LIST_BACKUPS = "list_backups"
SERVICE_DELETE_BACKUP = "delete_backup"
SERVICE_SET_TOU_PERIODS = "set_tou_periods"
SERVICE_SEARCH_OPTIMIZERS = "search_optimizers"

ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_BACKUP_ID = "backup_id"
ATTR_LABEL = "label"
ATTR_DRY_RUN = "dry_run"
ATTR_PERIODS = "periods"
