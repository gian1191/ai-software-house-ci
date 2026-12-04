/** Riquadro «Archivio»: che fine ha fatto ogni lavoro archiviato. Aggiornato ogni 60 secondi. */
(function () {
  "use strict";

  const SECTION_ID = "archivio-lavori";

  function section() {
    let box = document.getElementById(SECTION_ID);
    if (!box) {
      box = document.createElement("details");
      box.id = SECTION_ID;
      const main = document.querySelector("main");
      (main || document.body).append(box);
    }
    return box;
  }

  function render(rows) {
    const title = document.createElement("summary");
    title.textContent = `Archivio (${rows.length})`;
    const list = document.createElement("ul");
    for (const row of rows) {
      const item = document.createElement("li");
      item.textContent = `${row.ordine}: ${row.destino} (${row.perche})`;
      list.append(item);
    }
    section().replaceChildren(title, list);
  }

  async function load() {
    try {
      const response = await fetch("/api/archivio", { cache: "no-store" });
      if (response.ok) render(await response.json());
    } catch (_err) {
      // si riprova al giro successivo
    }
  }

  load();
  setInterval(load, 60000);
})();
