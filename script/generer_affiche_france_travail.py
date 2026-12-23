from pathlib import Path
import qrcode
from PIL import Image, ImageDraw, ImageFont

# URL officielle des offres d'emploi France Travail
URL_OFFRES = "https://candidat.francetravail.fr/offres/emploi/"

# Dimensions A4 en pixels à 300 DPI (210 mm x 297 mm)
LARGEUR, HAUTEUR = 2480, 3508

# Palette de couleurs professionnelle
COULEUR_FOND = "#F4F7FB"
COULEUR_PRIMAIRE = "#0B1F3A"
COULEUR_ACCENT = "#1D4ED8"
COULEUR_ROUGE = "#E63946"
COULEUR_CARTE = "#FFFFFF"
COULEUR_BORDURE = "#E2E8F0"
COULEUR_OMBRE = "#DCE3EC"
COULEUR_TEXTE_FONCE = "#0F172A"
COULEUR_TEXTE_MOYEN = "#334155"
COULEUR_TEXTE_CLAIR = "#CBD5E1"
COULEUR_PIED = "#64748B"


def charger_police(taille: int, gras: bool = False) -> ImageFont.ImageFont:
    """Charge une police système lisible, avec repli automatique si absente."""
    chemins_possibles = [
        # Windows
        "C:/Windows/Fonts/segoeuib.ttf" if gras else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if gras else "C:/Windows/Fonts/arial.ttf",
        # macOS
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if gras else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial Bold.ttf" if gras else "/Library/Fonts/Arial.ttf",
        # Linux (Debian / Ubuntu)
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if gras else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if gras else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for chemin in chemins_possibles:
        if Path(chemin).exists():
            return ImageFont.truetype(chemin, taille)
    return ImageFont.load_default()


def texte_centre_x(draw: ImageDraw.ImageDraw, texte: str, police: ImageFont.ImageFont, largeur_zone: int, offset_x: int = 0) -> int:
    """Calcule l'abscisse x pour centrer horizontalement un texte."""
    bbox = draw.textbbox((0, 0), texte, font=police)
    largeur_texte = bbox[2] - bbox[0]
    return offset_x + (largeur_zone - largeur_texte) // 2


def generer_qr_code(url: str, taille_px: int = 920) -> Image.Image:
    """Génère un QR code haute fiabilité (ERROR_CORRECT_H) redimensionné proprement."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=15,
        border=3,
    )
    qr.add_data(url)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color=COULEUR_PRIMAIRE, back_color=COULEUR_CARTE).convert("RGB")
    return qr_img.resize((taille_px, taille_px), Image.Resampling.NEAREST)


def creer_affiche(
    fichier_png: str = "affiche_france_travail.png",
    fichier_pdf: str = "affiche_france_travail.pdf",
    badge: str = "ESPACE RECRUTEMENT",
    titre: str = "Trouvez votre\nprochain emploi",
    sous_titre: str = "Accès direct aux offres d'emploi France Travail",
    appel_action: str = "Scannez pour consulter les offres",
) -> None:
    """Compose et exporte l'affiche en PNG et PDF (300 DPI)."""
    affiche = Image.new("RGB", (LARGEUR, HAUTEUR), COULEUR_FOND)
    draw = ImageDraw.Draw(affiche)

    # 1. Bandeau supérieur
    hauteur_bandeau = 690
    draw.rectangle([0, 0, LARGEUR, hauteur_bandeau], fill=COULEUR_PRIMAIRE)
    draw.rectangle([0, hauteur_bandeau - 24, LARGEUR, hauteur_bandeau], fill=COULEUR_ROUGE)

    # Polices
    police_badge = charger_police(34, gras=True)
    police_titre = charger_police(110, gras=True)
    police_sous_titre = charger_police(44, gras=False)
    police_cta = charger_police(46, gras=True)
    police_etape = charger_police(36, gras=False)
    police_pied = charger_police(30, gras=False)

    # Badge supérieur
    draw.rounded_rectangle([140, 105, 650, 180], radius=22, fill=COULEUR_ACCENT)
    draw.text((178, 122), badge, font=police_badge, fill="#FFFFFF")

    # Titre principal et sous-titre
    draw.text((140, 225), titre, font=police_titre, fill="#FFFFFF", spacing=18)
    draw.text((140, 520), sous_titre, font=police_sous_titre, fill=COULEUR_TEXTE_CLAIR)

    # 2. Carte centrale avec ombre légère
    x0, y0, x1, y1 = 180, 810, LARGEUR - 180, 2890
    draw.rounded_rectangle([x0 + 14, y0 + 18, x1 + 14, y1 + 18], radius=48, fill=COULEUR_OMBRE)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=48, fill=COULEUR_CARTE, outline=COULEUR_BORDURE, width=4)

    # 3. Insertion du QR code centré
    taille_qr = 920
    qr_img = generer_qr_code(URL_OFFRES, taille_px=taille_qr)
    qr_x = (LARGEUR - taille_qr) // 2
    qr_y = y0 + 120
    affiche.paste(qr_img, (qr_x, qr_y))

    # 4. Consignes sous le QR code
    cta_y = qr_y + taille_qr + 75
    draw.text(
        (texte_centre_x(draw, appel_action, police_cta, LARGEUR), cta_y),
        appel_action,
        font=police_cta,
        fill=COULEUR_TEXTE_FONCE,
    )

    etapes = [
        "1. Ouvrez l'appareil photo de votre téléphone",
        "2. Visez le QR code ci-dessus",
        "3. Accédez directement aux offres France Travail",
    ]
    etape_y = cta_y + 100
    for etape in etapes:
        draw.text(
            (texte_centre_x(draw, etape, police_etape, LARGEUR), etape_y),
            etape,
            font=police_etape,
            fill=COULEUR_TEXTE_MOYEN,
        )
        etape_y += 64

    # 5. Pied de page
    draw.text(
        (180, 3025),
        "Lien officiel : candidat.francetravail.fr/offres/emploi/",
        font=police_pied,
        fill=COULEUR_TEXTE_MOYEN,
    )
    draw.text(
        (180, 3080),
        "Format A4 • 300 DPI — Prêt pour l'impression ou l'affichage numérique",
        font=police_pied,
        fill=COULEUR_PIED,
    )

    # Export PNG et PDF
    affiche.save(fichier_png, dpi=(300, 300))
    affiche.save(fichier_pdf, resolution=300.0)
    print(f"Affiches générées : {fichier_png} et {fichier_pdf}")


if __name__ == "__main__":
    creer_affiche()
