"""Tests des règles d'inscription et de cohérence des niveaux."""

import json
from datetime import time, timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from gestion_seance.models import Seance

from .models import cours

Utilisateur = get_user_model()
MOT_DE_PASSE = "MotDePasse2026!"


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class BaseCoursTest(APITestCase):
    def creer_utilisateur(self, email, role, **extra):
        return Utilisateur.objects.create_user(
            username=email.split("@")[0],
            email=email,
            password=MOT_DE_PASSE,
            role=role,
            **extra,
        )

    def connecter(self, utilisateur):
        self.client.force_authenticate(user=utilisateur)

    def inscrire(self, identifiants):
        return self.client.post(
            f"/api/cours/{self.cours_cible.id}/etudiants/",
            data=json.dumps({"etudiant_ids": identifiants}),
            content_type="application/json",
        )


class InscriptionNiveauTests(BaseCoursTest):
    def setUp(self):
        self.enseignant = self.creer_utilisateur(
            "enseignant@test.local", "ENSEIGNANT"
        )
        self.autre_enseignant = self.creer_utilisateur(
            "autre.enseignant@test.local", "ENSEIGNANT"
        )
        self.admin = self.creer_utilisateur("admin@test.local", "ADMIN")
        self.etudiant_l2 = self.creer_utilisateur(
            "etudiant.l2@test.local", "ETUDIANT", niveau="L2", num_matricule="L2-1"
        )
        self.etudiant_l3 = self.creer_utilisateur(
            "etudiant.l3@test.local", "ETUDIANT", niveau="L3", num_matricule="L3-1"
        )
        self.inactif = self.creer_utilisateur(
            "etudiant.inactif@test.local",
            "ETUDIANT",
            niveau="L2",
            num_matricule="L2-2",
        )
        self.inactif.is_active = False
        self.inactif.save(update_fields=["is_active"])
        self.cours_cible = cours.objects.create(
            nom_cours="Web", niveau="L2", enseignant=self.enseignant
        )
        self.connecter(self.enseignant)

    def test_inscription_valide_meme_niveau(self):
        reponse = self.inscrire([self.etudiant_l2.id])

        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.content)
        self.assertTrue(
            self.cours_cible.etudiants.filter(id=self.etudiant_l2.id).exists()
        )

    def test_inscription_refusee_mauvais_niveau(self):
        reponse = self.inscrire([self.etudiant_l3.id])

        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        messages = " ".join(reponse.json()["errors"]["etudiant_ids"])
        self.assertIn("Licence 3", messages)
        self.assertIn("niveau Licence 2", messages)
        self.assertFalse(
            self.cours_cible.etudiants.filter(id=self.etudiant_l3.id).exists()
        )

    def test_inscription_refusee_mauvais_role(self):
        reponse = self.inscrire([self.autre_enseignant.id])

        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        messages = " ".join(reponse.json()["errors"]["etudiant_ids"])
        self.assertIn("n'est pas un compte étudiant", messages)

    def test_inscription_refusee_compte_inactif(self):
        reponse = self.inscrire([self.inactif.id])

        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        messages = " ".join(reponse.json()["errors"]["etudiant_ids"])
        self.assertIn("désactivé", messages)
        self.assertFalse(
            self.cours_cible.etudiants.filter(id=self.inactif.id).exists()
        )

    def test_admin_ne_contourne_pas_la_regle_de_niveau(self):
        self.connecter(self.admin)
        reponse = self.inscrire([self.etudiant_l3.id])

        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("etudiant_ids", reponse.json()["errors"])

    def test_etudiants_disponibles_filtres_par_niveau_et_compte_actif(self):
        self.cours_cible.etudiants.add(self.etudiant_l2)

        reponse = self.client.get(
            f"/api/cours/{self.cours_cible.id}/etudiants/disponibles/"
        )

        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        identifiants = {item["id"] for item in reponse.json()}
        self.assertNotIn(self.etudiant_l2.id, identifiants)
        self.assertNotIn(self.etudiant_l3.id, identifiants)
        self.assertNotIn(self.inactif.id, identifiants)

    def test_changement_niveau_refuse_avec_inscrits_incompatibles(self):
        self.cours_cible.etudiants.add(self.etudiant_l2)

        reponse = self.client.patch(
            f"/api/cours/{self.cours_cible.id}/",
            data=json.dumps({"niveau": "L3"}),
            content_type="application/json",
        )

        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        messages = " ".join(reponse.json()["errors"]["niveau"])
        self.assertIn("Impossible de changer le niveau", messages)
        self.assertIn(self.etudiant_l2.nom_complet, messages)
        self.cours_cible.refresh_from_db()
        self.assertEqual(self.cours_cible.niveau, "L2")

    def test_changement_niveau_autorise_sans_inscrits(self):
        reponse = self.client.patch(
            f"/api/cours/{self.cours_cible.id}/",
            data=json.dumps({"niveau": "L3"}),
            content_type="application/json",
        )

        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.content)
        self.cours_cible.refresh_from_db()
        self.assertEqual(self.cours_cible.niveau, "L3")


class PerimetreEtudiantTests(BaseCoursTest):
    def setUp(self):
        self.enseignant = self.creer_utilisateur(
            "enseignant@test.local", "ENSEIGNANT"
        )
        self.etudiant = self.creer_utilisateur(
            "etudiant@test.local", "ETUDIANT", niveau="L2", num_matricule="ETU-1"
        )
        self.cours_l2 = cours.objects.create(
            nom_cours="Web", niveau="L2", enseignant=self.enseignant
        )
        self.cours_l3 = cours.objects.create(
            nom_cours="Réseaux", niveau="L3", enseignant=self.enseignant
        )
        self.cours_l2.etudiants.add(self.etudiant)
        # Inscription historique incohérente : elle ne doit pas élargir le
        # périmètre visible de l'étudiant.
        self.cours_l3.etudiants.add(self.etudiant)
        demain = timezone.localdate() + timedelta(days=1)
        self.seance_l2 = Seance.objects.create(
            cours=self.cours_l2,
            date_seance=demain,
            heure_debut=time(9, 0),
            heure_fin=time(11, 0),
            salle="B12",
        )
        self.seance_l3 = Seance.objects.create(
            cours=self.cours_l3,
            date_seance=demain,
            heure_debut=time(14, 0),
            heure_fin=time(16, 0),
            salle="C03",
        )
        self.connecter(self.etudiant)

    def test_etudiant_ne_voit_que_ses_cours_de_son_niveau(self):
        reponse = self.client.get("/api/cours/")

        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        resultats = reponse.json()["results"]
        identifiants = {item["id"] for item in resultats}
        self.assertEqual(identifiants, {self.cours_l2.id})
        self.assertEqual(resultats[0]["nb_seances_a_venir"], 1)

    def test_etudiant_ne_voit_que_les_seances_de_son_niveau(self):
        reponse = self.client.get("/api/seances/")

        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        identifiants = {item["id"] for item in reponse.json()["results"]}
        self.assertEqual(identifiants, {self.seance_l2.id})
        self.assertNotIn(self.seance_l3.id, identifiants)

    def test_statistiques_limitees_aux_cours_du_niveau(self):
        reponse = self.client.get("/api/stats/")

        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        self.assertEqual(reponse.json()["resume"]["nb_cours"], 1)
        self.assertEqual(reponse.json()["resume"]["nb_seances"], 1)


class VerifierNiveauxCommandeTests(BaseCoursTest):
    def setUp(self):
        self.enseignant = self.creer_utilisateur(
            "enseignant@test.local", "ENSEIGNANT"
        )
        self.etudiant = self.creer_utilisateur(
            "etudiant@test.local", "ETUDIANT", niveau="L3", num_matricule="ETU-1"
        )
        self.cours_cible = cours.objects.create(
            nom_cours="Web", niveau="L2", enseignant=self.enseignant
        )
        self.cours_cible.etudiants.add(self.etudiant)

    def test_signale_sans_supprimer(self):
        sortie = StringIO()

        call_command("verifier_niveaux", stdout=sortie)

        contenu = sortie.getvalue()
        self.assertIn("Web", contenu)
        self.assertIn(self.etudiant.nom_complet, contenu)
        self.assertIn("Licence 3", contenu)
        self.assertIn("Aucune inscription n'a été supprimée", contenu)
        self.assertTrue(
            self.cours_cible.etudiants.filter(id=self.etudiant.id).exists()
        )

    def test_ne_signale_rien_quand_tout_est_coherent(self):
        self.cours_cible.etudiants.remove(self.etudiant)
        self.etudiant.niveau = "L2"
        self.etudiant.save(update_fields=["niveau"])
        self.cours_cible.etudiants.add(self.etudiant)
        sortie = StringIO()

        call_command("verifier_niveaux", stdout=sortie)

        self.assertIn("Aucune inscription incohérente", sortie.getvalue())
