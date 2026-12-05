#!/usr/bin/env python3
"""Génère ha/packages/pac_airzone.yaml (Modbus lecture seule + décodage + détection d'anomalie).

Carte des registres : docs/airzone_modbus_registers.md
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AIRZONE_IP = "192.168.1.32"
PAPP = "sensor.0x00158d000638db56_papp"
TEXT = "sensor.gallargues_le_montueux_temperature"
TERR_T = "sensor.temperature_terrasse_temperature"
TERR_HR = "sensor.temperature_terrasse_humidity"
SOUFF = "sensor.0xa4c1381b4accffff_temperature"   # sonde Zigbee dans une bouche de soufflage du salon (posée le 01/12/2026)

# --- statut global (vert / orange / rouge) pour l'onglet Statut ----------------------------------
STATUT = """      - name: "PAC statut"
        unique_id: pac_statut
        # Rouge : bridage confirmé, ou panne de communication / erreur de zone.
        # Orange : signe précurseur (soufflage tiède depuis moins de 30 min, pièces > 1 °C sous la consigne,
        #          pièces qui ne progressent pas, sonde de soufflage indisponible ou pile faible).
        # Vert : aucun de ces signes.
        state: >
          {% set rouge = [
            is_state('binary_sensor.pac_bridage','on'),
            is_state('binary_sensor.pac_erreur_communication_passerelle','on'),
            is_state('binary_sensor.pac_modbus_muet','on'),
            ZONE_ERR ] | select | list | count %}
          {% set e = states('sensor.pac_ecart_soufflage_salon') | float(99) %}
          {% set m = states('sensor.pac_mode_systeme') %}
          {% set tiede = states('sensor.pac_niveau_de_demande_airzone') | int(0) >= 5
               and is_state('binary_sensor.pac_salon_registre_ouvert','on')
               and ((m != 'Froid' and e < 6) or (m == 'Froid' and -e < 6)) %}
          {% set orange = [
            tiede,
            states('sensor.pac_ecart_moyen_zones_en_demande') | float(0) >= 1,
            is_state('binary_sensor.pac_anomalie_rendement','on'),
            not states('SOUFF') | is_number,
            states('SOUFF_BAT') | float(100) < 20 ] | select | list | count %}
          {{ 'Problème' if rouge else ('À surveiller' if orange else 'Normal') }}
        icon: >
          {{ {'Problème':'mdi:alert-circle','À surveiller':'mdi:alert','Normal':'mdi:check-circle'}.get(this.state, 'mdi:help-circle') }}
        attributes:
          couleur: "{{ {'Problème':'rouge','À surveiller':'orange','Normal':'vert'}.get(this.state, 'gris') }}"
          raisons: >
            {% set e = states('sensor.pac_ecart_soufflage_salon') | float(99) %}
            {% set m = states('sensor.pac_mode_systeme') %}
            {% set ns = namespace(r=[]) %}
            {% if is_state('binary_sensor.pac_bridage','on') %}{% set ns.r = ns.r + ['🔴 Bridage : forte demande mais soufflage à ' ~ states('SOUFF') ~ ' °C (+' ~ states('sensor.pac_ecart_soufflage_salon') ~ ' K) depuis plus de 30 min'] %}
            {% elif states('sensor.pac_niveau_de_demande_airzone') | int(0) >= 5 and is_state('binary_sensor.pac_salon_registre_ouvert','on') and ((m != 'Froid' and e < 6) or (m == 'Froid' and -e < 6)) %}{% set ns.r = ns.r + ['🟠 Soufflage tiède depuis peu (' ~ states('SOUFF') ~ ' °C), à surveiller'] %}{% endif %}
            {% if is_state('binary_sensor.pac_erreur_communication_passerelle','on') %}{% set ns.r = ns.r + ['🔴 Erreur de communication Airzone - PAC'] %}{% endif %}
            {% if is_state('binary_sensor.pac_modbus_muet','on') %}{% set ns.r = ns.r + ['🔴 Airzone injoignable (Modbus)'] %}{% endif %}
            {% if ZONE_ERR %}{% set ns.r = ns.r + ['🔴 Erreur signalée sur une zone (thermostat ou registre)'] %}{% endif %}
            {% if states('sensor.pac_ecart_moyen_zones_en_demande') | float(0) >= 1 %}{% set ns.r = ns.r + ['🟠 Pièces en moyenne à ' ~ states('sensor.pac_ecart_moyen_zones_en_demande') ~ ' °C sous la consigne'] %}{% endif %}
            {% if is_state('binary_sensor.pac_anomalie_rendement','on') %}{% set ns.r = ns.r + ['🟠 Les pièces ne progressent pas malgré la demande'] %}{% endif %}
            {% if not states('SOUFF') | is_number %}{% set ns.r = ns.r + ['🟠 Sonde de soufflage indisponible'] %}
            {% elif states('SOUFF_BAT') | float(100) < 20 %}{% set ns.r = ns.r + ['🟠 Pile de la sonde de soufflage faible'] %}{% endif %}
            {{ ns.r | join('\\n') if ns.r else '🟢 Rien à signaler' }}"""
NOTIFY = "notify.mobile_app_iphone_de_quentin"
ZONES = {1: "Ch. amis", 2: "Ch. Maé", 3: "Ch. Lou", 4: "Salon", 6: "Ch. parents"}
SCAN = 30
SLUG = {1: "ch_amis", 2: "ch_mae", 3: "ch_lou", 4: "salon", 6: "ch_parents"}

# --- Jinja helpers ---------------------------------------------------------
def regs(raw_entity):
    return f"{{% set r = states('{raw_entity}').split(',') | map('int', -1) | list %}}"

def avail(raw_entity, n):
    return (f"{{{{ states('{raw_entity}') not in ['unknown','unavailable',''] "
            f"and states('{raw_entity}').split(',') | count == {n} }}}}")

SYS = "sensor.airzone_brut_systeme"
def zraw(z): return f"sensor.airzone_brut_zone_{z}"

HEAT_MODES = "[4, 5, 258]"   # R0 bits 0-8 : 4 air heating, 5/258 heating
COOL_MODES = "[1, 9]"

out = []
w = out.append

w(f"""# =============================================================================
# PAC Mitsubishi PEAD-M71JA / SUZ-M71VA pilotée par Airzone - surveillance
# Généré par scripts/gen_ha_package.py - NE PAS ÉDITER À LA MAIN
# Modbus TCP Airzone : LECTURE SEULE (FC03). Aucun service d'écriture n'est utilisé.
# =============================================================================

recorder:
  purge_keep_days: 90

modbus:
  - name: airzone
    type: tcp
    host: {AIRZONE_IP}
    port: 502
    timeout: 5
    message_wait_milliseconds: 100
    sensors:
      # Blocs bruts : la valeur d'état = registres séparés par des virgules (historisés tels quels)
      - name: "Airzone brut systeme"
        unique_id: airzone_brut_systeme
        slave: 1
        address: 0
        input_type: holding
        count: 25
        data_type: custom
        structure: ">25H"
        precision: 0
        scan_interval: {SCAN}
      - name: "Airzone brut R48 passerelle"
        unique_id: airzone_brut_r48
        slave: 1
        address: 48
        input_type: holding
        data_type: uint16
        scan_interval: {SCAN}
      - name: "Airzone brut R80 unite"
        unique_id: airzone_brut_r80
        slave: 1
        address: 80
        input_type: holding
        data_type: uint16
        scan_interval: {SCAN}""")
for z in ZONES:
    w(f"""      - name: "Airzone brut zone {z}"
        unique_id: airzone_brut_zone_{z}
        slave: 1
        address: {z * 256}
        input_type: holding
        count: 14
        data_type: custom
        structure: ">14H"
        precision: 0
        scan_interval: {SCAN}""")

# --- templates -------------------------------------------------------------
w("""
template:
  - sensor:""")
s = SYS
w(f"""      - name: "PAC mode système"
        unique_id: pac_mode_systeme
        icon: mdi:hvac
        availability: "{avail(s, 25)}"
        state: >
          {regs(s)}
          {{% set m = r[0] % 512 %}}
          {{{{ {{0:'Arrêt',1:'Froid',2:'Plancher chauffant',3:'Ventilation',4:'Chauffage air',5:'Chauffage',258:'Chauffage',6:'Déshumidification',7:'Chauffage secours',8:'Plancher rafraîchissant',9:'Froid'}}.get(m, 'Inconnu ' ~ m) }}}}
        attributes:
          code: "{regs(s)}{{{{ r[0] % 512 }}}}"
          vitesse_systeme: "{regs(s)}{{{{ ['Auto','Faible','Moyenne','Élevée'][(r[0] // 512) % 4] }}}}"
          registres_hex: "{regs(s)}{{{{ r | map('string') | list | join(' ') }}}}"
      - name: "PAC horloge centrale"
        unique_id: pac_horloge_centrale
        icon: mdi:clock-outline
        availability: "{avail(s, 25)}"
        state: >
          {regs(s)}
          {{% set v = r[4] %}}
          {{{{ ['?','Lun','Mar','Mer','Jeu','Ven','Sam','Dim'][v % 8] }}}} {{{{ '%02d' % ((v // 8) % 32) }}}}:{{{{ '%02d' % ((v // 256) % 64) }}}}
        attributes:
          decalage_min: >
            {regs(s)}
            {{% set v = r[4] %}}
            {{% set c = ((v // 8) % 32) * 60 + (v // 256) % 64 %}}
            {{% set n = now().hour * 60 + now().minute %}}
            {{% set d = (c - n) %}}
            {{{{ d - 1440 if d > 720 else (d + 1440 if d < -720 else d) }}}}
      - name: "PAC consigne minimale système"
        unique_id: pac_consigne_min_systeme
        unit_of_measurement: "°C"
        device_class: temperature
        availability: "{avail(s, 25)}"
        state: "{regs(s)}{{{{ r[18] / 10 }}}}"
      - name: "PAC registre système R19"
        unique_id: pac_sys_r19
        availability: "{avail(s, 25)}"
        state: "{regs(s)}{{{{ r[19] }}}}"
      - name: "PAC niveau de demande Airzone"
        unique_id: pac_niveau_demande
        icon: mdi:gauge
        state_class: measurement
        # R20 octet bas (non documenté) : niveau de demande transmis à l'unité, 0 à 9
        availability: "{avail(s, 25)}"
        state: "{regs(s)}{{{{ r[20] % 256 }}}}"
      - name: "PAC registre système R20"
        unique_id: pac_sys_r20
        availability: "{avail(s, 25)}"
        state: "{regs(s)}{{{{ '0x%04X' % r[20] }}}}"
      - name: "PAC vitesse unité (Airzone→Mitsubishi)"
        unique_id: pac_unite_vitesse
        icon: mdi:fan
        state_class: measurement
        availability: "{{{{ states('sensor.airzone_brut_r80_unite') | is_number }}}}"
        state: "{{{{ (states('sensor.airzone_brut_r80_unite') | int // 8192) % 8 }}}}"
      - name: "PAC code erreur unité"
        unique_id: pac_unite_code_erreur
        icon: mdi:alert-circle-outline
        availability: "{{{{ states('sensor.airzone_brut_r80_unite') | is_number }}}}"
        state: "{{{{ '0x%02X' % (states('sensor.airzone_brut_r80_unite') | int % 256) }}}}"
        attributes:
          fabricant: "{{{{ {{2:'Mitsubishi Electric'}}.get((states('sensor.airzone_brut_r80_unite') | int // 256) % 16, 'code ' ~ ((states('sensor.airzone_brut_r80_unite') | int // 256) % 16)) }}}}"
          r80_hex: "{{{{ '0x%04X' % (states('sensor.airzone_brut_r80_unite') | int) }}}}\"""")

for z, label in ZONES.items():
    r = zraw(z)
    w(f"""      - name: "PAC {label} température"
        unique_id: pac_z{z}_temperature
        unit_of_measurement: "°C"
        device_class: temperature
        state_class: measurement
        availability: "{avail(r, 14)}"
        state: "{regs(r)}{{{{ r[8] / 10 }}}}"
      - name: "PAC {label} consigne"
        unique_id: pac_z{z}_consigne
        unit_of_measurement: "°C"
        device_class: temperature
        state_class: measurement
        availability: "{avail(r, 14)}"
        state: "{regs(r)}{{{{ r[3] / 10 }}}}"
      - name: "PAC {label} écart consigne"
        unique_id: pac_z{z}_ecart
        unit_of_measurement: "K"
        state_class: measurement
        icon: mdi:thermometer-alert
        availability: "{avail(r, 14)}"
        state: >
          {regs(r)}
          {{% set sign = -1 if (r[0] // 256) % 16 == 1 else 1 %}}
          {{{{ (sign * (r[3] - r[8]) / 10) | round(1) }}}}
      - name: "PAC {label} état (R9)"
        unique_id: pac_z{z}_etat_r9
        icon: mdi:code-brackets
        availability: "{avail(r, 14)}"
        state: "{regs(r)}{{{{ '0x%04X' % r[9] }}}}"
        attributes:
          zone_on: "{regs(r)}{{{{ (r[0] // 4) % 2 == 1 }}}}"
          mode_zone: "{regs(r)}{{{{ (r[0] // 256) % 16 }}}}"
          maitre: "{regs(r)}{{{{ r[4] % 2 == 1 }}}}"
          r4_hex: "{regs(r)}{{{{ '0x%04X' % r[4] }}}}"
          r7: "{regs(r)}{{{{ r[7] }}}}"
          temp_thermostat: "{regs(r)}{{{{ r[10] / 10 }}}}"
          erreurs_r13: "{regs(r)}{{{{ r[13] }}}}"
          # bits 11-13 non documentés, interprétés par corrélation (30/11) : ordre d'ouverture du registre
          etat_registre: "{regs(r)}{{{{ 'ouvert' if (r[9] // 2048) % 2 else 'ouvert (bit 12)' if (r[9] // 4096) % 2 else 'repos' if (r[9] // 8192) % 2 else 'inconnu' }}}}"
          firmware_thermostat: "{regs(r)}{{{{ '%x.%02x' % (r[12] // 256, r[12] % 256) }}}}\"""")

# agrégats
zone_ids = list(ZONES)
w(f"""      - name: "PAC puissance maison"
        unique_id: pac_puissance_maison
        unit_of_measurement: "VA"
        device_class: apparent_power
        state_class: measurement
        availability: "{{{{ states('{PAPP}') | is_number }}}}"
        state: "{{{{ states('{PAPP}') | float }}}}"
      - name: "PAC point de rosée terrasse"
        unique_id: pac_point_rosee_terrasse
        unit_of_measurement: "°C"
        device_class: temperature
        state_class: measurement
        icon: mdi:water-thermometer
        availability: "{{{{ states('{TERR_T}') | is_number and states('{TERR_HR}') | is_number and states('{TERR_HR}') | float > 0 }}}}"
        state: >
          {{% set t = states('{TERR_T}') | float %}}
          {{% set g = (states('{TERR_HR}') | float / 100) | log + 17.62 * t / (243.12 + t) %}}
          {{{{ (243.12 * g / (17.62 - g)) | round(1) }}}}
      - name: "PAC humidité extérieure corrigée"
        unique_id: pac_humidite_exterieure_corrigee
        unit_of_measurement: "%"
        device_class: humidity
        state_class: measurement
        icon: mdi:water-percent
        # HR ramenée à la température Météo-France : le point de rosée de la sonde terrasse est juste
        # même au soleil (la vapeur ne change pas), seule son HR est faussée par l'échauffement.
        availability: "{{{{ states('sensor.pac_point_de_rosee_terrasse') | is_number and states('{TEXT}') | is_number }}}}"
        state: >
          {{% set td = states('sensor.pac_point_de_rosee_terrasse') | float %}}
          {{% set t = states('{TEXT}') | float %}}
          {{{{ [100, 100 * e ** (17.62 * td / (243.12 + td) - 17.62 * t / (243.12 + t))] | min | round(0) }}}}
      - name: "PAC écart soufflage salon"
        unique_id: pac_ecart_soufflage_salon
        unit_of_measurement: "K"
        state_class: measurement
        icon: mdi:thermometer-chevron-up
        # Soufflage moins température du salon. Significatif seulement registre du salon ouvert.
        availability: "{{{{ states('{SOUFF}') | is_number and states('sensor.pac_salon_temperature') | is_number }}}}"
        state: "{{{{ (states('{SOUFF}') | float - states('sensor.pac_salon_temperature') | float) | round(1) }}}}"
        attributes:
          registre_salon_ouvert: "{{{{ is_state('binary_sensor.pac_salon_registre_ouvert','on') }}}}"
      - name: "PAC zones en demande"
        unique_id: pac_zones_en_demande
        icon: mdi:home-thermometer
        state_class: measurement
        state: >
          {{{{ [{", ".join(f"'binary_sensor.pac_z{z}_demande'" for z in zone_ids)}] | select('is_state','on') | list | count }}}}
      - name: "PAC zones servies"
        unique_id: pac_zones_servies
        icon: mdi:valve-open
        state_class: measurement
        state: >
          {{{{ [{", ".join(f"'binary_sensor.pac_z{z}_registre_ouvert'" for z in zone_ids)}] | select('is_state','on') | list | count }}}}
      - name: "PAC écart moyen zones en demande"
        unique_id: pac_ecart_moyen_demande
        unit_of_measurement: "K"
        state_class: measurement
        state: >
          {{% set ns = namespace(v=[]) %}}
          {{% for z in {zone_ids} %}}
            {{% if is_state('binary_sensor.pac_z' ~ z ~ '_demande','on') %}}
              {{% set ns.v = ns.v + [states('sensor.pac_z' ~ z ~ '_ecart_consigne') | float(0)] %}}
            {{% endif %}}
          {{% endfor %}}
          {{{{ (ns.v | sum / ns.v | count) | round(2) if ns.v else 0 }}}}
      - name: "PAC progression moyenne zones en demande"
        unique_id: pac_progression_moyenne
        unit_of_measurement: "K/h"
        state_class: measurement
        icon: mdi:trending-up
        state: >
          {{% set sign = -1 if states('sensor.pac_mode_systeme') == 'Froid' else 1 %}}
          {{% set ns = namespace(v=[]) %}}
          {{% for z in {zone_ids} %}}
            {{% if is_state('binary_sensor.pac_z' ~ z ~ '_demande','on') and states('sensor.pac_z' ~ z ~ '_vitesse_temperature') | is_number %}}
              {{% set ns.v = ns.v + [sign * (states('sensor.pac_z' ~ z ~ '_vitesse_temperature') | float)] %}}
            {{% endif %}}
          {{% endfor %}}
          {{{{ (ns.v | sum / ns.v | count) | round(2) if ns.v else 0 }}}}
""")
w(STATUT.replace("ZONE_ERR", "(" + " or ".join(f"is_state('binary_sensor.pac_{SLUG[z]}_erreur_zone','on')" for z in ZONES) + ")").replace("SOUFF_BAT", SOUFF.replace("_temperature", "_battery")).replace("SOUFF", SOUFF))
w(f"""  - binary_sensor:
      - name: "PAC erreur communication passerelle"
        unique_id: pac_erreur_com_passerelle
        device_class: problem
        availability: "{{{{ states('sensor.airzone_brut_r48_passerelle') | is_number }}}}"
        state: "{{{{ (states('sensor.airzone_brut_r48_passerelle') | int // 8) % 2 == 1 }}}}"
        attributes:
          r48_hex: "{{{{ '0x%04X' % (states('sensor.airzone_brut_r48_passerelle') | int(0)) }}}}"
      - name: "PAC horloge centrale décalée"
        unique_id: pac_horloge_decalee
        device_class: problem
        state: "{{{{ state_attr('sensor.pac_horloge_centrale','decalage_min') | int(0) | abs > 5 }}}}"
      - name: "PAC conditions de givrage"
        unique_id: pac_conditions_givrage
        icon: mdi:snowflake-alert
        # Zone de givrage maximal de la batterie extérieure : 0 à 7 °C (Météo-France) et HR corrigée >= 75 %
        availability: "{{{{ states('{TEXT}') | is_number and states('sensor.pac_humidite_exterieure_corrigee') | is_number }}}}"
        state: >
          {{{{ 0 <= states('{TEXT}') | float <= 7 and states('sensor.pac_humidite_exterieure_corrigee') | float >= 75 }}}}
      - name: "PAC Modbus muet"
        unique_id: pac_modbus_muet
        device_class: problem
        state: "{{{{ states('{SYS}') in ['unknown','unavailable'] }}}}"
        delay_on: "00:03:00\"""")
for z, label in ZONES.items():
    r = zraw(z)
    w(f"""      - name: "PAC {label} demande"
        unique_id: pac_z{z}_demande
        device_class: heat
        availability: "{avail(r, 14)}"
        state: "{regs(r)}{{{{ (r[9] // 128) % 2 == 1 }}}}"
      - name: "PAC {label} registre ouvert"
        unique_id: pac_z{z}_registre_ouvert
        device_class: opening
        icon: mdi:valve
        # R9 bit 11 ou 12 (non documentés) : ordre d'ouverture, pas la position mesurée
        availability: "{avail(r, 14)}"
        state: "{regs(r)}{{{{ (r[9] // 2048) % 4 != 0 }}}}"
      - name: "PAC {label} erreur zone"
        unique_id: pac_z{z}_erreur
        device_class: problem
        availability: "{avail(r, 14)}"
        state: "{regs(r)}{{{{ r[13] != 0 }}}}\"""")

w(f"""      - name: "PAC bridage"
        unique_id: pac_bridage
        device_class: problem
        icon: mdi:speedometer-slow
        # L'Airzone demande beaucoup (niveau R20 >= 5) et le registre du salon est ouvert, mais l'air
        # soufflé dans le salon dépasse la pièce de moins de 6 K (froid : est moins de 6 K sous la pièce)
        # pendant 30 min. Indépendant du Linky (charges domestiques) et des consignes.
        # Rejoué sur 01-05/12/2026 : environ un épisode par jour (PAC limitée en continu, soufflage 21-24 °C).
        # Après réparation, on attend 35 °C ou plus au soufflage en chauffage.
        state: >
          {{% set m = states('sensor.pac_mode_systeme') %}}
          {{% set e = states('sensor.pac_ecart_soufflage_salon') | float(99) %}}
          {{{{ m in ['Chauffage','Chauffage air','Froid']
             and states('sensor.pac_niveau_de_demande_airzone') | int(0) >= 5
             and is_state('binary_sensor.pac_salon_registre_ouvert','on')
             and ((m != 'Froid' and e < 6) or (m == 'Froid' and -e < 6)) }}}}
        delay_on: "00:30:00"
        delay_off: "01:00:00"
        attributes:
          niveau_demande: "{{{{ states('sensor.pac_niveau_de_demande_airzone') }}}}"
          soufflage: "{{{{ states('{SOUFF}') }}}}"
          ecart_soufflage: "{{{{ states('sensor.pac_ecart_soufflage_salon') }}}}"
          puissance_15min: "{{{{ states('sensor.pac_puissance_maison_15_min') }}}}\"""")


SP_LIST = "[" + ", ".join(f"'sensor.pac_{SLUG[z]}_consigne'" for z in ZONES) + "]"
w(f"""      - name: "PAC anomalie rendement"
        unique_id: pac_anomalie_rendement
        device_class: problem
        icon: mdi:heat-pump-outline
        # Sollicitée sans résultat : >=2 zones en demande, écart moyen >=0,5 K,
        # progression < 0,1 K/h, puissance maison (moy. 15 min) < 2000 VA, aucune consigne
        # modifiée depuis 2 h (évite les montées en température normales), pendant 45 min.
        # Fin d'anomalie après 60 min sans les conditions (une seule alerte par épisode).
        # Rejoué sur 19-29/11/2026 : 2 alertes, toutes pendant l'épisode réel, aucune fausse alerte.
        state: >
          {{{{ states('sensor.pac_mode_systeme') in ['Chauffage','Chauffage air','Froid']
             and states('sensor.pac_zones_en_demande') | int(0) >= 2
             and states('sensor.pac_ecart_moyen_zones_en_demande') | float(0) >= 0.5
             and states('sensor.pac_progression_moyenne_zones_en_demande') | float(1) < 0.1
             and states('sensor.pac_puissance_maison_15_min') | float(9999) < 2000
             and (now() - (expand({SP_LIST}) | map(attribute='last_changed') | max)).total_seconds() > 7200 }}}}
        delay_on: "00:45:00"
        delay_off: "01:00:00"
        attributes:
          zones_en_demande: "{{{{ states('sensor.pac_zones_en_demande') }}}}"
          ecart_moyen: "{{{{ states('sensor.pac_ecart_moyen_zones_en_demande') }}}}"
          progression: "{{{{ states('sensor.pac_progression_moyenne_zones_en_demande') }}}}"
          puissance_15min: "{{{{ states('sensor.pac_puissance_maison_15_min') }}}}"
""")

# --- capteurs plateformes ---------------------------------------------------
w("sensor:")
for z in ZONES:
    w(f"""  - platform: derivative
    name: "PAC z{z} vitesse température"
    unique_id: pac_z{z}_vitesse_temperature
    source: sensor.pac_{SLUG[z]}_temperature
    round: 2
    unit_time: h
    time_window: "00:30:00\"""")
w(f"""  - platform: statistics
    name: "PAC puissance maison 15 min"
    unique_id: pac_puissance_maison_15min
    entity_id: {PAPP}
    state_characteristic: mean
    max_age:
      minutes: 15
    sampling_size: 500
  - platform: history_stats
    name: "PAC anomalie aujourd'hui"
    unique_id: pac_anomalie_aujourdhui
    entity_id: binary_sensor.pac_anomalie_rendement
    state: "on"
    type: time
    start: "{{{{ today_at() }}}}"
    end: "{{{{ now() }}}}"
  - platform: history_stats
    name: "PAC anomalie 7 jours"
    unique_id: pac_anomalie_7j
    entity_id: binary_sensor.pac_anomalie_rendement
    state: "on"
    type: time
    end: "{{{{ now() }}}}"
    duration:
      days: 7

automation:
  - id: pac_anomalie_notification
    alias: "PAC - anomalie de rendement"
    mode: queued
    triggers:
      - trigger: state
        entity_id: binary_sensor.pac_anomalie_rendement
        from: "off"
        to: "on"
        id: debut
      - trigger: state
        entity_id: binary_sensor.pac_anomalie_rendement
        from: "on"
        to: "off"
        id: fin
      - trigger: state
        entity_id: binary_sensor.pac_bridage
        from: "off"
        to: "on"
        id: bridage
      - trigger: state
        entity_id: binary_sensor.pac_bridage
        from: "on"
        to: "off"
        id: fin_bridage
      - trigger: state
        entity_id: binary_sensor.pac_erreur_communication_passerelle
        to: "on"
        id: com
    actions:
      - variables:
          resume: >
            niveau de demande {{{{ states('sensor.pac_niveau_de_demande_airzone') }}}}/9,
            soufflage salon {{{{ states('{SOUFF}') }}}} °C,
            {{{{ states('sensor.pac_zones_en_demande') }}}} zones en demande,
            écart moyen {{{{ states('sensor.pac_ecart_moyen_zones_en_demande') }}}} K,
            progression {{{{ states('sensor.pac_progression_moyenne_zones_en_demande') }}}} K/h,
            maison {{{{ states('sensor.pac_puissance_maison_15_min') | float(0) | round(0) }}}} VA,
            ext {{{{ states('{TEXT}') }}}} °C,
            vitesse unité {{{{ states('sensor.pac_vitesse_unite_airzone_mitsubishi') }}}},
            R80 {{{{ state_attr('sensor.pac_code_erreur_unite','r80_hex') }}}},
            R48 {{{{ state_attr('binary_sensor.pac_erreur_communication_passerelle','r48_hex') }}}}
          titre: >
            {{{{ {{'debut':'PAC : anomalie de rendement','fin':'PAC : fin d’anomalie','com':'PAC : erreur communication passerelle','bridage':'PAC : bridage (forte demande, soufflage tiède)','fin_bridage':'PAC : fin de bridage'}}[trigger.id] }}}}
      - action: logbook.log
        data:
          name: "{{{{ titre }}}}"
          message: "{{{{ resume }}}}"
          entity_id: binary_sensor.pac_anomalie_rendement
      - action: persistent_notification.create
        data:
          title: "{{{{ titre }}}}"
          message: "{{{{ now().strftime('%d/%m %H:%M') }}}} - {{{{ resume }}}}"
          notification_id: "pac_{{{{ trigger.id }}}}_{{{{ now().strftime('%Y%m%d%H%M') }}}}"
      - action: {NOTIFY}
        data:
          title: "{{{{ titre }}}}"
          message: "{{{{ resume }}}}"
""")

text = "\n".join(out)
# entités dérivées des noms de zones : utiliser les slugs HA réels
for z in ZONES:
    text = text.replace(f"binary_sensor.pac_z{z}_demande", f"binary_sensor.pac_{SLUG[z]}_demande")
    text = text.replace(f"binary_sensor.pac_z{z}_registre_ouvert", f"binary_sensor.pac_{SLUG[z]}_registre_ouvert")
text = text.replace("'sensor.pac_z' ~ z ~ '_ecart_consigne'", "'sensor.pac_' ~ slug[z] ~ '_ecart_consigne'")
text = text.replace("'binary_sensor.pac_z' ~ z ~ '_demande'", "'binary_sensor.pac_' ~ slug[z] ~ '_demande'")
text = text.replace("{% for z in " + str(list(ZONES)) + " %}",
                    "{% set slug = " + str({k: v for k, v in SLUG.items()}) + " %}\n          {% for z in " + str(list(ZONES)) + " %}")

dst = ROOT / "ha" / "packages" / "pac_airzone.yaml"
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(text + "\n")
print(dst, len(text.splitlines()), "lignes")
