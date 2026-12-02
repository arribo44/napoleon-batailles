// Page Statistiques des militaires : carrières, commandement, origines, destins, titres.
// Données : <script id="donnees-militaires"> (voir stats_militaires.py) ; filtre « Guerre » appliqué ici,
// sans rechargement, et reporté dans l'adresse (?guerre=).
//   militaires : {i, n, u, c (catégorie), nai, dec, td (type de décès), b: [[bataille, rôle c|p, camp français 1|0|null]],
//                 pal: {rang: année}, ti: {titre: année}, lh: {grade: année}, pair, anc: [guerres d'avant 1792],
//                 pays, dep, fam}
//   batailles : {id: [nom, url, année, guerre, issue, camp français]}
(function () {
  const src = document.getElementById("donnees-militaires");
  if (!src) return;
  const D = JSON.parse(src.textContent);
  const S = window.Stats;
  const { fmt, fmt1, somme, mediane, quantile, pluriel, pct, html, tuile, listeNoms, CATEGORIES, RAMPE } = S;

  const etat = {
    guerre: new URLSearchParams(location.search).get("guerre") || "",
    comparer: "anciennete",
    camp: "1",
  };
  const B = (id) => D.batailles[id];   // [nom, url, année, guerre, issue, camp français]
  const ISSUES = [
    { cle: "victoire", nom: "Victoire", couleur: "var(--serie-france)" },
    { cle: "defaite", nom: "Défaite", couleur: "var(--serie-adversaires)" },
    { cle: "indecise", nom: "Indécise", couleur: "var(--issue-indecise)" },
    { cle: "inconnue", nom: "Non renseignée", couleur: "var(--issue-inconnue)" },
  ];
  const INVERSE = { victoire: "defaite", defaite: "victoire", indecise: "indecise", inconnue: "inconnue" };
  const GENERAL = (m) => m.c === "general" || m.c === "marechal";
  const VIOLENTES = ["combat", "execute", "assassine", "duel", "suicide"];
  const nomCourt = (nom) => nom.replace(/^(Bataille|Combat|Siège|Prise) (de la |de l'|d'|de |du |des )/, "");
  const capitale = (t) => t.charAt(0).toUpperCase() + t.slice(1);

  // ------------------------------------------------------------------ filtre

  const dansGuerre = (m) => etat.guerre === "" || m.b.some(([id]) => String(B(id)[3]) === etat.guerre);
  const bataillesFiltre = (m) => m.b.filter(([id]) => etat.guerre === "" || String(B(id)[3]) === etat.guerre);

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

  function dessinerTuiles(ms) {
    const c = document.getElementById("tuiles");
    c.replaceChildren();
    if (!ms.length) { S.vide(c); return; }
    const gen = ms.filter(GENERAL);
    tuile(c, "Militaires", fmt.format(ms.length), [
      { texte: "dont généraux", fort: fmt.format(ms.filter((m) => m.c === "general").length) },
      { texte: "dont maréchaux", fort: fmt.format(ms.filter((m) => m.c === "marechal").length) },
    ]);
    const agesEtoile = ms.filter((m) => m.pal["12"] && m.nai).map((m) => m.pal["12"] - m.nai);
    const duree = ms.filter((m) => m.pal["12"] && m.pal["6"] && m.pal["12"] >= m.pal["6"]).map((m) => m.pal["12"] - m.pal["6"]);
    tuile(c, "Âge de la première étoile (médiane)", agesEtoile.length ? `${fmt.format(mediane(agesEtoile))} ans` : "–", [
      { texte: `général de brigade, sur ${pluriel(agesEtoile.length, "militaire")}` },
      ...(duree.length ? [{ texte: "de sous-lieutenant à général en", fort: `${fmt.format(mediane(duree))} ans` }] : []),
    ]);
    const vet = gen.filter((m) => m.anc.length);
    tuile(c, "Vétérans d'avant 1792", pct(vet.length, gen.length), [{ texte: `${vet.length} généraux sur ${gen.length} avaient combattu avant la Révolution` }]);
    const morts = ms.filter((m) => m.dec && m.nai).map((m) => m.dec - m.nai);
    tuile(c, "Âge au décès (moyenne)", morts.length ? `${fmt.format(somme(morts) / morts.length)} ans` : "–", [
      { texte: "morts au combat ou de leurs blessures", fort: fmt.format(ms.filter((m) => m.td === "combat").length) },
      { texte: "encore vivants en 1830", fort: fmt.format(ms.filter((m) => m.dec && m.dec >= 1830).length) },
    ]);
    const titres = ms.filter((m) => Object.keys(m.ti).length);
    tuile(c, "Titrés", fmt.format(titres.length), [
      ...D.titres.map((t) => ({ texte: capitale(t) + "s", n: ms.filter((m) => m.ti[t]).length }))
        .filter((t) => t.n).map((t) => ({ texte: t.texte, fort: fmt.format(t.n) })),
      { texte: "pairs de France après 1814", fort: fmt.format(ms.filter((m) => m.pair).length) },
    ]);
  }

  // ------------------------------------------------------------------ carrières

  function dessinerAvancement(ms) {
    const groupes = etat.comparer === "marechaux"
      ? [{ nom: "Maréchaux", f: (m) => m.c === "marechal" }, { nom: "Autres militaires", f: (m) => m.c !== "marechal" }]
      : [{ nom: "Officiers d'Ancien Régime (1er grade d'officier avant 1789)", f: (m) => premier(m) < 1789 },
         { nom: "Officiers de la Révolution (à partir de 1789)", f: (m) => premier(m) >= 1789 }];
    const series = groupes.map((g, i) => ({ cle: i, nom: g.nom, couleur: i ? "var(--serie-adversaires)" : "var(--serie-france)", f: g.f }));
    S.legende(document.getElementById("legende-avancement"), series);
    const xs = D.paliers.map(([seuil, nom]) => ({ cle: String(seuil), libelle: nom }));
    S.colonnes(document.getElementById("avancement"), xs, series, (x, s) => {
      const lot = ms.filter((m) => s.f(m) && m.pal[x.cle] && m.nai).map((m) => ({ m, age: m.pal[x.cle] - m.nai }))
        .filter((o) => o.age >= 10 && o.age <= 90);
      if (lot.length < 3) return null;
      const ages = lot.map((o) => o.age), v = mediane(ages);
      const jeunes = [...lot].sort((a, b) => a.age - b.age);
      return { v, info: [
        { classe: "ib-valeur", texte: `${fmt1.format(v)} ans (médiane)` },
        { classe: "ib-titre", texte: `${x.libelle} · ${s.nom}`, cle: s.couleur },
        { classe: "ib-detail", texte: `${pluriel(lot.length, "militaire")} ; moitié centrale : ${fmt.format(quantile(ages, 0.25))} à ${fmt.format(quantile(ages, 0.75))} ans` },
        { classe: "ib-detail", texte: "Les plus jeunes :" },
        ...listeNoms(jeunes.map((o) => `${o.m.n} : ${o.age} ans (${o.m.pal[x.cle]})`), 5),
      ] };
    }, { aria: "Âge médian à la première nomination à chaque grade", suffixe: " ans", entier: true });
  }
  // Année du premier grade d'officier connu (sous-lieutenant, sinon le premier palier atteint)
  function premier(m) {
    const annees = Object.values(m.pal);
    return m.pal["6"] || (annees.length ? Math.min(...annees) : NaN);
  }

  function dessinerAgesGeneraux(ms) {
    const parAnnee = {};
    ms.filter((m) => GENERAL(m) && m.nai).forEach((m) => {
      new Set(bataillesFiltre(m).map(([id]) => B(id)[2]).filter(Boolean)).forEach((a) => {
        if (a >= 1792 && a <= 1815) (parAnnee[a] ||= []).push({ m, age: a - m.nai });
      });
    });
    const points = Object.keys(parAnnee).map(Number).sort().filter((a) => parAnnee[a].length >= 3).map((a) => {
      const lot = parAnnee[a].sort((p, q) => p.age - q.age), ages = lot.map((o) => o.age);
      return { x: a, med: mediane(ages), bas: quantile(ages, 0.25), haut: quantile(ages, 0.75), info: [
        { classe: "ib-valeur", texte: `${fmt1.format(mediane(ages))} ans (médiane)` },
        { classe: "ib-titre", texte: `${a} · ${pluriel(lot.length, "général", "généraux")} au combat` },
        { classe: "ib-detail", texte: `Moitié centrale : ${fmt.format(quantile(ages, 0.25))} à ${fmt.format(quantile(ages, 0.75))} ans` },
        { classe: "ib-detail", texte: `Plus jeune : ${lot[0].m.n} (${lot[0].age} ans)` },
        { classe: "ib-detail", texte: `Plus âgé : ${lot[lot.length - 1].m.n} (${lot[lot.length - 1].age} ans)` },
      ] };
    });
    S.courbe(document.getElementById("ages-generaux"), points, { aria: "Âge médian des généraux au combat par année", suffixe: " ans" });
  }

  function dessinerPlusCapes(ms) {
    const cmd = { nom: "Comme commandant", couleur: "var(--serie-france)" }, part = { nom: "Comme participant", couleur: RAMPE[0] };
    S.legende(document.getElementById("legende-capes"), [cmd, part]);
    const lignes = ms.map((m) => ({ m, bs: bataillesFiltre(m) })).filter((o) => o.bs.length)
      .sort((a, b) => b.bs.length - a.bs.length || a.m.n.localeCompare(b.m.n)).slice(0, 20)
      .map(({ m, bs }) => {
        const annees = bs.map(([id]) => B(id)[2]).filter(Boolean);
        const a0 = Math.min(...annees), a1 = Math.max(...annees);
        const nc = bs.filter((x) => x[1] === "c").length;
        const noms = [...bs].sort((x, y) => (B(x[0])[2] || 0) - (B(y[0])[2] || 0)).map(([id, r]) => `${B(id)[2] || "?"} · ${nomCourt(B(id)[0])}${r === "c" ? " (commandant)" : ""}`);
        const info = [{ classe: "ib-valeur", texte: pluriel(bs.length, "bataille") }, { classe: "ib-titre", texte: m.n }, ...listeNoms(noms, 14)];
        return { nom: m.n, url: m.u, sous: annees.length ? `${a0}–${a1}` : "", texte: `${bs.length}`,
          segments: [{ v: nc, couleur: cmd.couleur, info }, { v: bs.length - nc, couleur: part.couleur, info }] };
      });
    S.barres(document.getElementById("plus-capes"), lignes, { aria: "Militaires ayant pris part au plus de batailles", entier: true, droite: 50 });
  }

  function dessinerVeterans(ms) {
    const gen = ms.filter((m) => GENERAL(m) && m.anc.length);
    const parGuerre = {};
    gen.forEach((m) => m.anc.forEach((g) => (parGuerre[g] ||= []).push(m)));
    const lignes = Object.entries(parGuerre).sort((a, b) => b[1].length - a[1].length).slice(0, 15).map(([g, lot]) => ({
      nom: g, texte: `${lot.length}`,
      segments: [{ v: lot.length, couleur: "var(--serie-france)", info: [
        { classe: "ib-valeur", texte: pluriel(lot.length, "général", "généraux") },
        { classe: "ib-titre", texte: g }, ...listeNoms(lot.map((m) => m.n)),
      ] }],
    }));
    S.barres(document.getElementById("veterans"), lignes, { aria: "Généraux vétérans par guerre d'avant 1792", entier: true, droite: 40, gaucheMax: 320 });
  }

  // ------------------------------------------------------------------ commandement

  // Commandants de chaque bataille : {id: [{m, cote}]}
  const commandants = {};
  D.militaires.forEach((m) => m.b.forEach(([id, r, cote]) => { if (r === "c") (commandants[id] ||= []).push({ m, cote }); }));

  function dessinerCommandants(ms) {
    const camp = Number(etat.camp);
    S.legende(document.getElementById("legende-commandants"), ISSUES);
    const lignes = ms.map((m) => {
      const bs = bataillesFiltre(m).filter(([, r, cote]) => r === "c" && cote === camp);
      // Issue vue du camp du commandant
      const issues = bs.map(([id]) => ({ id, issue: camp === 1 ? B(id)[4] : INVERSE[B(id)[4]] }));
      return { m, issues };
    }).filter((o) => o.issues.length >= 3)
      .sort((a, b) => b.issues.length - a.issues.length || a.m.n.localeCompare(b.m.n)).slice(0, 25)
      .map(({ m, issues }) => {
        const n = (k) => issues.filter((i) => i.issue === k).length;
        return { nom: m.n, url: m.u, texte: `${n("victoire")} V · ${n("defaite")} D`,
          segments: ISSUES.map((iss) => ({ v: n(iss.cle), couleur: iss.couleur, aria: `${iss.nom} ${n(iss.cle)}`, info: [
            { classe: "ib-valeur", texte: `${n(iss.cle)} sur ${issues.length}` },
            { classe: "ib-titre", texte: `${m.n} · ${iss.nom.toLowerCase()}`, cle: iss.couleur },
            ...listeNoms(issues.filter((i) => i.issue === iss.cle).map((i) => `${B(i.id)[2] || "?"} · ${nomCourt(B(i.id)[0])}`), 12),
          ] })) };
      });
    S.barres(document.getElementById("bilan-commandants"), lignes, { aria: "Bilan des commandants", entier: true, droite: 100 });
  }

  function dessinerAdversaires(ms) {
    const ids = new Set(ms.flatMap((m) => bataillesFiltre(m).map(([id]) => id)));
    const paires = {};
    ids.forEach((id) => {
      const c = commandants[id] || [];
      c.filter((x) => x.cote === 1).forEach((f) => c.filter((x) => x.cote === 0).forEach((a) => {
        const cle = `${f.m.i}-${a.m.i}`;
        (paires[cle] ||= { f: f.m, a: a.m, bs: [] }).bs.push(id);
      }));
    });
    const lignes = Object.values(paires).filter((p) => p.bs.length >= 2)
      .sort((x, y) => y.bs.length - x.bs.length || x.f.n.localeCompare(y.f.n)).slice(0, 15).map((p) => {
        const v = p.bs.filter((id) => B(id)[4] === "victoire").length, d = p.bs.filter((id) => B(id)[4] === "defaite").length;
        return { nom: `${p.f.n} – ${p.a.n}`, texte: `${p.bs.length} (${v} V · ${d} D)`,
          segments: [{ v: p.bs.length, couleur: "var(--serie-france)", info: [
            { classe: "ib-valeur", texte: pluriel(p.bs.length, "bataille") },
            { classe: "ib-titre", texte: `${p.f.n} contre ${p.a.n}` },
            ...listeNoms(p.bs.sort((x, y) => (B(x)[2] || 0) - (B(y)[2] || 0))
              .map((id) => `${B(id)[2] || "?"} · ${nomCourt(B(id)[0])} : ${{ victoire: "victoire française", defaite: "défaite française", indecise: "indécise", inconnue: "issue non renseignée" }[B(id)[4]]}`), 12),
          ] }] };
      });
    S.barres(document.getElementById("adversaires"), lignes, { aria: "Paires de commandants adverses les plus fréquentes", entier: true, droite: 110, gaucheMax: 360 });
  }

  // ------------------------------------------------------------------ origines

  function barresComptes(conteneur, groupes, aria, max = 20) {
    const lignes = Object.entries(groupes).sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0])).slice(0, max)
      .map(([nom, lot]) => ({ nom, texte: `${lot.length}`, segments: [{ v: lot.length, couleur: "var(--serie-france)", info: [
        { classe: "ib-valeur", texte: pluriel(lot.length, "militaire") }, { classe: "ib-titre", texte: nom }, ...listeNoms(lot.map((m) => m.n)),
      ] }] }));
    S.barres(conteneur, lignes, { aria, entier: true, droite: 40 });
  }

  function dessinerOrigines(ms) {
    const nesFrance = ms.filter((m) => m.pays === "France");
    const avecDep = nesFrance.filter((m) => m.dep);
    const deps = {};
    avecDep.forEach((m) => (deps[m.dep] ||= []).push(m));
    document.getElementById("couverture-departements").textContent =
      `${avecDep.length} militaires nés en France dont le département est connu, sur ${nesFrance.length} (${pluriel(ms.filter((m) => m.pays).length, "lieu")} de naissance connus en tout).`;
    barresComptes(document.getElementById("departements"), deps, "Militaires par département de naissance");
    const etrangers = {};
    ms.filter((m) => m.fr && m.pays && m.pays !== "France").forEach((m) => (etrangers[m.pays] ||= []).push(m));
    barresComptes(document.getElementById("etrangers"), etrangers, "Militaires du camp français nés hors de France", 15);
  }

  // ------------------------------------------------------------------ destins

  function dessinerMortalite(ms) {
    const guerres = D.guerres.filter((g) => etat.guerre === "" || String(g.id) === etat.guerre);
    const lignes = guerres.map((g) => {
      const annees = Object.values(D.batailles).filter((b) => b[3] === g.id && b[2]).map((b) => b[2]);
      if (!annees.length) return null;
      const a0 = Math.min(...annees), a1 = Math.max(...annees);
      const gen = ms.filter((m) => GENERAL(m) && m.b.some(([id]) => B(id)[3] === g.id));
      const tues = gen.filter((m) => m.td === "combat" && m.dec >= a0 && m.dec <= a1 + 1);
      if (!gen.length) return null;
      const p = (100 * tues.length) / gen.length;
      return { nom: g.nom, sous: `${a0}–${a1} · ${pluriel(gen.length, "général", "généraux")}`, texte: `${tues.length} (${fmt.format(p)} %)`,
        segments: [{ v: p, couleur: "var(--serie-adversaires)", aria: `${fmt.format(p)} %`, info: [
          { classe: "ib-valeur", texte: `${tues.length} sur ${gen.length} (${fmt1.format(p)} %)` },
          { classe: "ib-titre", texte: `${g.nom} : généraux tués` },
          ...listeNoms(tues.map((m) => `${m.n} († ${m.dec})`)),
        ] }] };
    }).filter(Boolean);
    S.barres(document.getElementById("mortalite-guerres"), lignes, { aria: "Part des généraux tués par guerre", suffixe: " %", droite: 90, gaucheMax: 300 });
  }

  function dessinerDecesPeriodes(ms) {
    const series = [
      { cle: "violente", nom: "Mort violente (combat, exécution, assassinat, duel, suicide)", couleur: "var(--serie-adversaires)", f: (m) => VIOLENTES.includes(m.td) },
      { cle: "naturelle", nom: "Maladie, mort naturelle ou accident", couleur: "var(--serie-france)", f: (m) => m.td === "naturelle" || m.td === "accident" },
      { cle: "inconnu", nom: "Cause non déterminée", couleur: "var(--issue-indecise)", f: (m) => !m.td || m.td === "inconnu" },
    ];
    S.legende(document.getElementById("legende-deces"), series);
    const morts = ms.filter((m) => m.dec && m.dec >= 1750 && m.dec < 1900);
    if (!morts.length) { S.vide(document.getElementById("deces-periodes")); return; }
    const p0 = Math.floor(Math.min(...morts.map((m) => m.dec)) / 5) * 5, p1 = Math.floor(Math.max(...morts.map((m) => m.dec)) / 5) * 5;
    const xs = [];
    for (let p = p0; p <= p1; p += 5) xs.push({ cle: p, libelle: String(p) });
    S.colonnes(document.getElementById("deces-periodes"), xs, series, (x, s) => {
      const lot = morts.filter((m) => m.dec >= x.cle && m.dec < x.cle + 5 && s.f(m));
      return lot.length ? { v: lot.length, info: [
        { classe: "ib-valeur", texte: pluriel(lot.length, "militaire") },
        { classe: "ib-titre", texte: `${s.nom} · ${x.cle}-${x.cle + 4}`, cle: s.couleur },
        ...listeNoms(lot.map((m) => `${m.n} († ${m.dec})`)),
      ] } : null;
    }, { empile: true, entier: true, totaux: true, aria: "Militaires par période de décès" });
  }

  function dessinerFamilles(ms) {
    const c = document.getElementById("familles");
    c.replaceChildren();
    const parFamille = {};
    D.militaires.filter((m) => m.fam).forEach((m) => (parFamille[m.fam] ||= []).push(m));
    const garder = new Set(ms.map((m) => m.i));
    const familles = Object.values(parFamille).filter((f) => f.length >= 2 && f.some((m) => garder.has(m.i)))
      .sort((a, b) => b.length - a.length || a[0].n.localeCompare(b[0].n));
    if (!familles.length) { S.vide(c); return; }
    html("p", "sous", `${pluriel(familles.length, "famille")}, ${pluriel(somme(familles.map((f) => f.length)), "militaire")}.`, c);
    const ul = html("ul", "", undefined, c);
    familles.forEach((f) => {
      const li = html("li", "", undefined, ul);
      html("b", "", `${f.length} · `, li);
      f.sort((a, b) => (a.nai || 0) - (b.nai || 0)).forEach((m, i) => {
        if (i) li.append(", ");
        const a = html("a", garder.has(m.i) ? "" : "hors-filtre", m.n, li);
        a.href = m.u;
        if (m.nai) { li.append(" "); html("small", "", `(${m.nai})`, li); }
      });
    });
  }

  // ------------------------------------------------------------------ titres et distinctions

  function colonnesAnnees(conteneur, legende, ms, cles, libelles, couleurs, lire, aria) {
    const series = cles.map((k, i) => ({ cle: k, nom: libelles[i], couleur: couleurs[i] }));
    S.legende(legende, series);
    const evts = ms.flatMap((m) => cles.filter((k) => lire(m)[k]).map((k) => ({ m, k, a: lire(m)[k] }))).filter((e) => e.a >= 1790 && e.a <= 1840);
    if (!evts.length) { S.vide(conteneur); return; }
    const a0 = Math.min(...evts.map((e) => e.a)), a1 = Math.max(...evts.map((e) => e.a));
    const xs = Array.from({ length: a1 - a0 + 1 }, (_, i) => ({ cle: a0 + i, libelle: String(a0 + i) }));
    S.colonnes(conteneur, xs, series, (x, s) => {
      const lot = evts.filter((e) => e.a === x.cle && e.k === s.cle);
      return lot.length ? { v: lot.length, info: [
        { classe: "ib-valeur", texte: pluriel(lot.length, "militaire") },
        { classe: "ib-titre", texte: `${s.nom} · ${x.cle}`, cle: s.couleur },
        ...listeNoms(lot.map((e) => e.m.n)),
      ] } : null;
    }, { empile: true, entier: true, totaux: true, aria });
  }

  function dessinerTitres(ms) {
    colonnesAnnees(document.getElementById("titres"), document.getElementById("legende-titres"), ms,
      D.titres, D.titres.map(capitale), CATEGORIES, (m) => m.ti, "Titres de noblesse par année");
    colonnesAnnees(document.getElementById("legion"), document.getElementById("legende-legion"), ms,
      D.legion.map((_, i) => String(i)), D.legion, RAMPE, (m) => m.lh, "Légion d'honneur par année et par grade");
  }

  // ------------------------------------------------------------------ ensemble

  function toutDessiner() {
    const ms = D.militaires.filter(dansGuerre);
    dessinerTuiles(ms);
    dessinerAvancement(ms);
    dessinerAgesGeneraux(ms);
    dessinerPlusCapes(ms);
    dessinerVeterans(ms);
    dessinerCommandants(ms);
    dessinerAdversaires(ms);
    dessinerOrigines(ms);
    dessinerMortalite(ms);
    dessinerDecesPeriodes(ms);
    dessinerFamilles(ms);
    dessinerTitres(ms);
  }

  const select = document.querySelector("#filtre-stats select");
  if (select) {
    select.value = etat.guerre;
    if (select.value !== etat.guerre) { etat.guerre = ""; select.value = ""; }
    select.addEventListener("change", () => changerGuerre(select.value));
  }
  document.getElementById("filtre-stats")?.addEventListener("submit", (e) => { e.preventDefault(); changerGuerre(select.value); });
  document.getElementById("comparer-avancement")?.addEventListener("change", (e) => {
    etat.comparer = e.target.value; dessinerAvancement(D.militaires.filter(dansGuerre));
  });
  document.getElementById("camp-commandants")?.addEventListener("change", (e) => {
    etat.camp = e.target.value; dessinerCommandants(D.militaires.filter(dansGuerre));
  });
  toutDessiner();
  let attente;
  window.addEventListener("resize", () => { clearTimeout(attente); attente = setTimeout(toutDessiner, 150); });
})();
