(function () {
  "use strict";
  const OGNI_MS = 15000;
  const COLORI = { verde: "🟢", rosso: "🔴", "in corso": "🟡", nessuno: "⚪" };

  function riga(lista, testo, url) {
    const li = document.createElement("li");
    const a = document.createElement(url ? "a" : "span");
    a.textContent = testo;
    if (url && /^https:\/\//.test(url)) { a.href = url; a.rel = "noopener noreferrer"; }
    li.appendChild(a);
    lista.appendChild(li);
  }

  function riempi(id, voci, formato) {
    const lista = document.getElementById(id);
    lista.replaceChildren();
    if (!voci.length) { riga(lista, "Niente da mostrare."); return; }
    voci.forEach(function (v) { riga(lista, formato(v), v.url); });
  }

  function disegna(d) {
    document.getElementById("n-aperte").textContent = "(" + d.aperte.length + ")";
    riempi("aperte", d.aperte, function (p) {
      return "#" + p.numero + " " + p.titolo + (p.bozza ? " [bozza]" : "") + " · prove " + COLORI[p.ci] + " " + p.ci +
        " · Sonar " + COLORI[p.sonar] + " " + p.sonar;
    });
    riempi("chiuse", d.chiuse, function (p) {
      return (p.unita ? "✅ unita" : "✖ chiusa") + " #" + p.numero + " " + p.titolo;
    });
    riempi("esecuzioni", d.esecuzioni, function (r) {
      return (r.esito || r.stato || "?") + " · " + r.nome + " · " + r.ramo;
    });
    document.getElementById("stato").textContent = (d.repo || "repository non trovato") + " · aggiornato " +
      new Date(d.aggiornato * 1000).toLocaleTimeString("it-IT");
    document.getElementById("dot").className = "dot ok";
  }

  function carica() {
    fetch("/api/git", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(disegna)
      .catch(function () {
        document.getElementById("stato").textContent = "non riesco a leggere i dati, riprovo";
        document.getElementById("dot").className = "dot";
      });
  }

  carica();
  setInterval(carica, OGNI_MS);
})();
