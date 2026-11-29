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
