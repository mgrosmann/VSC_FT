# Newsletter Événements — France Travail Cournon-d'Auvergne (63800)

Génération automatique de la newsletter PDF (`newsletter_cournon.pdf`) et mise à jour des fichiers CSV (`data/evenements.csv` et `data/description.csv`) via **GitHub Actions**.

---

## Comment générer la newsletter (pour les VSC)

Aucune installation locale ni connexion manuelle à l'API France Travail n'est requise.

1. Ouvrir le dépôt sur **GitHub** et aller dans l'onglet **Actions**.
2. Sélectionner le workflow **Generer la newsletter PDF** dans la colonne de gauche.
3. Cliquer sur **Run workflow** (vérifier que la branche `main` est sélectionnée).
4. Renseigner les paramètres :
   - **`start_date`** *(optionnel)* : date de début au format `YYYY-MM-DD` (ex. `2027-01-01`). Si laissé vide, la date du jour est utilisée.
   - **`nb_event`** *(optionnel)* : nombre d'événements maximum à récupérer (ex. `8`). Si laissé vide, la valeur par défaut (`8`) est utilisée.
5. Cliquer sur **Run workflow** et attendre la fin de l'exécution.
6. Télécharger l'archive **newsletter_cournon** dans la section **Artifacts** du run terminé (ou récupérer les CSV directement mis à jour sur le dépôt).

---

## Structure du projet

- `.github/workflows/generate_pdf.yml` : workflow GitHub Actions (`workflow_dispatch`) qui exécute les scripts, met à jour les CSV sur le dépôt et publie les artifacts.
- `script/import_info_month.py` : interroge l'API Événements France Travail sur le code postal `63800` à partir de `START_DATE` dans la limite de `NB_EVENT`, puis génère `data/evenements.csv`.
- `script/get_description.py` : ajoute à `data/description.csv` les nouveaux titres absents de ce fichier sans écraser les descriptions existantes.
- `script/make_pdf.py` : génère `newsletter_cournon.pdf` (regroupement des créneaux par événement, mise en valeur des dates/horaires, QR codes d'inscription, en-tête répété et rappel de fin en bas de la dernière page).
- `data/evenements.csv` : liste des événements récupérés (séparateur `;`).
- `data/description.csv` : descriptions personnalisées/raccourcies par titre d'événement (`name;text`, séparateur `;`).
- `config/fb.url` : URL de la page Facebook affichée avec son QR code dans l'en-tête.
- `picture/` : visuels et logos (`FR.webp`, `ft.webp`, `fb_logo.webp`).

---


## Prérequis techniques (exécution locale ou maintenance)

- **Python 3.11+**
- Dépendances : `requests`, `qrcode`, `Pillow`, `reportlab`
- Identifiants API : secret GitHub `SECRET_LOGIN` dans le workflow.
