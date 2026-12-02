// Page Statistiques : tuiles et graphiques SVG recalculés selon le filtre « Guerre », sans rechargement.
// Données : <script id="donnees-stats" type="application/json"> (voir views.statistiques) :
//   batailles (toutes, avec issue classée et chiffres par camp), guerres (couleur), issues (libellés),
//   deces (militaires avec les guerres de leurs batailles).
// Le filtre est reporté dans l'adresse (?guerre=) pour qu'un lien garde la vue.
(function () {
  const src = document.getElementById("donnees-stats");
  if (!src) return;
  const DONNEES = JSON.parse(src.textContent);
  const {
    fmt, fmtCompact, AXE, RAYON, somme, moyenne, mediane, pluriel, el, html, cheminBarre, cheminColonne, pasAgreable,
    texteTronque, interactif, listeNoms, grilleVerticale, grilleHorizontale, vide, tuile, CATEGORIES,
  } = window.Stats;
  const fmtPct = fmt;

  const SERIES = [
    { cle: "france", nom: "France", var: "--serie-france" },
    { cle: "adversaires", nom: "Adversaires", var: "--serie-adversaires" },
  ];
  // Issue du point de vue français : couleurs des séries France / adversaires, gris neutre pour l'indécis
  const ISSUES = [
    { cle: "victoire", couleur: "var(--serie-france)" },
    { cle: "defaite", couleur: "var(--serie-adversaires)" },
    { cle: "indecise", couleur: "var(--issue-indecise)" },
    { cle: "inconnue", couleur: "var(--issue-inconnue)" },
  ];
  const DETAIL_PERTES = [
    ["morts", "Morts"], ["blesses", "Blessés"], ["morts_blesses", "Morts ou blessés"],
    ["disparus", "Disparus"], ["prisonniers", "Prisonniers"],
  ];
  const MESURES = { morts: "Morts", pertes: "Pertes totales", hommes: "Hommes engagés" };
  const TOP = 20;

  // Géométrie (mark specs : barres fines, extrémité arrondie de 4 px, 2 px entre segments voisins)
  const BARRE = 14, ESPACE = 2, GROUPE = 22, DROITE = 120;

  const etat = {
    guerre: new URLSearchParams(location.search).get("guerre") || "",
    ordre: { pertes: "top", hommes: "top" },
    mesureAnnee: "morts",
  };

  // ------------------------------------------------------------------ outils

  const texteValeur = (v) => (!v ? "n. d." : v.min === v.max ? fmt.format(v.min) : `${fmt.format(v.min)} – ${fmt.format(v.max)}`);
  const milieu = (v) => (v ? (v.min + v.max) / 2 : null);
  // Nom suivi de l'année, sauf si le nom la contient déjà (« Bataille de Leipzig (1813) »)
  const avecAnnee = (b) => (!b.annee || b.nom.includes(String(b.annee)) ? b.nom : `${b.nom} (${b.annee})`);
  const nomCourt = (nom) => nom.replace(/^(Bataille|Combat|Siège|Prise) (de la |de l'|d'|de |du |des )/, "");

  // ------------------------------------------------------------------ filtre

  const guerreParId = Object.fromEntries(DONNEES.guerres.map((g) => [String(g.id), g]));
  const garder = (idGuerre) =>
    etat.guerre === "" ? true : etat.guerre === "aucune" ? !idGuerre : String(idGuerre) === etat.guerre;
  const batailles = () => DONNEES.batailles.filter((b) => garder(b.guerre));
  const militaires = () => DONNEES.deces.militaires.filter((m) =>
    etat.guerre === "" ? true : m.guerres.some((g) => (etat.guerre === "aucune" ? g === 0 : String(g) === etat.guerre)));

  function changerGuerre(valeur) {
    etat.guerre = valeur;
    const select = document.querySelector("#filtre-stats select");
    if (select) select.value = valeur;
    const url = new URL(location.href);
    if (valeur) url.searchParams.set("guerre", valeur); else url.searchParams.delete("guerre");
    history.replaceState(null, "", url);
    toutDessiner();
  }

  // ------------------------------------------------------------------ tuiles

  // Jauge segmentée (victoires / défaites / indécises / non renseignées), 2 px entre segments
  function jauge(parent, comptes, total) {
    const j = html("div", "jauge", undefined, parent);
    ISSUES.forEach((i) => {
      if (!comptes[i.cle]) return;
      const s = html("span", "", undefined, j);
      s.style.flex = comptes[i.cle];
      s.style.background = i.couleur;
      s.title = `${DONNEES.issues[i.cle]} : ${comptes[i.cle]} sur ${total}`;
    });
  }

  function dessinerTuiles(bs) {
    const conteneur = document.getElementById("tuiles");
    conteneur.replaceChildren();
    if (!bs.length) { vide(conteneur); return; }
    const annees = bs.map((b) => b.annee).filter(Boolean);
    tuile(conteneur, "Batailles", fmt.format(bs.length), [
      { texte: annees.length ? `de ${Math.min(...annees)} à ${Math.max(...annees)}` : "sans date" },
      { texte: `${bs.filter((b) => b.chiffres).length} avec des chiffres de forces ou de pertes` },
    ]);

    const n = Object.fromEntries(ISSUES.map((i) => [i.cle, bs.filter((b) => b.issue === i.cle).length]));
    const tranchees = n.victoire + n.defaite + n.indecise;
    const t = tuile(conteneur, "Victoires françaises", tranchees ? `${fmtPct.format((100 * n.victoire) / tranchees)} %` : "–",
      ISSUES.filter((i) => n[i.cle]).map((i) => ({ couleur: i.couleur, texte: DONNEES.issues[i.cle], fort: fmt.format(n[i.cle]) })));
    jauge(t, n, bs.length);
    if (tranchees) html("div", "tuile-note", `Part calculée sur les ${tranchees} batailles dont l'issue est connue.`, t);

    // Moyennes par bataille : milieu des fourchettes, sur les batailles où la mesure est connue
    const moyenneCamp = (mesure, camp) => moyenne(bs.map((b) => milieu(b[camp]?.[mesure])).filter((v) => v !== null));
    const nbConnus = (mesure) => bs.filter((b) => SERIES.some((s) => b[s.cle]?.[mesure])).length;
    const ligneMoyenne = (mesure) => SERIES.map((s) => {
      const m = moyenneCamp(mesure, s.cle);
      return { serie: s.cle, texte: s.nom, fort: m === null ? "n. d." : fmt.format(m) };
    });
    tuile(conteneur, "Morts par bataille (moyenne)", null,
      [...ligneMoyenne("morts"), { texte: `sur ${pluriel(nbConnus("morts"), "bataille")} où les morts sont connus` }]);
    tuile(conteneur, "Pertes par bataille (moyenne)", null, [
      ...ligneMoyenne("pertes"),
      { texte: "morts, blessés, disparus et prisonniers" },
      ...SERIES.map((s) => {
        const m = mediane(bs.map((b) => milieu(b[s.cle]?.taux)).filter((v) => v !== null));
        return { serie: s.cle, texte: `Taux de pertes médian ${s.nom === "France" ? "français" : "adverse"}`, fort: m === null ? "n. d." : `${fmtPct.format(m)} %` };
      }),
    ]);
    tuile(conteneur, "Hommes engagés (moyenne par bataille)", null,
      [...ligneMoyenne("hommes"), { texte: `sur ${pluriel(nbConnus("hommes"), "bataille")} où les effectifs sont connus` }]);

    const totalPertes = (b) => somme(SERIES.map((s) => b[s.cle]?.pertes?.max || 0));
    const pire = bs.filter((b) => totalPertes(b) > 0).sort((a, b) => totalPertes(b) - totalPertes(a))[0];
    if (pire) {
      tuile(conteneur, "Bataille la plus meurtrière", null, [
        { texte: "", lien: { texte: avecAnnee(pire), url: pire.url } },
        ...SERIES.map((s) => ({ serie: s.cle, texte: s.nom, fort: texteValeur(pire[s.cle]?.pertes) })),
      ]);
    }
  }

  // ------------------------------------------------------------------ issue par année (colonnes empilées)

  function legendeIssues() {
    const l = document.getElementById("legende-issues");
    l.replaceChildren();
    ISSUES.forEach((i) => {
      const s = html("span", "", undefined, l);
      const c = html("i", "cle", undefined, s);
      c.style.background = i.couleur;
      s.append(document.createTextNode(DONNEES.issues[i.cle]));
    });
  }

  function dessinerIssuesAnnees(bs) {
    const conteneur = document.getElementById("colonnes-issues");
    const sansDate = bs.filter((b) => !b.annee).length;
    document.getElementById("nb-sans-date").textContent = sansDate ? `${pluriel(sansDate, "bataille")} sans date ne figure${sansDate > 1 ? "nt" : ""} pas ici.` : "";
    const datees = bs.filter((b) => b.annee);
    if (!datees.length) { vide(conteneur); return; }
    const a0 = Math.min(...datees.map((b) => b.annee)), a1 = Math.max(...datees.map((b) => b.annee));
    const annees = Array.from({ length: a1 - a0 + 1 }, (_, i) => a0 + i);
    const parAnnee = Object.fromEntries(annees.map((a) => [a, datees.filter((b) => b.annee === a)]));

    const largeur = conteneur.clientWidth || 800, hauteur = 270, GAUCHE = 40, HAUT = 22;
    const max = Math.max(...annees.map((a) => parAnnee[a].length));
    const pas = pasAgreable(max, true), borne = Math.ceil(max / pas) * pas;
    const y = (v) => hauteur - AXE - (v / borne) * (hauteur - AXE - HAUT);
    const bande = (largeur - GAUCHE) / annees.length;
    const l = Math.max(4, Math.min(36, bande - 6));
    const svg = el("svg", { width: largeur, height: hauteur, role: "img", "aria-label": "Issue des batailles par année" });
    conteneur.replaceChildren(svg);  // dans la page avant de mesurer les textes (troncature)
    grilleHorizontale(svg, y, borne, pas, GAUCHE, largeur, true);

    annees.forEach((a, i) => {
      const x = GAUCHE + i * bande + (bande - l) / 2;
      if (annees.length <= 30 || a % 2 === 0) {
        el("text", { x: x + l / 2, y: hauteur - 8, class: "axe", "text-anchor": "middle" }, svg).textContent = a;
      }
      let cumul = 0;
      const presents = ISSUES.filter((iss) => parAnnee[a].some((b) => b.issue === iss.cle));
      presents.forEach((iss, j) => {
        const lot = parAnnee[a].filter((b) => b.issue === iss.cle);
        const yBas = y(cumul), yHaut = y(cumul + lot.length);
        cumul += lot.length;
        const dernier = j === presents.length - 1;
        const g = el("g", { class: "marque", tabindex: "0", role: "img",
          "aria-label": `${a} : ${lot.length} ${DONNEES.issues[iss.cle].toLowerCase()}` }, svg);
        el("rect", { x: x - 2, y: yHaut, width: l + 4, height: yBas - yHaut, class: "zone" }, g);
        // 2 px de séparation entre segments empilés
        el("path", { d: cheminColonne(x, yBas - (j ? 1 : 0), yHaut + (dernier ? 0 : 1), l, dernier), style: `fill: ${iss.couleur}`, class: "barre" }, g);
        interactif(g, [
          { classe: "ib-valeur", texte: pluriel(lot.length, "bataille") },
          { classe: "ib-titre", texte: `${DONNEES.issues[iss.cle]} · ${a}`, cle: iss.couleur },
          ...listeNoms(lot.map((b) => b.nom)),
        ]);
      });
      if (cumul) el("text", { x: x + l / 2, y: y(cumul) - 4, class: "valeur", "text-anchor": "middle" }, svg).textContent = cumul;
    });
    conteneur.replaceChildren(svg);
  }

  // ------------------------------------------------------------------ bilan par guerre (barres empilées)

  function dessinerBilanGuerres(bs) {
    const bloc = document.getElementById("bloc-guerres");
    const conteneur = document.getElementById("bilan-guerres");
    // Inutile avec une seule guerre sélectionnée
    bloc.hidden = etat.guerre !== "";
    if (bloc.hidden) return;
    const legende = document.getElementById("legende-guerres");
    legende.replaceChildren(...document.getElementById("legende-issues").cloneNode(true).childNodes);

    const groupes = DONNEES.guerres.map((g) => ({ id: String(g.id), nom: g.nom, couleur: g.couleur, hachure: g.hachure,
      bs: bs.filter((b) => String(b.guerre) === String(g.id)) }));
    const sans = bs.filter((b) => !b.guerre);
    if (sans.length) groupes.push({ id: "aucune", nom: "Sans guerre", couleur: "#8a8a8a", bs: sans });
    const lignes = groupes.filter((g) => g.bs.length);
    if (!lignes.length) { vide(conteneur); return; }

    const largeur = conteneur.clientWidth || 800, GAUCHE = Math.min(300, largeur * 0.38), D = 110, PAS = 30, H = 18;
    const max = Math.max(...lignes.map((g) => g.bs.length));
    const pas = pasAgreable(max, true), borne = Math.ceil(max / pas) * pas, zone = largeur - GAUCHE - D;
    const x = (v) => GAUCHE + (v / borne) * zone;
    const hauteur = lignes.length * PAS + AXE;
    const svg = el("svg", { width: largeur, height: hauteur, role: "img", "aria-label": "Victoires et défaites par guerre" });
    conteneur.replaceChildren(svg);  // dans la page avant de mesurer les textes (troncature)
    grilleVerticale(svg, x, borne, pas, hauteur, true);

    lignes.forEach((gr, i) => {
      const y = i * PAS + (PAS - H) / 2;
      const g = el("g", { class: "marque", tabindex: "0", role: "button", "aria-label": `${gr.nom} : filtrer la page sur cette guerre` }, svg);
      el("rect", { x: 0, y: y - 4, width: largeur, height: H + 8, class: "zone" }, g);
      // Pastille de la guerre (même couleur que sur la carte), puis son nom
      el("rect", { x: 2, y: y + H / 2 - 5, width: 10, height: 10, rx: 2, style: `fill: ${gr.couleur}` }, g);
      if (gr.hachure) el("rect", { x: 2, y: y + H / 2 - 5, width: 10, height: 10, rx: 2, fill: "url(#hachure-stats)" }, g);
      texteTronque(g, { x: 18, y: y + H / 2 + 4, class: "libelle" }, gr.nom, GAUCHE - 28);
      let cumul = 0;
      const presents = ISSUES.filter((iss) => gr.bs.some((b) => b.issue === iss.cle));
      presents.forEach((iss, j) => {
        const n = gr.bs.filter((b) => b.issue === iss.cle).length;
        const dernier = j === presents.length - 1;
        el("path", { d: cheminBarre(x(cumul) + (j ? 1 : 0), x(cumul + n) - (dernier ? 0 : 1), y, H, dernier), style: `fill: ${iss.couleur}`, class: "barre" }, g);
        cumul += n;
      });
      const v = gr.bs.filter((b) => b.issue === "victoire").length, d = gr.bs.filter((b) => b.issue === "defaite").length;
      el("text", { x: x(cumul) + 6, y: y + H / 2 + 4, class: "valeur" }, g).textContent = `${v} V · ${d} D`;
      interactif(g, () => [
        { classe: "ib-valeur", texte: pluriel(gr.bs.length, "bataille") },
        { classe: "ib-titre", texte: gr.nom, cle: gr.couleur },
        ...ISSUES.map((iss) => ({ n: gr.bs.filter((b) => b.issue === iss.cle).length, iss }))
          .filter((o) => o.n).map((o) => ({ classe: "ib-detail", texte: `${DONNEES.issues[o.iss.cle]} : ${o.n}`, cle: o.iss.couleur })),
        { classe: "ib-detail", texte: "Cliquer pour filtrer sur cette guerre" },
      ], () => changerGuerre(gr.id));
    });
    // Motif hachuré des guerres au-delà de 8 couleurs (comme sur la carte)
    const defs = el("defs", {}, svg);
    const motif = el("pattern", { id: "hachure-stats", width: 4, height: 4, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" }, defs);
    el("rect", { width: 2, height: 4, fill: "#fff", opacity: 0.7 }, motif);
    conteneur.replaceChildren(svg);
  }

  // ------------------------------------------------------------------ pertes par année (colonnes groupées)

  function dessinerAnnees(bs) {
    const conteneur = document.getElementById("colonnes-annees");
    const mesure = etat.mesureAnnee;
    const datees = bs.filter((b) => b.annee && SERIES.some((s) => b[s.cle]?.[mesure]));
    if (!datees.length) { vide(conteneur); return; }
    const a0 = Math.min(...datees.map((b) => b.annee)), a1 = Math.max(...datees.map((b) => b.annee));
    const annees = Array.from({ length: a1 - a0 + 1 }, (_, i) => a0 + i);
    const valeurs = Object.fromEntries(annees.map((a) => {
      const lot = datees.filter((b) => b.annee === a);
      return [a, Object.fromEntries(SERIES.map((s) => {
        const avec = lot.filter((b) => b[s.cle]?.[mesure]);
        return [s.cle, { total: somme(avec.map((b) => milieu(b[s.cle][mesure]))), lot: avec }];
      }))];
    }));

    const largeur = conteneur.clientWidth || 800, hauteur = 280, GAUCHE = 52, HAUT = 10;
    const max = Math.max(1, ...annees.flatMap((a) => SERIES.map((s) => valeurs[a][s.cle].total)));
    const pas = pasAgreable(max), borne = Math.ceil(max / pas) * pas;
    const y = (v) => hauteur - AXE - (v / borne) * (hauteur - AXE - HAUT);
    const bande = (largeur - GAUCHE) / annees.length;
    const l = Math.max(3, Math.min(18, (bande - 8) / 2));
    const svg = el("svg", { width: largeur, height: hauteur, role: "img", "aria-label": `${MESURES[mesure]} par année, France et adversaires` });
    conteneur.replaceChildren(svg);  // dans la page avant de mesurer les textes (troncature)
    grilleHorizontale(svg, y, borne, pas, GAUCHE, largeur);

    annees.forEach((a, i) => {
      const x0 = GAUCHE + i * bande + (bande - 2 * l - ESPACE) / 2;
      if (annees.length <= 30 || a % 2 === 0) {
        el("text", { x: x0 + l + 1, y: hauteur - 8, class: "axe", "text-anchor": "middle" }, svg).textContent = a;
      }
      SERIES.forEach((s, j) => {
        const v = valeurs[a][s.cle];
        if (!v.total) return;
        const x = x0 + j * (l + ESPACE);
        const g = el("g", { class: "marque", tabindex: "0", role: "img", "aria-label": `${s.nom}, ${a} : ${fmt.format(v.total)}` }, svg);
        el("rect", { x: x - 1, y: HAUT, width: l + 2, height: hauteur - AXE - HAUT, class: "zone" }, g);
        el("path", { d: cheminColonne(x, y(0), y(v.total), l, true), style: `fill: var(${s.var})`, class: "barre" }, g);
        const tri = [...v.lot].sort((p, q) => milieu(q[s.cle][mesure]) - milieu(p[s.cle][mesure]));
        interactif(g, [
          { classe: "ib-valeur", texte: `${fmt.format(v.total)}` },
          { classe: "ib-titre", texte: `${MESURES[mesure]} · ${s.nom} · ${a}`, cle: `var(${s.var})` },
          { classe: "ib-detail", texte: `${pluriel(v.lot.length, "bataille")} avec ce chiffre, dont :` },
          ...listeNoms(tri.map((b) => `${nomCourt(b.nom)} : ${texteValeur(b[s.cle][mesure])}`), 6),
        ]);
      });
    });
    conteneur.replaceChildren(svg);
  }

  // ------------------------------------------------------------------ par bataille (barres groupées)

  function infobulleBataille(b, serie, mesure) {
    const v = b[serie.cle]?.[mesure];
    const lignes = [
      { classe: "ib-valeur", texte: texteValeur(v) + (mesure === "pertes" && b[serie.cle]?.incomplet ? " *" : "") },
      { classe: "ib-titre", texte: `${serie.nom} · ${avecAnnee(b)}`, cle: `var(${serie.var})` },
    ];
    const camp = b[serie.cle];
    if (camp && mesure === "pertes") {
      DETAIL_PERTES.forEach(([k, lib]) => { if (camp[k]) lignes.push({ classe: "ib-detail", texte: `${lib} : ${texteValeur(camp[k])}` }); });
      if (camp.taux) lignes.push({ classe: "ib-detail",
        texte: `Taux de pertes : ${camp.taux.min === camp.taux.max ? camp.taux.min : camp.taux.min + " – " + camp.taux.max} %` });
    }
    if (b.issue_texte) lignes.push({ classe: "ib-detail", texte: `Issue : ${b.issue_texte}` });
    return lignes;
  }

  function dessinerParBataille(conteneur, bs) {
    const mesure = conteneur.dataset.mesure;
    const largeur = conteneur.clientWidth || 800;
    const GAUCHE = Math.min(240, largeur * 0.32);
    let lignes = bs.filter((b) => SERIES.some((s) => b[s.cle]?.[mesure]));
    if (!lignes.length) { vide(conteneur); return; }
    if (etat.ordre[mesure] === "top") {
      const total = (b) => somme(SERIES.map((s) => b[s.cle]?.[mesure]?.max || 0));
      lignes = [...lignes].sort((a, b) => total(b) - total(a)).slice(0, TOP);
    }
    const max = Math.max(...lignes.flatMap((b) => SERIES.map((s) => b[s.cle]?.[mesure]?.max || 0)));
    const pas = pasAgreable(max), borne = Math.ceil(max / pas) * pas;
    const zone = largeur - GAUCHE - DROITE;
    const x = (v) => GAUCHE + (v / borne) * zone;
    const hauteurGroupe = SERIES.length * BARRE + (SERIES.length - 1) * ESPACE;
    const hauteur = lignes.length * (hauteurGroupe + GROUPE) + AXE;
    const svg = el("svg", { width: largeur, height: hauteur, role: "img",
      "aria-label": `${mesure === "pertes" ? "Pertes" : "Hommes engagés"} par bataille, France et adversaires` });
    grilleVerticale(svg, x, borne, pas, hauteur);

    lignes.forEach((b, i) => {
      const y0 = i * (hauteurGroupe + GROUPE) + GROUPE / 2;
      // Nom cliquable (fiche de la bataille), tronqué proprement s'il est trop long
      const lien = el("a", { href: b.url }, svg);
      texteTronque(lien, { x: GAUCHE - 10, y: y0 + hauteurGroupe / 2 - 2, class: "libelle", "text-anchor": "end" }, nomCourt(b.nom), GAUCHE - 16);
      el("text", { x: GAUCHE - 10, y: y0 + hauteurGroupe / 2 + 12, class: "axe", "text-anchor": "end" }, svg).textContent = b.annee || "sans date";

      SERIES.forEach((s, j) => {
        const y = y0 + j * (BARRE + ESPACE);
        const v = b[s.cle]?.[mesure];
        const g = el("g", { class: "marque", tabindex: "0", role: "img", "aria-label": `${s.nom}, ${b.nom} : ${texteValeur(v)}` }, svg);
        el("rect", { x: GAUCHE, y: y - ESPACE / 2, width: zone + DROITE, height: BARRE + ESPACE, class: "zone" }, g);
        if (v) {
          const fourchette = v.max > v.min;
          if (fourchette) el("path", { d: cheminBarre(x(0), x(v.max), y, BARRE, true), style: `fill: var(${s.var})`, class: "fourchette" }, g);
          el("path", { d: cheminBarre(x(0), x(v.min), y, BARRE, !fourchette), style: `fill: var(${s.var})`, class: "barre" }, g);
          el("text", { x: x(v.max) + 6, y: y + BARRE - 3, class: "valeur" }, g).textContent =
            texteValeur(v) + (mesure === "pertes" && b[s.cle]?.incomplet ? " *" : "");
        } else {
          el("text", { x: x(0) + 4, y: y + BARRE - 3, class: "axe" }, g).textContent = "non disponible";
        }
        interactif(g, () => infobulleBataille(b, s, mesure));
      });
    });
    conteneur.replaceChildren(svg);
  }


  // ------------------------------------------------------------------ coût humain : composition des pertes

  const CATS_PERTES = DETAIL_PERTES.map(([cle, nom], i) => ({ cle, nom, couleur: CATEGORIES[i] }));

  function dessinerComposition(bs) {
    const conteneur = document.getElementById("composition-pertes");
    Stats.legende(document.getElementById("legende-composition"), CATS_PERTES);
    // Seulement les camps dont les pertes sont détaillées (blessés connus) : sinon les morts seuls pèseraient trop
    const detaille = (c) => c && (c.blesses || c.morts_blesses);
    const lignes = [];
    [["victoire", "victoires françaises"], ["defaite", "défaites françaises"]].forEach(([issue, lib]) => {
      SERIES.forEach((s) => {
        const lot = bs.filter((b) => b.issue === issue && detaille(b[s.cle]));
        const totaux = CATS_PERTES.map((c) => somme(lot.map((b) => milieu(b[s.cle][c.cle]) || 0)));
        const total = somme(totaux);
        if (!total) return;
        lignes.push({
          nom: `${s.nom} · ${lib}`, sous: pluriel(lot.length, "bataille"),
          texte: "",
          segments: CATS_PERTES.map((c, i) => ({
            v: (100 * totaux[i]) / total, couleur: c.couleur, aria: `${c.nom} ${fmt.format((100 * totaux[i]) / total)} %`,
            info: [
              { classe: "ib-valeur", texte: `${fmt.format((100 * totaux[i]) / total)} %` },
              { classe: "ib-titre", texte: `${c.nom} · ${s.nom}, ${lib}`, cle: c.couleur },
              { classe: "ib-detail", texte: `${fmt.format(totaux[i])} sur ${fmt.format(total)} pertes (milieu des fourchettes)` },
              { classe: "ib-detail", texte: `${pluriel(lot.length, "bataille")} aux pertes détaillées` },
            ],
          })),
        });
      });
    });
    Stats.barres(conteneur, lignes, { aria: "Composition des pertes selon l'issue", borne: 100, suffixe: " %", droite: 20, gaucheMax: 280 });
  }

  // ------------------------------------------------------------------ rapport des forces et issue

  const TRANCHES = [
    { nom: "Français 2 fois moins nombreux, ou pire", min: 0, max: 0.5 },
    { nom: "Français moins nombreux", min: 0.5, max: 0.8 },
    { nom: "Forces à peu près égales (± 25 %)", min: 0.8, max: 1.25 },
    { nom: "Français plus nombreux", min: 1.25, max: 2 },
    { nom: "Français 2 fois plus nombreux, ou mieux", min: 2, max: Infinity },
  ];

  function dessinerRapport(bs) {
    const conteneur = document.getElementById("rapport-forces");
    Stats.legende(document.getElementById("legende-rapport"), ISSUES.map((i) => ({ nom: DONNEES.issues[i.cle], couleur: i.couleur })));
    const avec = bs.filter((b) => b.france?.hommes && b.adversaires?.hommes);
    document.getElementById("nb-rapport").textContent = pluriel(avec.length, "bataille");
    const lignes = TRANCHES.map((t) => {
      const lot = avec.filter((b) => { const r = milieu(b.france.hommes) / milieu(b.adversaires.hommes); return r >= t.min && r < t.max; });
      const v = lot.filter((b) => b.issue === "victoire").length;
      const tranchees = lot.filter((b) => ["victoire", "defaite", "indecise"].includes(b.issue)).length;
      return {
        nom: t.nom, sous: pluriel(lot.length, "bataille"),
        texte: tranchees ? `${fmt.format((100 * v) / tranchees)} % de victoires` : "",
        segments: ISSUES.map((i) => {
          const sel = lot.filter((b) => b.issue === i.cle);
          return { v: lot.length ? (100 * sel.length) / lot.length : 0, couleur: i.couleur, aria: `${DONNEES.issues[i.cle]} ${sel.length}`,
            info: [
              { classe: "ib-valeur", texte: `${sel.length} sur ${lot.length}` },
              { classe: "ib-titre", texte: `${DONNEES.issues[i.cle]} · ${t.nom}`, cle: i.couleur },
              ...listeNoms(sel.map((b) => `${nomCourt(b.nom)} (${fmt.format(milieu(b.france.hommes))} contre ${fmt.format(milieu(b.adversaires.hommes))})`), 8),
            ] };
        }),
      };
    });
    Stats.barres(conteneur, lignes, { aria: "Issue selon le rapport des forces", borne: 100, suffixe: " %", droite: 150, gaucheMax: 300 });
  }

  // ------------------------------------------------------------------ artillerie

  function dessinerArtillerie(bs) {
    const conteneur = document.getElementById("artillerie");
    // Batailles terrestres seulement (les canons des vaisseaux faussent le rapport), et rapport plausible
    // (plus de 50 canons pour 1 000 hommes : effectif ou nombre de canons mal lu dans l'infobox)
    const navale = (b) => SERIES.some((s) => b[s.cle]?.navires);
    const avec = (b, s) => !navale(b) && b[s.cle]?.canons && b[s.cle]?.hommes
      && (1000 * milieu(b[s.cle].canons)) / milieu(b[s.cle].hommes) <= 50;
    const datees = bs.filter((b) => b.annee && SERIES.some((s) => avec(b, s)));
    if (!datees.length) { Stats.vide(conteneur); return; }
    const a0 = Math.min(...datees.map((b) => b.annee)), a1 = Math.max(...datees.map((b) => b.annee));
    const xs = Array.from({ length: a1 - a0 + 1 }, (_, i) => ({ cle: a0 + i, libelle: String(a0 + i) }));
    const series = SERIES.map((s) => ({ ...s, couleur: `var(${s.var})` }));
    Stats.colonnes(conteneur, xs, series, (x, s) => {
      const lot = datees.filter((b) => b.annee === x.cle && avec(b, s));
      if (!lot.length) return null;
      const canons = somme(lot.map((b) => milieu(b[s.cle].canons))), hommes = somme(lot.map((b) => milieu(b[s.cle].hommes)));
      const v = (1000 * canons) / hommes;
      return { v, info: [
        { classe: "ib-valeur", texte: `${Stats.fmt1.format(v)} canons pour 1 000 hommes` },
        { classe: "ib-titre", texte: `${s.nom} · ${x.cle}`, cle: s.couleur },
        { classe: "ib-detail", texte: `${fmt.format(canons)} canons, ${fmt.format(hommes)} hommes, ${pluriel(lot.length, "bataille")}` },
        ...listeNoms(lot.map((b) => `${nomCourt(b.nom)} : ${fmt.format(milieu(b[s.cle].canons))} canons`), 6),
      ] };
    }, { aria: "Canons pour 1 000 hommes, par année" });
  }

  // ------------------------------------------------------------------ théâtres d'opérations

  function dessinerTheatres(bs) {
    const conteneur = document.getElementById("theatres");
    const datees = bs.filter((b) => b.annee);
    if (!datees.length) { Stats.vide(conteneur); return; }
    const parPays = {};
    datees.forEach((b) => { (parPays[b.pays || "En mer ou pays inconnu"] ||= []).push(b); });
    let pays = Object.keys(parPays).sort((a, b) => parPays[b].length - parPays[a].length);
    const MAX = 14;
    if (pays.length > MAX) {
      const autres = pays.slice(MAX - 1).flatMap((p) => parPays[p]);
      pays = pays.slice(0, MAX - 1);
      parPays["Autres pays"] = autres;
      pays.push("Autres pays");
    }
    const a0 = Math.min(...datees.map((b) => b.annee)), a1 = Math.max(...datees.map((b) => b.annee));
    const cols = Array.from({ length: a1 - a0 + 1 }, (_, i) => ({ cle: a0 + i, libelle: String(a0 + i) }));
    const lignes = pays.map((p) => ({ cle: p, libelle: `${p} (${parPays[p].length})` }));
    const lot = (l, c) => parPays[l.cle].filter((b) => b.annee === c.cle);
    Stats.chaleur(conteneur, lignes, cols, (l, c) => lot(l, c).length, (l, c, v) => [
      { classe: "ib-valeur", texte: pluriel(v, "bataille") },
      { classe: "ib-titre", texte: `${l.cle} · ${c.cle}` },
      ...listeNoms(lot(l, c).map((b) => nomCourt(b.nom)), 10),
    ], { aria: "Batailles par pays actuel et par année", legende: document.getElementById("legende-theatres") });
  }

  // ------------------------------------------------------------------ tableaux rendus par le serveur

  function filtrerTableaux() {
    let n = 0;
    document.querySelectorAll(".table-stats tbody[data-guerre]").forEach((t) => {
      t.hidden = !garder(t.dataset.guerre === "aucune" ? null : t.dataset.guerre);
      if (!t.hidden) n++;
    });
    const nb = document.getElementById("nb-detail");
    if (nb) nb.textContent = n;
    let v = 0;
    document.querySelectorAll("tr[data-guerre]").forEach((tr) => {
      tr.hidden = !garder(tr.dataset.guerre === "aucune" ? null : tr.dataset.guerre);
      if (!tr.hidden) v++;
    });
    const nbv = document.getElementById("nb-a-verifier");
    if (nbv) nbv.textContent = v;
  }

  // ------------------------------------------------------------------ décès des militaires

  function dessinerDeces() {
    const graph = document.querySelector(".barres-deces");
    if (!graph) return;
    const D = DONNEES.deces, ms = militaires();
    const types = D.types.map((t) => ({ ...t, ms: ms.filter((m) => m.type === t.type) })).filter((t) => t.ms.length);
    const connus = ms.filter((m) => m.type !== "inconnu");
    const violentes = connus.filter((m) => D.violentes.includes(m.type));
    document.getElementById("deces-compte").textContent = `${pluriel(ms.length, "militaire analysé", "militaires analysés")}`;

    const tuiles = document.getElementById("tuiles-deces");
    tuiles.replaceChildren();
    tuile(tuiles, "Morts violentes", connus.length ? `${fmtPct.format((100 * violentes.length) / connus.length)} %` : "–",
      [{ texte: `${violentes.length} sur ${pluriel(connus.length, "décès")} de cause connue` }]);
    tuile(tuiles, "Morts au combat ou de leurs blessures", fmt.format(connus.filter((m) => m.type === "combat").length));
    tuile(tuiles, "Exécutés", fmt.format(connus.filter((m) => m.type === "execute").length));

    // Barres par type (une seule série : pas de légende)
    if (!types.length) { vide(graph); } else {
      const largeur = graph.clientWidth || 800, G = Math.min(260, largeur * 0.4), Dr = 90, H = 22, PAS = 30;
      const max = Math.max(...types.map((t) => t.ms.length));
      const pas = pasAgreable(max, true), borne = Math.ceil(max / pas) * pas, zone = largeur - G - Dr;
      const x = (v) => G + (v / borne) * zone;
      const hauteur = types.length * PAS + AXE;
      const svg = el("svg", { width: largeur, height: hauteur, role: "img", "aria-label": "Militaires par type de décès" });
      graph.replaceChildren(svg);  // dans la page avant de mesurer les textes (troncature)
      grilleVerticale(svg, x, borne, pas, hauteur, true);
      types.forEach((t, i) => {
        const y = i * PAS + (PAS - H) / 2, n = t.ms.length, pct = (100 * n) / ms.length;
        el("text", { x: G - 10, y: y + H / 2 + 4, class: "libelle", "text-anchor": "end" }, svg).textContent = t.libelle;
        const g = el("g", { class: "marque", tabindex: "0", role: "img", "aria-label": `${t.libelle} : ${n}` }, svg);
        el("rect", { x: G, y: y - 3, width: zone + Dr, height: H + 6, class: "zone" }, g);
        el("path", { d: cheminBarre(x(0), x(n), y, H, true), style: "fill: var(--serie-france)", class: "barre" }, g);
        el("text", { x: x(n) + 6, y: y + H / 2 + 4, class: "valeur" }, g).textContent = `${n} (${pct.toFixed(1).replace(".", ",")} %)`;
        interactif(g, [
          { classe: "ib-valeur", texte: pluriel(n, "militaire") },
          { classe: "ib-titre", texte: t.libelle },
          ...listeNoms(t.ms.map((m) => m.nom)),
        ]);
      });
      graph.replaceChildren(svg);
    }

    // Tableau type × catégorie
    const table = document.getElementById("table-deces");
    table.replaceChildren();
    const thead = html("thead", "", undefined, table), tr = html("tr", "", undefined, thead);
    html("th", "", "Type de décès", tr);
    D.categories.forEach((c) => html("th", "", c.libelle, tr));
    html("th", "", "Total", tr); html("th", "", "Part", tr);
    const tbody = html("tbody", "", undefined, table);
    types.forEach((t) => {
      const r = html("tr", "", undefined, tbody);
      const td = html("td", "", undefined, r);
      html("span", `badge deces ${t.type}`, t.libelle, td);
      D.categories.forEach((c) => html("td", "nb", String(t.ms.filter((m) => m.categorie === c.categorie).length || ""), r));
      const tot = html("td", "nb", undefined, r); html("b", "", String(t.ms.length), tot);
      html("td", "nb", `${((100 * t.ms.length) / ms.length).toFixed(1).replace(".", ",")} %`, r);
    });
    const rt = html("tr", "", undefined, tbody);
    html("th", "", "Total", rt);
    D.categories.forEach((c) => { const td = html("td", "nb", undefined, rt); html("b", "", String(ms.filter((m) => m.categorie === c.categorie).length), td); });
    const tt = html("td", "nb", undefined, rt); html("b", "", String(ms.length), tt);
    html("td", "", "", rt);

    // Listes dépliables par type
    const listes = document.getElementById("listes-deces");
    listes.replaceChildren();
    types.forEach((t) => {
      const det = html("details", "", undefined, listes);
      if (t.type === "execute") det.open = true;
      html("summary", "", `${t.libelle} (${t.ms.length})`, det);
      const ul = html("ul", "", undefined, det);
      t.ms.forEach((m) => {
        const li = html("li", "", undefined, ul);
        li.title = m.justification || "";
        const a = html("a", "", m.nom, li); a.href = m.url;
        if (m.annee) { li.append(" "); html("small", "", `† ${m.annee}`, li); }
        if (m.cause) { li.append(" "); html("small", "", `— ${m.cause}`, li); }
      });
    });
  }

  // ------------------------------------------------------------------ ensemble

  function toutDessiner() {
    const bs = batailles();
    dessinerTuiles(bs);
    dessinerIssuesAnnees(bs);
    dessinerBilanGuerres(bs);
    dessinerAnnees(bs);
    document.querySelectorAll(".barres[data-mesure]").forEach((c) => dessinerParBataille(c, bs));
    dessinerComposition(bs);
    dessinerRapport(bs);
    dessinerArtillerie(bs);
    dessinerTheatres(bs);
    filtrerTableaux();
    dessinerDeces();
  }

  const select = document.querySelector("#filtre-stats select");
  if (select) {
    select.value = etat.guerre;
    if (select.value !== etat.guerre) { etat.guerre = ""; select.value = ""; }  // valeur inconnue dans l'adresse
    select.addEventListener("change", () => changerGuerre(select.value));
  }
  document.getElementById("filtre-stats")?.addEventListener("submit", (e) => { e.preventDefault(); changerGuerre(select.value); });
  document.getElementById("mesure-annees")?.addEventListener("change", (e) => { etat.mesureAnnee = e.target.value; dessinerAnnees(batailles()); });
  document.querySelectorAll(".ordre-batailles").forEach((s) => s.addEventListener("change", () => {
    etat.ordre[s.dataset.cible] = s.value;
    document.querySelectorAll(`.barres[data-mesure="${s.dataset.cible}"]`).forEach((c) => dessinerParBataille(c, batailles()));
  }));

  legendeIssues();
  toutDessiner();
  let attente;
  window.addEventListener("resize", () => { clearTimeout(attente); attente = setTimeout(toutDessiner, 150); });
})();
