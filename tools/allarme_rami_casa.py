"""Il campanello dei due rami principali, suonato dalla casa a ogni giro: gratis, senza GitHub Actions.

A ogni giro della pulizia (tools/pulizia_tutta.py) guarda `main` e `sviluppo` su GitHub e legge i commit nuovi
dall'ultimo visto. Per ognuno chiede a GitHub le richieste che lo contengono (`commits/<sha>/pulls`) e tace solo se:
- una richiesta unita proprio in quel ramo lo contiene;
- è un commit della promozione già riconosciuto (in `main` «Promozione da sviluppo …» con un solo genitore, in
  `sviluppo` «Unisce main in sviluppo …» con due genitori);
- sta in `sviluppo` ma è già in `main` (ci è arrivato con la promozione, e `main` ha il suo controllo).
Suona anche se il ramo è tornato indietro (push forzato) o è sparito. Nel dubbio suona: GitHub che non risponde, una
risposta strana, un commit che non si legge. Ogni avviso suona una volta sola: le chiavi già dette si ricordano.

La memoria (ultimo commit visto e avvisi già dati) sta in un file della casa, mai nella repo:
`~/.house-notify/allarme-rami.json`. L'avviso parte con la stessa notifica delle promozioni (tools.notifica_esito)
e non contiene segreti: solo ramo, commit, autore e titolo. Arriva già nel formato semplice («Serve te: …» in cima,
«Tu: …» in fondo), così tools/telegram_testi.py non lo riscrive come una buona notizia. Dove non c'è il Mac
(Oracle, cloud) arriva solo su Telegram: ci pensa tools/notifica_mac.py.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from tools import notifica_esito, workspace

RAMI = ("main", "sviluppo")
MEMORIA = Path.home() / ".house-notify" / "allarme-rami.json"
SICURI = ("commit", "indietro")  # inizio delle chiavi degli avvisi certi; gli altri sono dubbi o rami spariti
FARE_SICURO = "Tu: guarda se è voluto"
FARE_DUBBIO = "Tu: guarda su GitHub se è tutto a posto"
PROMOZIONE_MAIN = ("Promozione da sviluppo", "Promozione sviluppo")  # come tools/promozione_giro.PROMOZIONI
PROMOZIONE_SVILUPPO = "Unisce main in sviluppo"
TETTO_COMMIT = 200  # oltre, un avviso solo: «troppi commit nuovi, guarda tu»
TETTO_CHIAVI = 500  # avvisi già dati che si ricordano
TETTO_RIGHE = 10  # avvisi scritti in una notifica: se è troppo lunga perde l'ultima riga («Tu: …»)
_PAROLE_AVVISO = re.compile(r"(tu|esito)\s*:", re.IGNORECASE)
_TAGLIO = re.compile(r"(with) (title)", re.IGNORECASE)  # dove notifica_cliccabile.voce separa il testo dal titolo
_SHA = re.compile(r"^[0-9a-f]{40}$")
_REPO = re.compile(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$")


def _comando(esegui, argomenti: list[str], cwd: Path, ambiente: dict[str, str] | None = None) -> tuple[int, str]:
    """(codice, uscita) di un comando; un programma che manca o non torna vale come errore (codice 1)."""
    try:
        r = esegui(argomenti, cwd=str(cwd), capture_output=True, text=True, timeout=120, check=False, env=ambiente)
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return r.returncode, r.stdout or ""


def _git(esegui, cwd: Path, *argomenti: str) -> tuple[int, str]:
    """Come _comando, per git: con le difese della casa (G38: niente ganci, niente chiavi della casa).

    Comando e ambiente li dà workspace.git_sicuro, come fa workspace.lancia_git; chi lancia resta `esegui`."""
    comando, ambiente = workspace.git_sicuro(*argomenti)
    return _comando(esegui, comando, cwd, ambiente)


def repo_di(cwd: Path, esegui=subprocess.run) -> str | None:
    """«proprietario/nome» del progetto su GitHub, letto dall'indirizzo di origin; None se non si capisce."""
    _codice, uscita = _git(esegui, cwd, "remote", "get-url", "origin")
    trovato = _REPO.search(uscita.strip())
    return trovato.group(1) if trovato else None


def basi_unite(repo: str | None, sha: str, cwd: Path, esegui=subprocess.run) -> list[str] | None:
    """I rami in cui è stata unita una richiesta che contiene `sha`; None nel dubbio (rete, risposta strana)."""
    if not repo:
        return None
    codice, uscita = _comando(esegui, ["gh", "api", f"repos/{repo}/commits/{sha}/pulls"], cwd)
    if codice != 0:
        return None
    try:
        dati = json.loads(uscita)
    except ValueError:
        return None
    if not isinstance(dati, list) or not all(isinstance(r, dict) and isinstance(r.get("base"), dict) for r in dati):
        return None
    return [str(r["base"].get("ref")) for r in dati if r.get("merged_at")]


def _testa(cwd: Path, ramo: str, esegui) -> tuple[str, str | None]:
    """("ok", sha), ("sparito", None) o ("dubbio", None) per il ramo su GitHub."""
    codice, uscita = _git(esegui, cwd, "ls-remote", "--heads", "origin", f"refs/heads/{ramo}")
    if codice != 0:
        return "dubbio", None
    for riga in uscita.splitlines():
        parti = riga.split()
        if len(parti) == 2 and parti[1] == f"refs/heads/{ramo}":
            return ("ok", parti[0]) if _SHA.match(parti[0]) else ("dubbio", None)
    return ("sparito", None) if not uscita.strip() else ("dubbio", None)


def _promozione(ramo: str, genitori: list[str], titolo: str) -> bool:
    if ramo == "main":
        return len(genitori) == 1 and titolo.startswith(PROMOZIONE_MAIN)
    return len(genitori) == 2 and titolo.startswith(PROMOZIONE_SVILUPPO)


def _innocuo(testo: str, massimo: int) -> str:
    """Titolo o autore di un commit, scritti da chiunque: qui non possono fingersi righe dell'avviso.

    Via le barre rovesciate (un «\\n» scritto in lettere diventa un a capo vero in telegram_testi), i caratteri che non
    si vedono, i due punti dopo «Tu» ed «Esito» (le parole con cui l'avviso dice com'è andata e cosa fare) e lo spazio
    dentro «with title», che taglierebbe la notifica a metà."""
    pulito = "".join(c if c.isprintable() and c != "\\" else " " for c in testo)
    return _TAGLIO.sub(r"\1-\2", _PAROLE_AVVISO.sub(r"\1", " ".join(pulito.split())))[:massimo]


def _giudica(cwd: Path, ramo: str, sha: str, repo: str | None, in_main: str | None, esegui) -> tuple[str, str] | None:
    """(chiave, testo dell'avviso) per un commit nuovo, None se tace."""
    dubbio = f"dubbio:{ramo}:{sha}"
    codice, uscita = _git(esegui, cwd, "log", "-1", "--format=%P%x1f%an%x1f%s", sha)
    parti = uscita.rstrip("\n").split("\x1f")
    if codice != 0 or len(parti) != 3:
        return dubbio, f"{ramo}: il commit {sha[:8]} non si legge, guarda tu se viene da una richiesta unita."
    genitori, autore, titolo = parti[0].split(), parti[1], parti[2]
    if _promozione(ramo, genitori, titolo):
        return None
    if in_main and _git(esegui, cwd, "merge-base", "--is-ancestor", sha, in_main)[0] == 0:
        return None
    basi = basi_unite(repo, sha, cwd, esegui)
    chi = f"commit {sha[:8]} di {_innocuo(autore, 40)} «{_innocuo(titolo, 80)}»"
    if basi is None:
        return dubbio, f"{ramo}: non ho potuto chiedere a GitHub se il {chi} viene da una richiesta unita: guarda tu."
    if ramo in basi:
        return None
    return f"commit:{ramo}:{sha}", f"{ramo}: il {chi} non viene da una richiesta unita in {ramo}."


def controlla_ramo(cwd: Path, ramo: str, visto: str | None, repo: str | None, in_main: str | None = None,
                   esegui=subprocess.run) -> tuple[str | None, list[tuple[str, str]]]:
    """(nuovo ultimo visto, [(chiave, testo dell'avviso)]) per un ramo; la chiave serve a non ripetere l'avviso."""
    stato, testa = _testa(cwd, ramo, esegui)
    if stato == "sparito":
        return visto, [(f"sparito:{ramo}:{visto}", f"Il ramo {ramo} non c'è più su GitHub.")]
    if stato == "dubbio" or testa is None:
        return visto, [(f"rete:{ramo}:{visto}", f"Non riesco a leggere {ramo} su GitHub: guarda tu se qualcuno ci ha scritto.")]
    if visto is None or testa == visto:
        return testa, []
    rifiuto = (f"rete:{ramo}:{testa}", f"Non riesco a scaricare {ramo} da GitHub: guarda tu il commit {testa[:8]}.")
    if _git(esegui, cwd, "fetch", "-q", "origin", f"+refs/heads/{ramo}:refs/remotes/origin/{ramo}")[0] != 0:
        return visto, [rifiuto]
    avvisi: list[tuple[str, str]] = []
    avanti = _git(esegui, cwd, "merge-base", "--is-ancestor", visto, testa)[0]
    if avanti == 1:
        avvisi.append((f"indietro:{ramo}:{visto}:{testa}",
                       f"Il ramo {ramo} è tornato indietro (push forzato): da {visto[:8]} a {testa[:8]}."))
    elif avanti != 0:
        return testa, [(f"confronto:{ramo}:{visto}:{testa}",
                        f"Non riesco a confrontare {ramo} con l'ultimo visto ({visto[:8]}): guarda tu.")]
    codice, uscita = _git(esegui, cwd, "rev-list", "--reverse", testa, "--not", visto)
    nuovi = uscita.split()
    if codice != 0 or not all(_SHA.match(sha) for sha in nuovi):
        return testa, avvisi + [(f"confronto:{ramo}:{visto}:{testa}", f"Non riesco a leggere i commit nuovi di {ramo}: guarda tu.")]
    if len(nuovi) > TETTO_COMMIT:
        return testa, avvisi + [(f"troppi:{ramo}:{visto}:{testa}",
                                 f"{ramo} ha {len(nuovi)} commit nuovi tutti insieme: troppi da controllare, guarda tu.")]
    for sha in nuovi:
        if avviso := _giudica(cwd, ramo, sha, repo, in_main, esegui):
            avvisi.append(avviso)
    return testa, avvisi


def leggi_memoria(percorso: Path) -> tuple[dict, bool]:
    """(memoria, rotta): un file che manca è una memoria vuota; uno illeggibile è vuoto e «rotto»."""
    try:
        dati = json.loads(Path(percorso).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, False
    except (OSError, ValueError):
        return {}, True
    if not isinstance(dati, dict) or not isinstance(dati.get("visti", {}), dict) \
            or not isinstance(dati.get("avvisati", []), list):
        return {}, True
    return dati, False


def scrivi_memoria(percorso: Path, dati: dict) -> None:
    percorso = Path(percorso)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = percorso.with_name(percorso.name + ".nuovo")
    provvisorio.write_text(json.dumps(dati, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(provvisorio, percorso)


def notifica(avvisi: list[tuple[str, str]]) -> tuple[str, str]:
    """(titolo, testo) di una notifica sola, già nel formato semplice: mai «Riuscito», mai «Tu: niente»."""
    sicuri = [chiave for chiave, _ in avvisi if chiave.startswith(SICURI)]
    toccati = {parte for chiave in sicuri or [c for c, _ in avvisi] for parte in chiave.split(":")[1:2]}
    rami = " e ".join(ramo for ramo in RAMI if ramo in toccati) or " e ".join(RAMI)
    righe = [testo for _, testo in avvisi[:TETTO_RIGHE]]
    if len(avvisi) > TETTO_RIGHE:
        righe.append(f"E altri {len(avvisi) - TETTO_RIGHE} avvisi: sono nel registro della pulizia.")
    titolo = f"Serve te: scrittura diretta su {rami}" if sicuri else f"Serve te: controlla {rami}"
    return titolo, "\n".join([*righe, FARE_SICURO if sicuri else FARE_DUBBIO])


def passo(cwd: Path, esegui=subprocess.run, avvisa=None, memoria: Path | None = None) -> list[str]:
    """Un giro del campanello: righe per il registro della pulizia. Gli avvisi nuovi partono in una notifica sola."""
    avvisa = avvisa or notifica_esito.manda
    percorso = Path(memoria or MEMORIA)
    dati, rotta = leggi_memoria(percorso)
    visti = {r: v for r, v in dati.get("visti", {}).items() if isinstance(v, str) and _SHA.match(v)}
    gia_detti = [str(k) for k in dati.get("avvisati", [])]
    righe: list[str] = []
    avvisi: list[tuple[str, str]] = []
    if rotta:
        avvisi.append(("memoria-rotta", "La memoria del campanello dei rami non si leggeva: riparto da adesso, guarda tu gli ultimi commit."))
    repo = repo_di(Path(cwd), esegui)
    for ramo in RAMI:
        primo = ramo not in visti
        nuovo, del_ramo = controlla_ramo(Path(cwd), ramo, visti.get(ramo), repo, visti.get("main") if ramo != "main" else None, esegui)
        if nuovo:
            visti[ramo] = nuovo
        if primo and nuovo:
            righe.append(f"Allarme rami: comincio a guardare {ramo} da {nuovo[:8]}.")
        avvisi += del_ramo
    nuovi = [(chiave, testo) for chiave, testo in avvisi if chiave not in gia_detti]
    gia_detti = (gia_detti + [chiave for chiave, _ in nuovi])[-TETTO_CHIAVI:]
    try:
        scrivi_memoria(percorso, {"visti": visti, "avvisati": gia_detti})
    except OSError as errore:
        righe.append(f"Allarme rami: non riesco a salvare la memoria ({type(errore).__name__}): gli avvisi potrebbero ripetersi.")
    if nuovi:
        avvisa(*notifica(nuovi))
        righe += [f"Allarme rami: {testo}" for _, testo in nuovi]
    return righe
