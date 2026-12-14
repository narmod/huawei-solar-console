"""Unit tests for the v0.4 calculations (no Home Assistant needed)."""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).parents[1] / "custom_components" / "huawei_solar_console" / "analysis.py"
sys.path.insert(0, str(_PATH.parent))
_spec = importlib.util.spec_from_file_location("hsc_analysis", _PATH)
analysis = importlib.util.module_from_spec(_spec)
sys.modules["hsc_analysis"] = analysis
_spec.loader.exec_module(analysis)


# ------------------------------------------------------------- optimizers


def test_diagnosis_flags_a_drop_not_a_shaded_panel():
    # C is always in the shade (half of the others): it stays "ok".
    # B usually produces like the others but dropped to 60 %: "bad".
    reference = {"A": 10.0, "B": 10.0, "C": 5.0, "D": 10.0}
    recent = {"A": 3.0, "B": 1.8, "C": 1.5, "D": 3.0}
    result = analysis.optimizer_diagnosis(recent, reference)
    status = {r["serial"]: r["status"] for r in result["optimizers"]}
    assert status == {"A": "ok", "B": "bad", "C": "ok", "D": "ok"}
    assert result["counts"]["bad"] == 1
    assert result["note"] is None


def test_diagnosis_without_sun_or_history():
    dark = analysis.optimizer_diagnosis({"A": 0.1, "B": 0.1}, {"A": 5.0, "B": 5.0})
    assert {r["status"] for r in dark["optimizers"]} == {"unknown"}
    assert dark["note"]
    # No reference yet: only very low panels are flagged.
    young = analysis.optimizer_diagnosis({"A": 3.0, "B": 3.0, "E": 3.0, "C": 1.2, "D": 2.0}, {})
    status = {r["serial"]: r["status"] for r in young["optimizers"]}
    assert status["C"] == "bad" and status["D"] == "warn" and status["A"] == "ok"


def test_diagnosis_english_hint():
    result = analysis.optimizer_diagnosis({"A": 3.0, "B": 1.0}, {"A": 3.0, "B": 3.0}, "en")
    hint = next(r["hint"] for r in result["optimizers"] if r["serial"] == "B")
    assert hint.startswith("Much lower")


# ------------------------------------------------------------- battery

LAYOUT = {
    "total_packs": 3,
    "units": [
        {
            "unit": 1, "configured": True, "pack_count": 3, "serial_number": "TA1",
            "state_of_health": 98, "total_charge": 6404.0, "total_discharge": 6334.0,
            "packs": [
                {"pack": 1, "configured": True, "state_of_capacity": 92, "maximum_temperature": 22.9, "total_discharge": 2243.6},
                {"pack": 2, "configured": True, "state_of_capacity": 92, "maximum_temperature": 25.1, "total_discharge": 2042.2},
                {"pack": 3, "configured": True, "state_of_capacity": 90, "maximum_temperature": 24.7, "total_discharge": 2048.2},
            ],
        },
        {"unit": 2, "configured": False, "packs": []},
    ],
}


def test_battery_snapshot_cycles_and_spreads():
    snap = analysis.battery_snapshot(LAYOUT, "2026-12-14", None)
    unit = snap["units"][0]
    assert len(snap["units"]) == 1
    assert unit["capacity_kwh"] == 15.0  # 3 modules x 5 kWh
    assert unit["cycles"] == round(6334 / 15, 1)
    assert unit["soc_spread"] == 2
    assert round(unit["temperature_spread"], 1) == 2.2
    assert 9 < unit["discharge_spread_pct"] < 10
    # Rated capacity read from the inverter wins over the default.
    assert analysis.battery_snapshot(LAYOUT, "2026-12-14", 13.8)["units"][0]["capacity_kwh"] == 13.8


def test_battery_trend():
    first = analysis.battery_snapshot(LAYOUT, "2026-11-14", None)
    later_layout = {
        **LAYOUT,
        "units": [{**LAYOUT["units"][0], "state_of_health": 97, "total_discharge": 6634.0}],
    }
    last = analysis.battery_snapshot(later_layout, "2026-12-14", None)
    trend = analysis.battery_trend([first, last])
    unit = trend["units"][0]
    assert unit["days"] == 30
    assert unit["soh_change"] == -1
    assert unit["cycles_per_month"] == 20.0
    assert len(unit["history"]) == 2


def test_battery_trend_warns_on_spread():
    layout = {
        "units": [{
            **LAYOUT["units"][0],
            "packs": [
                {"pack": 1, "configured": True, "state_of_capacity": 90, "maximum_temperature": 20, "total_discharge": 2000},
                {"pack": 2, "configured": True, "state_of_capacity": 70, "maximum_temperature": 31, "total_discharge": 1500},
            ],
        }]
    }
    trend = analysis.battery_trend([analysis.battery_snapshot(layout, "2026-12-14", None)])
    assert len(trend["units"][0]["warnings"]) == 3


# ------------------------------------------------------------- report


def test_parse_hc_periods():
    periods, error = analysis.parse_hc_periods("00:56-06:56, 14:56-16:56")
    assert error is None and periods == [(56, 416), (896, 1016)]
    periods, error = analysis.parse_hc_periods("22:00-06:00")
    assert periods == [(1320, 1440), (0, 360)]
    _, error = analysis.parse_hc_periods("22h-6h")
    assert error
    assert analysis.parse_hc_periods("") == ([], None)


def test_hc_fraction_and_split():
    periods, _ = analysis.parse_hc_periods("00:56-06:56")
    assert round(analysis.hc_fraction(0, periods), 3) == round(4 / 60, 3)
    assert analysis.hc_fraction(3, periods) == 1.0
    assert round(analysis.hc_fraction(6, periods), 3) == round(56 / 60, 3)
    assert analysis.hc_fraction(12, periods) == 0.0
    hc, hp = analysis.split_hc([(3, 2.0), (12, 1.0)], periods)
    assert hc == 2.0 and hp == 1.0


def test_energy_balance_and_money():
    balance = analysis.energy_balance(pv=300, grid_import=200, grid_export=50, battery_in=100, battery_out=90)
    assert balance["consumption"] == 440
    assert balance["self_used"] == 250
    assert round(balance["self_consumption_rate"], 3) == round(250 / 300, 3)
    assert round(balance["autonomy"], 3) == round(1 - 200 / 440, 3)
    money = analysis.report_money(balance, import_cost=50.0, import_price=0.3, export_price=0.1, hc_import=150)
    assert money["average_price"] == 0.25  # recorded cost wins over the fixed price
    assert money["solar_savings"] == 62.5
    assert money["export_income"] == 5.0
    assert money["hc_share"] == 0.75
    fixed = analysis.report_money(balance, import_cost=None, import_price=0.2, export_price=None)
    assert fixed["import_cost"] == 40.0 and fixed["export_income"] is None


# ------------------------------------------------------------- simulator

# Winter-like day: 0.5 kWh every hour, sun from 10 h to 15 h.
LOAD = [0.5] * 24
PV = [0.0] * 10 + [1.0] * 6 + [0.0] * 8


def test_simulate_without_battery_room():
    settings = analysis.SimSettings(capacity_kwh=0.001, discharge_cutoff_soc=0)
    result = analysis.simulate(LOAD, PV, settings)
    assert round(result["import"], 2) == 9.0  # 18 h without sun x 0.5
    assert round(result["export"], 2) == 3.0


def test_simulate_battery_and_grid_charge():
    periods, _ = analysis.parse_hc_periods("01:00-05:00")
    hours = [analysis.hc_fraction(h, periods) for h in range(24)]
    base = {"working_mode": "maximise_self_consumption", "discharging_cutoff_soc": "20", "charging_cutoff_soc": "100",
            "grid_charge_cutoff_soc": "95", "grid_charging_power": "3000", "max_charging_power": "5000",
            "max_discharging_power": "5000", "charge_from_grid": "off"}
    no_grid = analysis.simulate(LOAD, PV, analysis.sim_settings_from(base, 15, hours), periods)
    with_grid = analysis.simulate(LOAD, PV, analysis.sim_settings_from(base, 15, hours, {"charge_from_grid": "on"}), periods)
    # Without grid charging, the solar surplus (3 kWh) covers part of the night.
    assert no_grid["export"] < 0.01
    assert no_grid["import_hc"] is not None
    # With grid charging, peak purchases fall and off-peak purchases rise.
    assert with_grid["import_hp"] < no_grid["import_hp"]
    assert with_grid["import_hc"] > no_grid["import_hc"]
    assert with_grid["soc_min"] >= 20 - 1e-6


def test_tou_charge_hours():
    hours = analysis.tou_charge_hours(["01:00-05:00/1234567/+", "05:00-01:00/1234567/-"])
    assert hours[1:5] == [1.0] * 4 and hours[0] == 0.0 and hours[12] == 0.0


def test_capabilities():
    caps = analysis.capabilities(model="SUN2000-6KTL-L1", has_battery=True, optimizers=15, has_power_meter=False, settings_found=13)
    assert caps["phases"] == 1 and caps["write_access"] and caps["optimizers"] == 15
    assert analysis.capabilities(model="SUN2000-10KTL-M1", has_battery=False, optimizers=0, has_power_meter=True, settings_found=0)["phases"] == 3


def test_diagnosis_peers_move_together_with_the_season():
    """Real case (14/12/2026): six panels of one orientation lost ~15 % together
    against the others as the sun got lower. Not a fault. One panel losing alone is."""
    reference = {f"S{i}": 3.0 for i in range(6)} | {f"E{i}": 2.0 for i in range(6)} | {"N1": 1.25, "N2": 1.4}
    recent = {f"S{i}": 3.2 for i in range(6)} | {f"E{i}": 2.55 for i in range(6)} | {"N1": 1.74, "N2": 1.9}
    result = analysis.optimizer_diagnosis(recent, reference)
    assert result["counts"]["warn"] == 0 and result["counts"]["bad"] == 0
    recent["S0"] = 2.0  # one south panel loses a third on its own
    status = {r["serial"]: r["status"] for r in analysis.optimizer_diagnosis(recent, reference)["optimizers"]}
    assert status["S0"] == "bad"
    assert all(v == "ok" for k, v in status.items() if k != "S0")


def test_no_discharge_while_charging_from_grid():
    periods, _ = analysis.parse_hc_periods("01:00-05:00")
    hours = [analysis.hc_fraction(h, periods) for h in range(24)]
    settings = analysis.SimSettings(capacity_kwh=15, discharge_cutoff_soc=20, charge_from_grid=True,
                                    grid_charge_cutoff_soc=95, grid_charge_kw=3, grid_charge_hours=hours)
    day = analysis.simulate(LOAD, PV, settings, periods)
    first = day["hours"][1]  # first full off-peak hour, battery not full yet
    assert first["soc"] < 95
    assert first["discharge"] == 0 and first["import"] >= 0.5  # the home runs on the grid


def test_simulate_cost_uses_hourly_prices():
    prices = [0.1] * 7 + [0.2] * 17
    settings = analysis.SimSettings(capacity_kwh=0.001, discharge_cutoff_soc=0)
    result = analysis.simulate(LOAD, PV, settings, hourly_price=prices)
    expected = sum(h["import"] * p for h, p in zip(result["hours"], prices))
    assert abs(result["cost"] - expected) < 0.01
    assert analysis.simulate(LOAD, PV, settings)["cost"] is None


def test_kind_price_ignores_mixed_hours():
    """A mixed hour full of off-peak grid charging must not lower the peak price."""
    from custom_components.huawei_solar_console.insights import _kind_price

    share = [0.0] * 24
    share[1:6] = [1.0] * 5
    share[6] = 0.93  # 06:00-06:56 off-peak, then peak
    kwh = [0.0] * 24
    cost = [0.0] * 24
    for h in range(1, 6):
        kwh[h], cost[h] = 4.0, 4.0 * 0.1589
    kwh[6], cost[6] = 3.0, 3.0 * 0.1589  # almost all bought off-peak
    for h in range(7, 24):
        kwh[h], cost[h] = 0.1, 0.1 * 0.2142
    assert abs(_kind_price(cost, kwh, share, False, 0.17) - 0.2142) < 1e-9
    assert abs(_kind_price(cost, kwh, share, True, 0.17) - 0.1589) < 1e-9
