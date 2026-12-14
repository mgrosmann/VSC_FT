import base64
from datetime import datetime
import json
import os
import sys
from zoneinfo import ZoneInfo
import requests

LOGIN_FILE = "config/login.json"
DEFAULT_EVENT_ID = "809539"
TOKEN_URL = "https://authentification-partenaire.francetravail.io/connexion/oauth2/access_token?realm=/partenaire"
API_DETAIL_URL = (
    "https://api.francetravail.io/partenaire/evenements/v1/mee/evenement"
)
SCOPE = "api_evenementsv1 evenements"


def load_credentials(filepath=LOGIN_FILE):
  if not os.path.exists(filepath):
    raise FileNotFoundError(f"Fichier '{filepath}' introuvable.")

  with open(filepath, "r", encoding="utf-8") as f:
    creds = json.load(f)

  client_id = (
      creds.get("Identifiant client")
      or creds.get("client_id")
      or ""
  ).strip()
  client_secret = (
      creds.get("Clé secrète")
      or creds.get("client_secret")
      or ""
  ).strip()

  if not client_id or not client_secret:
    raise ValueError(
        "Identifiant client ou Clé secrète manquant dans login.json."
    )

  return client_id, client_secret


def get_access_token(client_id, client_secret):
  credentials = f"{client_id}:{client_secret}"
  encoded = base64.b64encode(credentials.encode("utf-8")).decode("ascii")
  resp = requests.post(
      TOKEN_URL,
      data={"grant_type": "client_credentials", "scope": SCOPE},
      headers={
          "Content-Type": "application/x-www-form-urlencoded",
          "Authorization": f"Basic {encoded}",
      },
      timeout=15,
  )
  resp.raise_for_status()
  return resp.json()["access_token"]


def to_paris_str(raw_dt):
  if not raw_dt:
    return "N/A"
  try:
    dt = datetime.fromisoformat(str(raw_dt).replace("Z", "+00:00"))
    if dt.tzinfo is None:
      dt = dt.replace(tzinfo=ZoneInfo("UTC"))
    return dt.astimezone(ZoneInfo("Europe/Paris")).strftime(
        "%Y-%m-%d %H:%M:%S %Z"
    )
  except Exception:
    return str(raw_dt)


def main():
  event_id = (
      sys.argv[1].strip()
      if len(sys.argv) > 1 and sys.argv[1].strip()
      else DEFAULT_EVENT_ID
  )

  client_id, client_secret = load_credentials()
  token = get_access_token(client_id, client_secret)

  url = f"{API_DETAIL_URL}/{event_id}"
  resp = requests.get(
      url,
      headers={
          "Authorization": f"Bearer {token}",
          "Accept": "application/json",
      },
      timeout=15,
  )

  print("URL         :", url)
  print("Status HTTP :", resp.status_code)
  resp.raise_for_status()

  data = resp.json()
  print("ID          :", data.get("id"))
  print("Titre       :", data.get("titre"))
  print("Date event  :", to_paris_str(data.get("dateEvenement")))
  print("Début (Paris):", to_paris_str(data.get("dateDebut")))
  print("Fin (Paris)  :", to_paris_str(data.get("dateFin")))
  print("Établissement:", data.get("libelleEtablissement"))
  print(
      "Lieu / CP   :",
      data.get("ville"),
      "/",
      data.get("codePostal"),
  )
  print("\n--- DÉTAIL COMPLET (JSON) ---")
  print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
  main()
