"""v0.4 features that read Home Assistant's history: diagnosis, battery health,
monthly report, simulator, holiday mode and the first-setup assistant.

Everything that reads is safe. The only writes are in the holiday mode, and
they go through Console (backup first, journal, read-back), like every other
write of the console.

Data sources:
- optimizers: the long-term statistics of each optimizer's total energy;
- monthly report and simulator: the meters chosen in HA's Energy dashboard
  (grid, solar, battery and their prices), so the console never asks twice;
- battery health: one direct read of the battery registers per day, stored here.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_ON
from homeassistant.core import CALLBACK_TYPE, Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.event import async_track_point_in_time, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import device_access
from .analysis import (
    MAX_HEALTH_SNAPSHOTS,
    SIM_KEYS,
    battery_snapshot,
    battery_trend,
    capabilities,
    energy_balance,
    hc_fraction,
    optimizer_diagnosis,
    parse_hc_periods,
    report_money,
    sim_settings_from,
    simulate,
    split_hc,
    tou_charge_hours,
)
from .const import DOMAIN, STORAGE_VERSION
from .i18n import tr
from .logic import SETTINGS_BY_KEY

if TYPE_CHECKING:
    from .console import Console

_LOGGER = logging.getLogger(__name__)

DIAG_RECENT_DAYS = 7
DIAG_REFERENCE_DAYS = 28
DIAG_ALERT_EVERY_DAYS = 7  # one alert per panel per week at most
SNAPSHOT_TIME = time(12, 30)  # battery snapshot, daily (mid-day: the battery is awake)
DIAG_TIME = time(20, 30)  # daily optimizer check, after sunset
SIM_PROFILE_DAYS = 14
KWH = {"energy": "kWh"}


class Insights:
    """History-based features of one console."""

    def __init__(self, console: Console, hc_periods: str | None = None) -> None:
        self.console = console
        self.hass: HomeAssistant = console.hass
        self.hc_text = hc_periods or ""
        self._store: Store[dict[str, Any]] = Store(
            self.hass, STORAGE_VERSION, f"{DOMAIN}.{console.entry_id}.insights"
        )
        self.health: list[dict[str, Any]] = []
        self.holiday: dict[str, Any] | None = None
        self.diag_alerts: dict[str, str] = {}  # serial -> last alert date
        self._holiday_timer: CALLBACK_TYPE | None = None

    @property
    def lang(self) -> str:
        return self.console.lang

    @property
    def hc_periods(self) -> list[tuple[int, int]]:
        periods, _ = parse_hc_periods(self.hc_text)
        return periods

    # ----------------------------------------------------------------- storage

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.health = data.get("health", [])
        self.holiday = data.get("holiday")
        self.diag_alerts = data.get("diag_alerts", {})

    async def _async_save(self) -> None:
        await self._store.async_save(
            {"health": self.health, "holiday": self.holiday, "diag_alerts": self.diag_alerts}
        )

    @callback
    def async_start(self) -> list[CALLBACK_TYPE]:
        """Daily jobs, and the holiday end timer if a holiday is running."""
        unsubs = [
            async_track_time_change(
                self.hass, self._daily_snapshot, hour=SNAPSHOT_TIME.hour, minute=SNAPSHOT_TIME.minute, second=0
            ),
            async_track_time_change(
                self.hass, self._daily_diagnosis, hour=DIAG_TIME.hour, minute=DIAG_TIME.minute, second=0
            ),
        ]
        self._arm_holiday_timer()
        unsubs.append(self._cancel_holiday_timer)
        return unsubs

    # ----------------------------------------------------------------- statistics

    async def _change(self, statistic_id: str, start: datetime, end: datetime) -> float | None:
        """Energy (kWh) or money that a statistic gained between start and end."""
        from homeassistant.components.recorder import get_instance  # noqa: PLC0415
        from homeassistant.components.recorder.statistics import statistic_during_period  # noqa: PLC0415

        units = KWH if not statistic_id.endswith("_cost") else None
        try:
            result = await get_instance(self.hass).async_add_executor_job(
                statistic_during_period, self.hass, start, end, statistic_id, {"change"}, units
            )
        except Exception as err:  # noqa: BLE001 - unknown statistic, recorder off...
            _LOGGER.debug("No statistics for %s: %s", statistic_id, err)
            return None
        value = result.get("change")
        return float(value) if value is not None else None

    async def _hourly(self, statistic_ids: list[str], start: datetime, end: datetime) -> dict[str, list[tuple[datetime, float]]]:
        """Hourly energy (kWh) of several statistics, with each hour's start."""
        from homeassistant.components.recorder import get_instance  # noqa: PLC0415
        from homeassistant.components.recorder.statistics import statistics_during_period  # noqa: PLC0415

        if not statistic_ids:
            return {}
        rows = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period, self.hass, start, end, set(statistic_ids), "hour", KWH, {"change"}
        )
        result: dict[str, list[tuple[datetime, float]]] = {}
        for statistic_id, items in rows.items():
            result[statistic_id] = [
                (dt_util.utc_from_timestamp(row["start"]), float(row.get("change") or 0.0)) for row in items
            ]
        return result

    async def _hourly_raw(self, statistic_ids: list[str], start: datetime, end: datetime) -> dict[str, list[tuple[datetime, float]]]:
        """Hourly change of statistics in their own unit (money for cost statistics)."""
        from homeassistant.components.recorder import get_instance  # noqa: PLC0415
        from homeassistant.components.recorder.statistics import statistics_during_period  # noqa: PLC0415

        rows = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period, self.hass, start, end, set(statistic_ids), "hour", None, {"change"}
        )
        return {
            statistic_id: [(dt_util.utc_from_timestamp(r["start"]), float(r.get("change") or 0.0)) for r in items]
            for statistic_id, items in rows.items()
        }

    async def energy_sources(self) -> dict[str, Any]:
        """Meters and prices from HA's Energy dashboard (both storage formats)."""
        try:
            from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415

            manager = await async_get_manager(self.hass)
            sources = (manager.data or {}).get("energy_sources", [])
        except Exception as err:  # noqa: BLE001 - energy not set up
            _LOGGER.debug("Energy preferences unreadable: %s", err)
            sources = []
        found: dict[str, Any] = {
            "solar": [], "grid_import": [], "grid_export": [], "battery_in": [], "battery_out": [],
            "import_cost": [], "import_price": None, "export_price": None,
        }
        for source in sources:
            kind = source.get("type")
            if kind == "solar":
                found["solar"].append(source["stat_energy_from"])
            elif kind == "battery":
                found["battery_out"].append(source["stat_energy_from"])
                found["battery_in"].append(source["stat_energy_to"])
            elif kind == "grid":
                # Older format: lists flow_from / flow_to. Newer: one flat source.
                flows_from = source.get("flow_from") or ([source] if source.get("stat_energy_from") else [])
                flows_to = source.get("flow_to") or ([source] if source.get("stat_energy_to") else [])
                for flow in flows_from:
                    stat = flow["stat_energy_from"]
                    found["grid_import"].append(stat)
                    cost = flow.get("stat_cost") or (f"{stat}_cost" if self.hass.states.get(f"{stat}_cost") else None)
                    if cost:
                        found["import_cost"].append(cost)
                    found["import_price"] = found["import_price"] or self._price(
                        flow.get("number_energy_price"), flow.get("entity_energy_price")
                    )
                for flow in flows_to:
                    found["grid_export"].append(flow["stat_energy_to"])
                    found["export_price"] = found["export_price"] or self._price(
                        flow.get("number_energy_price_export", flow.get("number_energy_price")),
                        flow.get("entity_energy_price_export", flow.get("entity_energy_price")),
                    )
        return found

    def _price(self, number: Any, entity_id: str | None) -> float | None:
        if number is not None:
            try:
                return float(number)
            except (TypeError, ValueError):
                return None
        if entity_id and (state := self.hass.states.get(entity_id)):
            try:
                return float(state.state)
            except ValueError:
                return None
        return None

    # ----------------------------------------------------------------- 1. panels

    async def async_optimizer_diagnosis(self) -> dict[str, Any]:
        resolved = self.console.resolved()
        now = dt_util.utcnow()
        recent_start = now - timedelta(days=DIAG_RECENT_DAYS)
        reference_start = recent_start - timedelta(days=DIAG_REFERENCE_DAYS)
        recent: dict[str, float | None] = {}
        reference: dict[str, float | None] = {}
        for optimizer in resolved.optimizers:
            statistic_id = optimizer.entities.get("accumulated_energy_yield")
            if not statistic_id:
                continue
            recent[optimizer.serial] = await self._change(statistic_id, recent_start, now)
            reference[optimizer.serial] = await self._change(statistic_id, reference_start, recent_start)
        result = optimizer_diagnosis(recent, reference, self.lang)
        result["recent_days"] = DIAG_RECENT_DAYS
        result["reference_days"] = DIAG_REFERENCE_DAYS
        return result

    async def _daily_diagnosis(self, _now: datetime | None = None) -> None:
        """Every evening: alert (once a week per panel) when a panel drops."""
        try:
            result = await self.async_optimizer_diagnosis()
        except HomeAssistantError as err:
            _LOGGER.debug("Optimizer diagnosis skipped: %s", err)
            return
        today = dt_util.now().date()
        bad = []
        for row in result["optimizers"]:
            if row["status"] != "bad":
                continue
            last = self.diag_alerts.get(row["serial"])
            if last and (today - date.fromisoformat(last)).days < DIAG_ALERT_EVERY_DAYS:
                continue
            self.diag_alerts[row["serial"]] = today.isoformat()
            bad.append(row)
        if not bad:
            return
        await self._async_save()
        lines = [
            tr(self.lang, "{serial} : {ratio} % des autres (d'habitude {usual} %).",
               serial=r["serial"], ratio=round(100 * r["ratio"]), usual=round(100 * r["ratio_reference"]) if r["ratio_reference"] else "?")
            for r in bad
        ]
        await self.console.async_notify(tr(self.lang, "🔎 Panneau à vérifier"), "\n".join(lines))
        await self.console._async_log_action(  # noqa: SLF001 - same package
            tr(self.lang, "Diagnostic : {count} panneau(x) en baisse", count=len(bad)), None
        )

    # ----------------------------------------------------------------- 2. battery health

    async def async_take_snapshot(self) -> dict[str, Any]:
        """Read the battery now and keep today's line (replaces an earlier one of the same day)."""
        layout = await self.console.async_battery_details()
        values, _ = await device_access.read_registers(self.console._device(), ["storage_rated_capacity"])  # noqa: SLF001
        rated = values.get("storage_rated_capacity")
        rated_kwh = float(rated) / 1000 if isinstance(rated, (int, float)) and rated > 100 else None
        snapshot = battery_snapshot(layout, dt_util.now().date().isoformat(), rated_kwh)
        if not snapshot["units"]:
            raise HomeAssistantError(tr(self.lang, "Aucune batterie déclarée : rien à suivre."))
        self.health = [s for s in self.health if s["date"] != snapshot["date"]] + [snapshot]
        self.health = self.health[-MAX_HEALTH_SNAPSHOTS:]
        await self._async_save()
        return snapshot

    async def _daily_snapshot(self, _now: datetime | None = None) -> None:
        if not self.console.resolved().battery_device_id:
            return
        try:
            await self.async_take_snapshot()
        except HomeAssistantError as err:
            _LOGGER.debug("Battery snapshot skipped: %s", err)

    async def async_battery_health(self) -> dict[str, Any]:
        trend = battery_trend(self.health, self.lang)
        trend["latest"] = self.health[-1] if self.health else None
        return trend

    # ----------------------------------------------------------------- 3. monthly report

    async def async_monthly_report(self, month: str | None = None) -> dict[str, Any]:
        """Energy and money for a calendar month ("2026-12"; default: this month)."""
        tz = dt_util.get_default_time_zone()
        today = dt_util.now().date()
        try:
            first = date.fromisoformat(f"{month}-01") if month else today.replace(day=1)
        except ValueError as err:
            raise ServiceValidationError(tr(self.lang, "Mois au format AAAA-MM attendu.")) from err
        next_first = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
        start = datetime.combine(first, time(), tz)
        end = min(datetime.combine(next_first, time(), tz), dt_util.now())
        sources = await self.energy_sources()
        if not sources["grid_import"]:
            raise HomeAssistantError(
                tr(self.lang, "Le tableau Énergie de Home Assistant n'a pas de compteur réseau : ajoute-le dans Paramètres › Tableaux de bord › Énergie.")
            )

        async def total(ids: list[str]) -> float:
            values = [await self._change(i, start, end) for i in ids]
            return sum(v for v in values if v is not None)

        balance = energy_balance(
            pv=await total(sources["solar"]),
            grid_import=await total(sources["grid_import"]),
            grid_export=await total(sources["grid_export"]),
            battery_in=await total(sources["battery_in"]),
            battery_out=await total(sources["battery_out"]),
        )
        # Off-peak share of what was bought, from hourly statistics.
        hc_import = None
        if self.hc_periods:
            hourly = await self._hourly(sources["grid_import"], start, end)
            per_hour = [(when.astimezone(tz).hour, kwh) for rows in hourly.values() for when, kwh in rows]
            hc_import, _ = split_hc(per_hour, self.hc_periods)
        cost = None
        if sources["import_cost"]:
            costs = [await self._change(i, start, end) for i in sources["import_cost"]]
            cost = sum(c for c in costs if c is not None) if any(c is not None for c in costs) else None
        money = report_money(
            balance,
            import_cost=cost,
            import_price=sources["import_price"],
            export_price=sources["export_price"],
            hc_import=hc_import,
        )
        return {
            "month": first.strftime("%Y-%m"),
            "from": start.isoformat(),
            "to": end.isoformat(),
            "partial": end < datetime.combine(next_first, time(), tz),
            "balance": balance,
            "money": money,
            "currency": self.hass.config.currency,
            "sources": {k: v for k, v in sources.items() if isinstance(v, list)},
            "hc_periods": self.hc_text,
        }

    # ----------------------------------------------------------------- 5. simulator

    async def _typical_day(self) -> tuple[list[float], list[float], int]:
        """Average hourly load and solar production over the last days."""
        sources = await self.energy_sources()
        tz = dt_util.get_default_time_zone()
        end = datetime.combine(dt_util.now().date(), time(), tz)
        start = end - timedelta(days=SIM_PROFILE_DAYS)
        ids = {k: sources[k] for k in ("solar", "grid_import", "grid_export", "battery_in", "battery_out")}
        hourly = await self._hourly([i for v in ids.values() for i in v], start, end)
        per_kind: dict[str, dict[datetime, float]] = {}
        for kind, statistic_ids in ids.items():
            bucket = per_kind.setdefault(kind, {})
            for statistic_id in statistic_ids:
                for when, kwh in hourly.get(statistic_id, []):
                    bucket[when] = bucket.get(when, 0.0) + kwh
        hours = sorted({w for bucket in per_kind.values() for w in bucket})
        load = [0.0] * 24
        pv = [0.0] * 24
        count = [0] * 24
        for when in hours:
            def g(kind: str) -> float:
                return per_kind.get(kind, {}).get(when, 0.0)
            hour = when.astimezone(tz).hour
            pv[hour] += g("solar")
            load[hour] += max(g("grid_import") + g("solar") - g("grid_export") - g("battery_in") + g("battery_out"), 0.0)
            count[hour] += 1
        days = max(count) if count else 0
        return (
            [load[h] / count[h] if count[h] else 0.0 for h in range(24)],
            [pv[h] / count[h] if count[h] else 0.0 for h in range(24)],
            days,
        )

    async def async_simulate(self, proposal: dict[str, Any]) -> dict[str, Any]:
        """Compare the current settings with a proposal on a typical recent day."""
        unknown = [k for k in proposal if k not in SIM_KEYS]
        if unknown:
            raise ServiceValidationError(tr(self.lang, "Réglage non simulable : {keys}", keys=", ".join(unknown)))
        load, pv, days = await self._typical_day()
        if days == 0 or sum(load) == 0:
            raise HomeAssistantError(
                tr(self.lang, "Pas assez d'historique dans le tableau Énergie pour simuler (il faut quelques jours).")
            )
        current = self.console.current_settings()
        notes: list[str] = []
        # A maximum discharge of 0 W is usually temporary: an automation that
        # blocks the battery during off-peak hours (the simulator already does
        # that while it charges from the grid). Simulating 0 W all day would
        # make the battery useless, so the inverter's maximum is used instead.
        if "max_discharging_power" not in proposal and str(current.get("max_discharging_power")) in ("0", "0.0"):
            entity_id = self.console.resolved().settings.get("max_discharging_power")
            state = self.hass.states.get(entity_id) if entity_id else None
            maximum = state.attributes.get("max") if state else None
            if maximum:
                current = {**current, "max_discharging_power": str(maximum)}
                notes.append(
                    tr(self.lang, "Décharge max à 0 W en ce moment (sans doute une automatisation pendant les heures creuses) : simulée à {max} W.", max=maximum)
                )
        capacity = await self._capacity_kwh()
        mode = str({**current, **proposal}.get("working_mode", ""))
        # Grid charging hours: TOU "+" periods in TOU mode, else the off-peak
        # hours given in the options (where an automation usually charges).
        tou = self.console.current_tou() or []
        hc = self.hc_periods
        hours_tou = tou_charge_hours(tou)
        hours_hc = [hc_fraction(h, hc) for h in range(24)]
        grid_hours = hours_tou if mode.startswith("time_of_use") else hours_hc
        sources = await self.energy_sources()
        # Price actually paid for each hour of the day over the same days
        # (hourly cost / hourly energy bought): off-peak and peak hours get
        # their own price. Else the current price of the Energy dashboard.
        price = sources["import_price"]
        hourly_price: list[float | None] | None = None
        if sources["import_cost"]:
            tz = dt_util.get_default_time_zone()
            end = datetime.combine(dt_util.now().date(), time(), tz)
            start = end - timedelta(days=SIM_PROFILE_DAYS)
            costs = await self._hourly_raw(sources["import_cost"], start, end)
            energy = await self._hourly(sources["grid_import"], start, end)
            cost_h, kwh_h = [0.0] * 24, [0.0] * 24
            for rows in costs.values():
                for when, value in rows:
                    cost_h[when.astimezone(tz).hour] += value
            for rows in energy.values():
                for when, value in rows:
                    kwh_h[when.astimezone(tz).hour] += value
            if sum(kwh_h) > 0 and sum(cost_h) > 0:
                price = sum(cost_h) / sum(kwh_h)
                if hc:
                    # Off-peak and peak prices, each from all the hours of its kind:
                    # with a battery, little is bought in some peak hours, so a
                    # per-hour price would be unreliable there.
                    share = [hc_fraction(h, hc) for h in range(24)]
                    price_hc = _kind_price(cost_h, kwh_h, share, True, price)
                    price_hp = _kind_price(cost_h, kwh_h, share, False, price)
                    hourly_price = [share[h] * price_hc + (1 - share[h]) * price_hp for h in range(24)]
                else:
                    # An hour with almost no purchase has no reliable price: use the average.
                    hourly_price = [cost_h[h] / kwh_h[h] if kwh_h[h] > 0.5 else price for h in range(24)]
        results = {}
        for name, overrides in (("current", None), ("proposal", proposal)):
            settings = sim_settings_from(current, capacity, grid_hours, overrides)
            results[name] = simulate(load, pv, settings, hc, hourly_price=hourly_price)
        return {
            "days": days,
            "capacity_kwh": capacity,
            "load_kwh": sum(load),
            "pv_kwh": sum(pv),
            "price": price,
            "hourly_price": [round(p, 4) for p in hourly_price] if hourly_price else None,
            "currency": self.hass.config.currency,
            "current": results["current"],
            "proposal": results["proposal"],
            "proposal_values": proposal,
            "current_values": {k: current.get(k) for k in SIM_KEYS},
            "grid_charge_hours": [round(v, 2) for v in grid_hours],
            "note": " ".join(
                notes
                + (
                    []
                    if (mode.startswith("time_of_use") or hc)
                    else [tr(self.lang, "Heures creuses non renseignées dans les options : la charge depuis le réseau n'est pas simulée.")]
                )
            )
            or None,
        }

    async def _capacity_kwh(self) -> float:
        """Usable battery capacity: rated capacity, else modules × 5 kWh."""
        resolved = self.console.resolved()
        entity_id = resolved.by_translation_key.get("storage_rated_capacity")
        if entity_id and (state := self.hass.states.get(entity_id)):
            try:
                value = float(state.state)
                return value / 1000 if value > 100 else value
            except ValueError:
                pass
        if self.health:
            return sum(u["capacity_kwh"] for u in self.health[-1]["units"]) or 5.0
        try:
            layout = await self.console.async_battery_details()
            return 5.0 * (layout.get("total_packs") or 1)
        except HomeAssistantError:
            return 5.0

    async def async_apply_proposal(self, proposal: dict[str, Any], context: Context | None = None) -> dict[str, Any]:
        """Write a simulated proposal: backup first, then each changed setting."""
        unknown = [k for k in proposal if k not in SIM_KEYS]
        if unknown:
            raise ServiceValidationError(tr(self.lang, "Réglage non simulable : {keys}", keys=", ".join(unknown)))
        backup = await self.console.async_backup(tr(self.lang, "Avant réglages du simulateur"))
        results = []
        # Same order as SETTINGS: the working mode last.
        for key in [s for s in SETTINGS_BY_KEY if s in proposal]:
            results.append(await self.console.async_set_setting(key, proposal[key], context))
        changed = [r for r in results if r.get("changed")]
        if changed:
            await self.console._async_log_action(  # noqa: SLF001
                tr(self.lang, "Simulateur : {count} réglage(s) appliqué(s)", count=len(changed)), context
            )
        return {"backup_id": backup["id"], "results": results}

    # ----------------------------------------------------------------- 4. holiday mode

    async def async_start_holiday(
        self, until: date | None, reserve_soc: float | None, context: Context | None = None
    ) -> dict[str, Any]:
        """One click before leaving: no grid charging, optional reserve, automation paused.

        Everything is saved first and brought back by async_stop_holiday (by
        hand, or automatically on the return date).
        """
        if self.holiday:
            raise ServiceValidationError(tr(self.lang, "Le mode absence est déjà actif."))
        if until is not None and until <= dt_util.now().date():
            raise ServiceValidationError(tr(self.lang, "La date de retour doit être dans le futur."))
        resolved = self.console.resolved()
        if "charge_from_grid" not in resolved.settings:
            raise HomeAssistantError(tr(self.lang, "Réglage « Charge depuis le réseau » introuvable : mode absence impossible."))
        if reserve_soc is not None:
            entity_id = resolved.settings.get("discharging_cutoff_soc")
            state = self.hass.states.get(entity_id) if entity_id else None
            maximum = state.attributes.get("max") if state else None
            if maximum is not None and reserve_soc > float(maximum):
                raise ServiceValidationError(
                    tr(self.lang, "Réserve trop haute : l'onduleur accepte au plus {max} %.", max=maximum)
                )
        backup = await self.console.async_backup(tr(self.lang, "Avant le mode absence"))
        paused = False
        pause = self.console.pause_entity
        if pause and (state := self.hass.states.get(pause)) and state.state == STATE_ON:
            await self.hass.services.async_call(
                pause.split(".")[0], "turn_off", {"entity_id": pause}, blocking=True, context=context
            )
            paused = True
        try:
            # A forced charge running now would refill the battery from the grid.
            await self.console.async_stop_force_battery(context)
        except HomeAssistantError as err:
            _LOGGER.debug("Nothing to stop before the holiday: %s", err)
        await self.console.async_set_setting("charge_from_grid", "off", context)
        if reserve_soc is not None:
            await self.console.async_set_setting("discharging_cutoff_soc", reserve_soc, context)
        self.holiday = {
            "since": dt_util.utcnow().isoformat(),
            "until": until.isoformat() if until else None,
            "backup_id": backup["id"],
            "paused": paused,
            "reserve_soc": reserve_soc,
        }
        await self._async_save()
        self._arm_holiday_timer()
        await self.console._async_log_action(  # noqa: SLF001
            tr(self.lang, "Mode absence activé (retour : {until})", until=until.isoformat() if until else "?"), context
        )
        return self.holiday

    async def async_stop_holiday(self, context: Context | None = None) -> dict[str, Any]:
        """Back home: restore the saved settings, then resume the automation."""
        if not self.holiday:
            raise ServiceValidationError(tr(self.lang, "Le mode absence n'est pas actif."))
        holiday = self.holiday
        self._cancel_holiday_timer()
        try:
            result = await self.console.async_restore(holiday["backup_id"])
        except (HomeAssistantError, ServiceValidationError) as err:
            await self.console.async_notify(
                tr(self.lang, "⚠️ Fin du mode absence"),
                tr(self.lang, "Restauration impossible : {error}. Restaure la sauvegarde à la main.", error=err),
            )
            raise
        pause = self.console.pause_entity
        if holiday.get("paused") and pause:
            await self.hass.services.async_call(
                pause.split(".")[0], "turn_on", {"entity_id": pause}, blocking=True, context=context
            )
        self.holiday = None
        await self._async_save()
        await self.console._async_log_action(tr(self.lang, "Mode absence terminé, réglages restaurés"), context)  # noqa: SLF001
        await self.console.async_notify(
            tr(self.lang, "🏠 Mode absence terminé"),
            tr(self.lang, "Réglages d'avant le départ restaurés ({count} écrit(s)).", count=len(result["written"])),
        )
        return result

    def _arm_holiday_timer(self) -> None:
        self._cancel_holiday_timer()
        if not self.holiday or not self.holiday.get("until"):
            return
        # Restore early on the return day, so the battery is ready for the evening.
        when = datetime.combine(
            date.fromisoformat(self.holiday["until"]), time(6, 0), dt_util.get_default_time_zone()
        )

        async def _end(_now: datetime) -> None:
            self._holiday_timer = None
            try:
                await self.async_stop_holiday()
            except (HomeAssistantError, ServiceValidationError) as err:
                _LOGGER.warning("Automatic end of the holiday mode failed: %s", err)

        if when <= dt_util.now():
            self.hass.async_create_task(_end(dt_util.now()))
        else:
            self._holiday_timer = async_track_point_in_time(self.hass, _end, when)

    @callback
    def _cancel_holiday_timer(self) -> None:
        if self._holiday_timer:
            self._holiday_timer()
            self._holiday_timer = None

    # ----------------------------------------------------------------- 6. setup assistant

    async def async_setup_status(self) -> dict[str, Any]:
        """Checklist for a first setup, and what the installation has."""
        console = self.console
        resolved = console.resolved()
        inverter = None
        if resolved.inverter_device_id:
            from homeassistant.helpers import device_registry as dr  # noqa: PLC0415

            device = dr.async_get(self.hass).async_get(resolved.inverter_device_id)
            inverter = device.model if device else None
        caps = capabilities(
            model=inverter,
            has_battery=bool(resolved.battery_device_id),
            optimizers=len(resolved.optimizers),
            has_power_meter="power_meter_active_power" in resolved.by_translation_key,
            settings_found=len(resolved.settings),
        )
        sources = await self.energy_sources()
        _, hc_error = parse_hc_periods(self.hc_text, self.lang)
        steps = [
            ("write_access", caps["write_access"], tr(self.lang, "Accès en écriture (identifiant installateur dans Huawei Solar, option « réglages de l'onduleur » activée)")),
            ("battery", caps["battery"], tr(self.lang, "Batterie détectée")),
            ("optimizers", caps["optimizers"] > 0, tr(self.lang, "Optimiseurs détectés ({count})", count=caps["optimizers"])),
            ("backup", bool(console.backups), tr(self.lang, "Première sauvegarde des réglages")),
            ("notify", bool(console.notify_targets), tr(self.lang, "Téléphone(s) pour les alertes (options de la console)")),
            ("pause", bool(console.pause_entity), tr(self.lang, "Interrupteur de pause de ton automatisation (facultatif)")),
            ("energy", bool(sources["grid_import"] and sources["solar"]), tr(self.lang, "Tableau Énergie de HA avec réseau et solaire (bilan, simulateur)")),
            ("hc", bool(self.hc_periods) and not hc_error, tr(self.lang, "Heures creuses dans les options (facultatif)")),
            ("health", bool(self.health), tr(self.lang, "Premier relevé de santé batterie")),
        ]
        return {
            "capabilities": caps,
            "steps": [{"key": k, "done": d, "label": label} for k, d, label in steps],
            "hc_error": hc_error,
        }


def _kind_price(cost_h: list[float], kwh_h: list[float], share: list[float], off_peak: bool, fallback: float) -> float:
    """Average price paid in off-peak (or peak) hours.

    Only the hours that are entirely of that kind are used: an hour that
    holds the start or end of an off-peak period (e.g. 06:00-06:56 off-peak,
    then peak) mixes both prices, and with a battery charging from the grid
    most of its energy is off-peak. Counting part of it as peak would pull
    the peak price towards the off-peak one. When the pure hours bought too
    little (under 1 kWh), the mixed hours are added, weighted by their share.
    """
    def weight(h: int) -> float:
        return share[h] if off_peak else 1 - share[h]

    pure = [h for h in range(24) if weight(h) == 1]
    cost = sum(cost_h[h] for h in pure)
    kwh = sum(kwh_h[h] for h in pure)
    if kwh >= 1:
        return cost / kwh
    cost = sum(cost_h[h] * weight(h) for h in range(24))
    kwh = sum(kwh_h[h] * weight(h) for h in range(24))
    return cost / kwh if kwh >= 1 else fallback
