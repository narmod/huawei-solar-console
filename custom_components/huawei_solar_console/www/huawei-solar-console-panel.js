// Huawei Solar Console – sidebar panel (no build step, plain web component).
const DOMAIN = "huawei_solar_console";

const TABS = [
  ["identity", "Identité"],
  ["battery", "Batterie & puissances"],
  ["modes", "Modes & TOU"],
  ["optimizers", "Optimiseurs"],
  ["alarms", "Alarmes"],
  ["backups", "Sauvegardes"],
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
      <p class="muted">Huawei Solar Console · lecture et écriture via l'intégration Huawei Solar (une seule connexion Modbus).</p>`;
  }

  _control(setting) {
    const s = this._state(setting.entity_id);
    if (!s) return this._row(setting.label, "indisponible");
    const id = esc(setting.entity_id);
    let input;
    if (setting.domain === "number") {
      const a = s.attributes;
      input = `<input type="number" data-entity="${id}" data-domain="number" min="${a.min}" max="${a.max}" step="${a.step}" value="${esc(s.state)}"> ${esc(a.unit_of_measurement || "")}`;
    } else if (setting.domain === "select") {
      input = `<select data-entity="${id}" data-domain="select">${(s.attributes.options || [])
        .map((o) => `<option value="${esc(o)}" ${o === s.state ? "selected" : ""}>${esc(MODE_LABELS[o] || o)}</option>`)
        .join("")}</select>`;
    } else {
      input = `<select data-entity="${id}" data-domain="switch"><option value="on" ${s.state === "on" ? "selected" : ""}>Activé</option><option value="off" ${s.state === "off" ? "selected" : ""}>Désactivé</option></select>`;
    }
    return `<tr><th>${esc(setting.label)}</th><td>${input} <button class="apply" data-entity="${id}">Appliquer</button></td></tr>`;
  }

  _battery() {
    const keys = ["charge_from_grid", "ess_low_power", "charging_cutoff_soc", "discharging_cutoff_soc", "grid_charge_cutoff_soc",
      "peak_shaving_soc", "max_charging_power", "grid_charging_power", "max_discharging_power", "active_power_derating"];
    const settings = this._info.settings.filter((s) => keys.includes(s.key));
    const stop = this._info.display.stop_forcible_charge;
    return `${this._autoWarning()}
      <div class="card"><h2>Réglages batterie et puissances</h2><table>${settings.map((s) => this._control(s)).join("")}</table>
      ${stop ? `<p><button id="stop-forcible">Arrêter la charge forcée</button></p>` : ""}
      <p class="muted">Chaque écriture demande une confirmation. Pense à sauvegarder avant une série de changements.</p></div>`;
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
        <p><button id="tou-apply">Vérifier, sauvegarder et appliquer</button></p></div>`;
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
      <p class="muted">Chaque nouvelle alarme déclenche l'événement huawei_solar_console_alarm, utilisable dans une automatisation de notification.</p></div>`;
  }

  _backups() {
    const list = this._info.backups;
    const rows = list
      .map((b) => `<tr><td>${esc(new Date(b.created).toLocaleString("fr-FR"))}</td><td>${esc(b.label)}</td><td>${b.differences}</td>
        <td><button class="restore" data-id="${esc(b.id)}">Restaurer</button> <button class="delete" data-id="${esc(b.id)}">Supprimer</button></td></tr>`)
      .join("");
    return `<div class="card"><h2>Sauvegardes des réglages</h2>
      <p><button id="backup">Sauvegarder maintenant</button></p>
      ${list.length ? `<table class="grid"><tr><th>Date</th><th>Nom</th><th>Écarts</th><th></th></tr>${rows}</table>` : "<p>Aucune sauvegarde pour l'instant.</p>"}
      <p class="muted">La restauration montre d'abord ce qui va changer, fait une sauvegarde automatique, met en pause la gestion automatique si elle est configurée, puis relit l'onduleur.</p></div>`;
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
        const field = root.querySelector(`[data-entity="${b.dataset.entity}"]:not(button)`);
        const entity = b.dataset.entity;
        const value = field.value;
        const current = this._state(entity)?.state;
        if (!confirm(`Écrire dans l'onduleur ?\n\n${this._state(entity)?.attributes.friendly_name || entity}\n${current} → ${value}`)) return;
        this._guard(async () => {
          if (field.dataset.domain === "number") await this._call("number", "set_value", { entity_id: entity, value: Number(value) });
          else if (field.dataset.domain === "select") await this._call("select", "select_option", { entity_id: entity, option: value });
          else await this._call("switch", value === "on" ? "turn_on" : "turn_off", { entity_id: entity });
        });
      })
    );
    root.getElementById("stop-forcible")?.addEventListener("click", () => {
      if (!confirm("Arrêter la charge forcée en cours ?")) return;
      this._guard(() => this._call("button", "press", { entity_id: this._info.display.stop_forcible_charge }));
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
