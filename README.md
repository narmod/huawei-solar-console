# Huawei Solar Console

*Français ci-dessous · English below*

> **Statut : expérimental (v0.1).** Testé avec des données simulées, pas encore sur un vrai onduleur.

Une console « façon app SUN2000 » dans Home Assistant pour les onduleurs Huawei SUN2000 et les batteries LUNA2000.
Elle **s'appuie sur l'intégration [Huawei Solar](https://github.com/wlcrs/huawei_solar)** et n'ouvre aucune connexion Modbus en plus : l'onduleur n'en accepte qu'une.

## Ce qu'elle fait (v0.1)

- **Panneau « Onduleur »** dans la barre latérale (administrateurs) : identité et firmwares, réglages batterie et puissances, modes et périodes TOU, tableau des optimiseurs, alarmes, sauvegardes.
- **Sauvegarde des réglages** (jusqu'à 30, datées, dans le stockage de Home Assistant).
- **Restauration** : montre d'abord ce qui va changer, fait une sauvegarde automatique, met en pause ton automatisation de pilotage si tu l'as indiquée, n'écrit que les réglages différents (le mode en dernier), puis relit l'onduleur et signale ce qui n'a pas pris.
- **Périodes TOU** : vérification du format, sauvegarde, puis écriture.
- **Capteurs** : alarmes actives (onduleur + optimiseurs), optimiseurs, dernière sauvegarde, écarts avec la dernière sauvegarde.
- **Événement** `huawei_solar_console_alarm` à chaque nouvelle alarme, pour tes notifications.

Volontairement **non modifiables** : arrêt/démarrage de l'onduleur, bascule hors réseau, limitation d'injection.

### Prévu

- Lecture/écriture de registres non exposés par Huawei Solar (packs batterie 47000-47755, fuseau horaire…), avec liste blanche.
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

## ⚠️ Avertissement

Ce projet écrit des paramètres dans ton onduleur. Garde l'application SUN2000 installée comme roue de secours. Utilisation à tes risques ; aucun lien avec Huawei.

---

## English

A SUN2000-app-like console for Huawei SUN2000 inverters and LUNA2000 batteries, built **on top of the [Huawei Solar](https://github.com/wlcrs/huawei_solar) integration** (no second Modbus connection).
Sidebar panel, dated settings backups, verified restore, TOU editor with validation, alarm and optimizer sensors, and an `huawei_solar_console_alarm` event. Requires Home Assistant 2026.8+ and Huawei Solar with installer access. Install as a HACS custom repository (category *Integration*). Use at your own risk; not affiliated with Huawei.
