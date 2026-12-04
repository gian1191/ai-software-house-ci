/** Elenco richieste di unione (PR) aperte - aggiornato ogni 60 secondi */
(function () {
  "use strict";

  const SECTION_ID = "pr-aperte";
  const API_URL = "/api/pr-aperte";
  const INTERVAL_MS = 60000; // 60 secondi

  let timerId = null;

  function formatRelativeTime(date) {
    const now = Date.now();
    const diffMs = now - date.getTime();
    const diffSec = Math.floor(diffMs / 1000);
    const diffMin = Math.floor(diffSec / 60);
    const diffHour = Math.floor(diffMin / 60);
    const diffDay = Math.floor(diffHour / 24);

    if (diffSec < 60) return `${diffSec} secondi fa`;
    if (diffMin < 60) return `${diffMin} minuti fa`;
    if (diffHour < 24) return `${diffHour} ore fa`;
    return `${diffDay} giorni fa`;
  }

  function parseDate(dateString) {
    // Tenta di parsare vari formati di data ISO
    const date = new Date(dateString);
    if (isNaN(date.getTime())) {
      // Fallback: prova con formati comuni
      const alt = new Date(dateString.replace(" ", "T"));
      if (!isNaN(alt.getTime())) return alt;
      return new Date(); // fallback a ora attuale
    }
    return date;
  }

  function createPrElement(pr) {
    const li = document.createElement("li");
    li.className = "pr-item";

    const link = document.createElement("a");
    link.href = pr.url || "#";
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = `#${pr.numero} · ${pr.titolo}`;

    const time = document.createElement("time");
    time.className = "pr-time";
    time.dateTime = pr.data || "";
    time.textContent = pr.data ? formatRelativeTime(parseDate(pr.data)) : "";

    li.append(link, time);
    return li;
  }

  function renderList(data) {
    let section = document.getElementById(SECTION_ID);
    if (!section) {
      section = document.createElement("section");
      section.id = SECTION_ID;
      section.className = "pr-aperte";

      // Inserisci sotto il riepilogo se c'è, altrimenti sotto header.bar
      const summary = document.querySelector(".room-panel .room-bar");
      const headerBar = document.querySelector("header.bar");
      const reference = summary || headerBar;
      if (reference && reference.parentNode) {
        reference.parentNode.insertBefore(section, reference.nextSibling);
      } else {
        document.body.prepend(section);
      }
    }

    const h2 = document.createElement("h2");
    h2.textContent = "Richieste di unione aperte";
    section.replaceChildren();
    section.append(h2);

    if (!data || !Array.isArray(data.pr_aperte) || data.pr_aperte.length === 0) {
      const p = document.createElement("p");
      p.className = "empty";
      p.textContent = "Nessuna richiesta aperta";
      section.append(p);
      return;
    }

    const { pr_aperte, al_lavoro } = data;
    const totale = pr_aperte.length;

    const count = document.createElement("p");
    count.className = "pr-count";
    count.textContent = `${totale} aperte su GitHub${al_lavoro != null ? `, ${al_lavoro} al lavoro adesso` : ""}`;
    section.append(count);

    const ul = document.createElement("ul");
    ul.className = "pr-list";
    pr_aperte.forEach((pr) => {
      ul.append(createPrElement(pr));
    });
    section.append(ul);
  }

  function renderError() {
    let section = document.getElementById(SECTION_ID);
    if (!section) {
      section = document.createElement("section");
      section.id = SECTION_ID;
      section.className = "pr-aperte";

      const summary = document.querySelector(".room-panel .room-bar");
      const headerBar = document.querySelector("header.bar");
      const reference = summary || headerBar;
      if (reference && reference.parentNode) {
        reference.parentNode.insertBefore(section, reference.nextSibling);
      } else {
        document.body.prepend(section);
      }
    }

    const h2 = document.createElement("h2");
    h2.textContent = "Richieste di unione aperte";
    section.replaceChildren();
    section.append(h2);

    const p = document.createElement("p");
    p.className = "empty error";
    p.textContent = "Elenco non disponibile adesso";
    section.append(p);
  }

  async function fetchPrs() {
    try {
      const response = await fetch(API_URL, { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      renderList(data);
    } catch (_err) {
      // Nessun errore in console come richiesto
      renderError();
    }
  }

  function start() {
    fetchPrs();
    timerId = setInterval(fetchPrs, INTERVAL_MS);
  }

  function stop() {
    if (timerId) {
      clearInterval(timerId);
      timerId = null;
    }
  }

  // Avvio automatico quando il DOM è pronto
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }

  // Esponi per test o debug
  window.PrAperte = { start, stop, fetchPrs };
})();
