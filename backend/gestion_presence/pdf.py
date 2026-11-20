"""Génération serveur de la feuille de présence au format PDF (reportlab)."""

import functools
import io
import re
from xml.sax.saxutils import escape

from django.contrib.auth import get_user_model
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import Presence

Utilisateur = get_user_model()

MARGE = 2 * cm
LARGEUR_UTILE = A4[0] - 2 * MARGE
ENCRE = colors.HexColor("#0F172A")
NOIR = colors.HexColor("#111827")
BLANC = colors.HexColor("#FFFFFF")
GRIS_TEXTE = colors.HexColor("#475569")
GRIS_LIGNE = colors.HexColor("#CBD5E1")
ALTERNANCE = colors.HexColor("#F1F5F9")
VERT = colors.HexColor("#166534")
ROUGE = colors.HexColor("#991B1B")

LARGEURS_COLONNES = [1.2 * cm, 6.0 * cm, 2.5 * cm, 3.0 * cm, 4.3 * cm]
LIBELLES_COLONNES = [
    "N°",
    "Nom et prénom",
    "Statut",
    "Heure de scan",
    "Observation",
]


def _echapper(valeur):
    """Échappe le texte injecté dans un Paragraph (balises reportlab)."""
    return escape(str(valeur or ""))


def _formater_nom(nom, prenom, identifiant=""):
    """Affiche « NOM Prénom », ou dérive le nom de la partie locale de l'e-mail.

    Les comptes sans nom ni prénom sont signalés dans ``docs/HYPOTHESES.md`` :
    seule la partie avant ``@`` est utilisée, jamais l'adresse complète.
    """
    nom = (nom or "").strip()
    prenom = (prenom or "").strip()
    if nom or prenom:
        return " ".join(morceau for morceau in (nom.upper(), prenom) if morceau)
    local = (identifiant or "").split("@", 1)[0]
    morceaux = [morceau for morceau in re.split(r"[._\-]+", local) if morceau]
    return " ".join(morceau.capitalize() for morceau in morceaux) or "—"


def _profils_par_id(feuille):
    """Récupère les noms officiels sans modifier le contrat de la feuille."""
    identifiants = [ligne["id"] for ligne in feuille["etudiants"]]
    if not identifiants:
        return {}
    return {
        utilisateur.id: utilisateur
        for utilisateur in Utilisateur.objects.filter(id__in=identifiants)
    }


def _nom_etudiant(ligne, profils):
    utilisateur = profils.get(ligne["id"])
    if utilisateur is not None:
        return _formater_nom(
            utilisateur.last_name,
            utilisateur.first_name,
            utilisateur.email or utilisateur.username,
        )
    nom = ligne.get("nom") or ""
    identifiant = nom if "@" in nom else ""
    return _formater_nom(nom if not identifiant else "", ligne.get("prenom"), identifiant)


def _styles():
    base = getSampleStyleSheet()
    return {
        "titre": ParagraphStyle(
            "TitreFeuille",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            alignment=TA_LEFT,
            textColor=ENCRE,
            spaceAfter=12,
        ),
        "info": ParagraphStyle(
            "InformationFeuille",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=10,
            leading=15,
            textColor=NOIR,
        ),
        "sous_titre": ParagraphStyle(
            "SousTitreFeuille",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=ENCRE,
            spaceBefore=12,
            spaceAfter=6,
        ),
        "entete": ParagraphStyle(
            "EnteteTableau",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=12,
            textColor=BLANC,
            alignment=TA_LEFT,
        ),
        "entete_centre": ParagraphStyle(
            "EnteteTableauCentre",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=12,
            textColor=BLANC,
            alignment=TA_CENTER,
        ),
        "cellule": ParagraphStyle(
            "CelluleTableau",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=10,
            leading=13,
            textColor=NOIR,
            alignment=TA_LEFT,
        ),
        "cellule_centre": ParagraphStyle(
            "CelluleTableauCentre",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=10,
            leading=13,
            textColor=NOIR,
            alignment=TA_CENTER,
        ),
        "present": ParagraphStyle(
            "StatutPresent",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13,
            textColor=VERT,
            alignment=TA_LEFT,
        ),
        "absent": ParagraphStyle(
            "StatutAbsent",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13,
            textColor=ROUGE,
            alignment=TA_LEFT,
        ),
        "synthese": ParagraphStyle(
            "SyntheseFeuille",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=ENCRE,
            alignment=TA_CENTER,
        ),
        "legende": ParagraphStyle(
            "LegendeFeuille",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=GRIS_TEXTE,
        ),
    }


class PiedPageCanvas(canvas.Canvas):
    """Ajoute « Généré le … » et « Page x / y » après une première passe."""

    def __init__(self, *args, horodatage="", **kwargs):
        super().__init__(*args, **kwargs)
        self._horodatage = horodatage
        self._etats_pages = []

    def showPage(self):
        self._etats_pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._etats_pages)
        for etat in self._etats_pages:
            self.__dict__.update(etat)
            self._dessiner_pied(total)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def _dessiner_pied(self, total):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(GRIS_TEXTE)
        self.drawString(MARGE, 1 * cm, f"Généré le {self._horodatage}")
        self.drawRightString(
            A4[0] - MARGE, 1 * cm, f"Page {self._pageNumber} / {total}"
        )
        self.restoreState()


def _bloc_informations(seance, cours, niveau, enseignant, styles):
    lignes = [
        [
            Paragraph(f"<b>Cours :</b> {_echapper(cours)}", styles["info"]),
            Paragraph(
                f"<b>Date :</b> {seance.date_seance:%d/%m/%Y}", styles["info"]
            ),
        ],
        [
            Paragraph(f"<b>Niveau :</b> {_echapper(niveau)}", styles["info"]),
            Paragraph(
                f"<b>Horaire :</b> {seance.heure_debut:%H:%M} – "
                f"{seance.heure_fin:%H:%M}",
                styles["info"],
            ),
        ],
        [
            Paragraph(
                f"<b>Enseignant :</b> {_echapper(enseignant)}", styles["info"]
            ),
            Paragraph(
                f"<b>Salle :</b> {_echapper(seance.salle) or '—'}", styles["info"]
            ),
        ],
    ]
    tableau = Table(
        lignes,
        colWidths=[LARGEUR_UTILE / 2, LARGEUR_UTILE / 2],
        hAlign="LEFT",
    )
    tableau.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return tableau


def _encadre_synthese(feuille, styles):
    taux = str(feuille["taux"]).replace(".", ",")
    valeurs = [
        ("Total", feuille["total"]),
        ("Présents", feuille["presents"]),
        ("Absents", feuille["absents"]),
        ("Taux", f"{taux} %"),
    ]
    cellules = [
        [
            Paragraph(
                f"{libelle}<br/><font size=12><b>{_echapper(valeur)}</b></font>",
                styles["synthese"],
            )
            for libelle, valeur in valeurs
        ]
    ]
    tableau = Table(
        cellules,
        colWidths=[LARGEUR_UTILE / 4] * 4,
        hAlign="LEFT",
    )
    tableau.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), ALTERNANCE),
                ("BOX", (0, 0), (-1, -1), 0.5, GRIS_LIGNE),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, GRIS_LIGNE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return tableau


def _lignes_tableau(lignes, styles, present):
    entetes = [
        Paragraph(
            f"<b>{_echapper(libelle)}</b>",
            styles["entete_centre" if index in (0, 3) else "entete"],
        )
        for index, libelle in enumerate(LIBELLES_COLONNES)
    ]
    resultat = [entetes]
    for numero, ligne in enumerate(lignes, start=1):
        statut_style = styles["present" if present else "absent"]
        resultat.append(
            [
                Paragraph(str(numero), styles["cellule_centre"]),
                Paragraph(_echapper(ligne["nom"]), styles["cellule"]),
                Paragraph(
                    "Présent" if present else "Absent",
                    statut_style,
                ),
                Paragraph(
                    _echapper(ligne["heure_scan"] or "—"),
                    styles["cellule_centre"],
                ),
                Paragraph(
                    _echapper(ligne["motif_justification"] or "—"),
                    styles["cellule"],
                ),
            ]
        )
    return resultat


def _tableau(lignes, styles, present):
    tableau = Table(
        _lignes_tableau(lignes, styles, present),
        colWidths=LARGEURS_COLONNES,
        repeatRows=1,
        splitByRow=1,
        hAlign="LEFT",
    )
    tableau.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), ENCRE),
                ("TEXTCOLOR", (0, 0), (-1, 0), BLANC),
                ("GRID", (0, 0), (-1, -1), 0.5, GRIS_LIGNE),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [BLANC, ALTERNANCE]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tableau


def _groupe(titre, lignes, styles, present):
    elements = [Paragraph(titre, styles["sous_titre"])]
    if not lignes:
        elements.append(Paragraph("Aucun étudiant.", styles["cellule"]))
    else:
        elements.append(_tableau(lignes, styles, present))
    return elements


def generer_pdf_feuille(seance, cours, niveau, feuille):
    """Renvoie le PDF de la feuille sous forme d'octets.

    Les données proviennent de ``construire_feuille_seance`` : aucun absent
    n'est créé en base et l'ordre présents/absents est identique à l'API.
    """
    styles = _styles()
    professeur = getattr(seance.cours, "enseignant", None)
    enseignant = (
        _formater_nom(
            professeur.last_name,
            professeur.first_name,
            professeur.email or professeur.username,
        )
        if professeur is not None
        else "—"
    )
    profils = _profils_par_id(feuille)

    presents = []
    absents = []
    for ligne in feuille["etudiants"]:
        ligne_pdf = dict(ligne)
        ligne_pdf["nom"] = _nom_etudiant(ligne, profils)
        if ligne["statut"] == Presence.Statut.PRESENT:
            presents.append(ligne_pdf)
        else:
            absents.append(ligne_pdf)

    elements = [
        Paragraph("Feuille de présence", styles["titre"]),
        _bloc_informations(seance, cours, niveau, enseignant, styles),
        Spacer(1, 0.4 * cm),
        _encadre_synthese(feuille, styles),
        Paragraph(
            "Légende : « Présent » = étudiant pointé ; « Absent » = étudiant non "
            "pointé. Le motif d'une absence justifiée figure en observation.",
            styles["legende"],
        ),
    ]
    elements.extend(
        _groupe(f"Présents ({len(presents)})", presents, styles, True)
    )
    elements.extend(_groupe(f"Absents ({len(absents)})", absents, styles, False))

    horodatage = timezone.localtime().strftime("%d/%m/%Y à %H:%M")
    tampon = io.BytesIO()
    document = SimpleDocTemplate(
        tampon,
        pagesize=A4,
        leftMargin=MARGE,
        rightMargin=MARGE,
        topMargin=MARGE,
        bottomMargin=MARGE,
        title=f"Feuille de présence - séance {seance.id}",
        author="Système de contrôle de présence",
    )
    document.build(
        elements,
        canvasmaker=functools.partial(PiedPageCanvas, horodatage=horodatage),
    )
    return tampon.getvalue()
