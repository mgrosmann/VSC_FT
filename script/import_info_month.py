import base64
import calendar
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import requests

TOKEN_URL = "https://authentification-partenaire.francetravail.io/connexion/oauth2/access_token?realm=/partenaire"
API_BASE_URL = "https://api.francetravail.io/partenaire/evenements/v1"
API_SEARCH_URL = f"{API_BASE_URL}/mee/evenements"
API_DETAIL_URL = f"{API_BASE_URL}/mee/evenement"
SCOPE = "api_evenementsv1 evenements"

DEFAULT_MAX_EVENTS = 8
MAX_MONTHS_AHEAD = 12

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOGIN_JSON = PROJECT_ROOT / "config" / "login.json"
DEFAULT_OPTION_TXT = PROJECT_ROOT / "option.txt"
DEFAULT_OUTPUT_CSV = PROJECT_ROOT / "data" / "evenements.csv"

ADRESSE_AGENCE_COURNON = (
    "Agence France Travail Cournon-d'Auvergne — 63800 Cournon-d'Auvergne"
)


def get_zoneinfo(tz_name="Europe/Paris"):
  """Retourne une ZoneInfo si disponible, sinon le fuseau local Windows/système."""
  key = tz_name or "Europe/Paris"
  try:
    return ZoneInfo(key)
  except ZoneInfoNotFoundError:
    if key != "Europe/Paris":
      try:
        return ZoneInfo("Europe/Paris")
      except ZoneInfoNotFoundError:
        pass
    local_tz = datetime.now().astimezone().tzinfo
    return local_tz


def _extract_pair_from_dict(data):
  if not isinstance(data, dict):
    return None, None
  client_id = data.get("Identifiant client") or data.get("client_id")
  client_secret = data.get("Clé secrète") or data.get("client_secret")
  if client_id and client_secret:
    return str(client_id).strip(), str(client_secret).strip()
  return None, None


def load_credentials(login_path=DEFAULT_LOGIN_JSON):
  """Charge les identifiants depuis la variable d'environnement SECRET_LOGIN (ou config/login.json en local)."""
  raw_secret = os.environ.get("SECRET_LOGIN", "").strip()
  if raw_secret:
    try:
      parsed = json.loads(raw_secret)
      cid, csec = _extract_pair_from_dict(parsed)
      if cid and csec:
        return cid, csec
    except json.JSONDecodeError:
      for sep in (":", "|", ";", ","):
        if sep in raw_secret:
          parts = [p.strip() for p in raw_secret.split(sep, 1)]
          if len(parts) == 2 and parts[0] and parts[1]:
            return parts[0], parts[1]

  path = Path(login_path)
  if path.exists():
    with open(path, "r", encoding="utf-8") as f:
      config = json.load(f)
      cid, csec = _extract_pair_from_dict(config)
      if cid and csec:
        return cid, csec

  raise FileNotFoundError(
      "Identifiants introuvables : définis le secret/variable d'environnement "
      "SECRET_LOGIN ou fournis config/login.json."
  )


def _parse_positive_int(raw_val, source_label):
  cleaned = str(raw_val or "").strip().strip("'\"")
  if not cleaned:
    return None
  try:
    parsed = int(cleaned)
    if parsed > 0:
      return parsed
    print(f"⚠️ Valeur {source_label} non positive ('{cleaned}'), ignorée.")
  except ValueError:
    print(f"⚠️ Valeur {source_label} invalide ('{cleaned}'), ignorée.")
  return None


def load_options(option_path=DEFAULT_OPTION_TXT):
  """Lit option.txt à la racine (date='YYYY-MM-DD' et nb_event='8')."""
  options = {"date": None, "nb_event": None}
  path = Path(option_path)
  if not path.exists():
    return options

  with open(path, "r", encoding="utf-8") as f:
    for raw_line in f:
      line = raw_line.strip()
      if not line or line.startswith("#") or "=" not in line:
        continue
      key, val = line.split("=", 1)
      key = key.strip().lower()
      val = val.strip().strip("'\"")
      if key in ("date", "start_date"):
        options["date"] = val or None
      elif key in ("nb_event", "max_events", "nb_events"):
        parsed_nb = _parse_positive_int(val, "nb_event dans option.txt")
        if parsed_nb is not None:
          options["nb_event"] = parsed_nb

  return options


def resolve_max_events(option_nb_event=None):
  """Détermine le nombre max d'événements : NB_EVENT / arg 2 > option.txt > défaut."""
  env_nb = os.environ.get("NB_EVENT", "").strip()
  if env_nb:
    parsed_env = _parse_positive_int(env_nb, "NB_EVENT")
    if parsed_env is not None:
      return parsed_env

  if len(sys.argv) > 2:
    parsed_arg = _parse_positive_int(sys.argv[2], "argument nb_event")
    if parsed_arg is not None:
      return parsed_arg

  if option_nb_event is not None:
    return option_nb_event

  return DEFAULT_MAX_EVENTS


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
      dt = dt.replace(tzinfo=get_zoneinfo("UTC"))
    return dt.astimezone(tz_local)
  except Exception:
    return None


def get_event_sort_dt(event):
  """Retourne un datetime comparable pour trier les événements chronologiquement."""
  tz_local = get_zoneinfo(event.get("timezone") or "Europe/Paris")
  sessions = event.get("sessions") or []
  if (
      sessions
      and isinstance(sessions[0], dict)
      and sessions[0].get("dateHeureDebut")
  ):
    dt = parse_iso_to_local(sessions[0].get("dateHeureDebut"), tz_local)
    if dt:
      return dt
  dt_ev = parse_iso_to_local(event.get("dateEvenement"), tz_local)
  if dt_ev:
    return dt_ev
  return datetime.max.replace(tzinfo=tz_local)


def format_event_dates(event):
  """Formate la date et les horaires en heure locale (Europe/Paris)."""
  tz_local = get_zoneinfo(event.get("timezone") or "Europe/Paris")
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


def extract_event_type(event):
  """Extrait le type d'événement (ex: Atelier, Réunion d'information)."""
  for key in ("type", "typeEvenement", "libelleTypeEvenement", "categorie"):
    val = event.get(key)
    if isinstance(val, dict):
      val = val.get("libelle") or val.get("nom") or val.get("code")
    if val and str(val).strip():
      return " ".join(str(val).split()).strip()
  return "Non précisé"


def add_months(year, month, delta_months):
  total = (year * 12 + (month - 1)) + delta_months
  new_year = total // 12
  new_month = (total % 12) + 1
  return new_year, new_month


def prompt_start_date(option_date=None):
  """Récupère une date YYYY-MM-DD : START_DATE/CLI > option.txt > saisie/aujourd'hui."""
  today_str = datetime.now(get_zoneinfo("Europe/Paris")).strftime("%Y-%m-%d")

  env_or_arg = os.environ.get("START_DATE", "").strip() or (
      sys.argv[1].strip() if len(sys.argv) > 1 else ""
  )
  if env_or_arg:
    cleaned_env = env_or_arg.strip("'\"")
    try:
      return datetime.strptime(cleaned_env, "%Y-%m-%d").date()
    except ValueError:
      print(
          f"⚠️ Date START_DATE/argument invalide ('{env_or_arg}'), "
          f"vérification de option.txt ou date du jour."
      )

  if option_date:
    try:
      return datetime.strptime(option_date, "%Y-%m-%d").date()
    except ValueError:
      print(
          f"⚠️ Date invalide dans option.txt ('{option_date}'), "
          f"utilisation de la date du jour ({today_str})."
      )
      return datetime.strptime(today_str, "%Y-%m-%d").date()

  if not sys.stdin or not sys.stdin.isatty():
    print(f"Mode non interactif : date de début fixée à {today_str}.")
    return datetime.strptime(today_str, "%Y-%m-%d").date()

  while True:
    try:
      raw = input(
          f"Date de début au format YYYY-MM-DD [défaut: {today_str}] : "
      ).strip()
    except EOFError:
      return datetime.strptime(today_str, "%Y-%m-%d").date()
    target = raw or today_str
    try:
      return datetime.strptime(target, "%Y-%m-%d").date()
    except ValueError:
      print("⚠️ Format invalide. Exemple attendu : 2027-01-04")


def fetch_events_to_csv(output_csv=DEFAULT_OUTPUT_CSV):
  output_csv = Path(output_csv)
  output_csv.parent.mkdir(parents=True, exist_ok=True)

  options = load_options()
  max_events = resolve_max_events(options.get("nb_event"))
  start_date = prompt_start_date(options.get("date"))
  start_dt_local = datetime(
      start_date.year,
      start_date.month,
      start_date.day,
      0,
      0,
      0,
      tzinfo=get_zoneinfo("Europe/Paris"),
  )

  print("\nAuthentification en cours...")
  client_id, client_secret = load_credentials()
  token = get_access_token(client_id, client_secret)

  headers = {
      "Authorization": f"Bearer {token}",
      "Content-Type": "application/json",
      "Accept": "application/json",
  }
  params = {"page": 0, "size": 100}

  collected = []
  seen_ids = set()

  print(
      f"Recherche des {max_events} prochains événements à Cournon (63800) à"
      f" partir du {start_date.isoformat()}..."
  )

  for offset in range(MAX_MONTHS_AHEAD):
    if len(collected) >= max_events:
      break

    yr, mo = add_months(start_date.year, start_date.month, offset)
    _, last_day = calendar.monthrange(yr, mo)
    month_start = f"{yr}-{mo:02d}-01"
    if offset == 0 and start_date.day > 1:
      month_start = start_date.isoformat()
    month_end = f"{yr}-{mo:02d}-{last_day:02d}"

    payload = {
        "dateDebut": month_start,
        "dateFin": month_end,
        "codePostal": ["63800"],
    }

    response = requests.post(
        API_SEARCH_URL, headers=headers, params=params, json=payload
    )
    if response.status_code not in (200, 206):
      print(
          f"⚠️ Erreur API sur {yr}-{mo:02d} ({response.status_code}) :"
          f" {response.text}"
      )
      continue

    results = response.json().get("content", [])
    if not results:
      continue

    for event in results:
      if not is_lieu_cournon(event):
        continue
      ev_dt = get_event_sort_dt(event)
      if ev_dt < start_dt_local:
        continue
      ev_id = str(event.get("id") or "")
      if ev_id and ev_id in seen_ids:
        continue
      if ev_id:
        seen_ids.add(ev_id)
      collected.append((ev_dt, event))

  collected.sort(key=lambda item: item[0])
  selected = [ev for _, ev in collected[:max_events]]

  if not selected:
    print(
        "⚠️ Aucun événement trouvé à Cournon à partir de cette date sur les"
        f" {MAX_MONTHS_AHEAD} prochains mois."
    )
    return

  with open(output_csv, mode="w", encoding="utf-8-sig", newline="") as f:
    writer = csv.writer(f, delimiter=";")
    writer.writerow([
        "titre",
        "type",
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
    for event in selected:
      ev_id = event.get("id")
      detail = get_event_detail(ev_id, headers)
      merged = (
          {**event, **detail}
          if isinstance(detail, dict) and detail
          else event
      )

      titre = merged.get("titre", "Sans titre")
      event_type = extract_event_type(merged)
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
          event_type,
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

  print(f"✅ Succès ! {compteur} événements enregistrés dans '{output_csv}'.")


if __name__ == "__main__":
  fetch_events_to_csv()