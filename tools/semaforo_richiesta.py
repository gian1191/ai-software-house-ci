"""Semaforo di una richiesta di unione: verde, giallo o rosso secondo i file toccati, con le prove (ordine O14).

Questo foglio È il foglio delle regole (lista chiusa), ed è rosso anche lui. Il colore lo calcola il programma:
chi lavora non lo sceglie. Il semaforo non cambia le regole per unire: le fa vedere.

    python -m tools.semaforo_richiesta calcola [--base origin/sviluppo]   dai file del ramo, senza GitHub
    python -m tools.semaforo_richiesta applica <numero> [--esito mirate=si ...] [--foto <indirizzo>]
    python -m tools.semaforo_richiesta controlla <numero>                 esce con 1 se il colore non torna

`applica` va rilanciato a ogni salvataggio. Gli esiti li dichiara chi lancia il comando: senza `--esito` la
voce resta ❌. `controlla` è rosso se colore, etichetta o salvataggio non tornano, o se il blocco in cima non è
scritto esattamente così; non può sapere se una ✅ dichiarata è vera.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import NamedTuple

from tools import prove_di_regola, workspace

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
)
# Pezzi di nome che bastano a fare rosso un file (non un foglio di testo sotto docs/).
ROSSE_PAROLE = (
    "chiave", "chiavi", "secret", "segret", "token", "credenzial", "password", "permess", "pagament",
    "payment", "billing", "soldi", "stripe", "auth", "login", "guard", "recinto", "sandbox", "protett",
    "security", "sicur", "pentest", "revision", "revisore", "sonar", "copertura", "controll", "verde",
)
# Verde: solo cose piccole, un testo o un colore. Tutto quello che non è né rosso né verde è giallo.
VERDI_MODELLI = ("readme.md", "docs/*.md", "templates/office/*.css", "templates/office/traduttore.json")
PAGINE_MODELLI = ("templates/*", "tools/visual_office.py")  # qui serve la foto


def _combacia(percorso: str, modelli) -> bool:
    return any(fnmatch.fnmatchcase(percorso, m) for m in modelli)


def _prova_di_regola(percorso: str) -> bool:
    """Un file di prova con la riga «# prova-di-regola» è un controllo automatico."""
    foglio = RADICE / percorso
    if not percorso.startswith("tests/") or not percorso.endswith(".py") or not foglio.is_file():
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


def colore(file: list[str]) -> tuple[Colore, str]:
    """Il colore più severo tra i file, con il perché. Senza file non si può dire verde: giallo."""
    if not file:
        return GIALLO, "nessun file letto"
    giudizi = [(colore_file(f), f) for f in file]
    peggiore = max(giudizi, key=lambda g: g[0][0].peso)[0][0]
    scelti = [(motivo, nome) for (tinta, motivo), nome in giudizi if tinta == peggiore]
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
# Sopra al semaforo possono stare solo queste due righe di firma, scritte esattamente così.
FIRME = (
    re.compile(r"<!-- claude-projects-attribution: \{[^<>{}!]{0,200}\} -->"),
    re.compile(r"_Requested by \*\*[\w .,*'-]{1,120}(?: · \[project thread\]\(https://claude\.ai/[\w/?=&-]{1,300}\))?_"),
)
FOTO = "foto della pagina"


def _voce(nome: str, esito: bool | None) -> str:
    if esito:
        return f"- ✅ {nome}"
    return f"- ❌ {nome} — {'rosso' if esito is False else 'non risulta'}"


def _intestazione(salvataggio: str) -> str:
    return f"Prove sul salvataggio {salvataggio[:7]} (le dichiara chi lancia il comando):"


def _tocca_pagine(file: list[str]) -> bool:
    return any(_combacia(f.lower(), PAGINE_MODELLI) for f in file)


def blocco(file: list[str], salvataggio: str, esiti: dict[str, bool], foto: str = "") -> str:
    righe = [INIZIO, riga(file), "", _intestazione(salvataggio)]
    righe += [_voce(nome, esiti.get(chiave)) for chiave, nome in PROVE]
    if _tocca_pagine(file):
        righe.append(f"- ✅ {FOTO} — {foto}" if foto else f"- ❌ {FOTO} — manca")
    return "\n".join([*righe, FINE])


def _e_firma(riga_del_corpo: str) -> bool:
    return "semaforo" not in riga_del_corpo.lower() and any(f.fullmatch(riga_del_corpo) for f in FIRME)


def _dividi_firma(corpo: str) -> tuple[list[str], str]:
    righe = corpo.split("\n")
    quante = 0
    while quante < min(len(righe), len(FIRME)) and _e_firma(righe[quante]):
        quante += 1
    return righe[:quante], "\n".join(righe[quante:])


def nuovo_corpo(corpo: str, file: list[str], salvataggio: str, esiti: dict[str, bool], foto: str = "") -> str:
    """Il corpo con il blocco del semaforo in cima; il blocco di prima viene sostituito."""
    firma, resto = _dividi_firma((corpo or "").replace("\r\n", "\n"))
    inizio = resto.find(INIZIO)
    fine = resto.find(FINE, inizio)
    if inizio >= 0 and fine >= 0:
        resto = resto[:inizio] + resto[fine + len(FINE):]
    pezzi = [*firma, blocco(file, salvataggio, esiti, foto), "", resto.strip("\n")]
    return "\n".join(pezzi).rstrip() + "\n"


def _voce_valida(riga_del_corpo: str, nome: str) -> bool:
    if nome == FOTO:
        indirizzo = riga_del_corpo.removeprefix(f"- ✅ {FOTO} — ")
        con_foto = indirizzo != riga_del_corpo and indirizzo.startswith("https://") and " " not in indirizzo
        return con_foto or riga_del_corpo == f"- ❌ {FOTO} — manca"
    return riga_del_corpo in (_voce(nome, True), _voce(nome, False), _voce(nome, None))


def _parla_di_semaforo(riga_del_corpo: str) -> bool:
    piana = unicodedata.normalize("NFKC", riga_del_corpo).lower()
    spoglia = "".join(c for c in piana if c.isalnum() or c == ":")
    return spoglia.startswith("semaforo") or "semaforo:" in spoglia


def _problemi_corpo(corpo: str, file: list[str], salvataggio: str) -> list[str]:
    """In cima (dopo la sola firma) ci deve essere il blocco intero, riga per riga, del salvataggio di adesso.

    Non si prova a indovinare che cosa GitHub mostra: tutto ciò che non è scritto esattamente così è rosso."""
    righe = _dividi_firma((corpo or "").replace("\r\n", "\n"))[1].lstrip("\n").split("\n")
    testa = [INIZIO, riga(file), "", _intestazione(salvataggio)]
    if righe[:2] != testa[:2]:
        return [f"il corpo deve cominciare con il blocco del semaforo e la riga «{testa[1]}»"]
    nomi = [nome for _chiave, nome in PROVE] + ([FOTO] if _tocca_pagine(file) else [])
    voci = righe[len(testa):len(testa) + len(nomi)]
    chiusura = len(testa) + len(nomi)
    intero = righe[:len(testa)] == testa and righe[chiusura:chiusura + 1] == [FINE] \
        and len(voci) == len(nomi) and all(map(_voce_valida, voci, nomi))
    if not intero:
        return [f"l'elenco delle prove manca, è stato cambiato o non è del salvataggio {salvataggio[:7]}"]
    if any(map(_parla_di_semaforo, righe[chiusura + 1:])):
        return ["sotto il blocco c'è un'altra riga che parla di «Semaforo»"]
    return []


def problemi(corpo: str, etichette: list[str], file: list[str], salvataggio: str) -> list[str]:
    """Perché il controllo è rosso; lista vuota se corpo ed etichetta dicono il colore calcolato."""
    tinta = colore(file)[0]
    trovati = _problemi_corpo(corpo, file, salvataggio)
    presenti = [e for e in etichette if e.lower().startswith("semaforo")]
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
    file: list[str]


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
    file = [v[chiave] for v in voci for chiave in ("filename", "previous_filename") if v.get(chiave)]
    return Richiesta(pr["body"] or "", [e["name"] for e in pr["labels"]], pr["head"]["sha"], file)


def applica(repo: str, numero: int, esiti: dict[str, bool], foto: str, esegui) -> str:
    """Scrive corpo ed etichetta con il colore calcolato; ritorna la riga del semaforo."""
    ora = leggi(repo, numero, esegui)
    corpo = nuovo_corpo(ora.corpo, ora.file, ora.salvataggio, esiti, foto)
    _api(f"repos/{repo}/pulls/{numero}", esegui, "PATCH", {"body": corpo})
    giusta = colore(ora.file)[0].etichetta
    etichette = f"repos/{repo}/issues/{numero}/labels"
    for vecchia in ora.etichette:
        if vecchia in (VERDE.etichetta, GIALLO.etichetta, ROSSO.etichetta) and vecchia != giusta:
            _api(f"{etichette}/{vecchia}", esegui, "DELETE")
    if giusta not in ora.etichette:
        _api(etichette, esegui, "POST", {"labels": [giusta]})
    return riga(ora.file)


def file_del_ramo(base: str) -> list[str]:
    """I file cambiati dal punto di partenza; un file spostato conta con il nome vecchio e con quello nuovo."""
    fatto = workspace.lancia_git(Path.cwd(), "diff", "--name-only", "-z", "--no-renames", "--end-of-options",
                                 f"{base}...HEAD", text=True, encoding="utf-8", errors="replace")
    if fatto.returncode != 0:
        raise Fermo(f"git: {fatto.stderr.strip()[-200:]}")
    return [nome for nome in fatto.stdout.split("\0") if nome]


def _esito(testo: str) -> tuple[str, bool]:
    chiave, _uguale, valore = testo.partition("=")
    if chiave not in dict(PROVE) or valore not in ("si", "no"):
        raise argparse.ArgumentTypeError(f"«{testo}»: si scrive chiave=si|no, chiavi: {', '.join(dict(PROVE))}")
    return chiave, valore == "si"


def _argomenti(argv: list[str]) -> argparse.Namespace:
    lettore = argparse.ArgumentParser(prog="semaforo_richiesta", description="Semaforo di una richiesta di unione.")
    comandi = lettore.add_subparsers(dest="comando", required=True)
    comandi.add_parser("calcola").add_argument("--base", default="origin/sviluppo")
    for nome in ("applica", "controlla"):
        uno = comandi.add_parser(nome)
        uno.add_argument("numero", type=int)
        uno.add_argument("--repo", default="{owner}/{repo}")  # gh mette quello della cartella
        if nome == "applica":
            uno.add_argument("--esito", type=_esito, action="append", default=[])
            uno.add_argument("--foto", default="")
    return lettore.parse_args(argv)


def main(argv: list[str], esegui=subprocess.run) -> int:
    scelta = _argomenti(argv)
    try:
        if scelta.comando == "calcola":
            print(riga(file_del_ramo(scelta.base)))
        elif scelta.comando == "applica":
            print(applica(scelta.repo, scelta.numero, dict(scelta.esito), scelta.foto, esegui))
        else:
            ora = leggi(scelta.repo, scelta.numero, esegui)
            trovati = problemi(ora.corpo, ora.etichette, ora.file, ora.salvataggio)
            print("\n".join(trovati) or riga(ora.file))
            return 1 if trovati else 0
    except (Fermo, ValueError, KeyError, TypeError) as errore:
        print(f"Semaforo non riuscito: {errore}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
