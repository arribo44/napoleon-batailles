// Bouton « remonter en haut de la page » : visible dès qu'on a défilé d'un écran environ
(function () {
  const bouton = document.createElement("button");
  bouton.type = "button";
  bouton.className = "remonter";
  bouton.title = "Remonter en haut de la page";
  bouton.setAttribute("aria-label", "Remonter en haut de la page");
  bouton.innerHTML = '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M6 15l6-6 6 6" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  bouton.addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
  document.body.appendChild(bouton);
  const maj = () => bouton.classList.toggle("visible", window.scrollY > 400);
  window.addEventListener("scroll", maj, { passive: true });
  maj();
})();
