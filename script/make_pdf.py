from datetime import datetime
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# --- CONFIGURATION DES COULEURS ET STYLES ---
COULEUR_PRIMAIRE = colors.HexColor("#1D3557")  # Bleu nuit élégant
COULEUR_ SECONDAIRE = colors.HexColor("#457B9D")  # Bleu moyen
COULEUR_ACCENT = colors.HexColor("#E63946")  # Corail / Rouge vif
COULEUR_FOND_CLAIR = colors.HexColor("#F1FAEE")  # Blanc cassé / gris très clair
COULEUR_TEXTE = colors.HexColor("#2B2D42")  # Gris foncé pour le texte courant


def creer_newsletter(output_pdf="newsletter.pdf", titre_edition="ÉDITION SPÉCIALE"):
  output_path = Path(output_pdf)
  output_path.parent.mkdir(parents=True, exist_ok=True)

  # Configuration du document (Format A4, marges de 1.5 cm)
  doc = SimpleDocTemplate(
      str(output_path),
      pagesize=A4,
      rightMargin=1.5 * cm,
      leftMargin=1.5 * cm,
      topMargin=1.5 * cm,
      bottomMargin=1.5 * cm,
  )

  styles = getSampleStyleSheet()

  # Styles personnalisés
  style_titre_principal = ParagraphStyle(
      "TitrePrincipal",
      parent=styles["Heading1"],
      fontName="Helvetica-Bold",
      fontSize=18,
      leading=22,
      textColor=colors.white,
      alignment=TA_CENTER,
  )

  style_sous_titre = ParagraphStyle(
      "SousTitre",
      parent=styles["Normal"],
      fontName="Helvetica",
      fontSize=10,
      leading=14,
      textColor=colors.white,
      alignment=TA_CENTER,
  )

  style_titre_article = ParagraphStyle(
      "TitreArticle",
      parent=styles["Heading2"],
      fontName="Helvetica-Bold",
      fontSize=12,
      leading=16,
      textColor=COULEUR_PRIMAIRE,
      spaceBefore=6,
      spaceAfter=4,
  )

  style_texte_courant = ParagraphStyle(
      "TexteCourant",
      parent=styles["Normal"],
      fontName="Helvetica",
      fontSize=9.5,
      leading=13.5,
      textColor=COULEUR_TEXTE,
      alignment=TA_JUSTIFY,
      spaceAfter=6,
  )

  style_footer = ParagraphStyle(
      "FooterText",
      parent=styles["Normal"],
      fontName="Helvetica-Oblique",
      fontSize=8,
      leading=10,
      textColor=colors.gray,
      alignment=TA_CENTER,
  )

  elements = []

  # --- 1. BANDEAU D'EN-TÊTE ---
  date_du_jour = datetime.now().strftime("%d %B %Y")
  en_tete_contenu = [
      Paragraph(f"MA NEWSLETTER MENSUELLE — {titre_edition}", style_titre_principal),
      Spacer(1, 4),
      Paragraph(f"Parution du {date_du_jour}", style_sous_titre),
  ]

  table_en_tete = Table([[en_tete_contenu]], colWidths=[18 * cm])
  table_en_tete.setStyle(
      TableStyle([
          ("BACKGROUND", (0, 0), (-1, -1), COULEUR_PRIMAIRE),
          ("TOPPADDING", (0, 0), (-1, -1), 12),
          ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
          ("LEFTPADDING", (0, 0), (-1, -1), 10),
          ("RIGHTPADDING", (0, 0), (-1, -1), 10),
          ("ALIGN", (0, 0), (-1, -1), "CENTER"),
      ])
  )
  elements.append(table_en_tete)
  elements.append(Spacer(1, 0.5 * cm))

  # --- 2. CONTENU DE LA NEWSLETTER (ARTICLES) ---
  articles = [
      {
          "titre": "🚀 Introduction et actualités du mois",
          "texte": (
              "Bienvenue dans cette nouvelle édition de notre newsletter."
              " Ce mois-ci, nous abordons les nouveautés clés, les tendances"
              " à suivre et les projets en cours qui façonnent notre"
              " quotidien. Restez connectés pour ne rien rater des"
              " prochaines annonces importantes."
          ),
      },
      {
          "titre": "💡 Astuce technique : Optimiser ses flux de travail",
          "texte": (
              "L'automatisation et la structuration rigoureuse des données"
              " permettent de gagner un temps précieux. Qu'il s'agisse de"
              " scripts Python, de génération de rapports PDF ou de gestion"
              " de bases de données, l'important est de maintenir un code"
              " propre et maintenable."
          ),
      },
      {
          "titre": "📅 Événements à venir et rendez-vous",
          "texte": (
              "Retrouvez l'ensemble de nos ateliers, webinaires et permanences"
              " organisés ces prochaines semaines. Pensez à vous inscrire en"
              " amont via les liens dédiés ou en flashant les QR codes"
              " associés sur nos supports de communication."
          ),
      },
  ]

  for art in articles:
    # Création d'un bloc encadré pour chaque article
    bloc_article = [
        Paragraph(art["titre"], style_titre_article),
        Paragraph(art["texte"], style_texte_courant),
    ]

    table_article = Table([[bloc_article]], colWidths=[18 * cm])
    table_article.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.white),
            ("BOX", (0, 0), (-1, -1), 0.5, COULEUR_SECONDAIRE),
            ("LINEBEFORE", (0, 0), (0, -1), 3.0, COULEUR_ACCENT),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ])
    )
    elements.append(table_article)
    elements.append(Spacer(1, 0.35 * cm))

  # --- 3. PIED DE PAGE ---
  elements.append(Spacer(1, 0.5 * cm))
  texte_fin = (
      "© "
      + str(datetime.now().year)
      + " — Tous droits réservés • Généré automatiquement via Python &"
      " ReportLab"
  )
  elements.append(Paragraph(texte_fin, style_footer))

  # Construction finale du PDF
  doc.build(elements)
  print(f"Newsletter générée avec succès : {output_path.resolve()}")


if __name__ == "__main__":
  creer_newsletter()
