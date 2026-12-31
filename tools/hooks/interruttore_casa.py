#!/usr/bin/env python3
"""Hook PreToolUse (Edit, Write, NotebookEdit, Bash): l'interruttore di emergenza lo riaccende solo Titolare (O15).

L'interruttore è `runs/ferma-tutto.txt` (tools/ferma_tutto.py). Un agente può leggerlo e può fermare la casa con
`python -m tools.ferma_tutto ferma`; non può cambiare, spostare o cancellare quel file, né riaccendere dal comando o
dall'ufficio. Per Edit e Write si guarda il file. Per Bash, se la riga parla dell'interruttore, passano solo i programmi
di `LEGGONO` e le forme di git e gh che non scrivono file, senza scritture e senza comandi dentro altri comandi: nel dubbio si ferma. Si guardano anche i nomi scritti
a metà (jolly, graffe, variabili) e lo spostamento di tutta la cartella `runs`.
Limite: un programma già scritto su un file, che cambia l'interruttore da dentro, da qui non si vede.
"""
import fnmatch
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

FILE = "ferma-tutto.txt"
MOTIVO = ("L'interruttore di emergenza della casa lo riaccende solo Titolare, dall'ufficio o dal suo terminale: "
          "un agente può leggerlo e può fermare la casa, non riaccenderla.")
LEGGONO = {"cat", "head", "tail", "ls", "stat", "wc", "grep", "test", "["}  # nessuno di questi sa scrivere un file
# git e gh sanno anche scrivere un file o chiamare l'ufficio (`git log --output=…`, `gh api http://…`): passano solo così.
GIT_LEGGE = re.compile(r"git (add|commit|diff|log|show|status)(?!\S)(?!.*(\s-o|\s--o|[${]))")
GH_LEGGE = re.compile(r"gh (pr (create|edit|comment|view|list)|api repos/\S*)(?!\S)")
# Il comando dell'interruttore passa solo con «ferma» o «stato» scritti per intero, mai montati o presi da un altro programma.
AZIONE = re.compile(r"-m\s*tools\.ferma_tutto(?!\s*$|\s+(ferma|stato)\s*$)|ferma_tutto\.py\s+\S*[${]")
# Con uno di questi il nome letto da un programma finisce in mano a un altro.
PASSAMANO = re.compile(r"\$\(|`|<\(|\bxargs\b|\bread\b|\beval\b")
RIACCENDE = re.compile(r"riaccendi|acceso|_scrivi|\bruns\b")
SPOSTANO = re.compile(r"(^|[\s/])(rm|mv|rmdir|ln|unlink)\s")
# Una cartella `runs` delle prove si può togliere, ma solo se la strada non torna indietro (`/tmp/../casa/runs`) e non ha variabili.
PROVVISORIA = re.compile(r"/(private/)?(tmp|var/folders)/(?!.*(\.\.|[$`]))")


def _pezzi(testo):
    """I comandi della riga, senza le uscite che non scrivono niente (`2>&1`, `>/dev/null`)."""
    testo = re.sub(r"\d?>&\d|&?\d?>{1,2}\s*/dev/null", " ", testo)
    return [pezzo.strip(" \t()") for pezzo in re.split(r"[;&|\n]", testo) if pezzo.strip(" \t()")]


def _legge_solo(pezzo):
    if ">" in pezzo or "!" in pezzo:  # `!` in git è un alias che lancia un programma
        return False
    pezzo = " ".join(pezzo.split())
    return pezzo.split()[0] in LEGGONO or bool(GIT_LEGGE.match(pezzo) or GH_LEGGE.match(pezzo))


def _nome_a_meta(testo, pezzo):
    """True se nel pezzo l'interruttore può nascondersi in un jolly, o in un nome montato con una variabile o le graffe."""
    for parola in pezzo.split():
        nome = os.path.basename(parola)
        if re.search(r"[*?\[]", nome) and fnmatch.fnmatchcase(FILE, nome) and ("runs" in testo or re.search("fer|tut", nome)):
            return True
    return bool(re.search(r"[${]", testo)) and "ferma" in testo and "tutto" in testo and bool(
        re.search("runs|conferma|x-ufficio", testo))


def _comanda(pezzo):
    """True se il pezzo dà all'interruttore, dal comando o dall'ufficio, un ordine diverso da «ferma» e «stato»."""
    parole = pezzo.split()
    return bool(AZIONE.search(pezzo)) or ("xargs" in parole and "ferma_tutto" in pezzo) \
        or ("x-ufficio" in pezzo and "tutto" in pezzo) \
        or any("ferma" in prima and dopo.startswith("riaccendi") for prima, dopo in zip(parole, parole[1:]))


def _sposta_runs(pezzo):
    """True se il pezzo toglie o sposta tutta la cartella `runs` della casa: senza il file la casa sembrerebbe accesa."""
    return bool(SPOSTANO.search(pezzo)) and any(
        os.path.basename(parola.rstrip("/")) == "runs" and not PROVVISORIA.match(parola) for parola in pezzo.split())


def decidi(comando):
    testo = re.sub(r"[\"']|\\(?!\n)", "", comando.replace("\\\n", "")).lower()
    pezzi = _pezzi(testo)
    altri = [pezzo for pezzo in pezzi if not _legge_solo(pezzo)]
    if any(_sposta_runs(pezzo) or _nome_a_meta(testo, pezzo) or _comanda(pezzo) for pezzo in altri):
        return ("blocca", MOTIVO)
    del_file = "ferma-tutto" in testo
    if not (del_file or ("ferma_tutto" in testo and RIACCENDE.search(testo))):
        return None
    if PASSAMANO.search(testo) or any(re.search("ferma[-_]tutto|riaccendi", pezzo) for pezzo in altri):
        return ("blocca", MOTIVO)
    return None


def decidi_file(percorso):
    nomi = {os.path.basename(percorso).lower(), os.path.basename(os.path.realpath(percorso)).lower()} if percorso else set()
    return ("blocca", MOTIVO) if FILE in nomi else None


def da_evento(evento):
    return (decidi_file(comune.campo(evento, "file_path") or comune.campo(evento, "notebook_path"))
            or decidi(comune.campo(evento, "command")))


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")
