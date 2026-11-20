"""Sérialiseurs des cours (plus d'inscription manuelle)."""

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from gestion_utilisateur.annuaire import etudiants_actifs_du_niveau

from .models import cours

Utilisateur = get_user_model()


class EtudiantSerializer(serializers.ModelSerializer):
    nom_complet = serializers.CharField(read_only=True)
    niveau_libelle = serializers.CharField(source="get_niveau_display", read_only=True)

    class Meta:
        model = Utilisateur
        fields = [
            "id",
            "username",
            "nom_complet",
            "email",
            "niveau",
            "niveau_libelle",
            "num_matricule",
        ]
        read_only_fields = fields


class CoursSerializer(serializers.ModelSerializer):
    enseignant = serializers.PrimaryKeyRelatedField(read_only=True)
    enseignant_nom = serializers.CharField(source="enseignant.nom_complet", read_only=True)
    niveau_libelle = serializers.CharField(source="get_niveau_display", read_only=True)
    nb_etudiants = serializers.SerializerMethodField()
    nb_seances = serializers.SerializerMethodField()
    nb_seances_a_venir = serializers.SerializerMethodField()
    enseignant_id = serializers.PrimaryKeyRelatedField(
        source="enseignant",
        queryset=Utilisateur.objects.filter(role=Utilisateur.Role.ENSEIGNANT),
        write_only=True,
        required=False,
    )

    class Meta:
        model = cours
        fields = [
            "id",
            "nom_cours",
            "niveau",
            "niveau_libelle",
            "enseignant",
            "enseignant_nom",
            "enseignant_id",
            "nb_etudiants",
            "nb_seances",
            "nb_seances_a_venir",
            "date_creation",
        ]
        read_only_fields = ["id", "enseignant", "enseignant_nom", "date_creation"]

    def get_nb_etudiants(self, obj):
        return etudiants_actifs_du_niveau(obj.niveau).count()

    def get_nb_seances(self, obj):
        return obj.seances.count()

    def get_nb_seances_a_venir(self, obj):
        maintenant = timezone.localtime()
        return obj.seances.filter(
            Q(date_seance__gt=maintenant.date())
            | Q(date_seance=maintenant.date(), heure_fin__gt=maintenant.time())
        ).count()

    def validate_nom_cours(self, valeur):
        valeur = " ".join((valeur or "").split())
        if len(valeur) < 2:
            raise serializers.ValidationError(
                "Le nom du cours doit contenir au moins 2 caractères."
            )
        return valeur

    def validate_niveau(self, valeur):
        niveaux = {choix[0] for choix in cours.NIVEAU_CHOICES}
        if valeur not in niveaux:
            raise serializers.ValidationError("Choisissez un niveau valide.")
        return valeur

    def validate(self, attrs):
        request = self.context["request"]
        destinataire = attrs.get("enseignant")
        if request.user.est_admin:
            if not self.instance and not destinataire:
                raise serializers.ValidationError(
                    {"enseignant_id": "Choisissez l'enseignant responsable du cours."}
                )
        else:
            if not request.user.est_enseignant:
                raise serializers.ValidationError(
                    "Seuls les enseignants et les administrateurs peuvent gérer les cours."
                )
            attrs["enseignant"] = request.user

        # Changer le niveau ne bloque plus : la liste des étudiants concernés
        # est recalculée dynamiquement (confirmation côté front).
        return attrs

    def create(self, validated_data):
        return cours.objects.create(**validated_data)
