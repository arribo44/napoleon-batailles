// Frise chronologique d'un militaire.
// Données : <script id="donnees-chronologie" type="application/json"> (voir views.militaire_detail)
// Rendu dans #chronologie : filtres par type, recherche, regroupement par année.
(function () {
  const racine = document.getElementById("chronologie");
  const src = document.getElementById("donnees-chronologie");
  if (!racine || !src) return;
  const evenements = JSON.parse(src.textContent);

  const COULEURS = {
    naissance: "#2e7d32", deces: "#424242", grade: "#b8933b", fonction: "#1f3a68", titre: "#00838f",
    distinction: "#7b1fa2", conflit: "#8b1a1a", famille: "#c2185b", recit: "#9e9e9e",
  };
  const fmtJour = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  const fmtMois = new Intl.DateTimeFormat("fr-FR", { month: "long", year: "numeric", timeZone: "UTC" });

  function formatDate(iso, precision) {
    const d = new Date(iso + "T00:00:00Z");
    if (precision >= 11) return fmtJour.format(d);
    if (precision === 10) return fmtMois.format(d);
    return String(d.getUTCFullYear());
  }

  function el(tag, attrs, ...enfants) {
    const n = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => {
      if (k === "class") n.className = v;
      else if (k === "style") n.style.cssText = v;
      else n.setAttribute(k, v);
    });
    enfants.flat().forEach((c) => c != null && n.append(c));
    return n;
  }

  // --- Barre de filtres
  const types = {};
  evenements.forEach((e) => {
    types[e.type] = types[e.type] || { lib: e.type_lib, n: 0 };
    types[e.type].n++;
  });
  const actifs = new Set(Object.keys(types));
  const recherche = el("input", { type: "search", placeholder: "Rechercher dans la chronologie…" });
  const filtres = el("div", { class: "chrono-filtres" }, recherche);
  Object.entries(types).forEach(([t, info]) => {
    const b = el("button", { type: "button", class: "chrono-filtre actif", style: `--c:${COULEURS[t] || "#666"}` },
      `${info.lib} (${info.n})`);
    b.addEventListener("click", () => {
      actifs.has(t) ? actifs.delete(t) : actifs.add(t);
      b.classList.toggle("actif");
      dessiner();
    });
    filtres.append(b);
  });
  const compteur = el("span", { class: "chrono-compteur" });
  filtres.append(compteur);
  const liste = el("div", { class: "chrono" });
  racine.append(filtres, liste);
  recherche.addEventListener("input", dessiner);

  // Phrase sans date dans l'article du militaire, datée grâce à un article lié
  function sourceDate(e) {
    if (!e.date_source) return null;
    const titre = e.date_source.replace(/^Article « (.*) »$/, "$1");
    const lien = el("a", { href: "https://fr.wikipedia.org/wiki/" + encodeURIComponent(titre.replace(/ /g, "_")),
                           target: "_blank", rel: "noopener" }, e.date_source.replace(/^Article/, "l'article"));
    return el("div", { class: "chrono-source-date", title: e.extrait_source },
      "📅 Date tirée de ", lien, " : « " + e.extrait_source.slice(0, 220) + (e.extrait_source.length > 220 ? "…" : "") + " »");
  }

  // Personnes et lieux reliés à l'événement (puces cliquables)
  function liensEntites(e) {
    const puces = [];
    (e.personnes || []).forEach((p) => puces.push(
      el("a", { class: "puce personne", href: p.url || "#", title: p.fiche ? "Fiche dans la base" : "Wikipédia" },
        "👤 " + p.nom + (p.fiche ? " ★" : ""))));
    (e.lieux || []).forEach((l) => puces.push(
      el("a", { class: "puce lieu", href: l.url || "#" }, "📍 " + l.nom)));
    return puces.length ? el("div", { class: "chrono-puces" }, puces) : null;
  }

  // --- Rendu
  function dessiner() {
    const q = recherche.value.trim().toLowerCase();
    const visibles = evenements.filter((e) =>
      actifs.has(e.type) &&
      (!q || (e.titre + " " + e.texte + " " + e.section + " " + (e.extrait_source || "") + " " +
        (e.personnes || []).map((p) => p.nom).join(" ") + " " + (e.lieux || []).map((l) => l.nom).join(" ")).toLowerCase().includes(q)));
    compteur.textContent = `${visibles.length} / ${evenements.length}`;
    liste.replaceChildren();
    let anneeCourante = null;
    visibles.forEach((e) => {
      const annee = e.date.slice(0, 4);
      if (annee !== anneeCourante) {
        anneeCourante = annee;
        liste.append(el("div", { class: "chrono-annee" }, annee));
      }
      const couleur = COULEURS[e.type] || "#666";
      let date = formatDate(e.date, e.precision);
      if (e.date_fin) date += " → " + formatDate(e.date_fin, 11);
      const titre = e.bataille_url
        ? el("a", { href: e.bataille_url }, e.titre)
        : document.createTextNode(e.titre);
      const item = el("div", { class: "chrono-item " + (e.source === "wikipedia" ? "recit" : "structure"), style: `--c:${couleur}` },
        el("div", { class: "chrono-date" }, date),
        el("div", { class: "chrono-corps" },
          el("span", { class: "chrono-type" }, e.type_lib),
          // Récit : la phrase de l'article ; événement structuré : titre (+ détail s'il diffère)
          e.source === "wikipedia"
            ? el("div", { class: "chrono-texte" }, e.texte || e.titre)
            : [el("div", { class: "chrono-titre" }, titre),
               e.texte && e.texte !== e.titre ? el("div", { class: "chrono-texte" }, e.texte) : null],
          sourceDate(e),
          liensEntites(e),
          e.section ? el("div", { class: "chrono-section" }, "§ " + e.section) : null));
      liste.append(item);
    });
    if (!visibles.length) liste.append(el("p", {}, "Aucun événement ne correspond aux filtres."));
  }
  dessiner();
})();
