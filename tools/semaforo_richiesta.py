"""Semaforo di una richiesta di unione: verde, giallo o rosso secondo i file toccati, con le prove (ordini O14, O14b).

Questo foglio È il foglio delle regole (lista chiusa), ed è rosso anche lui. Il colore lo calcola il programma:
chi lavora non lo sceglie. Il semaforo non cambia le regole per unire: le fa vedere.

    python -m tools.semaforo_richiesta calcola [--base origin/sviluppo]     dai file del ramo, senza GitHub
    python -m tools.semaforo_richiesta applica <numero> [--foto <indirizzo>]
    python -m tools.semaforo_richiesta controlla <numero>                   esce con 1 se il colore non torna

Parte da solo: il servizio dei giri della macchina Oracle (tools/giri_da_soli.py) chiama `aggiorna` ogni 10 minuti. Il
programma e le regole sono quelli della cartella della casa, cioè di `main`: mai quelli della richiesta.
Se la richiesta tocca una pagina c'è anche la riga «Clic a caso» (O16b): il robot gira sulla macchina Oracle, dopo il giro verde.
Le ✅ si leggono alla fonte (`fonti`): il giro pubblico, Sonar, il commento della macchina Oracle. Nessuno le può
dichiarare, e una ✅ senza fonte fa rosso `controlla`. Se qualcuno cambia a mano colore, ✅ o etichetta, `aggiorna` lo
scrive in un commento e rimette tutto a posto. Della foto la fonte è il suo indirizzo: la mette chi l'ha fatta, con `--foto`.
"""
from __future__ import annotations

import argparse
import fnmatch
import functools
import html
import json
import re
import subprocess
import sys
import unicodedata
from base64 import b64decode
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple
from urllib.parse import quote

from tools import controlli_pubblici, esito_giro, prove_di_regola, render_check, riferimento_git, titoli_pubblici, verde_per_unire, workspace
from tools.allinea_copia import leggi_json, scrivi_json
from tools.hooks import usa_la_casa
from tools.verde_per_unire import PRIVATO, NonLetto

if TYPE_CHECKING:
    from tools.giri_da_soli import Giro

RADICE = Path(__file__).resolve().parents[1]


class Colore(NamedTuple):
    peso: int
    nome: str
    pallino: str

    @property
    def etichetta(self) -> str:
        return f"semaforo-{self.nome}"


VERDE, GIALLO, ROSSO = Colore(0, "verde", "🟢"), Colore(1, "giallo", "🟡"), Colore(2, "rosso", "🔴")

# ---------------------------------------------------------------- le regole (lista chiusa)
# Rosso: i file protetti della casa, più tutto ciò che riguarda chiavi, permessi, pagamenti, guardiani e
# controlli automatici. I modelli si confrontano in minuscolo; «*» prende anche le barre.
ROSSI_MODELLI = (
    "tools/semaforo_richiesta.py", "tests/test_semaforo_richiesta.py",
    "claude.md", "*/claude.md", "agents.md", "*/agents.md", "mods/*", "agenti/*",
    "requirements*.txt", "pyproject.toml", "house-config*.json", "*.pem", "*.key",
    "tests/test_regola_*", "tests/test_rete_*", "tests/test_hook*", "tests/test_guardian*",
    "tools/recinto*.py", "tools/safe_shell.py", "tools/sanitize.py", "tools/untrusted.py", "tools/gate.py",
    "tools/rami_protetti.py", "tools/prove_di_regola.py", "tools/pacchetti_difetti*", "tools/qa_*.py",
    "tools/land_*.py", "tools/unione_*.py", "tools/unisci_*.py", "tools/percorso_sicuro.py",
    # chi decide cosa entra, cerca segreti, usa le chiavi o dà permessi ai progetti nuovi
    "templates/progetto_nuovo/*", "model_gateway.py", "tools/install_git_hooks.sh", "tools/comandi_distruttivi*",
    "tools/dati_privati.py", "tools/pubblico_*.py", "tools/promozione_*.py", "tools/promuovi.py", "tools/push_unico.py",
    "tools/allinea_pr.py", "tools/ci_*.py", "tools/ramo_*.py", "tools/rami_*", "tools/tetto_pr*.py",
    "tools/freno_generatori.py",
    # O14b: chi dice se un lavoro è verde, tiene una chiave, fa entrare lavoro nella casa o scrive in main; e i tetti
    "tools/esito_giro.py", "tools/giri_da_soli.py", "tools/giri_del_mac.py", "tools/foglio_fatti.py",
    "tools/prova_da_sola.py", "tools/aiutante_richieste.py", "tools/porta_issue.py", "tools/portiere_progetto.py",
    "tools/registro_catena.py", "tools/ripristino_main.py", "tools/mypy_casa.ini", "tools/*_tetto.txt",
)
# Pezzi di nome che bastano a fare rosso un file (non un foglio di testo sotto docs/).
ROSSE_PAROLE = (
    "chiave", "chiavi", "secret", "segret", "token", "credenzial", "password", "permess", "pagament",
    "payment", "billing", "soldi", "stripe", "auth", "login", "guard", "recinto", "sandbox", "protett",
    "security", "sicur", "pentest", "revision", "revisore", "sonar", "copertura", "controll", "verde",
)
# Verde: solo cose piccole, un testo o un colore. Tutto quello che non è né rosso né verde è giallo.
VERDI_MODELLI = ("readme.md", "docs/*.md", "templates/office/*.css", "templates/office/traduttore.json")
# Il foglio dove ogni sessione scrive i file che tocca. È protetto, ma aggiungere righe normali non è delicato: se no
# ogni richiesta sarebbe rossa e il colore non direbbe più niente. Togliere righe o nominare un file protetto resta rosso.
PERMESSI = ".claude/collegamento-minimo.txt"
PAGINE_MODELLI = ("templates/*", "tools/visual_office.py")  # qui serve la foto


def _combacia(percorso: str, modelli) -> bool:
    return any(fnmatch.fnmatchcase(percorso, m) for m in modelli)


def _prova_di_regola(percorso: str) -> bool:
    """Un file di prova con la riga «# prova-di-regola» è un controllo automatico."""
    foglio = RADICE / percorso
    if not _e_una_prova(percorso) or not foglio.is_file():
        return False
    return prove_di_regola.marcata(foglio.read_text(encoding="utf-8", errors="replace"))


def colore_file(percorso: str) -> tuple[Colore, str]:
    basso = percorso.lower()
    if workspace.check_path(percorso, workspace.DEFAULT_PROTECTED):
        return ROSSO, "file protetto"
    if _combacia(basso, ROSSI_MODELLI) or _prova_di_regola(percorso):
        return ROSSO, "regole, permessi o controlli automatici"
    testo_di_guida = _combacia(basso, ("docs/*.md",))
    if not testo_di_guida and any(parola in basso for parola in ROSSE_PAROLE):
        return ROSSO, "chiavi, permessi, pagamenti, guardiani o controlli"
    if _combacia(basso, VERDI_MODELLI):
        return VERDE, "solo testi o colori"
    if _combacia(basso, PAGINE_MODELLI):
        return GIALLO, "pagina"
    return GIALLO, "funzione o file che nessuna regola conosce"


class Toccati(list[str]):
    """I nomi dei file, con quello che si sa leggendo che cosa è cambiato dentro (`noti` vince sul nome)."""

    def __init__(self, nomi=(), noti: dict[str, tuple[Colore, str]] | None = None, riservata: bool = False):
        super().__init__(nomi)
        self.noti, self.riservata = noti or {}, riservata


def _righe_cambiate(pezza: str) -> list[str]:
    """Le righe di una differenza, con il loro segno davanti e senza l'intestazione."""
    _testa, segno, resto = ("\n" + pezza).partition("\n@@")
    return [r for r in (segno + resto).split("\n") if r and not r.startswith("@@")]


def _permessi_normali(pezza: str) -> bool:
    """Vero se nel foglio dei permessi si aggiungono soltanto commenti e file non protetti."""
    righe = [r for r in _righe_cambiate(pezza) if r[0] != " "]
    nuove = [r.strip() for riga_nuova in righe for r in riga_nuova[1:].splitlines()]  # anche gli a capo che git non conta
    return bool(righe) and all(r[0] == "+" for r in righe) and not any(
        r and not r.startswith("#") and ("*" in r or _apre_un_protetto(r)) for r in nuove)


@functools.cache
def _file_protetti() -> tuple[str, ...]:
    nomi = _git("ls-files", "-z", cartella=RADICE).split("\0")
    return tuple(nome.casefold() for nome in nomi if nome and workspace.check_path(nome, workspace.DEFAULT_PROTECTED))


def _apre_un_protetto(voce: str) -> bool:
    """Il foglio vale anche per pezzi di nome e cartelle («tools/», «ci.yml»): si chiede al guardiano che cosa apre."""
    return bool(workspace.check_path(voce, workspace.DEFAULT_PROTECTED)) or any(
        usa_la_casa._dichiarato(nome, voce.casefold()) for nome in _file_protetti())


def dal_testo(percorso: str, pezza: str) -> tuple[Colore, str] | None:
    """Il colore che si vede solo da che cosa cambia; None se decide il nome del file."""
    if percorso == PERMESSI and _permessi_normali(pezza):
        return GIALLO, "foglio dei permessi, solo righe normali in più"
    if _e_una_prova(percorso) and any(r[1:] == prove_di_regola.MARCA for r in _righe_cambiate(pezza)):
        return ROSSO, "regole, permessi o controlli automatici"  # nuova, cambiata o tolta: qui si vede anche se non è sul disco
    return None


def _e_una_prova(percorso: str) -> bool:
    return percorso.startswith("tests/") and percorso.endswith(".py")


def colore(file: list[str]) -> tuple[Colore, str]:
    """Il colore più severo tra i file, con il perché. Senza file non si può dire verde: giallo."""
    if not file:
        return GIALLO, "nessun file letto"
    noti, riservata = (file.noti, file.riservata) if isinstance(file, Toccati) else ({}, False)
    giudizi = [(noti.get(f) or colore_file(f), f) for f in file]
    peggiore = max(giudizi, key=lambda g: g[0][0].peso)[0][0]
    scelti = [(motivo, nome) for (tinta, motivo), nome in giudizi if tinta == peggiore]
    if riservata:  # di un lavoro riservato i nomi non si scrivono
        return peggiore, f"{scelti[0][0]}: {len(scelti)} file"
    nomi = ", ".join(_pulito(nome) for _motivo, nome in scelti[:3])
    altri = f" e altri {len(scelti) - 3}" if len(scelti) > 3 else ""
    return peggiore, f"{scelti[0][0]}: {nomi}{altri}"


def _pulito(nome: str) -> str:
    """Un nome di file non deve poter scrivere righe o commenti nel corpo della richiesta."""
    return "".join(c if c.isalnum() or c in "._-/ " else "?" for c in nome)


def riga(file: list[str]) -> str:
    tinta, perche = colore(file)
    return f"Semaforo: {tinta.pallino} {tinta.nome} — {perche}"


# ---------------------------------------------------------------- il corpo con il pacchetto delle prove
INIZIO, FINE = "<!-- semaforo:inizio -->", "<!-- semaforo:fine -->"
PROVE = (("mirate", "prove mirate"), ("regola", "prove di regola"), ("copertura", "righe nuove coperte"),
         ("giro", "giro pubblico"), ("sonar", "Sonar"))
# Solo per le richieste che toccano una pagina. Il numero è fisso: se il robot ne fa di meno la ✅ non c'è.
CLIC_ROSSO = "Clic a caso: rosso."
CLIC = ("clic", f"Clic a caso: {render_check.GESTI_UFFICIO} gesti, 0 errori")
# Sopra al semaforo possono stare solo queste due righe di firma, scritte esattamente così.
FIRME = (
    re.compile(r"<!-- claude-projects-attribution: \{[^<>{}!]{0,200}\} -->"),
    re.compile(r"_Requested by \*\*[\w .,*'-]{1,120}(?: · \[project thread\]\(https://claude\.ai/[\w/?=&-]{1,300}\))?_"),
)
FOTO = "foto della pagina"
# Un indirizzo e basta: niente segni con cui scrivere altro testo nella stessa riga.
INDIRIZZO = re.compile(r"https://[A-Za-z0-9./?=&%_~+-]{1,500}")
# Un blocco già scritto: i due segni da soli sulla loro riga, e poche righe in mezzo. Il resto è testo di chi lavora.
BLOCCO = re.compile(rf"^{re.escape(INIZIO)}\n(?:.*\n){{0,15}}?{re.escape(FINE)}$", re.MULTILINE)
# Lettere di altri alfabeti che a occhio sembrano le nostre.
_SOSIA = str.maketrans("аеорсхуіѕԁмтгαοερνι", "aeopcxyisdmtraoepvi")
_PALLINI = "🟢🟩🟡🟨🔴🟥"
_COLORE = rf"(?:[{_PALLINI}]|verde|giallo|rosso)"
_ALTRO_COLORE = re.compile(rf"^[{_PALLINI}]*semaforo:?{_COLORE}|semaforo:{_COLORE}|[{_PALLINI}]semaforo|^[{_PALLINI}](?:verde|giallo|rosso)")
_NON_E_UNA_FIRMA = re.compile(r"semaforo|verde|giallo|rosso|pronta|approvat")


def _voce(nome: str, esito: bool | None) -> str:
    if esito:
        return f"- ✅ {nome}"
    return f"- ❌ {nome.partition(':')[0]} — {'rosso' if esito is False else 'non risulta'}"


def _prove_per(file: list[str]) -> tuple[tuple[str, str], ...]:
    """Le prove che questa richiesta deve mostrare."""
    return (*PROVE, CLIC) if tocca_pagine(file) else PROVE


def _intestazione(salvataggio: str) -> str:
    return f"Prove sul salvataggio {salvataggio[:7]} (esiti letti dal programma, nessuno li dichiara):"


def tocca_pagine(file: list[str]) -> bool:
    return any(_combacia(f.lower(), PAGINE_MODELLI) for f in file)


def blocco(file: list[str], salvataggio: str, esiti: dict[str, bool], foto: str = "") -> str:
    righe = [INIZIO, riga(file), "", _intestazione(salvataggio)]
    righe += [_voce(nome, esiti.get(chiave)) for chiave, nome in _prove_per(file)]
    if tocca_pagine(file):
        righe.append(f"- ✅ {FOTO} — {foto}" if foto else f"- ❌ {FOTO} — manca")
    return "\n".join([*righe, FINE])


def _e_firma(riga_del_corpo: str) -> bool:
    senza_indirizzo = re.sub(r"\(https://[^)]*\)", "", riga_del_corpo)
    return not _NON_E_UNA_FIRMA.search(_spoglia(senza_indirizzo)) and any(f.fullmatch(riga_del_corpo) for f in FIRME)


def _dividi_firma(corpo: str) -> tuple[list[str], str]:
    righe = corpo.split("\n")
    quante = 0
    while quante < min(len(righe), len(FIRME)) and _e_firma(righe[quante]):
        quante += 1
    return righe[:quante], "\n".join(righe[quante:])


def nuovo_corpo(corpo: str, file: list[str], salvataggio: str, esiti: dict[str, bool], foto: str = "") -> str:
    """Il corpo con il blocco del semaforo in cima; il blocco di prima viene sostituito."""
    firma, resto = _dividi_firma((corpo or "").replace("\r\n", "\n"))
    resto = BLOCCO.sub("", resto)
    pezzi = [*firma, blocco(file, salvataggio, esiti, foto), "", resto.strip("\n")]
    return "\n".join(pezzi).rstrip() + "\n"


def _voce_valida(riga_del_corpo: str, nome: str) -> bool:
    if nome == FOTO:
        indirizzo = riga_del_corpo.removeprefix(f"- ✅ {FOTO} — ")
        return (indirizzo != riga_del_corpo and bool(INDIRIZZO.fullmatch(indirizzo))) or riga_del_corpo == f"- ❌ {FOTO} — manca"
    return riga_del_corpo in (_voce(nome, True), _voce(nome, False), _voce(nome, None))


def _spoglia(testo: str) -> str:
    """Quello che un occhio leggerebbe: senza tag, segni e spazi, in minuscolo, con le lettere sosia riportate alle nostre."""
    piano = unicodedata.normalize("NFKC", re.sub(r"<[^>]*>", "", html.unescape(testo))).lower().translate(_SOSIA)
    return "".join(c for c in piano if c.isalnum() or c == ":" or c in _PALLINI)


def _altro_colore(righe: list[str]) -> bool:
    """Vero se una riga dà un colore alla richiesta. Nominare il semaforo senza dare un colore va bene."""
    spoglie = [spoglia for spoglia in map(_spoglia, righe) if spoglia]
    a_capo = [prima + dopo for prima, dopo in zip(spoglie, spoglie[1:], strict=False) if prima.strip(":") == "semaforo"]
    return any(map(_ALTRO_COLORE.search, spoglie + a_capo))


def _problemi_corpo(corpo: str, file: list[str], salvataggio: str) -> list[str]:
    """In cima (dopo la sola firma) ci deve essere il blocco intero, riga per riga, del salvataggio di adesso.

    Non si prova a indovinare che cosa GitHub mostra: tutto ciò che non è scritto esattamente così è rosso."""
    righe = _dividi_firma((corpo or "").replace("\r\n", "\n"))[1].lstrip("\n").split("\n")
    testa = [INIZIO, riga(file), "", _intestazione(salvataggio)]
    if righe[:2] != testa[:2]:
        return [f"il corpo deve cominciare con il blocco del semaforo e la riga «{testa[1]}»"]
    nomi = [nome for _chiave, nome in _prove_per(file)] + ([FOTO] if tocca_pagine(file) else [])
    voci = righe[len(testa):len(testa) + len(nomi)]
    chiusura = len(testa) + len(nomi)
    intero = righe[:len(testa)] == testa and righe[chiusura:chiusura + 1] == [FINE] \
        and len(voci) == len(nomi) and all(map(_voce_valida, voci, nomi))
    if not intero:
        return [f"l'elenco delle prove manca, è stato cambiato o non è del salvataggio {salvataggio[:7]}"]
    if _altro_colore(righe[chiusura + 1:]):
        return ["sotto il blocco c'è un'altra riga che dà un colore"]
    return []


def _dette_si(corpo: str) -> set[str]:
    """Le prove con la ✅ nel blocco (la foto no: la sua fonte è l'indirizzo)."""
    trovato = BLOCCO.search((corpo or "").replace("\r\n", "\n"))
    righe = trovato[0].split("\n") if trovato else []
    return {chiave for chiave, nome in (*PROVE, CLIC) if _voce(nome, True) in righe}


def _del_semaforo(etichette: list[str]) -> list[str]:
    return [e for e in etichette if e.lower().startswith("semaforo")]


def problemi(corpo: str, etichette: list[str], file: list[str], salvataggio: str, esiti: dict[str, bool] | None = None) -> list[str]:
    """Perché il controllo è rosso; lista vuota se corpo ed etichetta dicono il colore calcolato.

    `esiti`: quelli letti alla fonte. Se ci sono, una ✅ che la fonte non conferma fa rosso."""
    tinta = colore(file)[0]
    trovati = _problemi_corpo(corpo, file, salvataggio)
    if esiti is not None:
        trovati += [f"la ✅ di «{nome}» non ha una fonte" for chiave, nome in (*PROVE, CLIC) if chiave in _dette_si(corpo) and not esiti.get(chiave)]
    presenti = _del_semaforo(etichette)
    if presenti != [tinta.etichetta]:
        trovati.append(f"l'etichetta deve essere solo «{tinta.etichetta}», ora: {', '.join(presenti) or 'nessuna'}")
    return trovati


# ---------------------------------------------------------------- GitHub e git
class Fermo(RuntimeError):
    """Qualcosa non si è potuto leggere o scrivere: non si dice nessun colore."""


def _lancia(comando: list[str], esegui, **opzioni) -> str:
    try:
        fatto = esegui(comando, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False, **opzioni)
    except (OSError, subprocess.TimeoutExpired) as errore:
        raise Fermo(f"{comando[0]} non parte: {errore}") from errore
    if fatto.returncode != 0:
        raise Fermo(f"{comando[0]}: {fatto.stderr.strip()[-200:]}")
    return fatto.stdout


def _api(indirizzo: str, esegui, metodo: str = "GET", dati: dict | None = None):
    comando = ["gh", "api", indirizzo]
    opzioni = {}
    if metodo != "GET":
        comando += ["-X", metodo]
    if dati is not None:
        comando += ["--input", "-"]
        opzioni["input"] = json.dumps(dati)
    uscita = _lancia(comando, esegui, **opzioni)
    return json.loads(uscita or "null")


class Richiesta(NamedTuple):
    corpo: str
    etichette: list[str]
    salvataggio: str
    file: Toccati


def _pezza(repo: str, voce: dict[str, Any], salvataggio: str, esegui) -> str:
    """Che cosa cambia nel file. Di una prova che qui sul disco non c'è serve anche il resto: la riga che la fa rossa."""
    nome, pezza = voce["filename"], voce.get("patch") or ""
    if not _e_una_prova(nome) or (RADICE / nome).is_file() or (pezza and voce.get("status") in ("added", "removed")):
        return pezza
    if voce.get("status") == "removed":
        return f"@@\n-{prove_di_regola.MARCA}"  # tolta, e GitHub non dice che cosa c'era: nel dubbio rossa
    intero = _api(f"repos/{repo}/contents/{quote(nome)}?ref={salvataggio}", esegui)
    testo = b64decode(intero["content"]).decode("utf-8", "replace")
    return pezza + "\n@@\n" + "\n".join(f" {r}" for r in testo.splitlines())


def leggi(repo: str, numero: int, esegui) -> Richiesta:
    """La richiesta com'è ora. Se l'elenco dei file non è completo ci si ferma (GitHub ne dà al massimo 3000)."""
    pr = _api(f"repos/{repo}/pulls/{numero}", esegui)
    voci, pagina = [], 1
    while True:
        lette = _api(f"repos/{repo}/pulls/{numero}/files?per_page=100&page={pagina}", esegui)
        voci += lette
        if len(lette) < 100:
            break
        pagina += 1
    if len(voci) != pr["changed_files"]:
        raise Fermo(f"letti {len(voci)} file su {pr['changed_files']}")
    nomi = [v[chiave] for v in voci for chiave in ("filename", "previous_filename") if v.get(chiave)]
    titolo, salvataggio = pr.get("title"), pr["head"]["sha"]
    riservata = not isinstance(titolo, str) or titoli_pubblici.riservato(titolo)
    pezze = {v["filename"]: _pezza(repo, v, salvataggio, esegui) for v in voci if v["filename"] == PERMESSI or _e_una_prova(v["filename"])}
    return Richiesta(pr["body"] or "", [e["name"] for e in pr["labels"]], salvataggio, Toccati(nomi, _noti(pezze), riservata))


def _noti(pezze: dict[str, str]) -> dict[str, tuple[Colore, str]]:
    return {nome: giudizio for nome, pezza in pezze.items() if (giudizio := dal_testo(nome, pezza))}


def _prove_della_macchina(numero: int, salvataggio: str, esegui) -> dict[str, bool]:
    """Le prove che GitHub non fa, dal commento che la macchina Oracle scrive dopo un giro verde (O25, O16b).

    Conta solo il commento di un programma: scritto a mano non vale. Quelle del Mac le scrive un utente: non risultano."""
    for voce in esito_giro._elenco(esegui, f"repos/{PRIVATO}/issues/{numero}/comments?per_page=100"):
        testo = str(voce.get("body"))
        if testo.startswith(f"<!-- giri-da-soli {salvataggio} prove -->") and (voce.get("user") or {}).get("type") == "Bot":
            # se ci fossero tutte e due le frasi vale il rosso, che viene dopo
            frasi = (("regola", True, "Prove della macchina Oracle: verdi."), ("regola", False, "Prove della macchina Oracle: rosse."),
                     ("clic", True, f"{CLIC[1]}."), ("clic", False, CLIC_ROSSO))
            return {chiave: esito for chiave, esito, frase in frasi if f"\n**{frase}**" in testo}
    return {}


def fonti(numero: int, salvataggio: str, esegui, commit: str | None = None) -> dict[str, bool]:
    """Gli esiti veri di questo salvataggio, letti da chi ha fatto il controllo. Quello che non risulta non c'è.

    Il giro pubblico lancia tutte le prove: se è verde lo sono anche le mirate. `commit`: quello mandato alla copia, se si sa."""
    chiesta = verde_per_unire.richiesta(numero, esegui)
    if chiesta.testa != salvataggio:
        raise Fermo("è arrivato altro lavoro proprio adesso")
    lettura = esito_giro.leggi(chiesta, commit, esegui)
    if not lettura.letto:
        raise Fermo(lettura.frase)  # se GitHub non risponde non si tolgono le ✅ di prima
    esiti: dict[str, bool | None] = {**_prove_della_macchina(numero, salvataggio, esegui)}
    if lettura.stato in (esito_giro.VERDE, esito_giro.ROSSO):
        verde, voto = lettura.stato == esito_giro.VERDE, lettura.voto
        coperte = voto is not None and (voto.copertura is None or voto.copertura >= controlli_pubblici.COPERTURA_NUOVA_MINIMA)
        pulito = voto is not None and voto.pulito
        # rosso con Sonar e righe a posto: sono rosse le prove. Se no, da qui non si sa di chi è la colpa.
        esiti |= {"giro": verde, "mirate": verde or (False if pulito and coperte else None),
                  "sonar": pulito if voto else None, "copertura": coperte if voto else None}
    return {chiave: esito for chiave, esito in esiti.items() if esito is not None}


def _del_progetto(repo: str) -> bool:
    return repo in (PRIVATO, "{owner}/{repo}")


def _foto_di(corpo: str, salvataggio: str) -> str:
    """La foto già messa su questo salvataggio; con un salvataggio nuovo la pagina può essere cambiata e va rifatta."""
    trovato = BLOCCO.search(corpo.replace("\r\n", "\n"))
    if not trovato or f"\n{_intestazione(salvataggio)}\n" not in trovato[0]:
        return ""
    voci = (r.removeprefix(f"- ✅ {FOTO} — ") for r in trovato[0].split("\n") if r.startswith(f"- ✅ {FOTO} — "))
    return next((indirizzo for indirizzo in voci if INDIRIZZO.fullmatch(indirizzo)), "")


def scrivi(repo: str, numero: int, ora: Richiesta, esiti: dict[str, bool], foto: str, esegui) -> str:
    """Mette corpo ed etichetta con il colore calcolato, solo se cambiano; ritorna il corpo.

    Il testo si rilegge un attimo prima: se intanto qualcuno lo ha cambiato, le sue parole restano."""
    pr = _api(f"repos/{repo}/pulls/{numero}", esegui)
    if pr["head"]["sha"] != ora.salvataggio:
        raise Fermo("è arrivato altro lavoro proprio adesso")
    vecchio, presenti = pr["body"] or "", [e["name"] for e in pr["labels"]]
    corpo = nuovo_corpo(vecchio, ora.file, ora.salvataggio, esiti, foto or _foto_di(vecchio, ora.salvataggio))
    if corpo.strip() != vecchio.replace("\r\n", "\n").strip():
        _api(f"repos/{repo}/pulls/{numero}", esegui, "PATCH", {"body": corpo})
    giusta = colore(ora.file)[0].etichetta
    etichette = f"repos/{repo}/issues/{numero}/labels"
    for vecchia in _del_semaforo(presenti):
        if vecchia != giusta:
            _api(f"{etichette}/{quote(vecchia, safe='')}", esegui, "DELETE")
    if giusta not in presenti:
        _api(etichette, esegui, "POST", {"labels": [giusta]})
    return corpo


def applica(repo: str, numero: int, foto: str, esegui) -> str:
    """Scrive corpo ed etichetta con il colore calcolato e gli esiti letti alla fonte; ritorna la riga del semaforo."""
    ora = leggi(repo, numero, esegui)
    scrivi(repo, numero, ora, fonti(numero, ora.salvataggio, esegui) if _del_progetto(repo) else {}, foto, esegui)
    return riga(ora.file)


# ---------------------------------------------------------------- da solo, sulla macchina Oracle (O14b)
def _registro(giro: Giro) -> Path:
    return giro.registro.with_suffix(".semafori.json")


def _a_mano(ora: Richiesta, scritto: dict[str, Any], esiti: dict[str, bool]) -> list[str]:
    """Che cosa qualcuno ha cambiato dopo di noi, sullo stesso salvataggio.

    Un blocco sparito o di un salvataggio vecchio non conta: succede quando chi lavora riscrive la descrizione."""
    if scritto.get("sha") != ora.salvataggio:
        return []
    trovati = []
    messe = _del_semaforo(ora.etichette)
    if messe and messe != [scritto["etichetta"]]:
        trovati.append("l'etichetta del colore")
    blocco_ora = BLOCCO.search(ora.corpo.replace("\r\n", "\n"))
    righe = blocco_ora[0].split("\n") if blocco_ora else []
    if _intestazione(ora.salvataggio) in righe:
        if righe[1] not in (scritto["riga"], riga(ora.file)):
            trovati.append("la riga del colore")
        if any(chiave not in scritto["si"] and not esiti.get(chiave) for chiave in _dette_si(ora.corpo)):
            trovati.append("una ✅ che nessun controllo ha dato")
    return trovati


def _aggiorna_una(giro: Giro, numero: int, scritti: dict[str, dict[str, Any]]) -> None:
    from tools import giri_da_soli  # qui dentro: quel modulo usa questo
    ora = leggi(PRIVATO, numero, giro.esegui)
    voce = giro.voci.get(str(numero), {})
    esiti = fonti(numero, ora.salvataggio, giro.esegui, voce.get("commit") if voce.get("sha") == ora.salvataggio else None)

    def avvisa(che_cosa: list[str], segno: str, coda: str) -> None:
        giro.di(f"{numero}: semaforo, controllo rosso: {'; '.join(che_cosa)}.")
        giri_da_soli._scrivi_commento(numero, {"sha": ora.salvataggio, "esito": segno, "testo":
                                      f"**Controllo del colore: rosso.** {coda} {'; '.join(che_cosa)}."}, giro.esegui)
    if cambiati := _a_mano(ora, scritti.get(str(numero), {}), esiti):
        avvisa(cambiati, "semaforo-a-mano", "Qualcuno ha cambiato a mano, e il programma rimette a posto:")
    corpo = scrivi(PRIVATO, numero, ora, esiti, "", giro.esegui)
    scritti[str(numero)] = {"sha": ora.salvataggio, "riga": riga(ora.file), "etichetta": colore(ora.file)[0].etichetta,
                            "si": sorted(_dette_si(corpo))}
    scrivi_json(_registro(giro), scritti)
    if restano := _problemi_corpo(corpo, ora.file, ora.salvataggio):
        avvisa(restano, "semaforo-testo", "Nella descrizione c'è qualcosa che il programma non può togliere da solo:")


def aggiorna(giro: Giro, richieste: dict[int, dict[str, Any]]) -> None:
    """Il semaforo di ogni richiesta aperta. Un guaio su una si dice e non ferma le altre, né i giri."""
    scritti = leggi_json(_registro(giro))
    for numero in sorted(richieste):
        try:
            _aggiorna_una(giro, numero, scritti)
        except (Fermo, NonLetto, KeyError, TypeError, ValueError) as errore:
            giro.di(f"{numero}: semaforo non scritto: {errore}. Riprovo al prossimo giro.", guaio=True)


def _git(*argomenti: str, cartella: Path | None = None) -> str:
    fatto = workspace.lancia_git(cartella or Path.cwd(), *argomenti, text=True, encoding="utf-8", errors="replace")
    if fatto.returncode != 0:
        raise Fermo(f"git: {fatto.stderr.strip()[-200:]}")
    return fatto.stdout


def file_del_ramo(base: str) -> Toccati:
    """I file cambiati dal punto di partenza; un file spostato conta con il nome vecchio e con quello nuovo."""
    nomi = [nome for nome in _git("diff", "--name-only", "-z", "--no-renames", "--end-of-options", f"{base}...HEAD").split("\0") if nome]
    da_leggere = [nome for nome in nomi if nome == PERMESSI or _e_una_prova(nome)]
    return Toccati(nomi, _noti({nome: _git(*riferimento_git.diff_testo(f"{base}...HEAD", "--", nome)) for nome in da_leggere}))


def _indirizzo(testo: str) -> str:
    if testo and not INDIRIZZO.fullmatch(testo):
        raise argparse.ArgumentTypeError("la foto è un indirizzo che comincia con https://, senza spazi né altri segni")
    return testo


def _argomenti(argv: list[str]) -> argparse.Namespace:
    lettore = argparse.ArgumentParser(prog="semaforo_richiesta", description="Semaforo di una richiesta di unione.")
    comandi = lettore.add_subparsers(dest="comando", required=True)
    comandi.add_parser("calcola").add_argument("--base", default="origin/sviluppo")
    for nome in ("applica", "controlla"):
        uno = comandi.add_parser(nome)
        uno.add_argument("numero", type=int)
        uno.add_argument("--repo", default="{owner}/{repo}")  # gh mette quello della cartella
        if nome == "applica":
            uno.add_argument("--foto", type=_indirizzo, default="")
    return lettore.parse_args(argv)


def main(argv: list[str], esegui=subprocess.run) -> int:
    scelta = _argomenti(argv)
    try:
        if scelta.comando == "calcola":
            print(riga(file_del_ramo(scelta.base)))
        elif scelta.comando == "applica":
            print(applica(scelta.repo, scelta.numero, scelta.foto, esegui))
        else:
            ora = leggi(scelta.repo, scelta.numero, esegui)
            esiti = fonti(scelta.numero, ora.salvataggio, esegui) if _del_progetto(scelta.repo) else {}
            trovati = problemi(ora.corpo, ora.etichette, ora.file, ora.salvataggio, esiti)
            print("\n".join(trovati) or riga(ora.file))
            return 1 if trovati else 0
    except (Fermo, NonLetto, ValueError, KeyError, TypeError) as errore:
        print(f"Semaforo non riuscito: {errore}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
