"""Il ramo `cervello` del progetto privato: solo dati, mai unito, mai pubblicato (ordine G70, punti 5 e 10).

Il secondo cervello (portineria, schede, mappa, biglietti di consegna) sta in un ramo a parte, senza storia in comune
con il codice. Lo scrive il thread del file degli ordini; qui si fanno due cose sole:

- `prendi`: porta il ramo da GitHub sul computer, accanto a `origin/sviluppo`. Se GitHub non risponde non è un
  errore: si resta con quello che c'è (nel recinto del Mac la rete può essere chiusa).
- `problema`: dice perché un commit o un albero non può andare in `main` o nella copia pubblica, quando dentro c'è
  il cervello (il nome del ramo, la sua storia o i suoi file). Lo chiamano la promozione e il portiere della copia.

Il nome del ramo è anche nell'elenco unico dei rami che non si cancellano (tools/ramo_base.PROTETTI).
"""
from __future__ import annotations

import subprocess

NOME = "cervello"
RIFERIMENTO = f"refs/remotes/origin/{NOME}"
PRENDI = f"+refs/heads/{NOME}:{RIFERIMENTO}"
# file che ci sono solo nel ramo dei dati: se compaiono in un commit del codice, il cervello è entrato dove non deve
SEGNI = ("cervello/grafo.json", "cervello/PORTINERIA.md", "biglietti/biglietto-modello.md")
ATTESA = 60  # secondi al massimo per GitHub


def prendi(cartella, esegui=subprocess.run) -> bool:
    """Porta il ramo dei dati da GitHub. Vero se è riuscito; falso (mai un errore) se GitHub non risponde."""
    try:
        r = esegui(["git", "fetch", "--quiet", "--no-write-fetch-head", "origin", PRENDI], cwd=str(cartella),
                   capture_output=True, text=True, timeout=ATTESA)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


def _git_semplice(cartella):
    def git(args: list[str]) -> str:
        r = subprocess.run(["git", *args], cwd=cartella, capture_output=True, text=True, timeout=ATTESA)
        if r.returncode:
            raise RuntimeError(f"git {' '.join(args[:2])}: {r.stderr.strip()[-200:]}")
        return r.stdout
    return git


def _radici(git, rev: str) -> set[str]:
    """I primi commit (senza genitori) della storia di `rev`; vuoto se `rev` non c'è."""
    try:
        return set(git(["rev-list", "--max-parents=0", rev]).split())
    except RuntimeError:
        return set()


def problema(rev: str, cartella=None, git=None) -> str | None:
    """Perché `rev` non può andare in main o nella copia pubblica, o None se il cervello non c'entra.

    `git(args) -> testo` alza RuntimeError quando git dice di no (come promuovi._git); di base gira in `cartella`.
    Se non si riesce a guardare dentro `rev`, nel dubbio è un problema."""
    git = git or _git_semplice(cartella)
    nome = (rev or "").strip()
    if nome.lower().split("/")[-1] == NOME:
        return f"«{nome}» è il ramo del secondo cervello: contiene solo dati e non si unisce né si pubblica mai"
    try:
        tipo = git(["cat-file", "-t", nome]).strip()
        dentro = git(["ls-tree", "--name-only", nome, "--", *SEGNI]).split()
    except RuntimeError as errore:
        return f"non riesco a guardare dentro {nome[:12]} per il secondo cervello: {errore}"
    if dentro:
        return f"dentro {nome[:12]} ci sono file del secondo cervello ({', '.join(dentro)}): non si pubblicano mai"
    if tipo == "commit" and _radici(git, RIFERIMENTO) & _radici(git, nome):
        return f"la storia di {nome[:12]} contiene il ramo del secondo cervello: è stato unito, non si pubblica"
    return None
