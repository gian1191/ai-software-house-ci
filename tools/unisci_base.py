"""La casa unisce lei il ramo base nel ramo di lavoro quando i due sono in conflitto.

Il Developer modifica solo i file: non può fare «git merge». Qui si fa l'unione nel worktree e si salva in un commit
con due genitori; dove git non riesce da solo restano nel file le due versioni, tra segni che non confondono il
formato SEARCH/REPLACE. Il Developer risolve, e il ciclo non passa finché restano segni o sparisce una funzione,
classe o prova aggiunta da una delle due parti. Se il conflitto non si può scrivere nel file (binario, cancellato da
una parte) o tocca un file protetto, l'unione si annulla: non si sceglie mai una parte buttando l'altra.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from tools import riferimento_git, workspace

SEGNO = "@@CONFLITTO"
SEGNO_RAMO = f"{SEGNO} inizio: versione del tuo ramo"
SEGNO_MEZZO = f"{SEGNO} separatore: sotto la versione del ramo base"
SEGNO_FINE = f"{SEGNO} fine"
RIGHE_NEL_MESSAGGIO = 6000


class ConflittoDaPersona(workspace.WorkspaceError):
    """Un conflitto che la casa non può passare al Developer senza perdere qualcosa."""


@dataclass(frozen=True)
class Unione:
    base: str          # commit del ramo base unito: il secondo genitore
    commit: str        # commit di unione nel worktree
    file: list[str]    # file ancora in conflitto


def riscrivi_segni(testo: str) -> str:
    """Sostituisce i segni di git (che il formato delle modifiche scambierebbe per i propri)."""
    dentro, righe = False, []
    for riga in testo.split("\n"):
        if riga.startswith("<<<<<<< "):
            dentro, riga = True, SEGNO_RAMO
        elif dentro and riga == "=======":
            riga = SEGNO_MEZZO
        elif dentro and riga.startswith(">>>>>>> "):
            dentro, riga = False, SEGNO_FINE
        righe.append(riga)
    return "\n".join(righe)


def _identita(worktree: Path) -> list[str]:
    if workspace.git(worktree, "config", "user.email", check=False).strip():
        return []
    return ["-c", "user.name=Ai-Software-House", "-c", "user.email=ai-house@localhost"]


def unisci(worktree: Path, ramo_base: str, protetti: list[str] | None = None) -> Unione | None:
    """Unisce origin/<ramo_base> nel ramo del worktree; None se c'è già tutto."""
    ramo_base = riferimento_git.sicuro(ramo_base)
    workspace.git(worktree, "fetch", "--quiet", "origin", ramo_base)
    base = workspace.git(worktree, "rev-parse", "--verify", f"origin/{ramo_base}^{{commit}}").strip()
    if workspace.is_ancestor(worktree, base, "HEAD"):
        return None
    identita = _identita(worktree)
    workspace.git(worktree, *identita, "-c", "merge.conflictStyle=merge", "merge", "--no-ff", "--no-commit", base,
                  check=False)
    try:
        if not workspace.git(worktree, "rev-parse", "--verify", "--quiet", "MERGE_HEAD", check=False).strip():
            raise workspace.WorkspaceError(f"git non è riuscito a unire origin/{ramo_base}")
        in_conflitto = workspace.git(worktree, "diff", "--name-only", "--diff-filter=U").splitlines()
        for nome in in_conflitto:
            _prepara(worktree, nome, protetti or [])
        workspace.git(worktree, "add", "-A")
        workspace.git(worktree, *identita, "commit", "--quiet", "--no-verify", "-m",
                      f"Ai-Software-House: unione di origin/{ramo_base}")
    except (OSError, workspace.WorkspaceError):
        workspace.git(worktree, "merge", "--abort", check=False)
        raise
    return Unione(base, workspace.git(worktree, "rev-parse", "HEAD").strip(), in_conflitto)


def _prepara(worktree: Path, nome: str, protetti: list[str]) -> None:
    if workspace.check_path(nome, protetti):
        raise ConflittoDaPersona(f"conflitto in {nome}, un file protetto: serve una persona")
    stadi = {riga.split()[2] for riga in workspace.git(worktree, "ls-files", "-u", "--", nome).splitlines()}
    percorso = worktree / nome
    try:
        testo = percorso.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        testo = ""
    if not {"2", "3"} <= stadi or "\n<<<<<<< " not in f"\n{testo}":
        raise ConflittoDaPersona(f"conflitto in {nome} senza due versioni scrivibili nel file "
                                 "(binario, oppure cancellato o rinominato da una parte): serve una persona")
    percorso.write_text(riscrivi_segni(testo), encoding="utf-8")


def nomi_definiti(testo: str) -> set[str]:
    try:
        albero = ast.parse(testo)
    except (SyntaxError, ValueError):
        return set()
    return {n.name for n in ast.walk(albero) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


def _alla(worktree: Path, commit: str, nome: str) -> str:
    return workspace.git(worktree, "show", f"{commit}:{nome}", check=False)


def irrisolti(worktree: Path, unione: str, file: list[str]) -> str | None:
    """Il messaggio per il Developer se restano segni o è sparito qualcosa che una delle due parti aveva aggiunto."""
    vecchio = workspace.git(worktree, "merge-base", f"{unione}^1", f"{unione}^2").strip()
    problemi = []
    for nome in file:
        percorso = worktree / nome
        testo = percorso.read_text(encoding="utf-8", errors="replace") if percorso.is_file() else ""
        if any(riga.startswith(SEGNO) for riga in testo.split("\n")):
            problemi.append(f"- {nome}: restano righe che iniziano con {SEGNO}")
        elif nome.endswith(".py"):
            prima = nomi_definiti(_alla(worktree, vecchio, nome))
            aggiunti = set().union(*(nomi_definiti(_alla(worktree, f"{unione}^{lato}", nome)) - prima for lato in (1, 2)))
            if persi := sorted(aggiunti - nomi_definiti(testo)):
                problemi.append(f"- {nome}: risolvendo il conflitto si è perso (o il file non si legge): {', '.join(persi)}")
    if not problemi:
        return None
    return "Il conflitto con il ramo base non è risolto:\n" + "\n".join(problemi) + "\n\n" + blocchi(worktree, file)


def blocchi(worktree: Path, file: list[str], limite: int = RIGHE_NEL_MESSAGGIO) -> str:
    """I pezzi in conflitto, copiabili in un SEARCH."""
    pezzi = []
    for nome in file:
        percorso = worktree / nome
        testo = percorso.read_text(encoding="utf-8", errors="replace") if percorso.is_file() else ""
        dentro = False
        for riga in testo.split("\n"):
            if riga == SEGNO_RAMO:
                dentro = True
                pezzi.append(f"In {nome}:")
            if dentro:
                pezzi.append(riga)
            if riga == SEGNO_FINE:
                dentro = False
    return "\n".join(pezzi)[:limite]


def istruzione(worktree: Path, ramo_base: str, unione: Unione) -> str:
    if not unione.file:
        return f"La casa ha unito origin/{ramo_base} nel tuo ramo senza conflitti: ricontrolla che tutto funzioni."
    return (f"La casa ha unito origin/{ramo_base} nel tuo ramo. Restano da risolvere: {', '.join(unione.file)}.\n"
            f"In ogni punto tra le righe {SEGNO} ci sono le due versioni: scrivi il risultato che TIENE ENTRAMBE "
            "le modifiche (codice e prove di tutte e due) e togli tutte le righe dei segni. Non fare comandi git.\n\n"
            + blocchi(worktree, unione.file))


def secondo_genitore(worktree: Path, base: str | None, pubblicato: str) -> str | None:
    """Il commit base da dare come secondo genitore su GitHub, se l'unione non è ancora stata pubblicata."""
    if not base or workspace.is_ancestor(worktree, base, pubblicato):
        return None
    return base if workspace.is_ancestor(worktree, base, "HEAD") else None
