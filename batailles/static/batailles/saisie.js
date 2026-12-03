// Bouton « × » dans chaque zone de recherche (<input type="search">) : vide la saisie pour revenir à une zone vierge.
// Si le filtre avait déjà été envoyé au serveur (valeur présente au chargement de la page), le formulaire est
// renvoyé pour réafficher la liste complète ; sinon (filtres de la page Réseau, en JavaScript) l'événement « input »
// suffit. La touche Échap fait de même.
(function () {
  function vider(champ) {
    if (!champ.value) return;
    champ.value = "";
    champ.dispatchEvent(new Event("input", { bubbles: true }));
    champ.dispatchEvent(new Event("change", { bubbles: true }));
    champ.focus();
    if (champ.name && champ.defaultValue && champ.form) {
      champ.form.requestSubmit ? champ.form.requestSubmit() : champ.form.submit();
    }
  }

  document.querySelectorAll('input[type="search"]').forEach((champ) => {
    const boite = document.createElement("span");
    boite.className = "saisie-effacable";
    champ.parentNode.insertBefore(boite, champ);
    boite.appendChild(champ);
    const bouton = document.createElement("button");
    bouton.type = "button";
    bouton.className = "effacer-saisie";
    bouton.textContent = "×";
    bouton.title = "Effacer la saisie";
    bouton.setAttribute("aria-label", "Effacer la saisie");
    boite.appendChild(bouton);
    const maj = () => { bouton.hidden = !champ.value; };
    champ.addEventListener("input", maj);
    bouton.addEventListener("click", () => { vider(champ); maj(); });
    champ.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && champ.value) { e.preventDefault(); vider(champ); maj(); }
    });
    maj();
  });
})();
