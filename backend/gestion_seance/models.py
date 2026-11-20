"""Modèle des séances et gestion du jeton QR temporaire."""

import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from gestion_cours.models import cours

# Durée de vie d'un QR code, renouvelable par l'enseignant.
VALIDITE_QR_SECONDES = getattr(settings, "QR_TTL_SECONDS", 60)
# Fenêtre unique de projection et de scan : voir settings.MINUTES_OUVERTURE_AVANT.
MINUTES_OUVERTURE_AVANT = settings.MINUTES_OUVERTURE_AVANT


class Seance(models.Model):
    """Séance planifiée pour un cours."""

    class TypeSeance(models.TextChoices):
        CM = "CM", "Cours magistral"
        TD = "TD", "Travaux dirigés"
        TP = "TP", "Travaux pratiques"
        EXAMEN = "EXAMEN", "Examen"

    class Statut(models.TextChoices):
        A_VENIR = "a_venir", "À venir"
        OUVERTE = "ouverte", "Ouverte"
        EN_COURS = "en_cours", "En cours"
        TERMINEE = "terminee", "Terminée"

    cours = models.ForeignKey(cours, on_delete=models.CASCADE, related_name="seances")
    date_seance = models.DateField()
    heure_debut = models.TimeField()
    heure_fin = models.TimeField()
    salle = models.CharField(max_length=50, blank=True)
    type_seance = models.CharField(
        max_length=10,
        choices=TypeSeance.choices,
        default=TypeSeance.CM,
    )
    token_qr = models.CharField(
        max_length=100,
        unique=True,
        default=secrets.token_urlsafe,
        editable=False,
    )
    expiration_qr = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["date_seance", "heure_debut"]
        verbose_name = "Séance"
        verbose_name_plural = "Séances"
        indexes = [
            models.Index(fields=["date_seance", "heure_debut"]),
            models.Index(fields=["cours", "date_seance"]),
        ]

    def __str__(self):
        return f"{self.cours.nom_cours} – {self.date_seance:%d/%m/%Y} {self.heure_debut:%H:%M}"

    # --- Statut -------------------------------------------------------
    def _instant(self, heure):
        """Combine la date de la séance et une heure dans le fuseau courant."""
        return timezone.make_aware(
            timezone.datetime.combine(self.date_seance, heure),
            timezone.get_current_timezone(),
        )

    def _debut_seance(self):
        return self._instant(self.heure_debut)

    def _debut_projection(self):
        return self._debut_seance() - timedelta(minutes=MINUTES_OUVERTURE_AVANT)

    def _fin_projection(self):
        return self._instant(self.heure_fin)

    def statut(self):
        maintenant = timezone.now()
        if maintenant < self._debut_projection():
            return self.Statut.A_VENIR
        if maintenant < self._debut_seance():
            return self.Statut.OUVERTE
        if maintenant < self._fin_projection():
            return self.Statut.EN_COURS
        return self.Statut.TERMINEE

    @property
    def statut_libelle(self):
        return self.Statut(self.statut()).label

    @property
    def minutes_ouverture_avant(self):
        """Valeur exposée par l'API pour éviter toute duplication côté front."""
        return MINUTES_OUVERTURE_AVANT

    @property
    def heure_ouverture(self):
        """Heure locale à laquelle le QR et le scan deviennent acceptés."""
        return timezone.localtime(self._debut_projection()).strftime("%H:%M")

    @property
    def ouverture_qr(self):
        """Instant aware d'ouverture, utilisé par le compte à rebours du front."""
        return self._debut_projection()

    def est_ouverte(self):
        """Fenêtre complète : début − 5 min (inclus) jusqu'à la fin (exclue)."""
        maintenant = timezone.now()
        return self._debut_projection() <= maintenant < self._fin_projection()

    # --- QR ------------------------------------------------------------
    def peut_generer_qr(self):
        """Le QR est projetable de 5 min avant le début jusqu'à la fin."""
        return self.est_ouverte()

    def generer_qr(self):
        """Renouvelle le jeton et son expiration. Lève ValueError si hors fenêtre."""
        if not self.peut_generer_qr():
            raise ValueError(
                "Le QR code ne peut être généré que de "
                f"{MINUTES_OUVERTURE_AVANT} minutes avant le début jusqu'à la fin "
                "de la séance."
            )
        self.token_qr = secrets.token_urlsafe(16)
        self.expiration_qr = timezone.now() + timedelta(seconds=VALIDITE_QR_SECONDES)
        self.save(update_fields=["token_qr", "expiration_qr"])
        return self.token_qr

    def qr_est_valide(self):
        return bool(
            self.token_qr
            and self.expiration_qr
            and timezone.now() < self.expiration_qr
        )

    def secondes_restantes_qr(self):
        if not self.expiration_qr:
            return 0
        return max(0, int((self.expiration_qr - timezone.now()).total_seconds()))
