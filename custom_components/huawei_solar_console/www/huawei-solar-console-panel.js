// Huawei Solar Console – sidebar panel (no build step, plain web component).
//
// Guard rails on the panel side:
// - every write asks for a confirmation that shows the old and the new value;
// - settings go through huawei_solar_console.set_setting, which re-checks the
//   bounds announced by the inverter and journals the change;
// - sensitive actions (feed-in limit) ask to type a word, not just click OK.
const DOMAIN = "huawei_solar_console";

// ---------------------------------------------------------------- languages
// The panel follows the language of the Home Assistant user profile: French for
// any French locale, English otherwise. Strings are written in French in the
// code and looked up in EN (bottom of this file); a missing entry shows French.
// To add a language: add a dictionary like EN and a branch in setLanguage().
let LANG = "fr";
let DICT = null;
const setLanguage = (hass) => {
  const language = (hass?.locale?.language || hass?.language || "en").toLowerCase();
  LANG = language.startsWith("fr") ? "fr" : "en";
  DICT = LANG === "fr" ? null : EN;
};
// t("Texte {n}", { n: 3 }) -> translated text with placeholders filled.
const t = (text, vars = {}) => {
  const template = (DICT && DICT[text]) || text;
  return template.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m));
};
const dateLocale = () => (LANG === "fr" ? "fr-FR" : undefined);
const fmtDate = (v) => new Date(v).toLocaleString(dateLocale());

// [key, label, what the installation must have] — model detection hides the
// tabs that do not apply (no battery, no optimizers).
const TABS = [
  ["identity", "Identité"],
  ["battery", "Batterie & puissances", "battery"],
  ["packs", "Modules batterie", "battery"],
  ["health", "Santé batterie", "battery"],
  ["modes", "Modes & TOU"],
  ["simulator", "Simulateur", "battery"],
  ["holiday", "Absence", "battery"],
  ["optimizers", "Optimiseurs", "optimizers"],
  ["report", "Bilan du mois"],
  ["alarms", "Alarmes"],
  ["backups", "Sauvegardes"],
  ["journal", "Journal"],
  ["setup", "Assistant de démarrage"],
  ["reset", "Mot de passe onduleur"],
];

// Settings the simulator can change, with their input type.
const SIM_FIELDS = [
  ["working_mode", "select"],
  ["charge_from_grid", "switch"],
  ["discharging_cutoff_soc", "number"],
  ["charging_cutoff_soc", "number"],
  ["grid_charge_cutoff_soc", "number"],
  ["grid_charging_power", "number"],
  ["max_discharging_power", "number"],
];

const MODE_LABELS = {
  maximise_self_consumption: "Autoconsommation max",
  time_of_use_luna2000: "Heures creuses (TOU)",
  fully_fed_to_grid: "Tout injecter au réseau",
  third_party_control: "Pilotage tiers",
  charge: "Charger la batterie",
  fed_to_grid: "Injecter au réseau",
  disable: "Désactivé",
  active_capacity_control: "Contrôle de capacité active",
  apparent_power_limit: "Limite de puissance apparente",
};

const FEED_IN_LABELS = {
  unlimited: "Illimitée (tout le surplus part au réseau)",
  zero: "Zéro injection",
  watts: "Limitée à une puissance (W)",
  percent: "Limitée à un pourcentage de la puissance nominale (%)",
};

// Official Huawei procedure to reset the inverter login password (SUN2000 user
// manual "Resetting the Password" and the technical note "SUN2000 Inverter Reset
// WLAN Password"). Generic text, no personal data. Items may contain simple HTML.
// The key point: nothing is erased in FusionSolar, the plant and its history stay.
const RESET_STEPS = [
  {
    title: "Avant de commencer",
    items: [
      "Cette procédure officielle Huawei remet à zéro le <b>mot de passe de connexion à l'onduleur</b> (app SUN2000 / FusionSolar en local). Elle <b>n'efface pas</b> la centrale FusionSolar ni son historique, ni les réglages de l'onduleur.",
      "Note le <b>nom du WiFi (SSID) et le mot de passe (PSW)</b> imprimés sur l'étiquette sur le côté de l'onduleur : il faudra s'y connecter.",
      "Installe l'app <b>SUN2000</b> (ou FusionSolar) sur ton téléphone et garde-le à portée du WiFi de l'onduleur.",
      "Par précaution : onglet <b>Sauvegardes</b> › Sauvegarder maintenant, puis Exporter (fichier).",
      "Choisis un moment de <b>plein jour</b> : l'onduleur doit être alimenté par les panneaux (DC) et le réseau (AC) en même temps.",
      "Vérifie que les voyants sont <b>vert fixe ou vert clignotant lent depuis plus de 3 minutes</b> avant de commencer.",
    ],
  },
  {
    title: "Étape 1 : la série coupure / remise sous tension (en moins de 3 minutes)",
    items: [
      "<b>a.</b> Coupe le disjoncteur <b>AC</b> de l'onduleur, mets l'interrupteur <b>DC</b> (sous l'onduleur) sur OFF et, s'il y a une batterie, coupe l'<b>interrupteur de la batterie</b>. Attends que <b>tous les voyants soient éteints</b>.",
      "<b>b.</b> Remets l'<b>AC</b> et le <b>DC</b> sur ON (la batterie reste coupée). Le voyant doit <b>clignoter en vert lentement</b>.",
      "<b>c.</b> Recoupe l'<b>AC</b> et le <b>DC</b>. Attends que tous les voyants soient éteints.",
      "<b>d.</b> Remets l'<b>AC</b> et le <b>DC</b> sur ON.",
      "Les étapes a à d doivent tenir en <b>3 minutes</b> : prépare-toi avant de commencer.",
    ],
  },
  {
    title: "Étape 2 : changer le mot de passe (dans les 10 minutes)",
    items: [
      "Attends que le voyant soit <b>vert fixe ou clignotant lent</b>.",
      "Connecte le téléphone au <b>WiFi de l'onduleur</b> avec le SSID et le mot de passe de l'étiquette.",
      "Ouvre l'app SUN2000, connexion locale : l'écran de connexion propose de <b>définir un nouveau mot de passe</b>. Choisis-le et <b>note-le en lieu sûr</b>.",
      "Si rien n'est fait dans les <b>10 minutes</b>, l'onduleur garde tout tel quel : il suffit de recommencer l'étape 1.",
    ],
  },
  {
    title: "Étape 3 : tout remettre en route",
    items: [
      "Rallume l'<b>interrupteur de la batterie</b>, puis vérifie dans l'app que la batterie, le compteur et les optimiseurs sont bien vus.",
      "Vérifie dans l'app que la connexion à ta box (WiFi ou dongle) et à FusionSolar est toujours en place.",
      "<b>Ferme l'app</b> à la fin : l'onduleur n'accepte qu'une seule connexion, celle de Home Assistant.",
    ],
  },
  {
    title: "Après : vérifier dans Home Assistant",
    items: [
      "Si Home Assistant se connecte à l'onduleur avec un mot de passe (accès installateur dans Huawei Solar), mets le nouveau dans Paramètres › Appareils et services › Huawei Solar › Reconfigurer, sinon l'écriture des réglages ne marchera plus.",
      "Onglet <b>Optimiseurs</b> : le nombre doit être le même qu'avant, avec le soleil.",
      "Onglet <b>Sauvegardes</b> : la colonne « Écarts » doit être à 0. Sinon, restaure la dernière sauvegarde (la console montre d'abord ce qui va changer).",
      "Onglet <b>Journal</b> : vérifie que rien n'a été changé sans toi.",
    ],
  },
  {
    title: "Si ça ne marche pas",
    items: [
      "Refais l'étape 1 calmement : le plus souvent, les 3 minutes ont été dépassées ou les voyants n'étaient pas tous éteints.",
      "Sinon, contacte le support Huawei FusionSolar avec le numéro de série de l'onduleur. Une remise en service complète (dissociation dans FusionSolar, réinitialisation du dongle, nouvelle centrale) existe, mais elle <b>fait perdre l'historique FusionSolar</b> : ne la fais que sur leur conseil.",
      "Ne jamais ouvrir l'onduleur : toute intervention interne est pour un électricien habilité.",
    ],
  },
];

const fmtRaw = (v) => (v === null || v === undefined ? t("illisible") : String(v));
const modeLabel = (v) => (MODE_LABELS[v] ? t(MODE_LABELS[v]) : v);

const esc = (v) =>
  String(v ?? "—").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class HuaweiSolarConsolePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "identity";
    this._info = null;
    this._error = null;
    this._busy = false;
    this._lastRender = 0;
    // Data read on demand through huawei_solar's connection (never on every refresh).
    this._extra = { battery: null, history: null, clock: null, errors: {} };
    // v0.4 reads (from Home Assistant's history, cheap): loaded when a tab opens.
    this._v4 = { setup: null, diagnosis: null, health: null, report: null, simulation: null, errors: {}, loading: {} };
    this._month = null;
  }

  set panel(panel) {
    this._panel = panel;
  }

  // Home Assistant tells the panel when the screen is narrow (phone): the
  // sidebar is then hidden and the menu button is the only way back to it.
  set narrow(narrow) {
    this._narrow = narrow;
    const button = this.shadowRoot.querySelector("ha-menu-button");
    if (button) button.narrow = narrow;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    setLanguage(hass);
    if (first) this._load();
    const now = Date.now();
    const editing = this.shadowRoot.activeElement && ["INPUT", "SELECT", "TEXTAREA"].includes(this.shadowRoot.activeElement.tagName);
    if (!editing && now - this._lastRender > 3000) this._render();
  }

  async _load() {
    try {
      const msg = { type: `${DOMAIN}/info` };
      const entryId = this._panel?.config?.entry_id;
      if (entryId) msg.entry_id = entryId;
      this._info = await this._hass.connection.sendMessagePromise(msg);
      this._error = null;
      // What the installation has (battery, optimizers…), for the tabs and the assistant.
      this._v4.setup = await this._hass.connection
        .sendMessagePromise({ type: `${DOMAIN}/setup_status`, entry_id: this._info.entry_id })
        .catch(() => this._v4.setup);
    } catch (err) {
      this._error = err.message || String(err);
    }
    this._render(true);
  }

  async _call(domain, service, data = {}, returnResponse = false) {
    const msg = { type: "call_service", domain, service, service_data: data };
    if (returnResponse) msg.return_response = true;
    const result = await this._hass.connection.sendMessagePromise(msg);
    return result?.response;
  }

  async _read(kind, type, extra = {}) {
    this._extra.errors[kind] = null;
    this._extra[kind] = "loading";
    this._render(true);
    try {
      const msg = { type: `${DOMAIN}/${type}`, entry_id: this._info.entry_id, ...extra };
      this._extra[kind] = await this._hass.connection.sendMessagePromise(msg);
    } catch (err) {
      this._extra[kind] = null;
      this._extra.errors[kind] = err.message || String(err);
    }
    this._render(true);
  }

  _extraStatus(kind, label) {
    if (this._extra[kind] === "loading") return `<p>${esc(t("Lecture de l'onduleur… (quelques secondes)"))}</p>`;
    if (this._extra.errors[kind]) return `<p class="warn">${esc(this._extra.errors[kind])}</p>`;
    if (!this._extra[kind]) return `<p class="muted">${esc(t(label))}</p>`;
    return "";
  }

  _state(entityId) {
    return entityId ? this._hass.states[entityId] : undefined;
  }

  _val(entityId, withUnit = true) {
    const s = this._state(entityId);
    if (!s) return "—";
    const unit = withUnit ? s.attributes.unit_of_measurement || "" : "";
    return `${MODE_LABELS[s.state] ? t(MODE_LABELS[s.state]) : s.state}${unit ? " " + unit : ""}`;
  }

  // Row label is translated here; values are shown as they are.
  _row(label, value) {
    return `<tr><th>${esc(t(label))}</th><td>${esc(value)}</td></tr>`;
  }

  _autoWarning() {
    const pause = this._info?.pause_entity;
    if (!pause || this._state(pause)?.state !== "on") return "";
    return `<p class="warn">⚠️ ${esc(t("La gestion automatique ({entity}) est active : elle peut réécrire le mode, la décharge max et la cible de charge réseau.", { entity: pause }))}</p>`;
  }

  // ------------------------------------------------------------------ tabs

  _identity() {
    const i = this._info;
    const d = i.display;
    const inv = i.inverter || {};
    const opt = i.optimizers[0];
    return `
      <div class="card"><h2>${esc(t("Onduleur"))}</h2><table>
        ${this._row("Modèle", inv.model)}
        ${this._row("N° de série", inv.serial)}
        ${this._row("Firmware onduleur", inv.firmware)}
        ${this._row("Firmware optimiseurs", opt?.firmware)}
        ${this._row("Batterie", (i.battery?.model || "—") + (d.storage_rated_capacity ? " · " + this._val(d.storage_rated_capacity) : ""))}
        ${this._row("État", this._val(d.state_1))}
        ${this._row("Réseau", this._val(d.device_status))}
        ${this._row("Verrouillage", this._val(d.state_2_0))}
        ${this._row("Démarrage", this._val(d.startup_time))}
      </table></div>
      <div class="card"><h2>${esc(t("En ce moment"))}</h2><table>
        ${this._row("Solaire (entrée DC)", this._val(d.input_power))}
        ${this._row("Sortie AC", this._val(d.active_power))}
        ${this._row("Production du jour", this._val(d.daily_yield_energy))}
        ${this._row("Batterie", this._val(d.storage_state_of_capacity))}
        ${this._row("Charge (+) / décharge (−)", this._val(d.storage_charge_discharge_power))}
        ${this._row("Charge forcée", this._val(d.forcible_charge_summary))}
        ${this._row("Alarmes", this._val(d.alarms))}
      </table></div>
      ${this._clockCard()}
      <p class="muted">Huawei Solar Console v${esc(i.version)} · ${esc(t("lecture et écriture via l'intégration Huawei Solar (une seule connexion Modbus)."))}</p>`;
  }

  _clockCard() {
    const c = this._extra.clock;
    let body = this._extraStatus("clock", "L'heure est lue à la demande.");
    if (c && c !== "loading") {
      const drift = c.drift_seconds === null ? "—" : `${Math.round(c.drift_seconds)} s`;
      const icon = { ok: "✅", warn: "⚠️", bad: "❌", unknown: "" }[c.status];
      body = `<table>
        ${this._row("Heure de l'onduleur", c.inverter_time ? fmtDate(c.inverter_time) : t("illisible"))}
        ${this._row("Écart avec Home Assistant", `${icon} ${drift}`)}
        ${this._row("Fuseau de l'onduleur", c.time_zone_minutes === undefined || c.time_zone_minutes === null ? t("illisible") : `UTC${c.time_zone_minutes >= 0 ? "+" : ""}${c.time_zone_minutes / 60} h`)}
        ${this._row("Fuseau de Home Assistant (hors heure d'été)", `UTC${c.ha_offset_minutes >= 0 ? "+" : ""}${c.ha_offset_minutes / 60} h`)}
      </table>
      ${c.time_zone_minutes !== c.ha_offset_minutes && c.time_zone_minutes !== null ? `<p><button id="tz-apply" data-min="${c.ha_offset_minutes}">${esc(t("Mettre le fuseau de l'onduleur à {tz}", { tz: `UTC${c.ha_offset_minutes >= 0 ? "+" : ""}${c.ha_offset_minutes / 60} h` }))}</button></p>` : ""}
      <p class="muted">${esc(t("L'heure elle-même est remise à l'heure par le dongle / FusionSolar ; la console ne règle que le fuseau. Le fuseau comparé est le décalage standard, hors heure d'été."))}</p>`;
    }
    return `<div class="card"><h2>${esc(t("Heure de l'onduleur"))}</h2>${body}<p><button id="clock-read">${esc(t("Lire l'heure"))}</button></p></div>`;
  }

  _label(setting) {
    return LANG === "fr" ? setting.label : setting.label_en || setting.label;
  }

  _control(setting) {
    const s = this._state(setting.entity_id);
    if (!s) return `<tr><th>${esc(this._label(setting))}</th><td>${esc(t("indisponible"))}</td></tr>`;
    const id = esc(setting.entity_id);
    const key = esc(setting.key);
    let input;
    if (setting.domain === "number") {
      const a = s.attributes;
      input = `<input type="number" data-key="${key}" data-domain="number" min="${a.min}" max="${a.max}" step="${a.step}" value="${esc(s.state)}"> ${esc(a.unit_of_measurement || "")}`;
    } else if (setting.domain === "select") {
      input = `<select data-key="${key}" data-domain="select">${(s.attributes.options || [])
        .map((o) => `<option value="${esc(o)}" ${o === s.state ? "selected" : ""}>${esc(MODE_LABELS[o] ? t(MODE_LABELS[o]) : o)}</option>`)
        .join("")}</select>`;
    } else {
      input = `<select data-key="${key}" data-domain="switch"><option value="on" ${s.state === "on" ? "selected" : ""}>${esc(t("Activé"))}</option><option value="off" ${s.state === "off" ? "selected" : ""}>${esc(t("Désactivé"))}</option></select>`;
    }
    return `<tr><th>${esc(this._label(setting))}</th><td>${input} <button class="apply" data-key="${key}" data-entity="${id}">${esc(t("Appliquer"))}</button></td></tr>`;
  }

  _battery() {
    const keys = ["charge_from_grid", "ess_low_power", "charging_cutoff_soc", "discharging_cutoff_soc", "grid_charge_cutoff_soc",
      "peak_shaving_soc", "max_charging_power", "grid_charging_power", "max_discharging_power", "active_power_derating"];
    const settings = this._info.settings.filter((s) => keys.includes(s.key));
    return `${this._autoWarning()}
      <div class="card"><h2>${esc(t("Réglages batterie et puissances"))}</h2><table>${settings.map((s) => this._control(s)).join("")}</table>
      <p class="muted">${esc(t("Chaque écriture demande une confirmation, est vérifiée par rapport aux limites de l'onduleur et notée dans le journal."))}</p></div>
      ${this._forceCard()}`;
  }

  _forceCard() {
    const d = this._info.display;
    return `<div class="card"><h2>${esc(t("Charge / décharge forcée"))}</h2>
      <table>
        ${this._row("En cours", this._val(d.forcible_charge_summary))}
        ${this._row("Batterie", this._val(d.storage_state_of_capacity))}
      </table>
      <p>
        <select id="force-action"><option value="charge">${esc(t("Charger"))}</option><option value="discharge">${esc(t("Décharger"))}</option></select>
        ${esc(t("à"))} <input type="number" id="force-power" min="100" step="100" value="3000"> W
        <select id="force-until"><option value="soc">${esc(t("jusqu'à un SOC de"))}</option><option value="duration">${esc(t("pendant (minutes)"))}</option></select>
        <input type="number" id="force-value" min="1" max="1440" value="95">
      </p>
      <p><button id="force-start">${esc(t("Lancer"))}</button> <button id="force-stop" class="danger">${esc(t("Arrêter"))}</button></p>
      <p class="muted">${esc(t("Garde-fous : la puissance ne peut pas dépasser la puissance max réglée ; une décharge ne peut pas viser un SOC sous le SOC de fin de décharge. La charge depuis le réseau reste plafonnée par l'onduleur (souvent 3 kW). Si une gestion automatique est active, elle peut arrêter la commande au prochain changement d'heures creuses / pleines."))}</p></div>`;
  }

  _packs() {
    const b = this._extra.battery;
    if (!b || b === "loading" || this._extra.errors.battery) {
      if (!b && !this._extra.errors.battery) setTimeout(() => this._read("battery", "battery"), 0);
      return `<div class="card"><h2>${esc(t("Modules batterie"))}</h2>${this._extraStatus("battery", "")}<p><button id="battery-read">${esc(t("Relire"))}</button></p></div>`;
    }
    const fmt = (v) => (v === null || v === undefined ? "—" : String(v).replace(/^HUAWEI_/, ""));
    const units = b.units
      .map((u) => `<div class="card"><h2>${esc(t("Batterie {n}", { n: u.unit }))} ${u.configured ? "· " + esc(fmt(u.product_model)) : "· " + esc(t("emplacement libre"))}</h2>
        ${u.configured ? `<table>
          ${this._row("N° de série", fmt(u.serial_number))}
          ${this._row("Logiciel / BMS", fmt(u.software_version) + " / " + fmt(u.bms_version))}
          ${this._row("Connexion", fmt(u.connect_status))}
          ${this._row("État", fmt(u.running_status))}
          ${this._row("Charge (SOC) / santé (SOH)", fmt(u.state_of_capacity) + " % / " + fmt(u.state_of_health) + " %")}
          ${this._row("Température", fmt(u.battery_temperature) + " °C")}
          ${this._row("Total chargé / déchargé", fmt(u.total_charge) + " / " + fmt(u.total_discharge) + " kWh")}
        </table>
        <table class="grid"><tr><th>${esc(t("Module"))}</th><th>${esc(t("N° de série"))}</th><th>Firmware</th><th>${esc(t("État"))}</th><th>SOC</th><th>${esc(t("Temp. max"))}</th></tr>
          ${u.packs.map((p) => `<tr class="${p.configured ? "" : "muted"}"><td>${p.pack}</td><td>${esc(p.configured ? fmt(p.serial_number) : t("libre"))}</td><td>${esc(fmt(p.firmware_version))}</td>
            <td>${esc(fmt(p.working_status))}</td><td>${esc(fmt(p.state_of_capacity))}</td><td>${esc(fmt(p.maximum_temperature))}</td></tr>`).join("")}
        </table>` : `<p class='muted'>${esc(t("Aucune batterie déclarée ici."))}</p>`}</div>`)
      .join("");
    return `<div class="card"><h2>${esc(t("Synthèse"))}</h2><ul>${b.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>
        <p class="muted">${esc(t("{n} module(s) déclaré(s).", { n: b.total_packs }))} ${b.unreadable ? esc(t("{n} valeur(s) non fournie(s) par l'onduleur (normal pour les emplacements vides).", { n: b.unreadable })) : ""}</p>
        <p><button id="battery-read">${esc(t("Relire"))}</button></p></div>
      ${units}
      ${this._wizard(b)}`;
  }

  _wizard(b) {
    const steps = `<ol>
      <li>${t("<b>Compatibilité</b> : même gamme LUNA2000 que la batterie en place (ne pas mélanger S0 et S1), 3 modules au plus par module de puissance. Une tour pleine demande une 2e batterie complète.")}</li>
      <li>${t("<b>Installation physique</b> par un électricien, onduleur et batterie <b>éteints</b> selon le guide Huawei (DC, AC et interrupteur de la batterie).")}</li>
      <li>${t("<b>Mise à jour</b> : le firmware des nouveaux modules doit être compatible (l'onduleur l'aligne souvent tout seul au démarrage, sinon via FusionSolar).")}</li>
      <li>${t("<b>Redémarrage</b>, puis bouton <b>Relire</b> ci-dessus : si l'onduleur a reconnu tout seul la batterie, il n'y a rien d'autre à faire.")}</li>
      <li>${t("Sinon, <b>déclaration</b> : de préférence avec l'app SUN2000 (Maintenance › Gestion des sous-appareils › Ajouter). Le mode expert ci-dessous le fait depuis Home Assistant.")}</li>
      <li>${t("<b>Après</b> : sauvegarde des réglages, vérifie la puissance de charge max, le SOC et la capacité dans l'onglet Batterie & puissances.")}</li>
    </ol>`;
    let expert;
    if (!b.expert_mode) {
      expert = `<p class="muted">${esc(t("Mode expert désactivé (réglage par défaut). Pour l'activer : Paramètres › Appareils et services › Huawei Solar Console › Configurer."))}</p>`;
    } else {
      const empty = Object.entries(b.expert_registers).filter(([k]) => {
        const v = b.raw[k];
        return v === 0 || v === null || v === undefined || String(v).toUpperCase().endsWith("NONE");
      });
      expert = `<p class="warn">⚠️ ${t("Mode expert actif. Expérimental : la console ne fait que <b>remplir des emplacements vides</b>, jamais modifier ou retirer une batterie en place. Les numéros attendus par l'onduleur ne sont pas publiés par Huawei : relève ceux de ta batterie 1 ci-dessous et suis les consignes de ton installateur ou du support. Chaque écriture fait une sauvegarde, est relue après 5 s, et annulée automatiquement si la relecture ne correspond pas.")}</p>
        <table class="grid"><tr><th>${esc(t("Registre"))}</th><th>${esc(t("Adresse"))}</th><th>${esc(t("Valeur actuelle"))}</th></tr>
          ${Object.entries(b.expert_registers).map(([k, r]) => `<tr><td>${esc(r.label)}</td><td>${r.address}</td><td>${esc(fmtRaw(b.raw[k]))}</td></tr>`).join("")}</table>
        ${empty.length ? `<p><select id="expert-reg">${empty.map(([k, r]) => `<option value="${k}">${esc(r.label)}</option>`).join("")}</select>
          <input type="number" id="expert-value" min="1" max="65534" placeholder="${esc(t("valeur"))}">
          <button id="expert-write" class="danger">${esc(t("Écrire"))}</button></p>` : `<p>${esc(t("Aucun emplacement vide."))}</p>`}`;
    }
    return `<div class="card"><h2>${esc(t("Ajouter une batterie (assistant)"))}</h2>${steps}${expert}</div>`;
  }

  _modes() {
    const keys = ["working_mode", "excess_pv_tou", "capacity_control_mode"];
    const settings = this._info.settings.filter((s) => keys.includes(s.key));
    const tou = this._state(this._info.tou_entity_id);
    const periods = tou
      ? Object.entries(tou.attributes).filter(([k]) => /^Period \d+$/.test(k)).map(([, v]) => v)
      : [];
    const ro = this._info.read_only_controls;
    return `${this._autoWarning()}
      <div class="card"><h2>${esc(t("Modes"))}</h2><table>${settings.map((s) => this._control(s)).join("")}
        ${ro.active_power_limitation_mode ? this._row("Limitation d'injection (lecture seule)", this._val(ro.active_power_limitation_mode)) : ""}
      </table></div>
      <div class="card"><h2>${esc(t("Périodes TOU (heures creuses)"))}</h2>
        <p class="muted">${esc(t("Utilisées seulement en mode « Heures creuses (TOU) ». Format : HH:MM-HH:MM/jours/+ (charge) ou - (décharge), 1 = lundi."))}</p>
        <textarea id="tou" rows="6">${esc(periods.join("\n"))}</textarea>
        <p><button id="tou-apply">${esc(t("Vérifier, sauvegarder et appliquer"))}</button></p></div>
      ${this._feedInCard()}`;
  }

  _feedInCard() {
    const ro = this._info.read_only_controls;
    const current = ro.active_power_control_mode
      ? this._row("Réglage actuel", this._val(ro.active_power_control_mode))
      : `<tr><td colspan="2" class="muted">${esc(t("Pour voir le réglage actuel, active l'entité « Active power control » (catégorie diagnostic) de l'onduleur dans Huawei Solar."))}</td></tr>`;
    return `<div class="card"><h2>${esc(t("Limitation d'injection au réseau"))}</h2>
      <table>${current}${ro.rated_power ? this._row("Puissance nominale", this._val(ro.rated_power)) : ""}</table>
      <p><select id="feed-mode">${Object.entries(FEED_IN_LABELS).map(([k, l]) => `<option value="${k}">${esc(t(l))}</option>`).join("")}</select>
        <input type="number" id="feed-value" min="0" step="100" placeholder="${esc(t("valeur"))}"></p>
      <p><button id="feed-apply">${esc(t("Appliquer"))}</button></p>
      <p class="warn">⚠️ ${esc(t("Réglage lié à ton contrat de raccordement (gestionnaire de réseau / fournisseur). Ne le change que si tu sais ce que ton contrat impose. Une sauvegarde est faite avant, et il faut taper {word} pour confirmer.", { word: t("OUI") }))}</p></div>`;
  }

  _optimizers() {
    const opts = this._info.optimizers;
    const d = this._info.display;
    const rows = opts
      .map((o) => {
        const e = o.entities;
        const alarm = this._val(e.alarm, false);
        const bad = alarm !== "None" && alarm !== "—";
        return `<tr class="${bad ? "bad" : ""}"><td>${esc(o.serial)}</td><td>${esc(this._val(e.output_power))}</td><td>${esc(this._val(e.input_voltage))}</td>
          <td>${esc(this._val(e.temperature))}</td><td>${esc(this._val(e.running_status, false))}</td><td>${esc(bad ? alarm : "OK")}</td></tr>`;
      })
      .join("");
    return `${this._diagnosisCard()}<div class="card"><h2>${esc(t("Chaînes PV"))}</h2><table>
        ${this._row("PV1", this._val(d.pv_01_voltage) + " · " + this._val(d.pv_01_current))}
        ${this._row("PV2", this._val(d.pv_02_voltage) + " · " + this._val(d.pv_02_current))}
        ${this._row("Optimiseurs en ligne", this._val(d.nb_online_optimizers) + " / " + opts.length)}
      </table></div>
      <div class="card"><h2>${esc(t("Optimiseurs ({n})", { n: opts.length }))}</h2><table class="grid">
        <tr><th>${esc(t("N° de série"))}</th><th>${esc(t("Puissance"))}</th><th>${esc(t("Tension entrée"))}</th><th>${esc(t("Temp."))}</th><th>${esc(t("État"))}</th><th>${esc(t("Alarme"))}</th></tr>${rows}</table>
        <p><button disabled>${esc(t("Rechercher de nouveaux optimiseurs (bientôt)"))}</button></p>
        <p class="muted">${esc(t("La recherche d'un nouvel optimiseur n'est pas documentée par Huawei : elle arrivera dans une prochaine version."))}</p></div>`;
  }

  _alarms() {
    const sensor = this._state(this._info.alarms_entity_id);
    const list = sensor?.attributes.alarms || [];
    return `<div class="card"><h2>${esc(t("Alarmes actives ({n})", { n: list.length }))}</h2>
      ${list.length ? `<table>${list.map((a) => `<tr><th>${esc(a.name)}</th><td>${esc(a.alarm)}</td></tr>`).join("")}</table>` : `<p>✅ ${esc(t("Aucune alarme sur l'onduleur ni sur les optimiseurs."))}</p>`}
      <p class="muted">${esc(t("Chaque nouvelle alarme déclenche aussi l'événement huawei_solar_console_alarm, utilisable dans tes automatisations."))}</p></div>
      ${this._historyCard()}
      <div class="card"><h2>${esc(t("Notifications"))}</h2>
        <table>
          ${this._row("Envoyées vers", this._info.notify_targets.length ? this._info.notify_targets.join(", ") : t("aucun service choisi"))}
          ${this._row("Changement de réglage hors Home Assistant", this._info.notify_external ? t("prévenu") : t("non"))}
        </table>
        <p class="muted">${esc(t("Prêtes à l'emploi : nouvelle alarme (onduleur ou optimiseur), optimiseurs hors ligne plus de 30 min en plein jour, et en option un réglage changé depuis FusionSolar ou l'app SUN2000. Choix des téléphones : Paramètres › Appareils et services › Huawei Solar Console › Configurer."))}</p>
        <p><button id="notify-test" ${this._info.notify_targets.length ? "" : "disabled"}>${esc(t("Envoyer une notification de test"))}</button></p></div>`;
  }

  _historyCard() {
    const h = this._extra.history;
    let body = this._extraStatus("history", "L'historique est lu dans l'onduleur à la demande.");
    if (h && h !== "loading") {
      body = h.alarms.length
        ? `<table class="grid"><tr><th>${esc(t("Début"))}</th><th>${esc(t("Fin"))}</th><th>${esc(t("Alarme"))}</th><th>${esc(t("Niveau"))}</th></tr>
          ${h.alarms.map((a) => `<tr><td>${esc(a.occurred ? fmtDate(a.occurred) : "—")}</td><td>${esc(a.recovered ? fmtDate(a.recovered) : t("en cours"))}</td>
            <td>${esc(a.name)} (${a.alarm_id})</td><td>${esc(a.level || "—")}</td></tr>`).join("")}</table>`
        : `<p>✅ ${esc(t("Aucune alarme enregistrée sur {n} jours.", { n: h.days }))}</p>`;
    }
    return `<div class="card"><h2>${esc(t("Historique des alarmes de l'onduleur"))}</h2>${body}
      <p><button class="history" data-days="30">${esc(t("30 jours"))}</button> <button class="history" data-days="365">${esc(t("1 an"))}</button></p></div>`;
  }

  _backups() {
    const list = this._info.backups;
    const rows = list
      .map((b) => `<tr><td>${esc(fmtDate(b.created))}</td><td>${esc(b.label)}</td><td>${b.differences}</td>
        <td><button class="restore" data-id="${esc(b.id)}">${esc(t("Restaurer"))}</button> <button class="danger delete-backup" data-id="${esc(b.id)}">${esc(t("Supprimer"))}</button></td></tr>`)
      .join("");
    return `<div class="card"><h2>${esc(t("Sauvegardes des réglages"))}</h2>
      <p><button id="backup">${esc(t("Sauvegarder maintenant"))}</button> <button id="export">${esc(t("Exporter (fichier)"))}</button>
        <label class="file">${esc(t("Importer un fichier"))} <input type="file" id="import" accept=".json,application/json"></label></p>
      ${list.length ? `<table class="grid"><tr><th>${esc(t("Date"))}</th><th>${esc(t("Nom"))}</th><th>${esc(t("Écarts"))}</th><th></th></tr>${rows}</table>` : `<p>${esc(t("Aucune sauvegarde pour l'instant."))}</p>`}
      <p class="muted">${esc(t("La restauration montre d'abord ce qui va changer, fait une sauvegarde automatique, met en pause la gestion automatique si elle est configurée, puis relit l'onduleur. L'export crée un fichier à garder hors de Home Assistant (avant une réinstallation, une réinitialisation…). L'import ajoute les sauvegardes sans rien écrire dans l'onduleur."))}</p></div>`;
  }

  _journal() {
    const list = this._info.journal;
    const rows = list
      .map((j) => `<tr class="${j.source === "external" ? "warnrow" : ""}"><td>${esc(fmtDate(j.time))}</td><td>${esc(j.label)}</td>
        <td>${j.from === null ? "" : esc(modeLabel(j.from)) + " → " + esc(modeLabel(j.to))}</td><td>${esc(j.who)}</td></tr>`)
      .join("");
    return `<div class="card"><h2>${esc(t("Journal des changements"))}</h2>
      ${list.length ? `<table class="grid"><tr><th>${esc(t("Date"))}</th><th>${esc(t("Quoi"))}</th><th>${esc(t("Avant → après"))}</th><th>${esc(t("Par"))}</th></tr>${rows}</table>` : `<p>${esc(t("Aucun changement noté pour l'instant."))}</p>`}
      <p class="muted">${esc(t("Chaque réglage modifié est noté, avec son origine : la console, une personne dans Home Assistant, une automatisation, ou « hors Home Assistant » (FusionSolar, app SUN2000, onduleur). Les 300 derniers changements sont gardés."))}</p></div>`;
  }

  _reset() {
    const steps = LANG === "fr" ? RESET_STEPS : RESET_STEPS_EN;
    const done = JSON.parse(localStorage.getItem("hsc-reset-steps") || "{}");
    return `<div class="card"><h2>${esc(t("Réinitialiser le mot de passe de l'onduleur"))}</h2>
      <p>${esc(t("Pour qui ? Personne ne connaît plus le mot de passe de connexion à l'onduleur (installateur disparu, mot de passe perdu). Procédure officielle Huawei (manuel de l'onduleur, chapitre « Resetting the Password ») : elle garde la centrale FusionSolar et tout son historique."))}</p>
      <p class="warn">⚠️ ${esc(t("Lis tout avant de commencer : l'étape 1 doit tenir en 3 minutes, puis tu as 10 minutes pour changer le mot de passe. Les manipulations électriques (AC, DC, batterie) se font sur les interrupteurs prévus, jamais en ouvrant un appareil. Rien dans cet onglet n'écrit dans l'onduleur."))}</p></div>
      ${steps.map((st, i) => `<div class="card step"><h2><label><input type="checkbox" class="reset-step" data-i="${i}" ${done[i] ? "checked" : ""}> ${i + 1}. ${esc(st.title)}</label></h2>
        <ul>${st.items.map((it) => `<li>${it}</li>`).join("")}</ul></div>`).join("")}
      <p class="muted">${esc(t("Les cases cochées sont gardées dans ce navigateur, pour reprendre plus tard."))} <button id="reset-clear" class="danger">${esc(t("Tout décocher"))}</button></p>`;
  }

  // ------------------------------------------------------------------ actions

  async _guard(fn) {
    if (this._busy) return;
    this._busy = true;
    this._render(true);
    try {
      await fn();
    } catch (err) {
      alert(t("Erreur : {msg}", { msg: err.message || err }));
    } finally {
      this._busy = false;
      await this._load();
    }
  }

  // ------------------------------------------------------------------ v0.4

  // Reads a v0.4 command once per tab visit (they read HA's own history, not the inverter).
  async _fetch(kind, type, extra = {}) {
    this._v4.loading[kind] = true;
    this._v4.errors[kind] = null;
    this._render(true);
    try {
      this._v4[kind] = await this._hass.connection.sendMessagePromise({ type: `${DOMAIN}/${type}`, entry_id: this._info.entry_id, ...extra });
    } catch (err) {
      this._v4.errors[kind] = err.message || String(err);
    }
    this._v4.loading[kind] = false;
    this._render(true);
  }

  _v4Status(kind) {
    if (this._v4.loading[kind]) return `<p>${esc(t("Calcul en cours…"))}</p>`;
    if (this._v4.errors[kind]) return `<p class="warn">${esc(this._v4.errors[kind])}</p>`;
    return "";
  }

  _tabAllowed(need) {
    const caps = this._v4.setup?.capabilities;
    if (!need || !caps) return true;
    if (need === "battery") return caps.battery;
    if (need === "optimizers") return caps.optimizers > 0;
    return true;
  }

  _pct(v, digits = 0) {
    return v === null || v === undefined ? "—" : `${(100 * v).toFixed(digits)} %`;
  }

  _kwh(v) {
    return v === null || v === undefined ? "—" : `${Number(v).toFixed(1)} kWh`;
  }

  _money(v) {
    if (v === null || v === undefined) return "—";
    const currency = this._v4.report?.currency || this._v4.simulation?.currency || "EUR";
    try {
      return new Intl.NumberFormat(dateLocale(), { style: "currency", currency }).format(v);
    } catch (e) {
      return `${v.toFixed(2)} ${currency}`;
    }
  }

  // 1. Panels: compare each optimizer with the others and with its usual place.
  _diagnosisCard() {
    const d = this._v4.diagnosis;
    let body = this._v4Status("diagnosis");
    if (d) {
      const icon = { ok: "✅", warn: "⚠️", bad: "❌", unknown: "…" };
      const rows = d.optimizers
        .slice()
        .sort((a, b) => (a.ratio ?? 9) - (b.ratio ?? 9))
        .map((r) => `<tr class="${r.status === "bad" ? "bad" : r.status === "warn" ? "warnrow" : ""}">
          <td>${icon[r.status]} ${esc(r.serial)}</td><td>${esc(this._kwh(r.recent_kwh))}</td>
          <td>${esc(this._pct(r.ratio))}</td><td>${esc(this._pct(r.ratio_reference))}</td><td>${esc(r.hint || "")}</td></tr>`)
        .join("");
      body = `${d.note ? `<p class="muted">${esc(d.note)}</p>` : ""}
        <p>${esc(t("{ok} normal(aux), {warn} à surveiller, {bad} à vérifier.", d.counts))}</p>
        <table class="grid"><tr><th>${esc(t("Optimiseur"))}</th><th>${esc(t("{n} derniers jours", { n: d.recent_days }))}</th>
          <th>${esc(t("Par rapport à la médiane"))}</th><th>${esc(t("D'habitude"))}</th><th></th></tr>${rows}</table>`;
    }
    return `<div class="card"><h2>${esc(t("Diagnostic des panneaux"))}</h2>${body}
      <p class="muted">${esc(t("Chaque panneau est comparé aux autres, puis à sa place habituelle (4 semaines avant) : un panneau toujours à l'ombre reste normal, un panneau qui baisse est signalé. Vérification chaque soir à 20 h 30, avec une notification au plus une fois par semaine et par panneau."))}</p>
      <p><button id="diag-run">${esc(t("Recalculer"))}</button></p></div>`;
  }

  // 2. Battery health over time.
  _sparkline(points, key) {
    const values = points.map((p) => p[key]).filter((v) => v !== null && v !== undefined);
    if (values.length < 2) return "";
    const min = Math.min(...values), max = Math.max(...values);
    const span = max - min || 1;
    const coords = values.map((v, i) => `${(i / (values.length - 1)) * 300},${40 - ((v - min) / span) * 36 - 2}`).join(" ");
    return `<svg viewBox="0 0 300 40" width="300" height="40" role="img" aria-label="${esc(key)}"><polyline fill="none" stroke="var(--primary-color)" stroke-width="2" points="${coords}"/></svg>
      <span class="muted">${esc(min)} → ${esc(max)}</span>`;
  }

  _health() {
    const h = this._v4.health;
    let body = this._v4Status("health");
    if (h && !h.units.length) body += `<p class="muted">${esc(t("Pas encore de relevé : le premier est fait chaque jour à 12 h 30, ou maintenant avec le bouton."))}</p>`;
    const units = (h?.units || []).map((u) => {
      const latest = (h.latest?.units || []).find((x) => x.unit === u.unit) || {};
      const packs = (latest.packs || []).map((p) => `<tr><td>${esc(p.pack)}</td><td>${esc(p.serial)}</td><td>${esc(p.soc)} %</td><td>${esc(p.temperature)} °C</td><td>${esc(this._kwh(p.total_discharge))}</td></tr>`).join("");
      return `<div class="card"><h2>${esc(t("Batterie {n}", { n: u.unit }))}</h2>
        ${u.warnings.map((w) => `<p class="warn">⚠️ ${esc(w)}</p>`).join("")}
        <table>
          ${this._row("Santé (SOH)", u.soh === null ? "—" : `${u.soh} %` + (u.soh_change ? ` (${u.soh_change > 0 ? "+" : ""}${u.soh_change} ${t("depuis le {d}", { d: u.since })})` : ""))}
          ${this._row("Cycles complets équivalents", u.cycles ?? "—")}
          ${this._row("Cycles par mois", u.cycles_per_month ?? t("après 7 jours de relevés"))}
          ${this._row("Écart de charge entre modules", latest.soc_spread === null || latest.soc_spread === undefined ? "—" : `${latest.soc_spread} pts`)}
          ${this._row("Écart de température entre modules", latest.temperature_spread === null || latest.temperature_spread === undefined ? "—" : `${latest.temperature_spread.toFixed(1)} °C`)}
          ${this._row("Écart d'usure (énergie déchargée)", latest.discharge_spread_pct === null || latest.discharge_spread_pct === undefined ? "—" : `${latest.discharge_spread_pct} %`)}
          ${this._row("Relevés depuis", `${u.since} (${u.history.length})`)}
        </table>
        <p>${esc(t("Santé"))} : ${this._sparkline(u.history, "soh")}</p>
        <p>${esc(t("Cycles"))} : ${this._sparkline(u.history, "cycles")}</p>
        ${packs ? `<table class="grid"><tr><th>${esc(t("Module"))}</th><th>${esc(t("N° de série"))}</th><th>SOC</th><th>${esc(t("Temp. max"))}</th><th>${esc(t("Total déchargé"))}</th></tr>${packs}</table>` : ""}
      </div>`;
    }).join("");
    return `${body}${units}<div class="card"><p class="muted">${esc(t("Un relevé par jour à 12 h 30 (lecture directe de la batterie), gardé deux ans. Les cycles sont estimés : énergie déchargée ÷ capacité. Un module qui chauffe plus, se charge moins ou travaille moins que les autres est signalé."))}</p>
      <p><button id="health-snapshot">${esc(t("Relever maintenant"))}</button></p></div>`;
  }

  // 3. Monthly report, from the Energy dashboard meters.
  _report() {
    const r = this._v4.report;
    const month = this._month || new Date().toISOString().slice(0, 7);
    let body = this._v4Status("report");
    if (r) {
      const b = r.balance, m = r.money;
      body += `<table>
        ${this._row("Production solaire", this._kwh(b.pv))}
        ${this._row("Consommation de la maison", this._kwh(b.consumption))}
        ${this._row("Achetée au réseau", this._kwh(b.grid_import) + (m.hc_import !== null ? ` (${t("dont {p} en heures creuses", { p: this._pct(m.hc_share) })})` : ""))}
        ${this._row("Injectée au réseau", this._kwh(b.grid_export))}
        ${this._row("Batterie : chargée / déchargée", `${this._kwh(b.battery_in)} / ${this._kwh(b.battery_out)}`)}
        ${this._row("Autoconsommation (solaire utilisé sur place)", this._pct(b.self_consumption_rate))}
        ${this._row("Autonomie (part non achetée)", this._pct(b.autonomy))}
        ${this._row("Coût des achats", this._money(m.import_cost))}
        ${this._row("Prix moyen payé", m.average_price === null ? "—" : `${m.average_price.toFixed(4)} /kWh`)}
        ${this._row("Économies grâce au solaire", this._money(m.solar_savings))}
        ${this._row("Revente", this._money(m.export_income))}
      </table>
      ${r.partial ? `<p class="muted">${esc(t("Mois en cours : chiffres jusqu'à maintenant."))}</p>` : ""}
      <p class="muted">${esc(t("Compteurs du tableau Énergie de Home Assistant. Économies = énergie solaire utilisée sur place × prix moyen payé. Heures creuses : réglées dans les options de la console."))}</p>
      <p><button id="report-copy">${esc(t("Copier le bilan (texte à partager)"))}</button></p>`;
    }
    return `<div class="card"><h2>${esc(t("Bilan du mois"))}</h2>
      <p><input type="month" id="report-month" value="${esc(month)}"> <button id="report-run">${esc(t("Afficher"))}</button></p>${body}</div>`;
  }

  _reportText() {
    const r = this._v4.report;
    const b = r.balance, m = r.money;
    return [
      `☀️ ${t("Bilan solaire")} ${r.month}${r.partial ? " (" + t("en cours") + ")" : ""}`,
      `${t("Production solaire")} : ${this._kwh(b.pv)}`,
      `${t("Consommation de la maison")} : ${this._kwh(b.consumption)}`,
      `${t("Autoconsommation (solaire utilisé sur place)")} : ${this._pct(b.self_consumption_rate)}`,
      `${t("Autonomie (part non achetée)")} : ${this._pct(b.autonomy)}`,
      `${t("Achetée au réseau")} : ${this._kwh(b.grid_import)}`,
      `${t("Injectée au réseau")} : ${this._kwh(b.grid_export)}`,
      `${t("Économies grâce au solaire")} : ${this._money(m.solar_savings)}`,
    ].join("\n");
  }

  // 5. Simulator: current settings vs a proposal, on a typical recent day.
  _simulator() {
    const settings = this._info.settings;
    const current = Object.fromEntries(settings.map((s) => [s.key, this._state(s.entity_id)?.state]));
    const fields = SIM_FIELDS.filter(([key]) => settings.some((s) => s.key === key)).map(([key, kind]) => {
      const setting = settings.find((s) => s.key === key);
      const state = this._state(setting.entity_id);
      const value = this._simDraft?.[key] ?? current[key];
      let input;
      if (kind === "select") {
        input = `<select class="sim" data-key="${key}">${(state?.attributes.options || []).map((o) => `<option value="${esc(o)}" ${o === value ? "selected" : ""}>${esc(modeLabel(o))}</option>`).join("")}</select>`;
      } else if (kind === "switch") {
        input = `<select class="sim" data-key="${key}"><option value="on" ${value === "on" ? "selected" : ""}>${esc(t("oui"))}</option><option value="off" ${value === "off" ? "selected" : ""}>${esc(t("non"))}</option></select>`;
      } else {
        input = `<input class="sim" type="number" data-key="${key}" value="${esc(Number(value))}" min="${esc(state?.attributes.min ?? 0)}" max="${esc(state?.attributes.max ?? 100000)}" step="${esc(state?.attributes.step ?? 1)}">`;
      }
      return `<tr><th>${esc(this._label(setting))}</th><td>${esc(modeLabel(current[key]))}</td><td>${input}</td></tr>`;
    }).join("");
    const sim = this._v4.simulation;
    let result = this._v4Status("simulation");
    if (sim) {
      const c = sim.current, p = sim.proposal;
      const diff = (a, b) => (b - a >= 0 ? "+" : "") + (b - a).toFixed(2);
      // Cost with the price of each hour when known (off-peak / peak), else the average price.
      const cost = (x) => (x.cost !== null && x.cost !== undefined ? this._money(x.cost) : sim.price ? this._money(x.import * sim.price) : "—");
      result += `<p class="muted">${esc(t("Journée type des {n} derniers jours : consommation {load}, production {pv}, batterie {cap}.", { n: sim.days, load: this._kwh(sim.load_kwh), pv: this._kwh(sim.pv_kwh), cap: this._kwh(sim.capacity_kwh) }))}</p>
        ${sim.note ? `<p class="warn">${esc(sim.note)}</p>` : ""}
        <table class="grid"><tr><th></th><th>${esc(t("Actuel"))}</th><th>${esc(t("Proposé"))}</th><th>${esc(t("Écart"))}</th></tr>
          <tr><td>${esc(t("Achat réseau / jour"))}</td><td>${this._kwh(c.import)}</td><td>${this._kwh(p.import)}</td><td>${diff(c.import, p.import)}</td></tr>
          ${c.import_hc !== null ? `<tr><td>${esc(t("dont heures creuses"))}</td><td>${this._kwh(c.import_hc)}</td><td>${this._kwh(p.import_hc)}</td><td>${diff(c.import_hc, p.import_hc)}</td></tr>
          <tr><td>${esc(t("dont heures pleines"))}</td><td>${this._kwh(c.import_hp)}</td><td>${this._kwh(p.import_hp)}</td><td>${diff(c.import_hp, p.import_hp)}</td></tr>` : ""}
          <tr><td>${esc(t("Injection / jour"))}</td><td>${this._kwh(c.export)}</td><td>${this._kwh(p.export)}</td><td>${diff(c.export, p.export)}</td></tr>
          <tr><td>${esc(t("Énergie fournie par la batterie"))}</td><td>${this._kwh(c.battery_throughput)}</td><td>${this._kwh(p.battery_throughput)}</td><td>${diff(c.battery_throughput, p.battery_throughput)}</td></tr>
          <tr><td>${esc(t("SOC mini / maxi"))}</td><td>${c.soc_min.toFixed(0)} / ${c.soc_max.toFixed(0)} %</td><td>${p.soc_min.toFixed(0)} / ${p.soc_max.toFixed(0)} %</td><td></td></tr>
          <tr><td>${esc(t("Coût approximatif / jour"))}</td><td>${cost(c)}</td><td>${cost(p)}</td><td></td></tr>
        </table>
        <p class="muted">${esc(t("Estimation simple, heure par heure, avec 90 % de rendement aller-retour : elle sert à comparer deux réglages, pas à prévoir la facture."))}</p>
        <p><button id="sim-apply" ${Object.keys(sim.proposal_values).length ? "" : "disabled"}>${esc(t("Appliquer ces réglages"))}</button></p>`;
    }
    return `${this._autoWarning()}<div class="card"><h2>${esc(t("Simulateur"))}</h2>
      <p class="muted">${esc(t("Change les valeurs de la colonne « Proposé », puis simule : rien n'est écrit dans l'onduleur avant le bouton « Appliquer »."))}</p>
      <table class="grid"><tr><th>${esc(t("Réglage"))}</th><th>${esc(t("Actuel"))}</th><th>${esc(t("Proposé"))}</th></tr>${fields}</table>
      <p><button id="sim-run">${esc(t("Simuler"))}</button> <button id="sim-reset">${esc(t("Revenir aux valeurs actuelles"))}</button></p>${result}</div>`;
  }

  _simProposal() {
    const root = this.shadowRoot;
    const proposal = {};
    root.querySelectorAll(".sim").forEach((f) => {
      const setting = this._info.settings.find((s) => s.key === f.dataset.key);
      const current = this._state(setting.entity_id)?.state;
      const value = f.value;
      const same = f.type === "number" ? Number(value) === Number(current) : value === current;
      if (!same) proposal[f.dataset.key] = f.type === "number" ? Number(value) : value;
    });
    return proposal;
  }

  // 4. Holiday mode.
  _holiday() {
    const h = this._info.holiday;
    if (h) {
      return `<div class="card"><h2>🏖️ ${esc(t("Mode absence actif"))}</h2><table>
        ${this._row("Depuis", fmtDate(h.since))}
        ${this._row("Retour prévu", h.until ? t("le {d} à 6 h (réglages remis automatiquement)", { d: h.until }) : t("pas de date : à arrêter à la main"))}
        ${this._row("Réserve de la batterie", h.reserve_soc === null || h.reserve_soc === undefined ? t("inchangée") : `${h.reserve_soc} %`)}
        ${this._row("Gestion automatique", h.paused ? t("en pause, relancée au retour") : t("non concernée"))}
        ${this._row("Sauvegarde d'avant le départ", h.backup_id)}
        </table><p><button id="holiday-stop">${esc(t("Je suis rentré : tout remettre comme avant"))}</button></p></div>`;
    }
    const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
    return `<div class="card"><h2>${esc(t("Mode absence / vacances"))}</h2>
      <p>${esc(t("En un clic avant de partir :"))}</p>
      <ul>
        <li>${esc(t("sauvegarde de tous les réglages ;"))}</li>
        <li>${esc(t("pause de la gestion automatique (si tu en as une) ;"))}</li>
        <li>${esc(t("arrêt de la charge forcée et de la charge depuis le réseau : la maison consomme peu, le soleil suffit ;"))}</li>
        <li>${esc(t("en option, une réserve plus haute dans la batterie (coupure de courant) ;"))}</li>
        <li>${esc(t("au retour (à 6 h le jour choisi, ou avec le bouton) : tout est remis comme avant et vérifié."))}</li>
      </ul>
      <table>
        <tr><th>${esc(t("Date de retour"))}</th><td><input type="date" id="holiday-until" min="${tomorrow}"></td></tr>
        <tr><th>${esc(t("Réserve de la batterie pendant l'absence (facultatif)"))}</th><td><input type="number" id="holiday-reserve" min="0" max="100" placeholder="%"></td></tr>
      </table>
      <p><button id="holiday-start">${esc(t("Activer le mode absence"))}</button></p></div>`;
  }

  // 6. First-setup assistant and what the console detected.
  _setup() {
    const s = this._v4.setup;
    if (!s) return `<div class="card">${this._v4Status("setup") || `<p>${esc(t("Chargement…"))}</p>`}</div>`;
    const c = s.capabilities;
    const done = s.steps.filter((x) => x.done).length;
    return `<div class="card"><h2>${esc(t("Démarrage : {done} / {total} étapes", { done, total: s.steps.length }))}</h2>
      <table>${s.steps.map((x) => `<tr><td>${x.done ? "✅" : "○"}</td><td>${esc(x.label)}</td></tr>`).join("")}</table>
      ${s.hc_error ? `<p class="warn">${esc(s.hc_error)}</p>` : ""}
      <p class="muted">${esc(t("Options de la console (téléphones, interrupteur de pause, heures creuses) : Paramètres › Appareils et services › Huawei Solar Console › Configurer. Tableau Énergie : Paramètres › Tableaux de bord › Énergie."))}</p></div>
      <div class="card"><h2>${esc(t("Installation détectée"))}</h2><table>
        ${this._row("Onduleur", c.model || "—")}
        ${this._row("Raccordement", c.phases ? t("{n} phase(s)", { n: c.phases }) : "—")}
        ${this._row("Batterie", c.battery ? t("oui") : t("non"))}
        ${this._row("Optimiseurs", String(c.optimizers))}
        ${this._row("Compteur Huawei (DTSU)", c.power_meter ? t("oui") : t("non"))}
        ${this._row("Écriture des réglages", c.write_access ? t("oui") : t("non"))}
      </table><p class="muted">${esc(t("Les onglets qui ne s'appliquent pas à ton installation sont masqués."))}</p></div>`;
  }

  _bindV4(root) {
    // Load what the tab needs the first time it is shown.
    const auto = { optimizers: ["diagnosis", "diagnosis"], health: ["health", "battery_health"], report: ["report", "report"] };
    const need = auto[this._tab];
    if (need && !this._v4[need[0]] && !this._v4.loading[need[0]] && !this._v4.errors[need[0]]) {
      setTimeout(() => this._fetch(need[0], need[1], need[0] === "report" && this._month ? { month: this._month } : {}), 0);
    }
    root.getElementById("diag-run")?.addEventListener("click", () => this._fetch("diagnosis", "diagnosis"));
    root.getElementById("health-snapshot")?.addEventListener("click", () =>
      this._guard(async () => {
        await this._hass.connection.sendMessagePromise({ type: `${DOMAIN}/battery_snapshot`, entry_id: this._info.entry_id });
        this._v4.health = null;
      })
    );
    root.getElementById("report-run")?.addEventListener("click", () => {
      this._month = root.getElementById("report-month").value;
      this._fetch("report", "report", this._month ? { month: this._month } : {});
    });
    root.getElementById("report-copy")?.addEventListener("click", async () => {
      const text = this._reportText();
      try {
        await navigator.clipboard.writeText(text);
        alert(t("Bilan copié."));
      } catch (e) {
        prompt(t("Copie ce texte :"), text);
      }
    });
    root.querySelectorAll(".sim").forEach((f) =>
      f.addEventListener("change", () => {
        this._simDraft = { ...(this._simDraft || {}), [f.dataset.key]: f.value };
      })
    );
    root.getElementById("sim-reset")?.addEventListener("click", () => {
      this._simDraft = null;
      this._v4.simulation = null;
      this._render(true);
    });
    root.getElementById("sim-run")?.addEventListener("click", () => this._fetch("simulation", "simulate", { proposal: this._simProposal() }));
    root.getElementById("sim-apply")?.addEventListener("click", () => {
      const proposal = this._v4.simulation.proposal_values;
      const lines = Object.entries(proposal).map(([k, v]) => {
        const setting = this._info.settings.find((s) => s.key === k);
        return `• ${this._label(setting)} : ${modeLabel(this._state(setting.entity_id)?.state)} → ${modeLabel(String(v))}`;
      });
      if (!confirm(`${t("Écrire dans l'onduleur ?")}\n\n${lines.join("\n")}\n\n${t("(une sauvegarde est faite avant)")}`)) return;
      this._guard(async () => {
        await this._hass.connection.sendMessagePromise({ type: `${DOMAIN}/apply_proposal`, entry_id: this._info.entry_id, proposal });
        this._simDraft = null;
        this._v4.simulation = null;
      });
    });
    root.getElementById("holiday-start")?.addEventListener("click", () => {
      const until = root.getElementById("holiday-until").value;
      const reserve = root.getElementById("holiday-reserve").value;
      const data = { config_entry_id: this._info.entry_id };
      if (until) data.until = until;
      if (reserve !== "") data.reserve_soc = Number(reserve);
      const text = [
        t("Activer le mode absence ?"),
        "",
        until ? t("Retour le {d} : réglages remis à 6 h.", { d: until }) : t("Sans date : il faudra l'arrêter à la main."),
        reserve !== "" ? t("Réserve de la batterie : {n} %.", { n: reserve }) : "",
        t("(une sauvegarde est faite avant)"),
      ].filter(Boolean).join("\n");
      if (!confirm(text)) return;
      this._guard(() => this._call(DOMAIN, "start_holiday", data, true));
    });
    root.getElementById("holiday-stop")?.addEventListener("click", () => {
      if (!confirm(t("Remettre les réglages d'avant le départ ? (environ 30 secondes)"))) return;
      this._guard(() => this._call(DOMAIN, "stop_holiday", { config_entry_id: this._info.entry_id }, true));
    });
  }

  _bind() {
    const root = this.shadowRoot;
    this._bindV4(root);
    root.querySelectorAll("nav button").forEach((b) =>
      b.addEventListener("click", () => {
        this._tab = b.dataset.tab;
        this._render(true);
      })
    );
    root.querySelectorAll("button.apply").forEach((b) =>
      b.addEventListener("click", () => {
        const field = root.querySelector(`[data-key="${b.dataset.key}"]:not(button)`);
        const entity = b.dataset.entity;
        const value = field.value;
        const current = this._state(entity)?.state;
        const setting = this._info.settings.find((x) => x.key === b.dataset.key);
        const label = setting ? this._label(setting) : entity;
        if (!confirm(`${t("Écrire dans l'onduleur ?")}\n\n${label}\n${modeLabel(current)} → ${modeLabel(value)}`)) return;
        this._guard(async () => {
          const res = await this._call(DOMAIN, "set_setting", { config_entry_id: this._info.entry_id, key: b.dataset.key, value }, true);
          if (res && !res.changed) alert(t("Valeur identique : rien n'a été écrit."));
        });
      })
    );
    root.getElementById("battery-read")?.addEventListener("click", () => this._read("battery", "battery"));
    root.getElementById("clock-read")?.addEventListener("click", () => this._read("clock", "clock"));
    root.querySelectorAll("button.history").forEach((b) =>
      b.addEventListener("click", () => this._read("history", "alarm_history", { days: Number(b.dataset.days) }))
    );
    root.getElementById("tz-apply")?.addEventListener("click", (e) => {
      const minutes = Number(e.target.dataset.min);
      if (!confirm(t("Changer le fuseau horaire de l'onduleur en {tz} ?", { tz: `UTC${minutes >= 0 ? "+" : ""}${minutes / 60} h` }))) return;
      this._guard(async () => {
        await this._call(DOMAIN, "set_time_zone", { config_entry_id: this._info.entry_id, minutes }, true);
        await this._read("clock", "clock");
      });
    });
    root.getElementById("expert-write")?.addEventListener("click", () => {
      const register = root.getElementById("expert-reg").value;
      const value = Number(root.getElementById("expert-value").value);
      const label = this._extra.battery.expert_registers[register].label;
      if (!value) return alert(t("Indique une valeur."));
      const word = prompt(`${t("MODE EXPERT")}\n\n${label} = ${value}\n\n${t("Une sauvegarde est faite avant, la valeur est relue après 5 s et annulée si elle ne correspond pas.")}\n${t("Tape J'AI COMPRIS pour écrire :")}`);
      if (word === null) return;
      this._guard(async () => {
        const res = await this._call(DOMAIN, "expert_battery_write", { config_entry_id: this._info.entry_id, register, value, confirmation: word }, true);
        alert(res.ok ? t("Écrit et relu ✅") : t(res.undone ? "Relu {r} au lieu de {v} : écriture annulée." : "Relu {r} au lieu de {v}.", { r: res.readback, v: value }));
        await this._read("battery", "battery");
      });
    });
    root.getElementById("force-until")?.addEventListener("change", (e) => {
      root.getElementById("force-value").value = e.target.value === "soc" ? 95 : 60;
    });
    root.getElementById("force-start")?.addEventListener("click", () => {
      const action = root.getElementById("force-action").value;
      const power = Number(root.getElementById("force-power").value);
      const until = root.getElementById("force-until").value;
      const value = Number(root.getElementById("force-value").value);
      const data = { config_entry_id: this._info.entry_id, action, power };
      if (until === "soc") data.target_soc = value;
      else data.duration = value;
      const key = `${action === "charge" ? "Charger" : "Décharger"} la batterie à {p} W ${until === "soc" ? "jusqu'à {v} %" : "pendant {v} min"} ?`;
      const text = t(key, { p: power, v: value });
      if (!confirm(text)) return;
      this._guard(async () => {
        const res = await this._call(DOMAIN, "force_battery", data, true);
        if (res?.warning) alert(t("Lancé.") + " ⚠️ " + res.warning);
      });
    });
    root.getElementById("force-stop")?.addEventListener("click", () => {
      if (!confirm(t("Arrêter la charge / décharge forcée en cours ?"))) return;
      this._guard(() => this._call(DOMAIN, "stop_force_battery", { config_entry_id: this._info.entry_id }));
    });
    root.getElementById("feed-apply")?.addEventListener("click", () => {
      const mode = root.getElementById("feed-mode").value;
      const raw = root.getElementById("feed-value").value;
      const data = { config_entry_id: this._info.entry_id, mode };
      if (mode === "watts" || mode === "percent") {
        if (raw === "") return alert(t("Indique une valeur."));
        data.value = Number(raw);
      }
      const word = prompt(`${t("Limitation d'injection")} : ${t(FEED_IN_LABELS[mode])}${data.value !== undefined ? " = " + data.value : ""}\n\n${t("Réglage lié à ton contrat de raccordement. Une sauvegarde est faite avant.")}\n${t("Tape {word} pour confirmer :", { word: t("OUI") })}`);
      if (word === null) return;
      if (word.trim().toUpperCase() !== t("OUI")) return alert(t("Non confirmé : rien n'a été écrit."));
      this._guard(() => this._call(DOMAIN, "set_feed_in_limit", data, true));
    });
    root.getElementById("notify-test")?.addEventListener("click", () =>
      this._guard(async () => {
        const res = await this._call(DOMAIN, "test_notification", { config_entry_id: this._info.entry_id }, true);
        alert(t("Notification envoyée vers {n} service(s) sur {total}.", { n: res.sent, total: res.targets.length }));
      })
    );
    root.getElementById("export")?.addEventListener("click", () =>
      this._guard(async () => {
        const data = await this._call(DOMAIN, "export_backups", { config_entry_id: this._info.entry_id }, true);
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `${t("onduleur-sauvegardes")}-${new Date().toISOString().slice(0, 10)}.json`;
        a.click();
        URL.revokeObjectURL(a.href);
      })
    );
    root.getElementById("import")?.addEventListener("change", (e) => {
      const file = e.target.files[0];
      if (!file) return;
      this._guard(async () => {
        let data;
        try {
          data = JSON.parse(await file.text());
        } catch (err) {
          throw new Error(t("Fichier illisible (JSON attendu)."));
        }
        const res = await this._call(DOMAIN, "import_backups", { config_entry_id: this._info.entry_id, data }, true);
        alert(
          t("{added} sauvegarde(s) ajoutée(s), {skipped} déjà présente(s).", { added: res.added, skipped: res.skipped }) +
            (res.errors.length ? " " + t("{n} refusée(s) : {list}", { n: res.errors.length, list: res.errors.join(" ; ") }) : "")
        );
      });
    });
    root.querySelectorAll("input.reset-step").forEach((c) =>
      c.addEventListener("change", () => {
        const done = JSON.parse(localStorage.getItem("hsc-reset-steps") || "{}");
        done[c.dataset.i] = c.checked;
        localStorage.setItem("hsc-reset-steps", JSON.stringify(done));
      })
    );
    root.getElementById("reset-clear")?.addEventListener("click", () => {
      localStorage.removeItem("hsc-reset-steps");
      this._render(true);
    });
    root.getElementById("tou-apply")?.addEventListener("click", () => {
      const periods = root.getElementById("tou").value.trim();
      if (!confirm(`${t("Remplacer les périodes TOU par :")}\n\n${periods}\n\n${t("(une sauvegarde est faite avant)")}`)) return;
      this._guard(() => this._call(DOMAIN, "set_tou_periods", { config_entry_id: this._info.entry_id, periods }));
    });
    root.getElementById("backup")?.addEventListener("click", () => {
      const label = prompt(t("Nom de la sauvegarde (facultatif) :"), "");
      if (label === null) return;
      this._guard(() => this._call(DOMAIN, "backup", { config_entry_id: this._info.entry_id, label }, true));
    });
    root.querySelectorAll("button.restore").forEach((b) =>
      b.addEventListener("click", () =>
        this._guard(async () => {
          const plan = await this._call(DOMAIN, "restore", { config_entry_id: this._info.entry_id, backup_id: b.dataset.id, dry_run: true }, true);
          const lines = plan.planned.map((p) => `• ${p.label} : ${p.from} → ${p.to}`);
          if (plan.tou_planned) lines.push(`• ${t("Périodes TOU")} : ${plan.tou_planned.join(", ")}`);
          if (!lines.length) {
            alert(t("Rien à restaurer : l'onduleur est déjà conforme à cette sauvegarde."));
            return;
          }
          if (!confirm(`${t("Restaurer ces réglages ?")}\n\n${lines.join("\n")}\n\n${t("Durée : environ 30 secondes.")}`)) return;
          const res = await this._call(DOMAIN, "restore", { config_entry_id: this._info.entry_id, backup_id: b.dataset.id }, true);
          alert(res.not_applied.length ? t("Terminé, mais {n} réglage(s) diffèrent encore. Voir la notification.", { n: res.not_applied.length }) : t("Restauration terminée et vérifiée ✅"));
        })
      )
    );
    root.querySelectorAll("button.delete-backup").forEach((b) =>
      b.addEventListener("click", () => {
        if (!confirm(t("Supprimer cette sauvegarde ?"))) return;
        this._guard(() => this._call(DOMAIN, "delete_backup", { config_entry_id: this._info.entry_id, backup_id: b.dataset.id }));
      })
    );
  }

  _render(force = false) {
    if (!this._hass) return;
    this._lastRender = Date.now();
    let body;
    if (this._error) body = `<div class="card"><p class="warn">${esc(this._error)}</p></div>`;
    else if (!this._info) body = `<div class="card"><p>${esc(t("Chargement…"))}</p></div>`;
    else {
      // A tab hidden by model detection falls back to the identity tab.
      const tab = TABS.find(([k]) => k === this._tab);
      if (!tab || !this._tabAllowed(tab[2])) this._tab = "identity";
      body = this[`_${this._tab}`]();
    }
    this.shadowRoot.innerHTML = `
      <style>
        :host { display:block; padding:16px; color:var(--primary-text-color); background:var(--primary-background-color); min-height:100vh; box-sizing:border-box; font-family:var(--paper-font-body1_-_font-family, Roboto, sans-serif); }
        .toolbar { display:flex; align-items:center; gap:4px; margin:-8px 0 12px -8px; }
        h1 { font-size:22px; margin:0; }
        nav { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:12px; }
        nav button { border:1px solid var(--divider-color); background:var(--card-background-color); color:inherit; border-radius:16px; padding:6px 12px; cursor:pointer; }
        nav button.on { background:var(--primary-color); color:var(--text-primary-color, #fff); border-color:var(--primary-color); }
        .card { background:var(--card-background-color); border-radius:12px; padding:12px 16px; margin-bottom:12px; box-shadow:var(--ha-card-box-shadow, none); border:1px solid var(--divider-color); }
        h2 { font-size:16px; margin:4px 0 8px; }
        table { border-collapse:collapse; width:100%; }
        th, td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--divider-color); vertical-align:middle; }
        th { font-weight:500; width:45%; }
        table.grid th { width:auto; }
        tr.bad td { color:var(--error-color); }
        tr.warnrow td { color:var(--warning-color, #c77700); }
        label.file { display:inline-block; background:var(--primary-color); color:var(--text-primary-color, #fff); border-radius:6px; padding:6px 10px; cursor:pointer; }
        label.file input { display:none; }
        .step ul { margin:4px 0 0; padding-left:20px; }
        .step li { margin:4px 0; }
        .step h2 label { cursor:pointer; }
        input, select, textarea { background:var(--input-fill-color, transparent); color:inherit; border:1px solid var(--divider-color); border-radius:6px; padding:4px 6px; }
        input[type=number] { width:110px; }
        textarea { width:100%; box-sizing:border-box; font-family:monospace; }
        button { background:var(--primary-color); color:var(--text-primary-color, #fff); border:none; border-radius:6px; padding:6px 10px; cursor:pointer; }
        button:disabled { opacity:.5; cursor:not-allowed; }
        button.danger { background:var(--error-color); }
        .warn { color:var(--warning-color, #c77700); }
        .muted { color:var(--secondary-text-color); font-size:13px; }
        .busy { position:fixed; top:12px; right:16px; background:var(--primary-color); color:#fff; padding:6px 12px; border-radius:16px; }
      </style>
      <div class="toolbar"><ha-menu-button></ha-menu-button><h1>☀️ ${esc(t("Onduleur Huawei"))}</h1></div>
      <nav>${TABS.filter(([, , need]) => this._tabAllowed(need)).map(([k, l]) => `<button data-tab="${k}" class="${k === this._tab ? "on" : ""}">${esc(t(l))}</button>`).join("")}</nav>
      ${this._busy ? `<div class="busy">${esc(t("Écriture en cours…"))}</div>` : ""}
      ${body}`;
    // Standard Home Assistant menu button (three bars): opens the sidebar, so
    // the user can always leave the panel, on a phone too.
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) {
      menu.hass = this._hass;
      menu.narrow = this._narrow;
    }
    this._bind();
  }
}

customElements.define("huawei-solar-console-panel", HuaweiSolarConsolePanel);

// ---------------------------------------------------------------- English
// Keys are the French texts used in the code above. Keep the {placeholders}.
const EN = {
  "Identité": "Identity",
  "Batterie & puissances": "Battery & power",
  "Modules batterie": "Battery modules",
  "Modes & TOU": "Modes & TOU",
  "Optimiseurs": "Optimizers",
  "Alarmes": "Alarms",
  "Sauvegardes": "Backups",
  "Journal": "Journal",
  "Mot de passe onduleur": "Inverter password",
  "Autoconsommation max": "Maximise self consumption",
  "Heures creuses (TOU)": "Time of use (TOU)",
  "Tout injecter au réseau": "Fully fed to grid",
  "Pilotage tiers": "Third-party control",
  "Charger la batterie": "Charge the battery",
  "Injecter au réseau": "Feed to grid",
  "Désactivé": "Disabled",
  "Activé": "Enabled",
  "Contrôle de capacité active": "Active capacity control",
  "Limite de puissance apparente": "Apparent power limit",
  "Illimitée (tout le surplus part au réseau)": "Unlimited (all surplus goes to the grid)",
  "Zéro injection": "Zero export",
  "Limitée à une puissance (W)": "Limited to a power (W)",
  "Limitée à un pourcentage de la puissance nominale (%)": "Limited to a percentage of rated power (%)",
  "Onduleur Huawei": "Huawei inverter",
  "Écriture en cours…": "Writing…",
  "Chargement…": "Loading…",
  "Lecture de l'onduleur… (quelques secondes)": "Reading the inverter… (a few seconds)",
  "La gestion automatique ({entity}) est active : elle peut réécrire le mode, la décharge max et la cible de charge réseau.":
    "Automatic control ({entity}) is on: it may rewrite the mode, the maximum discharge and the grid charge target.",
  "illisible": "unreadable",
  "indisponible": "unavailable",
  "Appliquer": "Apply",
  // identity
  "Onduleur": "Inverter",
  "Modèle": "Model",
  "N° de série": "Serial number",
  "Firmware onduleur": "Inverter firmware",
  "Firmware optimiseurs": "Optimizer firmware",
  "Batterie": "Battery",
  "État": "Status",
  "Réseau": "Grid",
  "Verrouillage": "Locking",
  "Démarrage": "Startup",
  "En ce moment": "Right now",
  "Solaire (entrée DC)": "Solar (DC input)",
  "Sortie AC": "AC output",
  "Production du jour": "Today's yield",
  "Charge (+) / décharge (−)": "Charge (+) / discharge (−)",
  "Charge forcée": "Forced charge",
  "lecture et écriture via l'intégration Huawei Solar (une seule connexion Modbus).":
    "reads and writes through the Huawei Solar integration (a single Modbus connection).",
  // clock
  "L'heure est lue à la demande.": "The clock is read on demand.",
  "Heure de l'onduleur": "Inverter clock",
  "Écart avec Home Assistant": "Difference with Home Assistant",
  "Fuseau de l'onduleur": "Inverter time zone",
  "Fuseau de Home Assistant (hors heure d'été)": "Home Assistant time zone (without DST)",
  "Mettre le fuseau de l'onduleur à {tz}": "Set the inverter time zone to {tz}",
  "L'heure elle-même est remise à l'heure par le dongle / FusionSolar ; la console ne règle que le fuseau. Le fuseau comparé est le décalage standard, hors heure d'été.":
    "The clock itself is set by the dongle / FusionSolar; the console only sets the time zone. The compared offset is the standard one, without daylight saving time.",
  "Lire l'heure": "Read the clock",
  "Changer le fuseau horaire de l'onduleur en {tz} ?": "Change the inverter time zone to {tz}?",
  // battery & power
  "Réglages batterie et puissances": "Battery and power settings",
  "Chaque écriture demande une confirmation, est vérifiée par rapport aux limites de l'onduleur et notée dans le journal.":
    "Every write asks for confirmation, is checked against the inverter limits and is logged in the journal.",
  "Charge / décharge forcée": "Forced charge / discharge",
  "En cours": "Running",
  "Charger": "Charge",
  "Décharger": "Discharge",
  "à": "at",
  "jusqu'à un SOC de": "up to a SOC of",
  "pendant (minutes)": "for (minutes)",
  "Lancer": "Start",
  "Arrêter": "Stop",
  "Garde-fous : la puissance ne peut pas dépasser la puissance max réglée ; une décharge ne peut pas viser un SOC sous le SOC de fin de décharge. La charge depuis le réseau reste plafonnée par l'onduleur (souvent 3 kW). Si une gestion automatique est active, elle peut arrêter la commande au prochain changement d'heures creuses / pleines.":
    "Guard rails: power cannot exceed the configured maximum; a discharge cannot target a SOC below the end-of-discharge SOC. Grid charging stays capped by the inverter (often 3 kW). If an automatic control is on, it may stop the command at the next off-peak / peak change.",
  "Charger la batterie à {p} W jusqu'à {v} % ?": "Charge the battery at {p} W up to {v} %?",
  "Charger la batterie à {p} W pendant {v} min ?": "Charge the battery at {p} W for {v} min?",
  "Décharger la batterie à {p} W jusqu'à {v} % ?": "Discharge the battery at {p} W down to {v} %?",
  "Décharger la batterie à {p} W pendant {v} min ?": "Discharge the battery at {p} W for {v} min?",
  "Lancé.": "Started.",
  "Arrêter la charge / décharge forcée en cours ?": "Stop the running forced charge / discharge?",
  "Écrire dans l'onduleur ?": "Write to the inverter?",
  "Valeur identique : rien n'a été écrit.": "Same value: nothing was written.",
  // packs
  "Relire": "Read again",
  "Batterie {n}": "Battery {n}",
  "emplacement libre": "free slot",
  "Logiciel / BMS": "Software / BMS",
  "Connexion": "Connection",
  "Charge (SOC) / santé (SOH)": "Charge (SOC) / health (SOH)",
  "Température": "Temperature",
  "Total chargé / déchargé": "Total charged / discharged",
  "Module": "Module",
  "Temp. max": "Max temp.",
  "libre": "free",
  "Aucune batterie déclarée ici.": "No battery declared here.",
  "Synthèse": "Summary",
  "{n} module(s) déclaré(s).": "{n} module(s) declared.",
  "{n} valeur(s) non fournie(s) par l'onduleur (normal pour les emplacements vides).": "{n} value(s) not provided by the inverter (normal for empty slots).",
  "<b>Compatibilité</b> : même gamme LUNA2000 que la batterie en place (ne pas mélanger S0 et S1), 3 modules au plus par module de puissance. Une tour pleine demande une 2e batterie complète.":
    "<b>Compatibility</b>: same LUNA2000 range as the battery in place (do not mix S0 and S1), at most 3 modules per power module. A full tower needs a complete 2nd battery.",
  "<b>Installation physique</b> par un électricien, onduleur et batterie <b>éteints</b> selon le guide Huawei (DC, AC et interrupteur de la batterie).":
    "<b>Physical installation</b> by an electrician, with inverter and battery <b>switched off</b> as in Huawei's guide (DC, AC and battery switch).",
  "<b>Mise à jour</b> : le firmware des nouveaux modules doit être compatible (l'onduleur l'aligne souvent tout seul au démarrage, sinon via FusionSolar).":
    "<b>Update</b>: the new modules' firmware must be compatible (the inverter often aligns it by itself at startup, otherwise through FusionSolar).",
  "<b>Redémarrage</b>, puis bouton <b>Relire</b> ci-dessus : si l'onduleur a reconnu tout seul la batterie, il n'y a rien d'autre à faire.":
    "<b>Restart</b>, then the <b>Read again</b> button above: if the inverter recognised the battery by itself, there is nothing else to do.",
  "Sinon, <b>déclaration</b> : de préférence avec l'app SUN2000 (Maintenance › Gestion des sous-appareils › Ajouter). Le mode expert ci-dessous le fait depuis Home Assistant.":
    "Otherwise, <b>declaration</b>: preferably with the SUN2000 app (Maintenance › Subdevice management › Add). The expert mode below does it from Home Assistant.",
  "<b>Après</b> : sauvegarde des réglages, vérifie la puissance de charge max, le SOC et la capacité dans l'onglet Batterie & puissances.":
    "<b>After</b>: back up the settings, check the maximum charging power, the SOC and the capacity in the Battery & power tab.",
  "Mode expert désactivé (réglage par défaut). Pour l'activer : Paramètres › Appareils et services › Huawei Solar Console › Configurer.":
    "Expert mode is off (default). To turn it on: Settings › Devices & services › Huawei Solar Console › Configure.",
  "Mode expert actif. Expérimental : la console ne fait que <b>remplir des emplacements vides</b>, jamais modifier ou retirer une batterie en place. Les numéros attendus par l'onduleur ne sont pas publiés par Huawei : relève ceux de ta batterie 1 ci-dessous et suis les consignes de ton installateur ou du support. Chaque écriture fait une sauvegarde, est relue après 5 s, et annulée automatiquement si la relecture ne correspond pas.":
    "Expert mode is on. Experimental: the console only <b>fills empty slots</b>, it never changes or removes a battery in place. Huawei does not publish the numbers the inverter expects: note those of your battery 1 below and follow your installer's or support's advice. Every write takes a backup, is read back after 5 s, and is undone automatically if the read-back does not match.",
  "Registre": "Register",
  "Adresse": "Address",
  "Valeur actuelle": "Current value",
  "valeur": "value",
  "Écrire": "Write",
  "Aucun emplacement vide.": "No empty slot.",
  "Ajouter une batterie (assistant)": "Add a battery (wizard)",
  "Indique une valeur.": "Enter a value.",
  "MODE EXPERT": "EXPERT MODE",
  "Une sauvegarde est faite avant, la valeur est relue après 5 s et annulée si elle ne correspond pas.":
    "A backup is taken first, the value is read back after 5 s and undone if it does not match.",
  "Tape J'AI COMPRIS pour écrire :": "Type J'AI COMPRIS to write:",
  "Écrit et relu ✅": "Written and read back ✅",
  "Relu {r} au lieu de {v} : écriture annulée.": "Read back {r} instead of {v}: write undone.",
  "Relu {r} au lieu de {v}.": "Read back {r} instead of {v}.",
  // modes
  "Modes": "Modes",
  "Limitation d'injection (lecture seule)": "Feed-in limitation (read only)",
  "Périodes TOU (heures creuses)": "TOU periods (off-peak)",
  "Utilisées seulement en mode « Heures creuses (TOU) ». Format : HH:MM-HH:MM/jours/+ (charge) ou - (décharge), 1 = lundi.":
    "Only used in \"Time of use (TOU)\" mode. Format: HH:MM-HH:MM/days/+ (charge) or - (discharge), 1 = Monday.",
  "Vérifier, sauvegarder et appliquer": "Check, back up and apply",
  "Remplacer les périodes TOU par :": "Replace the TOU periods with:",
  "(une sauvegarde est faite avant)": "(a backup is taken first)",
  "Périodes TOU": "TOU periods",
  "Réglage actuel": "Current setting",
  "Puissance nominale": "Rated power",
  "Pour voir le réglage actuel, active l'entité « Active power control » (catégorie diagnostic) de l'onduleur dans Huawei Solar.":
    "To see the current setting, enable the inverter's \"Active power control\" entity (diagnostic category) in Huawei Solar.",
  "Limitation d'injection au réseau": "Grid feed-in limitation",
  "Limitation d'injection": "Feed-in limitation",
  "Réglage lié à ton contrat de raccordement (gestionnaire de réseau / fournisseur). Ne le change que si tu sais ce que ton contrat impose. Une sauvegarde est faite avant, et il faut taper {word} pour confirmer.":
    "This setting depends on your grid connection contract (grid operator / supplier). Only change it if you know what your contract requires. A backup is taken first, and you must type {word} to confirm.",
  "Réglage lié à ton contrat de raccordement. Une sauvegarde est faite avant.": "This setting depends on your grid connection contract. A backup is taken first.",
  "Tape {word} pour confirmer :": "Type {word} to confirm:",
  "OUI": "YES",
  "Non confirmé : rien n'a été écrit.": "Not confirmed: nothing was written.",
  // optimizers
  "Chaînes PV": "PV strings",
  "PV1": "PV1",
  "PV2": "PV2",
  "Optimiseurs en ligne": "Optimizers online",
  "Optimiseurs ({n})": "Optimizers ({n})",
  "Puissance": "Power",
  "Tension entrée": "Input voltage",
  "Temp.": "Temp.",
  "Alarme": "Alarm",
  "Rechercher de nouveaux optimiseurs (bientôt)": "Search for new optimizers (soon)",
  "La recherche d'un nouvel optimiseur n'est pas documentée par Huawei : elle arrivera dans une prochaine version.":
    "Huawei does not document the optimizer search: it will come in a later version.",
  // alarms
  "Alarmes actives ({n})": "Active alarms ({n})",
  "Aucune alarme sur l'onduleur ni sur les optimiseurs.": "No alarm on the inverter or the optimizers.",
  "Chaque nouvelle alarme déclenche aussi l'événement huawei_solar_console_alarm, utilisable dans tes automatisations.":
    "Each new alarm also fires the huawei_solar_console_alarm event, usable in your automations.",
  "Notifications": "Notifications",
  "Envoyées vers": "Sent to",
  "aucun service choisi": "no service chosen",
  "Changement de réglage hors Home Assistant": "Setting changed outside Home Assistant",
  "prévenu": "notified",
  "non": "no",
  "Prêtes à l'emploi : nouvelle alarme (onduleur ou optimiseur), optimiseurs hors ligne plus de 30 min en plein jour, et en option un réglage changé depuis FusionSolar ou l'app SUN2000. Choix des téléphones : Paramètres › Appareils et services › Huawei Solar Console › Configurer.":
    "Ready to use: new alarm (inverter or optimizer), optimizers offline for more than 30 min in daylight, and optionally a setting changed from FusionSolar or the SUN2000 app. Choose the phones: Settings › Devices & services › Huawei Solar Console › Configure.",
  "Envoyer une notification de test": "Send a test notification",
  "Notification envoyée vers {n} service(s) sur {total}.": "Notification sent to {n} service(s) out of {total}.",
  "L'historique est lu dans l'onduleur à la demande.": "The history is read from the inverter on demand.",
  "Début": "Start",
  "Fin": "End",
  "Niveau": "Level",
  "en cours": "ongoing",
  "Aucune alarme enregistrée sur {n} jours.": "No alarm recorded over {n} days.",
  "Historique des alarmes de l'onduleur": "Inverter alarm history",
  "30 jours": "30 days",
  "1 an": "1 year",
  // backups
  "Restaurer": "Restore",
  "Supprimer": "Delete",
  "Sauvegardes des réglages": "Settings backups",
  "Sauvegarder maintenant": "Back up now",
  "Exporter (fichier)": "Export (file)",
  "Importer un fichier": "Import a file",
  "Date": "Date",
  "Nom": "Name",
  "Écarts": "Differences",
  "Aucune sauvegarde pour l'instant.": "No backup yet.",
  "La restauration montre d'abord ce qui va changer, fait une sauvegarde automatique, met en pause la gestion automatique si elle est configurée, puis relit l'onduleur. L'export crée un fichier à garder hors de Home Assistant (avant une réinstallation, une réinitialisation…). L'import ajoute les sauvegardes sans rien écrire dans l'onduleur.":
    "Restore first shows what will change, takes an automatic backup, pauses the automatic control if configured, then reads the inverter back. Export creates a file to keep outside Home Assistant (before a reinstall, a reset…). Import adds the backups without writing anything to the inverter.",
  "Nom de la sauvegarde (facultatif) :": "Backup name (optional):",
  "Rien à restaurer : l'onduleur est déjà conforme à cette sauvegarde.": "Nothing to restore: the inverter already matches this backup.",
  "Restaurer ces réglages ?": "Restore these settings?",
  "Durée : environ 30 secondes.": "Duration: about 30 seconds.",
  "Terminé, mais {n} réglage(s) diffèrent encore. Voir la notification.": "Done, but {n} setting(s) still differ. See the notification.",
  "Restauration terminée et vérifiée ✅": "Restore done and verified ✅",
  "Supprimer cette sauvegarde ?": "Delete this backup?",
  "onduleur-sauvegardes": "inverter-backups",
  "Fichier illisible (JSON attendu).": "Unreadable file (JSON expected).",
  "{added} sauvegarde(s) ajoutée(s), {skipped} déjà présente(s).": "{added} backup(s) added, {skipped} already present.",
  "{n} refusée(s) : {list}": "{n} refused: {list}",
  // journal
  "Journal des changements": "Change journal",
  "Quoi": "What",
  "Avant → après": "Before → after",
  "Par": "By",
  "Aucun changement noté pour l'instant.": "No change logged yet.",
  "Chaque réglage modifié est noté, avec son origine : la console, une personne dans Home Assistant, une automatisation, ou « hors Home Assistant » (FusionSolar, app SUN2000, onduleur). Les 300 derniers changements sont gardés.":
    "Every changed setting is logged with its origin: the console, a person in Home Assistant, an automation, or \"outside Home Assistant\" (FusionSolar, SUN2000 app, inverter). The last 300 changes are kept.",
  // password reset
  "Réinitialiser le mot de passe de l'onduleur": "Reset the inverter password",
  "Pour qui ? Personne ne connaît plus le mot de passe de connexion à l'onduleur (installateur disparu, mot de passe perdu). Procédure officielle Huawei (manuel de l'onduleur, chapitre « Resetting the Password ») : elle garde la centrale FusionSolar et tout son historique.":
    "Who is it for? Nobody knows the inverter login password any more (installer gone, password lost). Official Huawei procedure (inverter manual, \"Resetting the Password\" chapter): it keeps the FusionSolar plant and all its history.",
  "Lis tout avant de commencer : l'étape 1 doit tenir en 3 minutes, puis tu as 10 minutes pour changer le mot de passe. Les manipulations électriques (AC, DC, batterie) se font sur les interrupteurs prévus, jamais en ouvrant un appareil. Rien dans cet onglet n'écrit dans l'onduleur.":
    "Read everything before starting: step 1 must fit in 3 minutes, then you have 10 minutes to change the password. Electrical operations (AC, DC, battery) use the provided switches, never by opening a device. Nothing in this tab writes to the inverter.",
  "Les cases cochées sont gardées dans ce navigateur, pour reprendre plus tard.": "Ticked boxes are kept in this browser, so you can resume later.",
  "Tout décocher": "Untick all",
  "Erreur : {msg}": "Error: {msg}",
  // v0.4
  "Assistant de démarrage": "Setup assistant",
  "Calcul en cours…": "Calculating…",
  "{ok} normal(aux), {warn} à surveiller, {bad} à vérifier.": "{ok} normal, {warn} to watch, {bad} to check.",
  "Optimiseur": "Optimizer",
  "{n} derniers jours": "Last {n} days",
  "Par rapport à la médiane": "Compared with the median",
  "D'habitude": "Usually",
  "Diagnostic des panneaux": "Panel diagnosis",
  "Chaque panneau est comparé aux autres, puis à sa place habituelle (4 semaines avant) : un panneau toujours à l'ombre reste normal, un panneau qui baisse est signalé. Vérification chaque soir à 20 h 30, avec une notification au plus une fois par semaine et par panneau.": "Each panel is compared with the others, then with its usual place (the 4 weeks before): a panel that is always in the shade stays normal, a panel that drops is flagged. Checked every evening at 20:30, with at most one notification per week and per panel.",
  "Recalculer": "Recalculate",
  "Pas encore de relevé : le premier est fait chaque jour à 12 h 30, ou maintenant avec le bouton.": "No record yet: one is taken every day at 12:30, or now with the button.",
  "depuis le {d}": "since {d}",
  "après 7 jours de relevés": "after 7 days of records",
  "Santé": "Health",
  "Cycles": "Cycles",
  "Total déchargé": "Total discharged",
  "Un relevé par jour à 12 h 30 (lecture directe de la batterie), gardé deux ans. Les cycles sont estimés : énergie déchargée ÷ capacité. Un module qui chauffe plus, se charge moins ou travaille moins que les autres est signalé.": "One record a day at 12:30 (direct battery read), kept for two years. Cycles are estimated: discharged energy ÷ capacity. A module that runs hotter, charges less or works less than the others is flagged.",
  "Relever maintenant": "Record now",
  "dont {p} en heures creuses": "{p} of it off-peak",
  "Mois en cours : chiffres jusqu'à maintenant.": "Current month: figures up to now.",
  "Compteurs du tableau Énergie de Home Assistant. Économies = énergie solaire utilisée sur place × prix moyen payé. Heures creuses : réglées dans les options de la console.": "Meters from Home Assistant's Energy dashboard. Savings = solar energy used at home × average price paid. Off-peak hours: set in the console options.",
  "Copier le bilan (texte à partager)": "Copy the report (text to share)",
  "Bilan du mois": "Monthly report",
  "Afficher": "Show",
  "Bilan solaire": "Solar report",
  "Production solaire": "Solar production",
  "Consommation de la maison": "Home consumption",
  "Autoconsommation (solaire utilisé sur place)": "Self-consumption (solar used at home)",
  "Autonomie (part non achetée)": "Self-sufficiency (share not bought)",
  "Achetée au réseau": "Bought from the grid",
  "Injectée au réseau": "Fed into the grid",
  "Économies grâce au solaire": "Savings thanks to solar",
  "oui": "yes",
  "Journée type des {n} derniers jours : consommation {load}, production {pv}, batterie {cap}.": "Typical day over the last {n} days: consumption {load}, production {pv}, battery {cap}.",
  "Actuel": "Current",
  "Proposé": "Proposed",
  "Écart": "Difference",
  "Achat réseau / jour": "Grid purchase / day",
  "dont heures creuses": "of which off-peak",
  "dont heures pleines": "of which peak",
  "Injection / jour": "Feed-in / day",
  "Énergie fournie par la batterie": "Energy supplied by the battery",
  "SOC mini / maxi": "SOC min / max",
  "Coût approximatif / jour": "Approximate cost / day",
  "Estimation simple, heure par heure, avec 90 % de rendement aller-retour : elle sert à comparer deux réglages, pas à prévoir la facture.": "Simple hour-by-hour estimate with 90 % round-trip efficiency: it compares two settings, it does not predict the bill.",
  "Appliquer ces réglages": "Apply these settings",
  "Simulateur": "Simulator",
  "Change les valeurs de la colonne « Proposé », puis simule : rien n'est écrit dans l'onduleur avant le bouton « Appliquer ».": "Change the values in the \"Proposed\" column, then simulate: nothing is written to the inverter before the \"Apply\" button.",
  "Réglage": "Setting",
  "Simuler": "Simulate",
  "Revenir aux valeurs actuelles": "Back to current values",
  "Mode absence actif": "Holiday mode on",
  "le {d} à 6 h (réglages remis automatiquement)": "on {d} at 6:00 (settings restored automatically)",
  "pas de date : à arrêter à la main": "no date: stop it by hand",
  "inchangée": "unchanged",
  "en pause, relancée au retour": "paused, resumed on return",
  "non concernée": "not involved",
  "Je suis rentré : tout remettre comme avant": "I'm back: restore everything",
  "Mode absence / vacances": "Holiday mode",
  "En un clic avant de partir :": "One click before leaving:",
  "sauvegarde de tous les réglages ;": "all settings are saved;",
  "pause de la gestion automatique (si tu en as une) ;": "your automation is paused (if you have one);",
  "arrêt de la charge forcée et de la charge depuis le réseau : la maison consomme peu, le soleil suffit ;": "forced charging and grid charging stop: the home uses little, the sun is enough;",
  "en option, une réserve plus haute dans la batterie (coupure de courant) ;": "optionally, a higher battery reserve (power cut);",
  "au retour (à 6 h le jour choisi, ou avec le bouton) : tout est remis comme avant et vérifié.": "on return (at 6:00 on the chosen day, or with the button): everything is put back and checked.",
  "Date de retour": "Return date",
  "Réserve de la batterie pendant l'absence (facultatif)": "Battery reserve while away (optional)",
  "Activer le mode absence": "Start holiday mode",
  "Démarrage : {done} / {total} étapes": "Getting started: {done} / {total} steps",
  "Options de la console (téléphones, interrupteur de pause, heures creuses) : Paramètres › Appareils et services › Huawei Solar Console › Configurer. Tableau Énergie : Paramètres › Tableaux de bord › Énergie.": "Console options (phones, pause switch, off-peak hours): Settings › Devices & services › Huawei Solar Console › Configure. Energy dashboard: Settings › Dashboards › Energy.",
  "Installation détectée": "Detected installation",
  "{n} phase(s)": "{n} phase(s)",
  "Les onglets qui ne s'appliquent pas à ton installation sont masqués.": "Tabs that do not apply to your installation are hidden.",
  "Bilan copié.": "Report copied.",
  "Copie ce texte :": "Copy this text:",
  "Activer le mode absence ?": "Start holiday mode?",
  "Retour le {d} : réglages remis à 6 h.": "Return on {d}: settings restored at 6:00.",
  "Sans date : il faudra l'arrêter à la main.": "No date: you will have to stop it by hand.",
  "Réserve de la batterie : {n} %.": "Battery reserve: {n} %.",
  "Remettre les réglages d'avant le départ ? (environ 30 secondes)": "Restore the settings from before leaving? (about 30 seconds)",
  "Santé (SOH)": "Health (SOH)",
  "Cycles complets équivalents": "Equivalent full cycles",
  "Cycles par mois": "Cycles per month",
  "Écart de charge entre modules": "Charge difference between modules",
  "Écart de température entre modules": "Temperature difference between modules",
  "Écart d'usure (énergie déchargée)": "Wear difference (energy discharged)",
  "Relevés depuis": "Records since",
  "Batterie : chargée / déchargée": "Battery: charged / discharged",
  "Coût des achats": "Purchase cost",
  "Prix moyen payé": "Average price paid",
  "Revente": "Feed-in income",
  "Depuis": "Since",
  "Retour prévu": "Planned return",
  "Réserve de la batterie": "Battery reserve",
  "Gestion automatique": "Automation",
  "Sauvegarde d'avant le départ": "Backup from before leaving",
  "Raccordement": "Grid connection",
  "Compteur Huawei (DTSU)": "Huawei meter (DTSU)",
  "Écriture des réglages": "Settings writable",
  "Santé batterie": "Battery health",
  "Absence": "Holiday",
};

const RESET_STEPS_EN = [
  {
    title: "Before you start",
    items: [
      "This official Huawei procedure resets the <b>inverter login password</b> (SUN2000 / FusionSolar app, local connection). It does <b>not erase</b> the FusionSolar plant or its history, nor the inverter settings.",
      "Write down the <b>WiFi name (SSID) and password (PSW)</b> printed on the label on the side of the inverter: you will connect to it.",
      "Install the <b>SUN2000</b> app (or FusionSolar) on your phone and keep it within reach of the inverter WiFi.",
      "To be safe: <b>Backups</b> tab › Back up now, then Export (file).",
      "Pick a moment in <b>full daylight</b>: the inverter must be powered by the panels (DC) and the grid (AC) at the same time.",
      "Check that the indicators are <b>steady green or blinking green slowly for more than 3 minutes</b> before starting.",
    ],
  },
  {
    title: "Step 1: the off / on sequence (within 3 minutes)",
    items: [
      "<b>a.</b> Turn off the inverter <b>AC</b> breaker, set the <b>DC</b> switch (under the inverter) to OFF and, if there is a battery, turn off the <b>battery switch</b>. Wait until <b>all indicators are off</b>.",
      "<b>b.</b> Turn <b>AC</b> and <b>DC</b> back ON (the battery stays off). The indicator should <b>blink green slowly</b>.",
      "<b>c.</b> Turn <b>AC</b> and <b>DC</b> off again. Wait until all indicators are off.",
      "<b>d.</b> Turn <b>AC</b> and <b>DC</b> back ON.",
      "Steps a to d must fit in <b>3 minutes</b>: get ready before starting.",
    ],
  },
  {
    title: "Step 2: change the password (within 10 minutes)",
    items: [
      "Wait until the indicator is <b>steady green or blinking slowly</b>.",
      "Connect the phone to the <b>inverter WiFi</b> with the SSID and password from the label.",
      "Open the SUN2000 app, local connection: the login screen offers to <b>set a new password</b>. Choose it and <b>write it down somewhere safe</b>.",
      "If nothing is done within <b>10 minutes</b>, the inverter keeps everything as it was: just start step 1 again.",
    ],
  },
  {
    title: "Step 3: bring everything back",
    items: [
      "Turn the <b>battery switch</b> back on, then check in the app that the battery, the meter and the optimizers are seen.",
      "Check in the app that the connection to your router (WiFi or dongle) and to FusionSolar is still in place.",
      "<b>Close the app</b> at the end: the inverter accepts a single connection, Home Assistant's.",
    ],
  },
  {
    title: "After: check in Home Assistant",
    items: [
      "If Home Assistant connects to the inverter with a password (installer access in Huawei Solar), enter the new one in Settings › Devices & services › Huawei Solar › Reconfigure, otherwise writing settings will stop working.",
      "<b>Optimizers</b> tab: the count must be the same as before, with sunshine.",
      "<b>Backups</b> tab: the \"Differences\" column must be 0. Otherwise, restore the latest backup (the console first shows what will change).",
      "<b>Journal</b> tab: check that nothing was changed without you.",
    ],
  },
  {
    title: "If it does not work",
    items: [
      "Do step 1 again calmly: most of the time the 3 minutes were exceeded or the indicators were not all off.",
      "Otherwise, contact Huawei FusionSolar support with the inverter serial number. A full recommissioning (unbinding in FusionSolar, dongle reset, new plant) exists, but it <b>loses the FusionSolar history</b>: only do it on their advice.",
      "Never open the inverter: any internal work is for a qualified electrician.",
    ],
  },
];
