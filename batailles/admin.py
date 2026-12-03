from django.contrib import admin

from .models import Bataille, Effectif, Guerre, LienPersonne, Militaire, Participation, Personne, Traite


class ParticipationInline(admin.TabularInline):
    model = Participation
    extra = 0
    autocomplete_fields = ["militaire", "bataille"]


@admin.register(Guerre)
class GuerreAdmin(admin.ModelAdmin):
    list_display = ["nom", "wikidata_id"]
    search_fields = ["nom"]


@admin.register(Bataille)
class BatailleAdmin(admin.ModelAdmin):
    list_display = ["nom", "date_debut", "guerre", "latitude", "longitude", "coordonnees_approx", "coordonnees_manuelles"]
    list_filter = ["guerre", "coordonnees_approx", "coordonnees_manuelles"]
    search_fields = ["nom", "lieu", "wikidata_id"]
    inlines = [ParticipationInline]

    def save_model(self, request, obj, form, change):
        # Latitude ou longitude modifiées à la main : l'import ne les remplace plus, et elles ne sont plus approximatives
        if change and {"latitude", "longitude"} & set(form.changed_data):
            obj.coordonnees_manuelles, obj.coordonnees_approx = True, False
        super().save_model(request, obj, form, change)


@admin.action(description="Ajouter à la liste Réseau")
def ajouter_au_reseau(modeladmin, request, queryset):
    n = queryset.update(dans_reseau=True)
    modeladmin.message_user(request, f"{n} personne(s) ajoutée(s) à la liste Réseau.")


@admin.action(description="Retirer de la liste Réseau")
def retirer_du_reseau(modeladmin, request, queryset):
    n = queryset.update(dans_reseau=False)
    modeladmin.message_user(request, f"{n} personne(s) retirée(s) de la liste Réseau.")


@admin.register(Militaire)
class MilitaireAdmin(admin.ModelAdmin):
    list_display = ["nom", "categorie", "date_naissance", "date_deces", "type_deces", "cause_deces", "wikidata_id",
                    "chronologie_maj", "entourage_maj", "fiche_maj", "dans_reseau"]
    list_editable = ["dans_reseau"]
    list_filter = ["dans_reseau", "categorie", "type_deces", "deces_manuel", "chronologie_maj", "entourage_maj", "fiche_maj"]

    def save_model(self, request, obj, form, change):
        # Type ou cause du décès modifiés à la main : la commande completer_fiches ne les recalcule plus
        if change and {"type_deces", "cause_deces"} & set(form.changed_data):
            obj.deces_manuel = True
        super().save_model(request, obj, form, change)
    search_fields = ["nom", "wikidata_id"]
    actions = [ajouter_au_reseau, retirer_du_reseau]
    inlines = [ParticipationInline]


@admin.register(Personne)
class PersonneAdmin(admin.ModelAdmin):
    """Personnes liées aux militaires (famille, personnes citées)."""

    list_display = ["nom", "description", "date_naissance", "date_deces", "militaire", "dans_reseau"]
    list_editable = ["dans_reseau"]
    list_filter = ["dans_reseau", "relations__type"]
    search_fields = ["nom", "wikidata_id"]
    actions = [ajouter_au_reseau, retirer_du_reseau]
    autocomplete_fields = ["militaire"]


@admin.register(Effectif)
class EffectifAdmin(admin.ModelAdmin):
    """Chiffres des infobox. Toute modification (catégorie, valeurs, « à vérifier ») coche « validé à la main » :
    la ligne est alors gardée telle quelle par les recalculs (import, extraire_effectifs)."""

    list_display = ["bataille", "camp", "section", "categorie", "valeur_min", "valeur_max", "approximatif", "a_verifier",
                    "valide", "texte"]
    list_filter = ["a_verifier", "valide", "section", "categorie", "bataille"]
    list_editable = ["categorie", "valeur_min", "valeur_max", "a_verifier", "valide"]
    search_fields = ["texte", "bataille__nom"]
    readonly_fields = ["valeur_source"]
    actions = ["valider", "devalider"]

    @admin.action(description="Valider à la main les lignes sélectionnées (gardées par les recalculs)")
    def valider(self, request, queryset):
        n = queryset.update(valide=True, a_verifier=False)
        self.message_user(request, f"{n} ligne(s) validée(s) à la main.")

    @admin.action(description="Annuler la validation des lignes sélectionnées (de nouveau recalculées)")
    def devalider(self, request, queryset):
        n = queryset.update(valide=False)
        self.message_user(request, f"{n} ligne(s) de nouveau recalculable(s).")

    def save_model(self, request, obj, form, change):
        modifie = set(form.changed_data)
        if "valide" in modifie:  # case cochée ou décochée à la main : on suit ce choix
            if obj.valide:
                obj.a_verifier = False
        elif modifie & {"categorie", "valeur_min", "valeur_max", "a_verifier", "camp", "section", "approximatif"}:
            obj.valide, obj.a_verifier = True, False
        super().save_model(request, obj, form, change)


@admin.register(LienPersonne)
class LienPersonneAdmin(admin.ModelAdmin):
    """« A est <libellé> de B » : liens de parenté et professionnels (Wikidata, articles)."""

    list_display = ["de_nom", "libelle", "vers_nom", "nature", "source", "militaire"]
    list_filter = ["nature", "source"]
    search_fields = ["de_nom", "vers_nom", "libelle", "de_id", "vers_id"]
    autocomplete_fields = ["militaire"]


@admin.register(Traite)
class TraiteAdmin(admin.ModelAdmin):
    list_display = ["nom", "date", "lieu", "type_traite", "guerre", "guerre_manuelle"]
    list_filter = ["guerre", "guerre_manuelle", "type_traite"]
    search_fields = ["nom", "lieu", "wikidata_id"]
    autocomplete_fields = ["batailles"]

    def save_model(self, request, obj, form, change):
        if change and "guerre" in form.changed_data:  # correction à la main : l'import la respectera
            obj.guerre_manuelle = True
        super().save_model(request, obj, form, change)
