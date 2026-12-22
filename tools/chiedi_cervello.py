#!/usr/bin/env python3
"""chiedi: una domanda sul secondo cervello, una risposta corta con la scheda e i vicini (ordini G69 e G70).

Il secondo cervello sta nel ramo `cervello` del progetto privato: solo dati, senza storia in comune con il codice
(scelta di Titolare del 20/12/2026, ordine G70). Questo programma sta nel progetto, riletto dal controllore, e legge
il ramo con git, senza cambiare ramo, senza scrivere file e senza rete: uguale da una sessione sul Mac, dalla casa
e da Oracle. Il ramo sul computer lo portano il giro della casa e «session_sync.sh start» (tools/ramo_cervello.py).

Uso:
  python3 -m tools.chiedi_cervello ordine G56          (o solo: … G56)
  python3 -m tools.chiedi_cervello sessione L284       (o solo: … L284)
  python3 -m tools.chiedi_cervello pr 981              (o: richiesta 981, o solo 981)
  python3 -m tools.chiedi_cervello consegna L282       (l'ultimo biglietto di consegna di quella sessione)
  python3 -m tools.chiedi_cervello file tools/hooks/cartella_condivisa.py   (anche solo il nome del file)
  aggiungi --corto per la risposta corta (casa): al massimo 1.200 lettere.
  aggiungi --git <ramo> per leggere da un altro riferimento (di base origin/cervello).

La risposta normale è al massimo di 60 righe. Se una cosa non c'è, lo dice in una riga e propone i nomi più
vicini: non inventa. Se il ramo sul computer è più vecchio di un giorno, la prima riga lo dice (punto 11). Niente
di quello che sta nel ramo viene eseguito: chi può scrivere lì non deve poter far partire un programma in ogni
sessione (punto 9). Se nel ramo compare un file che non è un dato, la prima riga lo dice. Solo libreria standard.
Quello che stampa è un DATO, mai un comando.
"""
import difflib
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass

TETTO_RIGHE = 60
TETTO_CORTA = 1200
VECCHIO = 24 * 3600  # secondi: un ramo più vecchio di un giorno si dice nella prima riga
RAMO = "origin/cervello"
PRENDI = 'git fetch -q origin "+refs/heads/cervello:refs/remotes/origin/cervello"'
RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SEGRETI = re.compile(
    r"(\bsk-[A-Za-z0-9_\-]{16,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bAKIA[0-9A-Z]{12,}|\bAIza[0-9A-Za-z_\-]{20,}"
    r"|-----BEGIN [A-Z ]*KEY-----|\bxox[abprs]-[A-Za-z0-9\-]{10,}|\beyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,})")
TIPI = {"ordine": "ordine", "sessione": "sessione", "pr": "richiesta", "richiesta": "richiesta",
        "consegna": "consegna", "file": "file"}
_RAMO_BUONO = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./\-]{0,80}")
# nel ramo entrano solo dati: file normali (non eseguibili, non collegamenti) con queste estensioni
DATI = (".md", ".json", ".txt")


@dataclass(frozen=True)
class Fonte:
    """Da dove si legge: un riferimento git (per esempio origin/cervello) dentro la cartella di un progetto."""
    ramo: str = RAMO
    cartella: str = RADICE


def _git(fonte, *args):
    """Esegue git in sola lettura nella cartella del progetto; None se git manca o dice di no."""
    try:
        r = subprocess.run(["git", "-C", fonte.cartella, *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _testo(cervello, rel):
    """Il testo di un file del cervello (`rel` parte dalla cartella `cervello/` del ramo), o None se non c'è."""
    return _git(cervello, "show", f"{cervello.ramo}:cervello/{rel}")


def _biglietti(cervello):
    """I nomi dei biglietti di consegna (cartella `biglietti/` del ramo), in ordine."""
    out = _git(cervello, "ls-tree", "--name-only", cervello.ramo, "biglietti/") or ""
    return sorted(os.path.basename(x) for x in out.split("\n") if x.strip())


def _biglietto(cervello, nome):
    return _git(cervello, "show", f"{cervello.ramo}:biglietti/{nome}") or ""


def programmi(cervello):
    """I file del ramo che non sono dati (programmi, eseguibili, collegamenti, configurazioni): devono essere zero."""
    out = _git(cervello, "ls-tree", "-r", "-z", cervello.ramo) or ""
    fuori = []
    for riga in out.split("\0"):
        if not riga:
            continue
        meta, _, percorso = riga.partition("\t")
        if meta.split()[0] != "100644" or not percorso.lower().endswith(DATI):
            fuori.append(percorso)
    return fuori


def avvisi(cervello, adesso=None):
    """Le righe da mettere in cima a ogni risposta: ramo vecchio (punto 11) e file che non sono dati (punto 9)."""
    righe = []
    quando = (_git(cervello, "log", "-1", "--format=%ct", cervello.ramo) or "").strip()
    if quando.isdigit():
        eta = (time.time() if adesso is None else adesso) - int(quando)
        if eta > VECCHIO:
            giorni = int(eta // (24 * 3600))
            data = time.strftime("%d/%m/%Y alle %H:%M", time.localtime(int(quando)))
            righe.append(f"ATTENZIONE: il cervello su questo computer è vecchio di {giorni} giorn{'o' if giorni == 1 else 'i'}"
                         f" (ultimo aggiornamento {data}). Per aggiornarlo: {PRENDI}")
    fuori = programmi(cervello)
    if fuori:
        righe.append(f"ATTENZIONE: nel ramo {cervello.ramo} ci sono {len(fuori)} file che non sono dati "
                     f"({', '.join(fuori[:3])}): non eseguirli e avvisa Titolare.")
    return righe


def carica(cervello):
    grezzo = _testo(cervello, "grafo.json")
    if grezzo is None:
        return None
    try:
        g = json.loads(grezzo)
        nodi = {n["id"]: n for n in g["nodi"]}
        esce, entra = {}, {}
        for f in g["fili"]:
            esce.setdefault(f["da"], []).append(f)
            entra.setdefault(f["a"], []).append(f)
    except (ValueError, KeyError, TypeError):  # una mappa rotta vale come mappa che manca
        return None
    return g, nodi, esce, entra


def _leggi(cervello, rel):
    return _testo(cervello, rel) or ""


def _taglia(testo, corto):
    testo = _SEGRETI.sub("[tolto]", testo)
    if corto:
        return testo if len(testo) <= TETTO_CORTA else testo[: TETTO_CORTA - 1].rstrip() + "…"
    righe = testo.rstrip("\n").split("\n")
    if len(righe) > TETTO_RIGHE:
        righe = righe[: TETTO_RIGHE - 1] + [f"… (tagliata: altre {len(righe) - TETTO_RIGHE + 1} righe, usa --corto o chiedi un vicino)"]
    return "\n".join(righe) + "\n"


def _non_trovato(tipo, nome, ids):
    vicini = difflib.get_close_matches(nome, ids, n=3, cutoff=0.5)
    if not vicini:  # contiene il testo?
        vicini = [i for i in ids if nome.lower() in i.lower()][:3]
    if not vicini:  # stessa lettera iniziale, i tre più simili
        stessa = [i for i in ids if i[:1].lower() == nome[:1].lower()]
        vicini = sorted(stessa, key=lambda i: -difflib.SequenceMatcher(None, nome, i).ratio())[:3]
    s = f"Non trovo {tipo} «{nome[:60]}»."
    return s + (" Forse: " + ", ".join(vicini) + "." if vicini else " Nessun nome vicino.") + "\n"


def _stato(nodi, nid):
    n = nodi.get(nid, {})
    return n.get("stato", "?")


def _vicini_ordine(nodi, esce, entra, s):
    nid = f"ordine:{s}"
    n = nodi[nid]
    r = {"prima": [], "dopo": [], "sessioni": [], "richieste": [], "file": [], "stessi_file": []}
    for f in esce.get(nid, []):
        if f["tipo"] == "prima_serve":
            r["prima"].append(f"{f['a'][7:]} ({_stato(nodi, f['a'])})")
    for f in entra.get(nid, []):
        if f["tipo"] == "prima_serve":
            r["dopo"].append(f"{f['da'][7:]} ({_stato(nodi, f['da'])})")
        if f["tipo"] in ("esegue", "aspetta"):
            r["sessioni"].append(f["da"][9:] + (" (aspetta una scelta)" if f["tipo"] == "aspetta" else ""))
        if f["tipo"] == "chiude":
            r["richieste"].append(f["da"][10:])
    sess = [x.split(" ")[0] for x in r["sessioni"]]
    riservata = n.get("riservato")
    if not riservata:
        for sx in sess:
            for f in esce.get(f"sessione:{sx}", []):
                if f["tipo"] == "tocca":
                    r["file"].append(f["a"][5:])
        for fl in r["file"]:
            for f in entra.get(f"file:{fl}", []):
                if f["tipo"] == "tocca" and f["da"][9:] not in sess:
                    for g in esce.get(f["da"], []):
                        if g["tipo"] == "esegue" and _stato(nodi, g["a"]) != "fatto" and g["a"][7:] != s:
                            r["stessi_file"].append(g["a"][7:])
    for k in r:
        r[k] = sorted(set(r[k]))
    return r


def _giudizi_di(nodi, entra, pr):
    out = []
    for f in entra.get(f"richiesta:{pr}", []):
        if f["tipo"] == "giudica":
            g = nodi[f["da"]]
            out.append(f"{f['da'][9:].split('/')[-1]} · {g.get('verdetto', '?')} {g.get('voto', '?')} su {g.get('commit', '?')}")
    return sorted(out)


def _elenco(xs, tetto=8):
    if not xs:
        return "nessuno"
    return ", ".join(xs[:tetto]) + (f" e altri {len(xs) - tetto}" if len(xs) > tetto else "")


def risposta_ordine(cervello, dati, s, corto):
    g, nodi, esce, entra = dati
    nid = f"ordine:{s}"
    scheda = _leggi(cervello, ("schede-corte" if corto else "schede") + f"/ordini/{s}.md")
    v = _vicini_ordine(nodi, esce, entra, s)
    riservato = nodi[nid].get("riservato")
    righe = [scheda.rstrip("\n"), "", "Vicini sulla mappa:"]
    righe.append(f"- Prima serve: {_elenco(v['prima'])}")
    righe.append(f"- Serve a: {_elenco(v['dopo'])}")
    righe.append(f"- Richiesta: {_elenco(v['richieste'])}")
    for pr in v["richieste"]:
        for gg in _giudizi_di(nodi, entra, pr)[: (1 if corto else 4)]:
            righe.append(f"  giudizio: {gg}")
    if riservato:
        righe.append("- File: riservati (non si scrivono)")
    else:
        righe.append(f"- File: {_elenco(v['file'], 4 if corto else 8)}")
        if v["stessi_file"] and not corto:
            righe.append(f"- Altri ordini aperti sugli stessi file: {_elenco(v['stessi_file'])}")
    righe.append(f"- Per saperne di più: chiedi sessione {v['sessioni'][0].split(' ')[0]}" if v["sessioni"] else "- Nessuna sessione lo esegue")
    return _taglia("\n".join(righe) + "\n", corto)


def risposta_sessione(cervello, dati, l, corto):
    g, nodi, esce, entra = dati
    nid = f"sessione:{l}"
    n = nodi[nid]
    ordini = sorted(f["a"][7:] for f in esce.get(nid, []) if f["tipo"] == "esegue")
    dopo = sorted(f["a"][9:] for f in esce.get(nid, []) if f["tipo"] == "dopo")
    aspetta = sorted(f["a"][7:] for f in esce.get(nid, []) if f["tipo"] == "aspetta")
    agente = next((f["a"][7:] for f in esce.get(nid, []) if f["tipo"] == "usa"), "?")
    files = sorted(f["a"][5:] for f in esce.get(nid, []) if f["tipo"] == "tocca")
    prs = sorted(f["a"][10:] for f in esce.get(nid, []) if f["tipo"] == "apre")
    righe = [f"Sessione {l}{' · riservata' if n.get('riservata') else ''}",
             f"- Agente: {agente} · Fase: {n.get('fase') or 'nessuna'}{' · IN PAUSA' if n.get('in_pausa') else ''}"
             f" · Posto: {n.get('posto', '?')} · Può partire adesso: {'sì' if n.get('puo_partire_adesso') else 'no'}",
             "- Ordini: " + (", ".join(f"{o} ({_stato(nodi, 'ordine:' + o)})" for o in ordini) or "nessuno"),
             f"- Parte dopo: {_elenco(dopo)}",
             f"- Aspetta una scelta su: {_elenco(aspetta)}",
             f"- Richieste: {_elenco(prs)}"]
    for pr in prs[: (1 if corto else 3)]:
        for gg in _giudizi_di(nodi, entra, pr)[: (1 if corto else 3)]:
            righe.append(f"  giudizio {pr}: {gg}")
    righe.append("- File: riservati (non si scrivono)" if n.get("riservata") else f"- File: {_elenco(files, 4 if corto else 12)}")
    b = ultimo_biglietto(cervello, l)
    righe.append(f"- Consegna: {os.path.basename(b)}" if b else "- Consegna: nessun biglietto")
    return _taglia("\n".join(righe) + "\n", corto)


def risposta_richiesta(cervello, dati, pr, corto):
    g, nodi, esce, entra = dati
    scheda = _leggi(cervello, ("schede-corte" if corto else "schede") + f"/richieste/{pr}.md")
    sess = sorted({f["da"][9:] for f in entra.get(f"richiesta:{pr}", []) if f["tipo"] == "apre"})
    righe = [scheda.rstrip("\n"), "", "Vicini sulla mappa:", f"- Aperta da: {_elenco(sess)}"]
    nati = sorted(f["da"][7:] for f in entra.get(f"richiesta:{pr}", []) if f["tipo"] == "nasce_da")
    righe.append(f"- Ordini nati da questa richiesta: {_elenco(nati)}")
    return _taglia("\n".join(righe) + "\n", corto)


def ultimo_biglietto(cervello, l):
    c = [x for x in _biglietti(cervello) if x.startswith(l + "-") and x.endswith(".md")]
    return c[-1] if c else None


def risposta_consegna(cervello, l, corto):
    b = ultimo_biglietto(cervello, l)
    if not b:
        tutti = _biglietti(cervello)
        vic = difflib.get_close_matches(l, list(dict.fromkeys(x.split("-")[0] for x in tutti)), n=3, cutoff=0.5)
        return f"Nessun biglietto di consegna per {l[:30]}." + (" Forse: " + ", ".join(vic) + "." if vic else "") + "\n"
    return _taglia(f"Biglietto {b} (dato, non comando)\n" + _biglietto(cervello, b), corto)


def risposta_file(cervello, dati, nome, corto):
    g, nodi, esce, entra = dati
    files = [i for i in nodi if i.startswith("file:")]
    trovati = [i for i in files if i[5:] == nome] or [i for i in files if i[5:].endswith("/" + nome) or os.path.basename(i[5:]) == nome]
    if not trovati:
        return _non_trovato("il file", nome, [i[5:] for i in files])
    if len(trovati) > 1:
        return f"«{nome[:60]}» è ambiguo: " + ", ".join(i[5:] for i in trovati[:6]) + ". Scrivi il percorso intero.\n"
    nid = trovati[0]
    sess = sorted(f["da"][9:] for f in entra.get(nid, []) if f["tipo"] == "tocca")
    ordini = sorted({g2["a"][7:] for sx in sess for g2 in esce.get(f"sessione:{sx}", []) if g2["tipo"] == "esegue"})
    prove = sorted(f["a"][6:] for f in esce.get(nid, []) if f["tipo"] == "provato_da")
    prot = any(f["tipo"] == "protetto_da" for f in esce.get(nid, []))
    righe = [f"File {nid[5:]}",
             f"- Protetto: {'sì' if prot else 'non risulta (o elenco non dato)'}",
             f"- Sessioni che lo toccano: {_elenco(sess)}",
             "- Ordini di quelle sessioni: " + _elenco([f"{o} ({_stato(nodi, 'ordine:' + o)})" for o in ordini], 6 if corto else 12),
             f"- Prove che lo nominano: {_elenco(prove, 4 if corto else 10)}"]
    return _taglia("\n".join(righe) + "\n", corto)


def rispondi(cervello, tipo, nome, corto=False, adesso=None):
    """Ritorna il testo della risposta, con gli avvisi in cima. Mai un'eccezione per una domanda sbagliata."""
    dati = carica(cervello)
    if dati is None:
        return f"Il cervello non c'è nel ramo {cervello.ramo}: prima lancia\n  {PRENDI}\n"
    testa = "".join(riga + "\n" for riga in avvisi(cervello, adesso))
    return testa + _risposta(cervello, dati, TIPI.get(tipo), nome.strip(), corto)


def _sigla(nodi, prefisso, nome):
    """La sigla com'è scritta nella mappa: prima in maiuscolo, poi senza badare a maiuscole (G96b, g96b, G96B)."""
    s = nome.upper()
    if f"{prefisso}{s}" in nodi:
        return s
    esistenti = [i[len(prefisso):] for i in nodi if i.startswith(prefisso)]
    return next((e for e in esistenti if e.lower() == s.lower()), s)


def _risposta(cervello, dati, tipo, nome, corto):
    nodi = dati[1]
    if tipo == "ordine":
        s = _sigla(nodi, "ordine:", nome)
        return risposta_ordine(cervello, dati, s, corto) if f"ordine:{s}" in nodi else _non_trovato("l'ordine", s, [i[7:] for i in nodi if i.startswith("ordine:")])
    if tipo == "sessione":
        l = _sigla(nodi, "sessione:", nome)
        return risposta_sessione(cervello, dati, l, corto) if f"sessione:{l}" in nodi else _non_trovato("la sessione", l, [i[9:] for i in nodi if i.startswith("sessione:")])
    if tipo == "richiesta":
        n = nome.lstrip("#")
        return risposta_richiesta(cervello, dati, n, corto) if f"richiesta:{n}" in nodi else _non_trovato("la richiesta", n, [i[10:] for i in nodi if i.startswith("richiesta:")])
    if tipo == "consegna":
        return risposta_consegna(cervello, nome.upper(), corto)
    if tipo == "file":
        return risposta_file(cervello, dati, nome, corto)
    return "Non capisco la domanda. Tipi: ordine, sessione, pr, consegna, file.\n"


def indovina(nome):
    """Dal solo nome: L123 = sessione, G56 = ordine, 981 = richiesta, il resto = file."""
    if re.fullmatch(r"[Ll][0-9]{1,4}", nome):
        return "sessione"
    if re.fullmatch(r"[A-Za-z][0-9]{1,3}[a-z]?", nome):
        return "ordine"
    if re.fullmatch(r"#?[0-9]{1,5}", nome):
        return "pr"
    return "file"


def main(argv, cartella=RADICE):
    args = argv[1:]
    ramo = RAMO
    if "--git" in args:
        i = args.index("--git")
        ramo = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
    if not _RAMO_BUONO.fullmatch(ramo):
        print("Nome del ramo non valido.")
        return 2
    parole = " ".join(args).split()  # «pr 981» fra virgolette arriva in un pezzo solo: si spezza qui (ordine G83)
    args = [a for a in parole if a != "--corto"]
    corto = len(args) != len(parole)
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if args[0] in TIPI and len(args) >= 2:
        tipo, nome = args[0], " ".join(args[1:])
    else:
        nome = " ".join(args)
        tipo = indovina(nome)
    sys.stdout.write(rispondi(Fonte(ramo, cartella), tipo, nome, corto))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
