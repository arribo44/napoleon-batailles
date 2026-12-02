// Outils communs des pages de statistiques : formats, SVG, info-bulle, tuiles et graphiques génériques.
// Exposés dans window.Stats. Règles de dessin (communes à toutes les pages) : marques fines, extrémité
// arrondie de 4 px ancrée sur l'axe, 2 px entre segments voisins, grille discrète, info-bulle au survol
// et au clavier (chaque marque est focalisable), légende dès deux séries.
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const fmt = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
  const fmt1 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });
  const fmtCompact = new Intl.NumberFormat("fr-FR", { notation: "compact", maximumFractionDigits: 1 });
  const AXE = 28, RAYON = 4;

  // Palettes validées (scripts/validate_palette.js, fond blanc) :
  // catégorielle à 5 teintes, ordre fixe (jamais recyclée) ; rampe ordinale bleue, du clair au foncé.
  const CATEGORIES = ["#00b894", "#f2a600", "#ee7fac", "#6a4ce2", "#008a17"];
  const RAMPE = ["#8ab8ee", "#5f9de8", "#3b84e2", "#2066c0", "#14457f"];

  const somme = (t) => t.reduce((a, b) => a + b, 0);
  const moyenne = (t) => (t.length ? somme(t) / t.length : null);
  const quantile = (t, q) => {
    if (!t.length) return null;
    const u = [...t].sort((a, b) => a - b), p = (u.length - 1) * q, i = Math.floor(p);
    return u[i] + (u[Math.min(i + 1, u.length - 1)] - u[i]) * (p - i);
  };
  const mediane = (t) => quantile(t, 0.5);
  const pluriel = (n, mot, pl) => `${fmt.format(n)} ${n > 1 ? pl || mot + "s" : mot}`;
  const pct = (n, total) => (total ? `${fmt.format((100 * n) / total)} %` : "–");

  function el(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    Object.entries(attrs || {}).forEach(([k, v]) => n.setAttribute(k, v));
    if (parent) parent.appendChild(n);
    return n;
  }
  function html(tag, classe, texte, parent) {
    const n = document.createElement(tag);
    if (classe) n.className = classe;
    if (texte !== undefined) n.textContent = texte;
    if (parent) parent.appendChild(n);
    return n;
  }

  function cheminBarre(x0, x1, y, h, arrondi) {
    const l = Math.max(0, x1 - x0);
    const r = arrondi ? Math.min(RAYON, l, h / 2) : 0;
    return `M${x0},${y} H${x0 + l - r} Q${x0 + l},${y} ${x0 + l},${y + r} V${y + h - r} Q${x0 + l},${y + h} ${x0 + l - r},${y + h} H${x0} Z`;
  }
  function cheminColonne(x, yBas, yHaut, l, arrondi) {
    const h = Math.max(0, yBas - yHaut);
    const r = arrondi ? Math.min(RAYON, h, l / 2) : 0;
    return `M${x},${yBas} V${yHaut + r} Q${x},${yHaut} ${x + r},${yHaut} H${x + l - r} Q${x + l},${yHaut} ${x + l},${yHaut + r} V${yBas} Z`;
  }
  function pasAgreable(max, entier) {
    const brut = max / 4;
    const puissance = Math.pow(10, Math.floor(Math.log10(brut || 1)));
    const pas = [1, 2, 2.5, 5, 10].map((m) => m * puissance).find((p) => p >= brut) || puissance * 10;
    return entier ? Math.max(1, Math.ceil(pas)) : pas;
  }
  function texteTronque(parent, attrs, texte, largeurMax) {
    const t = el("text", attrs, parent);
    t.textContent = texte;
    if (t.getComputedTextLength && t.getComputedTextLength() > largeurMax) {
      let n = texte.length;
      while (n > 3 && t.getComputedTextLength() > largeurMax) t.textContent = texte.slice(0, --n) + "…";
      el("title", {}, t).textContent = texte;
    }
    return t;
  }

  // ------------------------------------------------------------------ info-bulle

  function montrer(evt, lignes) {
    const infobulle = document.getElementById("infobulle");
    infobulle.replaceChildren();
    lignes.forEach((l) => {
      const d = html("div", l.classe, undefined, infobulle);
      if (l.cle) { const c = html("i", "ib-cle", undefined, d); c.style.background = l.cle; }
      d.append(document.createTextNode(l.texte));
    });
    infobulle.hidden = false;
    infobulle.style.left = Math.max(8, Math.min(window.innerWidth - infobulle.offsetWidth - 12, evt.clientX + 14)) + "px";
    infobulle.style.top = (evt.clientY + 14 + window.scrollY) + "px";
  }
  const cacher = () => { document.getElementById("infobulle").hidden = true; };

  function interactif(g, lignes, clic) {
    const f = typeof lignes === "function" ? lignes : () => lignes;
    g.addEventListener("pointermove", (e) => montrer(e, f()));
    g.addEventListener("pointerleave", cacher);
    g.addEventListener("focus", () => { const r = g.getBoundingClientRect(); montrer({ clientX: r.left + 40, clientY: r.top }, f()); });
    g.addEventListener("blur", cacher);
    if (clic) {
      g.style.cursor = "pointer";
      g.addEventListener("click", clic);
      g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); clic(); } });
    }
  }
  function listeNoms(noms, max = 12) {
    const l = noms.slice(0, max).map((n) => ({ classe: "ib-detail", texte: n }));
    if (noms.length > max) l.push({ classe: "ib-detail", texte: `… et ${noms.length - max} autres` });
    return l;
  }

  // ------------------------------------------------------------------ éléments

  function grilleVerticale(svg, x, borne, pas, hauteur, entier, suffixe = "") {
    for (let t = 0; t <= borne + 1e-9; t += pas) {
      el("line", { x1: x(t), x2: x(t), y1: 0, y2: hauteur - AXE + 4, class: "grille" }, svg);
      el("text", { x: x(t), y: hauteur - 8, class: "axe", "text-anchor": "middle" }, svg).textContent =
        (!entier && borne >= 10000 ? fmtCompact.format(t) : fmt1.format(t)) + suffixe;
    }
  }
  function grilleHorizontale(svg, y, borne, pas, gauche, largeur, entier, depart = 0, suffixe = "") {
    for (let t = depart; t <= borne + 1e-9; t += pas) {
      el("line", { x1: gauche, x2: largeur, y1: y(t), y2: y(t), class: "grille" }, svg);
      el("text", { x: gauche - 6, y: y(t) + 4, class: "axe", "text-anchor": "end" }, svg).textContent =
        (!entier && borne >= 10000 ? fmtCompact.format(t) : fmt1.format(t)) + suffixe;
    }
  }
  function vide(conteneur, message) {
    conteneur.replaceChildren(html("p", "sous", message || "Aucune donnée pour ce filtre."));
  }
  function legende(conteneur, items) {
    conteneur.replaceChildren();
    items.forEach((i) => {
      const s = html("span", "", undefined, conteneur);
      const c = html("i", "cle", undefined, s);
      c.style.background = i.couleur;
      s.append(document.createTextNode(i.nom));
    });
  }

  function tuile(parent, libelle, valeur, lignes) {
    const t = html("div", "tuile", undefined, parent);
    html("div", "tuile-libelle", libelle, t);
    if (valeur !== null && valeur !== undefined) html("div", "tuile-valeur", valeur, t);
    (lignes || []).forEach((l) => {
      const d = html("div", "tuile-ligne", undefined, t);
      if (l.serie) html("i", "cle " + l.serie, undefined, d);
      if (l.couleur) { const c = html("i", "cle", undefined, d); c.style.background = l.couleur; }
      d.append(document.createTextNode(l.texte));
      if (l.fort !== undefined) html("b", "", l.fort, d);
      if (l.lien) { const a = html("a", "", l.lien.texte, d); a.href = l.lien.url; }
    });
    return t;
  }

  // ------------------------------------------------------------------ graphiques génériques

  // Barres horizontales, empilées si une ligne a plusieurs segments.
  // lignes : [{nom, url, sous, segments: [{v, couleur, info}], texte, info, clic}]
  // opts : {aria, entier, borne, suffixe (axe), gaucheMax}
  function barres(conteneur, lignes, opts = {}) {
    lignes = lignes.filter((l) => somme(l.segments.map((s) => s.v)) > 0);
    if (!lignes.length) { vide(conteneur); return; }
    const largeur = conteneur.clientWidth || 800;
    const GAUCHE = Math.min(opts.gaucheMax || 260, largeur * 0.38), DROITE = opts.droite || 110;
    const H = 16, PAS = lignes.some((l) => l.sous) ? 34 : 26;
    const max = opts.borne || Math.max(...lignes.map((l) => somme(l.segments.map((s) => s.v))));
    const pas = pasAgreable(max, opts.entier), borne = opts.borne || Math.ceil(max / pas) * pas;
    const zone = largeur - GAUCHE - DROITE, x = (v) => GAUCHE + (v / borne) * zone;
    const hauteur = lignes.length * PAS + AXE;
    const svg = el("svg", { width: largeur, height: hauteur, role: "img", "aria-label": opts.aria || "" });
    conteneur.replaceChildren(svg);  // dans la page avant de mesurer les textes (troncature)
    grilleVerticale(svg, x, borne, pas, hauteur, opts.entier, opts.suffixe);
    lignes.forEach((l, i) => {
      const y = i * PAS + (PAS - H) / 2 - (l.sous ? 4 : 0);
      const cible = l.url ? el("a", { href: l.url }, svg) : svg;
      texteTronque(cible, { x: GAUCHE - 10, y: y + H / 2 + 4, class: "libelle", "text-anchor": "end" }, l.nom, GAUCHE - 16);
      if (l.sous) el("text", { x: GAUCHE - 10, y: y + H / 2 + 17, class: "axe", "text-anchor": "end" }, svg).textContent = l.sous;
      const presents = l.segments.filter((s) => s.v > 0);
      let cumul = 0;
      const ligne = el("g", {}, svg);
      presents.forEach((s, j) => {
        const dernier = j === presents.length - 1;
        const g = el("g", { class: "marque", tabindex: "0", role: l.clic ? "button" : "img",
          "aria-label": `${l.nom} : ${s.aria || fmt1.format(s.v)}` }, ligne);
        el("rect", { x: x(cumul), y: y - 4, width: Math.max(2, x(cumul + s.v) - x(cumul)), height: H + 8, class: "zone" }, g);
        el("path", { d: cheminBarre(x(cumul) + (j ? 1 : 0), x(cumul + s.v) - (dernier ? 0 : 1), y, H, dernier),
          style: `fill: ${s.couleur}`, class: "barre" }, g);
        interactif(g, s.info || l.info || [], l.clic);
        cumul += s.v;
      });
      el("text", { x: x(cumul) + 6, y: y + H / 2 + 4, class: "valeur" }, svg).textContent = l.texte ?? fmt1.format(cumul);
    });
    conteneur.replaceChildren(svg);
  }

  // Colonnes par abscisse (années, tranches…), empilées ou groupées.
  // xs : [{cle, libelle}] ; series : [{cle, nom, couleur}] ; valeur(x, s) -> {v, info} ou null
  function colonnes(conteneur, xs, series, valeur, opts = {}) {
    const cellules = xs.map((x) => series.map((s) => valeur(x, s) || { v: 0 }));
    const totaux = cellules.map((c) => (opts.empile ? somme(c.map((v) => v.v)) : Math.max(...c.map((v) => v.v))));
    if (!totaux.some((t) => t > 0)) { vide(conteneur); return; }
    const largeur = conteneur.clientWidth || 800, hauteur = opts.hauteur || 260, GAUCHE = 48, HAUT = 18;
    const max = Math.max(...totaux), pas = pasAgreable(max, opts.entier), borne = Math.ceil(max / pas) * pas;
    const y = (v) => hauteur - AXE - (v / borne) * (hauteur - AXE - HAUT);
    const bande = (largeur - GAUCHE) / xs.length;
    const n = opts.empile ? 1 : series.length;
    const l = Math.max(3, Math.min(opts.empile ? 34 : 16, (bande - 6 - (n - 1) * 2) / n));
    const svg = el("svg", { width: largeur, height: hauteur, role: "img", "aria-label": opts.aria || "" });
    conteneur.replaceChildren(svg);  // dans la page avant de mesurer les textes (troncature)
    grilleHorizontale(svg, y, borne, pas, GAUCHE, largeur, opts.entier, 0, opts.suffixe || "");
    const saut = Math.ceil(xs.length / Math.max(1, Math.floor((largeur - GAUCHE) / 38)));
    xs.forEach((xv, i) => {
      const x0 = GAUCHE + i * bande + (bande - (n * l + (n - 1) * 2)) / 2;
      if (i % saut === 0) el("text", { x: x0 + (n * l + (n - 1) * 2) / 2, y: hauteur - 8, class: "axe", "text-anchor": "middle" }, svg).textContent = xv.libelle;
      let cumul = 0;
      const presents = series.map((s, j) => ({ s, c: cellules[i][j], j })).filter((o) => o.c.v > 0);
      presents.forEach((o, k) => {
        const x = opts.empile ? x0 : x0 + o.j * (l + 2);
        const bas = opts.empile ? cumul : 0, haut = bas + o.c.v;
        const dernier = !opts.empile || k === presents.length - 1;
        const g = el("g", { class: "marque", tabindex: "0", role: "img", "aria-label": `${xv.libelle}, ${o.s.nom} : ${fmt1.format(o.c.v)}` }, svg);
        el("rect", { x: x - 1, y: HAUT, width: l + 2, height: hauteur - AXE - HAUT, class: "zone" }, g);
        el("path", { d: cheminColonne(x, y(bas) - (opts.empile && k ? 1 : 0), y(haut) + (dernier ? 0 : 1), l, dernier),
          style: `fill: ${o.s.couleur}`, class: "barre" }, g);
        interactif(g, o.c.info || [{ classe: "ib-valeur", texte: fmt1.format(o.c.v) }, { classe: "ib-titre", texte: `${o.s.nom} · ${xv.libelle}`, cle: o.s.couleur }]);
        cumul = haut;
      });
      if (opts.empile && opts.totaux && cumul) el("text", { x: x0 + l / 2, y: y(cumul) - 4, class: "valeur", "text-anchor": "middle" }, svg).textContent = fmt.format(cumul);
    });
    conteneur.replaceChildren(svg);
  }

  // Courbe (médiane) et bande (quartiles) par année. points : [{x, med, bas, haut, info}]
  function courbe(conteneur, points, opts = {}) {
    points = points.filter((p) => p.med !== null);
    if (points.length < 2) { vide(conteneur, "Pas assez d'années renseignées pour ce filtre."); return; }
    const largeur = conteneur.clientWidth || 800, hauteur = opts.hauteur || 260, GAUCHE = 48, DROITE = 16, HAUT = 14;
    const x0 = Math.min(...points.map((p) => p.x)), x1 = Math.max(...points.map((p) => p.x));
    const vmin = Math.min(...points.map((p) => p.bas)), vmax = Math.max(...points.map((p) => p.haut));
    const pas = pasAgreable(vmax - vmin || 10, true);
    const bas = Math.floor(vmin / pas) * pas, borne = Math.ceil(vmax / pas) * pas;
    const x = (v) => GAUCHE + ((v - x0) / Math.max(1, x1 - x0)) * (largeur - GAUCHE - DROITE);
    const y = (v) => hauteur - AXE - ((v - bas) / (borne - bas || 1)) * (hauteur - AXE - HAUT);
    const svg = el("svg", { width: largeur, height: hauteur, role: "img", "aria-label": opts.aria || "" });
    conteneur.replaceChildren(svg);  // dans la page avant de mesurer les textes (troncature)
    grilleHorizontale(svg, y, borne, pas, GAUCHE, largeur - DROITE, true, bas, opts.suffixe || "");
    const saut = Math.ceil(points.length / Math.max(1, Math.floor((largeur - GAUCHE) / 40)));
    points.forEach((p, i) => { if (i % saut === 0) el("text", { x: x(p.x), y: hauteur - 8, class: "axe", "text-anchor": "middle" }, svg).textContent = p.x; });
    const couleur = opts.couleur || "var(--serie-france)";
    el("path", { d: "M" + points.map((p) => `${x(p.x)},${y(p.haut)}`).join(" L") + " L" + [...points].reverse().map((p) => `${x(p.x)},${y(p.bas)}`).join(" L") + " Z",
      style: `fill: ${couleur}; opacity: .18` }, svg);
    el("path", { d: "M" + points.map((p) => `${x(p.x)},${y(p.med)}`).join(" L"), style: `fill: none; stroke: ${couleur}; stroke-width: 2` }, svg);
    const curseur = el("line", { y1: HAUT, y2: hauteur - AXE, class: "grille", visibility: "hidden" }, svg);
    const point = el("circle", { r: 4.5, style: `fill: ${couleur}; stroke: #fff; stroke-width: 2`, visibility: "hidden" }, svg);
    const pasX = (largeur - GAUCHE - DROITE) / Math.max(1, x1 - x0);
    points.forEach((p) => {
      const g = el("g", { class: "marque", tabindex: "0", role: "img", "aria-label": `${p.x} : ${fmt1.format(p.med)}` }, svg);
      el("rect", { x: x(p.x) - pasX / 2, y: HAUT, width: pasX, height: hauteur - AXE - HAUT, class: "zone" }, g);
      const voir = () => {
        curseur.setAttribute("x1", x(p.x)); curseur.setAttribute("x2", x(p.x)); curseur.setAttribute("visibility", "visible");
        point.setAttribute("cx", x(p.x)); point.setAttribute("cy", y(p.med)); point.setAttribute("visibility", "visible");
      };
      g.addEventListener("pointerenter", voir); g.addEventListener("focus", voir);
      const masquer = () => { curseur.setAttribute("visibility", "hidden"); point.setAttribute("visibility", "hidden"); };
      g.addEventListener("pointerleave", masquer); g.addEventListener("blur", masquer);
      interactif(g, p.info);
    });
    conteneur.replaceChildren(svg);
  }

  // Carte de chaleur : lignes × colonnes, intensité sur la rampe ordinale (5 classes). valeur(l, c) -> n
  function chaleur(conteneur, lignes, cols, valeur, info, opts = {}) {
    const vals = lignes.flatMap((l) => cols.map((c) => valeur(l, c)));
    const max = Math.max(0, ...vals);
    if (!max) { vide(conteneur); return; }
    const largeur = conteneur.clientWidth || 800, GAUCHE = Math.min(200, largeur * 0.3), H = 20, HAUT = 4;
    const cl = Math.max(8, (largeur - GAUCHE - 4) / cols.length);
    const hauteur = lignes.length * (H + 2) + AXE + HAUT;
    const classe = (v) => Math.min(RAMPE.length - 1, Math.floor(((v - 1) / max) * RAMPE.length));
    const svg = el("svg", { width: largeur, height: hauteur, role: "img", "aria-label": opts.aria || "" });
    conteneur.replaceChildren(svg);  // dans la page avant de mesurer les textes (troncature)
    const saut = Math.ceil(cols.length / Math.max(1, Math.floor((largeur - GAUCHE) / 38)));
    cols.forEach((c, j) => { if (j % saut === 0) el("text", { x: GAUCHE + j * cl + cl / 2, y: hauteur - 8, class: "axe", "text-anchor": "middle" }, svg).textContent = c.libelle; });
    lignes.forEach((l, i) => {
      const y = HAUT + i * (H + 2);
      texteTronque(svg, { x: GAUCHE - 8, y: y + H / 2 + 4, class: "libelle", "text-anchor": "end" }, l.libelle, GAUCHE - 12);
      cols.forEach((c, j) => {
        const v = valeur(l, c);
        if (!v) { el("rect", { x: GAUCHE + j * cl + 1, y, width: cl - 2, height: H, rx: 2, style: "fill: var(--grille); opacity: .45" }, svg); return; }
        const g = el("g", { class: "marque", tabindex: "0", role: "img", "aria-label": `${l.libelle}, ${c.libelle} : ${v}` }, svg);
        el("rect", { x: GAUCHE + j * cl + 1, y, width: cl - 2, height: H, rx: 2, style: `fill: ${RAMPE[classe(v)]}`, class: "barre" }, g);
        interactif(g, info(l, c, v));
      });
    });
    conteneur.replaceChildren(svg);
    if (opts.legende) {
      // Bornes réelles de chaque classe (entiers de 1 à max)
      const bornes = RAMPE.map(() => []);
      for (let v = 1; v <= max; v++) bornes[classe(v)].push(v);
      legende(opts.legende, RAMPE.map((c, k) => ({ couleur: c, b: bornes[k] })).filter((i) => i.b.length)
        .map((i) => ({ couleur: i.couleur, nom: i.b.length === 1 ? `${i.b[0]}` : `${i.b[0]} à ${i.b[i.b.length - 1]}` })));
    }
  }

  window.Stats = {
    NS, fmt, fmt1, fmtCompact, AXE, RAYON, CATEGORIES, RAMPE,
    somme, moyenne, mediane, quantile, pluriel, pct,
    el, html, cheminBarre, cheminColonne, pasAgreable, texteTronque,
    montrer, cacher, interactif, listeNoms, grilleVerticale, grilleHorizontale, vide, legende, tuile,
    barres, colonnes, courbe, chaleur,
  };
})();
