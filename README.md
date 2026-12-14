# Huawei Solar Console

*Français ci-dessous · English below*

> **Statut : expérimental (v0.4).** v0.3 utilisée sur un vrai SUN2000-6KTL-L1 + LUNA2000 (15 optimiseurs) ; les nouveautés v0.4 sont testées avec des données simulées. Le mode expert n'a pas encore été essayé sur un vrai onduleur.

Une console « façon app SUN2000 » dans Home Assistant pour les onduleurs Huawei SUN2000 et les batteries LUNA2000.
Elle **s'appuie sur l'intégration [Huawei Solar](https://github.com/wlcrs/huawei_solar)** et n'ouvre aucune connexion Modbus en plus : l'onduleur n'en accepte qu'une.

## Ce qu'elle fait

- **Panneau « Onduleur »** dans la barre latérale (administrateurs) : identité et firmwares, réglages batterie et puissances, modes et périodes TOU, tableau des optimiseurs, alarmes, sauvegardes.
- **Sauvegarde des réglages** (jusqu'à 30, datées, dans le stockage de Home Assistant).
- **Restauration** : montre d'abord ce qui va changer, fait une sauvegarde automatique, met en pause ton automatisation de pilotage si tu l'as indiquée, n'écrit que les réglages différents (le mode en dernier), puis relit l'onduleur et signale ce qui n'a pas pris.
- **Périodes TOU** : vérification du format, sauvegarde, puis écriture.
- **Capteurs** : alarmes actives (onduleur + optimiseurs), optimiseurs, dernière sauvegarde, écarts avec la dernière sauvegarde.
- **Événement** `huawei_solar_console_alarm` à chaque nouvelle alarme, pour tes automatisations.

Nouveautés v0.2 :

- **Charge / décharge forcée** depuis le panneau, jusqu'à un SOC ou pendant une durée. Garde-fous : puissance ≤ puissance max réglée, pas de décharge sous le SOC de fin de décharge, avertissement si ta gestion automatique risque d'annuler la commande.
- **Réglages vérifiés avant écriture** : chaque valeur est comparée aux limites annoncées par l'onduleur (service `set_setting`).
- **Notifications prêtes à l'emploi** (options de l'intégration) : nouvelle alarme, optimiseurs hors ligne plus de 30 min en plein jour, et en option un réglage changé hors Home Assistant (FusionSolar, app SUN2000). Bouton de test.
- **Journal des changements** : chaque réglage modifié est noté avec avant/après et son origine (console, personne, automatisation, ou hors Home Assistant). 300 entrées gardées.
- **Export / import des sauvegardes** en fichier JSON (l'import n'écrit rien dans l'onduleur).
- **Limitation d'injection** (illimitée, zéro, W, %) avec sauvegarde avant et confirmation à taper.
- **Onglet « Mot de passe onduleur »** : la procédure officielle Huawei pour réinitialiser le mot de passe de connexion à l'onduleur (coupures AC/DC/batterie en moins de 3 min, puis 10 min pour changer le mot de passe dans l'app), sans perdre la centrale FusionSolar ni son historique, avec cases à cocher et vérifications après coup.

Nouveautés v0.3 (lectures faites à la demande, par la connexion de Huawei Solar) :

- **Onglet « Modules batterie »** : chaque batterie (tour) et chaque module, avec n° de série, firmware, état, SOC, santé, températures, totaux, et une synthèse (tour pleine, emplacement libre…).
- **Assistant d'ajout de batterie** : étapes (compatibilité, installation par un électricien, mise à jour, relecture) puis, en **mode expert** désactivé par défaut, déclaration d'une batterie ou d'un module. Garde-fous : seuls les emplacements **vides** peuvent être remplis (jamais de modification ni de retrait d'une batterie en place), ordre imposé (modèle, numéro, modules), confirmation à taper, sauvegarde avant, relecture après 5 s et annulation automatique si la relecture ne correspond pas.
- **Historique des alarmes** enregistré dans l'onduleur (30 jours ou 1 an), avec le nom des alarmes.
- **Heure de l'onduleur** : écart avec Home Assistant et fuseau horaire, réglable (le fuseau seulement).
- **Français et anglais** : le panneau suit la langue du profil Home Assistant, les messages celle du serveur ; toute autre langue s'affiche en anglais. Pour ajouter une langue : un dictionnaire dans `www/huawei-solar-console-panel.js` et dans `i18n.py`, plus un fichier `translations/<langue>.json`.

Nouveautés v0.4 :

- **Diagnostic des panneaux** (onglet Optimiseurs) : chaque optimiseur est comparé aux autres sur 7 jours, puis à sa place habituelle sur les 4 semaines d'avant. Un panneau toujours à l'ombre reste « normal » ; un panneau qui baisse (salissure, nouvelle ombre, connecteur, optimiseur) est signalé. Vérification chaque soir à 20 h 30, notification au plus une fois par semaine et par panneau.
- **Santé de la batterie dans le temps** : un relevé par jour (SOH, cycles complets équivalents, écarts de charge, de température et d'usure entre modules), gardé deux ans, avec courbes et alertes.
- **Bilan du mois** : production, consommation, achats (part en heures creuses), injection, autoconsommation, autonomie, coût et économies, d'après les compteurs et les prix du **tableau Énergie** de Home Assistant. Texte à copier pour le partager.
- **Mode absence / vacances** : sauvegarde, pause de ta gestion automatique, arrêt de la charge forcée et de la charge depuis le réseau, réserve de batterie facultative ; tout est remis et vérifié à 6 h le jour du retour (ou avec un bouton).
- **Simulateur** : compare tes réglages actuels et une proposition sur une journée type des 14 derniers jours (achats en heures creuses / pleines, injection, SOC, coût), puis applique la proposition si tu le veux (sauvegarde avant).
- **Assistant de démarrage** et **détection du modèle** : liste de ce qui est prêt ou à faire, et les onglets qui ne s'appliquent pas (pas de batterie, pas d'optimiseurs) sont masqués.
- Nouvelle option : **heures creuses** (ex. `00:56-06:56, 14:56-16:56`) pour le bilan et le simulateur.

Volontairement **non modifiables** : arrêt/démarrage de l'onduleur, bascule hors réseau, code réseau, mise à jour du firmware.

### Prévu

- Recherche d'un nouvel optimiseur (service `search_optimizers` réservé : la commande n'est pas documentée par Huawei).

## Prérequis

- Home Assistant 2026.8 ou plus récent.
- L'intégration Huawei Solar configurée, **avec l'accès installateur** (écriture des paramètres).
- Pour le bilan et le simulateur : le **tableau Énergie** de Home Assistant avec le réseau et le solaire (et la batterie).

## Installation

1. HACS → ⋮ → Dépôts personnalisés → `https://github.com/narmod/huawei-solar-console`, catégorie *Intégration*.
2. Installer « Huawei Solar Console », redémarrer Home Assistant.
3. Paramètres → Appareils et services → Ajouter → *Huawei Solar Console*. Choisir l'onduleur et, si tu en as une, l'entité qui active ton pilotage automatique de batterie.

## Services

| Service | Rôle |
|---|---|
| `huawei_solar_console.backup` | Sauvegarder les réglages (champ `label` facultatif) |
| `huawei_solar_console.restore` | Restaurer (`backup_id`, la plus récente si vide ; `dry_run` pour simuler) |
| `huawei_solar_console.list_backups` | Lister les sauvegardes et leurs écarts |
| `huawei_solar_console.delete_backup` | Supprimer une sauvegarde |
| `huawei_solar_console.set_tou_periods` | Écrire des périodes TOU (une par ligne, `HH:MM-HH:MM/1234567/+`) |
| `huawei_solar_console.set_setting` | Écrire un réglage (`key`, `value`) après vérification des limites |
| `huawei_solar_console.force_battery` | Charge/décharge forcée (`action`, `power`, `target_soc` **ou** `duration`) |
| `huawei_solar_console.stop_force_battery` | Arrêter la charge/décharge forcée |
| `huawei_solar_console.set_feed_in_limit` | Limitation d'injection (`mode` : unlimited, zero, watts, percent ; `value`) |
| `huawei_solar_console.export_backups` / `import_backups` | Export / import des sauvegardes |
| `huawei_solar_console.test_notification` | Envoyer une notification de test |
| `huawei_solar_console.set_time_zone` | Fuseau horaire de l'onduleur (`minutes`, ex. 60) |
| `huawei_solar_console.expert_battery_write` | Mode expert : déclarer une batterie ou un module dans un emplacement vide |
| `huawei_solar_console.start_holiday` / `stop_holiday` | Mode absence (`until` = date de retour, `reserve_soc` facultatif) |
| `huawei_solar_console.battery_snapshot` | Relever la santé de la batterie maintenant |
| `huawei_solar_console.monthly_report` | Bilan d'un mois (`month` = AAAA-MM) |

## ⚠️ Avertissement

Ce projet écrit des paramètres dans ton onduleur. Garde l'application SUN2000 installée comme roue de secours. Utilisation à tes risques ; aucun lien avec Huawei.

---

## English

A SUN2000-app-like console for Huawei SUN2000 inverters and LUNA2000 batteries, built **on top of the [Huawei Solar](https://github.com/wlcrs/huawei_solar) integration** (no second Modbus connection).
Sidebar panel, dated settings backups, verified restore, TOU editor with validation, alarm and optimizer sensors, an `huawei_solar_console_alarm` event, forced charge/discharge with guard rails, bound-checked settings writes, ready-made notifications, a change journal (who changed what), backup export/import, grid feed-in limitation, Huawei's official inverter password reset procedure (keeps the FusionSolar plant and history), battery units/packs details, inverter alarm history, inverter clock and time zone, an expert-mode (off by default) battery declaration wizard that only fills empty slots, with read-back and automatic undo, and (v0.4) a panel diagnosis that compares each optimizer with the others and with its usual place, battery health tracking (SOH, cycles, pack spreads), a monthly report from the Energy dashboard, a one-click holiday mode with automatic return, a settings simulator on a typical recent day, a setup assistant and model detection that hides tabs that do not apply. Requires Home Assistant 2026.8+ and Huawei Solar with installer access. The panel and messages are available in English and French (English for any other language). Install as a HACS custom repository (category *Integration*). Use at your own risk; not affiliated with Huawei.
