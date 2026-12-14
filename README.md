# Huawei Solar Console

*Français ci-dessous · English below*

> **Statut : expérimental (v0.2).** v0.1 utilisée sur un vrai SUN2000-6KTL-L1 + LUNA2000 ; les nouveautés v0.2 sont testées avec des données simulées.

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
- **Onglet « Compte installateur »** : la procédure pas à pas pour reprendre la main quand l'installateur a disparu (sauvegardes, ticket Huawei, dissociation, réinitialisation du dongle, remise en service, vérifications), avec cases à cocher.

Volontairement **non modifiables** : arrêt/démarrage de l'onduleur, bascule hors réseau, code réseau, mise à jour du firmware.

### Prévu

- v0.3 : lecture des modules et packs batterie, historique des alarmes, heure de l'onduleur (écart et fuseau), assistant d'ajout de batterie en mode expert (désactivé par défaut, liste blanche de registres, sauvegarde et relecture).
- Recherche d'un nouvel optimiseur (service `search_optimizers` réservé : la commande n'est pas documentée par Huawei).

## Prérequis

- Home Assistant 2026.8 ou plus récent.
- L'intégration Huawei Solar configurée, **avec l'accès installateur** (écriture des paramètres).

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

## ⚠️ Avertissement

Ce projet écrit des paramètres dans ton onduleur. Garde l'application SUN2000 installée comme roue de secours. Utilisation à tes risques ; aucun lien avec Huawei.

---

## English

A SUN2000-app-like console for Huawei SUN2000 inverters and LUNA2000 batteries, built **on top of the [Huawei Solar](https://github.com/wlcrs/huawei_solar) integration** (no second Modbus connection).
Sidebar panel, dated settings backups, verified restore, TOU editor with validation, alarm and optimizer sensors, an `huawei_solar_console_alarm` event, forced charge/discharge with guard rails, bound-checked settings writes, ready-made notifications, a change journal (who changed what), backup export/import, grid feed-in limitation, and a step-by-step guide to take back an inverter whose installer is gone. Requires Home Assistant 2026.8+ and Huawei Solar with installer access. Install as a HACS custom repository (category *Integration*). Use at your own risk; not affiliated with Huawei.
