"""Tiny translation helper for messages built in Python (errors, notes, journal).

The French text is the key: code stays readable for the French-speaking author,
and each entry of EN gives the English version. Placeholders use str.format.
Languages other than French fall back to English. To add a language, add a
dictionary like EN and a branch in ``tr``. Entity names, services and the
configuration screens are translated by Home Assistant itself (translations/).
"""

from __future__ import annotations


def lang_of(language: str | None) -> str:
    """'fr' for any French locale, otherwise 'en'."""
    return "fr" if (language or "").lower().startswith("fr") else "en"


def tr(lang: str, text: str, **values: object) -> str:
    """Translate ``text`` (French) into ``lang`` and fill its placeholders."""
    template = text if lang == "fr" else EN.get(text, text)
    return template.format(**values) if values else template


EN: dict[str, str] = {
    # logic.py — checks
    "{value} est sous le minimum autorisé ({minimum}).": "{value} is below the allowed minimum ({minimum}).",
    "{value} dépasse le maximum autorisé ({maximum}).": "{value} is above the allowed maximum ({maximum}).",
    "Action inconnue (charge ou discharge).": "Unknown action (charge or discharge).",
    "Indique soit un SOC cible, soit une durée (pas les deux).": "Give either a target SOC or a duration (not both).",
    "La puissance doit être positive.": "Power must be positive.",
    "{power} W dépasse la puissance maximale réglée ({max_power} W).": "{power} W is above the configured maximum power ({max_power} W).",
    "La durée doit être comprise entre 1 et 1440 minutes.": "Duration must be between 1 and 1440 minutes.",
    "Le SOC cible doit être compris entre 0 et 100 %.": "Target SOC must be between 0 and 100 %.",
    "Le SOC cible ({target} %) est sous le SOC de fin de décharge ({cutoff} %) : l'onduleur s'arrêterait avant.":
        "Target SOC ({target} %) is below the end-of-discharge SOC ({cutoff} %): the inverter would stop first.",
    "Mode inconnu (unlimited, zero, watts ou percent).": "Unknown mode (unlimited, zero, watts or percent).",
    "Indique une puissance positive en W.": "Give a positive power in W.",
    "{value} W dépasse la puissance nominale de l'onduleur ({rated} W).": "{value} W is above the inverter rated power ({rated} W).",
    "Indique un pourcentage entre 0 et 100.": "Give a percentage between 0 and 100.",
    "Format de sauvegarde inconnu.": "Unknown backup format.",
    "Réglages illisibles.": "Unreadable settings.",
    "Réglages inconnus : {keys}": "Unknown settings: {keys}",
    "Périodes TOU invalides.": "Invalid TOU periods.",
    "« {value} » n'est pas une option valable ({options}).": "\"{value}\" is not a valid option ({options}).",
    # logic.py — journal sources
    "Console": "Console",
    "Console ({user})": "Console ({user})",
    "Hors Home Assistant (FusionSolar, app SUN2000, onduleur)": "Outside Home Assistant (FusionSolar, SUN2000 app, inverter)",
    "Automatisation « {name} »": "Automation \"{name}\"",
    "Script « {name} »": "Script \"{name}\"",
    "{user} (interface Home Assistant)": "{user} (Home Assistant UI)",
    "Home Assistant": "Home Assistant",
    # logic.py — battery
    "Aucune batterie déclarée sur l'emplacement 1.": "No battery declared in slot 1.",
    "Batterie 1 complète (3 modules sur un module de puissance) : pour plus de capacité, il faut une 2e batterie (emplacement 2).":
        "Battery 1 is full (3 modules on one power module): more capacity needs a 2nd battery (slot 2).",
    "Batterie 1 : {count} module(s) sur 3 possibles. Un module de batterie peut encore être ajouté sur cette tour.":
        "Battery 1: {count} module(s) out of 3. Another battery module can still be added to this tower.",
    "Emplacement 2 libre : une 2e batterie LUNA2000 peut y être déclarée.": "Slot 2 is free: a 2nd LUNA2000 battery can be declared there.",
    "Batterie {unit} : modèle (2 = LUNA2000)": "Battery {unit}: model (2 = LUNA2000)",
    "Batterie {unit} : numéro": "Battery {unit}: number",
    "Batterie {unit}, module {pack} : numéro": "Battery {unit}, module {pack}: number",
    "Registre non autorisé : seuls les registres de déclaration de batterie sont modifiables.":
        "Register not allowed: only the battery declaration registers can be written.",
    "{label} : valeur hors plage ({minimum} à {maximum}).": "{label}: value out of range ({minimum} to {maximum}).",
    "Retirer une batterie n'est pas proposé ici : utilise l'app SUN2000.": "Removing a battery is not offered here: use the SUN2000 app.",
    "Valeur actuelle illisible : relis la batterie avant d'écrire.": "Current value unreadable: read the battery again before writing.",
    "{label} est déjà renseigné ({current}) : la console ne modifie pas une batterie en place.":
        "{label} is already set ({current}): the console never changes a battery in place.",
    "Seules les batteries Huawei LUNA2000 (valeur 2) sont prises en charge.": "Only Huawei LUNA2000 batteries (value 2) are supported.",
    "Déclare d'abord le modèle de la batterie {unit}.": "Declare the model of battery {unit} first.",
    "Déclare d'abord le numéro de la batterie {unit}.": "Declare the number of battery {unit} first.",
    "Le décalage doit être entre -720 et 840 minutes (UTC-12 à UTC+14).": "The offset must be between -720 and 840 minutes (UTC-12 to UTC+14).",
    "Le décalage doit être un multiple de 15 minutes.": "The offset must be a multiple of 15 minutes.",
    # device_access.py
    "Huawei Solar n'est pas chargée.": "Huawei Solar is not loaded.",
    "Connexion de Huawei Solar introuvable (version de l'intégration non prise en charge ?).":
        "Huawei Solar connection not found (unsupported integration version?).",
    "L'onduleur n'a pas fourni son historique d'alarmes : {error}": "The inverter did not return its alarm history: {error}",
    "Alarme {id}": "Alarm {id}",
    "Registre non autorisé.": "Register not allowed.",
    "La définition de ce registre a changé dans la bibliothèque huawei-solar : écriture annulée.":
        "This register's definition changed in the huawei-solar library: write cancelled.",
    "Version de huawei-solar non prise en charge pour l'écriture experte.": "huawei-solar version not supported for expert writes.",
    # console.py
    "Aucune sauvegarde n'existe encore.": "No backup exists yet.",
    "Sauvegarde introuvable : {id}": "Backup not found: {id}",
    "L'onduleur ne répond pas : aucun réglage n'est lisible, sauvegarde annulée.": "The inverter does not answer: no setting is readable, backup cancelled.",
    "Aucune période TOU fournie.": "No TOU period given.",
    "Périodes au mauvais format (attendu HH:MM-HH:MM/1234567/+ ou -) : {bad}": "Badly formatted periods (expected HH:MM-HH:MM/1234567/+ or -): {bad}",
    "Appareil « Batteries » introuvable dans Huawei Solar.": "\"Batteries\" device not found in Huawei Solar.",
    "Onduleur introuvable dans Huawei Solar.": "Inverter not found in Huawei Solar.",
    "Avant modification des périodes TOU": "Before changing TOU periods",
    "Une restauration est déjà en cours.": "A restore is already running.",
    "Automatique avant restauration de {id}": "Automatic, before restoring {id}",
    "Sauvegarde du {date} (UTC) restaurée.": "Backup from {date} (UTC) restored.",
    "Écrit : {items}.": "Written: {items}.",
    "Périodes TOU": "TOU periods",
    "⚠️ Échec : {items}.": "⚠️ Failed: {items}.",
    "⚠️ Toujours différent après relecture : {items}.": "⚠️ Still different after read-back: {items}.",
    "{label} ({current} au lieu de {saved})": "{label} ({current} instead of {saved})",
    "✅ Relecture de l'onduleur conforme à la sauvegarde.": "✅ Inverter read-back matches the backup.",
    "La gestion automatique ({entity}) a été mise en pause : réactive-la quand tu veux.": "Automatic control ({entity}) was paused: turn it back on when you like.",
    "Onduleur – restauration": "Inverter – restore",
    "Réglage inconnu : {key}": "Unknown setting: {key}",
    "{label} : entité indisponible, rien n'a été écrit.": "{label}: entity unavailable, nothing was written.",
    "{label} : nombre attendu.": "{label}: a number is expected.",
    "{label} : {error}": "{label}: {error}",
    "La gestion automatique est active : elle peut arrêter ou remplacer cette commande au prochain changement d'heures creuses / pleines.":
        "Automatic control is on: it may stop or replace this command at the next off-peak / peak change.",
    "Charge forcée à {power} W jusqu'à {soc} %": "Forced charge at {power} W up to {soc} %",
    "Charge forcée à {power} W pendant {minutes} min": "Forced charge at {power} W for {minutes} min",
    "Décharge forcée à {power} W jusqu'à {soc} %": "Forced discharge at {power} W down to {soc} %",
    "Décharge forcée à {power} W pendant {minutes} min": "Forced discharge at {power} W for {minutes} min",
    "Arrêt de la charge / décharge forcée": "Forced charge / discharge stopped",
    "Avant changement de la limitation d'injection": "Before changing the grid feed-in limit",
    "illimitée": "unlimited",
    "zéro injection": "zero export",
    "Limitation d'injection : {text}": "Grid feed-in limit: {text}",
    "Ce fichier n'est pas un export de Huawei Solar Console.": "This file is not a Huawei Solar Console export.",
    "Le fichier ne contient aucune sauvegarde.": "The file contains no backup.",
    "[autre onduleur {serial}] {label}": "[other inverter {serial}] {label}",
    "Import de {count} sauvegarde(s)": "Imported {count} backup(s)",
    "Onduleur : réglage changé hors Home Assistant": "Inverter: setting changed outside Home Assistant",
    "{label} : {before} → {after}. Vérifie FusionSolar ou l'app SUN2000.": "{label}: {before} → {after}. Check FusionSolar or the SUN2000 app.",
    "⚠️ Alarme onduleur": "⚠️ Inverter alarm",
    "⚠️ Optimiseurs hors ligne": "⚠️ Optimizers offline",
    "{missing} optimiseur(s) sur {known} ne répondent plus depuis {minutes} min alors que les panneaux produisent.":
        "{missing} optimizer(s) out of {known} have not answered for {minutes} min while the panels produce.",
    "Onduleur : test": "Inverter: test",
    "Les notifications de la console fonctionnent ✅": "Console notifications work ✅",
    "L'onduleur a refusé le changement de fuseau horaire.": "The inverter refused the time zone change.",
    "Fuseau horaire de l'onduleur : {before} → {after} min": "Inverter time zone: {before} → {after} min",
    "Mode expert désactivé : Paramètres › Appareils et services › Huawei Solar Console › Configurer.":
        "Expert mode is off: Settings › Devices & services › Huawei Solar Console › Configure.",
    "Confirmation manquante : tape « {word} ».": "Confirmation missing: type \"{word}\".",
    "Avant écriture experte : {label}": "Before expert write: {label}",
    "L'onduleur n'a pas confirmé l'écriture.": "The inverter did not confirm the write.",
    "Écriture experte {label} : {before} → {value}": "Expert write {label}: {before} → {value}",
    " ; relu {readback}, annulée": "; read back {readback}, undone",
    " ; relu {readback}": "; read back {readback}",
    "Vérifie l'onglet Batterie, puis la production et la charge dans les heures qui viennent.":
        "Check the Battery tab, then production and charging over the next hours.",
    "Onduleur – mode expert": "Inverter – expert mode",
    # __init__.py
    "Aucun service de notification choisi : Paramètres > Appareils et services > Huawei Solar Console > Configurer.":
        "No notify service chosen: Settings > Devices & services > Huawei Solar Console > Configure.",
    "Pas encore disponible : la commande de recherche d'optimiseurs n'est pas documentée par Huawei. Elle sera ajoutée après capture du trafic de l'app SUN2000.":
        "Not available yet: Huawei does not document the optimizer search command. It will come after capturing the SUN2000 app traffic.",
    "Aucune console onduleur chargée.": "No inverter console loaded.",
    "Plusieurs onduleurs : précise config_entry_id.": "Several inverters: give config_entry_id.",
    # analysis.py / insights.py — v0.4
    "Trop peu de soleil sur la période pour comparer les panneaux.": "Too little sun over the period to compare the panels.",
    "Pas encore assez d'historique : seuls les panneaux très en dessous des autres sont signalés.":
        "Not enough history yet: only panels far below the others are flagged.",
    "Nettement plus bas que d'habitude par rapport aux autres : vérifier salissure, nouvelle ombre, connecteurs ou optimiseur.":
        "Much lower than usual compared with the others: check for dirt, new shade, connectors or the optimizer.",
    "Un peu plus bas que d'habitude : à surveiller (feuilles, fientes, neige ?).":
        "A bit lower than usual: keep an eye on it (leaves, bird droppings, snow?).",
    "Écart de charge entre modules : {value} points.": "Charge difference between modules: {value} points.",
    "Écart de température entre modules : {value} °C.": "Temperature difference between modules: {value} °C.",
    "Un module a beaucoup moins travaillé que les autres ({value} %).": "One module worked much less than the others ({value} %).",
    "Heures creuses au mauvais format : « {part} » (attendu HH:MM-HH:MM, séparées par des virgules).":
        "Off-peak hours in the wrong format: \"{part}\" (expected HH:MM-HH:MM, separated by commas).",
    "{serial} : {ratio} % des autres (d'habitude {usual} %).": "{serial}: {ratio} % of the others (usually {usual} %).",
    "🔎 Panneau à vérifier": "🔎 Panel to check",
    "Diagnostic : {count} panneau(x) en baisse": "Diagnosis: {count} panel(s) dropping",
    "Aucune batterie déclarée : rien à suivre.": "No battery declared: nothing to follow.",
    "Mois au format AAAA-MM attendu.": "Month expected as YYYY-MM.",
    "Le tableau Énergie de Home Assistant n'a pas de compteur réseau : ajoute-le dans Paramètres › Tableaux de bord › Énergie.":
        "Home Assistant's Energy dashboard has no grid meter: add it in Settings › Dashboards › Energy.",
    "Réglage non simulable : {keys}": "Setting that cannot be simulated: {keys}",
    "Pas assez d'historique dans le tableau Énergie pour simuler (il faut quelques jours).":
        "Not enough Energy dashboard history to simulate (a few days are needed).",
    "Heures creuses non renseignées dans les options : la charge depuis le réseau n'est pas simulée.":
        "No off-peak hours in the options: grid charging is not simulated.",
    "Avant réglages du simulateur": "Before simulator settings",
    "Simulateur : {count} réglage(s) appliqué(s)": "Simulator: {count} setting(s) applied",
    "Le mode absence est déjà actif.": "Holiday mode is already on.",
    "La date de retour doit être dans le futur.": "The return date must be in the future.",
    "Réglage « Charge depuis le réseau » introuvable : mode absence impossible.":
        "\"Charge from grid\" setting not found: holiday mode is not possible.",
    "Réserve trop haute : l'onduleur accepte au plus {max} %.": "Reserve too high: the inverter accepts at most {max} %.",
    "Avant le mode absence": "Before holiday mode",
    "Mode absence activé (retour : {until})": "Holiday mode on (return: {until})",
    "Le mode absence n'est pas actif.": "Holiday mode is not on.",
    "⚠️ Fin du mode absence": "⚠️ End of holiday mode",
    "Restauration impossible : {error}. Restaure la sauvegarde à la main.": "Restore failed: {error}. Restore the backup by hand.",
    "Mode absence terminé, réglages restaurés": "Holiday mode ended, settings restored",
    "🏠 Mode absence terminé": "🏠 Holiday mode ended",
    "Réglages d'avant le départ restaurés ({count} écrit(s)).": "Settings from before leaving restored ({count} written).",
    "Accès en écriture (identifiant installateur dans Huawei Solar, option « réglages de l'onduleur » activée)":
        "Write access (installer login in Huawei Solar, \"inverter settings\" option on)",
    "Batterie détectée": "Battery detected",
    "Optimiseurs détectés ({count})": "Optimizers detected ({count})",
    "Première sauvegarde des réglages": "First settings backup",
    "Téléphone(s) pour les alertes (options de la console)": "Phone(s) for alerts (console options)",
    "Interrupteur de pause de ton automatisation (facultatif)": "Pause switch of your automation (optional)",
    "Tableau Énergie de HA avec réseau et solaire (bilan, simulateur)": "HA Energy dashboard with grid and solar (report, simulator)",
    "Heures creuses dans les options (facultatif)": "Off-peak hours in the options (optional)",
    "Premier relevé de santé batterie": "First battery health record",
    "Décharge max à 0 W en ce moment (sans doute une automatisation pendant les heures creuses) : simulée à {max} W.":
        "Maximum discharge is 0 W right now (probably an automation during off-peak hours): simulated at {max} W.",
    "Onduleur": "Inverter",
}
