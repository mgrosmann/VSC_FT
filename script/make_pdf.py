import csv
from datetime import datetime
import os
from pathlib import Path
import re
import tempfile
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from PIL import Image as PILImage
import qrcode
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CONFIG_DIR = PROJECT_ROOT / "config"
PICTURE_DIR = PROJECT_ROOT / "picture"

DEFAULT_CSV_FILE = DATA_DIR / "evenements.csv"
DEFAULT_DESC_CSV = DATA_DIR / "description.csv"
DEFAULT_FB_URL_FILE = CONFIG_DIR / "fb.url"
DEFAULT_OUTPUT_PDF = PROJECT_ROOT / "newsletter_cournon.pdf"

ESPACE_ENTRE_BLOCS_CM = 1.15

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
JAUNE_DOUX = colors.HexColor("#FFF3CD")
GRIS_TEXTE = colors.HexColor("#2B2D42")
GRIS_BORDURE = colors.HexColor("#D0D7DE")

ADRESSE_FT_COURNON_DEFAUT = (
    "France Travail Cournon-d'Auvergne — 63800 Cournon-d'Auvergne"
)

FOOTER_TEXT = (
    "Agence France Travail de Cournon-d'Auvergne • Retrouvez tous les"
    " événements sur mesevenementsemploi.francetravail.fr"
)


def get_paris_tz():
  try:
    return ZoneInfo("Europe/Paris")
  except ZoneInfoNotFoundError:
    return datetime.now().astimezone().tzinfo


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
  jour_nom = JOURS_FR[dt.weekday()]
  mois_nom = MOIS_FR_MIN[dt.month]
  return f"{jour_nom} {dt.day:02d} {mois_nom} {dt.year}"


def format_date_heure_fr(dt):
  return f"{format_date_longue_fr(dt)} à {dt.hour:02d}h{dt.minute:02d}"


def format_places_from_row(row, now_dt):
  p_phys = to_int_or_zero(row.get("places_physique"))
  i_phys = to_int_or_zero(row.get("inscrits_physique"))
  p_dist = to_int_or_zero(row.get("places_distanciel"))
  i_dist = to_int_or_zero(row.get("inscrits_distanciel"))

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
  if url:
    match = re.search(r"/(\d+)/?$", str(url).strip())
    if match:
      return match.group(1)
  return str(fallback_index)


def normalize_event_name(name):
  if not name:
    return ""
  s = " ".join(str(name).strip().lower().split())
  s = unicodedata.normalize("NFD", s)
  s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
  return s


def load_custom_descriptions(desc_csv=DEFAULT_DESC_CSV):
  by_name = {}
  by_id = {}
  by_index = {}
  desc_path = Path(desc_csv) if desc_csv else None
  if not desc_path or not desc_path.exists():
    return by_name, by_id, by_index

  with open(desc_path, mode="r", encoding="utf-8-sig", newline="") as f:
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


def escape_xml(text):
  return (
      str(text)
      .replace("&", "&amp;")
      .replace("<", "&lt;")
      .replace(">", "&gt;")
  )


def format_date_fr(date_text):
  """Formate la date et l'horaire pour qu'ils ressortent visuellement."""
  if not date_text:
    return '<font color="#E63946"><b>Date à préciser</b></font>'

  raw = str(date_text).strip()
  dt = parse_date_obj(raw)
  if not dt:
    return f'<font color="#E63946"><b>{escape_xml(raw.replace("-", " "))}</b></font>'

  jour_semaine = JOURS_FR[dt.weekday()]
  mois_nom = MOIS_FR_MIN[dt.month]
  date_lisible = f"{jour_semaine} {dt.day} {mois_nom}"

  reste_horaire = ""
  for sep in (" de ", " à "):
    if sep in raw:
      reste_horaire = f"{sep}{raw.split(sep, 1)[1].strip()}"
      break

  date_xml = escape_xml(date_lisible.upper())
  horaire_xml = escape_xml(reste_horaire)
  return (
      f'<font size="10.2" color="#E63946"><b><u>{date_xml}</u></b></font>'
      f'<font size="9.5" color="#0A1E46"><b>{horaire_xml}</b></font>'
  )


def detect_mois_annee(rows):
  if not rows:
    now = datetime.now()
    return f"{MOIS_FR_MAJ[now.month]} {now.year}"

  dt = parse_date_obj(rows[0].get("date", ""))
  if dt:
    return f"{MOIS_FR_MAJ[dt.month]} {dt.year}"
  return "ACTUALITÉS DU MOIS"


def resolve_adresse_affichage(adresse):
  adr = " ".join(str(adresse or "").split()).strip()
  if not adr or "agence france travail cournon" in adr.lower():
    return ADRESSE_FT_COURNON_DEFAUT
  return adr


def normalize_adresse_key(adresse_affichee):
  return " ".join(str(adresse_affichee or "").lower().split()).strip()


def load_fb_url(filepath=DEFAULT_FB_URL_FILE):
  default_url = "https://www.facebook.com/FTravail.GrandClermont"
  fb_path = Path(filepath)
  if fb_path.exists():
    content = fb_path.read_text(encoding="utf-8").strip()
    if content:
      return content
  return default_url


def prepare_rl_image(image_path, max_width=None, max_height=None, temp_files=None):
  img_path = Path(image_path) if image_path else None
  if not img_path or not img_path.exists():
    return None

  pil_img = PILImage.open(img_path)
  if pil_img.mode not in ("RGB", "RGBA"):
    pil_img = pil_img.convert("RGBA")

  orig_w, orig_h = pil_img.size
  if orig_w <= 0 or orig_h <= 0:
    return None

  tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
  tmp_path = tmp.name
  tmp.close()
  pil_img.save(tmp_path, format="PNG")
  if temp_files is not None:
    temp_files.append(tmp_path)

  ratio = orig_h / float(orig_w)

  w, h = float(orig_w), float(orig_h)
  if max_width and max_height:
    w = float(max_width)
    h = w * ratio
    if h > max_height:
      h = float(max_height)
      w = h / ratio
  elif max_width:
    w = float(max_width)
    h = w * ratio
  elif max_height:
    h = float(max_height)
    w = h / ratio

  return RLImage(tmp_path, width=w, height=h)


def generate_qr_rl_image(url, size_cm=1.55, temp_files=None):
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


def group_rows_by_type_and_name(rows):
  grouped_by_type = {}
  for orig_idx, row in enumerate(rows, start=1):
    raw_type = " ".join((row.get("type") or "").split()).strip()
    type_label = raw_type if raw_type else "Autre"

    raw_titre = " ".join((row.get("titre") or "ÉVÉNEMENT").split()).strip()
    norm_key = normalize_event_name(raw_titre) or f"__idx_{orig_idx}"

    by_name_map = grouped_by_type.setdefault(type_label, {})
    if norm_key not in by_name_map:
      by_name_map[norm_key] = {
          "display_name": raw_titre,
          "sessions": [],
      }
    by_name_map[norm_key]["sessions"].append((orig_idx, row))
  return grouped_by_type


def _make_card_table(card_rows, num_session_rows, *_):
  card_table = Table(card_rows, colWidths=[16.4 * cm, 2.2 * cm], repeatRows=0)
  style_cmds = [
      ("BACKGROUND", (0, 0), (-1, -1), colors.white),
      ("BOX", (0, 0), (-1, -1), 0.7, GRIS_BORDURE),
      ("LINEBEFORE", (0, 0), (0, -1), 3.0, CORAIL_FT),
      ("VALIGN", (0, 0), (-1, -1), "TOP"),
      ("ALIGN", (1, 0), (1, -1), "CENTER"),
      ("SPAN", (0, 0), (1, 0)),
      ("TOPPADDING", (0, 0), (-1, -1), 4.5),
      ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
      ("LEFTPADDING", (0, 0), (-1, -1), 9),
      ("RIGHTPADDING", (0, 0), (-1, -1), 7),
  ]

  for s_idx in range(num_session_rows):
    row_i = 1 + s_idx
    if s_idx > 0:
      style_cmds.append(
          ("LINEABOVE", (0, row_i), (1, row_i), 0.4, GRIS_BORDURE)
      )

  card_table.setStyle(TableStyle(style_cmds))
  return card_table


class _NumberedCanvas(canvas.Canvas):
  """Canvas permettant d'afficher le rappel en fin de dernière page."""

  def __init__(self, *args, footer_draw_fn=None, **kwargs):
    super().__init__(*args, **kwargs)
    self._saved_page_states = []
    self._footer_draw_fn = footer_draw_fn

  def showPage(self):
    self._saved_page_states.append(dict(self.__dict__))
    self._startPage()

  def save(self):
    num_pages = len(self._saved_page_states)
    for state in self._saved_page_states:
      self.__dict__.update(state)
      is_last_page = self._pageNumber == num_pages
      if is_last_page and callable(self._footer_draw_fn):
        self._footer_draw_fn(self)
      super().showPage()
    super().save()


def build_newsletter_pdf(
    csv_file=DEFAULT_CSV_FILE,
    desc_csv=DEFAULT_DESC_CSV,
    output_pdf=DEFAULT_OUTPUT_PDF,
):
  csv_path = Path(csv_file)
  out_path = Path(output_pdf)
  out_path.parent.mkdir(parents=True, exist_ok=True)

  if not csv_path.exists():
    print(f"Fichier '{csv_path}' introuvable.")
    return

  with open(csv_path, mode="r", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f, delimiter=";")
    rows = list(reader)

  if not rows:
    print("Le fichier CSV est vide, aucun PDF généré.")
    return

  by_name, by_id, by_index = load_custom_descriptions(desc_csv)
  periode_titre = detect_mois_annee(rows)
  fb_url = load_fb_url(DEFAULT_FB_URL_FILE)
  now_dt = datetime.now(get_paris_tz())
  temp_files = []

  try:
    page_w = 18.6 * cm
    top_margin_cm = 1.65
    bottom_margin_cm = 2.05

    styles = getSampleStyleSheet()

    header_title_style = ParagraphStyle(
        "HeaderTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=13.5,
        leading=16.5,
        textColor=colors.white,
        alignment=TA_CENTER,
    )

    fb_text_style = ParagraphStyle(
        "FbText",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=6.3,
        leading=8.5,
        textColor=BLEU_FT,
        alignment=TA_RIGHT,
    )

    qr_caption_style = ParagraphStyle(
        "QrCaption",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=6.8,
        leading=8.5,
        textColor=BLEU_FT,
        alignment=TA_CENTER,
    )

    type_section_style = ParagraphStyle(
        "TypeSection",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.2,
        leading=12.8,
        textColor=BLEU_FT,
        spaceBefore=0,
        spaceAfter=0,
    )

    event_title_style = ParagraphStyle(
        "EventTitle",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=13.0,
        textColor=BLEU_FT,
        spaceAfter=2,
    )

    event_adresse_top_style = ParagraphStyle(
        "EventAdresseTop",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.3,
        leading=10.6,
        textColor=BLEU_FT,
        backColor=BLEU_CLAIR,
        borderPadding=(2, 5, 2, 5),
        spaceAfter=2.5,
    )

    event_desc_top_style = ParagraphStyle(
        "EventDescTop",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11.0,
        textColor=GRIS_TEXTE,
        spaceAfter=2.5,
    )

    creneaux_header_style = ParagraphStyle(
        "CreneauxHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.6,
        leading=11.0,
        textColor=CORAIL_FT,
        spaceAfter=2,
    )

    session_meta_style = ParagraphStyle(
        "SessionMeta",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9.3,
        leading=12.5,
        textColor=BLEU_FT,
        backColor=JAUNE_DOUX,
        borderPadding=(2.5, 6, 2.5, 6),
        spaceAfter=2.5,
    )

    event_places_style = ParagraphStyle(
        "EventPlaces",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.1,
        leading=10.3,
        textColor=BLEU_FT,
        spaceAfter=2,
    )

    top_info_style = ParagraphStyle(
        "TopInfo",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.3,
        leading=10.8,
        textColor=GRIS_TEXTE,
        backColor=BLEU_CLAIR,
        borderPadding=(4, 7, 4, 7),
    )

    event_link_style = ParagraphStyle(
        "EventLink",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.9,
        leading=10.2,
        textColor=BLEU_FT,
        spaceAfter=1,
    )

    img_fr = prepare_rl_image(
        PICTURE_DIR / "FR.webp", max_height=1.25 * cm, temp_files=temp_files
    )
    img_ft_top = prepare_rl_image(
        PICTURE_DIR / "ft.webp", max_height=1.15 * cm, temp_files=temp_files
    )
    img_fb = prepare_rl_image(
        PICTURE_DIR / "fb_logo.webp", max_height=0.8 * cm, temp_files=temp_files
    )
    qr_fb = generate_qr_rl_image(fb_url, size_cm=1.5, temp_files=temp_files)

    img_fr_repeat = prepare_rl_image(
        PICTURE_DIR / "FR.webp", max_height=0.95 * cm, temp_files=temp_files
    )
    img_ft_repeat = prepare_rl_image(
        PICTURE_DIR / "ft.webp", max_height=0.9 * cm, temp_files=temp_files
    )

    img_fr_bottom = prepare_rl_image(
        PICTURE_DIR / "FR.webp", max_height=1.0 * cm, temp_files=temp_files
    )
    img_ft_bottom = prepare_rl_image(
        PICTURE_DIR / "ft.webp", max_height=0.95 * cm, temp_files=temp_files
    )

    def draw_repeated_top_logos(canv, doc_obj):
      """Dessine le même rappel de logos en haut de chaque page (dès la page 2)."""
      canv.saveState()
      left_x = doc_obj.leftMargin
      right_x = doc_obj.leftMargin + page_w
      y_top = doc_obj.pagesize[1] - 0.45 * cm

      if img_fr_repeat and getattr(img_fr_repeat, "filename", None):
        w, h = img_fr_repeat.drawWidth, img_fr_repeat.drawHeight
        canv.drawImage(
            img_fr_repeat.filename,
            left_x,
            y_top - h,
            width=w,
            height=h,
            mask="auto",
        )
      if img_ft_repeat and getattr(img_ft_repeat, "filename", None):
        w, h = img_ft_repeat.drawWidth, img_ft_repeat.drawHeight
        canv.drawImage(
            img_ft_repeat.filename,
            right_x - w,
            y_top - h,
            width=w,
            height=h,
            mask="auto",
        )

      canv.setStrokeColor(GRIS_BORDURE)
      canv.setLineWidth(0.5)
      canv.line(left_x, y_top - 1.05 * cm, right_x, y_top - 1.05 * cm)
      canv.restoreState()

    def draw_last_page_footer(canv):
      """Dessine le rappel de fin ancré tout en bas de la dernière page."""
      canv.saveState()
      left_x = 1.2 * cm
      center_x = left_x + page_w / 2.0
      y_text = 0.45 * cm
      y_logos = 0.75 * cm

      canv.setFont("Helvetica-Oblique", 7.8)
      canv.setFillColor(colors.grey)
      canv.drawCentredString(center_x, y_text, FOOTER_TEXT)

      gap = 0.4 * cm
      w_fr = img_fr_bottom.drawWidth if img_fr_bottom else 0.0
      h_fr = img_fr_bottom.drawHeight if img_fr_bottom else 0.0
      w_ft = img_ft_bottom.drawWidth if img_ft_bottom else 0.0
      h_ft = img_ft_bottom.drawHeight if img_ft_bottom else 0.0

      if img_fr_bottom and getattr(img_fr_bottom, "filename", None):
        canv.drawImage(
            img_fr_bottom.filename,
            center_x - gap / 2.0 - w_fr,
            y_logos,
            width=w_fr,
            height=h_fr,
            mask="auto",
        )
      if img_ft_bottom and getattr(img_ft_bottom, "filename", None):
        canv.drawImage(
            img_ft_bottom.filename,
            center_x + gap / 2.0,
            y_logos,
            width=w_ft,
            height=h_ft,
            mask="auto",
        )
      canv.restoreState()

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        rightMargin=1.2 * cm,
        leftMargin=1.2 * cm,
        topMargin=top_margin_cm * cm,
        bottomMargin=bottom_margin_cm * cm,
    )

    elements = []

    safe_fb_href = escape_xml(fb_url)
    safe_fb_label = escape_xml(fb_url)

    fb_info_lines = []
    if img_fb:
      fb_info_lines.append(img_fb)
    fb_info_lines.append(
        Paragraph(
            "<b>Facebook • Scanner ou cliquer</b><br/>"
            f'<link href="{safe_fb_href}" color="#0A1E46"><u>{safe_fb_label}</u></link>',
            fb_text_style,
        )
    )

    fb_right_cell = Table(
        [[fb_info_lines, "", qr_fb or ""]],
        colWidths=[6.9 * cm, 0.35 * cm, 1.65 * cm],
    )
    fb_right_cell.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (0, 0), "RIGHT"),
            ("ALIGN", (2, 0), (2, 0), "CENTER"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ])
    )

    top_logos_table = Table(
        [[img_fr or "", img_ft_top or "", fb_right_cell]],
        colWidths=[3.5 * cm, 6.2 * cm, 8.9 * cm],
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
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    elements.append(top_logos_table)

    banner_data = [[
        Paragraph(
            "FRANCE TRAVAIL — AGENCE DE COURNON-D'AUVERGNE<br/>"
            f'<font size="10.5">AGENDA DES ÉVÉNEMENTS À VENIR • {escape_xml(periode_titre)}</font>',
            header_title_style,
        )
    ]]
    banner_table = Table(banner_data, colWidths=[page_w])
    banner_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), BLEU_FT),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ])
    )
    elements.append(banner_table)
    elements.append(Spacer(1, 0.16 * cm))

    releve_str = escape_xml(format_date_heure_fr(now_dt))
    elements.append(
        Paragraph(
            "Retrouvez ci-dessous les ateliers, réunions d'information et"
            " rencontres organisés sur le secteur de Cournon-d'Auvergne."
            " Cliquez sur le lien ou scannez simplement le QR code de chaque"
            " créneau pour vous inscrire.<br/>"
            '<b><font color="#0A1E46">État des lieux des places disponibles'
            f" relevé le {releve_str} — susceptible de changer selon les"
            " inscriptions.</font></b>",
            top_info_style,
        )
    )
    elements.append(Spacer(1, 0.14 * cm))

    grouped_by_type = group_rows_by_type_and_name(rows)
    for type_label, events_by_name in grouped_by_type.items():
      section_header = Table(
          [[Paragraph(escape_xml(type_label.upper()), type_section_style)]],
          colWidths=[page_w],
      )
      section_header.setStyle(
          TableStyle([
              ("BACKGROUND", (0, 0), (-1, -1), BLEU_CLAIR),
              ("LINEBEFORE", (0, 0), (0, -1), 3.5, BLEU_FT),
              ("LEFTPADDING", (0, 0), (-1, -1), 8),
              ("RIGHTPADDING", (0, 0), (-1, -1), 8),
              ("TOPPADDING", (0, 0), (-1, -1), 3.5),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
          ])
      )

      for card_pos, (_, event_group) in enumerate(events_by_name.items()):
        sessions = event_group["sessions"]
        first_idx, first_row = sessions[0]
        first_url = (first_row.get("url") or "").strip()
        first_ev_id = extract_event_id(first_url, first_idx)
        row_titre = (
            first_row.get("titre") or event_group["display_name"] or "ÉVÉNEMENT"
        ).strip()
        norm_titre = normalize_event_name(row_titre)

        custom = (
            by_name.get(norm_titre)
            or by_id.get(first_ev_id)
            or by_index.get(str(first_idx))
            or {}
        )

        raw_titre = custom.get("name") or row_titre
        titre = escape_xml(raw_titre.strip().upper())

        raw_desc = (
            custom.get("text")
            if custom.get("text")
            else (first_row.get("resume_description") or "")
        )
        desc = escape_xml(raw_desc.strip())

        nb_creneaux = len(sessions)
        mot_creneau = "créneau" if nb_creneaux <= 1 else "créneaux"

        adresses_affichee_liste = [
            resolve_adresse_affichage(r.get("adresse", "")) for _, r in sessions
        ]
        adresses_normalisees = [
            normalize_adresse_key(a) for a in adresses_affichee_liste
        ]
        adresse_commune = len(set(adresses_normalisees)) == 1
        adresse_unique_affichee = adresses_affichee_liste[0]

        intro_bloc = [Paragraph(titre, event_title_style)]
        if adresse_commune:
          intro_bloc.append(
              Paragraph(
                  f"Adresse : {escape_xml(adresse_unique_affichee)}",
                  event_adresse_top_style,
              )
          )
        if desc:
          intro_bloc.append(Paragraph(desc, event_desc_top_style))
        intro_bloc.append(
            Paragraph(
                f"Il y a {nb_creneaux} {mot_creneau} disponible"
                f"{'s' if nb_creneaux > 1 else ''} :",
                creneaux_header_style,
            )
        )

        session_rows_built = []
        for s_num, (idx, row) in enumerate(sessions, start=1):
          url = (row.get("url") or "").strip()
          raw_date = (row.get("date") or "Date à préciser").strip()
          date_badge_xml = format_date_fr(raw_date)
          adresse_affichee = resolve_adresse_affichage(row.get("adresse", ""))
          places_xml = "<br/>".join(
              escape_xml(part)
              for part in format_places_from_row(row, now_dt).split("<br/>")
          )

          session_left = [
              Paragraph(
                  f"• Créneau {s_num} : {date_badge_xml}",
                  session_meta_style,
              ),
              Paragraph(places_xml, event_places_style),
          ]
          if not adresse_commune:
            session_left.append(
                Paragraph(
                    f"Adresse : {escape_xml(adresse_affichee)}",
                    event_adresse_top_style,
                )
            )
          if url:
            safe_href = escape_xml(url)
            safe_label = escape_xml(url)
            session_left.append(
                Paragraph(
                    "<b>Inscription créneau :</b> "
                    f'<link href="{safe_href}" color="#0A1E46"><u>{safe_label}</u></link>',
                    event_link_style,
                )
            )

          qr_img = generate_qr_rl_image(url, size_cm=1.55, temp_files=temp_files)
          if qr_img:
            session_right = [
                qr_img,
                Paragraph(f"QR Créneau {s_num}", qr_caption_style),
            ]
          else:
            session_right = ""

          session_rows_built.append([session_left, session_right])

        prefix_items = []
        if card_pos == 0:
          prefix_items.extend([
              Spacer(1, 0.14 * cm),
              section_header,
              Spacer(1, 0.14 * cm),
          ])

        full_table = _make_card_table(
            [[intro_bloc, ""]] + session_rows_built,
            len(session_rows_built),
        )

        if len(session_rows_built) == 1:
          elements.append(
              KeepTogether(
                  prefix_items
                  + [full_table, Spacer(1, ESPACE_ENTRE_BLOCS_CM * cm)]
              )
          )
        else:
          elements.extend(prefix_items)
          elements.append(
              KeepTogether([
                  _make_card_table([[intro_bloc, ""], session_rows_built[0]], 1)
              ])
          )
          if len(session_rows_built) > 1:
            suite_rows = session_rows_built[1:]
            suite_table = Table(
                suite_rows, colWidths=[16.4 * cm, 2.2 * cm], repeatRows=0
            )
            suite_cmds = [
                ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                ("BOX", (0, 0), (-1, -1), 0.7, GRIS_BORDURE),
                ("LINEBEFORE", (0, 0), (0, -1), 3.0, CORAIL_FT),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (1, 0), (1, -1), "CENTER"),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ]
            for s_idx in range(1, len(suite_rows)):
              suite_cmds.append(
                  ("LINEABOVE", (0, s_idx), (1, s_idx), 0.4, GRIS_BORDURE)
              )
            suite_table.setStyle(TableStyle(suite_cmds))
            elements.append(suite_table)
          elements.append(Spacer(1, ESPACE_ENTRE_BLOCS_CM * cm))

    def on_first_page(canv, doc_obj):
      pass

    def on_later_pages(canv, doc_obj):
      draw_repeated_top_logos(canv, doc_obj)

    doc.build(
        elements,
        onFirstPage=on_first_page,
        onLaterPages=on_later_pages,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(
            *args,
            footer_draw_fn=draw_last_page_footer,
            **kwargs,
        ),
    )
    print(
        f"Newsletter PDF générée avec succès : '{out_path}' ({len(rows)}"
        " événements)."
    )
  finally:
    for tmp_path in temp_files:
      if os.path.exists(tmp_path):
        os.remove(tmp_path)


if __name__ == "__main__":
  build_newsletter_pdf()