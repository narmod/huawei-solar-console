"""Constants for Huawei Solar Console."""

from __future__ import annotations

DOMAIN = "huawei_solar_console"
HUAWEI_DOMAIN = "huawei_solar"
VERSION = "0.4.0"

CONF_HUAWEI_ENTRY_ID = "huawei_entry_id"
CONF_PAUSE_ENTITY = "pause_entity"
CONF_NOTIFY_TARGETS = "notify_targets"  # notify services, e.g. ["mobile_app_phone"]
CONF_NOTIFY_EXTERNAL = "notify_external_changes"  # warn when a setting changes outside HA
CONF_EXPERT_MODE = "expert_mode"  # battery declaration writes, off by default
CONF_HC_PERIODS = "hc_periods"  # off-peak hours, e.g. "00:56-06:56, 14:56-16:56"

STORAGE_VERSION = 1
MAX_BACKUPS = 30
MAX_JOURNAL = 300  # change journal entries kept in .storage

# A write requested in HA is matched with the state change that follows it
# during this many seconds (huawei_solar refreshes the value a bit later).
JOURNAL_MATCH_SECONDS = 90

# Optimizer watch: alert when fewer optimizers are online than known, for this
# long, while the panels produce at least this DC power (so not at night).
OPTIMIZER_ALERT_MINUTES = 30
OPTIMIZER_ALERT_MIN_PV_W = 300
OPTIMIZER_CHECK_MINUTES = 5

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
SERVICE_SET_SETTING = "set_setting"
SERVICE_FORCE_BATTERY = "force_battery"
SERVICE_STOP_FORCE_BATTERY = "stop_force_battery"
SERVICE_SET_FEED_IN_LIMIT = "set_feed_in_limit"
SERVICE_EXPORT_BACKUPS = "export_backups"
SERVICE_IMPORT_BACKUPS = "import_backups"
SERVICE_TEST_NOTIFICATION = "test_notification"
SERVICE_SET_TIME_ZONE = "set_time_zone"
SERVICE_EXPERT_WRITE = "expert_battery_write"

# Seconds between an expert write and the read-back that checks it.
EXPERT_READBACK_SECONDS = 5

ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_BACKUP_ID = "backup_id"
ATTR_LABEL = "label"
ATTR_DRY_RUN = "dry_run"
ATTR_PERIODS = "periods"
ATTR_KEY = "key"
ATTR_VALUE = "value"
ATTR_ACTION = "action"
ATTR_POWER = "power"
ATTR_TARGET_SOC = "target_soc"
ATTR_DURATION = "duration"
ATTR_MODE = "mode"
ATTR_DATA = "data"
ATTR_MINUTES = "minutes"
ATTR_REGISTER = "register"
ATTR_CONFIRMATION = "confirmation"
ATTR_DAYS = "days"

# v0.4 services and attributes
SERVICE_START_HOLIDAY = "start_holiday"
SERVICE_STOP_HOLIDAY = "stop_holiday"
SERVICE_BATTERY_SNAPSHOT = "battery_snapshot"
SERVICE_MONTHLY_REPORT = "monthly_report"
ATTR_UNTIL = "until"
ATTR_RESERVE_SOC = "reserve_soc"
ATTR_MONTH = "month"
