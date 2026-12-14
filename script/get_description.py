import csv
from pathlib import Path
import unicodedata

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_CSV = PROJECT_ROOT / "data" / "evenements.csv"
DEFAULT_OUTPUT_CSV = PROJECT_ROOT / "data" / "description.csv"


def normalize_name(name):
  """Normalise un titre pour vérifier s'il est déjà présent dans description.csv."""
  if not name:
    return ""
  s = " ".join(str(name).strip().lower().split())
  s = unicodedata.normalize("NFD", s)
  s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
  return s


def append_missing_descriptions(
    input_csv=DEFAULT_INPUT_CSV, output_csv=DEFAULT_OUTPUT_CSV
):
  input_path = Path(input_csv)
  output_path = Path(output_csv)
  output_path.parent.mkdir(parents=True, exist_ok=True)

  if not input_path.exists():
    print(f"Fichier '{input_path}' introuvable.")
    return

  existing_names = set()
  file_exists = output_path.exists() and output_path.stat().st_size > 0

  if file_exists:
    with open(output_path, mode="r", encoding="utf-8-sig", newline="") as f:
      reader = csv.DictReader(f, delimiter=";")
      for row in reader:
        norm = normalize_name(row.get("name"))
        if norm:
          existing_names.add(norm)

  with open(input_path, mode="r", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f, delimiter=";")
    events = list(reader)

  if not events:
    print("Aucun événement trouvé dans le CSV source.")
    return

  new_entries = []
  seen_in_batch = set()

  for ev in events:
    name = " ".join((ev.get("titre") or "Sans titre").split()).strip()
    norm = normalize_name(name)
    if not norm or norm in existing_names or norm in seen_in_batch:
      continue

    text = " ".join((ev.get("resume_description") or "").split()).strip()
    new_entries.append((name, text))
    seen_in_batch.add(norm)

  nb_nouveaux = len(new_entries)
  if nb_nouveaux == 0:
    print(
        f"Il y a 0 name nouveau. Aucune modification nécessaire dans '{output_path}'."
    )
    return

  mode = "a" if file_exists else "w"
  with open(output_path, mode=mode, encoding="utf-8-sig", newline="") as f:
    writer = csv.writer(f, delimiter=";")
    if not file_exists:
      writer.writerow(["name", "text"])
    for name, text in new_entries:
      writer.writerow([name, text])

  print(
      f"Il y a {nb_nouveaux} name nouveau(x) ajouté(s) dans '{output_path}'."
  )
  for name, _ in new_entries:
    print(f"  - {name}")
  print(
      "Vous pouvez ouvrir 'data\\description.csv' avec Bloc-notes ou Excel pour"
      " raccourcir les descriptions avant de générer le PDF."
  )


if __name__ == "__main__":
  append_missing_descriptions()
