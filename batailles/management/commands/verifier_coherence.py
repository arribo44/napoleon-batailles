"""Détecte les incohérences des fiches (lecture seule) : dates, âges, chiffres, lieux, doublons.

    python manage.py verifier_coherence              # résumé + 8 exemples par contrôle
    python manage.py verifier_coherence --exemples 0 # tous les cas
    python manage.py verifier_coherence --controle pertes_sup_forces

Les contrôles sont dans batailles/coherence.py ; le même rapport, avec des liens vers les fiches, est sur la page
/controle/ du site (réservée aux administrateurs).
"""

from django.core.management.base import BaseCommand

from batailles.coherence import verifier


class Command(BaseCommand):
    help = "Détecte les incohérences des fiches (dates, âges, chiffres, lieux, doublons), sans rien modifier."

    def add_arguments(self, parser):
        parser.add_argument("--exemples", type=int, default=8, help="Exemples affichés par contrôle (0 : tous)")
        parser.add_argument("--controle", help="N'afficher que ce contrôle (son code)")

    def handle(self, *args, exemples, controle, **opts):
        groupe_courant = None
        total = 0
        verifier_resultats = verifier()
        for c in verifier_resultats:
            if controle and c.code != controle:
                continue
            total += len(c.cas)
            if c.groupe != groupe_courant:
                self.stdout.write(self.style.MIGRATE_HEADING(f"\n=== {c.groupe}"))
                groupe_courant = c.groupe
            style = self.style.WARNING if c.cas else self.style.SUCCESS
            self.stdout.write(style(f"[{c.code}] {c.libelle} : {len(c.cas)}"))
            for cas in (c.cas if not exemples else c.cas[:exemples]):
                url = cas.liens[0][1] if cas.liens else ""
                self.stdout.write(f"    {cas.texte}" + (f"  → {url}" if url else ""))
            if exemples and len(c.cas) > exemples:
                self.stdout.write(f"    … et {len(c.cas) - exemples} autres (--controle {c.code} --exemples 0)")
        verifies = sum(len(c.verifies) for c in verifier_resultats if not controle or c.code == controle)
        self.stdout.write(self.style.MIGRATE_HEADING(f"\nTotal : {total} cas suspects"
                                                     + (f" ({verifies} vérifiés, jugés normaux, non comptés)" if verifies else "")))
