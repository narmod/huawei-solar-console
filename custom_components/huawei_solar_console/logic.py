"""Pure logic for Huawei Solar Console (no Home Assistant imports, unit-testable)."""

from __future__ import annotations

from dataclasses import dataclass
import re

UNAVAILABLE_STATES = {None, "", "unknown", "unavailable"}
NO_ALARM_STATES = UNAVAILABLE_STATES | {"None", "none", "Aucune", "No alarm"}

NUMBER_TOLERANCE = 0.05

TOU_PERIOD_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-4]):[0-5]\d/[1-7]{1,7}/[+-]$")


@dataclass(frozen=True)
class Setting:
    """A writable inverter/battery setting exposed by the huawei_solar integration."""

    key: str
    translation_key: str
    domain: str  # number, select or switch
    label_fr: str
    label_en: str


# Order matters: the working mode is written last, so that the periods and limits
# it depends on are already in place.
SETTINGS: tuple[Setting, ...] = (
    Setting("excess_pv_tou", "storage_excess_pv_energy_use_in_tou", "select",
            "Surplus PV en mode TOU", "Excess PV energy use in TOU"),
    Setting("capacity_control_mode", "storage_capacity_control_mode", "select",
            "Mode de contrôle de capacité", "Capacity control mode"),
    Setting("charge_from_grid", "storage_charge_from_grid_function", "switch",
            "Charge depuis le réseau", "Charge from grid"),
    Setting("ess_low_power", "storage_ess_low_power", "switch",
            "Faible puissance ESS", "ESS low power"),
    Setting("charging_cutoff_soc", "storage_charging_cutoff_capacity", "number",
            "SOC de fin de charge", "End-of-charge SOC"),
    Setting("discharging_cutoff_soc", "storage_discharging_cutoff_capacity", "number",
            "SOC de fin de décharge", "End-of-discharge SOC"),
    Setting("grid_charge_cutoff_soc", "storage_grid_charge_cutoff_state_of_charge", "number",
            "SOC de coupure de la charge réseau", "Grid charge cutoff SOC"),
    Setting("peak_shaving_soc", "storage_capacity_control_soc_peak_shaving", "number",
            "SOC d'écrêtage", "Peak shaving SOC"),
    Setting("max_charging_power", "storage_maximum_charging_power", "number",
            "Puissance de charge max", "Maximum charging power"),
    Setting("grid_charging_power", "storage_power_of_charge_from_grid", "number",
            "Puissance de charge réseau max", "Maximum grid charging power"),
    Setting("max_discharging_power", "storage_maximum_discharging_power", "number",
            "Puissance de décharge max", "Maximum discharging power"),
    Setting("active_power_derating", "active_power_fixed_value_derating", "number",
            "Réduction de puissance (W)", "Active power derating (W)"),
    Setting("working_mode", "storage_working_mode_settings", "select",
            "Mode de fonctionnement batterie", "Battery working mode"),
)

SETTINGS_BY_KEY = {s.key: s for s in SETTINGS}

TOU_TRANSLATION_KEY = "storage_huawei_luna2000_time_of_use_charging_and_discharging_periods"
INVERTER_ALARM_TRANSLATION_KEY = "alarms"
OPTIMIZER_ALARM_TRANSLATION_KEY = "alarm"
ONLINE_OPTIMIZERS_TRANSLATION_KEY = "nb_online_optimizers"

# Entities that make a device an optimizer, and the ones shown for each optimizer.
OPTIMIZER_MARKER_KEYS = {"output_power", "input_voltage"}
OPTIMIZER_FIELDS = (
    "output_power",
    "input_voltage",
    "input_current",
    "temperature",
    "running_status",
    "alarm",
    "accumulated_energy_yield",
)


def normalize(domain: str, state: str | None) -> str | None:
    """Return a stable text form of a state, or None when it is not usable."""
    if state in UNAVAILABLE_STATES:
        return None
    if domain == "number":
        try:
            return f"{float(state):g}"
        except (TypeError, ValueError):
            return None
    return str(state)


def values_equal(domain: str, first: str | None, second: str | None) -> bool:
    """Compare two normalized values, with a tolerance for numbers."""
    if first is None or second is None:
        return first is second
    if domain == "number":
        try:
            return abs(float(first) - float(second)) < NUMBER_TOLERANCE
        except (TypeError, ValueError):
            return False
    return first == second


def tou_from_attributes(attributes: dict) -> list[str]:
    """Extract the TOU periods ("HH:MM-HH:MM/days/+|-") from the sensor attributes."""
    periods: list[tuple[int, str]] = []
    for name, value in attributes.items():
        match = re.fullmatch(r"Period (\d+)", str(name))
        if match and isinstance(value, str):
            periods.append((int(match.group(1)), value.strip()))
    return [value for _, value in sorted(periods)]


def invalid_tou_periods(periods: list[str]) -> list[str]:
    """Return the periods that do not follow the LUNA2000 format."""
    return [p for p in periods if not TOU_PERIOD_RE.match(p)]


def compute_diff(saved: dict[str, str | None], current: dict[str, str | None]) -> list[dict]:
    """List the settings whose current value differs from the saved one.

    Settings missing from the backup, or saved while unavailable, are ignored.
    """
    diff = []
    for setting in SETTINGS:
        if setting.key not in saved or saved[setting.key] is None:
            continue
        before = saved[setting.key]
        now = current.get(setting.key)
        if not values_equal(setting.domain, before, now):
            diff.append({
                "key": setting.key,
                "label": setting.label_fr,
                "saved": before,
                "current": now,
            })
    return diff


def restore_plan(saved: dict[str, str | None], current: dict[str, str | None]) -> list[Setting]:
    """Settings to write to bring the inverter back to the backup, in write order."""
    keys = {item["key"] for item in compute_diff(saved, current)}
    return [s for s in SETTINGS if s.key in keys]


def active_alarms(states: dict[str, str | None]) -> dict[str, str]:
    """Keep only the alarm entities that currently report an alarm."""
    return {entity_id: str(state) for entity_id, state in states.items() if state not in NO_ALARM_STATES}


# --------------------------------------------------------------------------- v0.2
# Validation helpers. They return a French error message, or None when the value
# is acceptable. Keeping them here (no Home Assistant import) makes them testable.

FORCE_ACTIONS = ("charge", "discharge")
FEED_IN_MODES = ("unlimited", "zero", "watts", "percent")
BACKUP_KEYS = {"id", "created", "label", "settings", "tou"}


def check_number(value: float, minimum: float | None, maximum: float | None) -> str | None:
    """Refuse a number outside the bounds the inverter announced."""
    if minimum is not None and value < minimum:
        return f"{value:g} est sous le minimum autorisé ({minimum:g})."
    if maximum is not None and value > maximum:
        return f"{value:g} dépasse le maximum autorisé ({maximum:g})."
    return None


def check_force(
    action: str,
    power: float,
    max_power: float | None,
    target_soc: float | None,
    duration: int | None,
    end_of_discharge_soc: float | None,
) -> str | None:
    """Validate a forced charge/discharge request before sending it to the inverter."""
    if action not in FORCE_ACTIONS:
        return "Action inconnue (charge ou discharge)."
    if (target_soc is None) == (duration is None):
        return "Indique soit un SOC cible, soit une durée (pas les deux)."
    if power <= 0:
        return "La puissance doit être positive."
    if max_power is not None and power > max_power:
        return f"{power:g} W dépasse la puissance maximale réglée ({max_power:g} W)."
    if duration is not None and not 1 <= duration <= 1440:
        return "La durée doit être comprise entre 1 et 1440 minutes."
    if target_soc is not None:
        if not 0 <= target_soc <= 100:
            return "Le SOC cible doit être compris entre 0 et 100 %."
        if action == "discharge" and end_of_discharge_soc is not None and target_soc < end_of_discharge_soc:
            return (
                f"Le SOC cible ({target_soc:g} %) est sous le SOC de fin de décharge "
                f"({end_of_discharge_soc:g} %) : l'onduleur s'arrêterait avant."
            )
    return None


def check_feed_in(mode: str, value: float | None, rated_power: float | None) -> str | None:
    """Validate a grid feed-in limitation request."""
    if mode not in FEED_IN_MODES:
        return "Mode inconnu (unlimited, zero, watts ou percent)."
    if mode == "watts":
        if value is None or value < 0:
            return "Indique une puissance positive en W."
        if rated_power is not None and value > rated_power:
            return f"{value:g} W dépasse la puissance nominale de l'onduleur ({rated_power:g} W)."
    if mode == "percent" and (value is None or not 0 <= value <= 100):
        return "Indique un pourcentage entre 0 et 100."
    return None


def check_imported_backup(item: object) -> str | None:
    """Check that an imported backup has the expected shape and only known settings."""
    if not isinstance(item, dict) or not BACKUP_KEYS <= item.keys():
        return "Format de sauvegarde inconnu."
    if not isinstance(item["settings"], dict):
        return "Réglages illisibles."
    unknown = set(item["settings"]) - set(SETTINGS_BY_KEY)
    if unknown:
        return "Réglages inconnus : " + ", ".join(sorted(unknown))
    if item["tou"] is not None and (not isinstance(item["tou"], list) or invalid_tou_periods(item["tou"])):
        return "Périodes TOU invalides."
    return None


def check_option(value: str, options: list[str] | None) -> str | None:
    """Refuse a select option the inverter does not offer."""
    if options is not None and value not in options:
        return f"« {value} » n'est pas une option valable ({', '.join(options)})."
    return None


# --------------------------------------------------------------------------- journal

SOURCE_CONSOLE = "console"
SOURCE_USER = "user"
SOURCE_AUTOMATION = "automation"
SOURCE_SCRIPT = "script"
SOURCE_HA = "home_assistant"
SOURCE_EXTERNAL = "external"

SOURCE_LABELS_FR = {
    SOURCE_CONSOLE: "Console",
    SOURCE_USER: "Utilisateur",
    SOURCE_AUTOMATION: "Automatisation",
    SOURCE_SCRIPT: "Script",
    SOURCE_HA: "Home Assistant",
    SOURCE_EXTERNAL: "Hors Home Assistant (FusionSolar, app SUN2000, onduleur)",
}


def classify_source(
    *,
    from_console: bool,
    matched_call: bool,
    automation_name: str | None,
    script_name: str | None,
    user_name: str | None,
) -> tuple[str, str]:
    """Say who changed a setting: (source code, French description).

    A change is "external" only when no service call from Home Assistant asked
    for it just before: FusionSolar, the SUN2000 app or the inverter itself.
    """
    if from_console:
        return SOURCE_CONSOLE, "Console" + (f" ({user_name})" if user_name else "")
    if not matched_call:
        return SOURCE_EXTERNAL, SOURCE_LABELS_FR[SOURCE_EXTERNAL]
    if automation_name:
        return SOURCE_AUTOMATION, f"Automatisation « {automation_name} »"
    if script_name:
        return SOURCE_SCRIPT, f"Script « {script_name} »"
    if user_name:
        return SOURCE_USER, f"{user_name} (interface Home Assistant)"
    return SOURCE_HA, SOURCE_LABELS_FR[SOURCE_HA]


# --------------------------------------------------------------------------- optimizer watch


def optimizers_missing(online: str | None, known: int, pv_power_w: str | None, min_pv_w: float) -> int:
    """Number of optimizers missing, or 0 when nothing can be concluded.

    At night or with little sun the optimizers switch off: only count when the
    panels produce at least ``min_pv_w`` (DC input power, W or kW).
    """
    try:
        online_count = int(float(online))  # type: ignore[arg-type]
        power = float(pv_power_w)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0
    if power < min_pv_w:
        return 0
    return max(known - online_count, 0)
