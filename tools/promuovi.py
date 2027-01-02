"""Promozione: porta in main solo i file di produzione di sviluppo (elenco in tools/produzione_manifesto.txt).

Uso:
    python -m tools.promuovi            mostra cosa cambierebbe in main (non scrive niente)
    python -m tools.promuovi --pubblica crea un commit di promozione e lo spinge su main (solo fast-forward)
    python -m tools.promuovi --pubblica   prova solo i test dei file cambiati, mai la suite intera (la fa GitHub)
    python -m tools.promuovi --pubblica --suite-intera  prova sempre tutta la suite
    python -m tools.promuovi --pubblica --verifica-pubblica  test e Sonar si leggono dal repo copia pubblico
                                        (tools/promozione_pubblica.py), non dalle Actions del repo privato

Quando il sì di Titolare è obbligatorio (tools/si_per_main.py, O53) i controlli restano tutti, ma questo programma non scrive in
main: lascia detto quale versione è pronta, e la porta solo il portiere del progetto, con il sì.

Copertura e sicurezza non devono peggiorare (tools/sonar_copertura.py): il controllo vale anche con --senza-prove e
--senza-ci. Si scavalca solo con --accetto-peggioramento, che lo dice a voce alta e lo scrive in runs/promozioni-forzate.log.
"""
from __future__ import annotations

import fnmatch
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from tools import ferma_tutto, manca_iphone, percorsi_ordini, ramo_cervello

MANIFESTO = "tools/produzione_manifesto.txt"
# modi git che non sono file veri: collegamento simbolico e progetto git annidato. Non entrano mai nella copia.
NON_FILE = {"120000", "160000"}
FUORI = "collegamento lasciato fuori dalla copia pubblica: "


def leggi_regole(testo: str) -> tuple[list[str], list[str]]:
    """(da_includere, da_escludere) dal testo del manifesto; righe vuote e commenti si ignorano."""
    includi: list[str] = []
    escludi: list[str] = []
    for riga in testo.splitlines():
        riga = riga.strip()
        if not riga or riga.startswith("#"):
            continue
        if riga.startswith("!"):
            escludi.append(riga[1:].strip())
        else:
            includi.append(riga)
    return includi, escludi


def _corrisponde(percorso: str, regola: str) -> bool:
    if regola.endswith("/"):
        return percorso.startswith(regola)
    return percorso == regola or fnmatch.fnmatchcase(percorso, regola)


def e_di_produzione(percorso: str, includi: list[str], escludi: list[str]) -> bool:
    """Vero se il file va in main: elencato tra le regole e non tolto da una regola con !."""
    if any(_corrisponde(percorso, r) for r in escludi):
        return False
    return any(_corrisponde(percorso, r) for r in includi)


def filtra(percorsi: list[str], testo_manifesto: str) -> list[str]:
    includi, escludi = leggi_regole(testo_manifesto)
    return [p for p in percorsi if e_di_produzione(p, includi, escludi)]


def _git(args: list[str], env: dict | None = None, input_: str | None = None) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True, env=env, input=input_)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def _git_lettore(*parole: str) -> str:
    return _git(list(parole))


def albero_filtrato(sviluppo: str, manifesto_da: str | None = None) -> str:
    """Id dell'albero git con solo i file di produzione di `sviluppo`.

    L'elenco dei file si legge da `manifesto_da` quando è dato (la base già approvata), altrimenti da `sviluppo`.
    Collegamenti e progetti annidati restano sempre fuori, e lo si dice sull'uscita degli errori (il registro)."""
    manifesto = _git(["show", f"{manifesto_da or sviluppo}:{MANIFESTO}"])
    righe = _git(["ls-tree", "-r", "-z", sviluppo]).split("\0")
    scelte = []
    for riga in righe:
        if not riga:
            continue
        meta, _, percorso = riga.partition("\t")
        if meta.split()[0] in NON_FILE:
            print(FUORI + percorso, file=sys.stderr, flush=True)
            continue
        if filtra([percorso], manifesto):
            scelte.append(f"{meta.split()[0]} {meta.split()[2]}\t{percorso}")
    with tempfile.TemporaryDirectory() as cartella:
        env = {**os.environ, "GIT_INDEX_FILE": os.path.join(cartella, "indice")}
        _git(["update-index", "--add", "--index-info"], env=env, input_="\n".join(scelte) + "\n")
        return _git(["write-tree"], env=env).strip()


def da_promuovere(sviluppo: str = "origin/sviluppo", main: str = "origin/main") -> bool:
    """Vero se la produzione di sviluppo è diversa da main."""
    return _git(["rev-parse", f"{main}^{{tree}}"]).strip() != albero_filtrato(sviluppo)


def _muto(_nome: str, funzione, controllo: bool = True):
    return None if funzione is None else funzione()


def promuovi(sviluppo: str = "origin/sviluppo", main: str = "origin/main", pubblica: bool = False, verifica=None, ci=None,
             blocco=None, passi=_muto) -> str:
    """Come `_promuovi`, e con pubblica=True l'esito finale (riuscita o no) arriva su Mac e Telegram e nello storico.

    Passano da qui sia la promozione a mano sia il giro automatico. «Niente da promuovere» non è un evento."""
    entrate: list[str] = []
    if pubblica and (fermo := ferma_tutto.motivo()):
        raise RuntimeError(fermo)
    try:
        esito = _promuovi(sviluppo, main, pubblica, verifica, ci, blocco, passi, entrate)
    except RuntimeError as errore:
        if pubblica:
            avvisa(f"promozione NON fatta, main resta com'è: {errore}", entrate)
        raise
    if pubblica and esito.startswith(("promosso", "promozione NON")):
        avvisa(esito, entrate)
    return esito


def _promuovi(sviluppo: str, main: str, pubblica: bool, verifica, ci, blocco, passi, entrate: list[str]) -> str:
    """Esito in parole. Con pubblica=True crea il commit di promozione sopra main e lo spinge.

    `passi` riceve ogni passo (nome, funzione o None se saltato): promozione_passi.passo li racconta a schermo."""
    # I due rami si fissano subito: durante le prove (lunghe) possono muoversi, e contenuto, titolo e controlli
    # devono parlare dello stesso commit. Se intanto main è andato avanti, il push viene rifiutato.
    sviluppo, main = (_git(["rev-parse", "--verify", f"{ramo}^{{commit}}"]).strip() for ramo in (sviluppo, main))
    if motivo := ramo_cervello.problema(sviluppo, git=_git):  # G70: il secondo cervello non va mai in main
        return f"promozione NON fatta, main resta com'è: {motivo}"
    albero = albero_filtrato(sviluppo)
    if _git(["rev-parse", f"{main}^{{tree}}"]).strip() == albero:
        return "main è già uguale alla produzione di sviluppo: niente da promuovere"
    differenze = _git(["diff", "--stat", main, albero]).strip().splitlines()
    riassunto = differenze[-1].strip() if differenze else "?"
    if not pubblica:
        return f"da promuovere: {riassunto} (usa --pubblica per scrivere in main)"
    from tools import promozione_elenco, si_per_main  # qui dentro: si_per_main usa le regole di questo file
    con_il_si = si_per_main.chiave() is not None  # O53; `NonLeggo`, che è un RuntimeError, se è acceso ma rotto
    if con_il_si and si_per_main.gia_pronta(sviluppo, main):
        return si_per_main.ASPETTA
    entrate.extend(promozione_elenco.modifiche(sviluppo, main))  # prima del push: dopo, l'«ultima promozione» è questa
    controlli = [
        ("Controlli di GitHub su sviluppo", None if ci is None else lambda: ci(_git(["rev-parse", sviluppo]).strip())),
        ("Analisi Sonar di sviluppo (copertura e sicurezza)",
         None if blocco is None else lambda: blocco(_git(["rev-parse", sviluppo]).strip())),
        ("Prove sui file da promuovere", None if verifica is None else lambda: verifica(albero)),
        ("Prova sull'iPhone finto (pagine dell'ufficio)", lambda: manca_iphone.motivo(sviluppo, main, git=_git)),  # O49
    ]
    if con_il_si:
        controlli.append(("Le richieste nominate sono vere (GitHub)", lambda: si_per_main.richieste_finte(_git_lettore, sviluppo, main)))
    for nome, funzione in controlli:
        if motivo := passi(nome, funzione):
            return f"promozione NON fatta, main resta com'è: {motivo}"

    def scrivi_main() -> str:
        corto = _git(["rev-parse", sviluppo]).strip()  # intero: il programma dei sì non si fida di un pezzo (O41)
        messaggio = promozione_elenco.messaggio_commit(corto, entrate)
        if fermo := ferma_tutto.motivo():  # O15: fermata mentre si facevano i controlli
            raise RuntimeError(fermo)
        if con_il_si or si_per_main.chiave() is not None:  # O53: anche se è stato acceso durante i controlli. In main scrive il portiere
            si_per_main.consegna(sviluppo, main)
            return ""
        nuovo = _git(["commit-tree", albero, "-p", main, "-m", messaggio]).strip()
        _git(["push", "origin", f"{nuovo}:refs/heads/main"])
        return nuovo

    commit = passi("Scrittura in main", scrivi_main, controllo=False)
    if not commit:
        return f"{si_per_main.ASPETTA} ({riassunto})"
    return f"promosso in main: {commit[:8]} ({riassunto})"


REGISTRO_FORZATE = os.path.join("runs", "promozioni-forzate.log")


def forzata(commit: str, controllo) -> None:
    """Con --accetto-peggioramento il controllo si legge lo stesso: avviso ben visibile e riga nel registro."""
    motivo = controllo(commit)
    if not motivo:
        return
    riga = f"ATTENZIONE: PROMOZIONE FORZATA di {commit[:8]} anche se peggiora: {motivo}"
    print(riga)
    os.makedirs(os.path.dirname(REGISTRO_FORZATE), exist_ok=True)
    with open(REGISTRO_FORZATE, "a", encoding="utf-8") as registro:
        registro.write(riga + "\n")


def avvisa(esito: str, titoli: list[str]) -> None:
    """Esito finale (riuscita o fallita) su Mac e Telegram e nello storico; mai un errore qui blocca la promozione."""
    try:
        from tools import promozione_avviso
        promozione_avviso.manda(esito, titoli)
    except Exception:  # noqa: BLE001
        pass


# K07: le scorciatoie valgono solo con il foglio di emergenza recente, come in `session_sync.sh land`.
SCORCIATOIE = ("--senza-prove", "--senza-ci", "--accetto-peggioramento")
_QUI = Path(__file__).resolve().parent.parent
RADICE_CASA = _QUI.parent.parent if _QUI.parent.name == "work" else _QUI  # la casa, non la cartella da cui si lancia
EMERGENZA_VALE = 3600  # secondi: un foglio più vecchio di 1 ora non vale


def foglio_emergenza(radice: Path) -> Path:
    return percorsi_ordini.cartella_ordini(radice / "runs") / "EMERGENZA.txt"


def emergenza_recente(radice: Path, adesso: float | None = None) -> bool:
    """Vero se il foglio EMERGENZA.txt nella cartella degli ordini c'è ed è di meno di 1 ora."""
    try:
        eta = (time.time() if adesso is None else adesso) - foglio_emergenza(radice).stat().st_mtime
    except OSError:
        return False
    return eta < EMERGENZA_VALE


def main(argv: list[str]) -> int:
    scorciatoie = [o for o in SCORCIATOIE if o in argv]
    if scorciatoie:
        if not emergenza_recente(RADICE_CASA):
            print(f"Promozione rifiutata: {' '.join(scorciatoie)} vale solo con {foglio_emergenza(RADICE_CASA)} "
                  "di meno di 1 ora (K07).")
            return 1
        print(f"ATTENZIONE: EMERGENZA, promozione con {' '.join(scorciatoie)}: controlli ridotti.")
    try:
        pubblica = "--pubblica" in argv
        copia = False
        if pubblica:
            from tools import promozione_pubblica
            copia = "--verifica-pubblica" in argv or promozione_pubblica.attiva(Path.cwd())
        verifica = None
        ci = None
        if pubblica and "--senza-prove" not in argv:
            from tools import promozione_ci, promozione_passi, promozione_verifica
            mirati = "--suite-intera" not in argv
            if not mirati:
                print("Hai chiesto --suite-intera: si provano tutti i test.")
            verifica = lambda albero: promozione_verifica.verifica(albero, mirati=mirati,
                                                                  esegui=promozione_passi.esegui_con_avanzamento)
            ci = None if "--senza-ci" in argv else lambda c: promozione_ci.motivo(c, aspetta=promozione_passi.aspetta_ci)
            if copia and ci is not None:
                ci = promozione_pubblica.motivo_ci
        extra: dict[str, Any] = {}
        if pubblica:
            from tools import promozione_passi, sonar_copertura
            extra["passi"] = promozione_passi.passo
            controllo = promozione_pubblica.motivo_sonar if copia else sonar_copertura.motivo_promozione
            extra["blocco"] = (lambda c: forzata(c, controllo)) if "--accetto-peggioramento" in argv else controllo
        print(promuovi(pubblica=pubblica, verifica=verifica, ci=ci, **extra))
    except RuntimeError as errore:
        print(f"Promozione non riuscita: {errore}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
