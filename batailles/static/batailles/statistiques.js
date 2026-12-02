// Page Statistiques : barres horizontales groupées France / adversaires, en SVG.
// Données : <script id="donnees-stats" type="application/json"> (voir views.statistiques).
// Chaque <div class="barres" data-mesure="pertes|hommes"> reçoit un graphique.
// Fourchette (min < max) : partie pleine jusqu'au minimum, partie claire jusqu'au maximum.
(function () {
  const src = document.getElementById("donnees-stats");
  if (!src) return;
  const { batailles, deces } = JSON.parse(src.textContent);
  const infobulle = document.getElementById("infobulle");
  const NS = "http://www.w3.org/2000/svg";

  const SERIES = [
    { cle: "france", nom: "France", var: "--serie-france" },
    { cle: "adversaires", nom: "Adversaires", var: "--serie-adversaires" },
  ];
  const DETAIL_PERTES = [
    ["morts", "Morts"], ["blesses", "Blessés"], ["morts_blesses", "Morts ou blessés"],
    ["disparus", "Disparus"], ["prisonniers", "Prisonniers"],
  ];
  const fmt = new Intl.NumberFormat("fr-FR");
  const fmtCompact = new Intl.NumberFormat("fr-FR", { notation: "compact", maximumFractionDigits: 1 });
  const texteValeur = (v) => (!v ? "n. d." : v.min === v.max ? fmt.format(v.min) : `${fmt.format(v.min)} – ${fmt.format(v.max)}`);

  // Géométrie (mark specs : barres ≤ 24 px, extrémité arrondie de 4 px, 2 px entre barres voisines)
  const BARRE = 14, ESPACE = 2, GROUPE = 22, GAUCHE = 200, DROITE = 120, AXE = 28, RAYON = 4;

  function el(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    Object.entries(attrs || {}).forEach(([k, v]) => n.setAttribute(k, v));
    if (parent) parent.appendChild(n);
    return n;
  }

  // Barre ancrée sur la ligne de base (bord gauche carré), extrémité droite arrondie si demandé
  function cheminBarre(x0, x1, y, h, arrondi) {
    const l = Math.max(0, x1 - x0);
    const r = arrondi ? Math.min(RAYON, l, h / 2) : 0;
    return `M${x0},${y} H${x0 + l - r} Q${x0 + l},${y} ${x0 + l},${y + r} V${y + h - r} Q${x0 + l},${y + h} ${x0 + l - r},${y + h} H${x0} Z`;
  }

  function pasAgreable(max) {
    const brut = max / 4;
    const puissance = Math.pow(10, Math.floor(Math.log10(brut || 1)));
    return [1, 2, 2.5, 5, 10].map((m) => m * puissance).find((p) => p >= brut) || puissance * 10;
  }

  function montrerInfobulle(evt, b, serie, v, mesure) {
    infobulle.replaceChildren();
    const valeur = document.createElement("div");
    valeur.className = "ib-valeur";
    valeur.textContent = texteValeur(v) + (mesure === "pertes" && b[serie.cle]?.incomplet ? " *" : "");
    const titre = document.createElement("div");
    titre.className = "ib-titre";
    const cle = document.createElement("i");
    cle.className = "ib-cle " + serie.cle;
    titre.append(cle, document.createTextNode(`${serie.nom} · ${b.nom} (${b.annee})`));
    infobulle.append(valeur, titre);
    const camp = b[serie.cle];
    if (camp && mesure === "pertes") {
      DETAIL_PERTES.forEach(([k, lib]) => {
        if (!camp[k]) return;
        const ligne = document.createElement("div");
        ligne.className = "ib-detail";
        ligne.textContent = `${lib} : ${texteValeur(camp[k])}`;
        infobulle.append(ligne);
      });
      if (camp.taux) {
        const ligne = document.createElement("div");
        ligne.className = "ib-detail";
        ligne.textContent = `Taux de pertes : ${camp.taux.min === camp.taux.max ? camp.taux.min : camp.taux.min + " – " + camp.taux.max} %`;
        infobulle.append(ligne);
      }
    }
    infobulle.hidden = false;
    const r = evt.target.getBoundingClientRect ? evt.target.getBoundingClientRect() : { left: 0, top: 0 };
    const x = evt.clientX ?? r.left + 40, y = evt.clientY ?? r.top;
    infobulle.style.left = Math.min(window.innerWidth - infobulle.offsetWidth - 12, x + 14) + "px";
    infobulle.style.top = (y + 14 + window.scrollY) + "px";
  }
  const cacherInfobulle = () => { infobulle.hidden = true; };

  function dessiner(conteneur) {
    const mesure = conteneur.dataset.mesure;
    const largeur = conteneur.clientWidth || 800;
    const lignes = batailles.filter((b) => SERIES.some((s) => b[s.cle]?.[mesure]));
    if (!lignes.length) {
      conteneur.textContent = "Aucune donnée.";
      return;
    }
    const max = Math.max(...lignes.flatMap((b) => SERIES.map((s) => b[s.cle]?.[mesure]?.max || 0)));
    const pas = pasAgreable(max);
    const borne = Math.ceil(max / pas) * pas;
    const zone = largeur - GAUCHE - DROITE;
    const x = (v) => GAUCHE + (v / borne) * zone;
    const hauteurGroupe = SERIES.length * BARRE + (SERIES.length - 1) * ESPACE;
    const hauteur = lignes.length * (hauteurGroupe + GROUPE) + AXE;

    const svg = el("svg", { width: largeur, height: hauteur, role: "img",
      "aria-label": `${mesure === "pertes" ? "Pertes" : "Hommes engagés"} par bataille, France et adversaires` });

    // Grille et axe (filet de 1 px, discret)
    for (let t = 0; t <= borne; t += pas) {
      el("line", { x1: x(t), x2: x(t), y1: 0, y2: hauteur - AXE + 4, class: "grille" }, svg);
      const lib = el("text", { x: x(t), y: hauteur - 8, class: "axe", "text-anchor": "middle" }, svg);
      lib.textContent = borne >= 10000 ? fmtCompact.format(t) : fmt.format(t);
    }

    lignes.forEach((b, i) => {
      const y0 = i * (hauteurGroupe + GROUPE) + GROUPE / 2;
      const nom = el("text", { x: GAUCHE - 10, y: y0 + hauteurGroupe / 2 - 2, class: "libelle", "text-anchor": "end" }, svg);
      nom.textContent = b.nom.replace(/^Bataille (de la |de l'|d'|de |du |des )/, "");
      const an = el("text", { x: GAUCHE - 10, y: y0 + hauteurGroupe / 2 + 12, class: "axe", "text-anchor": "end" }, svg);
      an.textContent = b.annee;

      SERIES.forEach((s, j) => {
        const y = y0 + j * (BARRE + ESPACE);
        const v = b[s.cle]?.[mesure];
        const g = el("g", { class: "marque", tabindex: "0", role: "img",
          "aria-label": `${s.nom}, ${b.nom} : ${texteValeur(v)}` }, svg);
        // Zone de survol plus grande que la barre
        el("rect", { x: GAUCHE, y: y - ESPACE / 2, width: zone + DROITE, height: BARRE + ESPACE, class: "zone" }, g);
        if (v) {
          const fourchette = v.max > v.min;
          if (fourchette) {
            el("path", { d: cheminBarre(x(0), x(v.max), y, BARRE, true), style: `fill: var(${s.var})`, class: "fourchette" }, g);
          }
          el("path", { d: cheminBarre(x(0), x(v.min), y, BARRE, !fourchette), style: `fill: var(${s.var})`, class: "barre" }, g);
          const val = el("text", { x: x(v.max) + 6, y: y + BARRE - 3, class: "valeur" }, g);
          val.textContent = texteValeur(v) + (mesure === "pertes" && b[s.cle]?.incomplet ? " *" : "");
        } else {
          const nd = el("text", { x: x(0) + 4, y: y + BARRE - 3, class: "axe" }, g);
          nd.textContent = "non disponible";
        }
        g.addEventListener("pointermove", (e) => montrerInfobulle(e, b, s, v, mesure));
        g.addEventListener("pointerleave", cacherInfobulle);
        g.addEventListener("focus", (e) => {
          const r = g.getBoundingClientRect();
          montrerInfobulle({ clientX: r.left + 60, clientY: r.top, target: g }, b, s, v, mesure);
        });
        g.addEventListener("blur", cacherInfobulle);
      });
    });
    conteneur.replaceChildren(svg);
  }

  // Types de décès : une seule série (pas de légende), barres horizontales triées dans l'ordre des types
  function dessinerDeces(conteneur) {
    if (!deces || !deces.length) { conteneur.textContent = "Aucune donnée."; return; }
    const largeur = conteneur.clientWidth || 800, G = Math.min(260, largeur * 0.4), D = 90, H = 22, PAS = 30;
    const max = Math.max(...deces.map((d) => d.n));
    const pas = pasAgreable(max) < 1 ? 1 : Math.ceil(pasAgreable(max));
    const borne = Math.ceil(max / pas) * pas, zone = largeur - G - D;
    const x = (v) => G + (v / borne) * zone;
    const hauteur = deces.length * PAS + AXE;
    const svg = el("svg", { width: largeur, height: hauteur, role: "img", "aria-label": "Militaires par type de décès" });
    for (let t = 0; t <= borne; t += pas) {
      el("line", { x1: x(t), x2: x(t), y1: 0, y2: hauteur - AXE + 4, class: "grille" }, svg);
      el("text", { x: x(t), y: hauteur - 8, class: "axe", "text-anchor": "middle" }, svg).textContent = fmt.format(t);
    }
    deces.forEach((d, i) => {
      const y = i * PAS + (PAS - H) / 2;
      el("text", { x: G - 10, y: y + H / 2 + 4, class: "libelle", "text-anchor": "end" }, svg).textContent = d.libelle;
      const g = el("g", { class: "marque", tabindex: "0", role: "img", "aria-label": `${d.libelle} : ${d.n}` }, svg);
      el("rect", { x: G, y: y - 3, width: zone + D, height: H + 6, class: "zone" }, g);
      el("path", { d: cheminBarre(x(0), x(d.n), y, H, true), style: "fill: var(--serie-france)", class: "barre" }, g);
      el("text", { x: x(d.n) + 6, y: y + H / 2 + 4, class: "valeur" }, g).textContent = `${d.n} (${String(d.pct).replace(".", ",")} %)`;
      const montrer = (evt) => {
        infobulle.replaceChildren();
        const v = document.createElement("div"); v.className = "ib-valeur"; v.textContent = `${d.n} militaire${d.n > 1 ? "s" : ""}`;
        const t = document.createElement("div"); t.className = "ib-titre"; t.textContent = d.libelle;
        infobulle.append(v, t);
        d.noms.slice(0, 12).forEach((n) => { const l = document.createElement("div"); l.className = "ib-detail"; l.textContent = n; infobulle.append(l); });
        if (d.noms.length > 12) { const l = document.createElement("div"); l.className = "ib-detail"; l.textContent = `… et ${d.noms.length - 12} autres`; infobulle.append(l); }
        infobulle.hidden = false;
        infobulle.style.left = Math.min(window.innerWidth - infobulle.offsetWidth - 12, evt.clientX + 14) + "px";
        infobulle.style.top = (evt.clientY + 14 + window.scrollY) + "px";
      };
      g.addEventListener("pointermove", montrer);
      g.addEventListener("pointerleave", cacherInfobulle);
      g.addEventListener("focus", () => { const r = g.getBoundingClientRect(); montrer({ clientX: r.left + 60, clientY: r.top }); });
      g.addEventListener("blur", cacherInfobulle);
    });
    conteneur.replaceChildren(svg);
  }

  const graphiques = document.querySelectorAll(".barres[data-mesure]");
  const graphDeces = document.querySelector(".barres-deces");
  const toutDessiner = () => { graphiques.forEach(dessiner); if (graphDeces) dessinerDeces(graphDeces); };
  toutDessiner();
  let attente;
  window.addEventListener("resize", () => { clearTimeout(attente); attente = setTimeout(toutDessiner, 150); });
})();
