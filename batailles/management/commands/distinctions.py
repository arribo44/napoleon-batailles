"""Distinctions, hommages et inscriptions de l'arc de triomphe de l'Étoile, stockés en base.

- Distinction : Wikidata (P166 distinctions, P97 titres de noblesse), ligne « Distinctions » de l'infobox,
  distinctions et titres datés de la chronologie ; une ligne par distinction, sources fusionnées ;
- Hommage : ligne « Hommages » de l'infobox (arc de triomphe, voies, monuments, navires…) ;
- InscriptionArc : les 660 noms des quatre piliers de l'arc (article « Noms gravés sur l'arc de triomphe de
  l'Étoile ») : pilier, colonne, ligne, nom gravé, souligné (mort au combat), relié au militaire par son QID.

Tout passe par le cache Wikimedia (articles et entités déjà lus par les imports). Recalcule tout à chaque
lancement (aucune donnée saisie à la main dans ces tables). Le batch la relance à la fin (étape « distinctions »).

    python manage.py distinctions
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from batailles import wikimedia as w
from batailles.distinctions import ARTICLE_ARC, distinctions_militaire, hommages_militaire, inscriptions_arc
from batailles.models import Distinction, Evenement, Hommage, InscriptionArc, Militaire


class Command(BaseCommand):
    help = "Distinctions, hommages et noms gravés sur l'arc de triomphe des militaires (en base)"

    def handle(self, *args, **options):
        militaires = list(Militaire.objects.only("pk", "nom", "wikidata_id", "wikipedia_titre"))
        ents = w.entites({m.wikidata_id for m in militaires})
        qids = {v["id"] for e in ents.values() for p in ("P166", "P97")
                for v, _ in w.declarations(e, p) if isinstance(v, dict) and "id" in v}
        libelles = {q: w.libelle(e) for q, e in w.entites(qids).items() if "missing" not in e}
        evenements = {}
        for mid, type_, titre, d, prec in Evenement.objects.filter(
                type__in=[Evenement.Type.DISTINCTION, Evenement.Type.TITRE]).values_list(
                "militaire_id", "type", "titre", "date", "precision"):
            evenements.setdefault(mid, []).append((type_, titre, d, prec))

        distinctions, hommages, sans_article = [], [], 0
        for m in militaires:
            html = None
            if m.wikipedia_titre:
                try:
                    _, _, html = w.page_rendue(m.wikipedia_titre)
                except Exception:
                    sans_article += 1
            for d in distinctions_militaire(ents.get(m.wikidata_id), html, evenements.get(m.pk, []), libelles).items():
                cle, v = d
                distinctions.append(Distinction(militaire=m, cle=cle[:300], **v))
            for h in hommages_militaire(html):
                hommages.append(Hommage(militaire=m, **h))

        _, _, html_arc = w.page_rendue(ARTICLE_ARC)
        ins = inscriptions_arc(html_arc)
        qid_de = w.titres_vers_qids({i["wikipedia_titre"] for i in ins if i["wikipedia_titre"]})
        par_qid = {m.wikidata_id: m for m in militaires}
        inscriptions = []
        for i in ins:
            q = qid_de.get(i["wikipedia_titre"], "") or ""
            inscriptions.append(InscriptionArc(wikidata_id=q, militaire=par_qid.get(q), **i))

        with transaction.atomic():
            Distinction.objects.all().delete()
            Hommage.objects.all().delete()
            InscriptionArc.objects.all().delete()
            Distinction.objects.bulk_create(distinctions, batch_size=500)
            Hommage.objects.bulk_create(hommages, batch_size=500)
            InscriptionArc.objects.bulk_create(inscriptions, batch_size=500)

        decores = len({d.militaire_id for d in distinctions})
        dates = sum(1 for d in distinctions if d.date)
        relies = sum(1 for i in inscriptions if i.militaire_id)
        self.stdout.write(self.style.SUCCESS(
            f"{len(distinctions)} distinctions ({dates} datées) pour {decores} militaires ; {len(hommages)} hommages ; "
            f"arc de triomphe : {len(inscriptions)} noms gravés, dont {relies} militaires de la base"
            + (f" ; {sans_article} article(s) illisible(s)" if sans_article else "")))
