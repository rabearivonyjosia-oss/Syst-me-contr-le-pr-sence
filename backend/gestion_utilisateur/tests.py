"""Tests du CRUD des comptes enseignants / administrateurs (réservé aux admins)."""

from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from gestion_cours.models import cours

Utilisateur = get_user_model()
MOT_DE_PASSE = "MotDePasse2026!"
URL = "/api/auth/comptes/"


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ComptesTests(APITestCase):
    def creer(self, email, role, **extra):
        return Utilisateur.objects.create_user(
            username=email.split("@")[0], email=email, password=MOT_DE_PASSE,
            role=role, **extra,
        )

    def setUp(self):
        self.admin = self.creer("admin@test.local", "ADMIN")
        self.enseignant = self.creer("prof@test.local", "ENSEIGNANT")
        self.etudiant = self.creer(
            "etu@test.local", "ETUDIANT", niveau="L1", num_matricule="E1"
        )

    def test_acces_refuse_hors_admin(self):
        for utilisateur in (self.enseignant, self.etudiant):
            self.client.force_authenticate(utilisateur)
            self.assertEqual(self.client.get(URL).status_code, status.HTTP_403_FORBIDDEN)
            reponse = self.client.post(URL, {"username": "x", "email": "x@t.l",
                                             "role": "ADMIN", "password": MOT_DE_PASSE})
            self.assertEqual(reponse.status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(URL).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_liste_sans_etudiants_et_filtre_role(self):
        self.client.force_authenticate(self.admin)
        ids = {c["id"] for c in self.client.get(URL).json()}
        self.assertEqual(ids, {self.admin.id, self.enseignant.id})
        enseignants = self.client.get(URL, {"role": "ENSEIGNANT"}).json()
        self.assertEqual([c["id"] for c in enseignants], [self.enseignant.id])
        self.assertEqual(
            self.client.get(f"{URL}{self.etudiant.id}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_creation_modification_suppression(self):
        self.client.force_authenticate(self.admin)
        reponse = self.client.post(URL, {
            "username": "nouveau", "email": "Nouveau@Test.local",
            "first_name": "Jean", "last_name": "Rakoto",
            "role": "ENSEIGNANT", "password": MOT_DE_PASSE,
        })
        self.assertEqual(reponse.status_code, status.HTTP_201_CREATED, reponse.json())
        compte = Utilisateur.objects.get(email="nouveau@test.local")
        self.assertTrue(compte.check_password(MOT_DE_PASSE))
        self.assertNotIn("password", reponse.json()["compte"])

        reponse = self.client.patch(f"{URL}{compte.id}/", {"role": "ADMIN", "telephone": "034"})
        self.assertEqual(reponse.status_code, status.HTTP_200_OK, reponse.json())
        compte.refresh_from_db()
        self.assertEqual(compte.role, "ADMIN")

        reponse = self.client.patch(f"{URL}{compte.id}/", {"password": "NouveauSecret2026!"})
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        compte.refresh_from_db()
        self.assertTrue(compte.check_password("NouveauSecret2026!"))

        self.assertEqual(self.client.delete(f"{URL}{compte.id}/").status_code,
                         status.HTTP_204_NO_CONTENT)
        self.assertFalse(Utilisateur.objects.filter(pk=compte.id).exists())

    def test_creation_refuse_role_etudiant_et_mdp_manquant(self):
        self.client.force_authenticate(self.admin)
        reponse = self.client.post(URL, {"username": "a", "email": "a@t.local",
                                         "role": "ETUDIANT", "password": MOT_DE_PASSE})
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        reponse = self.client.post(URL, {"username": "b", "email": "b@t.local",
                                         "role": "ENSEIGNANT"})
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", reponse.json()["errors"])

    def test_protections_admin(self):
        self.client.force_authenticate(self.admin)
        url_soi = f"{URL}{self.admin.id}/"
        self.assertEqual(self.client.delete(url_soi).status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(self.client.patch(url_soi, {"is_active": False}).status_code,
                         status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.patch(url_soi, {"role": "ENSEIGNANT"}).status_code,
                         status.HTTP_400_BAD_REQUEST)

    def test_dernier_admin_protege(self):
        autre = self.creer("admin2@test.local", "ADMIN")
        self.client.force_authenticate(autre)
        # Deux admins actifs : on peut rétrograder l'autre.
        reponse = self.client.patch(f"{URL}{self.admin.id}/", {"role": "ENSEIGNANT"})
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        self.admin.refresh_from_db()
        self.admin.role = "ADMIN"
        self.admin.save()
        # Si `autre` n'est plus actif, self.admin devient le dernier admin actif.
        Utilisateur.objects.filter(pk=autre.pk).update(is_active=False)
        for charge in ({"is_active": False}, {"role": "ENSEIGNANT"}):
            reponse = self.client.patch(f"{URL}{self.admin.id}/", charge)
            self.assertEqual(reponse.status_code, status.HTTP_409_CONFLICT)
            self.assertEqual(reponse.json()["code"], "dernier_admin")
        self.assertEqual(self.client.delete(f"{URL}{self.admin.id}/").status_code,
                         status.HTTP_409_CONFLICT)

    def test_enseignant_avec_cours_non_supprimable(self):
        cours.objects.create(nom_cours="Algo", niveau="L1", enseignant=self.enseignant)
        self.client.force_authenticate(self.admin)
        reponse = self.client.delete(f"{URL}{self.enseignant.id}/")
        self.assertEqual(reponse.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(reponse.json()["code"], "enseignant_a_des_cours")
        reponse = self.client.patch(f"{URL}{self.enseignant.id}/", {"role": "ADMIN"})
        self.assertEqual(reponse.status_code, status.HTTP_400_BAD_REQUEST)
        liste = self.client.get(URL, {"role": "ENSEIGNANT"}).json()
        self.assertEqual(liste[0]["nb_cours"], 1)
        # La désactivation reste possible.
        reponse = self.client.patch(f"{URL}{self.enseignant.id}/", {"is_active": False})
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
