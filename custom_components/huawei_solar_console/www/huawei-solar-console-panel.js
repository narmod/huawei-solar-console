// Huawei Solar Console – sidebar panel (no build step, plain web component).
//
// Guard rails on the panel side:
// - every write asks for a confirmation that shows the old and the new value;
// - settings go through huawei_solar_console.set_setting, which re-checks the
//   bounds announced by the inverter and journals the change;
// - sensitive actions (feed-in limit) ask to type a word, not just click OK.
const DOMAIN = "huawei_solar_console";

const TABS = [
  ["identity", "Identité"],
  ["battery", "Batterie & puissances"],
  ["packs", "Modules batterie"],
  ["modes", "Modes & TOU"],
  ["optimizers", "Optimiseurs"],
  ["alarms", "Alarmes"],
  ["backups", "Sauvegardes"],
  ["journal", "Journal"],
  ["reset", "Compte installateur"],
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

// Generic procedure to take back an inverter whose installer is gone.
// Static text (no personal data): it was given by Huawei support in a ticket and
// is written so that anyone can follow it. Items may contain simple HTML.
const RESET_STEPS = [
  {
    title: "Avant tout : sauvegarder",
    items: [
      "Fais une <b>sauvegarde complète de Home Assistant</b> (Paramètres › Système › Sauvegardes).",
      "Onglet <b>Sauvegardes</b> : « Sauvegarder maintenant », puis <b>Exporter (fichier)</b> et garde le fichier sur ton ordinateur.",
      "Onglet <b>Optimiseurs</b> : note le nombre d'optimiseurs et fais une capture d'écran de leurs numéros de série.",
      "Prends en photo les étiquettes de l'onduleur, de la batterie et du dongle (numéros de série, modèle).",
      "Dans FusionSolar, exporte ce que tu veux garder (rapports de production) : l'historique de la centrale peut être perdu. Home Assistant garde le sien.",
    ],
  },
  {
    title: "Ouvrir un ticket au support Huawei",
    items: [
      "Contacte le support Huawei FusionSolar de ton pays (site Huawei FusionSolar ou menu Service de l'app) et explique que l'installateur n'existe plus.",
      "Donne le numéro de série de l'onduleur et une preuve que l'installation t'appartient (facture, contrat).",
      "Demande-leur aussi : peut-on transférer la centrale à un nouvel installateur sans perdre l'historique ? L'accès installateur sera-t-il possible après la réinitialisation du dongle ?",
      "Garde le numéro de ticket : la suite doit suivre <b>leurs</b> instructions.",
    ],
  },
  {
    title: "Dissocier les appareils dans FusionSolar",
    items: [
      "Dans l'app FusionSolar, connecté avec <b>ton compte propriétaire</b>, ouvre la centrale puis les appareils.",
      "Choisis <b>« Dissocier »</b>. N'utilise <b>pas « Supprimer »</b>.",
    ],
  },
  {
    title: "Réinitialiser le dongle (SDongle)",
    items: [
      "Procédure donnée par le support Huawei : onduleur <b>sous tension</b>, débranche puis rebranche le dongle <b>3 fois de suite</b>, en attendant 1 à 2 minutes entre chaque fois, puis une <b>4e fois</b>.",
      "Les voyants du dongle indiquent la réinitialisation. Si ton ticket donne une autre manipulation pour ton modèle, suis celle du ticket.",
      "Pendant ce temps, Home Assistant peut perdre l'onduleur quelques minutes : c'est normal.",
    ],
  },
  {
    title: "Refaire la mise en service en installateur",
    items: [
      "Avec l'app <b>SUN2000</b> (ou FusionSolar, mode installateur), connecte-toi au WiFi de l'onduleur (réseau « SUN2000-numéro de série »).",
      "Connecte-toi en <b>installateur</b>. Si le mot de passe installateur n'a jamais été changé, le mot de passe initial figure dans la documentation Huawei de l'onduleur (guide rapide). Sinon, passe à l'étape « Dernier recours ».",
      "Choisis un nouveau mot de passe installateur et <b>note-le en lieu sûr</b>.",
      "Vérifie les appareils : batterie, compteur, et <b>recherche des optimiseurs</b> puis leur implantation. Compare avec le nombre noté à l'étape 1.",
      "Ne change pas le code réseau (grid code) ni les protections électriques : c'est l'affaire d'un électricien.",
      "Ferme l'app à la fin : l'onduleur n'accepte qu'une seule connexion, celle de Home Assistant.",
    ],
  },
  {
    title: "Créer la nouvelle centrale",
    items: [
      "Crée une nouvelle centrale dans FusionSolar (compte installateur à ton nom, ou celui d'un nouvel installateur) et rattache ton compte propriétaire.",
      "L'historique de l'ancienne centrale n'y sera en général pas repris : Home Assistant garde le tien.",
    ],
  },
  {
    title: "Dernier recours : réinitialiser le mot de passe de l'onduleur",
    items: [
      "Seulement si l'accès installateur reste impossible, et uniquement avec le support Huawei.",
      "Il faut en général un <b>électricien qualifié</b> sur place. <b>N'ouvre jamais l'onduleur</b> toi-même.",
    ],
  },
  {
    title: "Après : vérifier dans Home Assistant",
    items: [
      "L'intégration Huawei Solar se reconnecte toute seule (sinon, recharge-la). Si tu as changé le mot de passe installateur, mets-le à jour dans la configuration de Huawei Solar (reconfigurer) pour garder l'écriture.",
      "Onglet <b>Optimiseurs</b> : le nombre doit être celui noté à l'étape 1, avec le soleil.",
      "Onglet <b>Sauvegardes</b> : restaure la dernière sauvegarde. La console montre d'abord ce qui va changer, puis relit l'onduleur.",
      "Onglet <b>Journal</b> : vérifie que rien n'a été changé sans toi.",
    ],
  },
];

const fmtRaw = (v) => (v === null || v === undefined ? "illisible" : String(v));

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
  }

  set panel(panel) {
    this._panel = panel;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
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
    if (this._extra[kind] === "loading") return `<p>Lecture de l'onduleur… (quelques secondes)</p>`;
    if (this._extra.errors[kind]) return `<p class="warn">${esc(this._extra.errors[kind])}</p>`;
    if (!this._extra[kind]) return `<p class="muted">${esc(label)}</p>`;
    return "";
  }

  _state(entityId) {
    return entityId ? this._hass.states[entityId] : undefined;
  }

  _val(entityId, withUnit = true) {
    const s = this._state(entityId);
    if (!s) return "—";
    const unit = withUnit ? s.attributes.unit_of_measurement || "" : "";
    return `${MODE_LABELS[s.state] || s.state}${unit ? " " + unit : ""}`;
  }

  _row(label, value) {
    return `<tr><th>${esc(label)}</th><td>${esc(value)}</td></tr>`;
  }

  _autoWarning() {
    const pause = this._info?.pause_entity;
    if (!pause || this._state(pause)?.state !== "on") return "";
    return `<p class="warn">⚠️ La gestion automatique (${esc(pause)}) est active : elle peut réécrire le mode, la décharge max et la cible de charge réseau.</p>`;
  }

  // ------------------------------------------------------------------ tabs

  _identity() {
    const i = this._info;
    const d = i.display;
    const inv = i.inverter || {};
    const opt = i.optimizers[0];
    return `
      <div class="card"><h2>Onduleur</h2><table>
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
      <div class="card"><h2>En ce moment</h2><table>
        ${this._row("Solaire (entrée DC)", this._val(d.input_power))}
        ${this._row("Sortie AC", this._val(d.active_power))}
        ${this._row("Production du jour", this._val(d.daily_yield_energy))}
        ${this._row("Batterie", this._val(d.storage_state_of_capacity))}
        ${this._row("Charge (+) / décharge (−)", this._val(d.storage_charge_discharge_power))}
        ${this._row("Charge forcée", this._val(d.forcible_charge_summary))}
        ${this._row("Alarmes", this._val(d.alarms))}
      </table></div>
      ${this._clockCard()}
      <p class="muted">Huawei Solar Console v${esc(i.version)} · lecture et écriture via l'intégration Huawei Solar (une seule connexion Modbus).</p>`;
  }

  _clockCard() {
    const c = this._extra.clock;
    let body = this._extraStatus("clock", "L'heure est lue à la demande.");
    if (c && c !== "loading") {
      const drift = c.drift_seconds === null ? "—" : `${Math.round(c.drift_seconds)} s`;
      const icon = { ok: "✅", warn: "⚠️", bad: "❌", unknown: "" }[c.status];
      body = `<table>
        ${this._row("Heure de l'onduleur", c.inverter_time ? new Date(c.inverter_time).toLocaleString("fr-FR") : "illisible")}
        ${this._row("Écart avec Home Assistant", `${icon} ${drift}`)}
        ${this._row("Fuseau de l'onduleur", c.time_zone_minutes === undefined || c.time_zone_minutes === null ? "illisible" : `UTC${c.time_zone_minutes >= 0 ? "+" : ""}${c.time_zone_minutes / 60} h`)}
        ${this._row("Fuseau de Home Assistant (hors heure d'été)", `UTC${c.ha_offset_minutes >= 0 ? "+" : ""}${c.ha_offset_minutes / 60} h`)}
      </table>
      ${c.time_zone_minutes !== c.ha_offset_minutes && c.time_zone_minutes !== null ? `<p><button id="tz-apply" data-min="${c.ha_offset_minutes}">Mettre le fuseau de l'onduleur à UTC${c.ha_offset_minutes >= 0 ? "+" : ""}${c.ha_offset_minutes / 60} h</button></p>` : ""}
      <p class="muted">L'heure elle-même est remise à l'heure par le dongle / FusionSolar ; la console ne règle que le fuseau. Le fuseau comparé est le décalage standard, hors heure d'été.</p>`;
    }
    return `<div class="card"><h2>Heure de l'onduleur</h2>${body}<p><button id="clock-read">Lire l'heure</button></p></div>`;
  }

  _control(setting) {
    const s = this._state(setting.entity_id);
    if (!s) return this._row(setting.label, "indisponible");
    const id = esc(setting.entity_id);
    const key = esc(setting.key);
    let input;
    if (setting.domain === "number") {
      const a = s.attributes;
      input = `<input type="number" data-key="${key}" data-domain="number" min="${a.min}" max="${a.max}" step="${a.step}" value="${esc(s.state)}"> ${esc(a.unit_of_measurement || "")}`;
    } else if (setting.domain === "select") {
      input = `<select data-key="${key}" data-domain="select">${(s.attributes.options || [])
        .map((o) => `<option value="${esc(o)}" ${o === s.state ? "selected" : ""}>${esc(MODE_LABELS[o] || o)}</option>`)
        .join("")}</select>`;
    } else {
      input = `<select data-key="${key}" data-domain="switch"><option value="on" ${s.state === "on" ? "selected" : ""}>Activé</option><option value="off" ${s.state === "off" ? "selected" : ""}>Désactivé</option></select>`;
    }
    return `<tr><th>${esc(setting.label)}</th><td>${input} <button class="apply" data-key="${key}" data-entity="${id}">Appliquer</button></td></tr>`;
  }

  _battery() {
    const keys = ["charge_from_grid", "ess_low_power", "charging_cutoff_soc", "discharging_cutoff_soc", "grid_charge_cutoff_soc",
      "peak_shaving_soc", "max_charging_power", "grid_charging_power", "max_discharging_power", "active_power_derating"];
    const settings = this._info.settings.filter((s) => keys.includes(s.key));
    return `${this._autoWarning()}
      <div class="card"><h2>Réglages batterie et puissances</h2><table>${settings.map((s) => this._control(s)).join("")}</table>
      <p class="muted">Chaque écriture demande une confirmation, est vérifiée par rapport aux limites de l'onduleur et notée dans le journal.</p></div>
      ${this._forceCard()}`;
  }

  _forceCard() {
    const d = this._info.display;
    return `<div class="card"><h2>Charge / décharge forcée</h2>
      <table>
        ${this._row("En cours", this._val(d.forcible_charge_summary))}
        ${this._row("Batterie", this._val(d.storage_state_of_capacity))}
      </table>
      <p>
        <select id="force-action"><option value="charge">Charger</option><option value="discharge">Décharger</option></select>
        à <input type="number" id="force-power" min="100" step="100" value="3000"> W
        <select id="force-until"><option value="soc">jusqu'à un SOC de</option><option value="duration">pendant (minutes)</option></select>
        <input type="number" id="force-value" min="1" max="1440" value="95">
      </p>
      <p><button id="force-start">Lancer</button> <button id="force-stop" class="delete">Arrêter</button></p>
      <p class="muted">Garde-fous : la puissance ne peut pas dépasser la puissance max réglée ; une décharge ne peut pas viser un SOC sous le SOC de fin de décharge.
      La charge depuis le réseau reste plafonnée par l'onduleur (souvent 3 kW). Si une gestion automatique est active, elle peut arrêter la commande au prochain changement d'heures creuses / pleines.</p></div>`;
  }

  _packs() {
    const b = this._extra.battery;
    if (!b || b === "loading" || this._extra.errors.battery) {
      if (!b && !this._extra.errors.battery) setTimeout(() => this._read("battery", "battery"), 0);
      return `<div class="card"><h2>Modules batterie</h2>${this._extraStatus("battery", "")}<p><button id="battery-read">Relire</button></p></div>`;
    }
    const fmt = (v) => (v === null || v === undefined ? "—" : String(v).replace(/^HUAWEI_/, ""));
    const units = b.units
      .map((u) => `<div class="card"><h2>Batterie ${u.unit} ${u.configured ? "· " + esc(fmt(u.product_model)) : "· emplacement libre"}</h2>
        ${u.configured ? `<table>
          ${this._row("N° de série", fmt(u.serial_number))}
          ${this._row("Logiciel / BMS", fmt(u.software_version) + " / " + fmt(u.bms_version))}
          ${this._row("Connexion", fmt(u.connect_status))}
          ${this._row("État", fmt(u.running_status))}
          ${this._row("Charge (SOC) / santé (SOH)", fmt(u.state_of_capacity) + " % / " + fmt(u.state_of_health) + " %")}
          ${this._row("Température", fmt(u.battery_temperature) + " °C")}
          ${this._row("Total chargé / déchargé", fmt(u.total_charge) + " / " + fmt(u.total_discharge) + " kWh")}
        </table>
        <table class="grid"><tr><th>Module</th><th>N° de série</th><th>Firmware</th><th>État</th><th>SOC</th><th>Temp. max</th></tr>
          ${u.packs.map((p) => `<tr class="${p.configured ? "" : "muted"}"><td>${p.pack}</td><td>${esc(p.configured ? fmt(p.serial_number) : "libre")}</td><td>${esc(fmt(p.firmware_version))}</td>
            <td>${esc(fmt(p.working_status))}</td><td>${esc(fmt(p.state_of_capacity))}</td><td>${esc(fmt(p.maximum_temperature))}</td></tr>`).join("")}
        </table>` : "<p class='muted'>Aucune batterie déclarée ici.</p>"}</div>`)
      .join("");
    return `<div class="card"><h2>Synthèse</h2><ul>${b.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>
        <p class="muted">${b.total_packs} module(s) déclaré(s). ${b.unreadable ? b.unreadable + " valeur(s) non fournie(s) par l'onduleur (normal pour les emplacements vides)." : ""}</p>
        <p><button id="battery-read">Relire</button></p></div>
      ${units}
      ${this._wizard(b)}`;
  }

  _wizard(b) {
    const steps = `<ol>
      <li><b>Compatibilité</b> : même gamme LUNA2000 que la batterie en place (ne pas mélanger S0 et S1), 3 modules au plus par module de puissance. Une tour pleine demande une 2e batterie complète.</li>
      <li><b>Installation physique</b> par un électricien, onduleur et batterie <b>éteints</b> selon le guide Huawei (DC, AC et interrupteur de la batterie).</li>
      <li><b>Mise à jour</b> : le firmware des nouveaux modules doit être compatible (l'onduleur l'aligne souvent tout seul au démarrage, sinon via FusionSolar).</li>
      <li><b>Redémarrage</b>, puis bouton <b>Relire</b> ci-dessus : si l'onduleur a reconnu tout seul la batterie, il n'y a rien d'autre à faire.</li>
      <li>Sinon, <b>déclaration</b> : de préférence avec l'app SUN2000 (Maintenance › Gestion des sous-appareils › Ajouter). Le mode expert ci-dessous le fait depuis Home Assistant.</li>
      <li><b>Après</b> : sauvegarde des réglages, vérifie la puissance de charge max, le SOC et la capacité dans l'onglet Batterie & puissances.</li>
    </ol>`;
    let expert;
    if (!b.expert_mode) {
      expert = `<p class="muted">Mode expert désactivé (réglage par défaut). Pour l'activer : Paramètres › Appareils et services › Huawei Solar Console › Configurer.</p>`;
    } else {
      const empty = Object.entries(b.expert_registers).filter(([k]) => {
        const v = b.raw[k];
        return v === 0 || v === null || v === undefined || String(v).toUpperCase().endsWith("NONE");
      });
      expert = `<p class="warn">⚠️ Mode expert actif. Expérimental : la console ne fait que <b>remplir des emplacements vides</b>, jamais modifier ou retirer une batterie en place.
        Les numéros attendus par l'onduleur ne sont pas publiés par Huawei : relève ceux de ta batterie 1 ci-dessous et suis les consignes de ton installateur ou du support.
        Chaque écriture fait une sauvegarde, est relue après 5 s, et annulée automatiquement si la relecture ne correspond pas.</p>
        <table class="grid"><tr><th>Registre</th><th>Adresse</th><th>Valeur actuelle</th></tr>
          ${Object.entries(b.expert_registers).map(([k, r]) => `<tr><td>${esc(r.label)}</td><td>${r.address}</td><td>${esc(fmtRaw(b.raw[k]))}</td></tr>`).join("")}</table>
        ${empty.length ? `<p><select id="expert-reg">${empty.map(([k, r]) => `<option value="${k}">${esc(r.label)}</option>`).join("")}</select>
          <input type="number" id="expert-value" min="1" max="65534" placeholder="valeur">
          <button id="expert-write" class="delete">Écrire</button></p>` : "<p>Aucun emplacement vide.</p>"}`;
    }
    return `<div class="card"><h2>Ajouter une batterie (assistant)</h2>${steps}${expert}</div>`;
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
      <div class="card"><h2>Modes</h2><table>${settings.map((s) => this._control(s)).join("")}
        ${ro.active_power_limitation_mode ? this._row("Limitation d'injection (lecture seule)", this._val(ro.active_power_limitation_mode)) : ""}
      </table></div>
      <div class="card"><h2>Périodes TOU (heures creuses)</h2>
        <p class="muted">Utilisées seulement en mode « Heures creuses (TOU) ». Format : HH:MM-HH:MM/jours/+ (charge) ou - (décharge), 1 = lundi.</p>
        <textarea id="tou" rows="6">${esc(periods.join("\n"))}</textarea>
        <p><button id="tou-apply">Vérifier, sauvegarder et appliquer</button></p></div>
      ${this._feedInCard()}`;
  }

  _feedInCard() {
    const ro = this._info.read_only_controls;
    const current = ro.active_power_control_mode
      ? this._row("Réglage actuel", this._val(ro.active_power_control_mode))
      : `<tr><td colspan="2" class="muted">Pour voir le réglage actuel, active l'entité « Active power control » (catégorie diagnostic) de l'onduleur dans Huawei Solar.</td></tr>`;
    return `<div class="card"><h2>Limitation d'injection au réseau</h2>
      <table>${current}${ro.rated_power ? this._row("Puissance nominale", this._val(ro.rated_power)) : ""}</table>
      <p><select id="feed-mode">${Object.entries(FEED_IN_LABELS).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("")}</select>
        <input type="number" id="feed-value" min="0" step="100" placeholder="valeur"></p>
      <p><button id="feed-apply">Appliquer</button></p>
      <p class="warn">⚠️ Réglage lié à ton contrat de raccordement (Enedis / fournisseur). Ne le change que si tu sais ce que ton contrat impose.
      Une sauvegarde est faite avant, et il faut taper OUI pour confirmer.</p></div>`;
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
    return `<div class="card"><h2>Chaînes PV</h2><table>
        ${this._row("PV1", this._val(d.pv_01_voltage) + " · " + this._val(d.pv_01_current))}
        ${this._row("PV2", this._val(d.pv_02_voltage) + " · " + this._val(d.pv_02_current))}
        ${this._row("Optimiseurs en ligne", this._val(d.nb_online_optimizers) + " / " + opts.length)}
      </table></div>
      <div class="card"><h2>Optimiseurs (${opts.length})</h2><table class="grid">
        <tr><th>N° de série</th><th>Puissance</th><th>Tension entrée</th><th>Temp.</th><th>État</th><th>Alarme</th></tr>${rows}</table>
        <p><button disabled title="Bientôt">Rechercher de nouveaux optimiseurs (bientôt)</button></p>
        <p class="muted">La recherche d'un nouvel optimiseur n'est pas documentée par Huawei : elle arrivera dans une prochaine version.</p></div>`;
  }

  _alarms() {
    const sensor = this._state(this._info.alarms_entity_id);
    const list = sensor?.attributes.alarms || [];
    return `<div class="card"><h2>Alarmes actives (${list.length})</h2>
      ${list.length ? `<table>${list.map((a) => this._row(a.name, a.alarm)).join("")}</table>` : "<p>✅ Aucune alarme sur l'onduleur ni sur les optimiseurs.</p>"}
      <p class="muted">Chaque nouvelle alarme déclenche aussi l'événement huawei_solar_console_alarm, utilisable dans tes automatisations.</p></div>
      ${this._historyCard()}
      <div class="card"><h2>Notifications</h2>
        <table>
          ${this._row("Envoyées vers", this._info.notify_targets.length ? this._info.notify_targets.join(", ") : "aucun service choisi")}
          ${this._row("Changement de réglage hors Home Assistant", this._info.notify_external ? "prévenu" : "non")}
        </table>
        <p class="muted">Prêtes à l'emploi : nouvelle alarme (onduleur ou optimiseur), optimiseurs hors ligne plus de 30 min en plein jour, et en option un réglage changé depuis FusionSolar ou l'app SUN2000.
        Choix des téléphones : Paramètres › Appareils et services › Huawei Solar Console › Configurer.</p>
        <p><button id="notify-test" ${this._info.notify_targets.length ? "" : "disabled"}>Envoyer une notification de test</button></p></div>`;
  }

  _historyCard() {
    const h = this._extra.history;
    let body = this._extraStatus("history", "L'historique est lu dans l'onduleur à la demande.");
    if (h && h !== "loading") {
      body = h.alarms.length
        ? `<table class="grid"><tr><th>Début</th><th>Fin</th><th>Alarme</th><th>Niveau</th></tr>
          ${h.alarms.map((a) => `<tr><td>${esc(a.occurred ? new Date(a.occurred).toLocaleString("fr-FR") : "—")}</td><td>${esc(a.recovered ? new Date(a.recovered).toLocaleString("fr-FR") : "en cours")}</td>
            <td>${esc(a.name)} (${a.alarm_id})</td><td>${esc(a.level || "—")}</td></tr>`).join("")}</table>`
        : `<p>✅ Aucune alarme enregistrée sur ${h.days} jours.</p>`;
    }
    return `<div class="card"><h2>Historique des alarmes de l'onduleur</h2>${body}
      <p><button class="history" data-days="30">30 jours</button> <button class="history" data-days="365">1 an</button></p></div>`;
  }

  _backups() {
    const list = this._info.backups;
    const rows = list
      .map((b) => `<tr><td>${esc(new Date(b.created).toLocaleString("fr-FR"))}</td><td>${esc(b.label)}</td><td>${b.differences}</td>
        <td><button class="restore" data-id="${esc(b.id)}">Restaurer</button> <button class="delete" data-id="${esc(b.id)}">Supprimer</button></td></tr>`)
      .join("");
    return `<div class="card"><h2>Sauvegardes des réglages</h2>
      <p><button id="backup">Sauvegarder maintenant</button> <button id="export">Exporter (fichier)</button>
        <label class="file">Importer un fichier <input type="file" id="import" accept=".json,application/json"></label></p>
      ${list.length ? `<table class="grid"><tr><th>Date</th><th>Nom</th><th>Écarts</th><th></th></tr>${rows}</table>` : "<p>Aucune sauvegarde pour l'instant.</p>"}
      <p class="muted">La restauration montre d'abord ce qui va changer, fait une sauvegarde automatique, met en pause la gestion automatique si elle est configurée, puis relit l'onduleur.
      L'export crée un fichier à garder hors de Home Assistant (avant une réinstallation, une réinitialisation du compte installateur…). L'import ajoute les sauvegardes sans rien écrire dans l'onduleur.</p></div>`;
  }

  _journal() {
    const list = this._info.journal;
    const rows = list
      .map((j) => `<tr class="${j.source === "external" ? "warnrow" : ""}"><td>${esc(new Date(j.time).toLocaleString("fr-FR"))}</td><td>${esc(j.label)}</td>
        <td>${j.from === null ? "" : esc(MODE_LABELS[j.from] || j.from) + " → " + esc(MODE_LABELS[j.to] || j.to)}</td><td>${esc(j.who)}</td></tr>`)
      .join("");
    return `<div class="card"><h2>Journal des changements</h2>
      ${list.length ? `<table class="grid"><tr><th>Date</th><th>Quoi</th><th>Avant → après</th><th>Par</th></tr>${rows}</table>` : "<p>Aucun changement noté depuis l'installation de la v0.2.</p>"}
      <p class="muted">Chaque réglage modifié est noté, avec son origine : la console, une personne dans Home Assistant, une automatisation, ou « hors Home Assistant » (FusionSolar, app SUN2000, onduleur).
      Les 300 derniers changements sont gardés.</p></div>`;
  }

  _reset() {
    const steps = RESET_STEPS;
    const done = JSON.parse(localStorage.getItem("hsc-reset-steps") || "{}");
    return `<div class="card"><h2>Reprendre la main sur l'onduleur (compte installateur)</h2>
      <p>Pour qui ? Ton installateur a disparu ou ne répond plus, et personne ne connaît le mot de passe installateur de l'onduleur ni le compte FusionSolar de l'installateur.
      Cette procédure, donnée par le support Huawei, permet de refaire la mise en service à ton nom.</p>
      <p class="warn">⚠️ Lis tout avant de commencer. Les instructions de ton ticket Huawei passent avant ce guide : les étapes peuvent varier selon le modèle d'onduleur et de dongle.
      Rien dans cet onglet n'écrit dans l'onduleur.</p></div>
      ${steps.map((st, i) => `<div class="card step"><h2><label><input type="checkbox" class="reset-step" data-i="${i}" ${done[i] ? "checked" : ""}> ${i + 1}. ${esc(st.title)}</label></h2>
        <ul>${st.items.map((it) => `<li>${it}</li>`).join("")}</ul></div>`).join("")}
      <p class="muted">Les cases cochées sont gardées dans ce navigateur, pour reprendre plus tard. <button id="reset-clear" class="delete">Tout décocher</button></p>`;
  }

  // ------------------------------------------------------------------ actions

  async _guard(fn) {
    if (this._busy) return;
    this._busy = true;
    this._render(true);
    try {
      await fn();
    } catch (err) {
      alert("Erreur : " + (err.message || err));
    } finally {
      this._busy = false;
      await this._load();
    }
  }

  _bind() {
    const root = this.shadowRoot;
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
        const label = this._info.settings.find((x) => x.key === b.dataset.key)?.label || entity;
        if (!confirm(`Écrire dans l'onduleur ?\n\n${label}\n${MODE_LABELS[current] || current} → ${MODE_LABELS[value] || value}`)) return;
        this._guard(async () => {
          const res = await this._call(DOMAIN, "set_setting", { config_entry_id: this._info.entry_id, key: b.dataset.key, value }, true);
          if (res && !res.changed) alert("Valeur identique : rien n'a été écrit.");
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
      if (!confirm(`Changer le fuseau horaire de l'onduleur en UTC${minutes >= 0 ? "+" : ""}${minutes / 60} h ?`)) return;
      this._guard(async () => {
        await this._call(DOMAIN, "set_time_zone", { config_entry_id: this._info.entry_id, minutes }, true);
        await this._read("clock", "clock");
      });
    });
    root.getElementById("expert-write")?.addEventListener("click", () => {
      const register = root.getElementById("expert-reg").value;
      const value = Number(root.getElementById("expert-value").value);
      const label = this._extra.battery.expert_registers[register].label;
      if (!value) return alert("Indique une valeur.");
      const word = prompt(`MODE EXPERT\n\n${label} = ${value}\n\nUne sauvegarde est faite avant, la valeur est relue après 5 s et annulée si elle ne correspond pas.\nTape J'AI COMPRIS pour écrire :`);
      if (word === null) return;
      this._guard(async () => {
        const res = await this._call(DOMAIN, "expert_battery_write", { config_entry_id: this._info.entry_id, register, value, confirmation: word }, true);
        alert(res.ok ? "Écrit et relu ✅" : `Relu ${res.readback} au lieu de ${value}${res.undone ? " : écriture annulée." : "."}`);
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
      const text = `${action === "charge" ? "Charger" : "Décharger"} la batterie à ${power} W ${until === "soc" ? `jusqu'à ${value} %` : `pendant ${value} min`} ?`;
      if (!confirm(text)) return;
      this._guard(async () => {
        const res = await this._call(DOMAIN, "force_battery", data, true);
        if (res?.warning) alert("Lancé. ⚠️ " + res.warning);
      });
    });
    root.getElementById("force-stop")?.addEventListener("click", () => {
      if (!confirm("Arrêter la charge / décharge forcée en cours ?")) return;
      this._guard(() => this._call(DOMAIN, "stop_force_battery", { config_entry_id: this._info.entry_id }));
    });
    root.getElementById("feed-apply")?.addEventListener("click", () => {
      const mode = root.getElementById("feed-mode").value;
      const raw = root.getElementById("feed-value").value;
      const data = { config_entry_id: this._info.entry_id, mode };
      if (mode === "watts" || mode === "percent") {
        if (raw === "") return alert("Indique une valeur.");
        data.value = Number(raw);
      }
      const word = prompt(`Limitation d'injection : ${FEED_IN_LABELS[mode]}${data.value !== undefined ? " = " + data.value : ""}\n\nRéglage lié à ton contrat de raccordement. Une sauvegarde est faite avant.\nTape OUI pour confirmer :`);
      if (word === null) return;
      if (word.trim().toUpperCase() !== "OUI") return alert("Non confirmé : rien n'a été écrit.");
      this._guard(() => this._call(DOMAIN, "set_feed_in_limit", data, true));
    });
    root.getElementById("notify-test")?.addEventListener("click", () =>
      this._guard(async () => {
        const res = await this._call(DOMAIN, "test_notification", { config_entry_id: this._info.entry_id }, true);
        alert(`Notification envoyée vers ${res.sent} service(s) sur ${res.targets.length}.`);
      })
    );
    root.getElementById("export")?.addEventListener("click", () =>
      this._guard(async () => {
        const data = await this._call(DOMAIN, "export_backups", { config_entry_id: this._info.entry_id }, true);
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `onduleur-sauvegardes-${new Date().toISOString().slice(0, 10)}.json`;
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
          throw new Error("Fichier illisible (JSON attendu).");
        }
        const res = await this._call(DOMAIN, "import_backups", { config_entry_id: this._info.entry_id, data }, true);
        alert(`${res.added} sauvegarde(s) ajoutée(s), ${res.skipped} déjà présente(s)${res.errors.length ? ", " + res.errors.length + " refusée(s) : " + res.errors.join(" ; ") : ""}.`);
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
      if (!confirm(`Remplacer les périodes TOU par :\n\n${periods}\n\n(une sauvegarde est faite avant)`)) return;
      this._guard(() => this._call(DOMAIN, "set_tou_periods", { config_entry_id: this._info.entry_id, periods }));
    });
    root.getElementById("backup")?.addEventListener("click", () => {
      const label = prompt("Nom de la sauvegarde (facultatif) :", "");
      if (label === null) return;
      this._guard(() => this._call(DOMAIN, "backup", { config_entry_id: this._info.entry_id, label }, true));
    });
    root.querySelectorAll("button.restore").forEach((b) =>
      b.addEventListener("click", () =>
        this._guard(async () => {
          const plan = await this._call(DOMAIN, "restore", { config_entry_id: this._info.entry_id, backup_id: b.dataset.id, dry_run: true }, true);
          const lines = plan.planned.map((p) => `• ${p.label} : ${p.from} → ${p.to}`);
          if (plan.tou_planned) lines.push(`• Périodes TOU : ${plan.tou_planned.join(", ")}`);
          if (!lines.length) {
            alert("Rien à restaurer : l'onduleur est déjà conforme à cette sauvegarde.");
            return;
          }
          if (!confirm(`Restaurer ces réglages ?\n\n${lines.join("\n")}\n\nDurée : environ 30 secondes.`)) return;
          const res = await this._call(DOMAIN, "restore", { config_entry_id: this._info.entry_id, backup_id: b.dataset.id }, true);
          alert(res.not_applied.length ? `Terminé, mais ${res.not_applied.length} réglage(s) diffèrent encore. Voir la notification.` : "Restauration terminée et vérifiée ✅");
        })
      )
    );
    root.querySelectorAll("button.delete").forEach((b) =>
      b.addEventListener("click", () => {
        if (!confirm("Supprimer cette sauvegarde ?")) return;
        this._guard(() => this._call(DOMAIN, "delete_backup", { config_entry_id: this._info.entry_id, backup_id: b.dataset.id }));
      })
    );
  }

  _render(force = false) {
    if (!this._hass) return;
    this._lastRender = Date.now();
    let body;
    if (this._error) body = `<div class="card"><p class="warn">${esc(this._error)}</p></div>`;
    else if (!this._info) body = `<div class="card"><p>Chargement…</p></div>`;
    else body = this[`_${this._tab}`]();
    this.shadowRoot.innerHTML = `
      <style>
        :host { display:block; padding:16px; color:var(--primary-text-color); background:var(--primary-background-color); min-height:100vh; box-sizing:border-box; font-family:var(--paper-font-body1_-_font-family, Roboto, sans-serif); }
        h1 { font-size:22px; margin:0 0 12px; }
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
        button.delete { background:var(--error-color); }
        .warn { color:var(--warning-color, #c77700); }
        .muted { color:var(--secondary-text-color); font-size:13px; }
        .busy { position:fixed; top:12px; right:16px; background:var(--primary-color); color:#fff; padding:6px 12px; border-radius:16px; }
      </style>
      <h1>☀️ Onduleur Huawei</h1>
      <nav>${TABS.map(([k, l]) => `<button data-tab="${k}" class="${k === this._tab ? "on" : ""}">${l}</button>`).join("")}</nav>
      ${this._busy ? '<div class="busy">Écriture en cours…</div>' : ""}
      ${body}`;
    this._bind();
  }
}

customElements.define("huawei-solar-console-panel", HuaweiSolarConsolePanel);
