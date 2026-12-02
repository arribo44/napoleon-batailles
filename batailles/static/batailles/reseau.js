// Graphe des liens d'une personne (vis-network).
// Lit le JSON #reseau-donnees (résultat de Graphe.explorer) et dessine dans #graphe.
// Options sur #graphe : data-fiche-base (préfixe des liens vers l'application),
// data-recentrer="1" (la fiche propose de recentrer le réseau sur la personne cliquée).
(function () {
  const conteneur = document.getElementById("graphe");
  const source = document.getElementById("reseau-donnees");
  if (!conteneur || !source || !window.vis) return;

  const R = JSON.parse(source.textContent);
  const FICHE_BASE = conteneur.dataset.ficheBase || "";
  const RECENTRER = conteneur.dataset.recentrer === "1";
  const TYPES = {
    famille:      { nom: "Famille",            couleur: "#3a8a4f" },
    mariage:      { nom: "Mariage ou liaison", couleur: "#c0397b" },
    professionnel: { nom: "Lien professionnel", couleur: "#b8660b" },
    commandement: { nom: "Sous les ordres de", couleur: "#1f3a68" },
    bataille:     { nom: "Bataille",           couleur: "#a89f8f" },
  };
  const COULEUR_PROFONDEUR = ["#b8933b", "#4e79a7", "#76b7b2", "#b9b2a5"];
  const annee = d => d ? d.slice(0, 4) : "";
  const court = n => n.replace(/^Bataille (de la |de l'|des |du |de |d')/, "");
  const echapper = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const vignette = url => url + (url.includes("?") ? "" : "?width=120");

  const noeuds = new vis.DataSet(Object.values(R.noeuds).map(n => {
    const base = { id: n.id, profondeur: n.profondeur, title: n.nom };
    if (n.genre === "bataille") {
      return { ...base, label: `${court(n.nom)}\n${annee(n.date)}`, shape: "diamond", size: 14,
               color: { background: "#8b1a1a", border: "#5e1d10" }, font: { size: 12, color: "#5e1d10" } };
    }
    const estCentre = n.id === R.centre, couleur = COULEUR_PROFONDEUR[n.profondeur];
    const forme = n.image ? { shape: "circularImage", image: vignette(n.image) } : { shape: "dot" };
    return { ...base, ...forme, label: n.nom, size: estCentre ? 34 : (n.militaire ? 20 : 12),
             borderWidth: estCentre ? 5 : 2,
             color: { background: couleur, border: estCentre ? "#b8933b" : couleur },
             font: { size: estCentre ? 16 : 12, bold: estCentre } };
  }));

  const liens = new vis.DataSet(R.liens.map((l, i) => {
    const t = TYPES[l.type], e = { id: i, from: l.de, to: l.vers, type: l.type, color: { color: t.couleur }, width: 2 };
    // « A est <libellé> de B » : libellé sur le lien, phrase source au survol
    const phrase = () => `${R.noeuds[l.de]?.nom} est ${l.libelle || l.lien} de ${R.noeuds[l.vers]?.nom}`
      + (l.source === "déduit" ? "\n(déduit : " + l.extrait + ")" : l.extrait ? "\n« " + l.extrait.slice(0, 300) + " »" : "")
      + (l.source && l.source !== "déduit" ? `\nSource : ${l.source === "wikipedia" ? "article Wikipédia" : "Wikidata"}` : "");
    const etiquette = { label: l.libelle || "", font: { size: 10, color: t.couleur, strokeWidth: 3, strokeColor: "#f7f4ec" } };
    if (l.type === "famille") {
      return { ...e, ...(l.lien === "parent" ? {} : etiquette), arrows: l.lien === "parent" ? "to" : "",
               dashes: l.lien === "alliance", width: l.lien === "alliance" ? 1.5 : 2, title: phrase() };
    }
    if (l.type === "professionnel") {
      return { ...e, ...etiquette, arrows: "to", dashes: [2, 4], title: phrase() };
    }
    if (l.type === "mariage" && l.liaison) {  // compagnon / compagne : pas un mariage
      return { ...e, width: 2, dashes: [6, 4], title: "Liaison (compagnon, compagne)" };
    }
    if (l.type === "mariage") {
      return { ...e, width: 3, title: "Mariage" + (l.date ? " " + annee(l.date) : ""),
               label: annee(l.date), font: { size: 10, color: t.couleur } };
    }
    if (l.type === "commandement") {
      const b = l.batailles.map(([n, d]) => `${court(n)} ${annee(d)}`).join(", ");
      return { ...e, arrows: "to", width: 1 + l.batailles.length, title: `Sous les ordres de… (${b})` };
    }
    return { ...e, width: 1, dashes: true,
             title: `${l.role === "commandant" ? "Commandant" : "Participant"}, ${l.camp ? "camp " + l.camp : "camp inconnu"}` };
  }));

  const reseau = new vis.Network(conteneur, { nodes: noeuds, edges: liens }, {
    physics: { solver: "forceAtlas2Based", forceAtlas2Based: { gravitationalConstant: -60, springLength: 110 },
               stabilization: { iterations: 250 } },
    interaction: { hover: true, tooltipDelay: 150 },
    edges: { smooth: { type: "continuous" } },
  });

  // Filtrage local (fichier HTML autonome) : masque les liens et les nœuds hors profondeur ou hors types.
  function filtrer(profondeur, actifs) {
    const dansProf = new Set(noeuds.get().filter(n => n.profondeur <= profondeur).map(n => n.id));
    const visibles = new Set([R.centre]);
    liens.update(liens.get().map(e => {
      const ok = actifs.has(e.type) && dansProf.has(e.from) && dansProf.has(e.to);
      if (ok) { visibles.add(e.from); visibles.add(e.to); }
      return { id: e.id, hidden: !ok };
    }));
    noeuds.update(noeuds.get().map(n => ({ id: n.id, hidden: !visibles.has(n.id) })));
    const nbBat = [...visibles].filter(id => R.noeuds[id].genre === "bataille").length;
    return { personnes: visibles.size - nbBat - 1, batailles: nbBat };
  }

  function urlRecentrer(id) {
    const p = new URLSearchParams(location.search);
    p.set("personne", id);
    return "?" + p.toString();
  }

  const fiche = document.getElementById("fiche");
  function afficher(n) {
    if (!fiche) return;
    if (n.genre === "bataille") {
      const parCamp = {};
      R.liens.filter(l => l.type === "bataille" && l.vers === n.id)
        .forEach(l => (parCamp[l.camp ?? "?"] ??= []).push(R.noeuds[l.de].nom + (l.role === "commandant" ? " ★" : "")));
      fiche.innerHTML = `<div class="reseau-niveau">Bataille · +${n.profondeur}</div>
        <strong>${echapper(n.nom)}</strong><div class="muet">${echapper(n.date)}</div>
        ${Object.entries(parCamp).map(([c, noms]) =>
          `<p><b>Camp ${c}</b> (${noms.length})<br>${noms.sort().map(echapper).join(", ")}</p>`).join("")}
        <a href="${FICHE_BASE}/batailles/${n.pk}/">Fiche de la bataille</a>`;
      return;
    }
    const vie = [n.naissance, n.deces].some(Boolean) ? `${annee(n.naissance) || "?"} – ${annee(n.deces) || "?"}` : "";
    const actions = [
      RECENTRER && n.id !== R.centre ? `<a href="${urlRecentrer(n.id)}">Réseau de cette personne</a>` : "",
      n.militaire ? `<a href="${FICHE_BASE}/militaires/${n.militaire}/">Fiche du militaire</a>` : "",
      n.id.startsWith("Q") ? `<a href="https://www.wikidata.org/wiki/${n.id}">Wikidata</a>` : "",
    ].filter(Boolean).join(" · ");
    fiche.innerHTML = `<div class="reseau-niveau">${n.id === R.centre ? "Personne étudiée" : "+" + n.profondeur}</div>
      ${n.image ? `<img src="${echapper(n.image)}?width=240" alt="">` : ""}
      <strong>${echapper(n.nom)}</strong><div class="muet">${echapper(vie)}</div>
      <p>${echapper(n.description || n.categorie)}</p>
      ${n.raisons?.length ? `<ul>${n.raisons.map(r => `<li>${echapper(r)}</li>`).join("")}</ul>` : ""}
      <p>${actions}</p>`;
  }

  reseau.on("click", ev => {
    const n = R.noeuds[ev.nodes[0]];
    if (!n) return;
    afficher(n);
    if (fiche) fiche.scrollIntoView({ behavior: "smooth", block: "nearest" });
  });
  reseau.on("doubleClick", ev => {
    const n = R.noeuds[ev.nodes[0]];
    if (RECENTRER && n && n.genre === "personne" && n.id !== R.centre) location.href = urlRecentrer(n.id);
  });
  // Clic sur un nom dans la liste sous le graphe : sélectionne et affiche le nœud
  document.querySelectorAll("[data-noeud]").forEach(a => a.addEventListener("click", ev => {
    ev.preventDefault();
    const id = a.dataset.noeud;
    reseau.selectNodes([id]);
    reseau.focus(id, { scale: 1.2, animation: true });
    afficher(R.noeuds[id]);
    if (fiche) fiche.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }));

  window.Reseau = { R, TYPES, filtrer, afficher, reseau };
})();
