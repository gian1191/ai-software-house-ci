#!/usr/bin/env python3
"""Hook: ogni progetto nuovo nasce con l'obbligo di copertura al 100% (qualsiasi linguaggio).

Due ingressi della stessa regola:
- la casa: quando crea la configurazione di una cartella ancora senza codice (tools/project_config.py)
  chiama `applica`, che mette il comando di test, protegge i file della regola e li copia nel progetto;
- Claude (PreToolUse Bash): `gh repo create` a mano è fermato, perché salterebbe la regola.
Un progetto che ha già del codice non viene toccato. Solo libreria standard.
"""
from __future__ import annotations

import hashlib
import os
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune  # noqa: E402
import copertura_totale  # noqa: E402

CASA = Path(__file__).resolve().parents[2]
CONTROLLO = "copertura_totale.py"
COPIE = (("tools/hooks/copertura_totale.py", "tools/copertura_totale.py"),
         ("tools/hooks/copertura_shell.py", "tools/copertura_shell.py"),
         ("tools/hooks/copertura_mutazioni.py", "tools/copertura_mutazioni.py"),
         ("templates/progetto_nuovo/copertura.yml", ".github/workflows/copertura.yml"),
         ("templates/progetto_nuovo/claude_settings.json", ".claude/settings.json"))
# K98a: l'impronta dei modelli che Titolare conosce. Da un modello diverso non nasce niente: dentro ci sono comandi che
# partono da soli. Chi ne cambia uno lo rilegge, lo dice nella richiesta e solo dopo scrive qui l'impronta nuova.
CONOSCIUTI = {
    "templates/progetto_nuovo/copertura.yml": "7de6d08823f9f3c204bc522cfef208f6e1ad3692a19d979c262c8d024dfa7b48",
    "templates/progetto_nuovo/claude_settings.json": "5be34d3d653bb8c50f7f5826d117bcbcd88eb5d98db86312fdbdacc05c4a06ee"}
CREA_REPO = re.compile(r"(?:^|[;&|\n])\s*gh\s+repo\s+create\b")
MOTIVO = ("Un repository nuovo nasce con la copertura al 100%: non usare `gh repo create` a mano, "
          "usa scripts/import_project.sh <cartella>, che attiva la regola e poi crea il repository.")


def e_nuovo(progetto: Path) -> bool:
    """Vero se nella cartella non c'è ancora né codice né house-config.json."""
    if (progetto / "house-config.json").exists():
        return False
    for cartella, sotto, file in os.walk(progetto):
        sotto[:] = [c for c in sotto if c not in copertura_totale.SALTATE]
        for nome in file:
            percorso = Path(cartella, nome)
            if percorso.is_file() and copertura_totale.tipo(progetto, str(percorso.relative_to(progetto))):
                return False
    return True


def _python_della_casa() -> str:
    venv = CASA / ".venv" / "bin" / "python"
    return str(venv) if venv.exists() else sys.executable


def ferma(nome: str) -> None:
    """Il progetto può averlo scritto un altro: se una cosa può portare fuori le scritture non si scrive e lo si dice."""
    sys.exit(f"Errore: nel progetto c'è una cosa che non mi torna: {nome!r}. Può farmi scrivere in un altro posto del "
             "computer, e io scrivo solo dentro la cartella del progetto. Mi fermo senza scrivere niente. "
             "Se il progetto è tuo, metti lì un file o una cartella normale e rilancia.")


def _appeso(posto: Path) -> bool:
    """Un pezzo del percorso è un collegamento verso una cosa che non c'è: la copia nascerebbe là, sotto un altro nome."""
    return any(pezzo.is_symlink() and not pezzo.exists() for pezzo in (posto, *posto.parents))


def copia_fuori(progetto: Path) -> str | None:
    """La prima copia che non nascerebbe al suo posto: fuori dal progetto, oppure dentro ma sotto un altro nome."""
    radice = progetto.resolve()
    return next((nome for _, nome in COPIE if not (radice / nome).resolve().is_relative_to(radice)
                 or _appeso(radice / nome)), None)


def da_copiare(progetto: Path) -> dict[str, bytes]:
    """Il testo di ogni copia che nel progetto manca. Si ferma se un modello non è quello conosciuto: si giudica lo stesso
    testo che poi si scrive."""
    testi = {}
    for origine, destinazione in COPIE:
        if (progetto / destinazione).exists():
            continue
        testi[destinazione] = (CASA / origine).read_bytes()
        if origine in CONOSCIUTI and hashlib.sha256(testi[destinazione]).hexdigest() != CONOSCIUTI[origine]:
            sys.exit(f"Errore: il modello {origine} della casa è cambiato e Titolare non l'ha ancora visto. Da lì nascono i "
                     "progetti nuovi, quindi mi fermo senza scrivere niente. Rimetti il modello di prima, oppure fai "
                     "approvare quello nuovo con una richiesta di unione.")
    return testi


def applica(progetto: Path, config: dict) -> list[str]:
    """Attiva la regola: modifica `config` e copia i file nel progetto (mai sopra uno esistente, mai fuori)."""
    if fuori := copia_fuori(progetto):
        ferma(fuori)
    testi = da_copiare(progetto)
    comando = f"{shlex.quote(_python_della_casa())} {shlex.quote(str(CASA / 'tools' / 'hooks' / CONTROLLO))}"
    config.setdefault("tests", {})["command"] = comando
    protetti = config.setdefault("workflow", {}).setdefault("protected_paths", [])
    protetti += [destinazione for _, destinazione in COPIE if destinazione not in protetti]
    for destinazione, testo in testi.items():
        arrivo = progetto / destinazione
        arrivo.parent.mkdir(parents=True, exist_ok=True)
        arrivo.write_bytes(testo)
    return list(testi)


def vincolato(prove: dict) -> bool:
    """Vero se l'esito delle prove viene da questa regola: resta bloccante anche se era già rosso."""
    return CONTROLLO in (prove.get("command") or "")


def solo_copertura(prove: dict) -> bool:
    """Prove verdi e copertura sotto il 100%: il lavoro non va annullato, va completato."""
    return vincolato(prove) and prove.get("exit_code") == copertura_totale.SOTTO


def decidi(comando: str):
    return ("blocca", MOTIVO) if CREA_REPO.search(comando) else None


def da_evento(evento):
    return decidi(comune.campo(evento, "command"))


if __name__ == "__main__":
    comune.esegui(da_evento)
