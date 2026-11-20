"""Tests d'intégration : parcours enseignant → étudiant, QR, présences, stats."""

import base64
import io
import json
import re
import zlib
from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from gestion_cours.models import cours
from gestion_seance.models import Seance

from .models import Presence

Utilisateur = get_user_model()
MOT_DE_PASSE = "MotDePasse2026!"


def _decoder_chaine(litteral):
    """Décode une chaîne PDF (octal WinAnsi) en texte lisible."""
    octets = bytearray()
    position = 0
    while position < len(litteral):
        caractere = litteral[position]
        if caractere == "\\" and position + 1 < len(litteral):
            suivant = litteral[position + 1]
            if suivant in "01234567":
                chiffres = ""
                curseur = position + 1
                while (
                    curseur < len(litteral)
                    and len(chiffres) < 3
                    and litteral[curseur] in "01234567"
                ):
                    chiffres += litteral[curseur]
                    curseur += 1
                octets.append(int(chiffres, 8))
                position = curseur
            else:
                echappements = {
                    "n": 10, "r": 13, "t": 9, "b": 8, "f": 12,
                    "(": 40, ")": 41, "\\": 92,
                }
                octets.append(echappements.get(suivant, ord(suivant)))
                position += 2
        else:
            octets.append(ord(caractere))
            position += 1
    return octets.decode("cp1252", errors="replace")


def _extraire_texte_pdf(contenu):
    """Extrait le texte avec pypdf/pymupdf si présents, sinon sans dépendance."""
    try:
        import fitz

        with fitz.open(stream=contenu, filetype="pdf") as document:
            return "\n".join(page.get_text() for page in document)
    except ImportError:
        pass
    try:
        from pypdf import PdfReader

        lecteur = PdfReader(io.BytesIO(contenu))
        return "\n".join(page.extract_text() or "" for page in lecteur.pages)
    except ImportError:
        pass

    textes = []
    for flux in re.finditer(rb"stream\r?\n(.*?)endstream", contenu, re.S):
        brut = flux.group(1).strip()
        decode = brut
        for tentative in (
            lambda donnees: zlib.decompress(base64.a85decode(donnees, adobe=True)),
            zlib.decompress,
        ):
            try:
                decode = tentative(brut)
                break
            except (ValueError, zlib.error):
                continue
        for chaine in re.finditer(
            rb"\(((?:\\.|[^\\)])*)\)\s*Tj", decode
        ):
            textes.append(_decoder_chaine(chaine.group(1).decode("latin-1")))
    return "\n".join(textes)


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"]
)
class BaseAPITest(APITestCase):
    def creer_utilisateur(self, email, role, **extra):
        return Utilisateur.objects.create_user(
            username=email.split("@")[0],
            email=email,
            password=MOT_DE_PASSE,
            role=role,
            **extra,
        )

    def connecter(self, utilisateur):
        # Authentification directe : évite de saturer la limitation de débit
        # de connexion quand une suite de tests enchaîne les scénarios.
        self.client.force_authenticate(user=utilisateur)


class AuthentificationTests(BaseAPITest):
    def setUp(self):
        self.etudiant = self.creer_utilisateur(
            "etudiant@test.local", "ETUDIANT", niveau="L2", num_matricule="ETU-1"
        )

    def test_connexion_renvoie_role_et_profil(self):
        reponse = self.client.post(
            "/api/auth/login/",
            data=json.dumps({"email": self.etudiant.email, "password": MOT_DE_PASSE}),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 200)
        jetons = reponse.json()
        self.assertIn("access", jetons)
        self.assertIn("refresh", jetons)
        self.assertEqual(jetons["user"]["role"], "ETUDIANT")

    def test_connexion_invalide_format_erreur_uniforme(self):
        reponse = self.client.post(
            "/api/auth/login/",
            data=json.dumps({"email": self.etudiant.email, "password": "faux"}),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, status.HTTP_401_UNAUTHORIZED)
        corps = reponse.json()
        self.assertIn("detail", corps)
        self.assertIn("errors", corps)
        self.assertIn("code", corps)

    def test_me_est_protege(self):
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)
        self.connecter(self.etudiant)
        reponse = self.client.get("/api/auth/me/")
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.json()["role"], "ETUDIANT")

    def test_inscription_etudiant(self):
        reponse = self.client.post(
            "/api/auth/register/",
            data=json.dumps(
                {
                    "username": "nouveau",
                    "email": "nouveau@test.local",
                    "password": "MotDePasse2026!",
                    "password_confirm": "MotDePasse2026!",
                    "niveau": "L1",
                    "num_matricule": "ETU-99",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 201)
        self.assertEqual(reponse.json()["user"]["role"], "ETUDIANT")

    def test_inscription_refuse_mot_de_passe_different(self):
        reponse = self.client.post(
            "/api/auth/register/",
            data=json.dumps(
                {
                    "username": "nouveau",
                    "email": "nouveau@test.local",
                    "password": "MotDePasse2026!",
                    "password_confirm": "AutreMotDePasse2026!",
                    "niveau": "L1",
                    "num_matricule": "ETU-99",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 400)
        self.assertIn("password_confirm", reponse.json()["errors"])

    def test_changement_mot_de_passe(self):
        self.connecter(self.etudiant)
        reponse = self.client.post(
            "/api/auth/change-password/",
            data=json.dumps(
                {
                    "current_password": MOT_DE_PASSE,
                    "new_password": "NouveauMotDePasse2026!",
                    "confirm_password": "NouveauMotDePasse2026!",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 200)
        self.etudiant.refresh_from_db()
        self.assertTrue(self.etudiant.check_password("NouveauMotDePasse2026!"))


class CoursTests(BaseAPITest):
    def setUp(self):
        self.enseignant = self.creer_utilisateur("enseignant@test.local", "ENSEIGNANT")
        self.autre = self.creer_utilisateur("autre@test.local", "ENSEIGNANT")
        self.etudiant = self.creer_utilisateur(
            "etudiant@test.local", "ETUDIANT", niveau="L2", num_matricule="ETU-1"
        )

    def test_enseignant_cree_et_liste_ses_cours(self):
        self.connecter(self.enseignant)
        reponse = self.client.post(
            "/api/cours/",
            data=json.dumps({"nom_cours": "Réseaux", "niveau": "L2"}),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 201, reponse.content)
        self.assertEqual(reponse.json()["enseignant"], self.enseignant.id)

        cours.objects.create(nom_cours="Cours d'un autre", niveau="L2", enseignant=self.autre)
        liste = self.client.get("/api/cours/")
        self.assertEqual(liste.json()["count"], 1)

    def test_etudiant_ne_peut_pas_creer_de_cours(self):
        self.connecter(self.etudiant)
        reponse = self.client.post(
            "/api/cours/",
            data=json.dumps({"nom_cours": "Intrusion", "niveau": "L2"}),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 403)

    def test_enseignant_ne_peut_pas_modifier_le_cours_d_un_autre(self):
        cours_autre = cours.objects.create(
            nom_cours="Cours d'un autre", niveau="L2", enseignant=self.autre
        )
        self.connecter(self.enseignant)
        reponse = self.client.patch(
            f"/api/cours/{cours_autre.id}/",
            data=json.dumps({"nom_cours": "Détournement"}),
            content_type="application/json",
        )
        # Le cours d'un autre enseignant est invisible dans son périmètre : 404.
        self.assertEqual(reponse.status_code, 404)

    def test_acces_automatique_des_etudiants_du_niveau(self):
        cours_cible = cours.objects.create(
            nom_cours="Web", niveau="L2", enseignant=self.enseignant
        )
        self.connecter(self.etudiant)

        detail = self.client.get(f"/api/cours/{cours_cible.id}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["nb_etudiants"], 1)

        self.connecter(self.enseignant)
        liste = self.client.get(f"/api/cours/{cours_cible.id}/etudiants/")
        self.assertEqual(liste.status_code, 200)
        self.assertEqual([item["id"] for item in liste.json()], [self.etudiant.id])


class SeanceTests(BaseAPITest):
    def setUp(self):
        self.enseignant = self.creer_utilisateur("enseignant@test.local", "ENSEIGNANT")
        self.autre = self.creer_utilisateur("autre@test.local", "ENSEIGNANT")
        self.cours = cours.objects.create(
            nom_cours="Web", niveau="L2", enseignant=self.enseignant
        )
        self.aujourd_hui = timezone.localdate() + timedelta(days=1)

    def donnees(self, debut="09:00", fin="11:00", salle="B12"):
        return {
            "cours": self.cours.id,
            "date_seance": self.aujourd_hui.isoformat(),
            "heure_debut": debut,
            "heure_fin": fin,
            "salle": salle,
            "type_seance": "CM",
        }

    def test_creation_valide(self):
        self.connecter(self.enseignant)
        reponse = self.client.post(
            "/api/seances/",
            data=json.dumps(self.donnees()),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 201, reponse.content)
        self.assertEqual(reponse.json()["statut"], "a_venir")
        self.assertEqual(reponse.json()["statut_libelle"], "À venir")
        self.assertEqual(reponse.json()["minutes_ouverture_avant"], 5)

    def test_fin_avant_debut_refusee(self):
        self.connecter(self.enseignant)
        reponse = self.client.post(
            "/api/seances/",
            data=json.dumps(self.donnees(debut="11:00", fin="09:00")),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 400)
        self.assertIn("heure_fin", reponse.json()["errors"])

    def test_chevauchement_refuse(self):
        Seance.objects.create(
            cours=self.cours,
            date_seance=self.aujourd_hui,
            heure_debut="09:00",
            heure_fin="11:00",
            salle="B12",
        )
        self.connecter(self.enseignant)
        reponse = self.client.post(
            "/api/seances/",
            data=json.dumps(self.donnees(debut="10:00", fin="12:00")),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 400)

    def test_seance_sur_cours_d_un_autre_refusee(self):
        cours_autre = cours.objects.create(
            nom_cours="Autre", niveau="L2", enseignant=self.autre
        )
        self.connecter(self.enseignant)
        donnees = self.donnees()
        donnees["cours"] = cours_autre.id
        reponse = self.client.post(
            "/api/seances/",
            data=json.dumps(donnees),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 400)


class ParcoursPresenceTests(BaseAPITest):
    """Enseignant crée une séance et génère le QR, étudiant scanne, présence visible."""

    def setUp(self):
        self.enseignant = self.creer_utilisateur("enseignant@test.local", "ENSEIGNANT")
        self.etudiant = self.creer_utilisateur(
            "etudiant@test.local", "ETUDIANT", niveau="L2", num_matricule="ETU-1"
        )
        self.externe = self.creer_utilisateur(
            "externe@test.local", "ETUDIANT", niveau="L3", num_matricule="ETU-2"
        )
        self.cours = cours.objects.create(
            nom_cours="Web", niveau="L2", enseignant=self.enseignant
        )
        maintenant = timezone.localtime()
        self.seance = Seance.objects.create(
            cours=self.cours,
            date_seance=maintenant.date(),
            heure_debut=(maintenant - timedelta(minutes=10)).time(),
            heure_fin=(maintenant + timedelta(minutes=50)).time(),
            salle="B12",
            type_seance="CM",
        )

    def generer_qr(self):
        self.connecter(self.enseignant)
        reponse = self.client.post(f"/api/seances/{self.seance.id}/qr/")
        self.assertEqual(reponse.status_code, 201, reponse.content)
        return reponse.json()["qr_payload"]

    def test_parcours_complet(self):
        payload = self.generer_qr()
        self.connecter(self.etudiant)
        scan = self.client.post(
            "/api/presences/scan/",
            data=json.dumps({"token": payload}),
            content_type="application/json",
        )
        self.assertEqual(scan.status_code, 201, scan.content)
        self.assertEqual(scan.json()["presence"]["statut"], "PRESENT")

        self.connecter(self.enseignant)
        feuille = self.client.get(f"/api/seances/{self.seance.id}/presences/")
        self.assertEqual(feuille.status_code, 200)
        self.assertEqual(feuille.json()["presents"], 1)

        stats = self.client.get("/api/stats/")
        self.assertEqual(stats.status_code, 200)
        self.assertEqual(stats.json()["resume"]["presents"], 1)

        export = self.client.get("/api/exports/presences/")
        self.assertEqual(export.status_code, 200)
        self.assertTrue(export.content.startswith(b"\xef\xbb\xbf"))

    def test_double_scan_refuse(self):
        payload = self.generer_qr()
        self.connecter(self.etudiant)
        self.client.post(
            "/api/presences/scan/",
            data=json.dumps({"token": payload}),
            content_type="application/json",
        )
        second = self.client.post(
            "/api/presences/scan/",
            data=json.dumps({"token": payload}),
            content_type="application/json",
        )
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.json()["code"], "deja_present")
        self.assertEqual(Presence.objects.count(), 1)

    def test_etudiant_d_un_autre_niveau_refuse(self):
        payload = self.generer_qr()
        self.connecter(self.externe)
        reponse = self.client.post(
            "/api/presences/scan/",
            data=json.dumps({"token": payload}),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 403)
        self.assertEqual(reponse.json()["code"], "niveau_incompatible")

    def test_compte_inactif_refuse(self):
        payload = self.generer_qr()
        self.etudiant.is_active = False
        self.etudiant.save(update_fields=["is_active"])
        self.connecter(self.etudiant)
        reponse = self.client.post(
            "/api/presences/scan/",
            data=json.dumps({"token": payload}),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 403)
        self.assertEqual(reponse.json()["code"], "compte_inactif")

    def test_qr_expire(self):
        self.seance.token_qr = "jeton-expire"
        self.seance.expiration_qr = timezone.now() - timedelta(seconds=5)
        self.seance.save(update_fields=["token_qr", "expiration_qr"])
        self.connecter(self.etudiant)
        reponse = self.client.post(
            "/api/presences/scan/",
            data=json.dumps({"token": f"PQR:{self.seance.id}:jeton-expire"}),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 410)
        self.assertEqual(reponse.json()["code"], "qr_expire")

    def test_qr_invalide(self):
        self.connecter(self.etudiant)
        reponse = self.client.post(
            "/api/presences/scan/",
            data=json.dumps({"token": "PQR:999999:nimportequoi"}),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 404)
        self.assertEqual(reponse.json()["code"], "qr_invalide")

    def test_seance_non_ouverte(self):
        maintenant = timezone.localtime()
        future = Seance.objects.create(
            cours=self.cours,
            date_seance=maintenant.date(),
            heure_debut=(maintenant + timedelta(hours=2)).time(),
            heure_fin=(maintenant + timedelta(hours=3)).time(),
            salle="B12",
        )
        self.connecter(self.etudiant)
        reponse = self.client.post(
            "/api/presences/scan/",
            data=json.dumps({"token": f"PQR:{future.id}:{future.token_qr}"}),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 409)
        self.assertEqual(reponse.json()["code"], "seance_non_ouverte")

    def test_correction_manuelle_avec_trace(self):
        self.connecter(self.enseignant)
        reponse = self.client.post(
            f"/api/seances/{self.seance.id}/presences/",
            data=json.dumps(
                {
                    "etudiant": self.etudiant.id,
                    "statut": "JUSTIFIE",
                    "motif_justification": "Certificat médical",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, 201, reponse.content)
        presence = Presence.objects.get(seance=self.seance, etudiant=self.etudiant)
        self.assertEqual(presence.source, Presence.Source.MANUEL)
        self.assertEqual(presence.modifie_par, self.enseignant)

    def test_export_vide_signale_clairement(self):
        self.connecter(self.enseignant)
        reponse = self.client.get(
            "/api/exports/presences/", {"date_debut": "2000-01-01", "date_fin": "2000-01-02"}
        )
        self.assertEqual(reponse.status_code, 404)
        self.assertEqual(reponse.json()["code"], "export_vide")


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class FenetreScanTests(BaseAPITest):
    """Le scan suit exactement la fenêtre début - 5 min → fin (temps figé)."""

    JOUR = date(2026, 3, 15)
    JETON = "jeton-fenetre-2026"

    def setUp(self):
        self.enseignant = self.creer_utilisateur(
            "enseignant@test.local", "ENSEIGNANT"
        )
        self.etudiant = self.creer_utilisateur(
            "etudiant@test.local", "ETUDIANT", niveau="L2", num_matricule="ETU-1"
        )
        self.externe = self.creer_utilisateur(
            "externe@test.local", "ETUDIANT", niveau="L3", num_matricule="ETU-2"
        )
        self.cours = cours.objects.create(
            nom_cours="Web", niveau="L2", enseignant=self.enseignant
        )
        self.seance = Seance.objects.create(
            cours=self.cours,
            date_seance=self.JOUR,
            heure_debut=time(9, 0),
            heure_fin=time(11, 0),
            salle="B12",
            token_qr=self.JETON,
            expiration_qr=timezone.make_aware(
                datetime(2026, 3, 15, 12, 0), timezone.get_current_timezone()
            ),
        )

    @staticmethod
    def a_instant(heure, minute=0):
        instant = timezone.make_aware(
            datetime(2026, 3, 15, heure, minute), timezone.get_current_timezone()
        )
        return patch("django.utils.timezone.now", return_value=instant)

    def scanner(self, heure, minute=0, utilisateur=None, jeton=None):
        self.connecter(utilisateur or self.etudiant)
        with self.a_instant(heure, minute):
            return self.client.post(
                "/api/presences/scan/",
                data=json.dumps(
                    {"token": jeton or f"PQR:{self.seance.id}:{self.JETON}"}
                ),
                content_type="application/json",
            )

    def test_scan_refuse_a_moins_de_5_minutes(self):
        reponse = self.scanner(8, 54)

        self.assertEqual(reponse.status_code, 409)
        self.assertEqual(reponse.json()["code"], "seance_non_ouverte")
        self.assertIn("5 minutes", reponse.json()["detail"])
        self.assertEqual(Presence.objects.count(), 0)

    def test_scan_accepte_a_5_minutes_avant_le_debut(self):
        reponse = self.scanner(8, 55)

        self.assertEqual(reponse.status_code, 201, reponse.content)
        presence = Presence.objects.get(seance=self.seance, etudiant=self.etudiant)
        self.assertEqual(presence.statut, Presence.Statut.PRESENT)
        self.assertEqual(presence.source, Presence.Source.SCAN)

    def test_scan_accepte_pendant_la_seance(self):
        reponse = self.scanner(9, 30)

        self.assertEqual(reponse.status_code, 201, reponse.content)
        self.assertEqual(Presence.objects.count(), 1)

    def test_scan_refuse_a_l_heure_de_fin(self):
        reponse = self.scanner(11, 0)

        self.assertEqual(reponse.status_code, 409)
        self.assertEqual(reponse.json()["code"], "seance_terminee")
        self.assertEqual(Presence.objects.count(), 0)

    def test_double_scan_en_fenetre_anticipee_sans_doublon(self):
        self.assertEqual(self.scanner(8, 55).status_code, 201)
        second = self.scanner(8, 56)

        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.json()["code"], "deja_present")
        self.assertEqual(Presence.objects.count(), 1)

    def test_jeton_expire_entremeille_la_fenetre(self):
        self.seance.expiration_qr = timezone.make_aware(
            datetime(2026, 3, 15, 8, 54), timezone.get_current_timezone()
        )
        self.seance.save(update_fields=["expiration_qr"])

        reponse = self.scanner(8, 55)

        self.assertEqual(reponse.status_code, 410)
        self.assertEqual(reponse.json()["code"], "qr_expire")

    def test_autre_niveau_et_compte_inactif_rentrent_dans_la_fenetre(self):
        reponse_externe = self.scanner(8, 55, utilisateur=self.externe)
        self.assertEqual(reponse_externe.status_code, 403)
        self.assertEqual(reponse_externe.json()["code"], "niveau_incompatible")

        self.etudiant.is_active = False
        self.etudiant.save(update_fields=["is_active"])
        reponse_inactif = self.scanner(8, 55)
        self.assertEqual(reponse_inactif.status_code, 403)
        self.assertEqual(reponse_inactif.json()["code"], "compte_inactif")
        self.assertEqual(Presence.objects.count(), 0)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class FeuilleSeanceTests(BaseAPITest):
    """Feuille complète : dynamique, ordonnée, sans absent persisté."""

    def setUp(self):
        self.enseignant = self.creer_utilisateur(
            "enseignant@test.local", "ENSEIGNANT"
        )
        self.cours = cours.objects.create(
            nom_cours="Web", niveau="L2", enseignant=self.enseignant
        )
        maintenant = timezone.localtime()
        self.seance = Seance.objects.create(
            cours=self.cours,
            date_seance=maintenant.date(),
            heure_debut=(maintenant - timedelta(minutes=10)).time(),
            heure_fin=(maintenant + timedelta(minutes=50)).time(),
            salle="B12",
        )
        self.ada = self.creer_utilisateur(
            "ada@test.local",
            "ETUDIANT",
            niveau="L2",
            first_name="Ada",
            last_name="Alpha",
            num_matricule="M1",
        )
        self.bob = self.creer_utilisateur(
            "bob@test.local",
            "ETUDIANT",
            niveau="L2",
            first_name="Bob",
            last_name="Beta",
            num_matricule="M2",
        )
        self.zoe = self.creer_utilisateur(
            "zoe@test.local",
            "ETUDIANT",
            niveau="L2",
            first_name="Zoé",
            last_name="Zulu",
            num_matricule="M3",
        )
        self.inactif = self.creer_utilisateur(
            "inactif@test.local", "ETUDIANT", niveau="L2", last_name="Inactif",
            is_active=False,
        )
        self.autre_niveau = self.creer_utilisateur(
            "autre@test.local", "ETUDIANT", niveau="L3", last_name="Autre"
        )

    def lire_feuille(self):
        self.connecter(self.enseignant)
        reponse = self.client.get(f"/api/seances/{self.seance.id}/presences/")
        self.assertEqual(reponse.status_code, 200, reponse.content)
        return reponse.json()

    def test_forme_du_contrat_et_absents_non_persistes(self):
        donnees = self.lire_feuille()

        self.assertEqual(
            set(donnees),
            {
                "seance", "cours", "niveau", "total", "presents", "absents",
                "taux", "etudiants",
            },
        )
        self.assertEqual(donnees["seance"]["id"], self.seance.id)
        self.assertEqual(donnees["cours"], "Web")
        self.assertEqual(donnees["niveau"], "Licence 2")
        self.assertEqual(donnees["total"], 3)
        self.assertEqual(donnees["presents"], 0)
        self.assertEqual(donnees["absents"], 3)
        self.assertEqual(donnees["taux"], 0)
        self.assertEqual(
            {ligne["id"] for ligne in donnees["etudiants"]},
            {self.ada.id, self.bob.id, self.zoe.id},
        )
        for ligne in donnees["etudiants"]:
            self.assertTrue(
                {"id", "nom", "prenom", "statut", "heure_scan"} <= set(ligne)
            )
            self.assertEqual(ligne["statut"], Presence.Statut.ABSENT)
            self.assertIsNone(ligne["heure_scan"])
        self.assertEqual(Presence.objects.count(), 0)

    def test_ordre_presents_puis_absents_et_tri_alpha(self):
        Presence.objects.create(
            seance=self.seance, etudiant=self.zoe, statut=Presence.Statut.PRESENT,
            source=Presence.Source.SCAN,
        )
        Presence.objects.create(
            seance=self.seance, etudiant=self.ada, statut=Presence.Statut.PRESENT,
            source=Presence.Source.SCAN,
        )
        donnees = self.lire_feuille()

        self.assertEqual(
            [ligne["id"] for ligne in donnees["etudiants"]],
            [self.ada.id, self.zoe.id, self.bob.id],
        )
        self.assertEqual(donnees["presents"], 2)
        self.assertEqual(donnees["absents"], 1)
        self.assertEqual(donnees["taux"], 66.7)
        for ligne in donnees["etudiants"][:2]:
            self.assertRegex(ligne["heure_scan"], r"^\d{2}:\d{2}$")

    def test_justifie_compte_parmi_les_absents(self):
        Presence.objects.create(
            seance=self.seance, etudiant=self.bob, statut=Presence.Statut.PRESENT,
        )
        Presence.objects.create(
            seance=self.seance,
            etudiant=self.ada,
            statut=Presence.Statut.JUSTIFIE,
            motif_justification="Certificat médical",
            source=Presence.Source.MANUEL,
        )
        donnees = self.lire_feuille()

        self.assertEqual(donnees["presents"], 1)
        self.assertEqual(donnees["absents"], 2)
        self.assertEqual(donnees["taux"], 33.3)
        self.assertEqual(donnees["etudiants"][0]["id"], self.bob.id)
        justifie = next(
            ligne for ligne in donnees["etudiants"] if ligne["id"] == self.ada.id
        )
        self.assertEqual(justifie["statut"], Presence.Statut.JUSTIFIE)
        self.assertEqual(justifie["motif_justification"], "Certificat médical")

    def test_acces_refuse_aux_etudiants(self):
        self.connecter(self.zoe)
        reponse = self.client.get(f"/api/seances/{self.seance.id}/presences/")

        self.assertEqual(reponse.status_code, 403)

    def test_feuille_vide_sans_etudiant_actif(self):
        self.inactif.delete()
        self.ada.delete()
        self.bob.delete()
        self.zoe.delete()
        self.autre_niveau.delete()

        donnees = self.lire_feuille()

        self.assertEqual(donnees["total"], 0)
        self.assertEqual(donnees["etudiants"], [])
        self.assertEqual(donnees["taux"], 0)

    def url_pdf(self):
        return f"/api/seances/{self.seance.id}/presences/export-pdf/"

    def test_export_pdf_telecharge_un_pdf_valide(self):
        self.connecter(self.enseignant)
        reponse = self.client.get(self.url_pdf())

        self.assertEqual(reponse.status_code, 200, reponse.content[:200])
        self.assertEqual(reponse["Content-Type"], "application/pdf")
        self.assertTrue(reponse.content.startswith(b"%PDF-"))
        self.assertIn(b"%%EOF", reponse.content[-2048:])
        self.assertIn("attachment;", reponse["Content-Disposition"])
        self.assertIn(f"seance-{self.seance.id}", reponse["Content-Disposition"])
        self.assertEqual(int(reponse["Content-Length"]), len(reponse.content))

    def test_export_pdf_affiche_libelles_et_noms(self):
        Utilisateur.objects.create_user(
            username="yvonne.ramilison",
            email="yvonne.ramilison@test.local",
            password=MOT_DE_PASSE,
            role="ETUDIANT",
            niveau="L2",
            num_matricule="M4",
        )
        self.connecter(self.enseignant)

        reponse = self.client.get(self.url_pdf())

        self.assertEqual(reponse.status_code, 200)
        self.assertTrue(reponse.content.startswith(b"%PDF-"))
        texte = _extraire_texte_pdf(reponse.content)
        for libelle in (
            "N°", "Nom et prénom", "Statut", "Heure de scan", "Observation",
        ):
            self.assertIn(libelle, texte)
        for nom in ("ALPHA Ada", "BETA Bob", "ZULU Zoé", "Yvonne Ramilison"):
            self.assertIn(nom, texte)
        self.assertNotIn("yvonne.ramilison@test.local", texte)
        self.assertIn("Présents (0)", texte)
        self.assertIn("Absents (4)", texte)
        self.assertIn("Page 1 / 1", texte)

    def test_export_pdf_sans_absent_persiste(self):
        self.connecter(self.enseignant)
        self.assertEqual(Presence.objects.count(), 0)

        reponse = self.client.get(self.url_pdf())

        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(Presence.objects.count(), 0)

    def test_export_pdf_refuse_aux_etudiants(self):
        self.connecter(self.zoe)
        reponse = self.client.get(self.url_pdf())

        self.assertEqual(reponse.status_code, 403)

    def test_export_pdf_hors_perimetre_est_inexistant(self):
        autre = self.creer_utilisateur("autre-prof@test.local", "ENSEIGNANT")
        self.connecter(autre)
        reponse = self.client.get(self.url_pdf())

        # Cohérent avec les autres actions : la séance n'est pas dans son périmètre.
        self.assertEqual(reponse.status_code, 404)
