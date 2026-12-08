import csv
import os
import re


def extract_event_id(url, fallback_index):
  """Extrait l'identifiant numérique depuis l'URL MEE ou utilise l'index de secours."""
  if url:
    match = re.search(r"/(\d+)/?$", str(url).strip())
    if match:
      return match.group(1)
  return str(fallback_index)


def generate_descriptions_csv(
    input_csv="evenements.csv", output_csv="description.csv"
):
  if not os.path.exists(input_csv):
    print(f"Fichier '{input_csv}' introuvable.")
    return

  existing_by_id = {}
  if os.path.exists(output_csv):
    with open(output_csv, mode="r", encoding="utf-8-sig", newline="") as f:
      reader = csv.DictReader(f, delimiter=";")
      for row in reader:
        ev_id = (row.get("id") or "").strip()
        if ev_id:
          existing_by_id[ev_id] = row

  with open(input_csv, mode="r", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f, delimiter=";")
    events = list(reader)

  if not events:
    print("Aucun événement trouvé dans le CSV source.")
    return

  with open(output_csv, mode="w", encoding="utf-8-sig", newline="") as f:
    writer = csv.writer(f, delimiter=";")
    writer.writerow(["id", "name", "text"])

    for idx, ev in enumerate(events, start=1):
      ev_id = extract_event_id(ev.get("url", ""), idx)
      name = " ".join((ev.get("titre") or "Sans titre").split()).strip()
      raw_text = " ".join((ev.get("resume_description") or "").split()).strip()

      # Préserve une description déjà éditée manuellement si l'ID existe déjà
      if ev_id in existing_by_id:
        kept_name = (existing_by_id[ev_id].get("name") or "").strip() or name
        kept_text = (existing_by_id[ev_id].get("text") or "").strip()
        text_to_write = kept_text if kept_text else raw_text
        writer.writerow([ev_id, kept_name, text_to_write])
      else:
        writer.writerow([ev_id, name, raw_text])

  print(
      f"Fichier '{output_csv}' généré/mis à jour avec {len(events)} entrées"
      " (id;name;text)."
  )


if __name__ == "__main__":
  generate_descriptions_csv()
