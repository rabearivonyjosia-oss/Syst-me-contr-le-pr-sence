"""Tests de la fenêtre QR et des statuts calculés des séances (temps figé)."""

from datetime import date, datetime, time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from gestion_cours.models import cours

from .models import MINUTES_OUVERTURE_AVANT, Seance

Utilisateur = get_user_model()
JOUR_SEANCE = date(2026, 3, 15)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class FenetreSeanceTests(APITestCase):
    """Vérifie les quatre statuts et les frontières de la fenêtre de projection."""

    def setUp(self):
        self.enseignant = Utilisateur.objects.create_user(
            username="enseignant",
            email="enseignant@test.local",
            password="MotDePasse2026!",
            role="ENSEIGNANT",
        )
        self.cours = cours.objects.create(
            nom_cours="Web", niveau="L2", enseignant=self.enseignant
        )
        self.seance = Seance.objects.create(
            cours=self.cours,
            date_seance=JOUR_SEANCE,
            heure_debut=time(9, 0),
            heure_fin=time(11, 0),
            salle="B12",
        )

    @staticmethod
    def a_instant(heure, minute=0):
        """Figer timezone.now() à l'heure indiquée le jour de la séance."""
        instant = timezone.make_aware(
            datetime(2026, 3, 15, heure, minute), timezone.get_current_timezone()
        )
        return patch("django.utils.timezone.now", return_value=instant)

    def test_valeur_unique_exposee(self):
        self.assertEqual(MINUTES_OUVERTURE_AVANT, 5)
        self.assertEqual(self.seance.minutes_ouverture_avant, 5)

    def test_quatre_statuts_aux_frontieres(self):
        cas = [
            (8, 54, Seance.Statut.A_VENIR),
            (8, 55, Seance.Statut.OUVERTE),
            (9, 0, Seance.Statut.EN_COURS),
            (10, 59, Seance.Statut.EN_COURS),
            (11, 0, Seance.Statut.TERMINEE),
        ]
        for heure, minute, attendu in cas:
            with self.subTest(heure=f"{heure:02d}:{minute:02d}"), self.a_instant(
                heure, minute
            ):
                self.assertEqual(self.seance.statut(), attendu)
                self.assertEqual(self.seance.statut_libelle, attendu.label)

    def test_fenetre_et_projection_coincident(self):
        cas = [
            (8, 54, False),
            (8, 55, True),
            (9, 0, True),
            (10, 59, True),
            (11, 0, False),
        ]
        for heure, minute, attendu in cas:
            with self.subTest(heure=f"{heure:02d}:{minute:02d}"), self.a_instant(
                heure, minute
            ):
                self.assertEqual(self.seance.est_ouverte(), attendu)
                self.assertEqual(self.seance.peut_generer_qr(), attendu)

    def test_generation_qr_refusee_a_moins_de_5_minutes(self):
        with self.a_instant(8, 54):
            with self.assertRaises(ValueError):
                self.seance.generer_qr()

    def test_generation_qr_autorisee_a_5_minutes(self):
        with self.a_instant(8, 55):
            jeton = self.seance.generer_qr()

            self.assertTrue(jeton)
            self.assertTrue(self.seance.qr_est_valide())
            self.assertEqual(self.seance.secondes_restantes_qr(), 60)
            self.assertEqual(self.seance.heure_ouverture, "08:55")

    def test_api_expose_statut_et_constante(self):
        self.client.force_authenticate(user=self.enseignant)
        with self.a_instant(8, 56):
            reponse = self.client.get(f"/api/seances/{self.seance.id}/")

        self.assertEqual(reponse.status_code, 200)
        donnees = reponse.json()
        self.assertEqual(donnees["statut"], "ouverte")
        self.assertEqual(donnees["statut_libelle"], "Ouverte")
        self.assertEqual(donnees["minutes_ouverture_avant"], 5)

    def test_filtres_statut_suivent_la_fenetre_de_projection(self):
        for nom, debut, fin in [
            ("future", time(9, 30), time(10, 30)),
            ("anticipee", time(9, 0), time(10, 0)),
            ("encours", time(8, 0), time(10, 0)),
            ("terminee", time(7, 0), time(8, 0)),
        ]:
            Seance.objects.create(
                cours=self.cours,
                date_seance=JOUR_SEANCE,
                heure_debut=debut,
                heure_fin=fin,
                salle=nom,
            )
        self.seance.delete()
        self.client.force_authenticate(user=self.enseignant)

        with self.a_instant(8, 56):
            resultats = {
                statut: {
                    item["salle"]
                    for item in self.client.get(
                        "/api/seances/", {"statut": statut}
                    ).json()["results"]
                }
                for statut in ("a_venir", "ouverte", "en_cours", "terminee")
            }

        self.assertEqual(resultats["a_venir"], {"future"})
        self.assertEqual(resultats["ouverte"], {"anticipee"})
        self.assertEqual(resultats["en_cours"], {"encours"})
        self.assertEqual(resultats["terminee"], {"terminee"})

    def test_qr_genere_et_lu_pendant_la_fenetre_anticipee(self):
        self.client.force_authenticate(user=self.enseignant)
        with self.a_instant(8, 55):
            creation = self.client.post(f"/api/seances/{self.seance.id}/qr/")
            lecture = self.client.get(f"/api/seances/{self.seance.id}/qr/")

        self.assertEqual(creation.status_code, 201, creation.content)
        self.assertEqual(creation.json()["seance_statut"], "ouverte")
        self.assertEqual(creation.json()["minutes_ouverture_avant"], 5)
        self.assertTrue(creation.json()["emargement_ouvert"])
        self.assertEqual(lecture.status_code, 200)
        self.assertTrue(lecture.json()["actif"])
        self.assertEqual(lecture.json()["seance_statut"], "ouverte")

    def test_qr_refuse_avant_la_fenetre(self):
        self.client.force_authenticate(user=self.enseignant)
        with self.a_instant(8, 54):
            reponse = self.client.post(f"/api/seances/{self.seance.id}/qr/")

        self.assertEqual(reponse.status_code, 409)
        self.assertEqual(reponse.json()["code"], "seance_non_ouverte")
        self.assertIn("5 minutes", reponse.json()["detail"])
