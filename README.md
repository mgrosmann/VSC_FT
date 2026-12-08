# Automatisation de la newsletter mensuelle — France Travail (Cournon-d'Auvergne)

Projet développé dans le cadre d'un **service civique** au sein de l'agence **France Travail de Cournon-d'Auvergne (63800)** afin d'automatiser la collecte des événements mensuels et la génération d'une newsletter PDF prête à être diffusée.

## Contexte et objectif

Répondre à un besoin concret de communication mensuelle en remplaçant la mise en forme manuelle des événements par un pipeline reproductible :
- Interrogation de l'API officielle **France Travail** (`Événements`) pour récupérer les rendez-vous mensuels du périmètre d'agence.
- Calcul dynamique de l'état des places (présentiel et distanciel : inscrits, capacité totale et places restantes à la date d'édition).
- Enrichissement éditorial via un fichier de descriptions courtes (`description.csv`) indexé par intitulé d'événement afin de mutualiser les textes entre plusieurs sessions d'un même atelier ou d'une même réunion.
- Génération automatique d'une newsletter **PDF (A4)** respectant l'identité visuelle institutionnelle, avec QR codes individuels par événement, QR code Facebook en en-tête et affichage systématique du lieu/adresse.

## Architecture du projet

- `import_info_month.py` : authentification OAuth2 auprès de l'API France Travail, récupération des événements du mois et export structuré vers `evenements.csv`.
- `make_pdf.py` : traitement des données CSV, calcul des places restantes, association des descriptions raccourcies, génération des QR codes et compilation du PDF final (`newsletter_cournon.pdf`).
- `test.py` : script de vérification ponctuelle des données retournées par l'API sur un événement donné.
- `description.csv` : descriptions courtes personnalisées, indexées prioritairement par nom normalisé d'événement.
- `fb.url` : URL de la page Facebook de référence.
- `FR.webp`, `ft.webp`, `fb_logo.webp` : ressources graphiques institutionnelles.
## Installation et utilisation

### 1. Préparer l'environnement Python

```bash
python3 -m venv venv
source venv/bin/activate
pip install requests reportlab qrcode pillow
python3 -m venv venv
source venv/bin/activate
pip install requests reportlab qrcode pillow
