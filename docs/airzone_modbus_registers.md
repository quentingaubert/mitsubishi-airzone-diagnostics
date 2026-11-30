# Registres Modbus Airzone - carte vérifiée sur l'installation

Source : manuel Airzone « MI_AZ6_MODBUS_A4_MUL » (sept. 2023), section EN pages 26-32
(https://doc.airzone.es/producto/Gama_AZ6/Airzone/Comunes/Manuales/MI_AZ6_MODBUS_A4_MUL.pdf).
Le manuel plus récent (MI_AZX6_MODBUS_MUL) renvoie vers une table en ligne via QR code, lien mort (redirige vers l'accueil).

Unit ID 1, FC03. Adresse zone = zone × 256 + registre.
⚠ Les adresses du manuel mélangent décimal et hexadécimal : chaque ligne ci-dessous indique l'adresse **réellement lue** (décimal)
et le statut de vérification. Lecture seule uniquement.

## Système (zone 0)

| Adr. | Doc | Contenu | Vérification |
|---:|---|---|---|
| 0 | 0 | Bits 0-8 mode (258 = chauffage), bits 9-10 vitesse (0 auto) | ✅ 0x0102 = chauffage, auto |
| 1 | - | Non documenté. 0x0410 ≈ firmware passerelle MEL 4.10 | hypothèse |
| 4 | 4 | Jour/heure : bits 0-2 jour, 3-7 heure, 8-13 minutes, bit 15 heure d'été auto | ✅ décode exactement 18:17 et 20:11 dimanche |
| 9 | 9 | Zones présentes 1-16 (masque) | ✅ 0x003F = zones 1-6 |
| 10 | 10 | Zones présentes 17-32 | ✅ 0 |
| 16 | « 10 » = 0x10 | Entrées/sondes : b0 alarme feu, b1 module radio, b2/b3 sonde reprise court-circuit/absente, b4/b5 sonde chaudière | lu 0 |
| 17 | - | Non documenté. 0x8324 ≈ firmware centrale 3.24 + bit 15 | hypothèse |
| 18 | « 12 » = 0x12 | Consigne minimale ×10 = consigne la plus basse des zones (180 → 190 quand Lou passe de 18 à 19,5) | ✅ 170 puis 180 |
| 19 | - | Non documenté. **Consigne envoyée à l'unité ×10 = consigne la plus haute des zones** (195 → 200 → 205 quand le salon passe à 20 puis 20,5) | ✅ corrélation 29-30/11 |
| 20 | - | Non documenté. Octet haut 0x18 constant ; **octet bas 0-9 = niveau de demande transmis à l'unité**, suit le nombre (pondéré) de registres ouverts : 0 quand tout est satisfait, 9 = maximum observé | ✅ corrélation 29-30/11 |
| 48 | « 30 » = 0x30 | Erreur passerelle unité : **bit 3 = erreur de communication passerelle AC** | lu 0x7001 → bit 3 = 0, pas d'erreur |
| 80 | « 50 » = 0x50 | **Bits 0-7 erreur unité AC, bits 8-11 fabricant (2 = Mitsubishi Electric), bits 13-15 vitesse unité AC** | lu 0xD258 → fabricant 2 ✅, vitesse 6, octet erreur 0x58 (à interpréter) |
| 97 | 0x61 | Fabricant | ✅ 2 = Mitsubishi Electric |
| 98 | « 62 » = 0x62 | Explication des erreurs > 1 octet | 0xFFFF |

## Zone (zone × 256 + n) - adresses en décimal

| n | Contenu | Vérification |
|---:|---|---|
| 0 | b2 zone ON, b4-5 vitesse, b6-7 sleep, b8-11 mode (5 = chauffage) | ✅ 0x0504 |
| 1 / 2 | Non doc. 180 / 250 = consignes min/max ×10 | hypothèse forte |
| 3 | Consigne ×10 | ✅ |
| 4 | Réglages : **b0 thermostat maître**, b1-2 zone air chauffage, b5-6 angle chauffage, b7-8 angle froid, b11 thermostat connecté | ✅ salon 0x8807 (b0=1), autres 0x8806 |
| 8 | Température sonde (thermostat si pas de sonde déportée) ×10 | ✅ |
| 9 | État : **b7 demande air** (pièce sous consigne, dès 0,1 K), b5 demande radiant. Non doc. : **b11 / b12 / b13 exclusifs = ordre du registre** (b11 ouvert, b12 ouvert après changement de consigne ?, b13 repos) | ✅ b7 ; b3 = thermostat radio ; b11 s'active à 0,3-0,4 K d'écart (hystérésis), reste actif tant que la PAC tourne, toutes les zones repassent en b13 ensemble quand la dernière est satisfaite (corrélation 29-30/11, hypothèse forte) ; b12 vu 2 fois, rôle incertain |
| 10 | Température thermostat local ×10 | ✅ |
| 12 | Non doc. Firmware thermostat (0x0331 = 3.31) | ✅ par recoupement API |
| 13 | Erreurs zone : b2 actionneur absent, b3 actionneur bloqué, b4 sonde absente, b7 perte com. sonde, b8 pile faible… | ✅ 0 |
| 31 | Humidité % | ✅ 54 (HA 55) |
