# Reconnaissance de gestes en temps réel – TMG39931 + STM32F411

Un capteur de gestes infrarouge (TMG39931) lu en I2C par une carte STM32F411 Nucleo reconnaît quatre gestes de la main sans contact (haut, bas, gauche, droite). Le résultat part vers un PC, par câble (UART2) ou sans fil (Zigbee/XBee sur UART1), où une interface Python l'affiche et l'enregistre.

Projet réalisé à l'ENIB (2025-2026), en binôme : Anouar El Bouzaidi et Ali Yassine. Encadrant : Mikael Guégan.

```
Geste (main) -> TMG39931 --I2C--> STM32F411 --UART2 (câble, 115200)--> PC (IHM Python)
                                    \--UART1 (XBee Zigbee, 9600)--> PC (IHM Python)
```

## Matériel

- Carte STM32F411 Nucleo
- Capteur TMG39931 (gestes et proximité, adresse I2C 0x39)
- Modules XBee/Zigbee et adaptateur USB-Zigbee (puce FTDI)
- PC sous Windows avec Python 3

## Comment ça marche

**Le capteur.** Quatre photodiodes (haut, bas, gauche, droite) mesurent la lumière infrarouge réfléchie par la main. Les échantillons successifs sont stockés dans une FIFO interne de 32 niveaux.

**L'initialisation.** Le firmware coupe le capteur (`ENABLE = 0x00`), règle le temps d'attente, les impulsions, le gain et les seuils d'entrée et de sortie du mode geste, puis active le tout (`ENABLE = 0x4D`, `GCONF4 = 0x02`). La liste des registres utilisés est dans [`docs/tableau_registres_tmg39931_gesture.pdf`](docs/tableau_registres_tmg39931_gesture.pdf).

**La détection.** Quand la FIFO contient des données, le firmware lit tous les paquets disponibles. Il garde le premier et le dernier paquet valides, puis calcule la variation de (haut − bas) et de (gauche − droite) entre les deux. L'axe qui varie le plus et dépasse le seuil donne la direction.

**La sortie série.** Une ligne par geste valide, par exemple :

```
GSTATUS=0x01 GFLVL=0x0F PDATA=0x13 -> FIFO
FIRST U=7E D=3C L=74 R=66 | LAST U=5F D=80 L=50 R=8B | DIR=DOWN
```

## Difficultés rencontrées

| Problème | Solution |
|---|---|
| Mesures bruitées : paquets vides, saturés (0xFF) ou trop faibles faussaient la détection | Fonction `is_valid_packet()` qui ignore les paquets non fiables avant tout calcul |
| Faux positifs : de petits mouvements donnaient une mauvaise direction | Seuil relevé de 15 à 30, et au moins 2 paquets valides exigés |
| Adaptateur USB-Zigbee (FTDI) en erreur « Code 10 », port COM inutilisable | Installation manuelle du pilote FTDI VCP, réinitialisation du périphérique, changement de port COM |

## Interface PC (Python / Tkinter)

- Lecture série en temps réel (choix du port et de la vitesse)
- Direction détectée et valeurs brutes du capteur (GSTATUS, GFLVL, PDATA, U, D, L, R)
- Enregistrement de chaque geste dans une base SQLite, avec export CSV
- Graphiques : chronologie des gestes et répartition par direction
- Thème clair et sombre

| Tableau de bord | Chronologie des gestes |
|---|---|
| ![Tableau de bord](docs/images/ihm_dashboard_clair.jpg) | ![Chronologie](docs/images/ihm_chronologie.jpg) |

Un exemple de données enregistrées (1 448 gestes, du 31 mai au 15 juin 2026) est dans [`data/historique_gestes.csv`](data/historique_gestes.csv).

## Utilisation

**Firmware.** Le code est dans `firmware/main.c`. Il a été compilé avec `arm-none-eabi-gcc` dans le projet modèle fourni à l'ENIB pour la Nucleo F411 (pilotes HAL, fichiers de démarrage, Makefile). Ce modèle n'est pas inclus ici. Pour tester, remplacez le `main.c` du modèle par celui-ci. Mettre `ZIGBEE_TEST` à 1 teste seulement la liaison Zigbee.

**Interface.**

```bash
cd ihm
pip install -r requirements.txt
python ihm.py
```

Choisissez le port COM, la vitesse (115200 pour l'UART2, 9600 pour le Zigbee) et cliquez sur « Connecter ».

## Pour aller plus loin

- Gestes diagonaux ou combinés
- Calibration automatique des offsets (GOFFSET) selon l'environnement
- Commandes du PC vers la carte
- Interface web ou mobile

## Documentation du capteur

Datasheet du TMG39931 : à télécharger sur le site du fabricant (ams-OSRAM).
