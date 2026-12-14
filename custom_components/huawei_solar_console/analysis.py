"""Pure calculations for the v0.4 features (no Home Assistant imports, unit-testable).

- optimizer_diagnosis: compares each optimizer with its neighbours, and with its
  own usual place among them, to spot a dirty, newly shaded or failing panel.
- battery_snapshot / battery_trend: battery health over time (SOH, cycles,
  differences between packs).
- energy_balance / parse_hc_periods / split_hc: the monthly report.
- simulate: what a set of battery settings would give on a typical day.
- capabilities: what the installation has, so the panel hides what does not apply.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import re
from statistics import median

try:
    from .i18n import tr
except ImportError:  # loaded on its own (unit tests without the package)
    from i18n import tr  # type: ignore[no-redef]

# --------------------------------------------------------------------------
# Optimizer diagnosis
# --------------------------------------------------------------------------

# Below this median production (kWh per optimizer over the window), there was
# too little sun to judge anything (snow, a week of fog...).
DIAG_MIN_MEDIAN_KWH = 0.3
# A panel normally keeps the same place among its neighbours (a panel in the
# shade of a chimney is always lower). What matters is a DROP compared with the
# panels that usually produce like it: more than WARN (relative) is worth a
# look, more than BAD is a problem.
DIAG_WARN_DROP = 0.15
DIAG_BAD_DROP = 0.30
# Panels whose usual ratios differ by less than this share are "peers" (same
# orientation, same shade): they move together with the seasons.
PEER_TOLERANCE = 0.15
# Without history yet, only very low panels are flagged.
DIAG_WARN_RATIO = 0.70
DIAG_BAD_RATIO = 0.50


def _ratio(value: float | None, reference: float) -> float | None:
    if value is None or reference <= 0:
        return None
    return value / reference


def optimizer_diagnosis(
    recent: dict[str, float | None], reference: dict[str, float | None], lang: str = "fr"
) -> dict:
    """Rank optimizers by energy over a recent window and a reference window.

    ``recent`` and ``reference`` map a serial number to the energy (kWh) the
    optimizer produced over each window (None when unknown). The ratio of an
    optimizer is its energy divided by the median of all optimizers: 1.0 = like
    the others. The status compares the recent ratio with the reference ratio.
    """
    recent_values = [v for v in recent.values() if v is not None]
    reference_values = [v for v in reference.values() if v is not None]
    median_recent = median(recent_values) if recent_values else 0.0
    median_reference = median(reference_values) if reference_values else 0.0
    enough_sun = median_recent >= DIAG_MIN_MEDIAN_KWH
    has_reference = median_reference >= DIAG_MIN_MEDIAN_KWH

    ratios = {serial: _ratio(recent.get(serial), median_recent) for serial in recent}
    ratios_ref = {
        serial: (_ratio(reference.get(serial), median_reference) if has_reference else None) for serial in recent
    }

    def expected(serial: str) -> float | None:
        """Ratio this panel should have now, judging by its usual peers.

        Panels facing the same way (same usual ratio, within PEER_TOLERANCE)
        move together when the sun gets lower or the weather changes: their
        median change is applied to this panel's usual ratio. A drop is then
        what this panel lost compared with its peers.
        """
        ref = ratios_ref.get(serial)
        if ref is None or ref <= 0:
            return None
        changes = [
            ratios[other] / ratios_ref[other]
            for other in recent
            if ratios.get(other) is not None
            and ratios_ref.get(other)
            and abs(ratios_ref[other] - ref) / ref <= PEER_TOLERANCE
        ]
        return ref * median(changes) if changes else ref

    rows = []
    for serial in sorted(recent):
        ratio = ratios[serial]
        ratio_ref = ratios_ref[serial]
        target = expected(serial)
        # Relative drop compared with what its peers did (0.2 = 20 % lower).
        drop = ((target - ratio) / target) if ratio is not None and target else None
        if not enough_sun or ratio is None:
            status = "unknown"
        elif drop is not None:
            status = "bad" if drop >= DIAG_BAD_DROP else "warn" if drop >= DIAG_WARN_DROP else "ok"
        else:
            status = "bad" if ratio < DIAG_BAD_RATIO else "warn" if ratio < DIAG_WARN_RATIO else "ok"
        rows.append(
            {
                "serial": serial,
                "recent_kwh": recent.get(serial),
                "reference_kwh": reference.get(serial),
                "ratio": ratio,
                "ratio_reference": ratio_ref,
                "expected_ratio": target,
                "drop": drop,
                "status": status,
                "hint": _diagnosis_hint(status, drop, lang),
            }
        )
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("ok", "warn", "bad", "unknown")}
    note = None
    if not enough_sun:
        note = tr(lang, "Trop peu de soleil sur la période pour comparer les panneaux.")
    elif not has_reference:
        note = tr(lang, "Pas encore assez d'historique : seuls les panneaux très en dessous des autres sont signalés.")
    return {
        "median_recent_kwh": median_recent,
        "median_reference_kwh": median_reference,
        "optimizers": rows,
        "counts": counts,
        "note": note,
    }


def _diagnosis_hint(status: str, drop: float | None, lang: str) -> str | None:
    if status == "bad":
        return tr(
            lang,
            "Nettement plus bas que d'habitude par rapport aux autres : vérifier salissure, nouvelle ombre, connecteurs ou optimiseur.",
        )
    if status == "warn":
        return tr(lang, "Un peu plus bas que d'habitude : à surveiller (feuilles, fientes, neige ?).")
    return None


# --------------------------------------------------------------------------
# Battery health over time
# --------------------------------------------------------------------------

# Energy of one LUNA2000-5 module, used when the rated capacity is unreadable.
DEFAULT_PACK_KWH = 5.0
MAX_HEALTH_SNAPSHOTS = 800  # about two years of daily snapshots


def _spread(values: list[float]) -> float | None:
    return (max(values) - min(values)) if len(values) >= 2 else None


def battery_snapshot(layout: dict, day: str, rated_capacity_kwh: float | None) -> dict:
    """One daily line of battery health, from Console.async_battery_details().

    Cycles are estimated as total discharged energy / usable capacity, the way
    battery makers count "equivalent full cycles".
    """
    units = []
    total_packs = sum(u.get("pack_count", 0) for u in layout.get("units", []) if u.get("configured"))
    pack_kwh = (rated_capacity_kwh / total_packs) if rated_capacity_kwh and total_packs else DEFAULT_PACK_KWH
    for unit in layout.get("units", []):
        if not unit.get("configured"):
            continue
        packs = [p for p in unit.get("packs", []) if p.get("configured")]
        capacity = pack_kwh * max(len(packs), 1)
        discharge = _number(unit.get("total_discharge"))
        pack_soc = [v for p in packs if (v := _number(p.get("state_of_capacity"))) is not None]
        pack_temp = [v for p in packs if (v := _number(p.get("maximum_temperature"))) is not None]
        pack_discharge = [v for p in packs if (v := _number(p.get("total_discharge"))) is not None]
        mean_discharge = sum(pack_discharge) / len(pack_discharge) if pack_discharge else None
        units.append(
            {
                "unit": unit.get("unit"),
                "serial": unit.get("serial_number"),
                "soh": _number(unit.get("state_of_health")),
                "total_charge": _number(unit.get("total_charge")),
                "total_discharge": discharge,
                "cycles": round(discharge / capacity, 1) if discharge is not None and capacity else None,
                "capacity_kwh": round(capacity, 2),
                "soc_spread": _spread(pack_soc),
                "temperature_spread": _spread(pack_temp),
                # Spread of discharged energy between packs, in % of the mean:
                # a pack that works much less than the others is a sign of trouble.
                "discharge_spread_pct": round(100 * _spread(pack_discharge) / mean_discharge, 1)
                if mean_discharge and _spread(pack_discharge) is not None
                else None,
                "packs": [
                    {
                        "pack": p.get("pack"),
                        "serial": p.get("serial_number"),
                        "soc": _number(p.get("state_of_capacity")),
                        "temperature": _number(p.get("maximum_temperature")),
                        "total_discharge": _number(p.get("total_discharge")),
                    }
                    for p in packs
                ],
            }
        )
    return {"date": day, "units": units}


def _number(value: object) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


# Thresholds for the battery health warnings.
SOC_SPREAD_WARN = 10  # points between packs at the same moment
TEMP_SPREAD_WARN = 8  # °C between packs
DISCHARGE_SPREAD_WARN = 10  # % between packs over their life


def battery_trend(snapshots: list[dict], lang: str = "fr") -> dict:
    """Trend per battery unit over the stored daily snapshots."""
    per_unit: dict[object, list[tuple[str, dict]]] = {}
    for snap in snapshots:
        for unit in snap.get("units", []):
            per_unit.setdefault(unit.get("unit"), []).append((snap["date"], unit))
    result = []
    for unit_no, rows in sorted(per_unit.items(), key=lambda item: str(item[0])):
        rows.sort(key=lambda item: item[0])
        first_date, first = rows[0]
        last_date, last = rows[-1]
        days = _days_between(first_date, last_date)
        warnings = []
        if last.get("soc_spread") is not None and last["soc_spread"] >= SOC_SPREAD_WARN:
            warnings.append(tr(lang, "Écart de charge entre modules : {value} points.", value=f"{last['soc_spread']:g}"))
        if last.get("temperature_spread") is not None and last["temperature_spread"] >= TEMP_SPREAD_WARN:
            warnings.append(tr(lang, "Écart de température entre modules : {value} °C.", value=f"{last['temperature_spread']:g}"))
        if last.get("discharge_spread_pct") is not None and last["discharge_spread_pct"] >= DISCHARGE_SPREAD_WARN:
            warnings.append(tr(lang, "Un module a beaucoup moins travaillé que les autres ({value} %).", value=f"{last['discharge_spread_pct']:g}"))
        cycles_per_month = None
        if days >= 7 and last.get("cycles") is not None and first.get("cycles") is not None:
            cycles_per_month = round((last["cycles"] - first["cycles"]) * 30 / days, 1)
        soh_change = None
        if last.get("soh") is not None and first.get("soh") is not None:
            soh_change = last["soh"] - first["soh"]
        result.append(
            {
                "unit": unit_no,
                "since": first_date,
                "days": days,
                "soh": last.get("soh"),
                "soh_change": soh_change,
                "cycles": last.get("cycles"),
                "cycles_per_month": cycles_per_month,
                "warnings": warnings,
                "history": [
                    {"date": d, "soh": u.get("soh"), "cycles": u.get("cycles"), "soc_spread": u.get("soc_spread")}
                    for d, u in rows
                ],
            }
        )
    return {"units": result, "snapshots": len(snapshots)}


def _days_between(first: str, last: str) -> int:
    from datetime import date  # noqa: PLC0415

    try:
        return (date.fromisoformat(last[:10]) - date.fromisoformat(first[:10])).days
    except ValueError:
        return 0


# --------------------------------------------------------------------------
# Monthly report
# --------------------------------------------------------------------------

HC_PERIOD_RE = re.compile(r"^\s*([01]?\d|2[0-3]):([0-5]\d)\s*-\s*([01]?\d|2[0-4]):([0-5]\d)\s*$")


def parse_hc_periods(text: str | None, lang: str = "fr") -> tuple[list[tuple[int, int]], str | None]:
    """"00:56-06:56, 14:56-16:56" -> [(56, 416), (896, 1016)] in minutes of the day.

    A period that crosses midnight ("22:00-06:00") is split in two.
    """
    periods: list[tuple[int, int]] = []
    for part in [p for p in re.split(r"[,;\n]", text or "") if p.strip()]:
        match = HC_PERIOD_RE.match(part)
        if not match:
            return [], tr(lang, "Heures creuses au mauvais format : « {part} » (attendu HH:MM-HH:MM, séparées par des virgules).", part=part.strip())
        start = int(match[1]) * 60 + int(match[2])
        end = int(match[3]) * 60 + int(match[4])
        if start == end:
            continue
        if end > start:
            periods.append((start, end))
        else:
            periods.append((start, 1440))
            periods.append((0, end))
    return periods, None


def hc_fraction(hour: int, periods: list[tuple[int, int]]) -> float:
    """Share (0..1) of the local hour ``hour`` (0-23) that falls in off-peak periods."""
    start, end = hour * 60, hour * 60 + 60
    covered = sum(max(0, min(end, p_end) - max(start, p_start)) for p_start, p_end in periods)
    return min(covered / 60, 1.0)


def split_hc(hourly: list[tuple[int, float]], periods: list[tuple[int, int]]) -> tuple[float, float]:
    """Split hourly energy [(local hour, kWh)] into (off-peak, peak).

    Statistics are hourly, so an hour that is only partly off-peak is shared in
    proportion (00:00-01:00 with off-peak from 00:56 counts 4 min off-peak).
    """
    off_peak = sum(kwh * hc_fraction(hour, periods) for hour, kwh in hourly)
    total = sum(kwh for _, kwh in hourly)
    return off_peak, total - off_peak


def energy_balance(
    pv: float,
    grid_import: float,
    grid_export: float,
    battery_in: float = 0.0,
    battery_out: float = 0.0,
) -> dict:
    """Where the energy came from and went, over a period (all in kWh).

    consumption = what the home used = grid + solar − export − battery charge + battery discharge.
    self_consumption_rate = share of the solar production used at home (not exported).
    autonomy = share of the consumption NOT bought from the grid.
    """
    consumption = max(grid_import + pv - grid_export - battery_in + battery_out, 0.0)
    self_used = max(pv - grid_export, 0.0)
    return {
        "pv": pv,
        "grid_import": grid_import,
        "grid_export": grid_export,
        "battery_in": battery_in,
        "battery_out": battery_out,
        "consumption": consumption,
        "self_used": self_used,
        "self_consumption_rate": (self_used / pv) if pv > 0 else None,
        "autonomy": (1 - grid_import / consumption) if consumption > 0 else None,
    }


def report_money(
    balance: dict,
    *,
    import_cost: float | None,
    import_price: float | None,
    export_price: float | None,
    hc_import: float | None = None,
) -> dict:
    """Money side of the report.

    The average price paid for a kWh is the cost recorded by the Energy dashboard
    divided by the energy bought (it already mixes off-peak and peak), or the
    fixed price when no cost is recorded. Solar savings = solar energy used at
    home × that price: what it would have cost to buy it.
    """
    grid_import = balance["grid_import"]
    average = (import_cost / grid_import) if import_cost is not None and grid_import > 0 else import_price
    return {
        "import_cost": import_cost if import_cost is not None else (grid_import * import_price if import_price is not None else None),
        "average_price": average,
        "solar_savings": balance["self_used"] * average if average is not None else None,
        "export_income": balance["grid_export"] * export_price if export_price is not None else None,
        "hc_import": hc_import,
        "hc_share": (hc_import / grid_import) if hc_import is not None and grid_import > 0 else None,
    }


# --------------------------------------------------------------------------
# Simulator
# --------------------------------------------------------------------------

BATTERY_EFFICIENCY = 0.95  # one way (charge or discharge), so ~90 % round trip


@dataclass
class SimSettings:
    """Battery settings that the simulator understands."""

    capacity_kwh: float
    discharge_cutoff_soc: float = 10.0
    charge_cutoff_soc: float = 100.0
    charge_from_grid: bool = False
    grid_charge_cutoff_soc: float = 100.0
    grid_charge_kw: float = 0.0
    max_charge_kw: float = 5.0
    max_discharge_kw: float = 5.0
    # Hours (0..1 share of each local hour) when the battery charges from the
    # grid. In TOU mode, discharging is blocked during these hours too.
    grid_charge_hours: list[float] = field(default_factory=lambda: [0.0] * 24)
    tou_mode: bool = False


def simulate_day(load: list[float], pv: list[float], s: SimSettings, start_soc: float) -> dict:
    """Hour by hour energy flows for one day. load/pv are 24 hourly kWh values."""
    soc_kwh = s.capacity_kwh * start_soc / 100
    floor = s.capacity_kwh * s.discharge_cutoff_soc / 100
    ceiling = s.capacity_kwh * s.charge_cutoff_soc / 100
    grid_ceiling = min(ceiling, s.capacity_kwh * s.grid_charge_cutoff_soc / 100)
    hours = []
    for hour in range(24):
        grid_share = s.grid_charge_hours[hour] if s.charge_from_grid else 0.0
        net = pv[hour] - load[hour]
        imported = exported = charged = discharged = 0.0
        if net >= 0:
            charged = max(min(net, s.max_charge_kw, (ceiling - soc_kwh) / BATTERY_EFFICIENCY), 0.0)
            soc_kwh += charged * BATTERY_EFFICIENCY
            exported = net - charged
        else:
            # During the grid charging hours the home runs on the grid: the
            # battery does not discharge then, even once it is full (it would
            # otherwise empty and refill itself in the same hour).
            # In TOU mode, discharging is also blocked in the charge periods.
            charging_share = grid_share
            tou_share = s.grid_charge_hours[hour] if s.tou_mode else 0.0
            can_discharge = 1.0 - max(charging_share, tou_share)
            discharged = max(min(-net, s.max_discharge_kw * can_discharge, (soc_kwh - floor) * BATTERY_EFFICIENCY), 0.0)
            soc_kwh -= discharged / BATTERY_EFFICIENCY
            imported = -net - discharged
        if grid_share > 0 and soc_kwh < grid_ceiling:
            room = max(min(s.max_charge_kw * grid_share - charged, s.grid_charge_kw * grid_share), 0.0)
            from_grid = min(room, (grid_ceiling - soc_kwh) / BATTERY_EFFICIENCY)
            soc_kwh += from_grid * BATTERY_EFFICIENCY
            imported += from_grid
            charged += from_grid
        hours.append(
            {
                "hour": hour,
                "import": imported,
                "export": exported,
                "charge": charged,
                "discharge": discharged,
                "soc": 100 * soc_kwh / s.capacity_kwh if s.capacity_kwh else 0.0,
            }
        )
    return {"hours": hours, "end_soc": hours[-1]["soc"] if hours else start_soc}


def simulate(
    load: list[float],
    pv: list[float],
    settings: SimSettings,
    hc_periods: list[tuple[int, int]] | None = None,
    days: int = 4,
    hourly_price: list[float | None] | None = None,
) -> dict:
    """Run a few identical days so the battery reaches its usual level, keep the last.

    Returns the totals of that day, and imports split off-peak / peak when the
    off-peak periods are known.
    """
    soc = 50.0
    day: dict = {}
    for _ in range(days):
        day = simulate_day(load, pv, settings, soc)
        soc = day["end_soc"]
    hours = day["hours"]
    imports = [(h["hour"], h["import"]) for h in hours]
    hc, hp = split_hc(imports, hc_periods or [])
    # Cost with the price of each hour of the day (off-peak and peak differ),
    # when it is known.
    cost = (
        sum(h["import"] * p for h, p in zip(hours, hourly_price) if p is not None)
        if hourly_price and all(p is not None for p in hourly_price)
        else None
    )
    return {
        "cost": cost,
        "import": sum(h["import"] for h in hours),
        "import_hc": hc if hc_periods else None,
        "import_hp": hp if hc_periods else None,
        "export": sum(h["export"] for h in hours),
        "battery_throughput": sum(h["discharge"] for h in hours),
        "soc_min": min(h["soc"] for h in hours),
        "soc_max": max(h["soc"] for h in hours),
        "hours": [{k: round(v, 3) if isinstance(v, float) else v for k, v in h.items()} for h in hours],
    }


def sim_settings_from(
    values: dict[str, str | None],
    capacity_kwh: float,
    grid_charge_hours: list[float],
    overrides: dict | None = None,
) -> SimSettings:
    """Build simulator settings from console setting values (as in a backup).

    ``overrides`` holds the proposed values (same keys); the result for the
    current settings and for the proposal therefore use the same rules.
    """
    merged = {**values, **(overrides or {})}

    def num(key: str, default: float) -> float:
        value = _number(merged.get(key))
        return value if value is not None else default

    return replace(
        SimSettings(capacity_kwh=capacity_kwh),
        discharge_cutoff_soc=num("discharging_cutoff_soc", 10),
        charge_cutoff_soc=num("charging_cutoff_soc", 100),
        charge_from_grid=str(merged.get("charge_from_grid")).lower() in ("on", "true", "1"),
        grid_charge_cutoff_soc=num("grid_charge_cutoff_soc", 100),
        grid_charge_kw=num("grid_charging_power", 0) / 1000,
        max_charge_kw=num("max_charging_power", 5000) / 1000,
        max_discharge_kw=num("max_discharging_power", 5000) / 1000,
        grid_charge_hours=grid_charge_hours,
        tou_mode=str(merged.get("working_mode", "")).startswith("time_of_use"),
    )


def tou_charge_hours(periods: list[str]) -> list[float]:
    """Share of each local hour inside TOU charge periods ("+"), any day of the week."""
    minutes: list[tuple[int, int]] = []
    for period in periods or []:
        try:
            span, _days, sign = period.split("/")
            start, end = span.split("-")
        except ValueError:
            continue
        if sign != "+":
            continue
        text, _ = parse_hc_periods(f"{start}-{end}")
        minutes += text
    return [hc_fraction(h, minutes) for h in range(24)]


# Settings the simulator lets the user change.
SIM_KEYS = (
    "working_mode",
    "charge_from_grid",
    "discharging_cutoff_soc",
    "charging_cutoff_soc",
    "grid_charge_cutoff_soc",
    "grid_charging_power",
    "max_discharging_power",
)


# --------------------------------------------------------------------------
# Capabilities (model detection)
# --------------------------------------------------------------------------


def capabilities(
    *,
    model: str | None,
    has_battery: bool,
    optimizers: int,
    has_power_meter: bool,
    settings_found: int,
) -> dict:
    """What the installation has, so the panel shows only what applies."""
    model_text = (model or "").upper()
    return {
        "model": model,
        # -L1 = single-phase hybrid, -M0/M1/M2 = three-phase; MAP0 = SUN2000-MAP0.
        "phases": 1 if "-L1" in model_text or "-L0" in model_text else 3 if re.search(r"-M\d|MAP", model_text) else None,
        "battery": has_battery,
        "optimizers": optimizers,
        "power_meter": has_power_meter,
        # huawei_solar only creates the setting entities when "parameter
        # configuration" is on and the installer login works.
        "write_access": settings_found > 0,
    }
