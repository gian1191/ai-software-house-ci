#!/usr/bin/env python3
"""La misura di tutti gli errori finti di un file, sulla copia pubblica: gratis e a Mac spento (ordine B79).

`tools/mutazioni_tutte.py` (B64) per un file grosso lavora ore. Il giro «Misura delle prove»
(.github/workflows/mutazioni.yml) lo fa girare sulla copia pubblica, dove i controlli sono gratuiti: parte a mano
con il nome del file, oppure di notte con il prossimo file di tools/mutazioni_importanti.txt. Se non fa in tempo,
lo stato resta nella cache del giro e il giro dopo riprende da lì. Il rapporto finisce nel riassunto del giro e nel
suo registro, perché dal cloud il registro si legge (con `gh`) e gli allegati no.

Uso:  python -m tools.mutazioni_pubbliche lancia <file> [--ramo R]  # fa partire il giro sulla copia (ramo sviluppo)
      python -m tools.mutazioni_pubbliche leggi <file>              # l'ultimo rapporto, e il voto nella base
      python -m tools.mutazioni_pubbliche scegli [<file>]           # (nel giro) il file da misurare
      python -m tools.mutazioni_pubbliche rapporto <file>           # (nel giro) il rapporto da stampare

`lancia` e `scegli` accettano solo un file salvato in git e nell'elenco della copia pubblica
(tools/produzione_manifesto.txt, ordine K85): il nome finisce nel titolo del giro, che chiunque può leggere.
Niente collegamenti né sottoprogetti, e `lancia` vuole il file già nel ramo che parte, origin/<ramo> (ordine K87).
`lancia` e `leggi` vogliono `gh` con il permesso `workflow`. `leggi` scrive il voto in tools/mutazioni_base.json
solo in una cartella di lavoro: nella cartella condivisa (ramo cartella-condivisa) lo stampa e basta.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from tools import mutazioni_tutte as mt
from tools import promuovi
from tools import riferimento_git

RADICE = mt.RADICE
REPO_COPIA = "gian1191/ai-software-house-ci"  # lo stesso di tools/controlli_pubblici.py (lo controlla una prova)
GIRO = "mutazioni.yml"
RAMO = "sviluppo"
TITOLO = "Misura delle prove"  # il titolo dei giri: «Misura delle prove: <file>» oppure «...: file della notte»
NOTTE = "file della notte"
INIZIO = "<!-- rapporto della misura: inizio -->"  # invisibili nel riassunto, cercati nel registro
FINE = "<!-- rapporto della misura: fine -->"
REGISTRO = "registro-pubblico.json"  # nella cartella dello stato: file → giorno dell'ultima misura finita
CARTELLA_CONDIVISA = "cartella-condivisa"
GIRI_DELLA_NOTTE = 10  # quanti registri della notte leggere al massimo per trovare il file
_NOME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*\.(?:py|js)")
_PREFISSO_REGISTRO = re.compile(r"^[^\t]*\t[^\t]*\t﻿?\d{4}-\d\d-\d\dT[\d:.]+Z ?")
_VOTO = re.compile(r"Voto: visti (\d+) su (\d+) \((\d+)%\)\. Sfuggiti: (\d+)\.")
_TOTALE = re.compile(r"Errori finti nel file: (\d+)\.")
# K87: i modi di git che la copia pubblica non porta, con il perché a parole
_MODI_FUORI = {"120000": "è un collegamento (symlink), e la copia pubblica i collegamenti non li porta",
               "160000": "è un sottoprogetto (submodule), e la copia pubblica non lo porta"}


@dataclass(frozen=True)
class Esito:
    stato: str  # finito, a metà, in corso, nessuno, senza rapporto, errore
    totale: int | None = None
    visti: int | None = None
    sfuggiti: int | None = None
    voto: int | None = None
    indirizzo: str = ""


def nome_valido(modulo: str, radice: Path = RADICE) -> bool:
    """Un file .py o .js del progetto, scritto come percorso semplice: niente «..», niente segni strani."""
    return bool(_NOME.fullmatch(modulo or "")) and ".." not in modulo.split("/") and (radice / modulo).is_file()


def _git(argv: list[str], radice: Path, esegui: Callable) -> subprocess.CompletedProcess | None:
    """Una domanda a git nel progetto; None se git non risponde."""
    try:
        return esegui(["git", "--literal-pathspecs", "-C", str(radice), *argv], capture_output=True, text=True,
                      timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def _risponde_si(argv: list[str], radice: Path, esegui: Callable) -> bool:
    risposta = _git(argv, radice, esegui)
    return risposta is not None and risposta.returncode == 0


def _perche_non_nel_ramo(modulo: str, ramo: str, radice: Path, esegui: Callable) -> str:
    """K87 nota B: il file deve essere già in origin/<ramo>, il ramo da cui parte il giro (non solo qui)."""
    try:
        riferimento = f"refs/remotes/origin/{riferimento_git.sicuro(ramo)}"
    except ValueError:
        return f"il nome del ramo «{ramo}» non è valido"
    if not _risponde_si(["cat-file", "-e", f"{riferimento}^{{commit}}"], radice, esegui):
        return f"non trovo il ramo origin/{ramo} nel progetto: prima un git fetch"
    if not _risponde_si(["cat-file", "-e", f"{riferimento}:{modulo}"], radice, esegui):
        return f"non è ancora nel ramo origin/{ramo}: è salvato solo qui"
    return ""


def perche_non_pubblico(modulo: str, radice: Path = RADICE, esegui: Callable = subprocess.run,
                        ramo: str | None = None) -> str:
    """Vuoto se il file fa parte della copia pubblica: nell'elenco tools/produzione_manifesto.txt, salvato in git come
    file normale (K87: niente collegamenti né sottoprogetti) e, se si dà `ramo`, già in origin/<ramo>.
    Altrimenti il perché, da dire (K85: il nome di un file privato non va nel titolo di un giro pubblico)."""
    try:
        manifesto = (radice / promuovi.MANIFESTO).read_text(encoding="utf-8")
    except OSError:
        return f"non trovo l'elenco {promuovi.MANIFESTO}"
    if not promuovi.filtra([modulo], manifesto):
        return f"non è nell'elenco {promuovi.MANIFESTO}"
    risposta = _git(["ls-files", "-s", "--error-unmatch", "--", modulo], radice, esegui)
    righe = risposta.stdout.splitlines() if risposta is not None and risposta.returncode == 0 else []
    modi = {riga.split(" ", 1)[0] for riga in righe if riga.endswith(f"\t{modulo}")}  # «modo impronta fase\tnome»
    if not modi:
        return "non è salvato in git nel progetto"
    for modo, perche in _MODI_FUORI.items():
        if modo in modi:
            return perche
    return _perche_non_nel_ramo(modulo, ramo, radice, esegui) if ramo is not None else ""


def _fuori(modulo: str, perche: str) -> str:
    return f"«{modulo}»: questo file non fa parte della copia pubblica ({perche}). Non lancio niente."


def _gh(argv: list[str], esegui: Callable) -> subprocess.CompletedProcess:
    try:
        return esegui(["gh", *argv], capture_output=True, text=True, timeout=120, check=False)
    except (OSError, subprocess.SubprocessError) as errore:
        return subprocess.CompletedProcess(["gh", *argv], 1, "", f"gh non risponde: {errore}")


def _errore(risposta: subprocess.CompletedProcess) -> str:
    return (risposta.stderr or risposta.stdout or "nessun messaggio").strip()[-300:]


def lancia(modulo: str, esegui: Callable = subprocess.run, radice: Path = RADICE, ramo: str = RAMO,
           say: Callable[[str], None] = print) -> int:
    """Fa partire il giro sulla copia pubblica per il file: 0 partito, 1 gh ha detto no, 2 nome non valido,
    3 il file non fa parte della copia pubblica o non è ancora in origin/<ramo> (in questi ultimi due casi `gh` non si
    chiama)."""
    if not nome_valido(modulo, radice):
        say(f"Serve un file .py o .js del progetto, per esempio tools/ramo_base.py (non «{modulo}»).")
        return 2
    perche = perche_non_pubblico(modulo, radice, esegui, ramo=ramo)
    if perche:
        say(_fuori(modulo, perche))
        return 3
    risposta = _gh(["workflow", "run", GIRO, "-R", REPO_COPIA, "--ref", ramo, "-f", f"file={modulo}"], esegui)
    if risposta.returncode != 0:
        say(f"Il giro non è partito: {_errore(risposta)}")
        return 1
    say(f"Partito il giro «{TITOLO}: {modulo}» sulla copia pubblica (ramo {ramo}): "
        f"https://github.com/{REPO_COPIA}/actions/workflows/{GIRO}\n"
        f"Per il voto, quando ha finito: python -m tools.mutazioni_pubbliche leggi {modulo}")
    return 0


def blocco_rapporto(registro: str, modulo: str) -> list[str] | None:
    """Le righe del rapporto sul file, tolte dal registro del giro (senza lavoro, passo e ora); None se non c'è."""
    righe = [_PREFISSO_REGISTRO.sub("", r) for r in registro.splitlines()]
    dentro: list[str] | None = None
    for riga in righe:
        if riga.strip() == INIZIO:
            dentro = []
        elif riga.strip() == FINE and dentro is not None:
            if dentro and dentro[0].strip() == f"File: {modulo}":
                return dentro[1:]
            dentro = None
        elif dentro is not None:
            dentro.append(riga)
    return None


def _esito_da(righe: list[str], indirizzo: str) -> Esito:
    testo = "\n".join(righe)
    totale = _TOTALE.search(testo)
    voto = _VOTO.search(testo)
    if voto:
        visti, _, percento, sfuggiti = (int(x) for x in voto.groups())
        return Esito("finito", int(totale[1]) if totale else None, visti, sfuggiti, percento, indirizzo)
    if testo.lstrip().startswith("Misura a metà"):
        return Esito("a metà", indirizzo=indirizzo)
    if "Voto: nessuno" in testo:
        return Esito("finito", int(totale[1]) if totale else None, indirizzo=indirizzo)
    return Esito("senza rapporto", indirizzo=indirizzo)


def base_scrivibile(base: Path, esegui: Callable = subprocess.run) -> bool:
    """Falso nella cartella condivisa: lì non si modifica niente a mano (CLAUDE.md, regola 1)."""
    try:
        ramo = esegui(["git", "-C", str(base.parent), "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True,
                      text=True, timeout=30, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return False
    return ramo != CARTELLA_CONDIVISA


def _scrivi_base(modulo: str, voto: int, base: Path) -> None:
    try:
        dati = json.loads(base.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dati = {}
    dati.setdefault("voti", {})[modulo] = voto
    mt.scrivi_sicuro(base, json.dumps(dati, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def _giri(modulo: str, esegui: Callable) -> list[dict] | str:
    risposta = _gh(["run", "list", "-R", REPO_COPIA, "--workflow", GIRO, "-L", "50", "--json",
                    "databaseId,status,conclusion,displayTitle,url,createdAt"], esegui)
    if risposta.returncode != 0:
        return f"Non riesco a leggere i giri della copia pubblica: {_errore(risposta)}"
    try:
        giri = json.loads(risposta.stdout)
        if not isinstance(giri, list):
            raise ValueError
    except ValueError:
        return "La lista dei giri della copia pubblica non si legge."
    return [g for g in giri if isinstance(g, dict)
            and g.get("displayTitle") in (f"{TITOLO}: {modulo}", f"{TITOLO}: {NOTTE}")]


def leggi(modulo: str, esegui: Callable = subprocess.run, base: Path = mt.BASE, aggiorna: bool = True,
          controlla_cartella: bool = False, say: Callable[[str], None] = print) -> Esito:
    """L'ultimo rapporto sul file dai giri della copia pubblica, il più nuovo prima; con il voto aggiorna la base."""
    if not _NOME.fullmatch(modulo or "") or ".." in modulo.split("/"):
        say(f"Serve un file .py o .js del progetto, per esempio tools/ramo_base.py (non «{modulo}»).")
        return Esito("errore")
    giri = _giri(modulo, esegui)
    if isinstance(giri, str):
        say(giri)
        return Esito("errore")
    notturni = 0
    for g in giri:  # gh li dà dal più nuovo
        del_file = g["displayTitle"] == f"{TITOLO}: {modulo}"
        if g.get("status") != "completed":
            if del_file:
                say(f"{modulo}: giro ancora in corso ({g.get('url', '')}). Riprova più tardi.")
                return Esito("in corso", indirizzo=g.get("url", ""))
            continue  # un giro della notte in corso: non si sa ancora quale file misura
        if not del_file:
            notturni += 1
            if notturni > GIRI_DELLA_NOTTE:
                continue
        risposta = _gh(["run", "view", str(g["databaseId"]), "-R", REPO_COPIA, "--log"], esegui)
        righe = blocco_rapporto(risposta.stdout, modulo) if risposta.returncode == 0 else None
        if righe is None:
            if del_file:
                say(f"{modulo}: il giro è finito senza rapporto (esito: {g.get('conclusion') or '?'}): "
                    f"{g.get('url', '')}")
                return Esito("senza rapporto", indirizzo=g.get("url", ""))
            continue
        esito = _esito_da(righe, g.get("url", ""))
        say("\n".join([*righe, "", f"Giro: {esito.indirizzo}"]).strip())
        if esito.voto is not None and aggiorna:
            if controlla_cartella and not base_scrivibile(base, esegui):
                say(f"Sono nella cartella condivisa: il voto {esito.voto}% non lo scrivo nella base "
                    "(lancia «leggi» da una cartella di lavoro).")
            else:
                _scrivi_base(modulo, esito.voto, base)
        return esito
    say(f"{modulo}: nessun giro con il suo rapporto sulla copia pubblica. "
        f"Fallo partire con: python -m tools.mutazioni_pubbliche lancia {modulo}")
    return Esito("nessuno")


def _registro(cartella: Path) -> dict:
    try:
        dati = json.loads((cartella / REGISTRO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dati if isinstance(dati, dict) else {}


def _stato(cartella: Path, modulo: str) -> dict | None:
    try:
        stato = json.loads((cartella / f"{mt.nome_di(modulo)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return stato if isinstance(stato, dict) and isinstance(stato.get("fatti"), list) else None


def scegli(chiesto: str, radice: Path = RADICE, cartella: Path = mt.CARTELLA, elenco: Path = mt.IMPORTANTI,
           esegui: Callable = subprocess.run) -> str:
    """Il file da misurare: quello chiesto, se è un nome valido e fa parte della copia pubblica; di notte prima una
    misura a metà, poi un file mai misurato, poi quello con il voto più vecchio (tools/mutazioni_importanti.txt)."""
    if chiesto:
        if not nome_valido(chiesto, radice):
            raise ValueError(f"Serve un file .py o .js del progetto, non «{chiesto}».")
        perche = perche_non_pubblico(chiesto, radice, esegui)
        if perche:
            raise ValueError(_fuori(chiesto, perche))
        return chiesto
    voci = [m for m, _ in mt.elenco(elenco) if nome_valido(m, radice) and not perche_non_pubblico(m, radice, esegui)]
    if not voci:
        raise ValueError("Nessun file da misurare in tools/mutazioni_importanti.txt.")
    registro = _registro(cartella)
    for modulo in voci:
        stato = _stato(cartella, modulo)
        if stato is not None and not stato.get("finito"):
            return modulo
    mai = [m for m in voci if m not in registro]
    return mai[0] if mai else min(voci, key=lambda m: str(registro[m]))


def rapporto(modulo: str, cartella: Path = mt.CARTELLA, oggi: str | None = None) -> str:
    """Il rapporto tra le due righe segnaposto, con la riga del voto; a misura finita segna il giorno nel registro."""
    stato = _stato(cartella, modulo)
    righe = [INIZIO, f"File: {modulo}"]
    if stato is None:
        righe.append(f"Nessuna misura di {modulo}: lo stato non c'è.")
    elif not stato.get("finito"):
        righe.append(f"Misura a metà di {modulo}: fatti {len(stato['fatti'])} su {stato.get('totale', '?')} "
                     "errori finti; il prossimo giro riprende da qui.")
    else:
        try:
            righe += (cartella / f"{mt.nome_di(modulo)}.md").read_text(encoding="utf-8").rstrip().splitlines()
        except OSError:
            righe.append(f"# Errori finti in {modulo}")
        c = mt.conti(stato)
        totale = stato.get("totale", len(stato["fatti"]))
        righe += ["", f"Voto: visti {c['viste']} su {c['provati']} ({c['voto']}%). Sfuggiti: {c['sfuggite']}. "
                      f"Errori finti nel file: {totale}." if c["voto"] is not None
                  else f"Voto: nessuno (niente da misurare). Errori finti nel file: {totale}."]
        registro = _registro(cartella)
        registro[modulo] = oggi or datetime.datetime.now(datetime.UTC).date().isoformat()
        mt.scrivi_sicuro(cartella / REGISTRO, json.dumps(registro, indent=1, sort_keys=True) + "\n")
    return "\n".join([*righe, FINE]) + "\n"


def main(argv: list[str]) -> int:
    lettore = argparse.ArgumentParser(prog="python -m tools.mutazioni_pubbliche", description=__doc__.split("\n")[0])
    lettore.add_argument("comando", nargs="?", choices=("lancia", "leggi", "scegli", "rapporto"))
    lettore.add_argument("file", nargs="?", default="")
    lettore.add_argument("--ramo", default=RAMO)
    scelte = lettore.parse_args(argv)
    if scelte.comando == "lancia":
        return lancia(scelte.file, ramo=scelte.ramo)
    if scelte.comando == "leggi":
        return 0 if leggi(scelte.file, controlla_cartella=True).stato in ("finito", "a metà", "in corso") else 1
    if scelte.comando == "scegli":
        try:
            print(scegli(scelte.file))
        except ValueError as errore:
            print(errore, file=sys.stderr)
            return 2
        return 0
    if scelte.comando == "rapporto":
        print(rapporto(scelte.file), end="")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
