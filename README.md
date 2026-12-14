# Huawei Solar Console

**A SUN2000-app-style console for Huawei inverters and LUNA2000 batteries, inside Home Assistant.**

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
![Home Assistant 2026.8+](https://img.shields.io/badge/Home%20Assistant-2026.8%2B-blue)
![Languages](https://img.shields.io/badge/languages-English%20%7C%20Fran%C3%A7ais-green)

Huawei Solar Console adds an **"Inverter"** page to the Home Assistant sidebar ("Onduleur" in French). From there you can read, back up, check and change the settings of your Huawei SUN2000 inverter and LUNA2000 battery, follow the health of your panels and battery, and get alerts. You don't need the SUN2000 app or FusionSolar for everyday use.

It is built **on top of the [Huawei Solar](https://github.com/wlcrs/huawei_solar) integration** and reuses its connection. It never opens a second Modbus connection: the inverter only accepts one.

> **Status: experimental (v0.4).** In daily use on a SUN2000-6KTL-L1 with a LUNA2000 battery (3 modules) and 15 optimizers. Other models should work if Huawei Solar supports them, but they are untested. Feedback and issues are welcome.

---

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [First steps](#first-steps)
- [Safety and guard rails](#safety-and-guard-rails)
- [Services (for automations)](#services-for-automations)
- [Troubleshooting](#troubleshooting)
- [FAQ](#faq)
- [Contributing and languages](#contributing-and-languages)
- [Disclaimer](#disclaimer)
- [Français (résumé)](#français-résumé)

---

## Features

The sidebar page has these tabs. Tabs that do not apply to your installation (no battery, no optimizers) are hidden automatically.

| Tab | What you get |
|---|---|
| **Identity** | Model, serial numbers, firmware versions, live values, inverter clock and time zone (with a one-click time zone fix). |
| **Battery & power** | Battery and power settings, each checked against the limits the inverter announces before it is written. Forced charge / discharge until a target SOC or for a set time. |
| **Battery modules** | Every battery unit and module with serial number, firmware, SOC, health, temperature and lifetime energy. Includes an *add a battery* wizard; the actual declaration is in an **expert mode** that is off by default. |
| **Battery health** | One record per day, kept for two years: state of health (SOH), equivalent full cycles, and the differences between modules (charge, temperature, wear). A chart and warnings when one module drifts. |
| **Modes & TOU** | Working mode, time-of-use periods (format checked before writing), grid feed-in limitation (unlimited, zero, W or %). |
| **Simulator** | Compares your current settings with the ones you propose, on a typical day built from your last 14 days: grid purchases (off-peak and peak), feed-in, battery use, SOC and cost. You can then apply the proposal, with a backup taken first. |
| **Holiday** | One click before leaving: everything is backed up, your own battery automation is paused, grid charging stops, and you can set a higher battery reserve. Everything is restored and checked at 06:00 on your return date. |
| **Optimizers** | Live table of all optimizers, plus a **panel diagnosis**: each panel is compared with the panels that usually produce like it, so seasonal changes don't raise false alarms but a panel that drops (dirt, new shade, connector, faulty optimizer) is flagged. Checked every evening. |
| **Monthly report** | Solar production, home consumption, grid purchases (off-peak share), feed-in, self-consumption, self-sufficiency, cost and savings. Based on Home Assistant's Energy dashboard. Copy-to-clipboard text to share. |
| **Alarms** | Active alarms (inverter and optimizers), the alarm history stored in the inverter (30 days or 1 year) and notification settings with a test button. |
| **Backups** | Dated backups of all settings (30 kept), with the number of differences from the current settings. Restore, export to a file and import from a file. |
| **Journal** | Every settings change, with before → after and **who made it**: the console, a person in Home Assistant, an automation or script, or something outside Home Assistant (FusionSolar, SUN2000 app). |
| **Setup assistant** | What is ready and what is left to do, and the installation detected (model, phases, battery, optimizers, meter, write access). |
| **Inverter password** | Huawei's official procedure to reset the inverter login password when nobody knows it anymore (for example when the installer is gone), with checkboxes. It keeps your FusionSolar plant and its history. |

**Also included:**

- **Notifications** to the phones you choose: new alarm, optimizers offline for more than 30 minutes in daylight, a panel that drops, the end of holiday mode and, optionally, a setting changed outside Home Assistant.
- **Sensors**: active alarms, optimizers online, last backup, differences with the last backup.
- **Event** `huawei_solar_console_alarm` on every new alarm, for your own automations.
- **English and French.** The page follows the language of your Home Assistant profile; any other language shows English.

**Deliberately not available:** inverter shutdown/start-up, off-grid switching, grid code, and firmware updates. These stay in the SUN2000 app or with your installer.

---

## Requirements

1. **Home Assistant 2026.8 or newer**, with **[HACS](https://hacs.xyz/)** installed.
2. **The [Huawei Solar](https://github.com/wlcrs/huawei_solar) integration**, installed and working. Your inverter, battery and optimizers must already show up in Home Assistant.
3. **Write access in Huawei Solar.** Without it the console can still read, but it can't change anything. To check, open *Settings → Devices & services → Huawei Solar*. If you don't see setting entities such as *Battery working mode* or *End-of-discharge SOC*:
   - remove and re-add Huawei Solar, and tick **"Advanced: elevate permissions"** in the connection step;
   - enter the **installer** user name and password of the inverter when asked. If nobody knows the password, the **Inverter password** tab explains Huawei's official reset procedure.
4. *(Optional but recommended)* the **Energy dashboard** set up in Home Assistant (*Settings → Dashboards → Energy*), with your grid meter and solar production, and ideally your battery and electricity price. The monthly report and the simulator use it.

---

## Installation

### Step 1: add the repository to HACS

1. In Home Assistant, open **HACS**.
2. Click the **⋮** menu (top right) → **Custom repositories**.
3. Repository: `https://github.com/narmod/huawei-solar-console`. Type: **Integration**. Click **Add**.

### Step 2: download it

1. In HACS, search for **Huawei Solar Console** and open it.
2. Click **Download**, then confirm.
3. **Restart Home Assistant** (*Settings → System → ⏻ → Restart Home Assistant*).

### Step 3: add the integration

1. Go to **Settings → Devices & services → Add integration**.
2. Search for **Huawei Solar Console**.
3. Choose your inverter (the Huawei Solar entry).
4. *(Optional)* If you have **your own automation that drives the battery** (for example a smart charging schedule), pick the switch or `input_boolean` that turns it on and off. The console pauses it during a restore or a holiday, so the two don't fight.
5. Click **Submit**. A new **Inverter** item appears in the sidebar (for administrators).

That's it: open **Inverter** in the sidebar. It is a good idea to start with the **Setup assistant** tab.

### Updating

HACS shows an update when a new version is released. Click **Update**, then restart Home Assistant. Your backups, journal and battery health records are kept.

### Uninstalling

*Settings → Devices & services → Huawei Solar Console → ⋮ → Delete*, then remove it from HACS and restart. Nothing is changed in your inverter when you remove it.

---

## Configuration

All options are in **Settings → Devices & services → Huawei Solar Console → Configure**:

| Option | What it does |
|---|---|
| **Automation switch** | Your battery automation's on/off switch (optional, see step 3 above). |
| **Send notifications to** | One or more notify services, usually your phones (`mobile_app_…`). Alerts are only sent if you pick at least one. |
| **Warn when a setting changes outside Home Assistant** | Sends a notification when someone changes a setting from FusionSolar or the SUN2000 app. |
| **Off-peak hours** | Your off-peak periods, for example `00:56-06:56, 14:56-16:56` or `22:00-06:00`. Used by the monthly report (off-peak share) and the simulator (grid charging and off-peak/peak prices). Leave empty if you have a single tariff. |
| **Expert mode** | Allows declaring a new battery or module from Home Assistant. **Leave it off** unless you are adding a battery and have read the wizard. |

---

## First steps

1. **Setup assistant tab**: check that everything you need is ticked.
2. **Backups tab → Back up now.** Do this before changing anything. Then **Export (file)** to keep a copy outside Home Assistant.
3. **Alarms tab → Send a test notification** to check that alerts reach your phone.
4. **Battery health tab → Record now** to take the first record (after that it is automatic, every day at 12:30).
5. Look at the **Optimizers** and **Monthly report** tabs. They need a few days of history to be meaningful.

---

## Safety and guard rails

This integration **writes to your inverter**, so it is careful by design:

- **Every write asks for confirmation** and shows the old and the new value. Sensitive actions (feed-in limitation, expert mode) ask you to **type a word** instead of just clicking OK.
- **Values are checked** against the minimum and maximum the inverter announces, and impossible combinations are refused (for example a forced discharge below the end-of-discharge SOC).
- **Automatic backup** before anything that is hard to undo: restore, TOU change, feed-in limitation, simulator proposal, holiday mode, expert write.
- **Restore shows what will change first**, writes only the settings that differ (the working mode last), then **re-reads the inverter** and reports anything that did not take.
- **Expert mode is off by default.** It can only **fill empty slots**, in a fixed order. It never changes or removes a battery that is already declared. Each write is read back after 5 seconds and **undone automatically** if the read-back does not match.
- **Journal**: every change is recorded with its origin, so you can always see who changed what, and restore.
- **No second connection** to the inverter: direct reads go through Huawei Solar's own connection, one at a time.

Keep the **SUN2000 app** installed as a backup, just in case.

---

## Services (for automations)

All services are under `huawei_solar_console.*` and can be used in automations and scripts. If you have several inverters, add `config_entry_id`.

| Service | What it does |
|---|---|
| `backup` | Back up all settings (optional `label`). |
| `restore` | Restore a backup (`backup_id`, the latest if empty; `dry_run: true` to only see what would change). |
| `list_backups` / `delete_backup` | List backups with their differences / delete one. |
| `export_backups` / `import_backups` | Export / import backups as JSON (import never writes to the inverter). |
| `set_setting` | Write one setting (`key`, `value`) after a bounds check. |
| `set_tou_periods` | Write TOU periods, one per line: `HH:MM-HH:MM/1234567/+` (charge) or `/-` (discharge). |
| `force_battery` / `stop_force_battery` | Forced charge or discharge (`action`, `power`, and `target_soc` **or** `duration`) / stop it. |
| `set_feed_in_limit` | Grid feed-in limitation (`mode`: `unlimited`, `zero`, `watts`, `percent`; `value`). |
| `set_time_zone` | Inverter time zone in minutes from UTC, without daylight saving time (e.g. `60` for Paris). |
| `start_holiday` / `stop_holiday` | Holiday mode (`until`: return date; optional `reserve_soc`) / end it now. |
| `battery_snapshot` | Take a battery health record now. |
| `monthly_report` | Return a month's report (`month`: `YYYY-MM`). |
| `test_notification` | Send a test notification. |
| `expert_battery_write` | Expert mode only: declare a battery or module in an empty slot. |

Example: back up every Sunday night.

```yaml
automation:
  - alias: "Weekly inverter backup"
    triggers:
      - trigger: time
        at: "03:00:00"
    conditions:
      - condition: time
        weekday: sun
    actions:
      - action: huawei_solar_console.backup
        data:
          label: "Weekly"
```

---

## Troubleshooting

**"Huawei Solar is not loaded" or the integration does not start.**
Huawei Solar must be set up and working first. The console waits for it and retries automatically after a restart.

**The settings tabs are empty or read-only.**
Huawei Solar has no write access. See [Requirements](#requirements), point 3.

**"Read failed" / timeouts when reading battery modules, alarm history or the clock.**
These are read directly from the inverter through Huawei Solar's connection. If Huawei Solar itself is disconnected (Wi-Fi to the inverter, dongle), they fail too. Check Huawei Solar first, then try again. Make sure no other app (SUN2000 app, another Modbus tool) is connected to the inverter at the same time.

**The monthly report or the simulator says the Energy dashboard has no grid meter.**
Set up *Settings → Dashboards → Energy* with at least your grid consumption and solar production. The results need a few days of history.

**Off-peak share is missing in the report, or the simulator does not simulate grid charging.**
Fill in **Off-peak hours** in the options (format `HH:MM-HH:MM`, separated by commas).

**The panel diagnosis says "too little sun" or "not enough history".**
This is normal during the first weeks or on very grey days. It needs about 5 weeks of optimizer history for the full comparison.

**The clock shows a large difference.**
Use the time zone button in the Identity tab. The clock itself is set by the dongle or FusionSolar; the console only fixes the time zone.

**I don't receive notifications.**
Pick at least one notify service in the options, then use **Send a test notification** in the Alarms tab.

**The panel does not update after an update.**
Refresh the page in your browser (or clear the cache in the companion app).

For any other problem, please [open an issue](https://github.com/narmod/huawei-solar-console/issues) with your inverter model, your Home Assistant and Huawei Solar versions, and the relevant lines from *Settings → System → Logs*.

---

## FAQ

**Does it replace Huawei Solar?** No. It sits on top of it and needs it.

**Does it work without a battery or without optimizers?** Yes. The tabs that need them are hidden.

**Does it send my data anywhere?** No. Everything stays in your Home Assistant. Notifications only go to the services you choose.

**Can it search for a new optimizer?** Not yet. Huawei does not document that command. Use the SUN2000 app for now.

**Will I lose my FusionSolar history?** No. Nothing in the console touches FusionSolar, and the password reset procedure in the console keeps your plant and history.

---

## Contributing and languages

Issues and pull requests are welcome. The calculations are in plain Python modules (`logic.py`, `analysis.py`) with unit tests; run `pytest` with `pytest-homeassistant-custom-component` and `huawei-solar` installed.

To add a language: add a dictionary next to `EN` in `www/huawei-solar-console-panel.js` and in `i18n.py`, and a `translations/<language>.json` file.

---

## Disclaimer

This project writes settings to your inverter and battery. Use it at your own risk, and keep the SUN2000 app as a fallback. It is a community project and is **not affiliated with or endorsed by Huawei**.

License: see [LICENSE](LICENSE).

---

## Français (résumé)

Une console « façon app SUN2000 » dans Home Assistant pour les onduleurs Huawei SUN2000 et les batteries LUNA2000. Elle s'appuie sur l'intégration [Huawei Solar](https://github.com/wlcrs/huawei_solar), qui doit avoir l'accès installateur. Elle offre : réglages vérifiés, sauvegardes et restauration, journal des changements, alarmes et notifications, diagnostic des panneaux, santé de la batterie, bilan du mois, simulateur, mode absence, et la procédure officielle de réinitialisation du mot de passe de l'onduleur. Le panneau est en français si votre profil Home Assistant est en français.

**Installation :** HACS → ⋮ → Dépôts personnalisés → `https://github.com/narmod/huawei-solar-console` (type *Intégration*) → Télécharger → redémarrer Home Assistant → Paramètres → Appareils et services → Ajouter une intégration → *Huawei Solar Console*. Commencez ensuite par l'onglet **Assistant de démarrage**.
