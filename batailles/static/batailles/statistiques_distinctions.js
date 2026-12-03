// Page Statistiques des distinctions et hommages.
// Données : <script id="donnees-distinctions"> (voir stats_distinctions.py) ; filtre « Guerre » appliqué ici.
//   militaires : {pk: [nom, url, catégorie, [guerres], type de décès]}
//   distinctions : [[militaire, nature d|t|g, ordre, pays, rang, année, libellé, titre (groupe), titre d'Empire 0|1]]
//   arc : [[pilier, colonne, ligne, nom gravé, souligné 0|1, militaire|null, url Wikipédia]]
//   hommages : [[militaire, type]]
(function () {
  const src = document.getElementById("donnees-distinctions");
  if (!src) return;
  const D = JSON.parse(src.textContent);
  const S = window.Stats;
  const { fmt, pluriel, pct, html, tuile, listeNoms, CATEGORIES, RAMPE } = S;
  const AUTRES = "#9a9a9a";
  const PILIERS = [["nord", "Pilier nord"], ["est", "Pilier est"], ["sud", "Pilier sud"], ["ouest", "Pilier ouest"]];
  const etat = { guerre: new URLSearchParams(location.search).get("guerre") || "", nature: "d", pays: "" };
  const M = (id) => D.militaires[id];
  const nom = (id) => (M(id) ? M(id)[0] : "?");
  const url = (id) => (M(id) ? M(id)[1] : null);
  const capitale = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  const dans = (id) => etat.guerre === "" || (M(id) && M(id)[3].includes(Number(etat.guerre)));
  const ouvrir = (id) => () => { if (url(id)) location.href = url(id); };

  // Militaires distincts, triés par nom, pour les info-bulles
  const noms = (ids) => [...new Set(ids)].map(nom).sort((a, b) => a.localeCompare(b, "fr"));
  function compter(lignes, cle) {
    const m = new Map();
    lignes.forEach((l) => { const k = cle(l); if (k === null || k === undefined) return; (m.get(k) || m.set(k, []).get(k)).push(l); });
    return m;
  }

  // ------------------------------------------------------------------ tuiles

  function dessinerTuiles(ds, arc) {
    const c = document.getElementById("tuiles");
    c.replaceChildren();
    const total = etat.guerre === "" ? D.nb_militaires : (D.effectifs[etat.guerre] || 0);
    const deco = ds.filter((d) => d[1] === "d");
    const decores = new Set(deco.map((d) => d[0]));
    tuile(c, "Militaires décorés", fmt.format(decores.size), [
      { texte: "sur", fort: pluriel(total, "militaire") + ` (${pct(decores.size, total)})` },
      { texte: "décorations recensées", fort: fmt.format(deco.length) },
      { texte: "dont datées", fort: pct(deco.filter((d) => d[5]).length, deco.length) },
    ]);
    const lh = deco.filter((d) => d[2] === "Légion d'honneur");
    tuile(c, "Légion d'honneur", pluriel(new Set(lh.map((d) => d[0])).size, "militaire"), [
      { texte: "grand aigle / grand-croix", fort: fmt.format(new Set(lh.filter((d) => d[4] === "grand-croix").map((d) => d[0])).size) },
      { texte: "grand officier", fort: fmt.format(new Set(lh.filter((d) => d[4] === "grand officier").map((d) => d[0])).size) },
    ]);
    const etr = deco.filter((d) => d[3] && d[3] !== "France");
    tuile(c, "Ordres étrangers", pluriel(new Set(etr.map((d) => d[0])).size, "militaire"), [
      { texte: "ordres différents", fort: fmt.format(new Set(etr.map((d) => d[2])).size) },
      { texte: "pays", fort: fmt.format(new Set(etr.map((d) => d[3])).size) },
    ]);
    const titres = ds.filter((d) => d[1] === "t");
    tuile(c, "Titrés", pluriel(new Set(titres.map((d) => d[0])).size, "militaire"), [
      { texte: "titres d'Empire", fort: fmt.format(new Set(titres.filter((d) => d[8]).map((d) => d[0])).size) },
    ]);
    const base = arc.filter((a) => a[5] && dans(a[5]));
    tuile(c, "Gravés sur l'arc de triomphe", pluriel(base.length, "militaire"), [
      { texte: "de la base, sur 660 noms ; dont soulignés (morts au combat)", fort: fmt.format(base.filter((a) => a[4]).length) },
    ]);
  }

  // ------------------------------------------------------------------ par année

  function dessinerAnnees(ds) {
    const c = document.getElementById("annees");
    const lignes = ds.filter((d) => d[1] === etat.nature && d[5] && d[5] >= 1780 && d[5] <= 1840);
    const cle = etat.nature === "d" ? (d) => d[2] : (d) => capitale(d[7]);
    const parSerie = compter(lignes, cle);
    const top = [...parSerie.entries()].sort((a, b) => b[1].length - a[1].length).slice(0, 4).map(([k]) => k);
    const series = [...top.map((k, i) => ({ cle: k, nom: k, couleur: CATEGORIES[i] })), { cle: "autres", nom: "Autres", couleur: AUTRES }];
    if (lignes.length && !lignes.some((d) => !top.includes(cle(d)))) series.pop();
    S.legende(document.getElementById("legende-annees"), series);
    const annees = lignes.map((d) => d[5]);
    if (!annees.length) { S.vide(c); return; }
    const xs = [];
    for (let a = Math.min(...annees); a <= Math.max(...annees); a++) xs.push({ cle: a, libelle: String(a) });
    S.colonnes(c, xs, series, (x, s) => {
      const l = lignes.filter((d) => d[5] === x.cle && (s.cle === "autres" ? !top.includes(cle(d)) : cle(d) === s.cle));
      if (!l.length) return null;
      return { v: l.length, info: [{ classe: "ib-valeur", texte: pluriel(l.length, etat.nature === "d" ? "décoration" : "titre") },
        { classe: "ib-titre", texte: `${s.nom} · ${x.libelle}`, cle: s.couleur }, ...listeNoms(noms(l.map((d) => d[0])))] };
    }, { empile: true, entier: true, aria: "Distinctions par année" });
  }

  // ------------------------------------------------------------------ ordres, pays, plus décorés

  function dessinerOrdres(ds) {
    const deco = ds.filter((d) => d[1] === "d" && (etat.pays === "" || (etat.pays === "France" ? d[3] === "France" : d[3] !== "France")));
    // Plus haut rang de chaque militaire dans chaque ordre (rang non précisé : à part)
    const parOrdre = compter(deco, (d) => d[2]);
    const couleurs = [...RAMPE, AUTRES];
    const libRangs = [...D.rangs.map(capitale), "Rang non précisé"];
    S.legende(document.getElementById("legende-ordres"), libRangs.map((n, i) => ({ nom: n, couleur: couleurs[i] })));
    const lignes = [...parOrdre.entries()].map(([ordre, l]) => {
      const haut = new Map();
      l.forEach((d) => { const r = D.rangs.indexOf(d[4]); haut.set(d[0], Math.max(haut.has(d[0]) ? haut.get(d[0]) : -1, r)); });
      const groupes = libRangs.map(() => []);
      haut.forEach((r, id) => groupes[r < 0 ? 5 : r].push(id));
      const pays = l[0][3];
      return { nom: ordre, sous: pays && pays !== "France" ? pays : "", n: haut.size,
        segments: groupes.map((g, i) => ({ v: g.length, couleur: couleurs[i],
          info: [{ classe: "ib-valeur", texte: pluriel(g.length, "militaire") }, { classe: "ib-titre", texte: `${ordre} · ${libRangs[i].toLowerCase()}`, cle: couleurs[i] }, ...listeNoms(noms(g))] })) };
    }).sort((a, b) => b.n - a.n).slice(0, 30);
    S.barres(document.getElementById("ordres"), lignes, { entier: true, aria: "Militaires par ordre" });

    const etr = ds.filter((d) => d[1] === "d" && d[3] && d[3] !== "France");
    const parPays = compter(etr, (d) => d[3]);
    S.barres(document.getElementById("pays"), [...parPays.entries()].map(([p, l]) => {
      const ids = [...new Set(l.map((d) => d[0]))];
      const ordres = [...new Set(l.map((d) => d[2]))];
      return { nom: p, n: ids.length, segments: [{ v: ids.length, couleur: "var(--serie-france)",
        info: [{ classe: "ib-valeur", texte: pluriel(ids.length, "militaire") }, { classe: "ib-titre", texte: ordres.join(", ") }, ...listeNoms(noms(ids))] }] };
    }).sort((a, b) => b.n - a.n), { entier: true, aria: "Militaires décorés par pays" });

    const parMil = compter(ds.filter((d) => d[1] === "d"), (d) => d[0]);
    S.barres(document.getElementById("plus-decores"), [...parMil.entries()].map(([id, l]) => {
      const ordres = [...new Set(l.map((d) => d[2]))];
      const fr = ordres.filter((o) => l.find((d) => d[2] === o)[3] === "France");
      return { nom: nom(id), url: url(id), n: ordres.length, clic: ouvrir(id),
        segments: [{ v: fr.length, couleur: "var(--serie-france)", info: [{ classe: "ib-titre", texte: "Ordres français", cle: "var(--serie-france)" }, ...listeNoms(fr.sort(), 20)] },
          { v: ordres.length - fr.length, couleur: "var(--serie-adversaires)", info: [{ classe: "ib-titre", texte: "Ordres étrangers", cle: "var(--serie-adversaires)" }, ...listeNoms(ordres.filter((o) => !fr.includes(o)).sort(), 20)] }] };
    }).sort((a, b) => b.n - a.n || a.nom.localeCompare(b.nom, "fr")).slice(0, 25), { entier: true, aria: "Militaires les plus décorés" });
  }

  // ------------------------------------------------------------------ titres et dignités

  function dessinerTitres(ds) {
    const titres = ds.filter((d) => d[1] === "t");
    const series = [{ nom: "Titre d'Empire", couleur: "var(--serie-france)" }, { nom: "Autre titre", couleur: CATEGORIES[1] }];
    S.legende(document.getElementById("legende-titres"), series);
    const lignes = [...D.titres, "autre"].map((t) => {
      const l = titres.filter((d) => d[7] === t);
      const emp = noms(l.filter((d) => d[8]).map((d) => d[0])), autres = noms(l.filter((d) => !d[8]).map((d) => d[0]));
      return { nom: capitale(t), n: new Set(l.map((d) => d[0])).size, texte: fmt.format(new Set(l.map((d) => d[0])).size),
        segments: [{ v: emp.length, couleur: series[0].couleur, info: [{ classe: "ib-valeur", texte: pluriel(emp.length, "militaire") }, { classe: "ib-titre", texte: `${capitale(t)} · titre d'Empire`, cle: series[0].couleur }, ...listeNoms(emp)] },
          { v: autres.length, couleur: series[1].couleur, info: [{ classe: "ib-valeur", texte: pluriel(autres.length, "militaire") }, { classe: "ib-titre", texte: `${capitale(t)} · autre titre`, cle: series[1].couleur }, ...listeNoms(autres)] }] };
    });
    S.barres(document.getElementById("titres"), lignes, { entier: true, aria: "Titres de noblesse" });

    const parDignite = compter(ds.filter((d) => d[1] === "g"), (d) => d[6]);
    S.barres(document.getElementById("dignites"), [...parDignite.entries()].map(([lib, l]) => {
      const ids = noms(l.map((d) => d[0]));
      return { nom: lib, n: ids.length, segments: [{ v: ids.length, couleur: "var(--serie-france)", info: [{ classe: "ib-valeur", texte: pluriel(ids.length, "militaire") }, ...listeNoms(ids)] }] };
    }).sort((a, b) => b.n - a.n).slice(0, 15), { entier: true, aria: "Dignités" });
  }

  // ------------------------------------------------------------------ arc de triomphe

  function dessinerArc() {
    const c = document.getElementById("arc");
    c.replaceChildren();
    PILIERS.forEach(([cle, libelle]) => {
      const noms_ = D.arc.filter((a) => a[0] === cle);
      const bloc = html("div", "arc-pilier", undefined, c);
      html("h3", "", libelle, bloc);
      html("p", "sous", capitale((D.armees[cle] || "").toLowerCase()), bloc);
      const grille = html("div", "arc-grille", undefined, bloc);
      const colonnes = [...new Set(noms_.map((a) => a[1]))].sort((a, b) => a - b);
      colonnes.forEach((col) => {
        const colonne = html("div", "arc-colonne", undefined, grille);
        html("div", "arc-num", String(col), colonne);
        noms_.filter((a) => a[1] === col).sort((a, b) => a[2] - b[2]).forEach((a) => {
          const actif = a[5] && dans(a[5]);
          const n = html("a", "arc-nom" + (actif ? " base" : "") + (a[4] ? " souligne" : ""), a[3], colonne);
          n.href = a[5] ? url(a[5]) : a[6];  // fiche de la base, sinon l'article Wikipédia
          const info = [{ classe: "ib-titre", texte: a[5] ? nom(a[5]) : a[3] },
            { classe: "ib-detail", texte: `${libelle}, colonne ${a[1]}, ligne ${a[2]}` },
            ...(a[4] ? [{ classe: "ib-detail", texte: "Nom souligné : mort au combat" }] : []),
            { classe: "ib-detail", texte: a[5] ? "Fiche dans la base" : "Pas dans la base : article Wikipédia" }];
          S.interactif(n, info);
        });
      });
    });
  }

  function dessinerPiliers(arc) {
    const couleurs = ["var(--serie-adversaires)", "var(--serie-france)"];
    S.legende(document.getElementById("legende-piliers"), [{ nom: "Mort au combat (souligné)", couleur: couleurs[0] }, { nom: "Autre", couleur: couleurs[1] }]);
    S.barres(document.getElementById("piliers"), PILIERS.map(([cle, libelle]) => {
      const l = arc.filter((a) => a[0] === cle && a[5] && dans(a[5]));
      const sou = l.filter((a) => a[4]), autres = l.filter((a) => !a[4]);
      return { nom: libelle, sous: `${D.arc.filter((a) => a[0] === cle).length} noms gravés`, texte: fmt.format(l.length),
        segments: [{ v: sou.length, couleur: couleurs[0], info: [{ classe: "ib-valeur", texte: pluriel(sou.length, "militaire") }, { classe: "ib-titre", texte: `${libelle} · mort au combat`, cle: couleurs[0] }, ...listeNoms(noms(sou.map((a) => a[5])))] },
          { v: autres.length, couleur: couleurs[1], info: [{ classe: "ib-valeur", texte: pluriel(autres.length, "militaire") }, { classe: "ib-titre", texte: libelle, cle: couleurs[1] }, ...listeNoms(noms(autres.map((a) => a[5])))] }] };
    }), { entier: true, aria: "Militaires de la base par pilier" });
  }

  // ------------------------------------------------------------------ hommages

  function dessinerHommages() {
    const parType = compter(D.hommages.filter((h) => dans(h[0])), (h) => h[1]);
    S.barres(document.getElementById("hommages"), [...parType.entries()].map(([t, l]) => {
      const ids = noms(l.map((h) => h[0]));
      return { nom: D.types_hommage[t] || t, n: l.length, segments: [{ v: l.length, couleur: "var(--serie-france)",
        info: [{ classe: "ib-valeur", texte: pluriel(l.length, "hommage") }, ...listeNoms(ids)] }] };
    }).sort((a, b) => b.n - a.n), { entier: true, aria: "Hommages par type" });
  }

  // ------------------------------------------------------------------ ensemble

  function toutDessiner() {
    const ds = D.distinctions.filter((d) => dans(d[0]));
    dessinerTuiles(ds, D.arc);
    dessinerAnnees(ds);
    dessinerOrdres(ds);
    dessinerTitres(ds);
    dessinerArc();
    dessinerPiliers(D.arc);
    dessinerHommages();
  }

  const select = document.querySelector("#filtre-stats select");
  if (select) {
    select.value = etat.guerre;
    if (select.value !== etat.guerre) { etat.guerre = ""; select.value = ""; }
    select.addEventListener("change", () => {
      etat.guerre = select.value;
      const u = new URL(location.href);
      if (etat.guerre) u.searchParams.set("guerre", etat.guerre); else u.searchParams.delete("guerre");
      history.replaceState(null, "", u);
      toutDessiner();
    });
  }
  document.getElementById("annees-nature").addEventListener("change", (e) => { etat.nature = e.target.value; dessinerAnnees(D.distinctions.filter((d) => dans(d[0]))); });
  document.getElementById("ordres-pays").addEventListener("change", (e) => { etat.pays = e.target.value; dessinerOrdres(D.distinctions.filter((d) => dans(d[0]))); });
  toutDessiner();
  let attente;
  window.addEventListener("resize", () => { clearTimeout(attente); attente = setTimeout(toutDessiner, 150); });
})();
