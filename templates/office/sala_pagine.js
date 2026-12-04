// Sala controllo: filtro per periodo e per data, limite alle sessioni mostrate e pagine con avanti e indietro.
"use strict";

(function (root) {
  const PERIODI = [["", "Qualsiasi momento"], ["900", "Ultimi 15 minuti"], ["1800", "Ultima mezz'ora"],
    ["3600", "Ultima ora"], ["oggi", "Oggi"]];
  const PER_PAGINA = 12;
  const MASSIMO = 200; // sessioni mostrate in tutto: le più vecchie restano su disco ma non in elenco

  /** Mezzanotte di oggi (ora locale), in secondi. */
  function inizioGiornata(adesso) {
    const d = new Date(adesso * 1000);
    d.setHours(0, 0, 0, 0);
    return d.getTime() / 1000;
  }

  /** Tiene le sessioni dell'ultimo periodo scelto («900» secondi, «oggi») e, se c'è, di un giorno preciso (AAAA-MM-GG). */
  function filtraPeriodo(lista, { periodo = "", data = "" } = {}, adesso = Date.now() / 1000) {
    let out = lista;
    if (periodo === "oggi") out = out.filter((s) => s.last >= inizioGiornata(adesso));
    else if (Number(periodo) > 0) out = out.filter((s) => adesso - s.last <= Number(periodo));
    if (/^\d{4}-\d{2}-\d{2}$/.test(data)) {
      const [a, m, g] = data.split("-").map(Number);
      const inizio = new Date(a, m - 1, g).getTime() / 1000;
      out = out.filter((s) => s.last >= inizio && s.last < inizio + 86400);
    }
    return out;
  }

  /** Le prime `massimo` sessioni (la lista è già ordinata dalla più recente). */
  const limita = (lista, massimo = MASSIMO) => lista.slice(0, Math.max(1, Number(massimo) || MASSIMO));

  /** Una pagina di sessioni: numero da 1, sempre dentro i limiti. */
  function pagina(lista, numero = 1, perPagina = PER_PAGINA) {
    const pagine = Math.max(1, Math.ceil(lista.length / perPagina));
    const n = Math.min(Math.max(1, Math.floor(Number(numero)) || 1), pagine);
    return { voci: lista.slice((n - 1) * perPagina, n * perPagina), numero: n, pagine, totale: lista.length };
  }

  /** Periodo e giorno sono alternativi: scegliendo uno, l'altro si svuota. Si torna sempre alla pagina 1. */
  function scegli(stato, campo, valore) {
    const nuovo = { ...stato, [campo]: valore, numero: 1 };
    if (valore) nuovo[campo === "periodo" ? "data" : "periodo"] = "";
    return nuovo;
  }

  const api = { filtraPeriodo, limita, pagina, inizioGiornata, scegli, PERIODI, PER_PAGINA, MASSIMO };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const doc = root.document;
  const barra = doc.querySelector(".room-bar");
  if (!barra) return;
  const stato = { periodo: "", data: "", numero: 1 };

  const periodo = doc.createElement("select");
  periodo.setAttribute("aria-label", "Filtra per periodo");
  for (const [valore, nome] of PERIODI) periodo.add(new Option(nome, valore));
  const giorno = doc.createElement("input");
  giorno.type = "date";
  giorno.setAttribute("aria-label", "Filtra per giorno");
  const indietro = doc.createElement("button");
  indietro.type = "button";
  indietro.textContent = "‹ Indietro";
  const avanti = doc.createElement("button");
  avanti.type = "button";
  avanti.textContent = "Avanti ›";
  const numero = doc.createElement("span");
  numero.setAttribute("role", "status");
  const pagine = doc.createElement("span");
  pagine.className = "sala-pagine";
  pagine.append(indietro, numero, avanti);
  const etichetta = doc.createElement("span");
  etichetta.textContent = "Mostra:";
  const azzera = doc.createElement("button");
  azzera.type = "button";
  azzera.textContent = "Togli filtro ×";
  azzera.hidden = true;
  const gruppo = doc.createElement("div");
  gruppo.className = "sala-filtri";
  gruppo.append(etichetta, periodo, giorno, azzera, pagine);
  barra.after(gruppo);

  /** Periodo e giorno sono alternativi: scelto uno, l'altro sparisce finché non si toglie il filtro. */
  function mostra() {
    periodo.hidden = Boolean(stato.data);
    giorno.hidden = Boolean(stato.periodo);
    azzera.hidden = !(stato.periodo || stato.data);
  }

  const cambia = () => { if (typeof root.renderRoom === "function") root.renderRoom(); };
  periodo.addEventListener("change", () => { Object.assign(stato, scegli(stato, "periodo", periodo.value)); giorno.value = stato.data; mostra(); cambia(); });
  giorno.addEventListener("change", () => { Object.assign(stato, scegli(stato, "data", giorno.value)); periodo.value = stato.periodo; mostra(); cambia(); });
  azzera.addEventListener("click", () => {
    Object.assign(stato, scegli(scegli(stato, "periodo", ""), "data", ""));
    periodo.value = "";
    giorno.value = "";
    mostra();
    cambia();
  });
  indietro.addEventListener("click", () => { stato.numero -= 1; cambia(); });
  avanti.addEventListener("click", () => { stato.numero += 1; cambia(); });

  /** Dalla lista già filtrata e ordinata alle sole sessioni della pagina corrente. */
  api.applica = (lista) => {
    const scelte = limita(filtraPeriodo(lista, stato));
    const p = pagina(scelte, stato.numero);
    stato.numero = p.numero;
    numero.textContent = `Pagina ${p.numero} di ${p.pagine} · ${p.totale} sessioni`;
    indietro.disabled = p.numero <= 1;
    avanti.disabled = p.numero >= p.pagine;
    pagine.hidden = p.pagine <= 1;
    return p.voci;
  };
  root.SalaPagine = api;
})(typeof window !== "undefined" ? window : globalThis);
