"""S\u00e9rialiseurs des cours et des inscriptions."""

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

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
        return obj.etudiants.count()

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
                "Le nom du cours doit contenir au moins 2 caract\u00e8res."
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
                    "Seuls les enseignants et les administrateurs peuvent g\u00e9rer les cours."
                )
            attrs["enseignant"] = request.user

        niveau = attrs.get("niveau")
        if self.instance and niveau and niveau != self.instance.niveau:
            incompatibles = self.instance.etudiants.exclude(niveau=niveau).order_by(
                "username"
            )
            nombre = incompatibles.count()
            if nombre:
                noms = ", ".join(
                    f"{etudiant.nom_complet} ({etudiant.get_niveau_display() or 'niveau non renseign\u00e9'})"
                    for etudiant in incompatibles[:5]
                )
                reste = nombre - 5
                suffixe = f" et {reste} autre(s)" if reste > 0 else ""
                raise serializers.ValidationError(
                    {
                        "niveau": (
                            f"Impossible de changer le niveau du cours : {nombre} "
                            f"\u00e9tudiant(s) inscrit(s) ne sont pas de ce niveau "
                            f"({noms}{suffixe}). Retirez-les du cours avant de "
                            "modifier le niveau."
                        )
                    }
                )
        return attrs

    def create(self, validated_data):
        return cours.objects.create(**validated_data)


class InscriptionEtudiantsSerializer(serializers.Serializer):
    """Inscription ou retrait d'\u00e9tudiants pour un cours donn\u00e9.

    Le cours est fourni dans le contexte de la vue. L'\u00e9ligibilit\u00e9
    (r\u00f4le, compte actif, niveau identique) n'est contr\u00f4l\u00e9e qu'\u00e0
    l'inscription : un retrait doit rester possible pour corriger une
    inscription existante.
    """

    etudiant_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )

    def validate_etudiant_ids(self, valeurs):
        ids = list(dict.fromkeys(valeurs))
        cours_cible = self.context.get("cours")
        if cours_cible is None:
            raise serializers.ValidationError(
                "Le cours cible est requis pour valider l'inscription."
            )

        utilisateurs = {
            utilisateur.id: utilisateur
            for utilisateur in Utilisateur.objects.filter(id__in=ids)
        }
        manquants = [identifiant for identifiant in ids if identifiant not in utilisateurs]
        if manquants:
            raise serializers.ValidationError(
                "Certains identifiants ne correspondent pas \u00e0 des \u00e9tudiants."
            )

        verifier_eligibilite = self.context.get("verifier_eligibilite", True)
        erreurs = []
        for identifiant in ids:
            etudiant = utilisateurs[identifiant]
            nom = etudiant.nom_complet
            if etudiant.role != Utilisateur.Role.ETUDIANT:
                erreurs.append(f"{nom} n'est pas un compte \u00e9tudiant.")
                continue
            if not verifier_eligibilite:
                continue
            if not etudiant.is_active:
                erreurs.append(
                    f"Le compte de {nom} est d\u00e9sactiv\u00e9 : il ne peut pas "
                    "\u00eatre inscrit \u00e0 un cours."
                )
                continue
            if etudiant.niveau != cours_cible.niveau:
                erreurs.append(
                    f"{nom} : cet \u00e9tudiant est en "
                    f"{etudiant.get_niveau_display() or 'niveau non renseign\u00e9'}, "
                    f"le cours est de niveau {cours_cible.get_niveau_display()}."
                )

        if erreurs:
            raise serializers.ValidationError(erreurs)
        return ids
