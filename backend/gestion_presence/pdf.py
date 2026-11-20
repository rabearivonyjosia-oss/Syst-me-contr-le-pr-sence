"""Génération serveur de la feuille de présence au format PDF (reportlab)."""

import io
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from gestion_presence.models import Presence

LARGEUR_UTILE = 17 * cm
ENCRE = colors.HexColor("#0F172A")
ALTERNANCE = colors.HexColor("#F1F5F9")


def _echapper(valeur):
    """Échappe le texte injecté dans un Paragraph (balises reportlab)."""
    return escape(str(valeur or ""))


def _styles():
    base = getSampleStyleSheet()
    return {
        "titre": ParagraphStyle(
            "TitreFeuille", parent=base["Title"], fontSize=18, leading=22,
            alignment=TA_LEFT, textColor=ENCRE, spaceAfter=4,
        ),
        "texte": ParagraphStyle(
            "TexteFeuille", parent=base["BodyText"], fontSize=10, leading=14,
            textColor=ENCRE,
        ),
        "cellule": ParagraphStyle(
            "CelluleFeuille", parent=base["BodyText"], fontSize=9, leading=12,
            textColor=ENCRE,
        ),
    }


def generer_pdf_feuille(seance, cours, niveau, feuille):
    """Renvoie le PDF de la feuille sous forme d'octets.

    Les données proviennent de ``construire_feuille_seance`` : aucun absent
    n'est créé en base et l'ordre présents/absents est identique à l'API.
    """
    styles = _styles()
    elements = [
        Paragraph("Feuille de présence", styles["titre"]),
        Paragraph(
            f"{_echapper(cours)} - {_echapper(niveau)}", styles["texte"]
        ),
        Paragraph(
            f"Date : {seance.date_seance:%d/%m/%Y} - "
            f"Horaire : {seance.heure_debut:%H:%M} - {seance.heure_fin:%H:%M} - "
            f"Salle : {_echapper(seance.salle) or '-'}",
            styles["texte"],
        ),
        Paragraph(
            f"Présents : {feuille['presents']} / {feuille['total']} - "
            f"Absents : {feuille['absents']} - "
            f"Taux : {str(feuille['taux']).replace('.', ',')} %",
            styles["texte"],
        ),
        Spacer(1, 0.5 * cm),
    ]

    lignes = [
        [
            Paragraph("<b>Étudiant</b>", styles["cellule"]),
            Paragraph("<b>Statut</b>", styles["cellule"]),
            Paragraph("<b>Scan</b>", styles["cellule"]),
            Paragraph("<b>Justification</b>", styles["cellule"]),
        ]
    ]
    for ligne in feuille["etudiants"]:
        nom = " ".join(
            partie for partie in (ligne["prenom"], ligne["nom"]) if partie
        ) or "-"
        lignes.append(
            [
                Paragraph(_echapper(nom), styles["cellule"]),
                Paragraph(
                    _echapper(Presence.Statut(ligne["statut"]).label),
                    styles["cellule"],
                ),
                ligne["heure_scan"] or "-",
                Paragraph(_echapper(ligne["motif_justification"]), styles["cellule"]),
            ]
        )

    if not feuille["etudiants"]:
        lignes.append(
            [
                Paragraph(
                    "Aucun étudiant actif pour le niveau de ce cours.",
                    styles["cellule"],
                ),
                "",
                "",
                "",
            ]
        )

    tableau = Table(
        lignes,
        colWidths=[6.5 * cm, 3 * cm, 2.5 * cm, LARGEUR_UTILE - 12 * cm],
        repeatRows=1,
        hAlign="LEFT",
    )
    tableau.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), ENCRE),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ALTERNANCE]),
            ]
        )
    )
    elements.append(tableau)
    elements.append(Spacer(1, 0.5 * cm))
    elements.append(
        Paragraph(
            "Document généré le "
            + timezone.localtime().strftime("%d/%m/%Y à %H:%M")
            + " - Présence scannée ou corrigée manuellement.",
            styles["cellule"],
        )
    )

    tampon = io.BytesIO()
    document = SimpleDocTemplate(
        tampon,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=f"Feuille de présence - séance {seance.id}",
        author="Système de contrôle de présence",
    )
    document.build(elements)
    return tampon.getvalue()
