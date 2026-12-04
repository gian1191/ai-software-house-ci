/* Tema ufficio — API window.AppTema */
(function () {
  const STORAGE_KEY = "app-tema";

  function leggi() {
    let valore = "auto";
    try {
      valore = localStorage.getItem(STORAGE_KEY) || "auto";
    } catch (_) {}
    if (valore !== "auto" && valore !== "chiaro" && valore !== "scuro") {
      valore = "auto";
    }
    return valore;
  }

  function imposta(valore) {
    if (valore !== "auto" && valore !== "chiaro" && valore !== "scuro") {
      valore = "auto";
    }
    try {
      if (valore === "auto") {
        delete document.documentElement.dataset.tema;
      } else {
        document.documentElement.dataset.tema = valore;
      }
      localStorage.setItem(STORAGE_KEY, valore);
    } catch (_) {}
  }

  window.AppTema = { leggi, imposta };
  AppTema.imposta(AppTema.leggi());
})();
