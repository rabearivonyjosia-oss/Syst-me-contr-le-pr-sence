"""Signale les inscriptions dont le niveau ne correspond pas au cours."""

from django.core.management.base import BaseCommand

from gestion_cours.models import cours


class Command(BaseCommand):
    help = (
        "Liste les inscriptions incohérentes entre le niveau de l'étudiant et "
        "celui du cours, sans rien supprimer."
    )

    def handle(self, *args, **options):
        incoherences = []
        for cours_cible in cours.objects.prefetch_related("etudiants").order_by(
            "nom_cours"
        ):
            for etudiant in cours_cible.etudiants.all():
                if etudiant.niveau != cours_cible.niveau:
                    incoherences.append((cours_cible, etudiant))

        if not incoherences:
            self.stdout.write(
                self.style.SUCCESS("Aucune inscription incohérente détectée.")
            )
            return

        self.stdout.write(
            self.style.WARNING(
                f"{len(incoherences)} inscription(s) incohérente(s) détectée(s) :"
            )
        )
        for cours_cible, etudiant in incoherences:
            self.stdout.write(
                f" - Cours « {cours_cible.nom_cours} » "
                f"({cours_cible.get_niveau_display()}) : "
                f"{etudiant.nom_complet} ({etudiant.email}) est en "
                f"{etudiant.get_niveau_display() or 'niveau non renseigné'}."
            )
        self.stdout.write(
            "Aucune inscription n'a été supprimée automatiquement. "
            "Corrigez le niveau de l'étudiant ou retirez-le du cours."
        )
