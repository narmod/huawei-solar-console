"""Pure logic for Huawei Solar Console (no Home Assistant imports, unit-testable)."""

from __future__ import annotations

from dataclasses import dataclass
import re

try:
    from .i18n import tr
except ImportError:  # loaded on its own (unit tests without the package)
    from i18n import tr  # type: ignore[no-redef]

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

    def label(self, lang: str = "fr") -> str:
        return self.label_fr if lang == "fr" else self.label_en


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


def compute_diff(saved: dict[str, str | None], current: dict[str, str | None], lang: str = "fr") -> list[dict]:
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
                "label": setting.label(lang),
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


def check_number(value: float, minimum: float | None, maximum: float | None, lang: str = "fr") -> str | None:
    """Refuse a number outside the bounds the inverter announced."""
    if minimum is not None and value < minimum:
        return tr(lang, "{value} est sous le minimum autorisé ({minimum}).", value=f"{value:g}", minimum=f"{minimum:g}")
    if maximum is not None and value > maximum:
        return tr(lang, "{value} dépasse le maximum autorisé ({maximum}).", value=f"{value:g}", maximum=f"{maximum:g}")
    return None


def check_force(
    action: str,
    power: float,
    max_power: float | None,
    target_soc: float | None,
    duration: int | None,
    end_of_discharge_soc: float | None,
    lang: str = "fr",
) -> str | None:
    """Validate a forced charge/discharge request before sending it to the inverter."""
    if action not in FORCE_ACTIONS:
        return tr(lang, "Action inconnue (charge ou discharge).")
    if (target_soc is None) == (duration is None):
        return tr(lang, "Indique soit un SOC cible, soit une durée (pas les deux).")
    if power <= 0:
        return tr(lang, "La puissance doit être positive.")
    if max_power is not None and power > max_power:
        return tr(lang, "{power} W dépasse la puissance maximale réglée ({max_power} W).", power=f"{power:g}", max_power=f"{max_power:g}")
    if duration is not None and not 1 <= duration <= 1440:
        return tr(lang, "La durée doit être comprise entre 1 et 1440 minutes.")
    if target_soc is not None:
        if not 0 <= target_soc <= 100:
            return tr(lang, "Le SOC cible doit être compris entre 0 et 100 %.")
        if action == "discharge" and end_of_discharge_soc is not None and target_soc < end_of_discharge_soc:
            return tr(
                lang,
                "Le SOC cible ({target} %) est sous le SOC de fin de décharge ({cutoff} %) : l'onduleur s'arrêterait avant.",
                target=f"{target_soc:g}",
                cutoff=f"{end_of_discharge_soc:g}",
            )
    return None


def check_feed_in(mode: str, value: float | None, rated_power: float | None, lang: str = "fr") -> str | None:
    """Validate a grid feed-in limitation request."""
    if mode not in FEED_IN_MODES:
        return tr(lang, "Mode inconnu (unlimited, zero, watts ou percent).")
    if mode == "watts":
        if value is None or value < 0:
            return tr(lang, "Indique une puissance positive en W.")
        if rated_power is not None and value > rated_power:
            return tr(lang, "{value} W dépasse la puissance nominale de l'onduleur ({rated} W).", value=f"{value:g}", rated=f"{rated_power:g}")
    if mode == "percent" and (value is None or not 0 <= value <= 100):
        return tr(lang, "Indique un pourcentage entre 0 et 100.")
    return None


def check_imported_backup(item: object, lang: str = "fr") -> str | None:
    """Check that an imported backup has the expected shape and only known settings."""
    if not isinstance(item, dict) or not BACKUP_KEYS <= item.keys():
        return tr(lang, "Format de sauvegarde inconnu.")
    if not isinstance(item["settings"], dict):
        return tr(lang, "Réglages illisibles.")
    unknown = set(item["settings"]) - set(SETTINGS_BY_KEY)
    if unknown:
        return tr(lang, "Réglages inconnus : {keys}", keys=", ".join(sorted(unknown)))
    if item["tou"] is not None and (not isinstance(item["tou"], list) or invalid_tou_periods(item["tou"])):
        return tr(lang, "Périodes TOU invalides.")
    return None


def check_option(value: str, options: list[str] | None, lang: str = "fr") -> str | None:
    """Refuse a select option the inverter does not offer."""
    if options is not None and value not in options:
        return tr(lang, "« {value} » n'est pas une option valable ({options}).", value=value, options=", ".join(options))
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
    lang: str = "fr",
) -> tuple[str, str]:
    """Say who changed a setting: (source code, description in ``lang``).

    A change is "external" only when no service call from Home Assistant asked
    for it just before: FusionSolar, the SUN2000 app or the inverter itself.
    """
    if from_console:
        return SOURCE_CONSOLE, tr(lang, "Console ({user})", user=user_name) if user_name else tr(lang, "Console")
    if not matched_call:
        return SOURCE_EXTERNAL, tr(lang, SOURCE_LABELS_FR[SOURCE_EXTERNAL])
    if automation_name:
        return SOURCE_AUTOMATION, tr(lang, "Automatisation « {name} »", name=automation_name)
    if script_name:
        return SOURCE_SCRIPT, tr(lang, "Script « {name} »", name=script_name)
    if user_name:
        return SOURCE_USER, tr(lang, "{user} (interface Home Assistant)", user=user_name)
    return SOURCE_HA, tr(lang, SOURCE_LABELS_FR[SOURCE_HA])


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


# --------------------------------------------------------------------------- v0.3 battery
# Register names are plain strings here (they are str subclasses in huawei-solar),
# so this part stays testable without the library.

BATTERY_UNITS = (1, 2)
BATTERY_PACKS = (1, 2, 3)
BATTERY_UNIT_FIELDS = (
    "product_model", "no", "serial_number", "software_version", "bms_version", "connect_status",
    "running_status", "state_of_capacity", "state_of_health", "battery_temperature",
    "total_charge", "total_discharge",
)
BATTERY_PACK_FIELDS = (
    "no", "serial_number", "model_name", "firmware_version", "working_status",
    "state_of_capacity", "maximum_temperature", "total_charge", "total_discharge",
)
EMPTY_VALUES = (None, 0, "0", "", "None", "NONE", "none")


def battery_register(unit: int, field: str, pack: int | None = None) -> str:
    """huawei-solar register name of a battery unit (tower) or pack field."""
    if pack is None:
        return f"storage_unit_{unit}_{field}"
    if field == "no":
        return f"storage_unit_{unit}_pack_{pack}_no"
    return f"storage_unit_{unit}_battery_pack_{pack}_{field}"


def battery_register_names() -> list[str]:
    """Every register the battery page reads (unknown ones are skipped at runtime)."""
    names = [battery_register(u, f) for u in BATTERY_UNITS for f in BATTERY_UNIT_FIELDS]
    names += [battery_register(u, f, p) for u in BATTERY_UNITS for p in BATTERY_PACKS for f in BATTERY_PACK_FIELDS]
    names.append("storage_unit_1_pack_4_no")
    return names


def _is_empty(value: object) -> bool:
    return value in EMPTY_VALUES or str(value).upper().endswith("NONE")


def battery_layout(values: dict[str, object], lang: str = "fr") -> dict:
    """Arrange raw register values into units (towers) and packs, with notes in French.

    A unit is "configured" when the inverter has a product model and a number for
    it; a pack when its number is not 0 (0 means "no equipment" in Huawei's doc).
    """
    units = []
    total_packs = 0
    for unit in BATTERY_UNITS:
        fields = {f: values.get(battery_register(unit, f)) for f in BATTERY_UNIT_FIELDS}
        packs = []
        for pack in BATTERY_PACKS:
            pfields = {f: values.get(battery_register(unit, f, pack)) for f in BATTERY_PACK_FIELDS}
            configured = not _is_empty(pfields["no"]) or not _is_empty(pfields["serial_number"])
            packs.append({"pack": pack, "configured": configured, **pfields})
        configured = not _is_empty(fields["product_model"]) and not _is_empty(fields["no"])
        count = sum(p["configured"] for p in packs)
        total_packs += count
        units.append({"unit": unit, "configured": configured, "pack_count": count, **fields, "packs": packs})

    notes = []
    first, second = units
    if not first["configured"]:
        notes.append(tr(lang, "Aucune batterie déclarée sur l'emplacement 1."))
    elif first["pack_count"] >= 3:
        notes.append(tr(
            lang,
            "Batterie 1 complète (3 modules sur un module de puissance) : pour plus de capacité, il faut une 2e batterie (emplacement 2).",
        ))
    else:
        notes.append(tr(
            lang,
            "Batterie 1 : {count} module(s) sur 3 possibles. Un module de batterie peut encore être ajouté sur cette tour.",
            count=first["pack_count"],
        ))
    if first["configured"] and not second["configured"]:
        notes.append(tr(lang, "Emplacement 2 libre : une 2e batterie LUNA2000 peut y être déclarée."))
    return {"units": units, "total_packs": total_packs, "notes": notes}


# Expert writes: the only registers the console may write outside huawei_solar,
# with their address and allowed range (Huawei "Modbus Interface Definitions").
EXPERT_REGISTERS: dict[str, tuple[int, int, int, str]] = {
    "storage_unit_1_product_model": (47000, 0, 2, "Batterie 1 : modèle (2 = LUNA2000)"),
    "storage_unit_2_product_model": (47089, 0, 2, "Batterie 2 : modèle (2 = LUNA2000)"),
    "storage_unit_1_no": (47107, 0, 65534, "Batterie 1 : numéro"),
    "storage_unit_2_no": (47108, 0, 65534, "Batterie 2 : numéro"),
    "storage_unit_1_pack_1_no": (47750, 0, 65534, "Batterie 1, module 1 : numéro"),
    "storage_unit_1_pack_2_no": (47751, 0, 65534, "Batterie 1, module 2 : numéro"),
    "storage_unit_1_pack_3_no": (47752, 0, 65534, "Batterie 1, module 3 : numéro"),
    "storage_unit_2_pack_1_no": (47753, 0, 65534, "Batterie 2, module 1 : numéro"),
    "storage_unit_2_pack_2_no": (47754, 0, 65534, "Batterie 2, module 2 : numéro"),
    "storage_unit_2_pack_3_no": (47755, 0, 65534, "Batterie 2, module 3 : numéro"),
}
EXPERT_CONFIRMATION = "J'AI COMPRIS"


def expert_label(name: str, lang: str = "fr") -> str:
    """Human label of an expert register, in ``lang``."""
    parts = name.split("_")  # storage_unit_<u>_... / storage_unit_<u>_pack_<p>_no
    unit = int(parts[2])
    if name.endswith("_product_model"):
        return tr(lang, "Batterie {unit} : modèle (2 = LUNA2000)", unit=unit)
    if "_pack_" in name:
        return tr(lang, "Batterie {unit}, module {pack} : numéro", unit=unit, pack=int(parts[4]))
    return tr(lang, "Batterie {unit} : numéro", unit=unit)


def _unit_of(name: str) -> int:
    return int(name.split("_")[2])


def check_expert_write(name: str, value: int, current: dict[str, object], lang: str = "fr") -> str | None:
    """Guard rails for an expert battery write. Returns a French refusal, or None.

    Only EMPTY slots may be filled: the console never changes or removes a battery
    that is already declared (that stays a job for the SUN2000 app or an installer).
    Order is enforced: model of the unit, then its number, then its packs.
    """
    if name not in EXPERT_REGISTERS:
        return tr(lang, "Registre non autorisé : seuls les registres de déclaration de batterie sont modifiables.")
    _, minimum, maximum, _ = EXPERT_REGISTERS[name]
    label = expert_label(name, lang)
    if not isinstance(value, int) or not minimum <= value <= maximum:
        return tr(lang, "{label} : valeur hors plage ({minimum} à {maximum}).", label=label, minimum=minimum, maximum=maximum)
    if value == 0:
        return tr(lang, "Retirer une batterie n'est pas proposé ici : utilise l'app SUN2000.")
    if name not in current:
        return tr(lang, "Valeur actuelle illisible : relis la batterie avant d'écrire.")
    if not _is_empty(current[name]):
        return tr(lang, "{label} est déjà renseigné ({current}) : la console ne modifie pas une batterie en place.", label=label, current=current[name])
    unit = _unit_of(name)
    model = current.get(f"storage_unit_{unit}_product_model")
    if name.endswith("_product_model"):
        if value != 2:
            return tr(lang, "Seules les batteries Huawei LUNA2000 (valeur 2) sont prises en charge.")
        return None
    if _is_empty(model):
        return tr(lang, "Déclare d'abord le modèle de la batterie {unit}.", unit=unit)
    if "_pack_" in name and _is_empty(current.get(f"storage_unit_{unit}_no")):
        return tr(lang, "Déclare d'abord le numéro de la batterie {unit}.", unit=unit)
    return None


def check_time_zone(minutes: int, lang: str = "fr") -> str | None:
    """Time zone offset in minutes, as the inverter stores it (UTC+1 = 60)."""
    if not -720 <= minutes <= 840:
        return tr(lang, "Le décalage doit être entre -720 et 840 minutes (UTC-12 à UTC+14).")
    if minutes % 15:
        return tr(lang, "Le décalage doit être un multiple de 15 minutes.")
    return None


def drift_status(seconds: float | None) -> str:
    """ok / warn / bad / unknown for the inverter clock compared with Home Assistant."""
    if seconds is None:
        return "unknown"
    seconds = abs(seconds)
    if seconds < 60:
        return "ok"
    if seconds < 600:
        return "warn"
    return "bad"
