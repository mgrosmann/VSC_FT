import base64
import calendar
import csv
from datetime import datetime
import json
import re
from zoneinfo import ZoneInfo
import requests

TOKEN_URL = "https://authentification-partenaire.francetravail.io/connexion/oauth2/access_token?realm=/partenaire"
API_BASE_URL = "https://api.francetravail.io/partenaire/evenements/v1"
API_SEARCH_URL = f"{API_BASE_URL}/mee/evenements"
API_DETAIL_URL = f"{API_BASE_URL}/mee/evenement"
SCOPE = "api_evenementsv1 evenements"

ADRESSE_AGENCE_COURNON = (
    "Agence France Travail Cournon-d'Auvergne — 63800 Cournon-d'Auvergne"
)


def load_credentials():
  with open("login.json", "r", encoding="utf-8") as f:
    config = json.load(f)
    return config.get("Identifiant client"), config.get("Clé secrète")


def get_access_token(client_id, client_secret):
  credentials = f"{client_id}:{client_secret}"
  encoded_credentials = base64.b64encode(credentials.encode()).decode()
  headers = {
      "Content-Type": "application/x-www-form-urlencoded",
      "Authorization": f"Basic {encoded_credentials}",
  }
  data = {"grant_type": "client_credentials", "scope": SCOPE}
  response = requests.post(TOKEN_URL, data=data, headers=headers)
  if response.status_code == 200:
    return response.json().get("access_token")
  raise Exception(
      f"Erreur d'authentification ({response.status_code}) : {response.text}"
  )


def get_event_detail(evenement_id, headers):
  """Appelle GET /mee/evenement/{evenement_id} pour récupérer la fiche détaillée."""
  if not evenement_id:
    return {}
  url = f"{API_DETAIL_URL}/{evenement_id}"
  response = requests.get(url, headers=headers)
  if response.status_code == 200:
    return response.json()
  return {}


def to_int_or_zero(val):
  try:
    return int(val) if val is not None else 0
  except (ValueError, TypeError):
    return 0


def extract_places_4_cols(event):
  """Retourne (places_physique, inscrits_physique, places_distanciel, inscrits_distanciel)."""
  p_phys = event.get("nombrePlaceTotalPresentiel")
  i_phys = event.get("nombreInscritPresentiel")
  p_dist = event.get("nombrePlaceTotalDistance")
  i_dist = event.get("nombreInscritDistance")

  if any(v is not None for v in (p_phys, i_phys, p_dist, i_dist)):
    return (
        to_int_or_zero(p_phys),
        to_int_or_zero(i_phys),
        to_int_or_zero(p_dist),
        to_int_or_zero(i_dist),
    )

  sessions = event.get("sessions") or []
  tot_p_phys = 0
  tot_i_phys = 0
  tot_p_dist = 0
  tot_i_dist = 0

  for s in sessions:
    if not isinstance(s, dict):
      continue
    tot_p_phys += to_int_or_zero(s.get("nombrePlacePresentielSession"))
    tot_i_phys += to_int_or_zero(s.get("nombreInscritPresentielSession"))
    tot_p_dist += to_int_or_zero(s.get("nombrePlaceDistanceSession"))
    tot_i_dist += to_int_or_zero(s.get("nombreInscritDistanceSession"))

  return tot_p_phys, tot_i_phys, tot_p_dist, tot_i_dist


def parse_iso_to_local(raw_dt, tz_local):
  """Parse une date ISO UTC/offset et la convertit vers le fuseau local."""
  if not raw_dt:
    return None
  try:
    dt = datetime.fromisoformat(str(raw_dt).replace("Z", "+00:00"))
    if dt.tzinfo is None:
      dt = dt.replace(tzinfo=ZoneInfo("UTC"))
    return dt.astimezone(tz_local)
  except Exception:
    return None


def format_event_dates(event):
  """Formate la date et les horaires en heure locale (Europe/Paris)."""
  tz_local = ZoneInfo(event.get("timezone") or "Europe/Paris")
  sessions = event.get("sessions") or []

  if (
      sessions
      and isinstance(sessions[0], dict)
      and sessions[0].get("dateHeureDebut")
  ):
    s0 = sessions[0]
    dt_deb = parse_iso_to_local(s0.get("dateHeureDebut"), tz_local)
    dt_fin = parse_iso_to_local(s0.get("dateHeureFin"), tz_local)

    if dt_deb:
      date_f = dt_deb.strftime("%d-%m-%Y")
      h_deb_hhmm = dt_deb.strftime("%H:%M")
      h_deb_fr = dt_deb.strftime("%Hh%M")

      if dt_fin:
        h_fin_hhmm = dt_fin.strftime("%H:%M")
        h_fin_fr = dt_fin.strftime("%Hh%M")
        if h_deb_fr != h_fin_fr:
          return f"Le {date_f} de {h_deb_fr} à {h_fin_fr}", h_deb_hhmm, h_fin_hhmm

      return f"Le {date_f} à {h_deb_fr}", h_deb_hhmm, ""

  dt_ev = parse_iso_to_local(event.get("dateEvenement"), tz_local)
  if dt_ev:
    date_f = dt_ev.strftime("%d-%m-%Y")
    h_deb = (event.get("heureDebut") or "")[:5]
    h_fin = (event.get("heureFin") or "")[:5]
    h_deb_fr = h_deb.replace(":", "h") if h_deb else ""
    h_fin_fr = h_fin.replace(":", "h") if h_fin else ""

    if h_deb_fr and h_fin_fr and h_deb_fr != h_fin_fr:
      return f"Le {date_f} de {h_deb_fr} à {h_fin_fr}", h_deb, h_fin
    if h_deb_fr and h_deb_fr != "00h00":
      return f"Le {date_f} à {h_deb_fr}", h_deb, h_fin
    return f"Le {date_f}", h_deb, h_fin

  return "Date à préciser", "", ""


def extract_lieu_detaille(event):
  """Extrait l'adresse complète après 'Lieu :' ou 'Adresse :' dans deroulement ou description."""
  for champ in ("deroulement", "description"):
    texte = event.get(champ)
    if not texte or not isinstance(texte, str):
      continue

    match = re.search(
        r"\b(?:Lieu|Adresse)\s*:\s*(.+?)(?=\n|\.\s+[A-ZÀ-Ÿ]|\.$|$)",
        texte,
        flags=re.IGNORECASE,
    )
    if match:
      lieu_trouve = " ".join(match.group(1).split()).strip(" -–—.,")
      if lieu_trouve:
        return lieu_trouve

  etab = str(event.get("libelleEtablissement") or "").lower()
  if "cournon" in etab or str(event.get("codePostal") or "").strip() == "63800":
    return ADRESSE_AGENCE_COURNON

  ville = str(event.get("ville") or "Cournon-d'Auvergne").strip()
  cp = str(event.get("codePostal") or "63800").strip()
  return f"{ville} ({cp})"


def is_lieu_cournon(event):
  """Vérifie que l'événement se déroule bien à Cournon (63800)."""
  cp = str(event.get("codePostal") or "").strip()
  ville = str(event.get("ville") or "").lower()
  return cp == "63800" or "cournon" in ville


def fetch_events_to_csv(output_csv="evenements.csv"):
  while True:
    try:
      mois = int(input("Quel mois veux-tu récupérer ? (1 à 12) : ").strip())
      if not 1 <= mois <= 12:
        raise ValueError
      annee = int(input("Pour quelle année ? (ex: 2027) : ").strip())
      break
    except ValueError:
      print("⚠️ Saisis des chiffres valides.")

  _, last_day = calendar.monthrange(annee, mois)
  date_debut = f"{annee}-{mois:02d}-01"
  date_fin = f"{annee}-{mois:02d}-{last_day:02d}"

  print("\nAuthentification en cours...")
  client_id, client_secret = load_credentials()
  token = get_access_token(client_id, client_secret)

  headers = {
      "Authorization": f"Bearer {token}",
      "Content-Type": "application/json",
      "Accept": "application/json",
  }
  params = {"page": 0, "size": 100}
  payload = {
      "dateDebut": date_debut,
      "dateFin": date_fin,
      "codePostal": ["63800"],
  }

  print(
      f"Recherche des événements à Cournon (63800) du {date_debut} au"
      f" {date_fin}..."
  )
  response = requests.post(
      API_SEARCH_URL, headers=headers, params=params, json=payload
  )

  if response.status_code not in (200, 206):
    print(f"❌ Erreur API ({response.status_code}) : {response.text}")
    return

  results = response.json().get("content", [])
  if not results:
    print("⚠️ Aucun événement trouvé pour Cournon sur cette période.")
    return

  with open(output_csv, mode="w", encoding="utf-8-sig", newline="") as f:
    writer = csv.writer(f, delimiter=";")
    writer.writerow([
        "titre",
        "date",
        "heure_debut",
        "heure_fin",
        "agence",
        "lieu",
        "adresse",
        "places_physique",
        "inscrits_physique",
        "places_distanciel",
        "inscrits_distanciel",
        "url",
        "resume_description",
    ])

    compteur = 0
    for event in results:
      if not is_lieu_cournon(event):
        continue

      ev_id = event.get("id")
      detail = get_event_detail(ev_id, headers)
      merged = (
          {**event, **detail}
          if isinstance(detail, dict) and detail
          else event
      )

      titre = merged.get("titre", "Sans titre")
      date_str, h_deb, h_fin = format_event_dates(merged)

      agence = merged.get("libelleEtablissement", "Non précisée")
      ville = merged.get("ville") or "Cournon-d'Auvergne"
      cp = merged.get("codePostal") or "63800"
      lieu_ville = f"{ville} ({cp})"

      adresse = extract_lieu_detaille(merged)
      p_phys, i_phys, p_dist, i_dist = extract_places_4_cols(merged)

      url = merged.get("urlDetailEvenement") or (
          f"https://mesevenementsemploi.francetravail.fr/mes-evenements-emploi/evenement/{ev_id}"
          if ev_id
          else "https://mesevenementsemploi.francetravail.fr"
      )

      raw_desc = merged.get("description", "")
      clean_desc = " ".join(str(raw_desc).split())

      writer.writerow([
          titre,
          date_str,
          h_deb,
          h_fin,
          agence,
          lieu_ville,
          adresse,
          p_phys,
          i_phys,
          p_dist,
          i_dist,
          url,
          clean_desc,
      ])
      compteur += 1

  print(
      f"✅ Succès ! {compteur} événements à Cournon enregistrés dans"
      f" '{output_csv}'."
  )


if __name__ == "__main__":
  fetch_events_to_csv()
