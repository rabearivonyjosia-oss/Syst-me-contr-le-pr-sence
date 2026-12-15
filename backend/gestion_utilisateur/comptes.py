"""Gestion des comptes du personnel (enseignants et administrateurs).

Réservé aux administrateurs : création, consultation, modification,
désactivation et suppression des comptes ENSEIGNANT et ADMIN. Les étudiants
restent gérés par l'inscription autonome et ne sont pas exposés ici.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, Q
from rest_framework import serializers, status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.exceptions import ErreurMetier
from core.permissions import EstAdmin

Utilisateur = get_user_model()

ROLES_PERSONNEL = (Utilisateur.Role.ENSEIGNANT, Utilisateur.Role.ADMIN)


def _autres_admins_actifs(exclure_pk):
    return (
        Utilisateur.objects.filter(is_active=True)
        .filter(Q(role=Utilisateur.Role.ADMIN) | Q(is_superuser=True))
        .exclude(pk=exclure_pk)
        .exists()
    )


class CompteSerializer(serializers.ModelSerializer):
    """Lecture et écriture d'un compte enseignant ou administrateur."""

    nom_complet = serializers.CharField(read_only=True)
    role_libelle = serializers.CharField(source="get_role_display", read_only=True)
    role = serializers.ChoiceField(choices=ROLES_PERSONNEL)
    nb_cours = serializers.IntegerField(read_only=True, default=0)
    password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, min_length=8,
        style={"input_type": "password"},
    )

    class Meta:
        model = Utilisateur
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "nom_complet",
            "role",
            "role_libelle",
            "telephone",
            "is_active",
            "nb_cours",
            "date_joined",
            "last_login",
            "password",
        ]
        read_only_fields = ["id", "date_joined", "last_login"]
        extra_kwargs = {
            "telephone": {"required": False, "allow_blank": True},
            "first_name": {"required": False, "allow_blank": True},
            "last_name": {"required": False, "allow_blank": True},
        }

    def validate_email(self, valeur):
        valeur = valeur.lower()
        requete = Utilisateur.objects.filter(email__iexact=valeur)
        if self.instance:
            requete = requete.exclude(pk=self.instance.pk)
        if requete.exists():
            raise serializers.ValidationError(
                "Un compte existe déjà avec cette adresse email."
            )
        return valeur

    def validate(self, attrs):
        instance = self.instance
        mot_de_passe = attrs.get("password") or ""
        if instance is None and not mot_de_passe:
            raise serializers.ValidationError(
                {"password": "Le mot de passe initial est obligatoire."}
            )
        if mot_de_passe:
            candidat = instance or Utilisateur(
                username=attrs.get("username", ""), email=attrs.get("email", "")
            )
            try:
                validate_password(mot_de_passe, user=candidat)
            except DjangoValidationError as erreur:
                raise serializers.ValidationError({"password": list(erreur.messages)})

        if instance is not None:
            demandeur = self.context["request"].user
            nouveau_role = attrs.get("role", instance.role)
            actif = attrs.get("is_active", instance.is_active)

            if instance.pk == demandeur.pk:
                if nouveau_role != Utilisateur.Role.ADMIN and not instance.is_superuser:
                    raise serializers.ValidationError(
                        {"role": "Vous ne pouvez pas retirer votre propre rôle d'administrateur."}
                    )
                if not actif:
                    raise serializers.ValidationError(
                        {"is_active": "Vous ne pouvez pas désactiver votre propre compte."}
                    )

            if instance.est_admin and (
                not actif or nouveau_role != Utilisateur.Role.ADMIN
            ) and not _autres_admins_actifs(instance.pk):
                raise ErreurMetier(
                    "Impossible : ce compte est le dernier administrateur actif.",
                    "dernier_admin",
                    status.HTTP_409_CONFLICT,
                )

            if (
                instance.role == Utilisateur.Role.ENSEIGNANT
                and nouveau_role != Utilisateur.Role.ENSEIGNANT
                and instance.cours_enseignant.exists()
            ):
                raise serializers.ValidationError(
                    {
                        "role": "Cet enseignant est responsable de cours : "
                        "réattribuez-les avant de changer son rôle."
                    }
                )
        return attrs

    def create(self, validated_data):
        mot_de_passe = validated_data.pop("password")
        return Utilisateur.objects.create_user(password=mot_de_passe, **validated_data)

    def update(self, instance, validated_data):
        mot_de_passe = validated_data.pop("password", "")
        for champ, valeur in validated_data.items():
            setattr(instance, champ, valeur)
        if mot_de_passe:
            instance.set_password(mot_de_passe)
        instance.save()
        return instance


class CompteViewSet(viewsets.ModelViewSet):
    """CRUD /api/auth/comptes/ — administrateurs uniquement.

    Filtres : `?role=ENSEIGNANT|ADMIN`, `?search=`, `?actif=true|false`.
    """

    serializer_class = CompteSerializer
    permission_classes = [IsAuthenticated, EstAdmin]
    pagination_class = None

    def get_queryset(self):
        requete = Utilisateur.objects.filter(role__in=ROLES_PERSONNEL).annotate(
            nb_cours=Count("cours_enseignant", distinct=True)
        )
        params = self.request.query_params
        role = (params.get("role") or "").upper()
        if role in ROLES_PERSONNEL:
            requete = requete.filter(role=role)
        actif = (params.get("actif") or "").lower()
        if actif in {"true", "1"}:
            requete = requete.filter(is_active=True)
        elif actif in {"false", "0"}:
            requete = requete.filter(is_active=False)
        recherche = (params.get("search") or "").strip()
        if recherche:
            requete = requete.filter(
                Q(username__icontains=recherche)
                | Q(first_name__icontains=recherche)
                | Q(last_name__icontains=recherche)
                | Q(email__icontains=recherche)
            )
        return requete.order_by("role", "last_name", "first_name", "username")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        compte = serializer.save()
        compte.nb_cours = 0
        return Response(
            {
                "detail": "Compte créé avec succès.",
                "compte": CompteSerializer(compte).data,
            },
            status=status.HTTP_201_CREATED,
        )

    def destroy(self, request, *args, **kwargs):
        compte = self.get_object()
        if compte.pk == request.user.pk:
            raise ErreurMetier(
                "Vous ne pouvez pas supprimer votre propre compte.",
                "suppression_soi_meme",
                status.HTTP_409_CONFLICT,
            )
        if compte.est_admin and not _autres_admins_actifs(compte.pk):
            raise ErreurMetier(
                "Impossible : ce compte est le dernier administrateur actif.",
                "dernier_admin",
                status.HTTP_409_CONFLICT,
            )
        nb_cours = compte.cours_enseignant.count()
        if nb_cours:
            raise ErreurMetier(
                f"Cet enseignant est responsable de {nb_cours} cours. "
                "Réattribuez-les ou désactivez le compte plutôt que de le supprimer.",
                "enseignant_a_des_cours",
                status.HTTP_409_CONFLICT,
            )
        compte.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
