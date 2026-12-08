import csv
from datetime import datetime
import os
import re
import tempfile
import unicodedata
from zoneinfo import ZoneInfo
from PIL import Image as PILImage
import qrcode
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

JOURS_FR = [
    "lundi",
    "mardi",
    "mercredi",
    "jeudi",
    "vendredi",
    "samedi",
    "dimanche",
]

MOIS_FR_MIN = {
    1: "janvier",
    2: "février",
    3: "mars",
    4: "avril",
    5: "mai",
    6: "juin",
    7: "juillet",
    8: "août",
    9: "septembre",
    10: "octobre",
    11: "novembre",
    12: "décembre",
}

MOIS_FR_MAJ = {
    1: "JANVIER",
    2: "FÉVRIER",
    3: "MARS",
    4: "AVRIL",
    5: "MAI",
    6: "JUIN",
    7: "JUILLET",
    8: "AOÛT",
    9: "SEPTEMBRE",
    10: "OCTOBRE",
    11: "NOVEMBRE",
    12: "DÉCEMBRE",
}

BLEU_FT = colors.HexColor("#0A1E46")
BLEU_CLAIR = colors.HexColor("#EEF3FA")
CORAIL_FT = colors.HexColor("#E63946")
GRIS_TEXTE = colors.HexColor("#2B2D42")
GRIS_BORDURE = colors.HexColor("#D0D7DE")

ADRESSE_FT_COURNON_DEFAUT = (
    "France Travail Cournon-d'Auvergne — 63800 Cournon-d'Auvergne"
)


def to_int_or_zero(val):
  try:
    return (
        int(str(val).strip())
        if val is not None and str(val).strip() != ""
        else 0
    )
  except (ValueError, TypeError):
    return 0


def format_date_longue_fr(dt):
  """Formate un datetime en 'lundi 08 décembre 2026'."""
  jour_nom = JOURS_FR[dt.weekday()]
  mois_nom = MOIS_FR_MIN[dt.month]
  return f"{jour_nom} {dt.day:02d} {mois_nom} {dt.year}"


def format_places_from_row(row, now_dt):
  """Formate l'état des places physique et distanciel à la date de now_dt (sans l'heure)."""
  p_phys = to_int_or_zero(row.get("places_physique"))
  i_phys = to_int_or_zero(row.get("inscrits_physique"))
  p_dist = to_int_or_zero(row.get("places_distanciel"))
  i_dist = to_int_or_zero(row.get("inscrits_distanciel"))

  # Compatibilité si l'ancien CSV n'avait que nombre_total_dispo / nombre_deja_inscrit
  if (p_phys, i_phys, p_dist, i_dist) == (0, 0, 0, 0) and (
      row.get("nombre_total_dispo") or row.get("nombre_deja_inscrit")
  ):
    p_phys = to_int_or_zero(row.get("nombre_total_dispo"))
    i_phys = to_int_or_zero(row.get("nombre_deja_inscrit"))

  date_str = format_date_longue_fr(now_dt)
  lignes = []

  if p_phys > 0 or i_phys > 0:
    reste_phys = max(0, p_phys - i_phys)
    mot_phys = "place" if reste_phys <= 1 else "places"
    lignes.append(
        f"Physique : {i_phys} inscrit / {p_phys} total "
        f"(il reste {reste_phys} {mot_phys} à la date du {date_str})"
    )

  if p_dist > 0 or i_dist > 0:
    reste_dist = max(0, p_dist - i_dist)
    mot_dist = "place" if reste_dist <= 1 else "places"
    lignes.append(
        f"Distanciel : {i_dist} inscrit / {p_dist} total "
        f"(il reste {reste_dist} {mot_dist} à la date du {date_str})"
    )

  if not lignes:
    lignes.append(
        f"0 inscrit / 0 total (il reste 0 place à la date du {date_str})"
    )

  return "<br/>".join(lignes)


def extract_event_id(url, fallback_index):
  """Extrait l'identifiant numérique depuis l'URL MEE ou utilise l'index de secours."""
  if url:
    match = re.search(r"/(\d+)/?$", str(url).strip())
    if match:
      return match.group(1)
  return str(fallback_index)


def normalize_event_name(name):
  """Normalise un titre d'événement pour faire correspondre les sessions identiques."""
  if not name:
    return ""
  s = " ".join(str(name).strip().lower().split())
  s = unicodedata.normalize("NFD", s)
  s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
  return s


def load_custom_descriptions(desc_csv="description.csv"):
  """Charge les descriptions raccourcies depuis description.csv indexées en priorité par name."""
  by_name = {}
  by_id = {}
  by_index = {}
  if not desc_csv or not os.path.exists(desc_csv):
    return by_name, by_id, by_index

  with open(desc_csv, mode="r", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f, delimiter=";")
    for pos, row in enumerate(reader, start=1):
      ev_id = (row.get("id") or "").strip()
      name = (row.get("name") or "").strip()
      text = (row.get("text") or "").strip()
      entry = {"name": name, "text": text}

      norm_name = normalize_event_name(name)
      if norm_name and norm_name not in by_name:
        by_name[norm_name] = entry
      if ev_id:
        by_id[ev_id] = entry
      by_index[str(pos)] = entry

  return by_name, by_id, by_index


def parse_date_obj(date_text):
  """Extrait un objet datetime depuis une chaîne comme 'Le 04-01-2027 de 09h00 à 12h00'."""
  if not date_text:
    return None
  for part in str(date_text).split():
    morceaux = part.split("-")
    if len(morceaux) == 3 and all(m.isdigit() for m in morceaux):
      jour, mois, annee = int(morceaux[0]), int(morceaux[1]), int(morceaux[2])
      if annee < 100:
        annee += 2000
      try:
        return datetime(annee, mois, jour)
      except ValueError:
        continue
  return None


def format_date_fr(date_text):
  """Transforme une date en 'lundi 4 janvier de 09h00 à 12h00'."""
  if not date_text:
    return "Date à préciser"

  raw = str(date_text).strip()
  dt = parse_date_obj(raw)
  if not dt:
    return raw.replace("-", " ")

  jour_semaine = JOURS_FR[dt.weekday()]
  mois_nom = MOIS_FR_MIN[dt.month]
  date_lisible = f"{jour_semaine} {dt.day} {mois_nom}"

  for sep in (" de ", " à "):
    if sep in raw:
      reste = raw.split(sep, 1)[1].strip()
      return f"{date_lisible}{sep}{reste}"

  return date_lisible


def detect_mois_annee(rows):
  """Détecte le mois et l'année depuis la première ligne du CSV via datetime."""
  if not rows:
    now = datetime.now()
    return f"{MOIS_FR_MAJ[now.month]} {now.year}"

  dt = parse_date_obj(rows[0].get("date", ""))
  if dt:
    return f"{MOIS_FR_MAJ[dt.month]} {dt.year}"
  return "ACTUALITÉS DU MOIS"


def resolve_adresse_affichage(adresse):
  """Retourne l'adresse à afficher (par défaut France Travail Cournon)."""
  adr = " ".join(str(adresse or "").split()).strip()
  if not adr or "agence france travail cournon" in adr.lower():
    return ADRESSE_FT_COURNON_DEFAUT
  return adr


def escape_xml(text):
  """Échappe les caractères spéciaux pour ReportLab Paragraph."""
  return (
      str(text)
      .replace("&", "&")
      .replace("<", "<")
      .replace(">", ">")
  )


def load_fb_url(filepath="fb.url"):
  """Lit l'URL Facebook depuis fb.url si présent."""
  default_url = "https://www.facebook.com/FTravail.GrandClermont"
  if os.path.exists(filepath):
    with open(filepath, "r", encoding="utf-8") as f:
      content = f.read().strip()
      if content:
        return content
  return default_url


def prepare_rl_image(image_path, max_width=None, max_height=None, temp_files=None):
  """Charge une image (y compris .webp) en PNG temporaire pour ReportLab et ajuste les dimensions."""
  if not image_path or not os.path.exists(image_path):
    return None

  pil_img = PILImage.open(image_path)
  if pil_img.mode not in ("RGB", "RGBA"):
    pil_img = pil_img.convert("RGBA")

  tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
  tmp_path = tmp.name
  tmp.close()
  pil_img.save(tmp_path, format="PNG")
  if temp_files is not None:
    temp_files.append(tmp_path)

  orig_w, orig_h = pil_img.size
  ratio = orig_h / float(orig_w) if orig_w else 1.0

  w, h = orig_w, orig_h
  if max_width and max_height:
    w = max_width
    h = w * ratio
    if h > max_height:
      h = max_height
      w = h / ratio if ratio else max_width
  elif max_width:
    w = max_width
    h = w * ratio
  elif max_height:
    h = max_height
    w = h / ratio if ratio else max_height

  return RLImage(tmp_path, width=w, height=h)


def generate_qr_rl_image(url, size_cm=2.2, temp_files=None):
  """Génère un QR code pour l'URL donnée et retourne un RLImage prêt pour ReportLab."""
  if not url:
    return None

  qr = qrcode.QRCode(
      version=1,
      error_correction=qrcode.constants.ERROR_CORRECT_M,
      box_size=6,
      border=1,
  )
  qr.add_data(url)
  qr.make(fit=True)
  qr_img = qr.make_image(fill_color="#0A1E46", back_color="white").convert("RGB")

  tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
  tmp_path = tmp.name
  tmp.close()
  qr_img.save(tmp_path, format="PNG")
  if temp_files is not None:
    temp_files.append(tmp_path)

  return RLImage(tmp_path, width=size_cm * cm, height=size_cm * cm)


def build_newsletter_pdf(
    csv_file="evenements.csv",
    desc_csv="description.csv",
    output_pdf="newsletter_cournon.pdf",
):
  if not os.path.exists(csv_file):
    print(f"Fichier '{csv_file}' introuvable.")
    return

  with open(csv_file, mode="r", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f, delimiter=";")
    rows = list(reader)

  if not rows:
    print("Le fichier CSV est vide, aucun PDF généré.")
    return

  by_name, by_id, by_index = load_custom_descriptions(desc_csv)
  periode_titre = detect_mois_annee(rows)
  fb_url = load_fb_url("fb.url")
  now_dt = datetime.now(ZoneInfo("Europe/Paris"))
  temp_files = []

  try:
    doc = SimpleDocTemplate(
        output_pdf,
        pagesize=A4,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
    )

    styles = getSampleStyleSheet()

    header_title_style = ParagraphStyle(
        "HeaderTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=20,
        textColor=colors.white,
        alignment=TA_CENTER,
    )

    fb_text_style = ParagraphStyle(
        "FbText",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.2,
        leading=10.0,
        textColor=BLEU_FT,
        alignment=TA_RIGHT,
    )

    qr_caption_style = ParagraphStyle(
        "QrCaption",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7.5,
        leading=9.5,
        textColor=BLEU_FT,
        alignment=TA_CENTER,
    )

    event_title_style = ParagraphStyle(
        "EventTitle",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=14.5,
        textColor=BLEU_FT,
        spaceAfter=4,
    )

    event_meta_style = ParagraphStyle(
        "EventMeta",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=13,
        textColor=CORAIL_FT,
        spaceAfter=4,
    )

    event_places_style = ParagraphStyle(
        "EventPlaces",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.8,
        leading=12.2,
        textColor=BLEU_FT,
        spaceAfter=5,
    )

    event_adresse_style = ParagraphStyle(
        "EventAdresse",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=13,
        textColor=BLEU_FT,
        backColor=BLEU_CLAIR,
        borderPadding=(3, 5, 3, 5),
        spaceAfter=5,
    )

    event_desc_style = ParagraphStyle(
        "EventDesc",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13.5,
        textColor=GRIS_TEXTE,
        spaceAfter=5,
    )

    event_link_style = ParagraphStyle(
        "EventLink",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.8,
        leading=12,
        textColor=BLEU_FT,
    )

    footer_style = ParagraphStyle(
        "Footer",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=8.5,
        leading=11,
        textColor=colors.grey,
        alignment=TA_CENTER,
    )

    elements = []

    # Barre des logos institutionnels en haut (FR.webp, ft.webp, fb_logo.webp + QR code & URL)
    img_fr = prepare_rl_image("FR.webp", max_height=1.6 * cm, temp_files=temp_files)
    img_ft_top = prepare_rl_image("ft.webp", max_height=1.5 * cm, temp_files=temp_files)
    img_fb = prepare_rl_image("fb_logo.webp", max_height=1.0 * cm, temp_files=temp_files)
    qr_fb = generate_qr_rl_image(fb_url, size_cm=1.9, temp_files=temp_files)

    safe_fb_href = escape_xml(fb_url)
    safe_fb_label = escape_xml(fb_url)

    fb_info_lines = []
    if img_fb:
      fb_info_lines.append(img_fb)
    fb_info_lines.append(
        Paragraph(
            "<b>Facebook • Scanner ou cliquer</b><br/>"
            f"<link href='{safe_fb_href}' color='#0A1E46'><u>{safe_fb_label}</u></link>",
            fb_text_style,
        )
    )

    fb_right_cell = (
        Table([[fb_info_lines, qr_fb or ""]], colWidths=[6.5 * cm, 2.0 * cm])
    )
    fb_right_cell.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (0, 0), "RIGHT"),
            ("ALIGN", (1, 0), (1, 0), "CENTER"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ])
    )

    top_logos_table = Table(
        [[img_fr or "", img_ft_top or "", fb_right_cell]],
        colWidths=[3.8 * cm, 5.7 * cm, 8.5 * cm],
    )
    top_logos_table.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (0, 0), "LEFT"),
            ("ALIGN", (1, 0), (1, 0), "CENTER"),
            ("ALIGN", (2, 0), (2, 0), "RIGHT"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    elements.append(top_logos_table)

    # Bandeau principal
    banner_data = [[
        Paragraph(
            f"FRANCE TRAVAIL — AGENCE DE COURNON-D'AUVERGNE<br/>"
            f"<font size='12.5'>AGENDA DES ÉVÉNEMENTS • {periode_titre}</font>",
            header_title_style,
        )
    ]]
    banner_table = Table(banner_data, colWidths=[18 * cm])
    banner_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), BLEU_FT),
            ("TOPPADDING", (0, 0), (-1, -1), 12),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ])
    )
    elements.append(banner_table)
    elements.append(Spacer(1, 0.35 * cm))

    elements.append(
        Paragraph(
            "Retrouvez ci-dessous les ateliers, réunions d'information et"
            " rencontres organisés sur le secteur de Cournon-d'Auvergne."
            " Cliquez sur le lien ou scannez le QR code de chaque événement"
            " pour vous inscrire.",
            event_desc_style,
        )
    )
    elements.append(Spacer(1, 0.25 * cm))

    # Cartes d'événements en blanc avec titre en bleu marine et QR code intégré
    for idx, row in enumerate(rows, start=1):
      url = row.get("url", "").strip()
      ev_id = extract_event_id(url, idx)
      row_titre = row.get("titre", "ÉVÉNEMENT").strip()
      norm_titre = normalize_event_name(row_titre)

      custom = (
          by_name.get(norm_titre)
          or by_id.get(ev_id)
          or by_index.get(str(idx))
          or {}
      )

      raw_titre = custom.get("name") or row_titre
      titre = escape_xml(raw_titre.strip().upper())

      raw_date = row.get("date", "Date à préciser").strip()
      date_str = escape_xml(format_date_fr(raw_date))
      lieu = escape_xml(row.get("lieu", "Cournon-d'Auvergne (63800)").strip())
      adresse_affichee = resolve_adresse_affichage(row.get("adresse", ""))
      places_xml = escape_xml(format_places_from_row(row, now_dt)).replace(
          "<br/>", "<br/>"
      )

      raw_desc = (
          custom.get("text")
          if custom.get("text")
          else row.get("resume_description", "")
      )
      desc = escape_xml(raw_desc.strip())

      left_flowables = [
          Paragraph(titre, event_title_style),
          Paragraph(f"Date : {date_str}   |   Lieu : {lieu}", event_meta_style),
          Paragraph(places_xml, event_places_style),
          Paragraph(
              f"Adresse : {escape_xml(adresse_affichee)}", event_adresse_style
          ),
      ]

      if desc:
        left_flowables.append(Paragraph(desc, event_desc_style))

      if url:
        safe_href = escape_xml(url)
        safe_label = escape_xml(url)
        left_flowables.append(
            Paragraph(
                "<b>S'inscrire / Détails :</b> "
                f"<link href='{safe_href}' color='#0A1E46'><u>{safe_label}</u></link>",
                event_link_style,
            )
        )

      qr_img = generate_qr_rl_image(url, size_cm=2.2, temp_files=temp_files)
      if qr_img:
        right_cell = [qr_img, Paragraph("Scanner", qr_caption_style)]
        inner_row = [[left_flowables, right_cell]]
        col_w = [15.1 * cm, 2.7 * cm]
      else:
        inner_row = [[left_flowables]]
        col_w = [17.8 * cm]

      inner_table = Table(inner_row, colWidths=col_w)
      inner_table.setStyle(
          TableStyle([
              ("VALIGN", (0, 0), (-1, -1), "TOP"),
              ("ALIGN", (1, 0), (1, 0), "CENTER"),
              ("LEFTPADDING", (0, 0), (-1, -1), 0),
              ("RIGHTPADDING", (0, 0), (-1, -1), 0),
              ("TOPPADDING", (0, 0), (-1, -1), 0),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
          ])
      )

      card_table = Table([[inner_table]], colWidths=[18 * cm])
      card_table.setStyle(
          TableStyle([
              ("BACKGROUND", (0, 0), (-1, -1), colors.white),
              ("BOX", (0, 0), (-1, -1), 0.8, GRIS_BORDURE),
              ("LINEBEFORE", (0, 0), (0, -1), 3.5, CORAIL_FT),
              ("TOPPADDING", (0, 0), (-1, -1), 9),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
              ("LEFTPADDING", (0, 0), (-1, -1), 11),
              ("RIGHTPADDING", (0, 0), (-1, -1), 9),
          ])
      )

      elements.append(KeepTogether([card_table, Spacer(1, 0.35 * cm)]))

    # Rappel des deux logos (FR.webp et ft.webp) en bas de page
    elements.append(Spacer(1, 0.2 * cm))
    img_fr_bottom = prepare_rl_image(
        "FR.webp", max_height=1.35 * cm, temp_files=temp_files
    )
    img_ft_bottom = prepare_rl_image(
        "ft.webp", max_height=1.25 * cm, temp_files=temp_files
    )
    if img_fr_bottom or img_ft_bottom:
      bottom_logo_table = Table(
          [[img_fr_bottom or "", img_ft_bottom or ""]],
          colWidths=[9 * cm, 9 * cm],
      )
      bottom_logo_table.setStyle(
          TableStyle([
              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("ALIGN", (0, 0), (0, 0), "RIGHT"),
              ("ALIGN", (1, 0), (1, 0), "LEFT"),
              ("LEFTPADDING", (0, 0), (-1, -1), 10),
              ("RIGHTPADDING", (0, 0), (-1, -1), 10),
              ("TOPPADDING", (0, 0), (-1, -1), 4),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
          ])
      )
      elements.append(bottom_logo_table)

    elements.append(
        Paragraph(
            "Agence France Travail de Cournon-d'Auvergne • Retrouvez tous les"
            " événements sur mesevenementsemploi.francetravail.fr",
            footer_style,
        )
    )

    doc.build(elements)
    print(
        f"Newsletter PDF générée avec succès : '{output_pdf}' ({len(rows)}"
        " événements)."
    )
  finally:
    for tmp_path in temp_files:
      if os.path.exists(tmp_path):
        os.remove(tmp_path)


if __name__ == "__main__":
  build_newsletter_pdf()
