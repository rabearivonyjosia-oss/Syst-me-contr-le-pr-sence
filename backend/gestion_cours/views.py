"""Vues des cours : CRUD, étudiants du niveau et séances d'un cours.

Le rattachement manuel (`cours.etudiants`) n'est plus utilisé : l'accès est
déterminé par le niveau de l'étudiant et de son compte actif.
"""

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.exceptions import ErreurMetier
from core.permissions import EstGestionnaire
from gestion_seance.models import Seance
from gestion_seance.serializers import SeanceDetailEtudiantSerializer, SeanceSerializer
from gestion_utilisateur.annuaire import etudiants_actifs_du_niveau
from gestion_utilisateur.models import CustomUser

from .models import cours
from .serializers import CoursSerializer, EtudiantSerializer


class CoursViewSet(viewsets.ModelViewSet):
    """CRUD des cours.

    - administrateur : tous les cours ;
    - enseignant : ses cours ;
    - étudiant : tous les cours de son niveau (lecture seule), même sans
      rattachement historique.
    """

    serializer_class = CoursSerializer
    permission_classes = [IsAuthenticated]
    search_fields = ["nom_cours"]
    ordering_fields = ["nom_cours", "niveau", "date_creation"]
    ordering = ["nom_cours"]

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update", "destroy"}:
            return [IsAuthenticated(), EstGestionnaire()]
        return [IsAuthenticated()]

    def get_queryset(self):
        utilisateur = self.request.user
        requete = cours.objects.select_related("enseignant")
        if utilisateur.est_admin:
            pass
        elif utilisateur.est_enseignant:
            requete = requete.filter(enseignant=utilisateur)
        elif utilisateur.is_active:
            requete = requete.filter(niveau=utilisateur.niveau)
        else:
            requete = requete.none()

        if self.action == "list":
            niveau = self.request.query_params.get("niveau")
            if niveau:
                requete = requete.filter(niveau=niveau)
            recherche = self.request.query_params.get("search")
            if recherche:
                requete = requete.filter(nom_cours__icontains=recherche)
        return requete.order_by("nom_cours")

    def _cours_autorise(self, cours_cible):
        utilisateur = self.request.user
        if utilisateur.est_admin:
            return
        if cours_cible.enseignant_id != utilisateur.id:
            raise ErreurMetier(
                "Vous ne pouvez gérer que les cours dont vous êtes responsable.",
                "acces_refuse",
                status.HTTP_403_FORBIDDEN,
            )

    @action(detail=True, methods=["get"], url_path="etudiants")
    def etudiants(self, request, pk=None):
        """Liste en lecture seule des étudiants actifs du niveau du cours."""
        cours_cible = self.get_object()
        self._cours_autorise(cours_cible)
        etudiants = etudiants_actifs_du_niveau(cours_cible.niveau).order_by(
            "last_name", "first_name", "username"
        )
        return Response(EtudiantSerializer(etudiants, many=True).data)

    @action(detail=True, methods=["get"], url_path="impact-niveau")
    def impact_niveau(self, request, pk=None):
        """Compteurs avant/après un changement de niveau (confirmation front)."""
        cours_cible = self.get_object()
        self._cours_autorise(cours_cible)
        niveau = (request.query_params.get("niveau") or "").strip().upper()
        niveaux = {choix[0] for choix in CustomUser.Niveau.choices}
        if niveau not in niveaux:
            raise ErreurMetier("Choisissez un niveau valide.", "filtre_invalide")
        return Response(
            {
                "niveau_actuel": cours_cible.niveau,
                "libelle_actuel": cours_cible.get_niveau_display(),
                "actuels": etudiants_actifs_du_niveau(cours_cible.niveau).count(),
                "niveau_futur": niveau,
                "libelle_futur": CustomUser(niveau=niveau).get_niveau_display(),
                "futurs": etudiants_actifs_du_niveau(niveau).count(),
            }
        )

    @action(detail=True, methods=["get"], url_path="seances")
    def seances(self, request, pk=None):
        cours_cible = self.get_object()
        requete = (
            Seance.objects.filter(cours=cours_cible)
            .select_related("cours", "cours__enseignant")
            .order_by("date_seance", "heure_debut")
        )
        if request.user.est_etudiant:
            return Response(
                SeanceDetailEtudiantSerializer(
                    requete, many=True, context={"request": request}
                ).data
            )
        return Response(SeanceSerializer(requete, many=True).data)
