"""Regroupement des nationalités Wikidata par pays actuel, pour le filtre de la page Militaires.

Wikidata donne l'État de l'époque, sous des libellés variés (« royaume de Grande-Bretagne »,
« Royaume-Uni de Grande-Bretagne et d'Irlande », « Empire russe »…). Le filtre les range sous le pays
actuel qui leur correspond le mieux : les États allemands (Prusse, Bavière, Saxe, Hesse…) et le Saint-Empire
sous Allemagne, les États italiens et la Savoie sous Italie, la Pologne-Lituanie, le duché de Varsovie et
le royaume du Congrès sous Pologne, les Pays-Bas autrichiens sous Belgique, Saint-Domingue sous Haïti.
Une nationalité absente de la table garde son libellé (première lettre en capitale).
"""

PAYS = {
    "Allemagne": ["Allemagne", "Empire allemand", "Reich allemand", "Saint-Empire romain germanique",
                  "royaume de Prusse", "royaume de Bavière", "royaume de Saxe", "électorat de Saxe",
                  "duché de Saxe-Cobourg et Gotha", "duché de Saxe-Cobourg-Saalfeld",
                  "grand-duché de Saxe-Weimar-Eisenach", "royaume du Wurtemberg", "duché de Wurtemberg",
                  "royaume de Hanovre", "électorat de Brunswick-Lunebourg", "duché de Brunswick",
                  "principauté de Brunswick-Wolfenbüttel", "Électorat de Hesse", "landgraviat de Hesse-Cassel",
                  "Landgraviat de Hesse-Hombourg", "Hesse-Philippsthal-Barchfeld", "grand-duché de Hesse",
                  "grand-duché de Bade", "grand-duché de Berg", "duché de Nassau"],
    "Autriche": ["empire d'Autriche", "archiduché d'Autriche", "Monarchie de Habsbourg"],
    "Belgique": ["Belgique", "Pays-Bas autrichiens", "Pays-Bas méridionaux", "États belgiques unis"],
    "Espagne": ["Espagne", "royaume d'Espagne", "Empire espagnol"],
    "États-Unis": ["États-Unis", "New York"],
    "France": ["France", "royaume de France", "Première République française", "Premier Empire français",
               "République corse"],
    "Grèce": ["Grèce", "Première République hellénique", "Sparte"],
    "Haïti": ["Haïti", "Saint-Domingue"],
    "Inde": ["royaume de Mysore"],
    "Irlande": ["Irlande", "royaume d'Irlande"],
    "Italie": ["royaume d'Italie", "royaume de Naples", "royaume des Deux-Siciles", "royaume de Sardaigne",
               "royaume de Lombardie-Vénétie", "république de Gênes", "république de Venise", "grand-duché de Toscane",
               "duché de Modène et Reggio", "États pontificaux", "duché de Savoie"],
    "Monténégro": ["principauté ecclésiastique de Monténégro"],
    "Pays-Bas": ["Provinces-Unies", "Royaume de Hollande", "Royaume des Pays-Bas", "royaume uni des Pays-Bas"],
    "Pologne": ["république des Deux Nations", "couronne du royaume de Pologne", "duché de Varsovie", "royaume du Congrès"],
    "Portugal": ["royaume de Portugal"],
    "Danemark": ["royaume de Danemark"],
    "Finlande": ["grand-duché de Finlande"],
    "Royaume-Uni": ["Royaume-Uni", "Royaume-Uni de Grande-Bretagne et d'Irlande", "royaume de Grande-Bretagne",
                    "royaume d'Angleterre", "Anglais", "Écosse", "pays de Galles", "Empire britannique"],
    "Russie": ["Empire russe", "Russie"],
    "Suisse": ["Suisse", "République de Genève"],
    "Turquie": ["Turquie", "Empire ottoman"],
    "Ukraine": ["khanat de Crimée"],
    "Tunisie": ["civilisation carthaginoise"],
}
_PAR_LIBELLE = {libelle: pays for pays, libelles in PAYS.items() for libelle in libelles}


def pays(nationalite):
    """Pays actuel d'une nationalité Wikidata."""
    return _PAR_LIBELLE.get(nationalite) or nationalite[:1].upper() + nationalite[1:]


def pays_de(nationalites):
    """Pays (sans doublon, dans l'ordre) d'une liste de nationalités."""
    return list(dict.fromkeys(pays(n) for n in nationalites or []))
