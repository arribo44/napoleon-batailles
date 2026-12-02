from django.core.management.base import BaseCommand, CommandError

from batailles import wikimedia as w
from batailles.models import Bataille


class Command(BaseCommand):
    help = ("Ajoute aux batailles leur résumé : premier paragraphe de l'introduction de l'article Wikipédia. "
            "Sans argument : les batailles qui n'en ont pas.")

    def add_arguments(self, parser):
        parser.add_argument("ids", nargs="*", help="pk des batailles (défaut : toutes celles sans résumé)")
        parser.add_argument("--force", action="store_true", help="Refaire aussi les batailles qui ont déjà un résumé")

    def handle(self, *args, ids, force, **opts):
        qs = Bataille.objects.filter(pk__in=ids) if ids else Bataille.objects.all()
        if not force:
            qs = qs.filter(resume="")
        batailles = list(qs.exclude(wikipedia_titre="").order_by("pk"))
        if not batailles:
            self.stdout.write("Aucune bataille à traiter.")
            return
        textes = w.resumes(b.wikipedia_titre for b in batailles)
        sans = []
        for b in batailles:
            texte = textes.get(b.wikipedia_titre, "")
            if not texte:
                sans.append(b)
                continue
            Bataille.objects.filter(pk=b.pk).update(resume=texte)
            self.stdout.write(f"{b.nom} : {texte[:100]}{'…' if len(texte) > 100 else ''}")
        self.stdout.write(f"{len(batailles) - len(sans)} résumé(s) enregistré(s)")
        if sans:
            # Article sans introduction lisible : compté comme échec (code retour 1, pour les scripts)
            raise CommandError("Sans résumé : " + ", ".join(b.nom for b in sans))
