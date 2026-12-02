// Les liens vers d'autres sites (Wikipédia, Wikidata, Commons, OpenStreetMap…) s'ouvrent dans un
// nouvel onglet, pour que le site reste ouvert ; les liens internes restent dans le même onglet.
// Fonctionne aussi pour les liens créés après coup (frise chronologique, bulles des cartes).
(function () {
  const estExterne = (a) => a.href && /^https?:/.test(a.href) && a.host !== window.location.host;

  function marquer(a) {
    if (!estExterne(a)) return;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    if (!a.title) a.title = "S'ouvre dans un nouvel onglet";
  }

  // Liens présents au chargement
  document.querySelectorAll("a[href]").forEach(marquer);
  // Liens ajoutés ensuite par les scripts (frise, cartes) : marqués dès leur apparition…
  new MutationObserver((mutations) => {
    mutations.forEach((m) => m.addedNodes.forEach((n) => {
      if (n.nodeType !== 1) return;
      if (n.matches("a[href]")) marquer(n);
      n.querySelectorAll("a[href]").forEach(marquer);
    }));
  }).observe(document.body, { childList: true, subtree: true });
  // … et, par sécurité, au moment du clic (délégation, phase de capture)
  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest("a[href]");
    if (a) marquer(a);
  }, true);
})();
