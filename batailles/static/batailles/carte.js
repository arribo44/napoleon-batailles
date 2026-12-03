// Cartes Leaflet. Chaque <div class="carte" data-points="ID"> lit ses points dans
// <script id="ID" type="application/json">.
//   data-itineraire="1" : batailles numérotées et reliées dans l'ordre chronologique
//   data-mode="vie"     : lieux de la vie d'un militaire (couleur par type, taille par mentions,
//                         case à cocher pour relier les lieux dans l'ordre de leur première date)
(function () {
  const COULEURS_VIE = { naissance: "#2e7d32", deces: "#222", residence: "#1f3a68", cite: "#8b1a1a", evenement: "#6a4ce2" };
  const LIBELLES_VIE = { naissance: "Naissance", deces: "Décès", residence: "Résidence", cite: "Cité dans l'article",
                         evenement: "Lieu d'une bataille citée" };

  function echapper(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function fondDeCarte(el) {
    const carte = L.map(el, { scrollWheelZoom: false });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: '&copy; contributeurs <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(carte);
    return carte;
  }

  function cadrer(carte, coords) {
    if (!coords.length) carte.setView([50, 10], 4);
    else if (coords.length === 1) carte.setView(coords[0], 9);
    else carte.fitBounds(coords, { padding: [40, 40], maxZoom: 9 });
  }

  function carteBatailles(el, points) {
    const carte = fondDeCarte(el);
    const itineraire = el.dataset.itineraire === "1";
    const coords = [];
    points.forEach((p, i) => {
      const ll = [p.lat, p.lon];
      coords.push(ll);
      // Couleur de la guerre (p.couleur), hachurée pour les guerres au-delà des 8 teintes (p.hachure)
      const style = p.couleur ? ` style="--c:${echapper(p.couleur)}"` : "";
      // Position approximative (lieu de la bataille, faute de coordonnées propres) : marqueur en pointillé
      const classe = "num" + (p.couleur ? " guerre" : "") + (p.hachure ? " hachure" : "") + (p.approx ? " approx" : "");
      const icone = L.divIcon({ className: "", html: `<div class="${classe}"${style}>${itineraire ? i + 1 : "⚔"}</div>`,
                                iconSize: [26, 26], iconAnchor: [13, 13], popupAnchor: [0, -13] });
      const details = [p.date, p.role, p.nb ? p.nb + " militaires" : ""].filter(Boolean).join(" · ");
      const guerre = (p.guerre ? `<br><small>${echapper(p.guerre)}</small>` : "")
        + (p.approx ? "<br><small><i>Position approximative : celle du lieu cité</i></small>" : "");
      L.marker(ll, { icon: icone }).addTo(carte)
        .bindPopup(`<a href="${echapper(p.url)}"><b>${echapper(p.nom)}</b></a>${guerre}<br>${echapper(details)}`);
    });
    // Légende des guerres présentes sur la carte (la couleur n'est jamais seule : le nom l'accompagne)
    if (el.dataset.legendeGuerres === "1") {
      const guerres = new Map();
      points.forEach((p) => { if (p.guerre && !guerres.has(p.guerre)) guerres.set(p.guerre, p); });
      if (guerres.size) {
        const legende = L.control({ position: "bottomleft" });
        legende.onAdd = () => {
          const d = L.DomUtil.create("div", "legende-carte");
          d.innerHTML = [...guerres.values()].map((p) =>
            `<span><i class="pastille${p.hachure ? " hachure" : ""}" style="--c:${echapper(p.couleur)}"></i>${echapper(p.guerre)}</span>`).join("")
            + (points.some((p) => p.approx) ? '<span><i class="pastille approx"></i>Position approximative</span>' : "");
          return d;
        };
        legende.addTo(carte);
      }
    }
    if (itineraire && coords.length > 1) {
      L.polyline(coords, { color: "#8b1a1a", weight: 2, dashArray: "6 6" }).addTo(carte);
    }
    cadrer(carte, coords);
  }

  function carteVie(el, points) {
    const carte = fondDeCarte(el);
    const coords = [];
    // Les lieux « forts » (naissance, décès, résidence) sont dessinés par-dessus les lieux cités
    const rang = (p) => (p.types.every((t) => t === "cite" || t === "evenement") ? 0 : 1);
    const marqueurs = {};
    [...points].sort((a, b) => rang(a) - rang(b)).forEach((p) => {
      const ll = [p.lat, p.lon];
      coords.push(ll);
      const principal = ["naissance", "deces", "residence", "cite", "evenement"].find((t) => p.types.includes(t)) || "cite";
      const rayon = ["cite", "evenement"].includes(principal) ? 4 + Math.min(10, 2 * p.mentions) : 9;
      const annees = p.annees.length ? "<br>Années : " + p.annees.join(", ") : "";
      const types = p.types.map((t) => LIBELLES_VIE[t]).join(", ") + (p.via ? ` (${p.via})` : "");
      const nom = p.url ? `<a href="${echapper(p.url)}" target="_blank" rel="noopener">${echapper(p.nom)}</a>` : echapper(p.nom);
      marqueurs[p.index] = L.circleMarker(ll, {
        radius: rayon, color: "#fff", weight: 1.5, fillColor: COULEURS_VIE[principal], fillOpacity: 0.85,
      }).addTo(carte).bindPopup(
        `<b>${nom}</b><br><small>${echapper(p.type_lieu)}</small><br>${echapper(types)}` +
        (p.mentions ? ` · ${p.mentions} mention${p.mentions > 1 ? "s" : ""}` : "") + annees);
    });
    cadrer(carte, coords);

    // Liste des lieux sous la carte : un clic centre la carte sur le lieu et ouvre sa bulle
    document.querySelectorAll("[data-carte-index]").forEach((bouton) => {
      bouton.addEventListener("click", () => {
        const m = marqueurs[bouton.dataset.carteIndex];
        if (!m) return;
        el.scrollIntoView({ behavior: "smooth", block: "center" });
        carte.setView(m.getLatLng(), Math.max(carte.getZoom(), 7));
        m.openPopup();
      });
    });

    // Légende + option « parcours »
    const legende = L.control({ position: "bottomleft" });
    legende.onAdd = () => {
      const d = L.DomUtil.create("div", "legende-carte");
      d.innerHTML = Object.entries(LIBELLES_VIE)
        .map(([t, lib]) => `<span><i style="background:${COULEURS_VIE[t]}"></i>${lib}</span>`).join("") +
        '<label><input type="checkbox"> Relier dans l\'ordre chronologique</label>';
      L.DomEvent.disableClickPropagation(d);
      let trace = null;
      d.querySelector("input").addEventListener("change", (ev) => {
        if (trace) { carte.removeLayer(trace); trace = null; }
        if (ev.target.checked) {
          const ordonnes = points.filter((p) => p.premiere_date).sort((a, b) => a.premiere_date.localeCompare(b.premiere_date));
          trace = L.polyline(ordonnes.map((p) => [p.lat, p.lon]), { color: "#1f3a68", weight: 2, opacity: 0.7, dashArray: "5 5" }).addTo(carte);
        }
      });
      return d;
    };
    legende.addTo(carte);
  }

  document.querySelectorAll(".carte[data-points]").forEach((el) => {
    const src = document.getElementById(el.dataset.points);
    if (!src) return;
    const points = JSON.parse(src.textContent);
    (el.dataset.mode === "vie" ? carteVie : carteBatailles)(el, points);
  });
})();
