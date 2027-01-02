"""Il campanello dei due rami principali, suonato dalla casa a ogni giro: gratis, senza GitHub Actions.

A ogni giro della pulizia (tools/pulizia_tutta.py) guarda `main` e `sviluppo` su GitHub e legge i commit nuovi
dall'ultimo visto. Per ognuno chiede a GitHub le richieste che lo contengono (`commits/<sha>/pulls`) e tace solo se:
- una richiesta unita proprio in quel ramo lo contiene;
- è una promozione vera: il titolo dice quale, ma a decidere sono i file. In `main` devono essere quelli di produzione
  del commit di `sviluppo` promosso, e quel commit non può venire prima dell'ultimo già promosso; in `sviluppo`
  l'unione di `main` non deve cambiare nessun file. Con il sì obbligatorio (O53) in `main` serve anche la firma di Titolare;
- l'ha portato in `sviluppo` il portiere del progetto (O38): il titolo dice solo di controllare, a decidere è GitHub, che
  scrive da sé chi ha spinto ogni versione. Deve essere l'aiutante del portiere, e i file quelli del lavoro consegnato;
- sta in `sviluppo` ma è già in `main` (ci è arrivato con la promozione, e `main` ha il suo controllo).
Suona anche se il ramo è tornato indietro (push forzato) o è sparito. Nel dubbio suona: GitHub che non risponde, una
risposta strana, un commit che non si legge. Ogni fatto suona una volta; se succede di nuovo, suona di nuovo. Uno
stato che dura suona una volta: ramo sparito e copia che non si salva finché non passano, GitHub che non si legge
finché il ramo non si muove.

La memoria (ultimo commit visto, avvisi già dati e avvisi ancora da mandare) sta in un file della casa, mai nella
repo: `~/.house-notify/allarme-rami.json`. L'ultimo commit visto ha una copia nella cartella git della casa
(`refs/campanello/<ramo>`, mai spinta): se il file sparisce, si rovina o dice un'altra cosa, il campanello suona e
riparte dalla copia. Se la copia non si riesce a scrivere, il file se lo segna: resta indietro lei, e non è una
memoria toccata. Un avviso resta «da mandare» finché la notifica non dice che è partita.

L'avviso parte con la stessa notifica delle promozioni (tools.notifica_esito) e non contiene segreti: solo ramo,
commit, autore e titolo. Arriva già nel formato semplice («Serve te: …» in cima, «Tu: …» in fondo), così
tools/telegram_testi.py non lo riscrive come una buona notizia. Dove non c'è il Mac (Oracle, cloud) arriva solo su
Telegram: ci pensa tools/notifica_mac.py.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from tools import notifica_esito, promuovi, si_per_main, workspace

RAMI = ("main", "sviluppo")
MEMORIA = Path.home() / ".house-notify" / "allarme-rami.json"
SICURI = ("commit", "indietro")  # inizio delle chiavi degli avvisi certi; gli altri sono dubbi o rami spariti
FARE_SICURO = "Tu: guarda se è voluto"
FARE_DUBBIO = "Tu: guarda su GitHub se è tutto a posto"
PROMOZIONE_MAIN = re.compile(r"Promozione da sviluppo ([0-9a-f]{7,40})\b")  # come tools/promozione_elenco.PREFISSO
PROMOZIONE_SVILUPPO = "Unisce main in sviluppo"  # come tools/promozione_allinea.MESSAGGIO
DAL_PORTIERE = re.compile(r"Unisce il lavoro \S+ dalla cassetta")  # come tools/portiere_progetto._porta
PORTIERE = "portiere-progetto-gian1191[bot]"  # come tools/portiere_progetto.AIUTANTE: il nome lo scrive GitHub, non chi salva
COPIA = "refs/campanello/"  # la copia dell'ultimo commit visto, nella cartella git della casa
STATI = ("rete:", "sparito:", "copia:")  # avvisi di uno stato che dura: si ripetono solo se lo stato ricomincia
SVILUPPO, MAIN = "refs/remotes/origin/sviluppo", "refs/remotes/origin/main"
PASSATE = 50  # quanti commit si guardano per trovare l'ultima promozione e il lavoro da cui viene quella nuova
MANCA, ROTTA, CAMBIATA = "non c'era più", "non si leggeva", "era cambiata"  # cosa è successo alla memoria
TETTO_COMMIT = 200  # oltre, un avviso solo: «troppi commit nuovi, guarda tu»
TETTO_CHIAVI = 500  # avvisi già dati che si ricordano
TETTO_RIGHE = 10  # avvisi scritti in una notifica: se è troppo lunga perde l'ultima riga («Tu: …»)
_PAROLE_AVVISO = re.compile(r"(tu|esito)(?: ?:)+", re.IGNORECASE)
_TAGLIO = re.compile(r"(with) (title)", re.IGNORECASE)  # dove notifica_cliccabile.voce separa il testo dal titolo
_SHA = re.compile(r"^[0-9a-f]{40}$")
_REPO = re.compile(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$")


def _comando(esegui, argomenti: list[str], cwd: Path, ambiente: dict[str, str] | None = None) -> tuple[int, str]:
    """(codice, uscita) di un comando; un programma che manca, non torna o scrive lettere rotte vale come errore (1)."""
    try:
        r = esegui(argomenti, cwd=str(cwd), capture_output=True, text=True, timeout=120, check=False, env=ambiente)
    except (OSError, subprocess.SubprocessError, UnicodeError):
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


def _portata(cwd: Path, sha: str, genitori: list[str], repo: str | None, esegui) -> bool | None:
    """Vero se l'unione `sha` l'ha spinta il portiere, da sola e con i file del lavoro; None se GitHub non lo dice ancora."""
    if len(genitori) != 2 or _git(esegui, cwd, "diff-tree", "--quiet", genitori[1], sha)[0] != 0:
        return False
    codice, uscita = _comando(esegui, ["gh", "api", f"repos/{repo}/activity?ref=refs/heads/sviluppo&per_page=100"], cwd)
    try:
        storia = json.loads(uscita) if codice == 0 and repo else None
        invii = [(voce["before"], voce["activity_type"], (voce["actor"] or {}).get("login")) for voce in storia or [] if voce["after"] == sha]
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
    return all(invio == (genitori[0], "push", PORTIERE) for invio in invii) if invii else None


def _dal_portiere(cwd: Path, nuovi: list[str], repo: str | None, esegui) -> dict[str, bool]:
    """I commit nuovi arrivati con un'unione del portiere → vero se è sicuro, falso se GitHub non lo ha detto."""
    portati: dict[str, bool] = {}
    for sha in nuovi:
        codice, uscita = _git(esegui, cwd, "log", "-1", "--format=%P%x1f%s", sha)
        madri, _, titolo = uscita.strip().partition("\x1f")
        genitori = madri.split()
        if codice != 0 or not DAL_PORTIERE.fullmatch(titolo) or (sua := _portata(cwd, sha, genitori, repo, esegui)) is False:
            continue
        codice, uscita = _git(esegui, cwd, "rev-list", sha, "--not", genitori[0])
        for commit in uscita.split() if codice == 0 else []:
            portati[commit] = portati.get(commit, False) or sua is True
    return portati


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


def _scarica(cwd: Path, ramo: str, esegui) -> bool:
    return _git(esegui, cwd, "fetch", "-q", "origin", f"+refs/heads/{ramo}:refs/remotes/origin/{ramo}")[0] == 0


def _antenato(cwd: Path, prima: str, dopo: str, esegui) -> bool | None:
    """Vero se `dopo` contiene `prima`; None se git non sa rispondere."""
    return {0: True, 1: False}.get(_git(esegui, cwd, "merge-base", "--is-ancestor", prima, dopo)[0])


def _file_di(cwd: Path, commit: str, esegui) -> list[tuple[str, str, str]] | None:
    """(tipo di file, contenuto, percorso) di ogni file del commit; None se non si legge."""
    codice, uscita = _git(esegui, cwd, "ls-tree", "-r", "-z", commit)
    if codice != 0:
        return None
    voci = [riga.partition("\t") for riga in uscita.split("\0") if riga]
    return [(meta.split()[0], meta.split()[2], percorso) for meta, _, percorso in voci]


def _di_produzione(cwd: Path, promosso: str, esegui) -> list[tuple[str, str, str]] | None:
    """I file che main riceve quando si promuove `promosso`, scelti come fa tools.promuovi; None se non si leggono."""
    codice, manifesto = _git(esegui, cwd, "show", f"{promosso}:{promuovi.MANIFESTO}")
    partiti = _file_di(cwd, promosso, esegui)
    if codice != 0 or partiti is None:
        return None
    veri = [voce for voce in partiti if voce[0] not in promuovi.NON_FILE]
    scelti = set(promuovi.filtra([percorso for _, _, percorso in veri], manifesto))
    return [voce for voce in veri if voce[2] in scelti]


def _ultimo_promosso(cwd: Path, sha: str, lavori: list[str], esegui) -> tuple[bool, str | None]:
    """(git risponde, il lavoro più avanti di `sviluppo` fra quelli promossi prima di `sha`).

    Si prende il più avanti, non l'ultimo nominato: un titolo finto col nome di un lavoro vecchio non sposta niente
    all'indietro. `lavori` sono i commit di sviluppo, ognuno prima di quelli da cui nasce."""
    codice, uscita = _git(esegui, cwd, "log", "--first-parent", f"-{PASSATE}", "--format=%s", f"{sha}^")
    nomi = tuple(m[1] for m in map(PROMOZIONE_MAIN.match, uscita.splitlines()) if m)
    return codice == 0, next((lavoro for lavoro in lavori if nomi and lavoro.startswith(nomi)), None)


def _candidati(cwd: Path, sha: str, promosso: str, lavori: list[str], esegui) -> list[str] | None:
    """I commit di sviluppo da cui può venire la promozione `sha`: quello del titolo, poi l'ultimo già promosso e i primi
    dopo (fino al 4/12 il titolo poteva dire un commit accanto). Mai uno più vecchio: main non torna indietro di nascosto.
    None se git non risponde."""
    risponde, prima = _ultimo_promosso(cwd, sha, lavori, esegui)
    if not risponde:
        return None
    if prima is None:
        return [promosso]
    codice, uscita = _git(esegui, cwd, "rev-list", "--first-parent", "--reverse", f"{prima}..{SVILUPPO}")
    if codice != 0:
        return None
    risposte = [(voce, _antenato(cwd, prima, voce, esegui)) for voce in [promosso, prima, *uscita.split()[:PASSATE]]]
    return None if any(dopo is None for _, dopo in risposte) else [voce for voce, dopo in risposte if dopo]


def _promozione_in_main(cwd: Path, sha: str, genitori: list[str], titolo: str, esegui) -> bool | None:
    trovato = PROMOZIONE_MAIN.match(titolo)
    if len(genitori) != 1 or not trovato:
        return False
    if not _scarica(cwd, "sviluppo", esegui):
        return None
    codice, uscita = _git(esegui, cwd, "rev-list", "--topo-order", SVILUPPO)
    if codice != 0:
        return None
    lavori = uscita.split()
    promosso = next((lavoro for lavoro in lavori if lavoro.startswith(trovato[1])), None)
    if promosso is None:
        return False  # il titolo nomina un commit che in sviluppo non c'è
    arrivati, candidati = _file_di(cwd, sha, esegui), _candidati(cwd, sha, promosso, lavori, esegui)
    if arrivati is None or candidati is None:
        return None
    if promosso not in candidati:
        return False  # il titolo nomina un lavoro più vecchio dell'ultimo promosso
    if arrivati == _file_di(cwd, genitori[0], esegui):
        return True  # promozione ripetuta: nessun file cambia
    for candidato in candidati:
        attesi = _di_produzione(cwd, candidato, esegui)
        if attesi is None or sorted(attesi) == sorted(arrivati):
            return None if attesi is None else True
    return False


def _unione_in_sviluppo(cwd: Path, sha: str, genitori: list[str], titolo: str, esegui) -> bool | None:
    """Il secondo genitore deve stare in main e i file devono restare quelli del primo, cioè di sviluppo."""
    if len(genitori) != 2 or not titolo.startswith(PROMOZIONE_SVILUPPO):
        return False
    if not _scarica(cwd, "main", esegui):
        return None
    if not (in_main := _antenato(cwd, genitori[1], MAIN, esegui)):
        return in_main
    return {0: True, 1: False}.get(_git(esegui, cwd, "diff-tree", "--quiet", genitori[0], sha)[0])


def _con_il_si(cwd: Path, sha: str, esegui) -> bool | None:
    """O53: se il sì è obbligatorio, vero solo con la firma di Titolare per quella versione; None se non si riesce a guardare."""
    try:
        if pubblica := si_per_main.chiave():
            git = si_per_main.git_di(lambda *parole: subprocess.CompletedProcess(parole, *_git(esegui, cwd, *parole)))
            si_per_main.controlla_promozione(git, sha, pubblica)
    except si_per_main.NonLeggo:
        return None
    except si_per_main.NonVale:
        return False
    return True


def _promozione(cwd: Path, ramo: str, sha: str, genitori: list[str], titolo: str, esegui) -> bool | None:
    """Vero se il commit è una promozione della casa, guardando i file; None se non si riesce a controllare."""
    if ramo != "main":
        return _unione_in_sviluppo(cwd, sha, genitori, titolo, esegui)
    return _promozione_in_main(cwd, sha, genitori, titolo, esegui) and _con_il_si(cwd, sha, esegui)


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
    promozione = _promozione(cwd, ramo, sha, genitori, titolo, esegui)
    if promozione:
        return None
    if in_main and _git(esegui, cwd, "merge-base", "--is-ancestor", sha, in_main)[0] == 0:
        return None
    basi = basi_unite(repo, sha, cwd, esegui)
    chi = f"commit {sha[:8]} di {_innocuo(autore, 40)} «{_innocuo(titolo, 80)}»"
    if basi is None:
        return dubbio, f"{ramo}: non ho potuto chiedere a GitHub se il {chi} viene da una richiesta unita: guarda tu."
    if ramo in basi:
        return None
    if promozione is None:
        return dubbio, f"{ramo}: non ho potuto controllare i file del {chi}: guarda tu se è una promozione vera."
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
    if not _scarica(cwd, ramo, esegui):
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
    portati = _dal_portiere(cwd, nuovi, repo, esegui) if ramo == "sviluppo" else {}
    for sha in nuovi:
        if portati.get(sha):
            continue
        if sha in portati:
            avvisi.append((f"dubbio:{ramo}:{sha}", f"{ramo}: GitHub non dice se il commit {sha[:8]} l'ha portato il portiere: guarda tu."))
        elif avviso := _giudica(cwd, ramo, sha, repo, in_main, esegui):
            avvisi.append(avviso)
    return testa, avvisi


def _lista_di_parole(voce, quante: int = 0) -> bool:
    """Vero per una lista di parole; con `quante`, lunga proprio così."""
    return isinstance(voce, list) and all(isinstance(p, str) for p in voce) and len(voce) in (quante or len(voce),)


def leggi_memoria(percorso: Path) -> tuple[dict, str]:
    """(memoria, come sta): «» se è a posto, altrimenti una frase; una memoria che non è a posto vale come vuota."""
    try:
        dati = json.loads(Path(percorso).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, MANCA
    except (OSError, ValueError):
        return {}, ROTTA
    if not isinstance(dati, dict) or not isinstance(dati.get("visti"), dict) \
            or not _lista_di_parole(dati.get("avvisati", [])):
        return {}, ROTTA
    coda = dati.get("da_mandare", [])
    if not isinstance(coda, list) or not all(_lista_di_parole(voce, 2) for voce in coda):
        return {}, ROTTA
    ferme = dati.get("copia_ferma", {})
    if not isinstance(ferme, dict) or not _lista_di_parole(list(ferme.values())):
        return {}, ROTTA
    return dati, ""


def leggi_copia(cwd: Path, esegui=subprocess.run) -> dict[str, str] | None:
    """L'ultimo commit visto di ogni ramo, dalla cartella git della casa; None se non si legge."""
    codice, uscita = _git(esegui, cwd, "for-each-ref", "--format=%(refname) %(objectname)", COPIA)
    if codice != 0:
        return None
    return {nome.removeprefix(COPIA): sha for nome, sha in (riga.split() for riga in uscita.splitlines())}


def _ricorda(dati: dict, come_sta: str, copia: dict[str, str] | None) -> tuple[dict[str, str | None], str]:
    """(ultimo commit visto di ogni ramo, cosa non va nella memoria). Se file e copia non dicono la stessa cosa vale
    la copia: al massimo si riguarda un commit già visto, mai si salta uno nuovo. Vale il file solo quando la copia è
    ferma proprio dove il file si è segnato che non si riusciva a scriverla."""
    if come_sta == MANCA and copia == {}:
        return {}, ""  # il primo giro di sempre: non c'è ancora niente da ricordare
    visti, scritti = {}, dati.get("visti", {})
    for ramo in RAMI:
        nel_file, in_copia = scritti.get(ramo, ""), (copia or {}).get(ramo)
        valido = isinstance(nel_file, str) and bool(_SHA.match(nel_file))
        if valido and in_copia == dati.get("copia_ferma", {}).get(ramo):
            in_copia = None
        if not come_sta and (in_copia not in (None, nel_file) or not (valido or nel_file is None)):
            come_sta = CAMBIATA
        visti[ramo] = in_copia or (nel_file if valido else None)
    return visti, come_sta


def scrivi_memoria(percorso: Path, dati: dict) -> None:
    percorso = Path(percorso)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = percorso.with_name(percorso.name + ".nuovo")
    provvisorio.write_text(json.dumps(dati, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(provvisorio, percorso)


def _rami_di(chiavi: list[str]) -> set[str]:
    """I rami nominati dalle chiavi; una chiave senza ramo (la memoria) li riguarda tutti."""
    return {ramo for chiave in chiavi for ramo in (chiave.split(":")[1:2] or RAMI)}


def _insieme(rami: set[str]) -> str:
    return " e ".join(ramo for ramo in RAMI if ramo in rami)


def notifica(avvisi: list[tuple[str, str]]) -> tuple[str, str]:
    """(titolo, testo) di una notifica sola, già nel formato semplice: mai «Riuscito», mai «Tu: niente»."""
    sicuri = _rami_di([chiave for chiave, _ in avvisi if chiave.startswith(SICURI)])
    dubbi = _rami_di([chiave for chiave, _ in avvisi]) - sicuri
    righe = [testo for _, testo in avvisi[:TETTO_RIGHE]]
    if len(avvisi) > TETTO_RIGHE:
        righe.append(f"E altri {len(avvisi) - TETTO_RIGHE} avvisi: sono nel registro della pulizia.")
    if not sicuri:
        return f"Serve te: controlla {_insieme(dubbi)}", "\n".join([*righe, FARE_DUBBIO])
    anche = f", controlla anche {_insieme(dubbi)}" if dubbi else ""
    return f"Serve te: scrittura diretta su {_insieme(sicuri)}{anche}", "\n".join([*righe, FARE_SICURO])


def _salva(cwd: Path, percorso: Path, dati: dict, esegui) -> list[str]:
    """Salva la memoria e poi la sua copia (mai la copia da sola: resterebbe più avanti); se la copia non si scrive, la
    memoria si segna dove è rimasta. Righe per il registro."""
    try:
        scrivi_memoria(percorso, dati)
        copia = leggi_copia(cwd, esegui) or {}
        ferme = {ramo: copia.get(ramo, "") for ramo, sha in dati["visti"].items()
                 if sha and sha != copia.get(ramo) and not _salva_copia(cwd, ramo, sha, esegui)}
        if ferme != dati["copia_ferma"]:
            dati["copia_ferma"] = ferme
            scrivi_memoria(percorso, dati)
    except OSError as errore:
        return [f"Allarme rami: non riesco a salvare la memoria ({type(errore).__name__}): gli avvisi potrebbero ripetersi."]
    return [f"Allarme rami: non riesco a salvare la copia dell'ultimo commit visto di {ramo}." for ramo in ferme]


def _salva_copia(cwd: Path, ramo: str, sha: str, esegui) -> bool:
    """Il primo giro conosce il commit solo di nome: se git non lo trova, prima si scarica il ramo."""
    comando = ("update-ref", COPIA + ramo, sha)
    return _git(esegui, cwd, *comando)[0] == 0 or (_scarica(cwd, ramo, esegui) and _git(esegui, cwd, *comando)[0] == 0)


def _copie_ancora_ferme(cwd: Path, ferme: dict[str, str], visti: dict[str, str | None], esegui) -> dict[str, str]:
    """Riprova a scrivere le copie rimaste indietro al giro di prima; restituisce quelle che non si scrivono ancora."""
    return {ramo: dove for ramo, dove in ferme.items()
            if (sha := visti.get(ramo)) and not _salva_copia(cwd, ramo, sha, esegui)}


def _partito(avvisa, avvisi: list[tuple[str, str]]) -> bool:
    """Vero se la notifica è partita. Un errore di chi avvisa vale come «non partito»: si riprova al giro dopo."""
    try:
        return avvisa(*notifica(avvisi)) is not False
    except Exception:  # noqa: BLE001 - un avviso che non parte non deve fermare la pulizia
        return False


def passo(cwd: Path, esegui=subprocess.run, avvisa=None, memoria: Path | None = None) -> list[str]:
    """Un giro del campanello: righe per il registro della pulizia. Gli avvisi partono in una notifica sola, insieme a
    quelli rimasti da mandare dai giri di prima."""
    avvisa = avvisa or notifica_esito.manda
    cwd, percorso = Path(cwd), Path(memoria or MEMORIA)
    dati, come_sta = leggi_memoria(percorso)
    visti, guasto = _ricorda(dati, come_sta, leggi_copia(cwd, esegui))
    ferme = _copie_ancora_ferme(cwd, dati.get("copia_ferma", {}), visti, esegui)
    detti = [chiave for chiave in dati.get("avvisati", []) if chiave.startswith(STATI)]
    coda = [(chiave, testo) for chiave, testo in dati.get("da_mandare", [])]
    righe: list[str] = []
    avvisi: list[tuple[str, str]] = []
    if guasto:
        avvisi.append(("memoria", f"La memoria del campanello dei rami {guasto}: guarda tu gli ultimi commit."))
    avvisi += [(f"copia:{ramo}", f"Non riesco a salvare la copia della memoria del campanello per {ramo}: guarda tu la "
                "cartella git della casa.") for ramo in ferme]
    detti = [chiave for chiave in detti if not chiave.startswith("copia:") or chiave.partition(":")[2] in ferme]
    repo = repo_di(cwd, esegui)
    for ramo in RAMI:
        primo = visti.get(ramo) is None
        nuovo, del_ramo = controlla_ramo(cwd, ramo, visti.get(ramo), repo, visti.get("main") if ramo != "main" else None, esegui)
        visti[ramo] = nuovo
        if primo and nuovo:
            righe.append(f"Allarme rami: comincio a guardare {ramo} da {nuovo[:8]}.")
        if not any(chiave.startswith(STATI) for chiave, _ in del_ramo):  # il ramo si legge: se sparisce ancora, si ridice
            detti = [chiave for chiave in detti if not chiave.startswith(f"sparito:{ramo}:")]
        avvisi += del_ramo
    gia_detti = {*detti, *(chiave for chiave, _ in coda if chiave.startswith(STATI))}
    nuovi = [(chiave, testo) for chiave, testo in avvisi if chiave not in gia_detti]
    righe_nuove = [f"Allarme rami: {testo}" for _, testo in nuovi]
    coda = (coda + nuovi)[-TETTO_CHIAVI:]
    memoria_nuova = {"visti": visti, "avvisati": detti, "da_mandare": coda, "copia_ferma": ferme}
    righe += _salva(cwd, percorso, memoria_nuova, esegui)
    if not coda:
        return righe
    if not _partito(avvisa, coda):
        return righe + righe_nuove + ["Allarme rami: avviso non partito, riprovo al prossimo giro."]
    memoria_nuova["avvisati"] = (detti + [chiave for chiave, _ in coda if chiave.startswith(STATI)])[-TETTO_CHIAVI:]
    memoria_nuova["da_mandare"] = []
    return list(dict.fromkeys(righe + righe_nuove + _salva(cwd, percorso, memoria_nuova, esegui)))
