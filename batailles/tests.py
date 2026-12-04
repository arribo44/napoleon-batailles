import datetime

from django.test import TestCase

from . import wikimedia as w
from .importation import _camp_par_nationalite
from .models import Militaire

HTML = """<div class="infobox_v3"><table><caption>Informations générales</caption>
<tr><th>Date</th><td><time datetime="1806-10-14">14 octobre 1806</time></td></tr>
<tr><th>Issue</th><td>Victoire française<sup class="reference">[1]</sup></td></tr></table>
<table><caption>Belligérants</caption><tr><td class="data"><a href="/wiki/Premier_Empire">Empire français</a></td>
<td class="data"><a href="/wiki/Royaume_de_Prusse">Prusse</a></td></tr></table>
<table><caption>Commandants</caption><tr><td class="data"><a href="/wiki/Napol%C3%A9on_Ier">Napoléon</a><br>
<a href="/wiki/Fichier:X.svg">x</a></td><td class="data">Hohenlohe</td></tr></table>
<p class="bloc"><a href="/wiki/Quatri%C3%A8me_Coalition">Quatrième Coalition</a></p></div>"""


class InfoboxTests(TestCase):
    def test_parser(self):
        ib = w.parser_infobox(HTML)
        self.assertEqual(ib["general"]["Date"]["dates"], ["1806-10-14"])
        self.assertEqual(ib["general"]["Issue"]["texte"], "Victoire française")
        self.assertEqual(len(ib["camps"]), 2)
        self.assertEqual(ib["camps"][0]["commandants"]["liens"], ["Napoléon Ier"])
        self.assertEqual(ib["camps"][1]["commandants"]["liens"], [])
        self.assertEqual(ib["guerre_liens"], ["Quatrième Coalition"])

    def test_date_wikidata_precision_annee(self):
        ent = {"claims": {"P569": [{"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {
            "value": {"time": "+1769-00-00T00:00:00Z", "precision": 9}}}}]}}
        self.assertEqual(w.date_de(ent, "P569").isoformat(), "1769-01-01")


class CoordonneesInfoboxTests(TestCase):
    def test_carte_infobox(self):
        html = HTML.replace("</div>", '<table><tr><th>Coordonnées</th><td><a class="mw-kartographer-maplink" '
                                      'data-lat="48.8347" data-lon="12.1397">48° 50′ nord</a></td></tr></table></div>')
        self.assertEqual(w.parser_infobox(html)["coordonnees"], [48.8347, 12.1397])
        self.assertNotIn("coordonnees", w.parser_infobox(HTML))


class CampTests(TestCase):
    def test_france_equivalences(self):
        # Q142 (France) doit correspondre au belligérant « Premier Empire » (Q71084)
        self.assertEqual(_camp_par_nationalite(["Q142"], [{"Q71084"}, {"Q27306"}]), 1)
        self.assertEqual(_camp_par_nationalite(["Q27306"], [{"Q71084"}, {"Q27306"}]), 2)
        self.assertIsNone(_camp_par_nationalite(["Q36"], [{"Q71084"}, {"Q27306"}]))

    def test_categorie(self):
        C = Militaire.Categorie
        self.assertEqual(Militaire.categorie_depuis(["maréchal d'Empire", "général"]), C.MARECHAL)
        self.assertEqual(Militaire.categorie_depuis(["général de division"], est_souverain=True), C.SOUVERAIN)
        self.assertEqual(Militaire.categorie_depuis(["generalfeldmarschall"]), C.GENERAL)
        self.assertEqual(Militaire.categorie_depuis(["colonel"]), C.AUTRE)


class ChronologieTests(TestCase):
    HTML = """<div class="mw-parser-output"><p>Résumé introductif le <time datetime="1763-01-26">26 janvier 1763</time>, ignoré.</p>
    <div class="mw-heading"><h2>Jeunesse</h2></div>
    <p>Son père mourut le <time datetime="1780-03-31">31 mars 1780</time><sup class="reference">[3]</sup>, laissant sa famille démunie. Phrase sans aucune date ici présente.
    En 1788, son régiment est envoyé à Grenoble, puis en <time datetime="1789-08">août 1789</time> ailleurs.
    Il est promu le 7 février 1790 adjudant sous-officier du régiment.</p>
    <div class="mw-heading"><h2>Notes et références</h2></div><p>Article consulté le <time datetime="2020-01-01">1er janvier 2020</time> sur le site.</p></div>"""

    def test_phrases_datees(self):
        from datetime import date
        from .chronologie import phrases_datees
        res = phrases_datees(self.HTML)
        self.assertEqual([(d, p) for d, p, _, _ in res],
                         [(date(1780, 3, 31), 11), (date(1788, 1, 1), 9), (date(1790, 2, 7), 11)])
        self.assertNotIn("[3]", res[0][2])
        self.assertEqual(res[0][3], "Jeunesse")


class CarriereTests(TestCase):
    MOTS = {"jean", "baptiste", "bernadotte", "charles", "xiv", "de", "suede"}

    def nominations(self, phrase, date):
        import datetime
        from .carriere import extraire_nominations
        d = datetime.date.fromisoformat(date)
        return [(n["type"], n["libelle"], n["date"].isoformat())
                for n in extraire_nominations(phrase, d, 11, self.MOTS)]

    def test_deux_grades_une_phrase(self):
        self.assertEqual(
            self.nominations("Le ⟦1785-06-16⟧16 juin 1785, Bernadotte est promu caporal, puis sergent le ⟦1785-08-31⟧31 août.", "1785-06-16"),
            [("grade", "caporal", "1785-06-16"), ("grade", "sergent", "1785-08-31")])

    def test_glose_et_date_suivante(self):
        self.assertEqual(
            self.nominations("Bernadotte reçoit les épaulettes de chef de brigade (colonel) le ⟦1794-04-04⟧4 avril 1794.", "1794-04-04"),
            [("grade", "chef de brigade", "1794-04-04")])

    def test_date_de_la_proposition(self):
        res = self.nominations("Le ⟦1800-01-24⟧24 janvier 1800, il est nommé conseiller d'État à la section de la guerre, "
                               "puis désigné le 18 avril suivant au poste de commandant en chef de l'armée de l'Ouest.", "1800-01-24")
        self.assertEqual(res, [("fonction", "conseiller d'État", "1800-01-24"),
                               ("fonction", "commandant en chef de l'armée de l'Ouest", "1800-04-18")])

    def test_autre_personne(self):
        self.assertEqual(self.nominations("Charles XIII devint roi de Norvège sous le nom de Charles II.", "1814-11-04"), [])
        self.assertEqual(self.nominations("Il vainquit le maréchal Oudinot puis le général de division Dupont.", "1813-08-23"), [])
        self.assertEqual(self.nominations("Il est nommé gouverneur du Hanovre, avant la proclamation de Napoléon comme empereur des Français.", "1804-05-14"),
                         [("fonction", "gouverneur du Hanovre", "1804-05-14")])

    def test_normalisation_wikidata(self):
        from .carriere import normaliser_grade
        self.assertEqual(normaliser_grade("Nommé maréchal d'Empire")[0], "maréchal d'Empire")
        self.assertEqual(normaliser_grade("Grands officiers de l'Empire français"), (None, None))

    def test_distinctions_enchainees(self):
        self.assertEqual(
            self.nominations("Il fut fait grand-officier de la Légion d'honneur le ⟦1804-07-12⟧12 juillet 1804 "
                             "et grand-aigle de l'ordre le ⟦1805-02-02⟧2 février 1805.", "1804-07-12"),
            [("distinction", "grand-officier de la Légion d'honneur", "1804-07-12"),
             ("distinction", "grand-aigle de la Légion d'honneur", "1805-02-02")])


class CarriereNeyDavoutTests(TestCase):
    DAVOUT = {"louis", "nicolas", "davout"}

    def nominations(self, phrase, date, mots):
        import datetime
        from .carriere import extraire_nominations
        d = datetime.date.fromisoformat(date)
        return [(n["type"], n["libelle"], n["date"].isoformat()) for n in extraire_nominations(phrase, d, 11, mots)]

    def test_titre_d_un_autre(self):
        # Article de Davout : le titre revient à Bernadotte
        self.assertEqual(self.nominations(
            "Davout est chargé de faire occuper la Poméranie suédoise, provoquant une crise avec la Suède alors "
            "dirigée par Bernadotte, nouvellement élu prince héritier de Suède sous le nom de Charles Jean.",
            "1812-02-01", self.DAVOUT), [])

    def test_grade_d_un_autre_participiale(self):
        # Article de Lannes : le lieutenant est Pouzet, pas Lannes
        self.assertEqual(self.nominations(
            "Il est élu sous-lieutenant de ce bataillon le ⟦1792-06-20⟧20 juin de cette même année, "
            "le lieutenant en étant le futur général Pouzet.", "1792-06-20", {"jean", "lannes"}),
            [("grade", "sous-lieutenant", "1792-06-20")])

    def test_titres_d_apostrophe_et_fait(self):
        self.assertEqual(self.nominations(
            "Davout est fait duc d'Auerstaedt par lettres patentes du ⟦1808-07-02⟧2 juillet 1808 et prince "
            "d'Eckmühl par lettres patentes du ⟦1809-08-15⟧15 août 1809.", "1808-07-02", self.DAVOUT),
            [("titre", "duc d'Auerstaedt", "1808-07-02"), ("titre", "prince d'Eckmühl", "1809-08-15")])
        self.assertEqual(self.nominations("Davout est quant à lui fait duc d'Auerstaedt le ⟦1808-03-01⟧1er mars 1808.",
                                          "1808-03-01", self.DAVOUT), [("titre", "duc d'Auerstaedt", "1808-03-01")])

    def test_voix_active(self):
        self.assertEqual(self.nominations(
            "L'Empereur nomme dès son retour à Paris, le ⟦1815-03-20⟧20 mars 1815, le maréchal Davout au poste de "
            "ministre de la Guerre.", "1815-03-20", self.DAVOUT), [("fonction", "ministre de la Guerre", "1815-03-20")])

    def test_election(self):
        self.assertEqual(self.nominations(
            "Il s'enrôle en tant que volontaire et est élu le ⟦1791-09-26⟧26 septembre 1791 lieutenant-colonel "
            "du 3e bataillon de volontaires de l'Yonne.", "1791-09-26", self.DAVOUT),
            [("grade", "lieutenant-colonel", "1791-09-26")])

    def test_ligne_etats_de_service(self):
        from .carriere import extraire_ligne_service
        self.assertEqual(extraire_ligne_service("29 octobre 1792 : Sous-lieutenant au 5e hussards")["grade"], "sous-lieutenant")
        self.assertEqual(extraire_ligne_service("15 octobre 1794 : Adjudant général chef de brigade à l'armée de Sambre et Meuse")["grade"],
                         "chef de brigade")
        self.assertEqual(extraire_ligne_service("8 février 1813 : Prince de la Moskowa")["type"], "titre")
        self.assertEqual(extraire_ligne_service("3 février 1793 : Aide de camp du général de division Lamarche")["type"], "fonction")
        self.assertEqual(extraire_ligne_service("1er avril 1792 : Maréchal des logis chef")["grade"], "maréchal des logis-chef")
        self.assertIsNone(extraire_ligne_service("Il remporte la bataille : une victoire décisive"))


class EffectifsTests(TestCase):
    def analyser(self, texte, section):
        from .effectifs import analyser
        return [(r["categorie"], r["valeur_min"], r["valeur_max"]) for r in analyser(texte, section)]

    def test_forces(self):
        self.assertEqual(self.analyser("75 000\n139 canons", "forces"), [("hommes", 75000, 75000), ("canons", 139, 139)])
        self.assertEqual(self.analyser("41 000 hommes en renfort (non-engagés)", "forces"), [("renforts", 41000, 41000)])
        self.assertEqual(self.analyser("environ 30 000 fantassins dont 8 000 cavaliers", "forces"), [("hommes", 30000, 30000)])
        self.assertEqual(self.analyser("Le 6e corps : 20 000 hommes", "forces"), [("hommes", 20000, 20000)])

    def test_pertes(self):
        self.assertEqual(self.analyser("10 000 – 12 000 morts", "pertes"), [("morts", 10000, 12000)])
        self.assertEqual(self.analyser("13 000 morts ou blessés", "pertes"), [("morts_blesses", 13000, 13000)])
        self.assertEqual(self.analyser("11 500 prisonniers 180 canons", "pertes"),
                         [("prisonniers", 11500, 11500), ("canons_perdus", 180, 180)])
        self.assertEqual(self.analyser("45 à 50 drapeaux", "pertes"), [("drapeaux", 45, 50)])
        self.assertEqual(self.analyser("Tués : 1 200", "pertes"), [("morts", 1200, 1200)])
        self.assertEqual(self.analyser("8 000 morts, blessés ou prisonniers", "pertes"), [("pertes", 8000, 8000)])


class CarriereMoreauTests(TestCase):
    MOREAU = {"jean", "victor", "marie", "moreau"}

    def nominations(self, phrase, date):
        import datetime
        from .carriere import extraire_nominations
        return [(n["type"], n["libelle"], n["date"].isoformat())
                for n in extraire_nominations(phrase, datetime.date.fromisoformat(date), 11, self.MOREAU)]

    def test_promotion_comme(self):
        self.assertEqual(self.nominations(
            "À la fin de l'année 1793 le ⟦12-20⟧20 décembre, la bonne conduite de son bataillon lui assurent une "
            "promotion comme général de brigade, en même temps que Napoléon Bonaparte.", "1793-12-20"),
            [("grade", "général de brigade", "1793-12-20")])

    def test_pronom_complement(self):
        self.assertEqual(self.nominations(
            "Carnot, réputé pour avoir bon œil, le promeut général de division le ⟦1794-04-14⟧14 avril 1794, "
            "et lui donne le commandement de l'aile droite.", "1794-04-14"),
            [("grade", "général de division", "1794-04-14")])


class GrapheTests(TestCase):
    """Graphe Kùzu : Ney (fils de Pierre Ney) sert sous Napoléon à Eylau, contre Bennigsen."""

    def setUp(self):
        import datetime
        import tempfile
        from .models import Bataille, Evenement, Participation, Personne, Relation

        self.dossier = tempfile.TemporaryDirectory()
        self.chemin = f"{self.dossier.name}/graphe.kuzu"
        eylau = Bataille.objects.create(
            nom="Bataille d'Eylau", wikidata_id="Q1", wikipedia_titre="Bataille d'Eylau",
            date_debut=datetime.date(1807, 2, 7),
            camps=[{"commandants": "• Napoléon\n• Michel Ney"}, {"commandants": "• Levin August von Bennigsen"}])
        m = lambda q, nom, **kw: Militaire.objects.create(nom=nom, wikidata_id=q, **kw)
        napoleon = m("Q517", "Napoléon Ier", wikipedia_titre="Napoléon Ier", categorie=Militaire.Categorie.SOUVERAIN)
        ney = m("Q40756", "Michel Ney", wikipedia_titre="Michel Ney")
        bennigsen = m("Q2", "Levin August Gottlieb Theophil von Bennigsen")
        soldat = m("Q3", "Soldat russe")
        C = Participation.Role.COMMANDANT
        for mil, camp, role in ((napoleon, 1, C), (ney, 1, C), (bennigsen, 2, C), (soldat, 2, "participant")):
            Participation.objects.create(militaire=mil, bataille=eylau, camp=camp, role=role, source="infobox")
        pere = Personne.objects.create(nom="Pierre Ney", wikidata_id="Q10")
        Relation.objects.create(militaire=ney, personne=pere, type=Relation.Type.PARENT)
        Evenement.objects.create(militaire=napoleon, date=datetime.date(1810, 4, 1), type=Evenement.Type.FAMILLE,
                                 titre="Mariage avec Marie-Louise d'Autriche", source="wikidata")

    def tearDown(self):
        self.dossier.cleanup()

    def explorer(self, profondeur, types):
        from .graphe import Graphe, construire_graphe
        construire_graphe(self.chemin, journal=lambda *a: None)
        r = Graphe(self.chemin).explorer("Q40756", profondeur, types)
        return r, {i: n["profondeur"] for i, n in r["noeuds"].items() if n["genre"] == "personne"}

    def test_commandement_et_famille(self):
        r, niveaux = self.explorer(1, ["famille", "commandement"])
        self.assertEqual(niveaux, {"Q40756": 0, "Q517": 1, "Q10": 1})
        lien = next(l for l in r["liens"] if l["type"] == "commandement")
        self.assertEqual((lien["de"], lien["vers"], lien["batailles"]),
                         ("Q40756", "Q517", [("Bataille d'Eylau", "1807-02-07")]))

    def test_profondeur_et_mariage(self):
        _, niveaux = self.explorer(2, ["commandement", "mariage"])
        self.assertEqual(niveaux, {"Q40756": 0, "Q517": 1, "nom:Marie-Louise d'Autriche": 2})

    def test_liaison_distincte_du_mariage(self):
        """Une compagne (Wikidata P451) n'est pas une épouse, et ne crée pas d'alliance."""
        from .graphe import Graphe, construire_graphe, raisons
        from .models import LienPersonne
        N = LienPersonne.Nature
        LienPersonne.objects.create(de_id="Q517", de_nom="Napoléon Ier", vers_id="Q20", vers_nom="Albine",
                                    nature=N.CONJOINT, libelle="compagne", source="wikidata")
        LienPersonne.objects.create(de_id="Q21", de_nom="Frère d'Albine", vers_id="Q20", vers_nom="Albine",
                                    nature=N.FRATRIE, libelle="frère", source="wikidata")
        construire_graphe(self.chemin, journal=lambda *a: None)
        g = Graphe(self.chemin)
        r = g.explorer("Q517", 1, ["mariage", "famille"])
        liaison = next(l for l in r["liens"] if l["type"] == "mariage" and "Q20" in (l["de"], l["vers"]))
        self.assertTrue(liaison["liaison"])
        self.assertEqual(raisons(r, "Q20"), ["Albine et Napoléon Ier ont eu une liaison"])
        # Pas d'alliance déduite (le frère d'Albine n'est pas beau-frère de Napoléon)
        self.assertNotIn("Q21", r["noeuds"])
        napoleon = next(p for p in g.personnes() if p["id"] == "Q517")
        self.assertEqual(napoleon["mariage"], 1)  # Marie-Louise ; la liaison n'est pas comptée

    def test_bataille_et_chef_adverse(self):
        from .graphe import raisons
        r, niveaux = self.explorer(1, ["bataille", "commandement"])
        self.assertEqual(set(niveaux), {"Q40756", "Q517", "Q2", "Q3"})
        # Chef du camp 2 reconnu malgré un nom plus long que dans l'infobox
        from .graphe import Graphe
        self.assertEqual(Graphe(self.chemin).requete(
            "MATCH (a:Personne {id:'Q3'})-[r:SOUS_ORDRES]->(b:Personne) RETURN b.id, r.bataille"),
            [["Q2", "Bataille d'Eylau"]])
        self.assertEqual(raisons(r, "Q2"), ["Eylau 1807 : contre Michel Ney"])

    def test_page_reseau(self):
        from unittest import mock
        from django.urls import reverse
        from . import graphe
        with mock.patch.object(graphe, "CHEMIN_DEFAUT", graphe.Path(self.chemin)):
            liste = self.client.get(reverse("reseau"))  # construit le graphe s'il manque
            self.assertContains(liste, "Aucune personne n'est encore choisie")
            Militaire.objects.filter(wikidata_id="Q40756").update(dans_reseau=True)
            liste = self.client.get(reverse("reseau"))
            self.assertContains(liste, "?personne=Q40756")
            self.assertNotContains(liste, "?personne=Q517")  # Napoléon non coché
            page = self.client.get(reverse("reseau"), {"personne": "Q40756", "profondeur": "1", "type": "commandement"})
            self.assertContains(page, "Réseau de")
            self.assertContains(page, "commande Michel Ney (Eylau 1807)")
            self.assertEqual(set(page.context["resultat"]["noeuds"]), {"Q40756", "Q517"})  # pas la famille
            self.assertContains(self.client.get(reverse("reseau"), {"personne": "Q999"}), "Personne introuvable")

    def test_admin_liste_reseau(self):
        from django.contrib.auth.models import User
        self.client.force_login(User.objects.create_superuser("admin", "", "x"))
        for url in ("/admin/batailles/militaire/", "/admin/batailles/personne/?relations__type__exact=parent"):
            self.assertContains(self.client.get(url), "dans_reseau")
        # Action groupée « Ajouter à la liste Réseau »
        ids = list(Militaire.objects.values_list("pk", flat=True))
        self.client.post("/admin/batailles/militaire/", {"action": "ajouter_au_reseau", "_selected_action": ids})
        self.assertEqual(Militaire.objects.filter(dans_reseau=True).count(), len(ids))


class CommandeChronologieTests(TestCase):
    """construire_chronologie passe les militaires déjà traités, sauf avec --force."""

    def setUp(self):
        from django.utils import timezone
        maintenant = timezone.now()
        self.neuf = Militaire.objects.create(nom="Neuf", wikidata_id="Q1")
        self.chrono = Militaire.objects.create(nom="Chrono", wikidata_id="Q2", chronologie_maj=maintenant)
        self.complet = Militaire.objects.create(nom="Complet", wikidata_id="Q3", chronologie_maj=maintenant,
                                                entourage_maj=maintenant)

    def traites(self, *args):
        from io import StringIO
        from unittest import mock
        from django.core.management import call_command
        with mock.patch("batailles.management.commands.construire_chronologie.construire_chronologie") as c:
            call_command("construire_chronologie", *args, stdout=StringIO())
        return {appel.args[0].nom for appel in c.call_args_list}

    def test_passe_les_deja_traites(self):
        self.assertEqual(self.traites("--tous"), {"Neuf"})
        self.assertEqual(self.traites("--tous", "--entourage"), {"Neuf", "Chrono"})
        self.assertEqual(self.traites("Q3"), set())
        self.assertEqual(self.traites("--tous", "--force"), {"Neuf", "Chrono", "Complet"})
        self.assertEqual(self.traites("Q3", "--entourage", "--force"), {"Complet"})


class FicheTests(TestCase):
    """Type de décès, descendance et liens tirés de la section familiale (sans appel réseau)."""

    RESUME = """<div class="mw-parser-output"><p>{}</p>
    <div class="mw-heading"><h2>Biographie</h2></div><p>Il naît le <time datetime="1769-01-10">10 janvier 1769</time>.</p></div>"""

    def _militaire(self, **kw):
        from datetime import date
        return Militaire.objects.create(nom=kw.pop("nom", "Michel Ney"), wikidata_id=kw.pop("q", "Q40756"),
                                        date_deces=kw.pop("deces", date(1815, 12, 7)), **kw)

    def test_fusille_d_apres_le_resume(self):
        from .fiche import classer_deces
        m = self._militaire()
        html = self.RESUME.format("Michel Ney, né en 1769 à Sarrelouis et mort fusillé le 7 décembre 1815 à Paris, est un maréchal.")
        type_, cause, justif = classer_deces(m, {}, html, {})
        self.assertEqual(type_, Militaire.TypeDeces.EXECUTE)
        self.assertIn("fusillé", cause)
        self.assertIn("résumé", justif)

    def test_article_prime_sur_wikidata_naturel(self):
        # Lannes : Wikidata dit « causes naturelles », l'article dit « à la suite des blessures reçues à Essling »
        from datetime import date
        from .fiche import classer_deces
        m = self._militaire(nom="Jean Lannes", q="Q273032", deces=date(1809, 5, 31))
        ent = {"claims": {"P1196": [{"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {"value": {"id": "Q3739104"}}}}]}}
        html = self.RESUME.format("Jean Lannes, mort le 31 mai 1809 sur l'île de Lobau, à la suite des blessures reçues à la bataille d'Essling, est un général.")
        type_, _, _ = classer_deces(m, ent, html, {"Q3739104": "causes naturelles"})
        self.assertEqual(type_, Militaire.TypeDeces.COMBAT)
        type_, cause, _ = classer_deces(m, ent, self.RESUME.format("Jean Lannes est un général."), {"Q3739104": "causes naturelles"})
        self.assertEqual((type_, cause), (Militaire.TypeDeces.NATURELLE, "causes naturelles"))

    def test_bataille_peu_avant_la_mort(self):
        from datetime import date
        from .fiche import classer_deces
        from .models import Bataille, Participation
        m = self._militaire(nom="Jean Lannes", q="Q273032", deces=date(1809, 5, 31))
        b = Bataille.objects.create(nom="Bataille d'Essling", wikidata_id="Q1", wikipedia_titre="Bataille d'Essling",
                                    date_debut=date(1809, 5, 21))
        Participation.objects.create(militaire=m, bataille=b, source="infobox")
        type_, cause, justif = classer_deces(m, {}, self.RESUME.format("Jean Lannes est un général."), {})
        self.assertEqual(type_, Militaire.TypeDeces.COMBAT)
        self.assertIn("10 jours après la bataille d'Essling", justif)

    FAMILLE = """<div class="mw-parser-output"><div class="mw-heading"><h2>Biographie</h2></div><p>Texte.</p>
    <div class="mw-heading"><h3>Mariage et descendance</h3></div>
    <p>Il épouse <a href="/wiki/Agla%C3%A9_Augui%C3%A9">Aglaé Auguié</a> (1782-1854), dame du palais de l'impératrice <a href="/wiki/Jos%C3%A9phine_de_Beauharnais">Joséphine</a> de 1804 à 1810 :</p>
    <ul><li>nièce de <a href="/wiki/Madame_Campan">Madame Campan</a> ;</li>
    <li>sœur d'Adèle Auguié (1784-1813), dame de compagnie de la <a href="/wiki/Hortense_de_Beauharnais">reine Hortense</a> et épouse du général <a href="/wiki/Armand_Louis_Debroc">Armand Louis Debroc</a>.</li></ul>
    <p>De son mariage avec Aglaé, naissent deux fils :</p>
    <ol><li><a href="/wiki/Napol%C3%A9on_Joseph_Ney">Napoléon Joseph Ney</a> (1803-1857), prince ;
      <ul><li>Ensemble, ils eurent :<ul><li>Jeanne (1830-1890), religieuse.</li></ul></li></ul></li>
    <li><a href="/wiki/Edgar_Ney">Edgar Ney</a> (1812-1882).</li></ol>
    <div class="mw-heading"><h2>Hommages</h2></div><p>Statue.</p></div>"""
    QIDS = {"Aglaé Auguié": "Q1", "Joséphine de Beauharnais": "Q2", "Madame Campan": "Q3", "Hortense de Beauharnais": "Q4",
            "Armand Louis Debroc": "Q5", "Napoléon Joseph Ney": "Q6", "Edgar Ney": "Q7"}
    HUMAINS = {"Q1": "Aglaé Auguié", "Q2": "Joséphine de Beauharnais", "Q3": "Henriette Campan",
               "Q4": "Hortense de Beauharnais", "Q5": "Armand Louis Debroc", "Q6": "Napoléon Joseph Ney", "Q7": "Edgar Ney"}

    def test_descendance(self):
        from .fiche import extraire_descendance, generations
        d = extraire_descendance(self.FAMILLE)
        self.assertEqual(d["section"], "Mariage et descendance")
        self.assertEqual([b["type"] for b in d["blocs"]], ["p", "liste", "p", "liste"])
        self.assertNotIn("generation", d["blocs"][1]["items"][0])      # « nièce de … » : pas un enfant
        enfants = d["blocs"][3]["items"]
        self.assertEqual([e["personne"]["nom"] for e in enfants], ["Napoléon Joseph Ney", "Edgar Ney"])
        self.assertEqual(generations(d), {1: 2, 2: 1})                  # « Ensemble, ils eurent » : en-tête

    def test_liens_section_familiale(self):
        from .fiche import extraire_descendance, liens_descendance
        m = self._militaire(sexe="M")
        liens = liens_descendance(m, extraire_descendance(self.FAMILLE), self.QIDS, self.HUMAINS, {"Q1": "F", "Q4": "F"})
        phrases = {str(l) for l in liens}
        self.assertIn("Aglaé Auguié est dame du palais de Joséphine de Beauharnais", phrases)
        self.assertIn("Aglaé Auguié est nièce de Henriette Campan", phrases)
        self.assertIn("Aglaé Auguié est sœur de Adèle Auguié", phrases)
        self.assertIn("Adèle Auguié est dame de compagnie de Hortense de Beauharnais", phrases)
        self.assertIn("Adèle Auguié est épouse de Armand Louis Debroc", phrases)   # et non Hortense
        parents = {(l.de_id, l.vers_nom) for l in liens if l.nature == "parent"}
        self.assertEqual(parents, {("Q40756", "Napoléon Joseph Ney"), ("Q40756", "Edgar Ney"), ("Q6", "Jeanne")})
        adele = next(l for l in liens if l.de_nom == "Adèle Auguié")
        self.assertEqual(adele.de_id, "nom:Adèle Auguié@Q40756")

    def test_alliance_deduite_dans_le_graphe(self):
        import tempfile
        from pathlib import Path
        from .graphe import Graphe, construire_graphe
        from .models import LienPersonne, Personne, Relation
        m = self._militaire(sexe="M")
        aglae = Personne.objects.create(nom="Aglaé Auguié", wikidata_id="Q1", sexe="F")
        Relation.objects.create(militaire=m, personne=aglae, type="conjoint", lien="épouse")
        LienPersonne.objects.create(de_id="Q1", de_nom="Aglaé Auguié", vers_id="nom:Adèle", vers_nom="Adèle Auguié",
                                    nature="fratrie", libelle="sœur", source="wikipedia")
        LienPersonne.objects.create(de_id="nom:Adèle", de_nom="Adèle Auguié", vers_id="Q4", vers_nom="Hortense",
                                    nature="professionnel", libelle="dame de compagnie", source="wikipedia")
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "g.kuzu"
            construire_graphe(chemin, journal=lambda *a: None)
            with Graphe(chemin) as g:
                r = g.explorer("Q40756", 2, ["famille", "mariage", "professionnel"])
        liens = {(l["de"], l["vers"], l.get("libelle")) for l in r["liens"]}
        self.assertIn(("nom:Adèle", "Q40756", "belle-sœur"), liens)
        self.assertIn(("nom:Adèle", "Q4", "dame de compagnie"), liens)


class TraitesTests(TestCase):
    def test_lieu_depuis_le_titre(self):
        from .traites import RE_LIEU_TITRE
        self.assertEqual(RE_LIEU_TITRE.match("Traité de Badajoz").group(1), "Badajoz")
        self.assertEqual(RE_LIEU_TITRE.match("Traité de Paris du 9 octobre 1801").group(1), "Paris")
        self.assertEqual(RE_LIEU_TITRE.match("Armistice de Foligno").group(1), "Foligno")
        self.assertEqual(RE_LIEU_TITRE.match("Traité de Paris (1801)").group(1), "Paris")

    def test_resume_et_infobox(self):
        from .traites import infobox_article, resume_article
        html = """<div class="mw-parser-output"><table class="infobox_v2"><tr><th>Signé</th><td>9 février 1801<sup class="reference">[1]</sup></td></tr></table>
        <p>Le traité de Lunéville est signé<sup class="reference">[2]</sup> en 1801.</p>
        <div class="mw-heading"><h2>Contexte</h2></div><p>Suite.</p></div>"""
        self.assertEqual(resume_article(html), "Le traité de Lunéville est signé en 1801.")
        self.assertEqual(infobox_article(html), {"Signé": "9 février 1801"})


class HomonymieTests(TestCase):
    HTML = """<div class="mw-parser-output"><div id="homonymie">Cette page d'homonymie répertorie…</div><ul>
    <li><a class="new" href="/w/index.php?title=Bataille_de_Castiglione_(1702)">Bataille de Castiglione (1702)</a></li>
    <li><a href="/wiki/Bataille_de_Castiglione_(1706)">1706</a></li>
    <li><a href="/wiki/Bataille_de_Castiglione_(1796)">1796</a></li></ul></div>"""

    def test_choix_periode_napoleonienne(self):
        self.assertTrue(w.est_homonymie(self.HTML))
        self.assertEqual(w.liens_homonymie(self.HTML), ["Bataille de Castiglione (1706)", "Bataille de Castiglione (1796)"])
        self.assertEqual(w.choisir_homonyme(self.HTML), "Bataille de Castiglione (1796)")
        self.assertFalse(w.est_homonymie(HTML))  # infobox d'Iéna
        # Article avec un renvoi « Pour les articles homonymes » (classe « disambig ») : pas une homonymie
        self.assertFalse(w.est_homonymie('<div class="hatnote disambig">Pour les articles homonymes…</div>', {"wikibase_item": "Q1"}))
        self.assertTrue(w.est_homonymie("", {"disambiguation": ""}))


class InfoboxVideTests(TestCase):
    """Article sans infobox : repli sur Wikidata pour une vraie bataille seulement."""

    def test_repli(self):
        from unittest import mock

        from .importation import _infobox_du_texte

        def entite(*p31):
            return lambda qids: {"Q1": {"claims": {"P31": [{"mainsnak": {"snaktype": "value", "datavalue": {"value": {"id": q}}}} for q in p31]}}}

        with mock.patch.object(w, "entites", entite("Q178561")):
            self.assertEqual(_infobox_du_texte("Bataille de la Göhrde", "Q1", "<p>Texte.</p>")["camps"], [])
            with self.assertRaises(ValueError):  # article de synthèse sur plusieurs sièges
                _infobox_du_texte("Sièges de Huningue", "Q1", "")
        with mock.patch.object(w, "entites", entite("Q1190554")), self.assertRaises(ValueError):
            _infobox_du_texte("Journée des bricoles", "Q1", "")  # pas une bataille pour Wikidata


class TexteBatailleTests(TestCase):
    """Infobox lue dans le texte d'un article qui n'en a pas (texte_bataille)."""

    PERSONNES = {"Charles François Dumouriez": ("Q1", "Q142"), "Alexandre Souvorov": ("Q2", "Q34266"),
                 "Marc Nicolas Louis Pécheux": ("Q3", "Q142"), "Ludwig von Wallmoden": ("Q4", "Q27306"),
                 "Louis-Nicolas Davout": ("Q5", "Q142")}

    def lire(self, html):
        from unittest import mock

        from .texte_bataille import infobox_du_texte

        def snak(q):
            return {"mainsnak": {"snaktype": "value", "datavalue": {"value": {"id": q}}}}

        qids = {t: q for t, (q, _) in self.PERSONNES.items()}
        ents = {q: {"claims": {"P31": [snak("Q5")], "P27": [snak(nat)]}} for q, nat in self.PERSONNES.values()}
        with mock.patch.object(w, "titres_vers_qids", lambda titres: {t: qids[t] for t in titres if t in qids}), \
                mock.patch.object(w, "entites", lambda q, **k: {x: ents[x] for x in q if x in ents}):
            ib = infobox_du_texte(html)
        return ib["general"].get("Issue", {}).get("texte", ""), [{k: v["texte"] for k, v in c.items()} for c in ib["camps"]]

    def test_phrase_opposition(self):
        issue, camps = self.lire(
            '<p>La bataille de Lanckorona a lieu le 23 mai 1771. Elle oppose 1 300 Polonais (avec 18 canons), commandés par '
            'le lieutenant-colonel français <a href="/wiki/Charles_Fran%C3%A7ois_Dumouriez">Charles François Dumouriez</a> '
            'et 4 000 Russes commandés par le général <a href="/wiki/Alexandre_Souvorov">Alexandre Souvorov</a>. '
            'La formation polonaise est rapidement obligée de battre en retraite.</p>')
        self.assertEqual(camps, [
            {"belligérants": "Pologne", "commandants": "Charles François Dumouriez",
             "forces en présence": "1 300 hommes\n18 canons"},
            {"belligérants": "Russie", "commandants": "Alexandre Souvorov", "forces en présence": "4 000 hommes"}])
        self.assertEqual(issue, "Victoire : Russie")

    def test_recit_et_pertes(self):
        issue, camps = self.lire(
            '<p>Elle oppose un détachement français, commandé par le général '
            '<a href="/wiki/Marc_Nicolas_Louis_P%C3%A9cheux">Marc Nicolas Louis Pécheux</a>, à un corps de la Sixième '
            'Coalition. Elle se termine par la victoire des coalisés.</p>'
            '<h2>Contexte</h2><p>La garnison de Hambourg, commandée par '
            '<a href="/wiki/Louis-Nicolas_Davout">Louis-Nicolas Davout</a>, tient la ville.</p>'
            '<h2>Bataille</h2><p>Il fait face à l\'armée de <a href="/wiki/Ludwig_von_Wallmoden">Ludwig von Wallmoden</a>. '
            'Les Français forment le carré. Ils perdent 500 hommes tués ou blessés, tandis que les coalisés ont perdu '
            '800 hommes.</p>')
        self.assertEqual(issue, "Victoire : Coalition")
        self.assertEqual(camps, [
            {"belligérants": "France", "commandants": "Marc Nicolas Louis Pécheux", "pertes": "500 tués ou blessés"},
            {"belligérants": "Coalition", "commandants": "Ludwig von Wallmoden", "pertes": "800 pertes"}])  # pas Davout


class PortraitLocalTests(TestCase):
    """Portrait ajouté à la main : prioritaire sur l'image Wikimedia, affiché sur la fiche et dans les listes."""

    def test_portrait_prioritaire(self):
        import tempfile

        from django.core.files.base import ContentFile
        from django.test import override_settings
        from django.urls import reverse

        with tempfile.TemporaryDirectory() as dossier, override_settings(MEDIA_ROOT=dossier):
            m = Militaire.objects.create(nom="Du Bosc", wikidata_id="Q2825192", image_url="https://commons/x.jpg")
            self.assertEqual(m.portrait_url, "https://commons/x.jpg")
            m.portrait.save("gravure.JPG", ContentFile(b"jpeg"), save=True)
            self.assertEqual(m.portrait.name, "portraits/Q2825192.jpg")
            self.assertEqual(m.portrait_url, "/media/portraits/Q2825192.jpg")
            self.assertContains(self.client.get(m.get_absolute_url()), 'src="/media/portraits/Q2825192.jpg"')
            self.assertContains(self.client.get(reverse("militaires")), "/media/portraits/Q2825192.jpg")


class CoordonneesDuLieuTests(TestCase):
    """Position approximative d'une bataille sans coordonnées : lieu assez précis et nommé seulement."""

    def setUp(self):
        def ent(label, p31, coord=(1.0, 2.0), **alias):
            return {"labels": {"fr": {"value": label}, **{k: {"value": v} for k, v in alias.items()}},
                    "claims": {"P31": [{"mainsnak": {"snaktype": "value", "datavalue": {"value": {"id": p31}}}}],
                               "P625": [{"mainsnak": {"snaktype": "value", "datavalue": {"value": {
                                   "latitude": coord[0], "longitude": coord[1]}}}}]}}
        self.ents = {"Qbascara": ent("Bàscara", "Q2074737"), "Qchojnow": ent("Chojnów", "Q515", de="Haynau"),
                     "Qmunich": ent("Munich", "Q1549591"), "Qgenes": ent("Gênes", "Q515"),
                     "Qsuriname": ent("Suriname", "Q3624078"), "Qnive": ent("Nive", "Q4022")}
        self.titres = {"Gênes": "Qgenes", "Bamberg": "Qbascara", "Nive": "Qnive"}

    def lieu(self, nom, lieu, p276=(), liens=()):
        from unittest import mock

        from .importation import coordonnees_du_lieu
        eb = {"claims": {"P276": [{"mainsnak": {"snaktype": "value", "datavalue": {"value": {"id": q}}}} for q in p276]}}
        with mock.patch.object(w, "entites", lambda qids, **k: {q: self.ents[q] for q in qids if q in self.ents}), \
                mock.patch.object(w, "titres_vers_qids", lambda t: {x: self.titres[x] for x in t if x in self.titres}):
            return coordonnees_du_lieu(eb, nom, lieu, liens)

    def test_lieux(self):
        self.assertEqual(self.lieu("Combat de Bàscara", "Bàscara, Espagne", ["Qbascara"]), (1.0, 2.0))
        self.assertEqual(self.lieu("Combat d'Haynau", "Haynau, Basse-Silésie", ["Qchojnow"]), (1.0, 2.0))  # nom allemand
        self.assertEqual(self.lieu("Combat de Bamberg", "Bamberg"), (1.0, 2.0))  # début du lieu pris comme titre
        self.assertEqual(self.lieu("Bataille d'Eckmühl", "Eckmühl, Bavière", ["Qmunich"]), (None, None))  # pas nommé
        self.assertEqual(self.lieu("Bataille de Sassello", "À 30 kilomètres au nord-ouest de Gênes", (), ["Gênes"]),
                         (None, None))  # repère d'une distance
        self.assertEqual(self.lieu("Bataille du Suriname", "Suriname", ["Qsuriname"]), (None, None))  # pays
        self.assertEqual(self.lieu("Bataille de la Nive", "Rives de la Nive", (), ["Nive"]), (None, None))  # rivière


class SaisieEffacableTests(TestCase):
    def test_script_charge(self):
        """Le bouton « × » des zones de recherche (saisie.js) est chargé sur toutes les pages."""
        from django.urls import reverse
        for nom in ("militaires", "souverains", "traites", "accueil", "batailles"):
            self.assertContains(self.client.get(reverse(nom)), "batailles/saisie.js")


class LiaisonTests(TestCase):
    HTML = """<div class="mw-parser-output"><table class="infobox_v2"><tr><td><a href="/wiki/Napol%C3%A9on_Ier">Napoléon</a></td></tr></table>
    <div class="mw-heading"><h2>Contexte</h2></div><p>Le plan de <a href="/wiki/Karl_Mack">Mack</a> échoue.</p>
    <div class="mw-heading"><h3>Le dispositif français</h3></div><p>La division <a href="/wiki/Louis_Friant">Friant</a> arrive. Elle attaque.</p>
    <div class="mw-heading"><h2>La bataille</h2></div><ul><li>Brigade <a href="/wiki/Charles_Antoine_Morand">Morand</a> ; <a href="/wiki/Bataille_d%27Ulm">Ulm</a></li></ul>
    <div class="mw-heading"><h2>Postérité</h2></div><p><a href="/wiki/L%C3%A9on_Tolsto%C3%AF">Tolstoï</a> la raconte.</p>
    <p><a href="/wiki/Ordre_de_bataille_lors_de_la_bataille_d%27Austerlitz">OB</a></p></div>"""

    def test_liens_du_recit(self):
        from .liaison import Liaison
        cites = {}
        ordres = Liaison._liens_personnes(self.HTML, cites)
        # Infobox, contexte général et postérité exclus ; dispositif et récit gardés ; batailles exclues
        self.assertEqual(set(cites), {"Louis Friant", "Charles Antoine Morand"})
        self.assertEqual(cites["Louis Friant"], "[Contexte › Le dispositif français] La division Friant arrive.")
        self.assertEqual(ordres, ["Ordre de bataille lors de la bataille d'Austerlitz"])

    def test_vivant(self):
        from datetime import date
        from .liaison import Personne_, _vivant
        from .models import Bataille
        b = Bataille(nom="Austerlitz", date_debut=date(1805, 12, 2))
        self.assertTrue(_vivant(Personne_("Q1", "A", naissance=date(1770, 1, 1), deces=date(1830, 1, 1)), b))
        self.assertFalse(_vivant(Personne_("Q2", "B", naissance=date(1800, 1, 1)), b))   # enfant
        self.assertFalse(_vivant(Personne_("Q3", "C", deces=date(1800, 6, 14)), b))       # déjà mort
        self.assertFalse(_vivant(Personne_("Q4", "Hannibal", antique=True), b))           # avant notre ère


class AccueilTests(TestCase):
    """Page Batailles : ordre chronologique et filtre par guerre."""

    def setUp(self):
        import datetime
        from .models import Bataille, Guerre
        self.g1 = Guerre.objects.create(nom="Première", wikidata_id="Q1")
        self.g2 = Guerre.objects.create(nom="Deuxième", wikidata_id="Q2")
        for nom, d, g in (("Rivoli", (1797, 1, 14), self.g1), ("Valmy", (1792, 9, 20), self.g1),
                          ("Marengo", (1800, 6, 14), self.g2), ("Inconnue", None, None)):
            Bataille.objects.create(nom=nom, wikidata_id="Q" + nom, wikipedia_titre=nom,
                                    date_debut=datetime.date(*d) if d else None, guerre=g)

    def noms(self, **params):
        from django.urls import reverse
        return [b.nom for b in self.client.get(reverse("batailles"), params).context["batailles"]]

    def test_ordre_chronologique(self):
        self.assertEqual(self.noms(), ["Valmy", "Rivoli", "Marengo", "Inconnue"])

    def test_filtre_guerre(self):
        self.assertEqual(self.noms(guerre=self.g1.pk), ["Valmy", "Rivoli"])
        self.assertEqual(self.noms(guerre="aucune"), ["Inconnue"])
        self.assertEqual(len(self.noms(guerre="n'importe quoi")), 4)

    def test_menu_guerres_chronologique(self):
        from django.urls import reverse
        guerres = list(self.client.get(reverse("batailles")).context["guerres"])
        self.assertEqual(guerres, [self.g1, self.g2])


class ResumeTests(TestCase):
    """Courte description d'une bataille : premier paragraphe de l'introduction Wikipédia."""

    def test_premier_paragraphe(self):
        texte = ("Le combat de Limbourg s'est déroulée le 9 novembre 1792, entre les troupes françaises et les "
                 "troupes prussiennes.\nDeuxième paragraphe.")
        self.assertEqual(w._premier_paragraphe(texte), texte.split("\n")[0])

    def test_parentheses_vides_et_espaces(self):
        self.assertEqual(w._premier_paragraphe("\n\nLa bataille de X ( ) a lieu  en 1805."),
                         "La bataille de X a lieu en 1805.")

    def test_coupe_a_une_fin_de_phrase(self):
        texte = "Phrase courte. " + "mot " * 200
        self.assertEqual(w._premier_paragraphe(texte), "Phrase courte.")

    def test_vide(self):
        self.assertEqual(w._premier_paragraphe(None), "")


class JournalisationTests(TestCase):
    """Bibliothèque de journalisation du batch et lancement d'un traitement (codes retour)."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        from .journalisation import Journal
        self.dossier = Path(tempfile.mkdtemp())
        self.journal = Journal(self.dossier)

    def tearDown(self):
        import shutil
        self.journal.fermer()
        shutil.rmtree(self.dossier)

    def commande(self):
        from .management.commands.batch import Command
        cmd = Command()
        cmd.journal = self.journal
        return cmd

    def python(self, code):
        import sys
        return [sys.executable, "-c", code]

    def test_ok_ko_et_reprise(self):
        cmd = self.commande()
        self.assertEqual(cmd.lancer("essai", "a", commande=self.python("print('bonjour')")), 0)
        self.assertEqual(cmd.lancer("essai", "b", commande=self.python("import sys; sys.exit(3)")), 3)
        # Reprise : « a » est OK, il n'est pas relancé (la commande échouerait) ; « b » est retenté
        self.assertEqual(cmd.lancer("essai", "a", commande=self.python("import sys; sys.exit(9)")), 0)
        self.assertEqual(cmd.lancer("essai", "b", commande=self.python("pass")), 0)
        lignes = (self.dossier / "journal.log").read_text().splitlines()
        self.assertEqual([l.split(" | ")[1] for l in lignes], ["OK", "KO", "OK"])
        self.assertTrue(lignes[1].endswith("| code 3"))
        self.assertIn("bonjour", (self.dossier / "sorties" / "essai.log").read_text())
        self.assertEqual(self.journal.bilan_etape("essai"), "2 OK, 0 DÉJÀ, 0 KO")

    def test_delai_depasse(self):
        from unittest import mock
        with mock.patch("batailles.management.commands.batch.DELAI_MAX", 1):
            code = self.commande().lancer("essai", "lent", commande=self.python("import time; time.sleep(5)"))
        self.assertEqual(code, 124)

    def test_paralleles(self):
        """lancer_tous lance N traitements à la fois, et chacun une seule fois."""
        import threading
        import time
        cmd = self.commande()
        cmd.paralleles = 3
        actifs, maxi, vus, verrou = [0], [0], [], threading.Lock()

        def faux_lancer(etape, cible, *arguments, delai=None):
            with verrou:
                actifs[0] += 1
                maxi[0] = max(maxi[0], actifs[0])
                vus.append(cible)
            time.sleep(0.2)
            with verrou:
                actifs[0] -= 1
            self.journal.noter("OK", etape, cible, "0s", 0)
            return 0

        cmd.lancer = faux_lancer
        cmd.lancer_tous("essai", [(f"n{i}", ["rien"]) for i in range(7)])
        self.assertEqual(sorted(vus), [f"n{i}" for i in range(7)])
        self.assertEqual(maxi[0], 3)
        self.assertEqual(self.journal.bilan_etape("essai"), "7 OK, 0 DÉJÀ, 0 KO")

    def test_reprise_depuis_le_fichier_et_cible_avec_barre(self):
        from .journalisation import Journal, lire_journal
        self.journal.noter("DÉJÀ", "import", "Bataille X | bis", "0s")
        self.journal.noter("KO", "import", "Bataille Y", "2s", 1)
        self.journal.fermer()
        relu = Journal(self.dossier)  # nouveau lancement : relit le journal
        self.assertTrue(relu.deja_fait("import", "Bataille X | bis"))
        self.assertFalse(relu.deja_fait("import", "Bataille Y"))
        self.assertEqual(lire_journal(self.dossier / "journal.log")[0][3], "Bataille X | bis")
        relu.fermer()


class FiliationTests(TestCase):
    """Un parent tiré du texte, contredit par les parents connus de Wikidata, est écarté."""

    def test_filiation_contredite(self):
        from .fiche import filiations_contradictoires
        from .models import LienPersonne
        P = LienPersonne.Nature.PARENT
        ent = {"claims": {"P22": [{"mainsnak": {"snaktype": "value", "datavalue": {"value": {"id": "Q130834"}}}}]}}
        faux = LienPersonne(de_id="Q999", de_nom="Comte", vers_id="Q157491", vers_nom="Marie-Louise",
                            nature=P, source="wikipedia")
        vrai = LienPersonne(de_id="Q130834", de_nom="François Ier", vers_id="Q157491", vers_nom="Marie-Louise",
                            nature=P, source="wikipedia")
        inconnu = LienPersonne(de_id="Q999", de_nom="Comte", vers_id="Q5", vers_nom="Adèle", nature=P, source="wikipedia")
        self.assertEqual(filiations_contradictoires([faux, vrai, inconnu], {"Q157491": ent}), [faux])


class IssueTests(TestCase):
    """Issue d'une bataille du point de vue français, d'après le texte de l'infobox."""

    def test_classement(self):
        from .issues import classer_issue
        cas = {
            "Victoire française décisive": "victoire", "Victoire des Français": "victoire",
            "Victoire républicaine": "victoire", "1re : victoire franco-espagnole": "victoire",
            "Victoire danoise": "victoire", "Défaite autrichienne": "victoire",
            "Victoire autrichienne": "defaite", "Victoire des coalisés": "defaite", "Victoire émigrée": "defaite",
            "Capitulation française": "defaite", "Échec de l'opération": "defaite", "Retrait des Français": "defaite",
            "Victoire stratégique de la Sixième Coalition, retraite française": "defaite",
            "Indécise": "indecise", "Statu quo": "indecise", "Victoire indécise française": "indecise",
            "Indécise / Victoire stratégique anglo-russe": "indecise", "": "inconnue", None: "inconnue",
            "Traité de transfert de la ville": "inconnue",
        }
        for texte, attendu in cas.items():
            self.assertEqual(classer_issue(texte), attendu, texte)

    def test_imperiale_selon_annee(self):
        from .issues import classer_issue
        self.assertEqual(classer_issue("Victoire impériale", 1792), "defaite")   # Saint-Empire
        self.assertEqual(classer_issue("Victoire impériale", 1809), "victoire")  # Empire français


class StatistiquesTests(AccueilTests):
    """Page Statistiques : toutes les batailles partent dans la page, avec leur issue et leur guerre."""

    def test_donnees_et_filtre_initial(self):
        from django.urls import reverse
        r = self.client.get(reverse("statistiques"), {"guerre": self.g2.pk})
        self.assertEqual(r.status_code, 200)
        donnees = r.context["donnees_stats"]
        self.assertEqual([b["nom"] for b in donnees["batailles"]], ["Valmy", "Rivoli", "Marengo", "Inconnue"])
        self.assertEqual([g["nom"] for g in donnees["guerres"]], ["Première", "Deuxième"])
        self.assertEqual(r.context["guerre"], str(self.g2.pk))
        self.assertEqual(self.client.get(reverse("statistiques"), {"guerre": "999"}).context["guerre"], "")

    def test_batailles_avant_1792_hors_statistiques(self):
        """Les batailles d'avant 1792 (carrière des vétérans) ne sont ni dans les statistiques ni, sauf demande,
        sur la page Batailles."""
        import datetime
        from django.urls import reverse
        from .models import Bataille, Guerre
        sept_ans = Guerre.objects.create(nom="Guerre de Sept Ans", wikidata_id="Q33143")
        Bataille.objects.create(nom="Rossbach", wikidata_id="QRossbach", wikipedia_titre="Rossbach",
                                date_debut=datetime.date(1757, 11, 5), guerre=sept_ans)
        self.assertNotIn("Rossbach", self.noms())
        self.assertEqual(self.noms(guerre="anciennes"), ["Rossbach"])
        self.assertEqual(self.noms(guerre=sept_ans.pk), [])
        reponse = self.client.get(reverse("batailles"))
        self.assertNotIn(sept_ans, list(reponse.context["guerres"]))
        self.assertContains(reponse, "Batailles d'avant 1792 (1)")
        donnees = self.client.get(reverse("statistiques")).context["donnees_stats"]
        self.assertNotIn("Rossbach", [b["nom"] for b in donnees["batailles"]])
        self.assertEqual([g["nom"] for g in donnees["guerres"]], ["Première", "Deuxième"])


class CacheWikimediaTests(TestCase):
    """Cache permanent : une information obtenue une fois n'est plus redemandée à l'API."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        self.dossier = Path(tempfile.mkdtemp())
        from django.test import override_settings
        self.reglage = override_settings(WIKIMEDIA_CACHE=self.dossier / "cache.sqlite3")
        self.reglage.enable()

    def tearDown(self):
        import shutil
        self.reglage.disable()
        shutil.rmtree(self.dossier)

    def test_entites_une_seule_requete(self):
        from unittest import mock
        from . import wikimedia as w
        reponse = {"entities": {"Q1": {"id": "Q1", "labels": {"fr": {"value": "Un"}}},
                                "Q2": {"id": "Q2", "missing": ""}}}
        with mock.patch.object(w, "_get", return_value=reponse) as api:
            self.assertEqual(w.libelle(w.entites(["Q1", "Q2"])["Q1"]), "Un")
            self.assertIn("missing", w.entites(["Q2"], props="labels")["Q2"])  # l'absence aussi est gardée
            w.entites(["Q1"])
        self.assertEqual(api.call_count, 1)

    def test_titres_et_resumes_negatifs_gardes(self):
        from unittest import mock
        from . import wikimedia as w
        titres = {"query": {"pages": [{"title": "A", "pageprops": {"wikibase_item": "Q9"}}, {"title": "B"}]}}
        with mock.patch.object(w, "_get", return_value=titres) as api:
            self.assertEqual(w.titres_vers_qids(["A", "B"]), {"A": "Q9"})
            self.assertEqual(w.titres_vers_qids(["A", "B"]), {"A": "Q9"})
        self.assertEqual(api.call_count, 1)
        extraits = {"query": {"pages": [{"title": "A", "extract": "Premier.\nSecond."}, {"title": "B", "extract": ""}]}}
        with mock.patch.object(w, "_get", return_value=extraits) as api:
            self.assertEqual(w.resumes(["A", "B"]), {"A": "Premier."})
            self.assertEqual(w.resumes(["A", "B"]), {"A": "Premier."})
        self.assertEqual(api.call_count, 1)

    def test_sans_cache_en_lecture(self):
        import os
        from unittest import mock
        from . import wikimedia as w
        reponse = {"entities": {"Q1": {"id": "Q1"}}}
        with mock.patch.object(w, "_get", return_value=reponse) as api:
            w.entites(["Q1"])
            with mock.patch.dict(os.environ, {"WIKIMEDIA_SANS_CACHE": "1"}):
                w.entites(["Q1"])
        self.assertEqual(api.call_count, 2)


class StatistiquesMilitairesTests(TestCase):
    """Page Statistiques des militaires : paliers de carrière, Légion d'honneur, familles, commandement."""

    def setUp(self):
        import datetime
        from .models import Bataille, Evenement, Guerre, Militaire, Participation, Personne, Relation
        from . import stats_militaires
        stats_militaires._memo.clear()
        E = Evenement.Type
        self.g = Guerre.objects.create(nom="Première", wikidata_id="Q1")
        self.b = Bataille.objects.create(nom="Valmy", wikidata_id="QV", wikipedia_titre="Valmy", guerre=self.g,
                                         date_debut=datetime.date(1792, 9, 20), issue="Victoire française", camp_francais=1)
        self.ancienne = Bataille.objects.create(nom="Rossbach", wikidata_id="QR", wikipedia_titre="Rossbach",
                                                date_debut=datetime.date(1757, 11, 5))
        self.k = Militaire.objects.create(nom="Kellermann", wikidata_id="QK", categorie="marechal",
                                          date_naissance=datetime.date(1735, 5, 28))
        self.f = Militaire.objects.create(nom="Fils Kellermann", wikidata_id="QF", categorie="general",
                                          date_naissance=datetime.date(1770, 8, 4))
        Participation.objects.create(militaire=self.k, bataille=self.b, camp=1, role="commandant", source="infobox")
        Participation.objects.create(militaire=self.k, bataille=self.ancienne, camp=1, role="participant", source="wikidata")
        d = datetime.date
        for titre, date in (("Promu sous-lieutenant", d(1756, 1, 1)), ("Promu maréchal de camp", d(1788, 1, 1)),
                            ("Promu général de division", d(1792, 1, 1))):
            Evenement.objects.create(militaire=self.k, date=date, type=E.GRADE, titre=titre, source="wikipedia")
        Evenement.objects.create(militaire=self.k, date=d(1804, 2, 2), type=E.DISTINCTION,
                                 titre="Grand officier de la Légion d'honneur", source="wikidata")
        Evenement.objects.create(militaire=self.k, date=d(1808, 6, 3), type=E.TITRE, titre="Duc de Valmy", source="wikipedia")
        p = Personne.objects.create(nom="Fils Kellermann", wikidata_id="QF", militaire=self.f)
        Relation.objects.create(militaire=self.k, personne=p, type="enfant")

    def test_donnees(self):
        from .stats_militaires import donnees
        m = {x["n"]: x for x in donnees()["militaires"]}
        k = m["Kellermann"]
        # Chaque grade ne date que son palier (le maréchal de camp de 1788 ne date pas le grade de capitaine)
        self.assertEqual(k["pal"], {"6": 1756, "12": 1788, "13": 1792})
        self.assertEqual(k["lh"], {"3": 1804})
        self.assertEqual(k["ti"], {"duc": 1808})
        self.assertEqual(k["anc"], ["Autres batailles"])        # Rossbach, sans guerre : vétéran
        self.assertEqual(k["b"], [[self.b.pk, "c", 1]])        # la bataille d'avant 1792 n'est pas une bataille de la période
        self.assertTrue(k["fr"])
        self.assertEqual(k["fam"], m["Fils Kellermann"]["fam"])

    def test_page(self):
        from django.urls import reverse
        r = self.client.get(reverse("statistiques_militaires"), {"guerre": self.g.pk})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["guerre"], str(self.g.pk))
        self.assertEqual([g["nom"] for g in r.context["donnees_militaires"]["guerres"]], ["Première"])


class DateTexteTests(TestCase):
    def test_dates_en_clair(self):
        from batailles.importation import _date_infobox
        d = datetime.date
        cas = {"25 septembre 1811": (d(1811, 9, 25), d(1811, 9, 25)),
               "du 24 au 31 décembre 1813": (d(1813, 12, 24), d(1813, 12, 31)),
               "30 avril - 2 mai 1811": (d(1811, 4, 30), d(1811, 5, 2)),
               "31 décembre 1813 - 2 janvier 1814": (d(1813, 12, 31), d(1814, 1, 2)),
               "octobre 1796 – 10 janvier 1797": (d(1796, 10, 1), d(1797, 1, 10)),
               "Été 1799": (None, None)}
        for texte, attendu in cas.items():
            self.assertEqual(_date_infobox({"Date": {"dates": [], "texte": texte}}), attendu, texte)

    def test_precision_debut(self):
        from batailles.importation import precision_debut_texte
        self.assertEqual(precision_debut_texte("octobre 1796 – 10 janvier 1797"), 10)
        self.assertEqual(precision_debut_texte("30 avril - 2 mai 1811"), 11)


class PertesDuRecitTests(TestCase):
    """Morts et blessés lus dans le récit, pour les camps de l'infobox (texte_bataille.pertes_du_texte)."""

    def lire(self, texte, camps=("République française", "Saint-Empire")):
        from unittest import mock

        from .texte_bataille import pertes_du_texte
        with mock.patch.object(w, "titres_vers_qids", lambda titres: {}), \
                mock.patch.object(w, "entites", lambda q, **k: {}):
            return pertes_du_texte(f"<h2>Déroulement</h2><p>{texte}</p>", list(camps))[0]

    def test_formules_retenues(self):
        self.assertEqual(self.lire("Les Autrichiens perdent 700 hommes au cours de cette action, dont 400 sont faits "
                                   "prisonniers."), [[], ["700 pertes"]])
        self.assertEqual(self.lire("Les Autrichiens ne déplorent que 400 tués et blessés ; les pertes françaises "
                                   "s'élèvent à 1 200 tués et blessés, auxquels s'ajoutent 800 prisonniers."),
                         [["1 200 tués et blessés"], ["400 tués et blessés"]])
        self.assertEqual(self.lire("Les pertes françaises s'élèvent à 2 500 hommes, alors que l'armée espagnole ne "
                                   "déclare que 546 victimes.", ("République française", "Espagne")), [["2 500 pertes"], []])
        self.assertEqual(self.lire("Selon le général républicain, 700 Vendéens sont « tués et massacrés ».",
                                   ("République française", "Vendéens")), [[], []])  # guillemets : formule non sûre
        self.assertEqual(self.lire("Les pertes britanniques sont de cinq morts — dont trois Français — et 32 blessés.",
                                   ("République française", "Royaume de Grande-Bretagne")), [[], ["32 blessés"]])

    def test_chiffres_ecartes(self):
        for texte in ("Il laisse à Raguse les blessés et part avec 5 000 hommes.",                  # un effectif
                      "Les Russes annoncent 600 hommes tués, blessés ou prisonniers.",              # avec les prisonniers
                      "Les Français infligent 5 000 pertes au corps d'armée.",                     # pertes de l'autre camp
                      "Les Autrichiens ont perdu 30 hommes par jour des suites des maladies.",     # hors combat
                      "Les pertes autrichiennes s'élèvent à 2 officiers et 136 hommes de troupe.",  # pas un total
                      "La 32 demi-brigade eut 131 blessés et 18 morts."):                          # camp non nommé
            self.assertEqual(self.lire(texte), [[], []], texte)

    def test_une_estimation_par_camp(self):
        self.assertEqual(self.lire("Les Français ont perdu 500 tués et blessés. Un officier affirme que les Français "
                                   "ont perdu 1 000 tués et blessés. La perte des Français fut de 80 morts."),
                         [["500 tués et blessés"], []])


class ImageLocaleTests(TestCase):
    def test_copie_locale_si_elle_correspond(self):
        from .models import chemin_image_commons
        url = "https://upload.wikimedia.org/wikipedia/commons/thumb/c/cb/Sir_Arthur_Wellesley%2C_1st_Duke.jpg/500px-Sir_Arthur_Wellesley%2C_1st_Duke.jpg"
        m = Militaire(nom="Wellesley", wikidata_id="Q1", image_url=url)
        self.assertEqual(m.portrait_url, url)  # pas encore copiée
        m.image_locale = chemin_image_commons(url)
        import tempfile
        from pathlib import Path
        from django.test import override_settings
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            self.assertEqual(m.portrait_url, url)  # fichier local absent : image de Commons
            fichier = Path(media) / m.image_locale
            fichier.parent.mkdir(parents=True)
            fichier.write_bytes(b"jpg")
            self.assertTrue(m.portrait_url.startswith("/media/commons/"))
            self.assertTrue(m.portrait_url.endswith("/500px-Sir_Arthur_Wellesley,_1st_Duke.jpg"))
            m.image_url = url.replace("500px", "330px")  # image changée par un import : l'ancienne copie n'est plus servie
            self.assertEqual(m.portrait_url, m.image_url)


class DistinctionsTests(TestCase):
    def test_classer(self):
        from .distinctions import classer
        self.assertEqual(classer("Grand-aigle de la Légion d'honneur")[1:4], ("Légion d'honneur", "France", "grand-croix"))
        self.assertEqual(classer("Légionnaire (Légion d'honneur)")[4], "Légion d'honneur|chevalier")
        self.assertEqual(classer("chevalier de l'ordre royal et militaire de Saint-Louis")[1], "Ordre de Saint-Louis")
        self.assertEqual(classer("Grand-croix de l'ordre de Saint-Étienne")[2:4], ("Autriche / Hongrie", "grand-croix"))
        self.assertEqual(classer("Baron d'Empire le 15 août 1809")[0::4], ("titre", "titre|baron de l'empire"))
        self.assertEqual(classer("Chevalier de l'Empire")[0], "titre")  # titre, pas l'ordre de chevalerie
        self.assertEqual(classer("Pair de France : pair à vie")[4], "dignite|pair de france")
        self.assertEqual(classer("maréchal d'Empire")[4], "dignite|marechal d'empire")
        for rien in ("(voir section « Titres et distinctions»)", "Chevalier de l'ordre", "Croix)", "chevalier ou chevalière"):
            self.assertIsNone(classer(rien), rien)

    def test_fusion_des_sources(self):
        from .distinctions import distinctions_militaire
        d = datetime.date
        html = ('<table class="infobox_v2"><tr><th>Distinctions</th><td>Commandeur de la Légion d\'honneur<br/>'
                'Baron de l\'Empire<br/>Duc</td></tr><tr><th>Hommages</th><td>Ordre de Sainte-Anne</td></tr></table>')
        res = distinctions_militaire({}, html, [("distinction", "Commandeur de la Légion d'honneur", d(1811, 9, 2), 11),
                                                ("titre", "Baron de l'Empire le 15 août 1809", d(1809, 8, 15), 11),
                                                ("distinction", "Légion d'honneur", d(1804, 6, 14), 11)], {})
        lh = res["Légion d'honneur|commandeur"]
        self.assertEqual((lh["date"], sorted(lh["sources"])), (d(1804, 6, 14), ["article", "infobox"]))  # sans rang : fusionné
        self.assertEqual(res["titre|baron de l'empire"]["date"], d(1809, 8, 15))
        self.assertIn("Ordre de Sainte-Anne|", res)  # ordre rangé dans « Hommages »
        self.assertEqual(len(res), 4)

    def test_hommages_et_arc(self):
        from .distinctions import hommages_militaire, inscriptions_arc
        h = hommages_militaire('<table class="infobox_v2"><tr><th>Hommages</th><td>Nom gravé sur l\'arc de triomphe de '
                               'l\'Étoile (<abbr>13<sup>e</sup></abbr> colonne, <i>DAVOUST</i>).<br/>Boulevard Ney<br/>'
                               'Ordre de Saint-Georges</td></tr></table>')
        self.assertEqual([(x["type"], x["colonne"], x["nom_grave"]) for x in h], [("arc", 13, "DAVOUST"), ("voie", None, "")])
        arc = inscriptions_arc('<h2>Pilier est</h2><table><tr><th></th><th>Colonne 13</th><th>Colonne 14</th></tr>'
                               '<tr><td></td><td><a href="/wiki/Michel_Ney">NEY</a></td><td>•</td></tr>'
                               '<tr><td></td><td><a href="/wiki/Louis_Nicolas_Davout">DAVOUST</a></td>'
                               '<td><a href="/wiki/X"><span style="text-decoration: underline;">LASALLE</span></a></td></tr>'
                               '</table><table><tr><td>ARMEES DU DANUBE</td></tr></table><h2>Liste</h2>')
        self.assertEqual([(a["colonne"], a["ligne"], a["nom_grave"], a["souligne"], a["wikipedia_titre"]) for a in arc],
                         [(13, 1, "NEY", False, "Michel Ney"), (13, 2, "DAVOUST", False, "Louis Nicolas Davout"),
                          (14, 2, "LASALLE", True, "X")])
        self.assertEqual(arc[0]["armees"], "ARMEES DU DANUBE")


class EffectifsNavalsTests(TestCase):
    def test_bataille_navale(self):
        from .effectifs import analyser
        forces = analyser("28 navires de ligne\n4 frégates\n2 brûlots\n3 autres\n(1 820 canons en ligne)", "forces")
        self.assertEqual([(r["categorie"], r["valeur_min"], r["a_verifier"]) for r in forces],
                         [("navires", 28, False), ("navires", 4, False), ("navires", 2, False), ("navires", 3, False),
                          ("canons", 1820, False)])
        pertes = analyser("149 morts\n6 navires endommagés\n1 brûlot coulé", "pertes")
        self.assertEqual([r["categorie"] for r in pertes], ["morts", "navires", "navires"])


class EffectifValideTests(TestCase):
    def test_ligne_validee_gardee_au_recalcul(self):
        from django.contrib.admin.sites import site
        from django.test import RequestFactory

        from .effectifs import remplir_effectifs
        from .models import Bataille, Effectif
        b = Bataille.objects.create(nom="Bataille du cap X", wikidata_id="Q1", wikipedia_titre="X", camps=[
            {"belligérants": "Royaume de France", "forces en présence": "28 navires de ligne\n3 hommes"},
            {"belligérants": "Royaume-Uni", "forces en présence": "30 navires de ligne"}])
        remplir_effectifs(b)
        e = b.effectifs.get(texte="3 hommes")
        self.assertEqual((e.categorie, e.valeur_source), ("hommes", 3))

        # Correction dans l'admin (liste modifiable) : « validé à la main » se coche tout seul
        from django.contrib.auth.models import User
        requete = RequestFactory().post("/")
        requete.user = User.objects.create_superuser("admin", "", "x")
        admin = site._registry[Effectif]
        from django.forms import modelform_factory
        form = modelform_factory(Effectif, form=admin.get_changelist_form(requete), fields=admin.list_editable)(instance=e, data={
            "categorie": "navires", "valeur_min": 3, "valeur_max": 3, "a_verifier": "", "valide": ""})
        self.assertTrue(form.is_valid(), form.errors)
        admin.save_model(requete, form.save(commit=False), form, change=True)
        e.refresh_from_db()
        self.assertEqual((e.categorie, e.valide, e.a_verifier), ("navires", True, False))

        # Recalcul : la ligne corrigée reste, sans doublon ; les autres sont refaites
        remplir_effectifs(b)
        self.assertEqual(sorted(b.effectifs.values_list("texte", "categorie", "valide")),
                         [("28 navires de ligne", "navires", False), ("3 hommes", "navires", True),
                          ("30 navires de ligne", "navires", False)])

    def test_actions_valider(self):
        from django.contrib.auth.models import User
        from .models import Bataille, Effectif
        b = Bataille.objects.create(nom="B", wikidata_id="Q2", wikipedia_titre="B")
        for v in (1, 2):
            Effectif.objects.create(bataille=b, camp=1, section="forces", categorie="hommes", valeur_min=v, valeur_max=v,
                                    a_verifier=True, texte=str(v))
        self.client.force_login(User.objects.create_superuser("admin", "", "x"))
        url = "/admin/batailles/effectif/"
        r = self.client.post(url, {"action": "valider", "select_across": "1", "index": "0",
                                   "_selected_action": list(Effectif.objects.values_list("pk", flat=True))})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(list(Effectif.objects.values_list("valide", "a_verifier").distinct()), [(True, False)])
        self.client.post(url, {"action": "devalider", "select_across": "1", "index": "0",
                               "_selected_action": list(Effectif.objects.values_list("pk", flat=True))})
        self.assertFalse(Effectif.objects.filter(valide=True).exists())


class EffectifsLectureTests(TestCase):
    def lire(self, texte):
        from .effectifs import analyser
        return [(r["categorie"], r["valeur_min"], r["a_verifier"]) for r in analyser(texte, "pertes")]

    def test_dates_et_materiel_ignores(self):
        for t in ("6 juin :", "(combats du 12 au 20 octobre)", "aucune le 14 juillet", "50 caissons", "200 charriots",
                  "60 000 cartouches", "300 carabines et fusils"):
            self.assertEqual(self.lire(t), [], t)
        self.assertEqual(self.lire("5 000 tués, blessés et prisonniers du 21 au 23 août"), [("pertes", 5000, False)])

    def test_chiffres_qui_s_additionnent(self):
        self.assertEqual(self.lire("Morts ou blessés 3 129 Britanniques, 2 038 Portugais"),
                         [("morts_blesses", 3129, False), ("morts_blesses", 2038, False)])
        self.assertEqual(self.lire("Lérida : 8 000 tués, blessés ou prisonniers\nMargalef : 3 000 tués, blessés ou prisonniers"),
                         [("pertes", 8000, False), ("pertes", 3000, False)])
        self.assertEqual(self.lire("12 000 morts\n15 000 morts"), [("morts", 12000, True), ("morts", 15000, True)])


class PagesAdminTests(TestCase):
    def test_controle_reserve_a_l_admin(self):
        from django.contrib.auth.models import User
        from .models import Bataille, Effectif
        b = Bataille.objects.create(nom="B", wikidata_id="Q3", wikipedia_titre="B", date_debut=datetime.date(1800, 1, 1))
        Effectif.objects.create(bataille=b, camp=1, section="pertes", categorie="morts", valeur_min=5, valeur_max=5,
                                a_verifier=True, texte="5 morts")
        public = self.client.get("/statistiques/").content.decode()
        self.assertNotIn("Chiffres à vérifier", public)
        self.assertNotIn("/admin/batailles/", public)
        self.client.force_login(User.objects.create_superuser("admin", "", "x"))
        admin = self.client.get("/admin/").content.decode()
        self.assertIn("À contrôler", admin)
        self.assertIn("?a_verifier__exact=1", admin)


class TriNomsTests(TestCase):
    def test_cle_tri(self):
        from batailles.noms import cle_tri
        noms = ["Adam Johann von Bennigsen", "André-Suzanne d'Albon", "Charles XIV Jean de Suède", "Louis Friant",
                "Andrzej Tomasz Łubieński", "Pierre-Suzanne Lucas de La Championnière", "Jean Lannes"]
        self.assertEqual(sorted(noms, key=cle_tri), [
            "André-Suzanne d'Albon", "Adam Johann von Bennigsen", "Charles XIV Jean de Suède", "Louis Friant",
            "Pierre-Suzanne Lucas de La Championnière", "Jean Lannes", "Andrzej Tomasz Łubieński"])

    def test_pages_militaires(self):
        from django.urls import reverse
        from batailles.models import Militaire
        C = Militaire.Categorie
        Militaire.objects.create(nom="Michel Ney", wikidata_id="Q1", categorie=C.MARECHAL, nationalites=["France"])
        Militaire.objects.create(nom="Louis Friant", wikidata_id="Q2", categorie=C.GENERAL, nationalites=["France"])
        Militaire.objects.create(nom="Karl Mack", wikidata_id="Q3", categorie=C.GENERAL, nationalites=["empire d'Autriche", "Saint-Empire romain germanique"])
        Militaire.objects.create(nom="Jean Anonyme", wikidata_id="Q4", categorie=C.AUTRE)
        noms = lambda r: [m.nom for m in r.context["militaires"]]
        r = self.client.get(reverse("militaires"))
        self.assertEqual(noms(r), ["Jean Anonyme", "Louis Friant", "Karl Mack", "Michel Ney"])
        self.assertNotIn(C.MARECHAL, [c for c, _ in r.context["categories"]])
        self.assertEqual(noms(self.client.get(reverse("militaires"), {"nationalite": "France"})), ["Louis Friant", "Michel Ney"])
        self.assertEqual(noms(self.client.get(reverse("militaires"), {"nationalite": "aucune"})), ["Jean Anonyme"])
        self.assertEqual(noms(self.client.get(reverse("militaires"), {"nationalite": "Autriche"})), ["Karl Mack"])
        self.assertEqual(noms(self.client.get(reverse("militaires"), {"nationalite": "Allemagne"})), ["Karl Mack"])
        self.assertEqual(noms(self.client.get(reverse("marechaux"))), ["Michel Ney"])
        self.assertRedirects(self.client.get(reverse("militaires"), {"categorie": "marechal"}), reverse("marechaux"))


class VerifierCoherenceTests(TestCase):
    def test_detecte_les_incoherences(self):
        import datetime
        from io import StringIO
        from django.core.management import call_command
        from batailles.models import Bataille, Militaire, Participation
        b = Bataille.objects.create(nom="Austerlitz", wikidata_id="QB", wikipedia_titre="Austerlitz",
                                    date_debut=datetime.date(1805, 12, 2), date_fin=datetime.date(1805, 12, 1))
        mort = Militaire.objects.create(nom="Mort Avant", wikidata_id="Q1", date_deces=datetime.date(1805, 11, 20))
        vendeen = Militaire.objects.create(nom="Mort En 1805", wikidata_id="Q2", date_deces=datetime.date(1805, 1, 1))
        for m in (mort, vendeen):
            Participation.objects.create(militaire=m, bataille=b, source="infobox")
        sortie = StringIO()
        call_command("verifier_coherence", "--exemples", "0", stdout=sortie)
        texte = sortie.getvalue()
        self.assertIn("Mort Avant, mort le 20/11/1805, à Austerlitz", texte)  # bataille après le décès
        self.assertNotIn("Mort En 1805, mort", texte)  # date connue à l'année : toute l'année 1805
        self.assertIn("Austerlitz : du 02/12/1805 au 01/12/1805", texte)  # fin avant début
        # Page web : réservée aux administrateurs, liens vers les fiches
        from django.contrib.auth.models import User
        from django.urls import reverse
        self.assertEqual(self.client.get(reverse("controle")).status_code, 302)
        self.client.force_login(User.objects.create_superuser("admin", "a@b.c", "x"))
        reponse = self.client.get(reverse("controle"))
        self.assertContains(reponse, f'href="{mort.get_absolute_url()}"')
        self.assertContains(reponse, f'href="{b.get_absolute_url()}"')


class PosthumeTests(TestCase):
    def test_grade_apres_la_mort(self):
        import datetime
        from batailles.chronologie import marquer_posthumes
        G = "grade"
        evts = [dict(type=G, date=datetime.date(1976, 7, 4), titre="Nommé General of the Armies"),
                dict(type=G, date=datetime.date(1798, 7, 3), titre="Nommé lieutenant général"),
                dict(type=G, date=datetime.date(1799, 6, 1), titre="Nommé général")]
        marquer_posthumes(evts, datetime.date(1799, 12, 14))
        self.assertEqual([e["titre"] for e in evts], ["Nommé General of the Armies (à titre posthume)",
                                                      "Nommé lieutenant général", "Nommé général"])
        evts = [dict(type=G, date=datetime.date(1793, 6, 1), titre="Nommé général")]
        marquer_posthumes(evts, datetime.date(1793, 1, 1))  # mort « en 1793 »
        self.assertEqual(evts[0]["titre"], "Nommé général")


class AvantNaissanceTests(TestCase):
    def test_grade_wikidata_avant_naissance(self):
        import datetime
        from batailles.chronologie import ecarter_avant_naissance
        evts = [dict(type="grade", source="wikidata", date=datetime.date(181, 12, 12), titre="Nommé major général"),
                dict(type="grade", source="wikidata", date=datetime.date(1805, 5, 30), titre="Nommé major"),
                dict(type="conflit", source="wikidata", date=datetime.date(1763, 1, 1), titre="guerre du Caucase"),
                dict(type="conflit", source="wikidata", date=datetime.date(1289, 7, 7), titre="siège de Copenhague")]
        garde = ecarter_avant_naissance(evts, datetime.date(1765, 1, 24))
        self.assertEqual([e["titre"] for e in garde], ["Nommé major", "guerre du Caucase"])


class CorrectionsChronologieTests(TestCase):
    def test_weber(self):
        import datetime
        from batailles.chronologie import marquer_posthumes
        from batailles.corrections_chronologie import appliquer_corrections
        d = datetime.date
        evts = [dict(type="grade", date=d(1799, 9, 27), precision=11, titre="Promu brigadier"),
                dict(type="fonction", date=d(1799, 9, 27), precision=11, titre="Commandant d'une demi-brigade"),
                dict(type="recit", date=d(1799, 9, 27), precision=11, titre="Autre phrase")]
        evts = appliquer_corrections(evts, "Q3180648")
        marquer_posthumes(evts, d(1799, 5, 25))
        phrase = "Weber est nommé brigadier, commandant d'une demi-brigade de la légion helvétique."
        self.assertEqual([(e["date"], e["titre"]) for e in evts], [
            (d(1799, 5, 24), phrase), (d(1799, 9, 27), "Autre phrase")])
        self.assertEqual(evts[0]["_grade_fiche"], "brigadier")


class RechercheBataillesTests(TestCase):
    def test_recherche_sans_accents(self):
        import datetime
        from django.urls import reverse
        from batailles.models import Bataille
        for i, (nom, lieu) in enumerate([("Bataille de Lützen", "Saxe"), ("Bataille d'Eylau", "Prusse-Orientale"),
                                         ("Siège de Gênes", "Gênes")]):
            Bataille.objects.create(nom=nom, lieu=lieu, wikidata_id=f"Q{i}", wikipedia_titre=nom,
                                    date_debut=datetime.date(1800 + i, 1, 1))
        noms = lambda q: [b.nom for b in self.client.get(reverse("batailles"), {"q": q}).context["batailles"]]
        self.assertEqual(noms("lutzen"), ["Bataille de Lützen"])
        self.assertEqual(noms("PRUSSE"), ["Bataille d'Eylau"])
        self.assertEqual(noms("genes"), ["Siège de Gênes"])
        self.assertEqual(len(noms("")), 3)
        self.assertContains(self.client.get(reverse("batailles"), {"q": "zzz"}), "Aucune bataille ne correspond")


class CasVerifiesTests(TestCase):
    def test_cas_verifie_retire_du_rapport(self):
        from unittest import mock
        from .coherence import verifier
        Militaire.objects.create(nom="Vieux", wikidata_id="Q900", wikipedia_titre="Vieux",
                                 date_naissance=datetime.date(1700, 1, 1), date_deces=datetime.date(1810, 1, 1))
        Militaire.objects.create(nom="Autre", wikidata_id="Q901", wikipedia_titre="Autre",
                                 date_naissance=datetime.date(1700, 1, 1), date_deces=datetime.date(1810, 1, 1))
        with mock.patch("batailles.coherence.VERIFIES", {"age_deces": {"Q900": "longévité réelle"}}):
            c = next(c for c in verifier() if c.code == "age_deces")
        self.assertEqual([cas.texte.split(" :")[0] for cas in c.cas], ["Autre"])
        self.assertEqual([(cas.cle, cas.raison) for cas in c.verifies], [("Q900", "longévité réelle")])


class CorrectionsTexteTests(TestCase):
    def test_regle_contient(self):
        from unittest import mock
        from .corrections_chronologie import appliquer_corrections, phrase_retiree
        regles = {"Q1": [{"contient": "Jacques Vial, né", "supprimer": True}]}
        with mock.patch("batailles.corrections_chronologie.CORRECTIONS", regles):
            evts = [{"date": datetime.date(1774, 8, 9), "type": "recit", "titre": "Jacques Vial, né à Antibes…"},
                    {"date": datetime.date(1792, 1, 1), "type": "recit", "titre": "Autre phrase"}]
            self.assertEqual([e["titre"] for e in appliquer_corrections(evts, "Q1")], ["Autre phrase"])
            self.assertTrue(phrase_retiree("Q1", "Jacques Vial, né à Antibes le 9 août 1774"))
            self.assertFalse(phrase_retiree("Q2", "Jacques Vial, né à Antibes le 9 août 1774"))


class ImagesAbsentesTests(TestCase):
    def test_image_commons_si_copie_locale_absente(self):
        from django.test import override_settings
        from .models import chemin_image_commons
        url = "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Ney.jpg/400px-Ney.jpg"
        m = Militaire.objects.create(nom="Ney", wikidata_id="Q1", wikipedia_titre="Ney", image_url=url,
                                     image_locale=chemin_image_commons(url))
        with override_settings(MEDIA_ROOT="/inexistant"):
            self.assertEqual(m.image, url)
            self.assertEqual(m.portrait_url, url)


class ArchiveImagesTests(TestCase):
    def test_fichier_commons(self):
        from .management.commands.archive_images import fichier_commons, texte
        self.assertEqual(fichier_commons("https://thumb.wikimedia.org/wikipedia/commons/thumb/9/91/A_B.PNG/500px-A_B.PNG"), "A_B.PNG")
        self.assertEqual(fichier_commons("https://upload.wikimedia.org/wikipedia/commons/4/48/Schlacht_bei_Mollwitz.jpg"),
                         "Schlacht_bei_Mollwitz.jpg")
        self.assertEqual(fichier_commons("https://commons.wikimedia.org/wiki/Special:FilePath/Trait%C3%A9_de_La_Jaunaye.jpg?width=600"),
                         "Traité_de_La_Jaunaye.jpg")
        self.assertEqual(texte('<a href="x">François&nbsp;Gérard</a>\n'), "François Gérard")
