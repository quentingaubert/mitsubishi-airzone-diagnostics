# mitsubishi-airzone-diagnostics

Diagnostic instrumenté d'une PAC gainable Mitsubishi Electric (PEAD-M71JA / SUZ-M71VA)
pilotée par Airzone, avec Home Assistant.

**Principe : lecture seule.** Aucun script de ce dépôt n'écrit sur l'Airzone (REST ou Modbus).

## Mise en place

```bash
cp .env.example .env   # renseigner HA_TOKEN (jamais commité)
```

## Scripts

- `scripts/snapshot.py` : relevé REST `/api/v1/hvac` + Modbus TCP FC03 (25 registres système,
  14 par zone, une seule connexion). Sortie JSON dans `data/snapshots/` (non versionné).
- `scripts/fetch_history.py` : export de l'historique et du journal Home Assistant (API REST, lecture seule).
- `scripts/analysis.py` : séries temporelles à la minute (zones, demande, Linky, extérieur).
- `scripts/gen_ha_package.py` : génère `ha/packages/pac_airzone.yaml`.

## Home Assistant

- `ha/packages/pac_airzone.yaml` (généré, ne pas éditer) : Modbus Airzone en lecture seule toutes les 30 s
  (blocs bruts historisés), capteurs décodés, vitesses de variation, détecteur « anomalie de rendement »
  avec notification, rétention de 90 jours.
- `ha/dashboards/pac_airzone.yaml` : tableau de bord « PAC Airzone » (mode YAML).
- Carte des registres Modbus : `docs/airzone_modbus_registers.md`.

Déploiement (SSH, hôte `homeassistant`) :

```bash
python3 -I scripts/gen_ha_package.py
scp ha/packages/pac_airzone.yaml homeassistant:/config/packages/
scp ha/packages/energie.yaml homeassistant:/config/packages/
scp ha/dashboards/pac_airzone.yaml homeassistant:/config/dashboards/
ssh homeassistant 'ha core check'   # puis reload modbus/template ou restart
```
