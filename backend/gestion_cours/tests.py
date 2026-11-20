"""Tests de l'accès automatique aux cours par niveau (plus d'inscription manuelle)."""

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


class AccesAutomatiqueNiveauTests(BaseCoursTest):
    def setUp(self):
        self.enseignant = self.creer_utilisateur("enseignant@test.local", "ENSEIGNANT")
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

    def test_endpoints_d_inscription_manuelle_supprimes(self):
        for methode in (self.client.post, self.client.delete):
            reponse = methode(
                f"/api/cours/{self.cours_cible.id}/etudiants/",
                data=json.dumps({"etudiant_ids": [self.etudiant_l2.id]}),
                content_type="application/json",
            )
            # La route en lecture seule existe : écrire dessus renvoie 405.
            self.assertEqual(reponse.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        reponse = self.client.get(
            f"/api/cours/{self.cours_cible.id}/etudiants/disponibles/"
        )
        self.assertEqual(reponse.status_code, status.HTTP_404_NOT_FOUND)

    def test_liste_etudiants_actifs_du_niveau_en_lecture_seule(self):
        reponse = self.client.get(f"/api/cours/{self.cours_cible.id}/etudiants/")

        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        identifiants = [item["id"] for item in reponse.json()]
        self.assertEqual(identifiants, [self.etudiant_l2.id])

    def test_changement_de_niveau_autorise_et_impact_precis(self):
        impact = self.client.get(
            f"/api/cours/{self.cours_cible.id}/impact-niveau/", {"niveau": "L3"}
        )
        self.assertEqual(impact.status_code, status.HTTP_200_OK)
        self.assertEqual(impact.json()["actuels"], 1)
        self.assertEqual(impact.json()["futurs"], 1)

        reponse = self.client.patch(
            f"/api/cours/{self.cours_cible.id}/",
            data=json.dumps({"niveau": "L3"}),
            content_type="application/json",
        )
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.content)
        self.cours_cible.refresh_from_db()
        self.assertEqual(self.cours_cible.niveau, "L3")
        self.assertEqual(reponse.json()["nb_etudiants"], 1)

    def test_impact_niveau_invalide(self):
        reponse = self.client.get(
            f"/api/cours/{self.cours_cible.id}/impact-niveau/", {"niveau": "L9"}
        )
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(reponse.json()["code"], "filtre_invalide")

    def test_etudiant_ne_peut_pas_consulter_la_liste_du_cours(self):
        self.connecter(self.etudiant_l2)
        reponse = self.client.get(f"/api/cours/{self.cours_cible.id}/etudiants/")
        self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN)


class PerimetreEtudiantTests(BaseCoursTest):
    def setUp(self):
        self.enseignant = self.creer_utilisateur("enseignant@test.local", "ENSEIGNANT")
        self.etudiant = self.creer_utilisateur(
            "etudiant@test.local", "ETUDIANT", niveau="L2", num_matricule="ETU-1"
        )
        self.inactif = self.creer_utilisateur(
            "inactif@test.local", "ETUDIANT", niveau="L2", num_matricule="ETU-2"
        )
        self.inactif.is_active = False
        self.inactif.save(update_fields=["is_active"])
        self.cours_l2 = cours.objects.create(
            nom_cours="Web", niveau="L2", enseignant=self.enseignant
        )
        self.cours_l3 = cours.objects.create(
            nom_cours="Réseaux", niveau="L3", enseignant=self.enseignant
        )
        # Lien historique incohérent : il ne doit jamais élargir le périmètre.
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

    def test_etudiant_voit_les_cours_de_son_niveau_sans_inscription(self):
        self.connecter(self.etudiant)
        reponse = self.client.get("/api/cours/")

        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        resultats = reponse.json()["results"]
        self.assertEqual({item["id"] for item in resultats}, {self.cours_l2.id})
        self.assertEqual(resultats[0]["nb_seances_a_venir"], 1)

    def test_cours_d_un_autre_niveau_est_un_404(self):
        self.connecter(self.etudiant)
        reponse = self.client.get(f"/api/cours/{self.cours_l3.id}/")
        self.assertEqual(reponse.status_code, status.HTTP_404_NOT_FOUND)

    def test_etudiant_ne_voit_que_les_seances_de_son_niveau(self):
        self.connecter(self.etudiant)
        reponse = self.client.get("/api/seances/")

        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        identifiants = {item["id"] for item in reponse.json()["results"]}
        self.assertEqual(identifiants, {self.seance_l2.id})
        self.assertNotIn(self.seance_l3.id, identifiants)
        self.assertEqual(
            self.client.get(f"/api/seances/{self.seance_l3.id}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_statistiques_limitees_aux_cours_du_niveau(self):
        self.connecter(self.etudiant)
        reponse = self.client.get("/api/stats/")

        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        self.assertEqual(reponse.json()["resume"]["nb_cours"], 1)
        self.assertEqual(reponse.json()["resume"]["nb_seances"], 1)

    def test_compte_inactif_ne_voit_aucun_cours(self):
        self.connecter(self.inactif)
        reponse = self.client.get("/api/cours/")

        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        self.assertEqual(reponse.json()["count"], 0)
        self.assertEqual(
            self.client.get(f"/api/cours/{self.cours_l2.id}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )


class VerifierNiveauxCommandeTests(BaseCoursTest):
    """La commande historique signale les anciennes incohérences sans rien supprimer."""

    def setUp(self):
        self.enseignant = self.creer_utilisateur("enseignant@test.local", "ENSEIGNANT")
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
